import fitz  # PyMuPDF
import os
from typing import List, Optional, Sequence, Tuple

from core import perfis, relatorio_pdf

from core.log import logger

log = logger(__name__)


def _primeira_fonte_de_xadrez(block: dict) -> str:
    """Nome da primeira fonte de xadrez do bloco, ou '' se não houver."""
    for line in block.get("lines", []):
        for span in line.get("spans", []):
            nome = span.get("font", "")
            if is_chess_font(nome):
                return nome
    return ""

# Keywords to detect chess fonts
CHESS_FONT_KEYWORDS = [
    "chess", "merida", "diagram", "figurine", "skak", "cburnett", "alpha", "leipzig"
]

# Os 12 símbolos Unicode de peças (U+2654..U+265F).
CHESS_UNICODE = "\u2654\u2655\u2656\u2657\u2658\u2659\u265A\u265B\u265C\u265D\u265E\u265F"

# Fontes candidatas, em ordem de preferência.
# ATENÇÃO: a maioria das fontes comuns NÃO tem estes glifos. Verificado neste
# sistema: Arial, Segoe UI, Times e Calibri falham nas 12 peças; apenas
# Segoe UI Symbol e MS Gothic cobrem. Por isso resolve_chess_font() valida a
# cobertura de verdade em vez de só checar se o arquivo existe.
CHESS_FONT_CANDIDATES = [
    os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                 "assets", "fonts", "DejaVuSans.ttf"),   # empacotada (preferencial)
    r"C:\Windows\Fonts\seguisym.ttf",                    # Segoe UI Symbol
    r"C:\Windows\Fonts\msgothic.ttc",                    # MS Gothic
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/freefont/FreeSerif.ttf",
    "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
]

#: A fonte de recurso, para os símbolos que a cadeia acima não desenha.
#:
#: **Ela é uma lista à parte, e não mais uma linha em `CHESS_FONT_CANDIDATES`,
#: porque não serve para o mesmo trabalho.** `resolve_chess_font` devolve a
#: fonte única que o PDF embute — a mesma que escreve a camada de texto
#: invisível —, e escolhe a primeira candidata que cobre as 12 peças. A
#: `NotoSansSymbols2` cobre as 12; entrar na cadeia a faria ganhar em algum
#: sistema, e aí **o livro inteiro perderia a camada de texto**, porque ela não
#: tem uma letra latina sequer (medido: `A` e `a` fora do `cmap`, 2.655 códigos,
#: nenhum deles ASCII). Seria trocar o defeito de um símbolo pelo de todos.
#:
#: O que ela tem, e nenhuma das outras: o bloco **U+2BF0–U+2BFD**, que o Unicode
#: 11 reservou para anotação de xadrez. Medidas as 559 famílias de
#: `C:\Windows\Fonts` deste sistema, **nenhuma** desenha o `⯹` (U+2BF9, o "com
#: compensação" da p. 4 destes livros) — nem a `Segoe UI Symbol`, nem a
#: `AqChessUnicode` instalada. Com ela, `⯹ ⯺ ⯻ ⯼ ⯽ ⯾` passam a ter desenho, e
#: `nags.sem_glifo` para de desligá-los sozinha.
#:
#: Quem escreve num PDF consulta as duas na ordem: a principal manda, e esta só
#: recebe o caractere que a principal não sabe desenhar (`searchable_pdf`).
FONTES_DE_SIMBOLO = [
    os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                 "assets", "fonts", "NotoSansSymbols2-Regular.ttf"),
]


class ChessFontError(RuntimeError):
    """Nenhuma fonte disponível consegue desenhar as peças de xadrez."""


def missing_glyphs(font_path: str, chars: str = CHESS_UNICODE) -> list:
    """Retorna os caracteres que a fonte NÃO consegue desenhar."""
    font = fitz.Font(fontfile=font_path)
    # has_glyph devolve o id do glifo; 0 significa ausente.
    return [c for c in chars if not font.has_glyph(ord(c))]


def resolve_chess_font(chars: str = CHESS_UNICODE) -> str:
    """
    Primeira fonte candidata que cobre TODOS os caracteres pedidos.

    Levanta ChessFontError se nenhuma servir. Falhar alto aqui é proposital:
    a alternativa é o PyMuPDF trocar cada peça por '·' sem avisar, e o usuário
    só descobrir ao abrir o PDF já convertido.
    """
    tentativas = []
    for path in CHESS_FONT_CANDIDATES:
        if not os.path.exists(path):
            continue
        try:
            falta = missing_glyphs(path, chars)
        except Exception as e:
            tentativas.append(f"  {path}: erro ao ler ({e})")
            continue
        if not falta:
            return path
        tentativas.append(f"  {path}: não cobre {''.join(falta)}")

    detalhe = "\n".join(tentativas) if tentativas else "  (nenhuma candidata encontrada no disco)"
    raise ChessFontError(
        "Nenhuma fonte disponível desenha os símbolos de xadrez.\n"
        f"Fontes testadas:\n{detalhe}\n\n"
        "Solução: coloque DejaVuSans.ttf em assets/fonts/ "
        "(https://dejavu-fonts.github.io/)."
    )

# Default profile for mapping chess pseudo-ASCII to Unicode
# This is a generic fallback that attempts to cover the most common mappings.
DEFAULT_MAPPING_PROFILE = {
    # Merida / standard
    "K": "♔", "Q": "♕", "R": "♖", "B": "♗", "N": "♘", "P": "♙",
    "k": "♚", "q": "♛", "r": "♜", "b": "♝", "n": "♞", "p": "♟",
    " ": " ", ".": "·", "-": " ",
    # Sometimes they use A-F or other mappings, we can expand this profile if needed.
}


def is_chess_font(font_name: str) -> bool:
    """Check if the font name contains typical chess font keywords."""
    font_lower = font_name.lower()
    return any(kw in font_lower for kw in CHESS_FONT_KEYWORDS)


#: A folga em volta da caixa de um diagrama em fonte, em corpos do glifo dele.
#:
#: O span conta como do diagrama quando o **centro** dele cai na caixa, e não
#: quando a caixa o contém inteiro: no Dvoretsky, o espaço de 0,7 pt que
#: precede cada casa começa 0,08 pt à esquerda dela, e o da coluna `a` ficaria
#: de fora por esse fio. A folga é para o espaço que viesse *depois* da última
#: coluna, cujo centro cairia fora da caixa. Um quarto de corpo são 6 pt no
#: diagrama de 24 pt; medido nos 1.273 tabuleiros do livro, o centro de texto
#: mais perto de um deles — o rótulo de coluna — fica a 14 pt da caixa.
FOLGA_DO_DIAGRAMA = 0.25


def diagramas_em_fonte(page: fitz.Page, texto: Optional[dict] = None) -> List[fitz.Rect]:
    """
    As caixas dos diagramas que a página compõe em fonte de diagrama.

    `is_block_a_diagram` só vê o diagrama que o MuPDF junta num bloco de várias
    linhas. O Dvoretsky de 2025 compõe cada casa como um texto à parte — o
    glifo em Chess-Merida, precedido de um espaço de 0,7 pt acima da linha de
    base —, e esse salto de linha de base num corpo tão pequeno faz o MuPDF
    abrir **um bloco por casa**: 64 blocos de uma linha, nenhum com as quatro
    que a heurística pede. Medido na p. 21 (índice 20): os 128 spans do
    tabuleiro seriam cobertos pelo retângulo branco e reescritos na fonte de
    símbolos, e nenhum diagrama era registrado. No livro inteiro eram 162.944
    substituições, todas nos 1.273 tabuleiros.

    Quem acha o tabuleiro aqui é o decodificador da camada (`pdf_nativo`,
    F110), que não depende de como o MuPDF agrupou: junta os glifos de fonte de
    diagrama por vizinhança e só aceita a grade 8×8 em que cada casa tem a cor
    que a posição dela manda — a prova de que o mapa da fonte está certo, e o
    que impede três figurinas numa frase de virar tabuleiro. Os pedaços (quatro
    glifos ou mais que não fecham 8×8, o canto de tabuleiro que alguns livros
    imprimem) também voltam: não são texto. É o lado seguro da aposta — quatro
    figurinas em fonte de diagrama coladas numa linha também fazem um pedaço, e
    ficam como o livro as imprimiu: perde-se a substituição delas, e não um
    diagrama. Cada caixa cobre o grupo inteiro, moldura em glifo incluída, e já
    traz a `FOLGA_DO_DIAGRAMA`.

    `texto` é o `get_text("dict")` que quem chama já extraiu: sem fonte de
    diagrama nele, a página não é lida de novo.
    """
    # Aqui dentro, e não no topo: o `pdf_nativo` traz o `livro`, e quem importa
    # este módulo só pelas fontes (`ui/fontes.py`, `searchable_pdf`) não paga.
    from core import pdf_nativo

    if texto is not None:
        fontes = {span.get("font", "")
                  for bloco in texto.get("blocks", ())
                  for linha in bloco.get("lines", ())
                  for span in linha.get("spans", ())}
        if not any(pdf_nativo.mapa_de_diagrama(nome) is not None for nome in fontes):
            return []

    tabuleiros, pedacos, _soltos = pdf_nativo._tabuleiros(pdf_nativo._glifos(page))
    caixas = []
    for grupo in [t.glifos for t in tabuleiros] + pedacos:
        folga = FOLGA_DO_DIAGRAMA * max(g.tamanho for g in grupo)
        caixas.append(fitz.Rect(min(g.x0 for g in grupo) - folga,
                                min(g.y0 for g in grupo) - folga,
                                max(g.x1 for g in grupo) + folga,
                                max(g.y1 for g in grupo) + folga))
    return caixas


def _diagrama_do_span(span: dict, diagramas: Sequence[fitz.Rect]) -> Optional[int]:
    """O índice, em `diagramas`, da caixa em que o centro do span cai — ou `None`."""
    x0, y0, x1, y1 = span["bbox"]
    centro = fitz.Point((x0 + x1) / 2, (y0 + y1) / 2)
    for i, caixa in enumerate(diagramas):
        if centro in caixa:
            return i
    return None


def is_diagram_span(span: dict, diagramas: Sequence[fitz.Rect] = ()) -> bool:
    """
    O span faz parte de um dos diagramas em fonte da página?

    `diagramas` são as caixas de `diagramas_em_fonte`. É a decisão por span, a
    que o diagrama composto casa a casa exige; o que o MuPDF junta num bloco
    só continua sendo decidido pelo bloco, em `is_block_a_diagram`.
    """
    return _diagrama_do_span(span, diagramas) is not None


def is_block_a_diagram(block: dict, perfil=None) -> bool:
    """
    Detect if a text block is likely a chess diagram (8x8 grid).
    Heuristic: A diagram is usually a block with multiple lines (often ~8 or more)
    where almost all text uses a chess font.

    Os dois limiares vêm do perfil quando há um (F2.4). Eles precisam ser por
    livro: fonte com subset e nome aleatório (`ABCD+F1`) muda a proporção de
    spans que esta conta enxerga como de xadrez.
    """
    min_linhas = getattr(perfil, "min_linhas_diagrama", 4)
    razao_minima = getattr(perfil, "razao_span_xadrez", 0.7)

    if "lines" not in block:
        return False

    line_count = len(block["lines"])
    if line_count < min_linhas:  # Too few lines to be a full diagram
        return False

    chess_span_count = 0
    total_span_count = 0

    for line in block["lines"]:
        for span in line["spans"]:
            total_span_count += 1
            if is_chess_font(span["font"]):
                chess_span_count += 1

    # If a high percentage of spans in this large block are chess fonts, it's a diagram.
    return total_span_count > 0 and (chess_span_count / total_span_count) > razao_minima


# Caracteres que atravessam a substituição sem tradução e **assim mesmo estão
# certos**: coluna, fila, captura, xeque, promoção, roque, anotação. Sem esta
# lista a confiança de "Nf3" daria 0,33 — só o 'N' está no perfil — e o aviso
# dispararia em toda notação normal, que é o mesmo que não avisar.
NOTACAO_ESPERADA = set("abcdefgh12345678xX+#=O0o-–—!?()[]{}.,;:/ ")


def _confianca_do_mapeamento(texto: str, mapping_profile: dict) -> float:
    """
    Fração dos caracteres do span que a conversão soube o que fazer.

    Não há OCR neste caminho — o texto vem do próprio PDF —, então "confiança"
    aqui é sobre o **mapeamento**, não sobre leitura. Conta como conhecido tanto
    o que o perfil traduz quanto o que é notação legítima de passagem; o que
    sobra é caractere que a conversão copiou sem saber o que era, e um span
    cheio deles é sinal de perfil errado para este livro.
    """
    if not texto:
        return 1.0
    conhecidos = sum(1 for c in texto
                     if c in mapping_profile or c in NOTACAO_ESPERADA)
    return conhecidos / len(texto)


def process_span(page: fitz.Page, span: dict, mapping_profile: dict,
                 fontname: str, font: fitz.Font,
                 pagina_num: int = 0, dry_run: bool = False):
    """
    Substitui os glifos de xadrez de um span por texto Unicode.

    'fontname' é o alias já registrado na página via page.insert_font(), e 'font'
    o objeto fitz.Font correspondente (usado para medir a largura do texto).

    Devolve a `Substituicao` correspondente, ou None se o span não era de fonte
    de xadrez. Com `dry_run=True` mede tudo e **não escreve nada** na página: é a
    mesma travessia, os mesmos avisos, o mesmo cálculo de encolhimento — o que
    permite conferir o relatório antes de deixar o conversor tocar no arquivo.
    """
    font_name = span.get("font", "")
    if not is_chess_font(font_name):
        return None  # Not a chess font, do nothing

    original_text = span.get("text", "")
    if not original_text:
        return None

    bbox = fitz.Rect(span["bbox"])

    # Map the text
    new_text = "".join(mapping_profile.get(char, char) for char in original_text)

    avisos = []
    # A fonte de saída foi validada em resolve_chess_font() para as 12 peças, mas
    # o span pode trazer caractere fora desse conjunto (dígito, sinal de xeque),
    # e aí o PyMuPDF desenha um vazio sem reclamar.
    if any(not font.has_glyph(ord(c)) for c in new_text):
        avisos.append("fonte_sem_glifo")

    confianca = _confianca_do_mapeamento(original_text, mapping_profile)
    if confianca < relatorio_pdf.LIMIAR_CONFIANCA:
        avisos.append("confianca_baixa")

    # Ajustar o corpo da fonte para caber na largura original.
    # Os símbolos Unicode costumam ser mais largos que os glifos da fonte de
    # xadrez, e estourar o bbox empurraria a notação por cima do texto vizinho.
    corpo_original = span["size"]
    size = corpo_original
    largura_alvo = bbox.width
    if largura_alvo > 0:
        limite = size * 0.6  # abaixo disso a leitura sofre; melhor deixar estourar
        while size > limite and font.text_length(new_text, fontsize=size) > largura_alvo:
            size -= 0.5

    if corpo_original > 0 and size / corpo_original < relatorio_pdf.LIMIAR_ENCOLHIMENTO:
        avisos.append("fonte_reduzida")

    sub = relatorio_pdf.Substituicao(
        pagina=pagina_num,
        bbox=(bbox.x0, bbox.y0, bbox.x1, bbox.y1),
        fonte_original=font_name,
        texto_original=original_text,
        texto_substituto=new_text,
        confianca=confianca,
        corpo_original=corpo_original,
        corpo_final=size,
        aplicada=not dry_run,
        avisos=avisos,
    )

    if dry_run:
        return sub

    # 1. Erase the original text by drawing a white rectangle over the bounding box
    # We use white assuming white background. Ideally, we should detect background color,
    # but for most PDFs white is safe.
    page.draw_rect(bbox, color=(1, 1, 1), fill=(1, 1, 1))

    # 2. Escrever na baseline do span original.
    #    insert_text (e não insert_textbox): o textbox reflui o conteúdo dentro do
    #    retângulo e desloca a notação inline; para um trecho curto como "♘f3" o
    #    que importa é manter o alinhamento com a linha de texto.
    origin = span.get("origin") or (bbox.x0, bbox.y1)

    page.insert_text(
        fitz.Point(origin),
        new_text,
        fontname=fontname,
        fontsize=size,
    )
    return sub


def _resolver_perfil(nome_da_fonte, perfil, perfis_disponiveis):
    """
    Perfil a usar num span: o forçado, o que casa com a fonte, ou nenhum.

    `perfil` explícito ganha de tudo — é o override manual que a SPEC pede na UI.
    """
    if perfil is not None:
        return perfil
    if not perfis_disponiveis:
        return None
    return perfis.escolher(nome_da_fonte, perfis_disponiveis)


def analisar_substituicao(input_pdf: str, output_pdf: str,
                          mapping_profile: dict = None, progress_callback=None,
                          dry_run: bool = False,
                          gravar_relatorio: bool = True,
                          perfil=None, usar_perfis: bool = True):
    """
    Percorre o PDF, substitui os glifos de xadrez e devolve o relatório (F2.3).

    Com `dry_run=True` faz exatamente a mesma travessia — mesma detecção de
    diagrama, mesmos avisos, mesmo cálculo de encolhimento de corpo — e **não
    grava o PDF**. É a única forma de conferir antes: o conversor apaga o texto
    original com um retângulo branco e desenha outro por cima, e depois de
    gravado não há como comparar com o que havia.

    O relatório vai em JSON e CSV ao lado do arquivo de saída. Em dry-run os
    nomes levam `_simulacao` em vez de `_relatorio`, para os dois poderem
    conviver e serem comparados.
    """
    if not os.path.exists(input_pdf):
        raise FileNotFoundError(f"Arquivo não encontrado: {input_pdf}")

    # `mapping_profile` explícito desliga a seleção por perfil: quem passou um
    # dicionário quer aquele mapeamento, e não que o arquivo escolha outro.
    mapeamento_forcado = mapping_profile is not None
    if mapping_profile is None:
        mapping_profile = DEFAULT_MAPPING_PROFILE

    perfis_disponiveis = []
    if usar_perfis and not mapeamento_forcado and perfil is None:
        perfis_disponiveis = perfis.carregar_todos()

    try:
        doc = fitz.open(input_pdf)
    except Exception as e:
        raise Exception(f"Erro ao abrir PDF: {e}")

    # Resolver a fonte ANTES de tocar no documento: se nenhuma fonte do sistema
    # desenhar as peças, é melhor abortar do que gerar um PDF com '·' no lugar
    # de cada símbolo. resolve_chess_font() levanta ChessFontError nesse caso.
    font_path = resolve_chess_font()
    font_obj = fitz.Font(fontfile=font_path)
    FONT_ALIAS = "chessuni"

    rel = relatorio_pdf.RelatorioSubstituicao(
        arquivo_entrada=input_pdf,
        arquivo_saida="" if dry_run else output_pdf,
        dry_run=dry_run,
        total_paginas=len(doc),
        fonte_saida=font_path,
    )

    fontes_vistas = set()
    fontes_de_xadrez = set()

    for page_num, page in enumerate(doc):
        # O alias da fonte de saída é registrado no primeiro span que vai ser
        # escrito, e não no topo da página. Registrar aqui embutia a fonte
        # inteira em toda página do livro — inclusive nas que não têm nada de
        # xadrez, e inclusive numa conversão que não substitui nada: medido, um
        # PDF de 2.499 KB saía com 4.937 KB e **zero** substituições, só de
        # carregar 2,4 MB de Segoe UI Symbol página a página.
        fonte_registrada = False

        # Notify progress
        if progress_callback:
            progress_callback(page_num, rel.total_paginas)

        # Extract text blocks with detailed layout info
        text_page = page.get_text("dict")
        if "blocks" not in text_page:
            continue

        # O tabuleiro composto casa a casa não cabe num bloco: ele é achado na
        # página inteira, antes do primeiro span, e cada span de xadrez é
        # conferido contra ele (`diagramas_em_fonte`).
        diagramas = diagramas_em_fonte(page, text_page)
        spans_por_diagrama = [0] * len(diagramas)

        for block in text_page["blocks"]:
            # Skip image blocks
            if block.get("type", 0) != 0:
                continue

            # As fontes são anotadas antes do filtro de diagrama, e não junto da
            # substituição: um livro cuja notação toda caia na heurística de
            # diagrama tem fonte de xadrez de verdade, e dizer o contrário
            # mandaria o usuário procurar o problema no lugar errado.
            for line in block.get("lines", []):
                for span in line.get("spans", []):
                    nome = span.get("font", "")
                    if not nome:
                        continue
                    fontes_vistas.add(nome)
                    if is_chess_font(nome):
                        fontes_de_xadrez.add(nome)

            # O perfil do bloco sai da primeira fonte de xadrez que ele contém —
            # os limiares de diagrama são por livro, e um bloco não mistura
            # livros.
            perfil_do_bloco = _resolver_perfil(
                _primeira_fonte_de_xadrez(block), perfil, perfis_disponiveis)

            # Nível 1: Filter out diagrams
            if is_block_a_diagram(block, perfil_do_bloco):
                # Registrado, não descartado em silêncio: é a heurística com
                # mais chance de errar, e sem isto um diagrama tratado como
                # texto (ou o contrário) não deixa rastro nenhum.
                spans = sum(len(line.get("spans", [])) for line in block.get("lines", []))
                rel.diagramas_ignorados.append((page_num, spans))
                continue

            # Nível 2: Process inline text
            for line in block.get("lines", []):
                for span in line.get("spans", []):
                    if not is_chess_font(span["font"]):
                        continue
                    diagrama = _diagrama_do_span(span, diagramas)
                    if diagrama is not None:
                        spans_por_diagrama[diagrama] += 1
                        continue
                    # Em dry-run nem o alias é registrado: insert_font já altera
                    # o documento, e o combinado é não encostar nele.
                    if not dry_run and not fonte_registrada:
                        page.insert_font(fontname=FONT_ALIAS, fontfile=font_path)
                        fonte_registrada = True
                    escolhido = _resolver_perfil(span["font"], perfil,
                                                 perfis_disponiveis)
                    sub = process_span(
                        page, span,
                        escolhido.mapeamento if escolhido else mapping_profile,
                        FONT_ALIAS, font_obj,
                        pagina_num=page_num, dry_run=dry_run)
                    if sub is not None:
                        sub.perfil = escolhido.nome if escolhido else ""
                        rel.substituicoes.append(sub)

        # Um registro por tabuleiro, como o do bloco de diagrama. O tabuleiro
        # que `is_block_a_diagram` já pulou inteiro não soma span nenhum aqui,
        # e por isso não sai registrado duas vezes.
        rel.diagramas_ignorados.extend(
            (page_num, spans) for spans in spans_por_diagrama if spans)

    rel.fontes_vistas = sorted(fontes_vistas)
    rel.fontes_de_xadrez = sorted(fontes_de_xadrez)

    if not dry_run:
        try:
            if rel.total_substituicoes:
                # A fonte de símbolos tem 2,4 MB e seria embutida inteira.
                # Reduzi-la aos glifos usados leva o mesmo documento de 4.937 KB
                # para 1.387 KB — é o que o `searchable_pdf` já fazia, e que
                # este caminho nunca recebeu.
                #
                # Só quando houve substituição: sem nenhuma, nada nosso entrou no
                # documento, e mexer nas fontes do editor para nada seria alterar
                # o que o usuário não pediu para alterar.
                try:
                    doc.subset_fonts()
                except Exception as erro:
                    # Sem subset o arquivo fica grande, mas continua correto.
                    log.info("as fontes do PDF não foram reduzidas (%s); o arquivo sai maior", erro)
                doc.save(output_pdf, garbage=3, deflate=True)
            else:
                doc.save(output_pdf)
        except Exception as e:
            doc.close()
            raise Exception(f"Erro ao salvar PDF: {e}")
    doc.close()

    if gravar_relatorio and output_pdf:
        relatorio_pdf.gravar(output_pdf, rel)

    return rel


def substitute_chess_glyphs(input_pdf: str, output_pdf: str, mapping_profile: dict = None,
                            progress_callback=None) -> Tuple[int, int]:
    """
    Reads a PDF, finds inline chess glyphs, replaces them with Unicode, and saves the new PDF.
    Ignores 8x8 chess diagrams.

    Mantida com a assinatura antiga — devolve (total_pages, replaced_spans_count).
    Quem precisa do detalhe usa `analisar_substituicao`, que devolve o relatório.

    Returns:
        tuple: (total_pages, replaced_spans_count)
    """
    rel = analisar_substituicao(input_pdf, output_pdf, mapping_profile,
                                progress_callback)
    return rel.total_paginas, rel.total_substituicoes
