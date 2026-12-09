"""
As figuras da camada do PDF: o cabeçalho e a legenda do diagrama (o lado a jogar, a legenda
estrita, o centro), e a figura que sai do tabuleiro em fonte, do pedaço desenhado ou da imagem
embutida.

Saiu do `core/pdf_nativo.py` na PD-35, quando ele, com 3.223 linhas, foi repartido por
assunto. O `pdf_nativo.py` reexporta cada nome daqui, e quem os importava de lá (o
AbbyChessCraft entre eles) continua importando. O que os testes e as medidas trocam no
`pdf_nativo` (e quem chama isso) ficou lá, porque a troca vale só para quem busca o nome nele.
"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

import fitz
from PIL import Image

from core import lado_a_jogar as lado_jogar
from core import render_diagrama
from core.estrutura.exercicios import _NUMERO_DO_DIAGRAMA, _NUMERO_DO_EXERCICIO
from core.pagina import COMO_NO_LIVRO, TONS_DA_FIGURA, Figura
from core.pdf_nativo_linhas import _Linha
from core.pdf_nativo_tabuleiros import _COLUNAS, ALCANCE_DO_ROTULO, _Glifo, _Tabuleiro

#: O número sozinho — `23` embaixo do diagrama. **É também a cara de um número
#: de página**, e por isso não é legenda estrita: só vale colado ao tabuleiro
#: (`NUMERO_COLADO`), e nunca do outro lado da coluna nem na página seguinte,
#: onde o fólio do pé ou do alto seria levado para dentro da legenda.
_NUMERO_SOLTO = re.compile(r"^\d{1,3}[a-z]?\*?$")


#: Até onde, em casas abaixo do tabuleiro, o número sozinho é legenda — a
#: fila de letras `a`–`h` e mais um respiro.
NUMERO_COLADO = 1.5


#: A letra sozinha que diz de quem é a vez, por idioma — com o `?` do exercício.
#:
#: **Medido no Dvoretsky**: 315 diagramas trazem `W`, `W?`, `B` ou `B?` embaixo
#: do número, e em 315 de 315 o primeiro lance do texto que segue é o do lado
#: que a letra diz (`1.` depois de `W`, `1...` depois de `B`). Só o inglês: em
#: português o `B` seria das brancas, e a regra de um idioma aplicada ao outro
#: inverteria o lado de todo diagrama em silêncio.
MARCAS_DO_LADO = {"en": {"W": "w", "B": "b"}}


_MARCA_DO_LADO = re.compile(r"^([A-Z])\??$")


#: Onde o cabeçalho pode estar, em casas acima do tabuleiro, e a legenda,
#: abaixo. Medido no Dvoretsky, a linha centrada mais próxima acima de cada
#: tabuleiro está a 1,5 casa (76 de 113 amostrados) ou a 2,25–2,5 (22); o resto
#: se espalha de 3 casas para cima, e é texto de outra coisa. A legenda vem
#: depois da fila de letras `a`–`h`, e o livro põe o número a ~3,3 casas da
#: borda de baixo.
ALCANCE_DO_CABECALHO = 2.75


ALCANCE_DA_LEGENDA = 4.0


#: A legenda que não é número nem letra de lado ainda é legenda se for curta e
#: centrada sob o tabuleiro — `White to play`, `Kasparov – Karpov, 1985`.
CARACTERES_DE_LEGENDA = 40


#: Linhas de legenda, no máximo: `1-17` / `1/4` / `W?` / `Play` no Dvoretsky.
LINHAS_DE_LEGENDA = 4


#: A linha curta que, colada à anterior da legenda, ainda é legenda (`Play`).
CARACTERES_DE_COMPLEMENTO = 12


def _lado_da_marca(texto: str, idioma: str) -> Optional[str]:
    achado = _MARCA_DO_LADO.match(texto.strip())
    if not achado:
        return None
    return MARCAS_DO_LADO.get(idioma, {}).get(achado.group(1))


def legenda_estrita(texto: str, idioma: str = "en") -> bool:
    """O texto é o número do diagrama, o do exercício ou a letra de quem joga?"""
    texto = texto.strip()
    return (bool(_NUMERO_DO_DIAGRAMA.match(texto))
            or bool(_NUMERO_DO_EXERCICIO.match(texto))
            or _lado_da_marca(texto, idioma) is not None)


#: O quanto o centro de uma linha pode fugir do centro do tabuleiro, em
#: larguras dele, para ela ser o cabeçalho ou a legenda do diagrama. Medido no
#: Dvoretsky: 259 dos 261 cabeçalhos achados ficam a −0,04 ou −0,06 (o rótulo
#: das filas puxa o desenho para a esquerda); os dois de −0,16 e −0,20 eram a
#: última linha do parágrafo de cima.
DESVIO_DO_CENTRO = 0.1


def _centrada(linha: _Linha, caixa: Sequence[float]) -> bool:
    x0, _y0, x1, _y1 = caixa
    largura = x1 - x0
    return (linha.x1 - linha.x0 <= 0.95 * largura
            and abs(linha.cx - (x0 + x1) / 2) <= DESVIO_DO_CENTRO * largura)


def _lado_a_lado(a: _Tabuleiro, b: _Tabuleiro) -> bool:
    """Dois tabuleiros na mesma fileira da página — o par de diagramas."""
    return a is not b and min(a.caixa[3], b.caixa[3]) - max(a.caixa[1], b.caixa[1]) > a.casa


def _sob_outro(linha: _Linha, tabuleiro: _Tabuleiro,
               vizinhos: Sequence[_Tabuleiro]) -> bool:
    """A linha está alinhada com o vizinho da mesma fileira, e não com este."""
    x0, _y0, x1, _y1 = tabuleiro.caixa
    if x0 <= linha.cx <= x1:
        return False
    return any(v.caixa[0] <= linha.cx <= v.caixa[2] for v in vizinhos)


def _cabecalho(fluxo: Sequence[object], posicao: int, coluna: int,
               tabuleiro: _Tabuleiro, tomadas: set,
               vizinhos: Sequence[_Tabuleiro] = ()) -> List[_Linha]:
    """
    As linhas centradas logo acima do tabuleiro — o `H. Mattison 1918*`, o
    `Coull – Olarasu` —, até duas, coladas uma na outra.

    Saem como título do diagrama, como a faixa que o OCR lê acima do
    tabuleiro do Yusupov (`_faixa_em_texto`). O vizinho da mesma fileira e o
    cabeçalho dele ficam no caminho, e são pulados.
    """
    acima: List[_Linha] = []
    limite = tabuleiro.caixa[1]
    alcance = ALCANCE_DO_CABECALHO * tabuleiro.casa
    k = posicao - 1
    while k >= 0 and len(acima) < 2:
        anterior = fluxo[k]
        k -= 1
        if isinstance(anterior, tuple):
            if anterior[0] == "t" and any(v is anterior[2] for v in vizinhos):
                continue
            break
        if (not isinstance(anterior, _Linha) or anterior.coluna != coluna
                or id(anterior) in tomadas):
            break
        if _sob_outro(anterior, tabuleiro, vizinhos):
            continue
        distancia = limite - anterior.y1
        if not (-0.2 * tabuleiro.casa <= distancia <= alcance
                and _centrada(anterior, tabuleiro.caixa)):
            break
        acima.insert(0, anterior)
        limite = anterior.y0
        alcance = 0.8 * anterior.tamanho
    return acima


def _do_seguinte(linha: _Linha, seguintes: Sequence[_Tabuleiro]) -> bool:
    """A linha está na janela do cabeçalho de um tabuleiro de baixo, centrada nele."""
    return any(0 <= t.caixa[1] - linha.y1 <= ALCANCE_DO_CABECALHO * t.casa
               and _centrada(linha, t.caixa) for t in seguintes)


def _legenda(fluxo: Sequence[object], posicao: int, coluna: int,
             tabuleiro: _Tabuleiro, tomadas: set, idioma: str,
             vizinhos: Sequence[_Tabuleiro] = (),
             seguintes: Sequence[_Tabuleiro] = ()) -> List[_Linha]:
    """
    As linhas da legenda, embaixo do tabuleiro — até quatro.

    **Ela é procurada no fluxo de leitura, e não só na geometria**: no
    Dvoretsky o `1-8` fecha a coluna da esquerda e o `W?` abre a da direita. O
    número e a letra de lado valem em qualquer lugar da sequência; a legenda
    livre (`White to play`) só vale curta, centrada e perto. Com dois
    diagramas lado a lado (p. 782), as legendas dos dois se intercalam na
    ordem de leitura: a do vizinho — e o próprio vizinho — é pulada, e na mesma
    coluna só vale a linha que está debaixo **deste** tabuleiro.

    **Com dois diagramas empilhados, a linha do meio é de quem?** O número e a
    letra de lado vêm embaixo do tabuleiro, e são deste; o nome centrado
    (`H. Someone 1900`) vem em cima, e na janela de cabeçalho do de baixo
    (`seguintes`) ele é daquele — sem isto a legenda deste o engolia, e o de
    baixo ficava sem título.
    """
    embaixo: List[_Linha] = []
    x0, _y0, x1, fundo = tabuleiro.caixa
    folga = DESVIO_DO_CENTRO * (x1 - x0)
    k = posicao + 1
    while k < len(fluxo) and len(embaixo) < LINHAS_DE_LEGENDA:
        seguinte = fluxo[k]
        k += 1
        if isinstance(seguinte, tuple):
            if seguinte[0] == "t" and any(v is seguinte[2] for v in vizinhos):
                continue
            break
        if not isinstance(seguinte, _Linha):
            break
        if id(seguinte) in tomadas or (seguinte.coluna == coluna
                                       and _sob_outro(seguinte, tabuleiro, vizinhos)):
            continue
        texto = seguinte.texto.strip()
        mesma = seguinte.coluna == coluna
        perto = (mesma and seguinte.y0 >= fundo - 0.2 * tabuleiro.casa
                 and seguinte.y0 - fundo <= ALCANCE_DA_LEGENDA * tabuleiro.casa
                 and x0 - folga <= seguinte.cx <= x1 + folga)
        colada = (bool(embaixo) and seguinte.coluna == embaixo[-1].coluna
                  and 0 <= seguinte.y0 - embaixo[-1].y1 <= seguinte.tamanho)
        if _NUMERO_SOLTO.match(texto):
            if not ((perto and seguinte.y0 - fundo <= NUMERO_COLADO * tabuleiro.casa)
                    or colada):
                break
        elif legenda_estrita(texto, idioma):
            if not (perto or embaixo or not mesma):
                break
        elif _do_seguinte(seguinte, seguintes) or not (
                (perto and _centrada(seguinte, tabuleiro.caixa)
                 and len(texto) <= CARACTERES_DE_LEGENDA)
                or (colada and len(texto) <= CARACTERES_DE_COMPLEMENTO)):
            break
        embaixo.append(seguinte)
    return embaixo


def _lado(cabecalho: str, legendas: Sequence[str], idioma: str) -> Optional[str]:
    """
    De quem é a vez: a frase (`lado_a_jogar`) e a letra sozinha (`MARCAS_DO_LADO`).

    Os dois têm de concordar; discordando, ou a frase sendo ambígua, o lado
    fica por dizer — e o FEN o declara convenção, como no OCR.
    """
    lido = lado_jogar.ler_varios(cabecalho, " ".join(legendas))
    if lido.origem == "ambigua":
        return None
    marcas = {_lado_da_marca(texto, idioma) for texto in legendas} - {None}
    if len(marcas) > 1:
        return None
    if marcas:
        marca = marcas.pop()
        return marca if lido.lado in (None, marca) else None
    return lido.lado


# ----------------------------------------------------------------------
# As figuras
# ----------------------------------------------------------------------

def _png(pix: fitz.Pixmap, tons: int = TONS_DA_FIGURA) -> Tuple[bytes, int, int]:
    modo = "L" if pix.n == 1 else "RGB"
    imagem = Image.frombytes(modo, (pix.width, pix.height), pix.samples)
    if tons and tons < 256:
        imagem = imagem.quantize(colors=tons)
    buffer = io.BytesIO()
    imagem.save(buffer, format="PNG", optimize=True)
    return buffer.getvalue(), pix.width, pix.height


def _png_da_regiao(page: fitz.Page, caixa: Sequence[float], dpi: int) -> Tuple[bytes, int, int]:
    """A região da página desenhada do próprio PDF — vetor, e não digitalização."""
    retangulo = fitz.Rect(caixa) & page.rect
    return _png(page.get_pixmap(clip=retangulo, dpi=dpi, colorspace=fitz.csGRAY,
                                alpha=False))


def _posicao(impresso: Sequence[Sequence[Optional[str]]], orientacao: str) -> str:
    """O primeiro campo do FEN, a partir das casas **como impressas**."""
    filas = [list(fila) for fila in impresso]
    if orientacao == "preta":
        filas = [list(reversed(fila)) for fila in reversed(filas)]
    saida = []
    for fila in filas:
        texto, vazias = "", 0
        for simbolo in fila:
            if simbolo is None:
                vazias += 1
                continue
            if vazias:
                texto += str(vazias)
                vazias = 0
            texto += simbolo
        saida.append(texto + (str(vazias) if vazias else ""))
    return "/".join(saida)


def _nome_da_casa(linha: int, coluna: int, orientacao: str) -> str:
    if orientacao == "preta":
        return f"{_COLUNAS[7 - coluna]}{linha + 1}"
    return f"{_COLUNAS[coluna]}{8 - linha}"


@dataclass
class _Opcoes:
    dpi: int
    dpi_figura: int
    diagramas: str
    coordenadas: object
    fonte: str
    lado_do_diagrama: int
    moldura: object
    cantos: str
    idioma: str
    lex: object
    #: Com o motor de estrutura ligado (ME-05a), o tabuleiro em imagem leva a leitura candidata.
    leitura_candidata: bool = False

    @property
    def escala(self) -> float:
        return self.dpi / 72.0

    def em_pixels(self, caixa: Sequence[float]) -> Tuple[int, ...]:
        return tuple(int(round(v * self.escala)) for v in caixa)


def _desenhada(fen: str, *, orientacao: str, lado: Optional[str], coordenadas: bool,
               marcas: Sequence[str], o: _Opcoes, caixa: Tuple[int, ...],
               aviso: Optional[str]) -> "Figura":
    """A figura desenhada do FEN — as mesmas chamadas de `livro._figura_do_diagrama`."""
    png, largura, altura = render_diagrama.desenhar(
        fen, fonte=o.fonte, lado_px=o.lado_do_diagrama, coordenadas=coordenadas,
        moldura=o.moldura, cantos=o.cantos, orientacao=orientacao,
        lado_a_jogar=lado, marcas=marcas)
    objeto = render_diagrama.carregar(o.fonte)
    linhas, emolduradas = render_diagrama.linhas_do_diagrama(
        fen, objeto, orientacao, o.moldura, o.cantos, coordenadas)
    return Figura(
        png, largura, altura, fen=fen, origem="render", aviso=aviso,
        linhas=linhas, linhas_emolduradas=emolduradas, fonte=o.fonte,
        coordenadas=coordenadas, orientacao=orientacao,
        casas_de_largura=largura * 8.0 / render_diagrama.lado_efetivo(o.lado_do_diagrama),
        caixa=caixa, lado_a_jogar=lado,
        lado_origem="legenda" if lado else "convencao", marcas=list(marcas))


def _figura_do_tabuleiro(page: fitz.Page, tabuleiro: _Tabuleiro, *,
                         orientacao: Optional[str], rotulado: bool,
                         lado: Optional[str], o: _Opcoes) -> "Figura":
    """
    O diagrama decodificado vira figura desenhada — pela mesma função do OCR.

    As marcas do livro (as casas-chave do `x`) entram como anel, que é a marca
    do editor (ED-05b). A orientação que nem os rótulos nem a moldura disseram
    vira aviso: o FEN supõe as brancas embaixo, e isso é convenção.
    """
    aviso = None
    if orientacao is None:
        orientacao = "branca"
        aviso = ("orientação não confirmada: o diagrama não imprime coordenadas, "
                 "e o FEN supõe as brancas embaixo")
    fen = f"{_posicao(tabuleiro.impresso, orientacao)} {lado or 'w'} - - 0 1"
    marcas = [_nome_da_casa(lin, col, orientacao) for lin, col in tabuleiro.marcas]
    quer = rotulado if o.coordenadas == COMO_NO_LIVRO else bool(o.coordenadas)
    caixa = o.em_pixels(tabuleiro.caixa)
    if o.diagramas == "render":
        try:
            return _desenhada(fen, orientacao=orientacao, lado=lado, coordenadas=quer,
                              marcas=marcas, o=o, caixa=caixa, aviso=aviso)
        except (render_diagrama.FonteDesconhecida,
                render_diagrama.FonteIncompleta) as erro:
            aviso = f"não deu para desenhar: {erro}"
    # O recorte: pedido (`diagramas="recorte"`, que é escolha e não dúvida) ou
    # sem a fonte para desenhar. Ele sai do próprio PDF, em vetor, e o FEN vai
    # junto — aqui ele não é leitura de modelo, é o que o arquivo diz.
    margem = tabuleiro.casa * (ALCANCE_DO_ROTULO if quer else 0.1)
    x0, y0, x1, y1 = tabuleiro.caixa
    png, largura, altura = _png_da_regiao(
        page, (x0 - margem, y0 - margem, x1 + margem, y1 + margem), o.dpi_figura)
    return Figura(png, largura, altura, fen=fen, origem="recorte",
                        aviso=aviso if o.diagramas == "render" else None,
                        coordenadas=quer, orientacao=orientacao,
                        casas_de_largura=8.0 * (x1 - x0 + 2 * margem) / (x1 - x0),
                        caixa=caixa, lado_a_jogar=lado,
                        lado_origem="legenda" if lado else "convencao",
                        marcas=marcas)


def _figura_de_pedaco(page: fitz.Page, glifos: Sequence[_Glifo], o: _Opcoes
                      ) -> "Figura":
    caixa = (min(g.x0 for g in glifos), min(g.y0 for g in glifos),
             max(g.x1 for g in glifos), max(g.y1 for g in glifos))
    png, largura, altura = _png_da_regiao(page, caixa, o.dpi_figura)
    return Figura(png, largura, altura, origem="recorte",
                        aviso="pedaço de tabuleiro em fonte de diagrama, sem as 64 casas",
                        caixa=o.em_pixels(caixa))


#: A menor imagem que entra no livro, em fração da área da página. Abaixo
#: disto é ornamento de composição (o filete, o marcador), e não figura.
AREA_MINIMA_DE_IMAGEM = 0.005


def _figura_da_imagem(page: fitz.Page, caixa: fitz.Rect, o: _Opcoes) -> "Figura":
    """
    Uma imagem embutida numa página de camada.

    **O tabuleiro em imagem é lido como o OCR lê o dele**: localizado pela
    régua do xadrez (`deteccao_de_tabuleiro`) e decidido pela mesma função do
    OCR (`figura_do_tabuleiro.decidir`, ME-16 do motor de estrutura, M-59: a
    leitura, o porteiro da F58, a leitura estável da borda e o lado pela
    legalidade); os rótulos e a legenda da imagem não são lidos aqui, e a
    orientação fica a das brancas embaixo, com o aviso. A diferença é que o recorte sai
    do PDF na resolução pedida, sem a digitalização no meio. A imagem que não é
    tabuleiro — a foto do autor, o logotipo — sai inteira, em cor, como a
    página de imagem do OCR.
    """
    import numpy as np

    pix = page.get_pixmap(clip=caixa, dpi=o.dpi, colorspace=fitz.csGRAY, alpha=False)
    cinza = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width)
    try:
        from core import deteccao_de_tabuleiro, diagrama, figura_do_tabuleiro
    except ImportError:
        diagrama = None
    achados = (deteccao_de_tabuleiro.localizar(cinza, piso_do_xadrez=diagrama.PISO_DO_XADREZ)
               if diagrama is not None else [])
    if achados:
        tab = max(achados, key=lambda c: (c[2] - c[0]) * (c[3] - c[1]))
        decisao, aviso, candidata = None, None, None
        if o.diagramas == "render" or o.leitura_candidata:
            # O recorte escolhido (`diagramas="recorte"`) só lê para a candidata.
            try:
                decisao = figura_do_tabuleiro.decidir(cinza, tab, ler=o.diagramas == "render",
                                                      candidatas=o.leitura_candidata)
                erro = decisao.sem_modelo
                candidata = decisao.candidata
            except ImportError as falta:
                erro = falta
            if o.diagramas == "render":
                aviso = f"sem o modelo de diagramas: {erro}" if erro is not None else decisao.motivo
        passa = decisao is not None and decisao.passa
        escala_da_imagem = o.dpi / 72.0
        na_pagina = (caixa.x0 + tab[0] / escala_da_imagem, caixa.y0 + tab[1] / escala_da_imagem,
                     caixa.x0 + tab[2] / escala_da_imagem, caixa.y0 + tab[3] / escala_da_imagem)
        if passa:
            try:
                desenhada = _desenhada(
                    decisao.fen, orientacao="branca", lado=None,
                    coordenadas=bool(o.coordenadas is True), marcas=(), o=o,
                    caixa=o.em_pixels(na_pagina),
                    aviso=("orientação não confirmada: o tabuleiro é imagem, e os "
                           "rótulos dela não foram lidos"))
                # O lado da legalidade entra no FEN e na figura, e não no desenho: o indicador de quem
                # joga só se desenha quando o livro o diz (ED-05).
                desenhada.lado_a_jogar, desenhada.lado_origem = decisao.lado_a_jogar, decisao.lado_origem
                desenhada.leitura_candidata = candidata
                return desenhada
            except (render_diagrama.FonteDesconhecida,
                    render_diagrama.FonteIncompleta) as erro:
                aviso = f"não deu para desenhar: {erro}"
        png, largura, altura = _png(page.get_pixmap(
            clip=caixa, dpi=o.dpi_figura, colorspace=fitz.csGRAY, alpha=False))
        return Figura(png, largura, altura, origem="recorte", aviso=aviso,
                            casas_de_largura=8.0 * caixa.width / max(
                                1e-6, na_pagina[2] - na_pagina[0]),
                            caixa=o.em_pixels(na_pagina), leitura_candidata=candidata)
    png, largura, altura = _png(page.get_pixmap(clip=caixa, dpi=o.dpi_figura,
                                                colorspace=fitz.csRGB, alpha=False),
                                tons=0)
    return Figura(png, largura, altura, origem="pagina")
