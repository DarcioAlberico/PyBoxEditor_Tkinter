"""
Extração do livro a partir da imagem da página (F2.6).

**Por que existe.** Todo o resto desta pasta trabalha *sobre* o PDF: o
`chess_pdf_processor` reescreve spans, o `mapa_glifos` conserta a tabela de
caracteres, o `searchable_pdf` acrescenta uma camada. Os três dependem do que o
PDF já traz, e nestes livros o que ele traz é ruim — a camada de texto vem de um
OCR de fábrica que erra a notação inteira e se perde nas tarjas de nome. Medido
na página 11 do Yusupov, a mesma linha:

    camada do PDF   '•. hb7 2.hb7 l2Jd7 3.ha8 Wlxa8 4.c!LJ£3;!;'
    nosso OCR       '1...♗xb7 2.♗xb7 ♘d7 3.♗xa8 ♕xa8 4.♘f3²'

e na tarja, `G.Levenfish - B.G0lden0v` contra `G.Levenfish - B.Goldenov` do PDF,
que ali acerta — mas em `L.Shamkovich` o PDF dá `L.Sham зv ..:_`.

Daí este módulo **ignorar a camada de texto por completo** e ler a página como
imagem, do mesmo jeito que a UI lê. O que sai daqui não é PDF: é uma sequência
de parágrafos e figuras, que o `exportar` transforma em EPUB ou DOCX.

**Os três filtros abaixo são o que separa livro de lixo**, e cada um está aqui
porque a medição mostrou o estrago que a falta dele faz.

**O diagrama deixou de ser recorte na F58.** Ele agora é redesenhado a partir do
FEN que a `diagrama.ler` extrai, com fonte de xadrez — mas só quando o porteiro
(`diagrama.confiavel`) deixa. O recorte não saiu de cena: é para onde cai quem
não passa, e é o que este módulo exportava sozinho até aqui.

**A coluna virou primeira classe na F61.** A ordem de leitura respeita colunas
desde a F1.6, mas ordem não é parágrafo: sem saber onde a coluna acaba, o último
parágrafo da esquerda saía colado no primeiro da direita, e a margem que abre
parágrafo — mediana das esquerdas — não era margem de coluna nenhuma. As três
coisas que aqui dependem da coluna são o corte de parágrafo, a margem do recuo e
o lugar da figura.

**Os módulos da extração (PD-35).** Com 4.580 linhas, o módulo foi repartido por
assunto: `livro_caixas` (da imagem às caixas, diagramas e gravuras),
`livro_motor` (o motor de linha, a faixa e o disjuntor), `livro_fusao` (a âncora
e o motor fundidos por palavra), `livro_correcao` (as correções do texto da
linha) e `livro_linhas` (linhas em parágrafos, tabelas, títulos e cabeçalhos).
Este módulo reexporta todos os nomes deles e guarda a leitura da linha e da
página (`extrair`, `extrair_pagina`, `_ler_linha`, `_texto_da_linha`…): o que os
testes trocam por `monkeypatch` aqui precisa ser buscado aqui.
"""

import re
import os
from math import isnan, nan
from typing import Callable, List, Optional, Sequence, Tuple


import fitz
import numpy as np

from core import (diagrama, geometria_da_linha, lado_a_jogar as lado_jogar,
                  lexico, negrito, notacao, render_diagrama, traco, vertical)
from core.box_model import BoxEntry
from core.leitura_de_linha import MARGEM as MARGEM_DA_FAIXA, quebrar_em_linhas
from core.ocr_result import RegionResult
from core.ocr_routing import OCRRouter
from core.services.box_service import BoxService

from core.log import logger

log = logger(__name__)


#: Abaixo disto o caractere não entra no texto.
#:
#: É o piso que o `gerar_pdf_pesquisavel` também tem e a UI nunca passava. Aqui
#: ele importa mais: numa camada invisível de PDF um palpite ruim é ruído de
#: busca, num livro exportado ele é uma letra errada no meio da palavra.
CONF_MINIMA = 0.5

#: Vão entre dois caracteres que vira espaço.
#:
#: **A régua deixou de ser um número na F107** e passou a ser
#: `diagrama.limiar_de_espaco`, que mede contra o vão típico da linha em vez de
#: contra a largura de tinta. Este reexporte fica de pé para quem já o
#: importava; a constante que ele traz é a régua velha, e não a de produção.
#:
#: O número mora em `diagrama` desde a F95, porque o título do diagrama usa a
#: mesma régua e aquele módulo não pode importar este. Uma definição só.
VAO_DE_ESPACO = diagrama.VAO_DE_ESPACO

#: Recuo que abre parágrafo, e salto vertical que abre parágrafo, ambos em
#: alturas de linha.
#: O recuo que abre parágrafo, em **passos de linha** (F103).
RECUO_DE_PARAGRAFO = 0.8

# O modelo da página mora em `core/pagina.py` desde 2026-10-06 (item 6 da análise geral);
# `livro.Paragrafo`, `livro.PaginaExtraida` e os outros continuam valendo por esta linha.
# O modelo da página, as constantes de página e de figura e os auxiliares que a
# camada do PDF também usa moram em `core/pagina.py` e `core/leitura_comum.py`
# (PD-22); o idioma pela camada, em `core/pdf_nativo.py`. Continuam importáveis
# daqui com o nome de sempre.
from core.pagina import (SALTO_DE_PARAGRAFO, Bloco, Figura, PaginaExtraida, Paragrafo,  # noqa: F401
                         Tabela)
from core.pagina import (COMO_NO_LIVRO, DPI_FIGURA, MARGEM_DE_PAGINA, MODOS_DE_DIAGRAMA,  # noqa: F401
                         PAGINAS_DE_CABECALHO, PALAVRAS_DE_CABECALHO, TONS_DA_FIGURA, _coluna_de)
from core.leitura_comum import _assinatura, _candidato_a_cabecalho, _lance_limpo  # noqa: F401
from core.pdf_nativo import (OCORRENCIAS_DE_IDIOMA, PALAVRAS_DE_IDIOMA, VANTAGEM_DE_IDIOMA,  # noqa: F401
                             idioma_do_pdf)
from core.livro_caixas import (  # noqa: F401 (reexportados)
    CAIXAS_DA_IMAGEM, caixas_e_diagramas, CELULA_DE_ORNAMENTO, Diagrama, DPI_DA_GRAVURA, FOLGA_DA_FAIXA,
    GLIFOS_DE_XADREZ, GRAVURA_ALTURA_PT, GRAVURA_FOLGA, GRAVURA_MAIOR, GRAVURA_PROPORCAO, GRAVURA_TINTA,
    MARGEM_DIAGRAMA, MIN_AREA_GLIFO, MODOS_DE_FUSAO, RESPINGOS_DE_ORNAMENTO, _celula, _celulas_de_ornamento,
    _centro_dentro, _com_margem, _dentro, _devolver_a_linha_de_prosa, _ERROS_OCR_FREQUENTES, _faixa_acima,
    _figura_do_diagrama, _gravuras_do_pdf, _ImagemDoPdf, _imagens_do_pdf, _moldura_da_gravura, _na_faixa, _PALAVRA,
    _png_do_recorte, _quer_coordenadas, _sem_gravuras, _tabuleiros_das_imagens)
from core.livro_linhas import (  # noqa: F401 (reexportados)
    LETRAS_DE_TITULO, Linha, PASSO_POR_ALTURA, REGUA_DA_TABELA, retirar_cabecalhos, TITULO_POR_ALTURA,
    TOLERANCIA_DA_MOLDURA, TOPO_DE_TITULO, VISTAS_PARA_CORTAR, vocabulario, _celulas, _cercam, _confirmar_titulos,
    _cortar, _e_titulo, _em_cima_da_regua, _empurrado, _faixas_de_tinta, _grade, _juntar_no_hifen, _linha_da_margem,
    _metricas_por_coluna, _nas_margens)
from core.livro_motor import (  # noqa: F401 (reexportados)
    CONFIANCA_DA_PALAVRA_NA_TRAMA, CONFIANCA_MINIMA_DA_LINHA, CONFIANCA_MINIMA_DA_PALAVRA,
    FALHAS_DE_FAIXA_ATE_DESISTIR, FOLGA_DA_FAIXA_EM_LARGURAS, PAGINAS_SEM_RESPOSTA_ATE_DESISTIR, RE_COMECO_DE_LANCE,
    RE_GUIA_DE_SUMARIO, RE_L_QUE_E_UM, RE_LANCE_COM_ESPACO, RE_LANCE_COM_PONTO, RE_LANCE_DEPOIS_DO_CORTE,
    RE_NUMERO_PARTIDO, RE_PARENTESE_PARTIDO, RE_PONTO_ENGOLIDO, RE_RETICENCIA_CURTA, RE_RETICENCIA_PARTIDA,
    RE_SINAL_PARTIDO, SEMELHANCA_MINIMA_DA_LINHA, SOBREPOSICAO_MINIMA_DE_PALAVRA, TIPO_DE_REGIAO_POR_DOMINIO,
    TRAMA_NA_FAIXA, _binaria_da_trama, _cobertura_da_ancora, _colar_numero_de_lance, _compatibilidade_da_linha,
    _DESLIGADO_PELO_DISJUNTOR, _DetalhesDaFaixa, _disjuntor_do_motor, _dominio_da_linha, _e_token_de_notacao,
    _ler_faixa_registrando, _motor_le_a_trama, _motor_sem_ancora, _partir_prosa_colada_ao_lance, _semelhanca_de_linha,
    _sobreposicao)
from core.livro_fusao import (  # noqa: F401 (reexportados)
    _ALFABETO_DO_LANCE, _alinhar_lance, _casar_linha_ocr, _espacos_do_motor, _figurina_dentro_de_palavra,
    _fundir_por_palavra, _lance_sem_casa, _LETRAS_DE_LANCE, _lixo_da_trama, _NAO_PARTE_DEPOIS_DE, _PALAVRAS_CURTAS_OCR,
    _parece_fragmento_ocr, _partir_registro_na_coluna, _PONTUACAO_QUE_COLA, _preencher_lacunas_do_lance,
    _preservar_glifos_de_xadrez, _preservar_glifos_por_palavra, _TRACOS_DO_MOTOR)
from core.livro_correcao import (  # noqa: F401 (reexportados)
    FREQUENCIA_MINIMA_DA_JUNCAO, JUNCOES_DO_SEGMENTADOR, PONTUACAO_DE_FRASE, RE_LANCE_DESCRITIVO,
    RE_TRACO_COLADO_ANTES, RE_TRACO_COLADO_DEPOIS, REMENDOS_DE_FRASE, reparar_pela_camada, SEMELHANCA_DA_CAMADA,
    TERMOS_DA_JUNCAO, _corrigir_frases_de_prosa, _corrigir_juncoes, _corrigir_lances_descritivos, _corrigir_palavras,
    _corrigir_prosa_contextual, _espacar_traco, _FILA_CONFUNDIDA, _normalizar_prosa, _origem_de_cada_caractere,
    _pontas_casam, _RE_CONTEXTO_DE_LANCE, _transferir_inicios, _transferir_medidas, _variantes_de_juncao)


# ----------------------------------------------------------------------
# Página → caixas de texto, já sem diagrama nem respingo
# ----------------------------------------------------------------------

def _pagina_cinza(page: fitz.Page, dpi: int) -> np.ndarray:
    pix = page.get_pixmap(dpi=dpi, colorspace=fitz.csGRAY)
    return np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width)


def _linha_sobre_trama(img: np.ndarray, linha: Sequence[BoxEntry]) -> bool:
    """A linha está impressa sobre meio-tom? A mesma conta da faixa que vai
    para o motor, na faixa dos boxes — é o que a fusão pergunta quando o
    registro veio da passada de página, e não da faixa."""
    if not linha:
        return False
    topo = max(0, min(b.y1 for b in linha))
    base = min(img.shape[0], max(b.y2 for b in linha))
    x1 = max(0, min(b.x1 for b in linha))
    x2 = min(img.shape[1], max(b.x2 for b in linha))
    if base <= topo or x2 <= x1:
        return False
    _binaria, trama = _binaria_da_trama(img[topo:base, x1:x2])
    return trama


def _limpar_faixa_de_trama(faixa: np.ndarray, linha: Sequence[BoxEntry]
                           ) -> Tuple[np.ndarray, bool]:
    """Otsu e abertura 2×2 no miolo da faixa, se ela está sobre trama; e se
    está — a fusão trata a linha sobre trama de outro jeito.

    O painel de conteúdo do capítulo (Chess Evolution 1, p. 47) é texto sobre
    meio-tom, e o Tesseract lê a faixa cinza como `v Combisnag bod: medi` a
    0,14. Binarizada e sem o ponto isolado, `¥ Combining both meth` a 0,83.
    A faixa limpa continua sendo texto para o motor; a que não tem trama
    fica como está, porque a abertura come a serifa fina.
    """
    import cv2

    m = MARGEM_DA_FAIXA
    binaria, trama = _binaria_da_trama(faixa[m:-m, m:-m])
    if not trama:
        return faixa, False
    tinta = cv2.morphologyEx(binaria, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
    limpa = faixa.copy()
    limpa[m:-m, m:-m] = 255 - tinta
    return limpa, True


def _registro_da_faixa(img: np.ndarray, linha: Sequence[BoxEntry],
                       ler_faixa: Callable):
    """Lê a faixa de uma linha só e devolve o registro em coordenadas da página.

    `ler_faixa(faixa)` devolve o mesmo formato de `ler_pagina`, mas com as
    caixas relativas à faixa: o deslocamento é o canto da faixa na página. A
    faixa é a de `faixa_da_linha` — os boxes com `MARGEM` em volta —, alargada
    por `FOLGA_DA_FAIXA_EM_LARGURAS` para os dois lados. Se o motor devolver
    mais de uma linha para a faixa, fica a mais larga.

    Devolve `(texto, confiança, palavras, sobre trama?)`: o quarto é se a
    faixa foi limpa de meio-tom antes de ir ao motor (`_limpar_faixa_de_trama`),
    que é o que autoriza a fusão a confiar no motor contra a âncora. O quinto
    campo do registro — a evidência do ensemble — vai em `palavras.metadata`; o
    registro sem texto só existe para levá-la, e aí o texto sai vazio (R-21).
    """
    if not linha:
        return None
    negativa = any(getattr(b, "negativo", False) for b in linha)
    larguras = sorted(b.x2 - b.x1 for b in linha)
    # A tarja em negativo não ganha folga: os boxes da cadeia já a delimitam,
    # e a folga traria a sombra da borda dela, que invertida vira `| |`.
    folga = (0 if negativa
             else int(larguras[len(larguras) // 2] * FOLGA_DA_FAIXA_EM_LARGURAS))
    topo = max(0, min(b.y1 for b in linha))
    base = min(img.shape[0], max(b.y2 for b in linha))
    x1 = max(0, min(b.x1 for b in linha) - folga)
    x2 = min(img.shape[1], max(b.x2 for b in linha) + folga)
    if base <= topo or x2 <= x1:
        return None
    m = MARGEM_DA_FAIXA
    faixa = np.pad(img[topo:base, x1:x2], ((m, m), (m, m)), mode="constant",
                   constant_values=255)
    if negativa:
        # O cabeçalho em negativo — branco sobre preto — o motor lê mal como
        # está (`].Bolbochan` a 0,4, `W.Steinit`); invertido, é texto comum.
        # A cadeia própria já inverte o box; aqui se inverte o miolo da faixa,
        # e só ele: a margem em volta é branca, e invertida viraria uma
        # moldura preta em volta do texto.
        miolo = faixa[m:-m, m:-m]
        miolo[...] = 255 - miolo
        trama = False
    else:
        faixa, trama = _limpar_faixa_de_trama(faixa, linha)
    # A falha do motor não é tratada aqui: `extrair_pagina` embrulha o
    # `ler_faixa` em `_ler_faixa_registrando`, que a anota na página e devolve
    # `[]` — a linha fica com a âncora, e a página sabe por quê.
    devolvidos = list(ler_faixa(faixa) or [])
    registros = [r for r in devolvidos if len(r) >= 3 and str(r[0] or "").strip()]
    if not registros:
        evidencia = next((r[4] for r in devolvidos
                          if len(r) > 4 and isinstance(r[4], dict)), None)
        return None if evidencia is None else ("", 0.0, _DetalhesDaFaixa((), evidencia), trama)
    registro = max(registros, key=lambda r: r[2][2] - r[2][0])
    dx = x1 - m
    dy = topo - m
    detalhes_valores = tuple(
        (palavra, conf, (caixa[0] + dx, caixa[1] + dy, caixa[2] + dx, caixa[3] + dy))
        for palavra, conf, caixa in (d[:3] for d in (registro[3] if len(registro) > 3 else ()))
        if len(caixa) >= 4)
    detalhes = (_DetalhesDaFaixa(detalhes_valores, registro[4])
                if len(registro) > 4 and isinstance(registro[4], dict)
                else detalhes_valores)
    return str(registro[0]).strip(), float(registro[1] or 0.0), detalhes, trama


def _texto_da_linha(img: np.ndarray, linha: Sequence[BoxEntry],
                    classificar: Callable, conf_minima: float,
                    coletor: Optional[Callable] = None,
                    pagina: int = 0,
                    marcador_glifo: Optional[Callable] = None,
                    marcador_confianca: Optional[Callable] = None,
                    candidatas: Optional[Callable] = None
                    ) -> Tuple[str, int, List[Optional[float]],
                               List[Optional[float]], List[int]]:
    """
    (texto, caídos por confiança, espessura, lacuna e box de cada caractere).

    O `coletor` recebe todo caractere classificado, com a confiança junto. É
    aqui que ele entra porque é aqui que os dois dados existem juntos, e a
    função não sabe nem precisa saber o que ele faz com eles — nem sequer se
    ele vai guardar aquele.

    `marcador_confianca(indice_do_box, caractere, confiança)` recebe o mesmo
    que o coletor, box a box, **inclusive o derrubado**. É instrumento: foi
    por ele que se mediu, na página 30 do Aagaard, que a cadeia erra o lance
    com confiança (mediana 1,00 nos tokens errados) — o que descartou gatear
    uma segunda opinião pela confiança — e que o `?` e o `!` saíam como `.`
    mais um gancho derrubado a 0,2, que é o que levou à régua do pingo
    (`BoxService.FOLGA_DE_DIACRITICO`). Vai pelo índice do box, e não pela
    posição no texto, porque o texto ainda vai ser aparado e `caixas` é o que
    liga os dois.

    **A espessura sai daqui pelo mesmo motivo** (F105): é aqui que o recorte do
    glifo e o caractere que ele virou existem juntos, e a régua do negrito
    precisa dos dois — a espessura de um `.` só quer dizer alguma coisa
    comparada com a de outros `.`. A lista sai alinhada ao `texto`, caractere a
    caractere, com `None` no espaço entre palavras e no que não deu para medir.

    **O caractere derrubado por confiança não abre espaço** (F115). A régua do
    vão corria entre caixas vizinhas e não olhava se a do meio tinha produzido
    letra: um glifo derrubado entre dois vãos largos escrevia **dois** espaços,
    e um derrubado no meio da palavra partia a palavra em duas. Medido no
    Kasparov exportado, 298 parágrafos com espaço duplo; e `knight` com o `g`
    fraco saía `kni ht`, que são dois pedaços que o dicionário não conhece —
    contra `kniht`, que é uma palavra só e o reparo ainda pode alcançar.

    O vão continua sendo medido entre caixas vizinhas, que é onde ele existe;
    o que muda é **quando ele é escrito**. Enquanto nada sai, o espaço fica
    pendente, e sai uma vez só quando o próximo caractere sai. Isso mantém as
    duas leituras certas com uma régua só: o buraco no meio de `knight` não
    separa nada, e o `✝` derrubado entre duas palavras continua separando-as.

    **A lacuna sai daqui pelo mesmo motivo que a espessura** (F115): é o vão
    entre esta caixa e a anterior, em larguras medianas da linha, e é o que
    `lexico.partir_colada` precisa para achar onde faltou um espaço. Ela é
    `None` onde não dá para medir — no primeiro caractere, no espaço entre
    palavras, e depois de uma caixa que não produziu letra —, e `0,0` dentro de
    uma ligadura, onde não há vão porque as duas letras saem do mesmo box.

    **O normalizador não decide nada, e é bom que não decida.** As três
    condições de `partir_colada` comparam as lacunas de *dentro da mesma
    palavra* umas com as outras, então dividir todas pela mesma largura não muda
    resposta nenhuma. Ele está aqui para o número ser legível e comparável com o
    que a F9.1 mediu (0,18–0,50 no corte contra 0,00–0,27 fora dele), e é a
    mediana da linha pela mesma razão que a régua do espaço é (F107).

    **E o box de cada caractere, que é o que `lexico.reparar` chama de
    `simbolos`** (F115). O par `(caractere, índice do box)` é o contrato dele, e
    ele existe porque **um box não vale um caractere**: a ligadura traz dois, e o
    derrubado por confiança não traz nenhum. Só aqui essa conta é conhecida. O
    índice é dentro de `linha`, e quem quiser o da página converte — é o que o
    `extrair_pagina` faz, porque a régua do box largo é da página inteira.
    O espaço inserido não veio de box nenhum, e leva `-1`.

    **Com `candidatas`, a caixa é decidida pela linha inteira** (F112). A rede
    lê cada recorte esticado em 32×32 e não tem como separar `s` de `S`; a
    linha tem. `candidatas(recorte, k)` é o top-k da rede, e
    `geometria_da_linha.podar` o consulta só para o box cuja leitura não cabe
    no corpo que a linha votou — por isso a linha é classificada inteira
    **antes** de ser montada, e o coletor, o marcador e o piso de confiança
    recebem a leitura já podada. Sem `candidatas`, nada muda.
    """
    # A régua do espaço é do `diagrama` e é uma só (F107) — ver
    # `limiar_de_espaco`. Ela mede o vão contra o **vão típico desta linha**, e
    # não contra a largura de tinta: largura de tinta muda com o alfabeto sem
    # que o espacejamento mude junto, e era isso que partia `2011` em `20 1 1`.
    limiar = diagrama.limiar_de_espaco(linha)
    largura = float(np.median([b.x2 - b.x1 for b in linha])) if linha else 1.0
    largura = largura or 1.0
    recortes = [vertical.recorte_de_pe(img, b) for b in linha]
    leituras = [classificar(recorte) if recorte.size else ("", 0.0)
                for recorte in recortes]
    if candidatas is not None:
        for i, troca in geometria_da_linha.podar(
                linha, recortes, leituras, candidatas,
                limiar_de_espaco=limiar,
                limiar_de_confirmacao=conf_minima).items():
            leituras[i] = troca
    for i, troca in traco.soltos(linha, leituras, conf_minima).items():
        leituras[i] = troca
    partes, fracos = [], 0
    pesos: List[Optional[float]] = []
    lacunas: List[Optional[float]] = []
    caixas: List[int] = []
    pendente = False
    # Alguma caixa entre a última que escreveu e esta não escreveu nada: a
    # lacuna atravessa um buraco e deixa de ser a distância entre dois vizinhos.
    saltou = False
    for i, b in enumerate(linha):
        recorte = recortes[i]
        char, conf = leituras[i]
        # O coletor recebe **tudo** que foi classificado, e ele é que decide o
        # que guardar. Filtrar aqui prendia a coleta ao piso de confiança, e há
        # revisão que quer o contrário: a pasta cheia de acertos com alguns
        # intrusos, que é como se acha erro batendo o olho.
        if char and coletor is not None:
            coletor(recorte, char, conf, pagina)
        if marcador_confianca is not None:
            marcador_confianca(i, notacao.normalizar_saida(char or ""), conf)
        if char and conf < conf_minima:
            char, fracos = "", fracos + 1
        if i and b.x1 - linha[i - 1].x2 > limiar:
            pendente = True
        # **Depois do coletor, e antes do texto.** A base de treino guarda o
        # recorte sob a classe que o modelo emitiu — é ela que ensina o modelo —,
        # e o livro recebe o que a classe significa: o `✝` do xeque sai `+`, e
        # uma busca por `Nxe4+` passa a achar a página. Ver `notacao`.
        saida = notacao.normalizar_saida(char or "")
        if not saida:
            saltou = True
            continue
        if pendente:
            partes.append(" ")
            pesos.append(None)
            lacunas.append(None)
            caixas.append(-1)
            pendente = False
        vao = (None if i == 0 or saltou
               else (b.x1 - linha[i - 1].x2) / largura)
        if marcador_glifo is not None:
            inicio_saida = len("".join(partes))
            for deslocamento, simbolo in enumerate(saida):
                if simbolo in GLIFOS_DE_XADREZ:
                    marcador_glifo(inicio_saida + deslocamento,
                                   (b.x1 + b.x2) / 2.0, simbolo)
        partes.append(saida)
        # Um por caractere **do que saiu**, e não do que entrou: um sinônimo de
        # saída pode ter mais de um caractere. É o que mantém as listas
        # alinhadas ao texto.
        pesos.extend([negrito.espessura(recorte)] * len(saida))
        lacunas.extend([vao] + [0.0] * (len(saida) - 1))
        caixas.extend([i] * len(saida))
        saltou = False
    texto = "".join(partes)
    # O `strip` do texto tem de acontecer nos quatro, ou o alinhamento se perde
    # logo na primeira linha que comece com espaço.
    inicio = len(texto) - len(texto.lstrip())
    fim = len(texto.rstrip())
    return (texto[inicio:fim], fracos, pesos[inicio:fim],
            lacunas[inicio:fim], caixas[inicio:fim])


def _reparar_texto(texto: str, pesos: List[Optional[float]],
                   lacunas: List[Optional[float]], caixas: Sequence[int],
                   largos, lex, provar
                   ) -> Tuple[str, List[Optional[float]],
                              List[Optional[float]], int]:
    """
    A palavra que a colagem estragou, corrigida pelo dicionário (F115).

    **É o quarto e último reparo da lista da F109 §4.1, e o único que precisava
    de duas coisas que só existem aqui**: o box de cada caractere, para saber o
    que veio de um box largo demais para um glifo, e a imagem, para a prova
    visual poder olhar o papel.

    `lexico.reparar` apaga o que veio do box largo, ancora no resto e procura no
    dicionário uma palavra naquele molde: `Dmamic` vira `D` + máscara + `amic`,
    e só `dynamic` cabe. **A prova da F69 é obrigatória aqui**, e o `provar` é
    quem a traz: sem ela o reparo escolhe por comprimento, e a F66 mediu 62,5%
    de precisão — inaceitável para algo que reescreve o texto em silêncio. Com
    ela, a nota separa o que está desenhado no papel do que não está.

    **A palavra sem box largo nem chega a ser perguntada.** É o caso da imensa
    maioria, e pular antes de consultar o dicionário é o que faz o reparo caber
    num livro inteiro.

    O texto pode mudar de comprimento — `Dmamic` tem seis letras e `Dynamic`
    tem sete. Quando muda, a espessura e a lacuna do trecho saem: elas foram
    medidas sobre os glifos que estavam lá, e não sobre os que passaram a
    estar. Quando não muda, ficam — e o negrito da palavra reparada sobrevive.
    """
    trocas: List[Tuple[int, int, str]] = []
    for achado in re.finditer(r"\S+", texto):
        inicio, fim = achado.span()
        pedaco = achado.group(0)
        if notacao.parece_lance(pedaco):
            continue
        simbolos = [(texto[i], caixas[i]) for i in range(inicio, fim)]
        if not any(i in largos for _c, i in simbolos):
            continue
        reparo = lexico.reparar(simbolos, largos, lex, provar)
        if reparo is None:
            continue
        _nuc, desloc = lexico.nucleo(pedaco)
        trocas.append((inicio + desloc,
                       inicio + desloc + len(reparo.palavra),
                       reparo.corrigida))

    if not trocas:
        return texto, pesos, lacunas, 0

    partes: List[str] = []
    novos: List[Optional[float]] = []
    novas: List[Optional[float]] = []
    anterior = 0
    for inicio, fim, corrigida in trocas:
        partes.append(texto[anterior:inicio])
        novos.extend(pesos[anterior:inicio])
        novas.extend(lacunas[anterior:inicio])
        partes.append(corrigida)
        if len(corrigida) == fim - inicio:
            novos.extend(pesos[inicio:fim])
            novas.extend(lacunas[inicio:fim])
        else:
            novos.extend([None] * len(corrigida))
            novas.extend([None] * len(corrigida))
        anterior = fim
    partes.append(texto[anterior:])
    novos.extend(pesos[anterior:])
    novas.extend(lacunas[anterior:])
    return "".join(partes), novos, novas, len(trocas)


def _tabela_da_pagina(img: np.ndarray, boxes: Sequence[BoxEntry],
                      classificar: Callable, conf_minima: float,
                      coletor, numero: int, leitor: Optional[Callable] = None):
    """
    `(Tabela, boxes consumidos, topo, fracos)` — ou `None`, se não há tabela.

    `leitor(linha, rotulo) -> (texto, derrubados)` lê cada linha de célula no
    lugar de `_texto_da_linha`: é o `ler_celula` de `extrair_pagina`, que
    passa a célula pelo motor como passa a linha de prosa. Sem ele a célula
    é só da cadeia, como era.

    **A marca diz onde olhar, e a grade decide.** Os boxes vêm marcados de
    dentro de uma moldura (F71), mas moldura não é tabela: o painel de pontuação
    da F11 vem marcado igual e não tem grade nenhuma. Sem duas linhas e duas
    colunas de réguas, devolve `None` e o conteúdo segue o caminho de sempre —
    parágrafos, como saía antes desta fase.

    **Uma moldura por página.** Duas tabelas na mesma página entrariam no mesmo
    retângulo envolvente e sairiam como uma só, embaralhada; não há caso no
    material medido, e o preço de errar seria alto demais para adivinhar.
    """
    de_moldura = [b for b in boxes if getattr(b, "moldura", False)]
    if not de_moldura:
        return None

    regiao = (min(b.x1 for b in de_moldura), min(b.y1 for b in de_moldura),
              max(b.x2 for b in de_moldura), max(b.y2 for b in de_moldura))
    horizontais, verticais = _grade(img, regiao)
    filas, colunas = _celulas(horizontais), _celulas(verticais)
    if len(filas) < 2 or len(colunas) < 2:
        return None

    # **O que está dentro do retângulo da tabela é da tabela**, marcado ou
    # não. A marca vem de `trama.glifos`, que só aceita componente com altura
    # de caractere (`ALTURA_GLIFO`): os dois pontos e as reticências das
    # células da página 236 do Nunn ficam abaixo dela, não recebem a marca e
    # sobravam na página — saíam depois da tabela como linhas de `: : :` e
    # `... ... ...`, e as células saíam `W Win (1 ♖e1!)` sem o `:` e sem o
    # `1...`. Uma moldura por página, então o retângulo é a régua.
    x1, y1, x2, y2 = regiao
    de_moldura = [b for b in boxes
                  if getattr(b, "moldura", False)
                  or (x1 <= (b.x1 + b.x2) / 2 <= x2
                      and y1 <= (b.y1 + b.y2) / 2 <= y2)]

    # **O box em cima da régua é a régua**, e a tabela o consome sem ler: nem
    # é conteúdo da célula, nem pode sobrar para virar linha da página.
    alturas = sorted(b.y2 - b.y1 for b in de_moldura)
    tipica = alturas[len(alturas) // 2]
    usados: List[BoxEntry] = [b for b in de_moldura
                              if _em_cima_da_regua(b, horizontais, verticais, tipica)]
    reguas = {id(b) for b in usados}
    de_moldura = [b for b in de_moldura if id(b) not in reguas]

    matriz: List[List[str]] = []
    fracos = 0
    for i, (ya, yz) in enumerate(filas):
        fila: List[str] = []
        for j, (xa, xz) in enumerate(colunas):
            dentro = [b for b in de_moldura
                      if ya <= (b.y1 + b.y2) / 2 <= yz
                      and xa <= (b.x1 + b.x2) / 2 <= xz]
            usados.extend(dentro)
            partes = []
            # **`_agrupar_em_linhas`, e não a ordem de leitura da página.**
            # Aquela procura colunas, e dentro de uma célula acha: duas linhas
            # curtas deixam um vão vertical que passa por calha, e a célula sai
            # lida coluna a coluna. Medido na página 236 do Nunn, a primeira
            # célula saía `w win ( 1 B Draw ( l ♖e 1` — as duas linhas
            # intercaladas. Célula se lê linha a linha, sempre.
            for k, sub in enumerate(quebrar_em_linhas(
                    BoxService._agrupar_em_linhas(dentro))):
                # A célula não leva peso: a tabela sai como `Tabela`, e nem o
                # EPUB nem o DOCX marcam negrito dentro de célula (F105).
                if leitor is not None:
                    texto, n = leitor(sub, f"t{i}c{j}l{k}")
                else:
                    texto, n, _pesos, _lac, _cx = _texto_da_linha(
                        img, sub, classificar, conf_minima, coletor, numero)
                fracos += n
                if texto:
                    partes.append(texto)
            # Uma linha da célula por linha de texto (PD-03), e não um espaço.
            fila.append("\n".join(partes))
        matriz.append(fila)

    if not any(c for fila in matriz for c in fila):
        return None
    return Tabela(matriz), usados, regiao[1], fracos


#: A detecção de capítulo pela altura está **desligada**, e foi medida (F111).
#:
#: O sinal existe: no Yusupov o título tem 1,78 vezes o corpo, e a régua acha
#: as páginas certas — Contents, Preface, Exercises, Solutions, Scoring. Mas
#: o que ela devolve é o que o OCR lê num corpo de exibição, e isso é
#: `S()lut1.()ns` e `Sc0r1.n`: o `o` vira `()` e o `i` vira `1.`, que é a
#: família A da F109 em glifo grande. Com a régua de letras, sobram 20 títulos
#: em 264 páginas e metade é `fyu scred less` — a caixa de pontuação em corpo
#: maior. E no Aagaard o título de capítulo tem **1,27** vezes o corpo (`A
#: sneak preview`, pela camada de texto), abaixo de qualquer régua que não
#: inunde.
#:
#: A camada de texto do PDF traz os dois — o corpo em pontos e o texto limpo —
#: e por isso o capítulo é da F110, onde ele é exato e barato. Aqui fica o
#: mecanismo (`Paragrafo.nivel`, o `<h1>`, o sumário por capítulo) e a régua,
#: para `medir_prosa.py --capitulos` poder refazer a tabela.
DETECTAR_CAPITULOS = False


def _paragrafo_de(linhas: Sequence[Linha],
                  lex: Optional["lexico.Lexico"] = None,
                  altura_de_referencia: Optional[float] = None,
                  idioma: str = "en") -> Paragrafo:
    """
    As linhas de um parágrafo, juntas — texto e espessuras no mesmo passo.

    `altura_de_referencia` é a altura de glifo da coluna, e é o que decide se
    a linha é **título de capítulo** (F111): a que passa de
    `TITULO_POR_ALTURA` vezes ela sai com `titulo=True, nivel=1`.

    **O vetor de espessuras tem de ficar alinhado ao texto** (F105), e o espaço
    que junta duas linhas conta como caractere: sem o `nan` dele, a primeira
    quebra de linha do parágrafo deslocaria toda a medida do resto em um.

    **É aqui que o dicionário entra, e não na linha** (F115). A F108 o ligou em
    `extrair_pagina`, uma linha de cada vez, e ali metade das palavras que ele
    existe para consertar ainda não existe: a que o hífen partiu no fim da linha
    não está inteira em lado nenhum. Subir os reparos para o parágrafo é o que
    os põe sobre a palavra que o livro imprimiu, e não sobre o pedaço que coube
    na linha.

    **Dois dos três reparos correm aqui, e o terceiro não pode.** Juntar o hífen
    e arrumar a caixa decidem-se com a palavra na mão; partir o que está colado
    decide-se com o **livro** na mão, e por isso `partir_coladas` é uma passada
    à parte — ver lá. É a mesma separação que a F105 faz com o negrito: o que dá
    para medir na página mede-se aqui, e o que precisa de tudo espera.
    """
    textos = [linha.texto for linha in linhas]
    pesos = [list(linha.pesos) if linha.pesos is not None else [None] * len(linha.texto)
             for linha in linhas]
    lacunas = [list(linha.lacunas) if linha.lacunas is not None
               else [None] * len(linha.texto) for linha in linhas]
    juntas = _juntar_no_hifen(textos, pesos, lacunas, lex)

    partes: List[str] = []
    todos: List[Optional[float]] = []
    vaos: List[Optional[float]] = []
    inicios: List[int] = []
    for i, t in enumerate(textos):
        if i and not juntas[i - 1]:
            partes.append(" ")
            todos.append(None)
            vaos.append(None)
        inicios.append(len(todos))
        partes.append(t)
        todos.extend(pesos[i])
        vaos.extend(lacunas[i])
    texto = "".join(partes)

    if lex is not None:
        arrumado = lexico.arrumar_caixa(texto, lex)
        # **O contrato de `arrumar_caixa` é sair do mesmo comprimento**, e é
        # dele que o vetor de espessuras depende. Conferir custa a comparação
        # de dois inteiros e evita que uma mudança lá desligue o negrito daqui
        # em silêncio: `negrito.marcar` pula o parágrafo cujo vetor não bate
        # com o texto, e pular não deixa rastro nenhum.
        if len(arrumado) == len(texto):
            texto = arrumado

    # Algumas deformações só aparecem quando a palavra seguinte chega na linha
    # impressa seguinte; nesta altura o parágrafo já tem o contexto completo.
    corrigido = _corrigir_frases_de_prosa(texto, idioma)
    if corrigido != texto:
        # O texto e as medidas andam juntos (RG-15, R-22): `Blackhasto move` ganhava dois
        # espaços e as espessuras ficavam para trás, e o negrito pulava o parágrafo.
        todos, vaos = _transferir_medidas(texto, corrigido, todos, vaos)
        inicios = _transferir_inicios(texto, corrigido, inicios)
        texto = corrigido

    capitulo = DETECTAR_CAPITULOS and _e_titulo(linhas, altura_de_referencia)
    return Paragrafo(texto, titulo=capitulo, nivel=1 if capitulo else 2,
                     pesos=negrito.vetor(todos),
                     lacunas=negrito.vetor(vaos),
                      topo=min(linha.topo for linha in linhas),
                      pe=max(linha.topo + linha.altura for linha in linhas),
                     inicios=inicios,
                     registros=[-1 if linha.registro is None else linha.registro
                                for linha in linhas])


def _cortes_do_paragrafo(bloco: Paragrafo, lex: "lexico.Lexico",
                         visto: dict) -> List[int]:
    """Onde este parágrafo perdeu um espaço. Índices no `texto`, em ordem."""
    cortes: List[int] = []
    lacunas = bloco.lacunas
    if lacunas is None or len(lacunas) != len(bloco.texto):
        return cortes
    for achado in re.finditer(r"\S+", bloco.texto):
        pedaco = achado.group(0)
        if notacao.parece_lance(pedaco):
            continue
        nuc, desloc = lexico.nucleo(pedaco)
        if len(nuc) < 2 * lexico.MIN_PARTE:
            continue
        base = achado.start() + desloc
        fatia = [lacunas[i] for i in range(base + 1, base + len(nuc))]
        # Lacuna que não foi medida — caixa perdida por confiança no meio da
        # palavra, ou a junção que o hífen acabou de fazer. A terceira condição
        # de `partir_colada` compararia contra um número que ninguém mediu.
        if len(fatia) != len(nuc) - 1 or any(isnan(v) for v in fatia):
            continue
        corte = lexico.partir_colada(nuc, fatia, lex)
        if not corte:
            continue
        esquerda, direita = nuc[:corte].lower(), nuc[corte:].lower()
        if min(visto.get(esquerda, 0),
               visto.get(direita, 0)) < VISTAS_PARA_CORTAR:
            continue
        cortes.append(base + corte)
    return cortes


def partir_coladas(paginas: Sequence["PaginaExtraida"],
                   lex: Optional["lexico.Lexico"]) -> int:
    """
    Põe o espaço que a segmentação perdeu — `ofthe` vira `of the`. Devolve
    quantos (F115).

    **`lexico.partir_colada` é o terceiro dos reparos que a F109 §4.1 listou**,
    e o último a ganhar chamador em produção. Ele foi medido em 7 de 7 junções
    reais e traz três condições: a palavra não pode estar no dicionário, tem de
    partir em **duas** palavras que estão, e a lacuna no ponto de corte tem de
    ser a **maior de dentro da palavra**.

    **As três foram medidas sobre texto rotulado, e o OCR traz uma população que
    elas nunca viram.** Na verdade rotulada o único defeito é o espaço que
    faltou; na saída do modelo há `fering`, `fmnt` e `Wncura`, que também
    decompõem em duas palavras da lista. Daí o quarto portão desta função — o
    vocabulário do material —, e daí ela ser uma passada à parte: ele só existe
    depois de o livro inteiro estar lido. Ver `VISTAS_PARA_CORTAR`.

    **É o molde do `negrito.marcar`, e pela mesma razão** (F105): o
    `extrair_pagina` chama com a página que acabou de ler, que é o melhor que dá
    para fazer quando só há uma, e o `extrair` chama com todas — e é essa que
    vale. A operação é idempotente: o que já foi partido está no dicionário, e a
    primeira condição o recusa.
    """
    if lex is None or lex.vazio:
        return 0
    visto = vocabulario(paginas, lex)
    total = 0
    for pagina in paginas:
        for bloco in pagina.blocos:
            if not isinstance(bloco, Paragrafo):
                continue
            cortes = _cortes_do_paragrafo(bloco, lex, visto)
            if not cortes:
                continue
            partes, pesos, lacunas = [], [], []
            anterior = 0
            for corte in cortes:
                partes.append(bloco.texto[anterior:corte])
                pesos.extend(bloco.pesos[anterior:corte])
                lacunas.extend(bloco.lacunas[anterior:corte])
                # O espaço que entra não tem espessura nem lacuna medidas: ele
                # não estava na página, e é justamente essa a queixa.
                partes.append(" ")
                pesos.append(nan)
                lacunas.append(nan)
                anterior = corte
            partes.append(bloco.texto[anterior:])
            pesos.extend(bloco.pesos[anterior:])
            lacunas.extend(bloco.lacunas[anterior:])
            bloco.texto = "".join(partes)
            bloco.pesos = negrito.vetor(pesos)
            bloco.lacunas = negrito.vetor(lacunas)
            # Cada espaço que entrou empurra a linha impressa que começa nele ou depois
            # (RG-15, R-22), e o trecho marcado.
            bloco.inicios = [_empurrado(i, cortes) for i in bloco.inicios]
            bloco.negrito = [(_empurrado(a, cortes), _empurrado(z - 1, cortes) + 1)
                             for a, z in bloco.negrito]
            pagina.cortes += len(cortes)
            total += len(cortes)
    return total


def _agrupar_em_paragrafos(linhas: Sequence[Linha],
                           metricas: Optional[dict] = None,
                           lex: Optional["lexico.Lexico"] = None,
                           idioma: str = "en") -> List[Paragrafo]:
    """
    Linhas → parágrafos.

    Abre parágrafo no recuo da primeira linha, no salto vertical e na troca de
    coluna. As três regras juntas porque nenhuma sozinha cobre este livro: a
    prosa usa recuo, a notação em negrito entre parágrafos usa espaço em branco,
    e nenhuma das duas vê o fim da coluna — lá o salto vertical é **negativo**,
    porque a leitura volta ao topo da página.

    **As duas primeiras medem em passos de linha, e não em alturas de glifo**
    (F103). Era altura de glifo, e com isso o salto abria parágrafo em 99,3% das
    linhas de um livro de 898 páginas — cada linha impressa virava um parágrafo,
    em todos os livros que este projeto já exportou. O porquê está no
    `SALTO_DE_PARAGRAFO`.

    `metricas` vem do `_metricas_por_coluna` da página inteira; sem ela, sai
    destas linhas mesmo, que é o que serve a quem chama com a página toda.

    `lex` desce para o `_paragrafo_de`, que é onde os reparos do dicionário
    acontecem (F115). Sem ele o parágrafo sai como as linhas o escreveram.
    """
    if not linhas:
        return []
    if metricas is None:
        metricas = _metricas_por_coluna(linhas)

    def referencia(grupo: Sequence[Linha]) -> Optional[float]:
        """A altura de glifo da coluna destas linhas — a régua do título."""
        medida = metricas.get(grupo[0].coluna)
        return float(medida[1]) if medida else None

    paragrafos: List[Paragrafo] = []
    atual: List[Linha] = []
    anterior: Optional[Linha] = None
    for linha in linhas:
        altura_solta = linha.altura or 1
        margem, _altura, passo = metricas.get(
            linha.coluna,
            (linha.esquerda, altura_solta,
             max(1, int(altura_solta * PASSO_POR_ALTURA))))
        trocou = anterior is not None and linha.coluna != anterior.coluna
        recuou = linha.esquerda > margem + passo * RECUO_DE_PARAGRAFO
        saltou = (anterior is not None and not trocou
                  and linha.topo - anterior.topo
                  > passo * (1 + SALTO_DE_PARAGRAFO))
        if atual and (recuou or saltou or trocou):
            paragrafos.append(_paragrafo_de(atual, lex, referencia(atual), idioma))
            atual = []
        atual.append(linha)
        anterior = linha
    if atual:
        paragrafos.append(_paragrafo_de(atual, lex, referencia(atual), idioma))
    return paragrafos


def _faixa_em_texto(img: np.ndarray, d: Diagrama, classificar: Callable,
                    conf_minima: float, coletor: Optional[Callable],
                    numero: int, candidatas: Optional[Callable] = None
                    ) -> Tuple[Optional[Paragrafo], str]:
    """
    O cabeçalho do diagrama lido como texto, ou `None` se não deu para ler, e os
    símbolos do lado a jogar (`△`, `▼`) que há nele.

    **Uma letra fraca já manda a faixa de volta para a imagem**, e é mais
    severo que o resto do livro de propósito: na prosa, um caractere derrubado
    por confiança deixa um buraco no meio de uma frase que o leitor remonta
    sozinho; aqui a faixa inteira tem quatro ou cinco caracteres — `➤ Ex. 22-1
    ◀ ★★ ▼` —, e um buraco nela é o número do exercício, que é justamente o que
    alguém procuraria.

    **O símbolo do lado não cai com o texto** (PD-45, a mesma regra da PD-44 na
    `diagrama._texto_das_marcas`): lido com firmeza, o `▼` diz de quem é a vez sem
    depender do número ao lado. Serve só ao lado, e a faixa continua saindo como
    imagem.

    Sai como `titulo` porque é isso que ela é: no EPUB vira `<h2>` e no DOCX,
    `Heading 2`. O leitor ganha um sumário navegável de graça.
    """
    simbolos: List[str] = []

    def guardar(_indice: int, char: str, conf: float) -> None:
        if char in lado_jogar.SIMBOLOS_DO_LADO and conf >= conf_minima:
            simbolos.append(char)

    partes, legivel = [], True
    for linha in quebrar_em_linhas(d.caixas_da_faixa):
        texto, fracos, _p, _l, _c = _texto_da_linha(img, linha, classificar,
                                                conf_minima, coletor, numero,
                                                marcador_confianca=guardar,
                                                candidatas=candidatas)
        legivel = legivel and bool(texto) and not fracos
        partes.append(texto)
    faixa = Paragrafo(" ".join(partes), titulo=True) if partes and legivel else None
    return faixa, "".join(simbolos)


def _ler_linha(img: np.ndarray, linha: Sequence[BoxEntry], classificar: Callable,
               conf_minima: float, coletor, numero: int, *, rotulo, ordem: int,
               roteador: OCRRouter, registros_ocr, usados_ocr: set,
               ler_faixa: Optional[Callable], fusao: str, idioma_ocr: str,
               candidatas: Optional[Callable] = None,
               lex: Optional["lexico.Lexico"] = None,
               colunas: Sequence[Tuple[int, int]] = (),
               tabuleiros: Sequence[Tuple[int, int, int, int]] = ()):
    """Uma linha lida pela cadeia própria e, quando o roteador manda, pelo motor.

    É o corpo do laço de `extrair_pagina`, e saiu dele para a célula da
    tabela passar pelo mesmo caminho (`_tabela_da_pagina`, `leitor`): a
    cadeia lê `W:Win(1 ♖e1!)` e `W:W1n(1 ♖d1!)` nas células do Nunn, e o
    motor tem `W:`, `Win` e `(1` a 0,9 no mesmo lugar. Devolve `(texto,
    derrubados, pesos, lacunas, caixas, origem, domínio, registro)` — o
    registro é o do roteamento, sem o `texto` final, que quem chama ainda
    pode mudar (fragmento, correção direta, reparo de colagem).

    `rotulo` identifica a região no roteador (`l3` na página, `t1c2l0` na
    tabela — fila, coluna e linha da célula); `ordem` é a posição de leitura,
    e é o `linha` do registro.

    Com `colunas` e `tabuleiros`, o registro da página que atravessa a calha entra só com a parte
    desta linha, e o resto volta a `registros_ocr` para a coluna vizinha (`_partir_registro_na_coluna`).
    """
    glifos_linha: List[Tuple[int, float, str]] = []
    texto, n, pesos, vaos, caixas = _texto_da_linha(
        img, linha, classificar, conf_minima, coletor, numero,
        lambda posicao, centro_x, glifo: glifos_linha.append(
            (posicao, centro_x, glifo)),
        candidatas=candidatas)
    texto, pesos, vaos, caixas = _colar_numero_de_lance(texto, pesos, vaos, caixas)
    texto, pesos, vaos, caixas = _partir_prosa_colada_ao_lance(
        texto, pesos, vaos, caixas)
    ancora = texto
    # O roteador da OCR-11 decide pelo domínio da âncora: a linha só de
    # lances fica com a cadeia própria e nem paga o motor; a de prosa ou
    # mista vai para a fusão. A de domínio desconhecido só paga o motor
    # quando a âncora está fraca — perdeu caractere por confiança —, que era
    # a regra do `HybridOCRPipeline` da OCR-12 para o mesmo caso (o módulo
    # saiu na poda de 2026-09-23; a regra ficou aqui).
    dominio = _dominio_da_linha(texto)
    decisao_bbox = (min(b.x1 for b in linha), min(b.y1 for b in linha),
                    max(b.x2 for b in linha), max(b.y2 for b in linha))
    decisao = roteador.decide(RegionResult(
        id=f"p{numero}-{rotulo}",
        type=TIPO_DE_REGIAO_POR_DOMINIO[dominio], order=ordem,
        confidence=1.0, bbox=decisao_bbox))
    quer_contexto = (decisao.primary == "line"
                     or (dominio == "unknown" and n > 0))
    # A linha só de lances não troca nada pelo motor, mas o box que a
    # cadeia derrubou dentro de um lance é preenchido pelo que o motor
    # leu ali (`_fundir_por_palavra(so_lacunas=True)`) — só quando há
    # box derrubado, e só com o registro que a página já tem.
    so_lacunas = (not quer_contexto and dominio == "notation" and n > 0
                  and fusao == "palavra")
    origem = "glyph"
    texto_ocr, confianca_ocr, semelhanca = "", 0.0, None
    detalhes_ocr: tuple = ()
    estatisticas: dict = {}
    compativel = trama = False
    # A linha em negativo não usa o registro da página: o motor leu a
    # faixa preta como estava, e o que saiu é fraco ou errado. Ela vai
    # direto para a faixa invertida, abaixo.
    negativa = any(getattr(b, "negativo", False) for b in linha)
    casamento = (_casar_linha_ocr(linha, registros_ocr, usados_ocr)
                 if registros_ocr and not negativa else None)
    if casamento is not None:
        indice_ocr, texto_ocr, confianca_ocr = casamento
        da_linha, resto_ocr = _partir_registro_na_coluna(
            registros_ocr[indice_ocr], linha, colunas, tabuleiros)
        if resto_ocr is not None:
            texto_ocr, confianca_ocr = da_linha[:2]
            estatisticas["palavras_de_outra_coluna"] = len(resto_ocr[3])
        detalhes_ocr = da_linha[3] if len(da_linha) > 3 else ()
        semelhanca, compativel = _compatibilidade_da_linha(
            texto, texto_ocr, confianca_ocr, detalhes_ocr, fusao)
        if (quer_contexto or so_lacunas) and compativel:
            # O registro só é consumido quando é aceito: o rejeitado pode
            # ser a linha de baixo — o Tesseract às vezes devolve duas
            # linhas impressas num registro só, e ele casa primeiro com a
            # de cima, que o recusa pela semelhança.
            usados_ocr.add(indice_ocr)
            if resto_ocr is not None:
                registros_ocr.append(resto_ocr)
    if quer_contexto and not compativel and ler_faixa is not None:
        # A passada de página não devolveu esta linha (ou devolveu a
        # errada): o motor lê a faixa dela sozinha. Só aqui, e não em toda
        # linha, porque é uma chamada de processo por faixa.
        faixa = _registro_da_faixa(img, linha, ler_faixa)
        if faixa is not None:
            evidencia_ensemble = getattr(faixa[2], "metadata", None)
            if evidencia_ensemble:
                estatisticas["ensemble"] = evidencia_ensemble
        if faixa is not None and faixa[0]:
            texto_ocr, confianca_ocr, detalhes_ocr, trama = faixa
            semelhanca, compativel = _compatibilidade_da_linha(
                texto, texto_ocr, confianca_ocr, detalhes_ocr, fusao,
                trama=trama)
            estatisticas["faixa"] = True
    elif (quer_contexto and compativel and fusao == "palavra"
            and any(_lance_sem_casa(t) for t in texto.split())):
        # O registro veio da passada de página, e a âncora tem a figurina
        # sem casa: se a linha está sobre trama, ela é um ponto — e é a
        # única coisa que a trama muda na fusão, então só se mede aqui.
        trama = _linha_sobre_trama(img, linha)
    if trama:
        estatisticas["trama"] = True
    if so_lacunas and compativel and detalhes_ocr:
        novo_texto, contas = _fundir_por_palavra(
            texto, caixas, linha, detalhes_ocr, so_lacunas=True)
        estatisticas.update(contas)
        if novo_texto and novo_texto != texto:
            pesos, vaos = _transferir_medidas(texto, novo_texto, pesos, vaos)
            texto = novo_texto
            origem = "lacunas"
    elif quer_contexto and compativel:
        if fusao == "palavra" and detalhes_ocr:
            novo_texto, contas = _fundir_por_palavra(
                texto, caixas, linha, detalhes_ocr, trama=trama, lex=lex, idioma=idioma_ocr)
            estatisticas.update(contas)
            origem = "fusao"
        else:
            # Sem as palavras do motor (um `ler_pagina` sem detalhes) só
            # dá para trocar a linha inteira.
            if estatisticas.get("faixa") and ancora.strip():
                # A faixa lida sem caixa de palavra (PD-40): a divisão e os
                # lances são da âncora, e as peças já vêm com eles.
                from core.consenso import na_divisao_da_ancora
                novo_texto = na_divisao_da_ancora(ancora, texto_ocr)
            else:
                novo_texto = _preservar_glifos_por_palavra(
                    texto, texto_ocr, glifos_linha, detalhes_ocr)
            origem = "line"
        if novo_texto:
            novo_texto = _corrigir_prosa_contextual(novo_texto, idioma_ocr)
            pesos, vaos = _transferir_medidas(texto, novo_texto,
                                               pesos, vaos)
            texto = novo_texto
        else:
            origem = "glyph"
    # A `caixa` é a da linha na página (pixels da imagem lida): é por ela
    # que a fila de revisão recorta a linha para mostrar ao lado das duas
    # leituras — o registro sem ela dizia o que foi lido, e não onde.
    registro = {"linha": ordem, "dominio": dominio,
                "primario": decisao.primary, "motivo": decisao.reason,
                "fonte": origem, "ancora": ancora, "linha_ocr": texto_ocr,
                "confianca_ocr": confianca_ocr, "semelhanca": semelhanca,
                "descartados": n, "caixa": [int(v) for v in decisao_bbox],
                **estatisticas}
    return texto, n, pesos, vaos, caixas, origem, dominio, registro


def extrair_pagina(page: fitz.Page, classificar: Callable, *, numero: int = 0,
                   dpi: int = 300, conf_minima: float = CONF_MINIMA,
                   dpi_figura: int = DPI_FIGURA,
                   coletor: Optional[Callable] = None,
                   ler_pagina: Optional[Callable] = None,
                   ler_faixa: Optional[Callable] = None,
                   idioma_ocr: str = "en",
                   fusao: str = "palavra",
                   diagramas: str = "render", coordenadas=False,
                   fonte: str = render_diagrama.FONTE_PADRAO,
                   lado_do_diagrama: int = render_diagrama.LADO_PADRAO,
                   moldura=render_diagrama.MOLDURA_PADRAO,
                   cantos: str = render_diagrama.CANTO_PADRAO,
                   lex: Optional["lexico.Lexico"] = None,
                   probabilidade: Optional[Callable] = None,
                   candidatas: Optional[Callable] = None,
                   leitura_candidata: bool = False,
                   observar_linhas: Optional[Callable] = None
                   ) -> PaginaExtraida:
    """
    Uma página do PDF vira parágrafos e figuras, lendo só a imagem.

    `ler_pagina(img)` é o motor contextual — o Tesseract de página inteira,
    uma chamada por página —, e `fusao` diz como a leitura dele entra na
    linha: `"palavra"` (o padrão) guarda o lance da âncora e toma a prosa do
    motor, token a token; `"linha"` é o modo anterior, em que a linha inteira
    do motor substituía a âncora e as figurinas eram repostas por coordenada.
    O segundo existe para o A/B medir o primeiro contra ele. Sem `ler_pagina`
    a página é lida só pela cadeia própria, que é o modo de antes dos dois.
    `ler_faixa(faixa)` é o fallback para a linha que a passada de página não
    devolveu: lê a faixa dela sozinha, e só dela.

    As figuras entram na ordem pela altura em que o diagrama está na página, e
    não todas no fim: um diagrama que fica no meio da coluna tem texto antes e
    depois dele, e jogá-lo para o fim desmancha a leitura.

    **Numa página de duas colunas, "a altura" é dentro da coluna** (F61). O
    diagrama do alto da coluna da direita está *acima* de quase toda a coluna da
    esquerda, e intercalar pela altura na página o punha antes de um texto que
    se lê muito antes dele. Cada figura entra na coluna a que pertence, e a
    coluna que se deixa é despejada antes de a próxima começar.

    `coordenadas` tem três valores (F95): `True`, `False` e `COMO_NO_LIVRO`.
    O padrão continua sendo `False` — o livro impresso traz `a`–`h` e `8`–`1`
    para quem vai falar da posição em voz alta, e num arquivo que se lê no
    tablet elas ocupam espaço e não dizem nada que o tabuleiro já não diga.
    `COMO_NO_LIVRO` decide **por diagrama**, pelo que `diagrama.ler_rotulos`
    achou em volta de cada um; e um mesmo livro mistura os dois casos na mesma
    página.

    `probabilidade(recorte, char) -> float` liga o reparo de colagem da F66/F69
    (`_reparar_texto`). **Sem ele o reparo não acontece, e é de propósito:** a
    F66 mediu 62,5% de precisão quando o comprimento decide sozinho, e recusou
    ligar por isso. Quem autoriza a troca é a prova visual, e ela precisa
    perguntar ao modelo quanto ele dá a uma letra num pedaço de papel — que é
    uma pergunta que o `classificar` desta função não responde.

    `candidatas(recorte, k) -> [(char, probabilidade)]` liga a caixa pela
    geometria da linha (F112, `geometria_da_linha`): o top-k da rede, que a
    poda consulta quando a leitura não cabe no corpo que a linha votou. Pela
    mesma razão do `probabilidade`: é outra pergunta ao modelo, e sem ela a
    cadeia lê como antes.

    `observar_linhas(linhas)` é o gancho do corpus por construção (ME-02a do motor de estrutura,
    M-09, do tipo do `podar`): recebe, uma vez por página, as linhas lidas **antes** das passadas do
    parágrafo, cada uma com a caixa em pixels — `[(Linha, (x0, y0, x1, y1))]`. Só observa: com ele ou
    sem ele, a página sai a mesma.
    """
    if diagramas not in MODOS_DE_DIAGRAMA:
        raise ValueError(f"modo de diagrama inválido: {diagramas!r} "
                         f"(use um de {MODOS_DE_DIAGRAMA})")
    # Recusado, e não tratado como verdadeiro: `coordenadas` passou a aceitar
    # uma string (F95), e a partir daí um `"Auto"` com maiúscula ou um `"nao"`
    # seriam **verdadeiros** — o livro inteiro sairia rotulado, em silêncio, por
    # causa de um erro de digitação.
    if coordenadas not in (True, False, COMO_NO_LIVRO):
        raise ValueError(f"coordenadas inválidas: {coordenadas!r} "
                         f"(use True, False ou {COMO_NO_LIVRO!r})")
    if fusao not in MODOS_DE_FUSAO:
        raise ValueError(f"modo de fusão inválido: {fusao!r} "
                         f"(use um de {MODOS_DE_FUSAO})")

    original = _pagina_cinza(page, dpi)
    # A gravura sai da leitura antes de a página ser segmentada: pintada de
    # branco na cópia que se lê, e recortada do original como figura.
    gravuras = _gravuras_do_pdf(page, original)
    img = _sem_gravuras(original, gravuras)
    boxes, tabuleiros, _escala, respingos, colunas = caixas_e_diagramas(
        img, classificar)

    if gravuras and not boxes and not tabuleiros:
        # A página era só a gravura (a foto sem legenda): entra a foto.
        blocos = []
        for g in gravuras:
            png, larg, alt = _png_do_recorte(original, g.caixa, dpi, dpi_figura, tons=0)
            blocos.append(Figura(png, larg, alt, origem="pagina"))
        return PaginaExtraida(numero=numero, blocos=blocos, altura=int(img.shape[0]),
                              largura=int(img.shape[1]), dpi=int(dpi))

    if not boxes and not tabuleiros:
        # Página de imagem: entra inteira, como está.
        png, larg, alt = _png_do_recorte(
            img, (0, 0, img.shape[1], img.shape[0]), dpi, dpi_figura)
        return PaginaExtraida(numero=numero,
                              blocos=[Figura(png, larg, alt, origem="pagina")],
                              pagina_de_imagem=True)

    imagens = _imagens_do_pdf(page, img.shape, boxes, tabuleiros)
    if imagens:
        boxes = [b for b in boxes
                 if not any(_centro_dentro(b, i.caixa) for i in imagens)]
        imagens, novos = _tabuleiros_das_imagens(img, imagens, _escala or 1, classificar)
        tabuleiros = list(tabuleiros) + novos
    imagens = list(imagens) + gravuras

    # **A régua do box largo e a prova visual são da página inteira**, e por
    # isso saem daqui e não de dentro da linha: `_largura_de_referencia` mede a
    # largura de caractere linha a linha mas precisa da página para o piso, e a
    # prova indexa os boxes da página. Montadas uma vez por página, e não uma
    # vez por palavra — a memória do `prova_de_reparo` é o que torna a fase
    # pagável (F69).
    posicao = {id(b): i for i, b in enumerate(boxes)}
    largos, provar = set(), None
    if lex is not None and lex.sinaliza and probabilidade is not None:
        largos = lexico.boxes_largos(boxes)
        if largos:
            provar = BoxService.prova_de_reparo(img, boxes, probabilidade)

    # O Tesseract (ou outro motor contextual) é chamado uma vez por página,
    # nunca uma vez por caractere. O resultado traz coordenadas e fica restrito
    # à linha que realmente cobre os boxes internos.
    #
    # O OCR contextual é uma melhoria opcional: se o executável ou o idioma
    # não estiver instalado, a rede especializada continua produzindo o livro
    # normalmente. **Mas a falha fica registrada** (`falhas_do_motor`): até
    # aqui ela virava `[]` em silêncio, e a página sem motor era idêntica a
    # uma página em que o motor não leu nada. Depois da primeira
    # indisponibilidade a faixa deixa de ser pedida — o motor que não abriu
    # a página não vai abrir a faixa, e são uma chamada de processo por linha.
    falhas_do_motor: List[str] = []
    registros_ocr = []
    if ler_pagina is not None:
        try:
            registros_ocr = list(ler_pagina(img) or [])
        except Exception as erro:  # noqa: BLE001 — registrada, e a página segue
            falhas_do_motor.append(f"página: {erro}")
            registros_ocr = []
    if ler_faixa is not None:
        ler_faixa = _ler_faixa_registrando(ler_faixa, falhas_do_motor)
    usados_ocr: set[int] = set()
    caixas_dos_tabuleiros = [d.tabuleiro for d in tabuleiros]

    fracos = reparos = 0
    roteador = OCRRouter()
    roteamento: List[dict] = []

    def ler_celula(sub: Sequence[BoxEntry], rotulo: str) -> Tuple[str, int]:
        """A linha de uma célula da tabela, pelo mesmo caminho da linha de
        prosa: cadeia, roteador e motor. Sem a régua de fragmento — a célula
        é curta por natureza (`W:`, `Draw`) — e sem o reparo de colagem, que
        é do texto corrido."""
        texto, n, _pesos, _vaos, _caixas, origem, dominio, registro = _ler_linha(
            img, sub, classificar, conf_minima, coletor, numero,
            rotulo=rotulo, ordem=len(roteamento), roteador=roteador,
            registros_ocr=registros_ocr, usados_ocr=usados_ocr,
            ler_faixa=ler_faixa, fusao=fusao, idioma_ocr=idioma_ocr,
            candidatas=candidatas, lex=lex, colunas=colunas, tabuleiros=caixas_dos_tabuleiros)
        if origem == "glyph" and dominio != "notation":
            texto = _corrigir_prosa_contextual(texto, idioma_ocr)
        roteamento.append({**registro, "texto": texto, "celula": rotulo})
        return texto, n

    # A tabela sai da página antes das linhas: as células dela não são linhas de
    # prosa, e deixá-las virar parágrafo é o defeito que a F72 fecha. As
    # células passam pelo motor como as linhas (`ler_celula`), e consomem os
    # registros da página que são delas antes de qualquer linha olhar para
    # eles.
    achado = _tabela_da_pagina(img, boxes, classificar, conf_minima, coletor,
                               numero, leitor=ler_celula)
    tabela = topo_da_tabela = None
    if achado is not None:
        tabela, usados, topo_da_tabela, fracos = achado
        consumidos = {id(b) for b in usados}
        boxes = [b for b in boxes if id(b) not in consumidos]
        # As colunas **não** se recontam aqui, e chegou-se a isso medindo: as
        # células atravessam a página e apagam a calha, então recontá-las sem a
        # tabela parecia devolver as duas colunas de baixo. Nas 6 tabelas do
        # material a conta não muda em nenhuma — a página que tem tabela é de
        # coluna única também abaixo dela.

    medidas: List[Linha] = []
    caixas_das_medidas: List[Tuple[int, int, int, int]] = []
    for indice_linha, linha in enumerate(quebrar_em_linhas(boxes)):
        (texto, n, pesos, vaos, caixas, origem, dominio,
         registro) = _ler_linha(
            img, linha, classificar, conf_minima, coletor, numero,
            rotulo=f"l{indice_linha}", ordem=indice_linha, roteador=roteador,
            registros_ocr=registros_ocr, usados_ocr=usados_ocr,
            ler_faixa=ler_faixa, fusao=fusao, idioma_ocr=idioma_ocr,
            candidatas=candidatas, lex=lex, colunas=colunas, tabuleiros=caixas_dos_tabuleiros)
        fracos += n
        if _moldura_da_gravura(linha, texto, gravuras, lex):
            roteamento.append({**registro, "moldura_da_gravura": True, "texto": ""})
            continue
        if origem == "glyph":
            # A sobra curta do detector que o motor já cobriu inteira não vira
            # linha. E a linha que ficou com a cadeia própria recebe só as
            # trocas diretas — a de notação, nem essas: é o caminho de antes.
            if _parece_fragmento_ocr(linha, texto, registros_ocr):
                roteamento.append({**registro, "fragmento": True, "texto": ""})
                continue
            if dominio != "notation":
                # As trocas diretas e a letra que o segmentador partiu em duas
                # (PD-20) mudam o comprimento — `knight ,` vira `knight,`, `li`
                # vira `h` —, e as medidas e o box de cada caractere vão junto
                # (RG-15, R-22): o negrito pula o parágrafo fora de passo, e o
                # reparo de baixo indexa os boxes pelo caractere.
                corrigido = _corrigir_juncoes(
                    _corrigir_prosa_contextual(texto, idioma_ocr), lex, idioma_ocr)
                if corrigido != texto:
                    pesos, vaos = _transferir_medidas(texto, corrigido, pesos, vaos)
                    [caixas] = _transferir_medidas(texto, corrigido, caixas, vazio=-1)
                    texto = corrigido
        if provar is not None and texto and origem == "glyph":
            # O índice do box passa a ser o da **página**, que é onde a régua do
            # box largo e a prova visual falam (`boxes_largos`,
            # `prova_de_reparo`); o `_texto_da_linha` só conhece a linha.
            texto, pesos, vaos, n_reparos = _reparar_texto(
                texto, pesos, vaos,
                [posicao[id(linha[c])] if c >= 0 else -1 for c in caixas],
                largos, lex, provar)
            reparos += n_reparos
        # **O dicionário deixou de entrar aqui, e subiu para o parágrafo**
        # (F115). A F108 o ligou nesta linha, e era o lugar certo enquanto o
        # único reparo era a caixa: a correção preserva o comprimento, e as
        # fatias de negrito da F105 continuavam apontando para o mesmo
        # caractere. O que a linha não tem é a palavra que o hífen partiu no fim
        # dela — o próprio comentário de lá dizia que ela ficava de fora —, e
        # `juntar_hifenizadas` precisa das duas metades ao mesmo tempo. Ver
        # `_paragrafo_de`, que faz os três reparos com os dois vetores ao lado,
        # um passo acima.
        roteamento.append({**registro, "texto": texto})
        if texto:
            medidas.append(Linha(
                topo=min(b.y1 for b in linha),
                esquerda=min(b.x1 for b in linha),
                altura=int(np.median([b.y2 - b.y1 for b in linha])),
                texto=texto,
                coluna=_coluna_de((min(b.x1 for b in linha)
                                   + max(b.x2 for b in linha)) / 2, colunas),
                pesos=pesos, lacunas=vaos, dominio=dominio, fonte=origem,
                registro=len(roteamento) - 1))
            caixas_das_medidas.append((min(b.x1 for b in linha), min(b.y1 for b in linha),
                                       max(b.x2 for b in linha), max(b.y2 for b in linha)))
    if observar_linhas is not None:
        observar_linhas(list(zip(medidas, caixas_das_medidas)))

    resultado = PaginaExtraida(numero=numero, diagramas=len(tabuleiros),
                               respingos_descartados=respingos,
                               descartados_por_confianca=fracos,
                               colunas=len(colunas), reparos=reparos,
                               altura=int(img.shape[0]),
                               largura=int(img.shape[1]), dpi=int(dpi),
                               roteamento=roteamento,
                               motor_indisponivel="; ".join(falhas_do_motor))

    def figura(d: Diagrama) -> List[Bloco]:
        """
        A faixa do cabeçalho, quando ela não está no próprio recorte, e o
        diagrama.

        **A faixa é pulada num caso só**: recorte com coordenadas, em que a
        figura já sai pelo retângulo de exclusão e traz o cabeçalho dentro. Nos
        outros três — desenho com ou sem coordenadas, recorte justo — o
        tabuleiro sai sozinho, e sem esta figura o `➤ Ex. 22-1 ◀ ★★ ▼` some do
        livro: não vira texto, porque a margem o excluiu, e não vira imagem,
        porque a imagem passou a ser só o tabuleiro.

        **Ela sai como texto quando dá, e como imagem quando não dá** (F67). Foi
        imagem primeiro, e imagem não se pesquisa: o leitor que procura
        "Ex. 22-1" no arquivo exportado não acha a página do exercício. Como
        título, ela ainda ganha o `<h2>` do EPUB e o `Heading 2` do DOCX, que é
        por onde o sumário do leitor navega.
        """
        # O cabeçalho é lido **antes** do desenho, e não depois como na F67:
        # ele é um dos dois lugares em que o livro diz de quem é a vez, e o
        # indicador de lado faz parte do desenho (item 3 da revisão de
        # 2026-09-18). O preço é ler a faixa também no caso em que ela já sai
        # dentro do recorte — meia dúzia de caixas, e ali não há FEN nenhum
        # para o lado entrar.
        cabecalho, simbolos = (_faixa_em_texto(img, d, classificar, conf_minima, coletor,
                                               numero, candidatas)
                               if d.faixa is not None else (None, ""))
        if cabecalho is not None:
            cabecalho.texto = lado_jogar.normalizar_legenda(cabecalho.texto)
        legenda = lado_jogar.normalizar_legenda(d.legenda.texto)
        principal = _figura_do_diagrama(img, d, dpi=dpi, dpi_figura=dpi_figura,
                                        modo=diagramas, coordenadas=coordenadas,
                                        fonte=fonte, lado=lado_do_diagrama,
                                        moldura=moldura, cantos=cantos,
                                        cabecalho=(cabecalho.texto if cabecalho
                                                   else simbolos),
                                        leitura_candidata=leitura_candidata)
        # A legenda de baixo entra **depois** da figura, que é onde ela está
        # impressa (F95). Não é `titulo=True`: título embaixo da figura viraria
        # um `<h2>` no meio do texto seguinte, e o que ela é, é legenda.
        depois = ([Paragrafo(legenda)]
                  if legenda and not (principal.origem == "recorte"
                                      and principal.coordenadas)
                  else [])
        ja_esta_dentro = principal.origem == "recorte" and principal.coordenadas
        if d.faixa is None or ja_esta_dentro:
            return [principal] + depois

        if cabecalho is not None:
            return [cabecalho, principal] + depois

        # A faixa entra na mesma escala do tabuleiro: o que na página media a
        # largura da borda tem de medir, no arquivo, a largura da figura.
        na_pagina = max(1, d.tabuleiro[2] - d.tabuleiro[0])
        alvo = int(round((d.faixa[2] - d.faixa[0]) * principal.largura / na_pagina))
        png, larg, alt = _png_do_recorte(img, d.faixa, dpi, dpi_figura,
                                         largura_px=alvo)
        # A escala da faixa é a do tabuleiro, e a medida em casas vai junto: a
        # faixa foi reamostrada para a largura da figura, então basta a regra de
        # três (F97). Sem isto o cabeçalho sairia na largura de antes e o
        # tabuleiro no corpo pedido — e o cabeçalho ficaria maior que o diagrama
        # que ele encabeça.
        em_casas = (principal.casas_de_largura * larg / max(1, principal.largura)
                    if principal.casas_de_largura else None)
        return [Figura(png, larg, alt, origem="faixa",
                       casas_de_largura=em_casas), principal] + depois

    # Intercalar texto e figura, coluna a coluna e por posição vertical.
    metricas = _metricas_por_coluna(medidas)
    # Por coluna e, dentro dela, por altura: é a ordem em que elas saem quando
    # não houver texto embaixo de que pendurá-las.
    pendentes = sorted(
        [(_coluna_de((d.tabuleiro[0] + d.tabuleiro[2]) / 2, colunas), d)
         for d in tabuleiros]
        + [(_coluna_de((i.caixa[0] + i.caixa[2]) / 2, colunas), i) for i in imagens],
        key=lambda par: (par[0], par[1].topo))
    corrente: List[Linha] = []

    def blocos_de(item) -> List[Bloco]:
        if isinstance(item, _ImagemDoPdf):
            png, larg, alt = _png_do_recorte(original, item.caixa, dpi, dpi_figura, tons=0)
            return [Figura(png, larg, alt, origem="pagina")]
        return figura(item)

    def despejar(coluna: int, ate: Optional[int] = None) -> None:
        """As figuras daquela coluna que já passaram — todas, se `ate` é None."""
        nonlocal corrente, pendentes
        restam = []
        for col, d in pendentes:
            if col != coluna or (ate is not None and d.topo >= ate):
                restam.append((col, d))
                continue
            resultado.blocos.extend(_agrupar_em_paragrafos(corrente, metricas, lex, idioma_ocr))
            corrente = []
            resultado.blocos.extend(blocos_de(d))
        pendentes = restam

    def soltar_tabela(ate: Optional[int] = None) -> None:
        """
        A tabela entra pela altura, como as figuras, e não no fim da página.

        Atravessa a largura toda, então não é de coluna nenhuma: o que a
        posiciona é só o topo dela contra o topo da linha corrente.
        """
        nonlocal corrente, tabela
        if tabela is None or (ate is not None and topo_da_tabela >= ate):
            return
        resultado.blocos.extend(_agrupar_em_paragrafos(corrente, metricas, lex, idioma_ocr))
        corrente = []
        resultado.blocos.append(tabela)
        tabela = None

    coluna_anterior: Optional[int] = None
    for medida in medidas:
        if coluna_anterior is not None and medida.coluna != coluna_anterior:
            # O rodapé da coluna que se deixa entra antes do topo da próxima.
            despejar(coluna_anterior)
        despejar(medida.coluna, ate=medida.topo)
        soltar_tabela(ate=medida.topo)
        corrente.append(medida)
        coluna_anterior = medida.coluna
    resultado.blocos.extend(_agrupar_em_paragrafos(corrente, metricas, lex, idioma_ocr))
    corrente = []
    soltar_tabela()
    for _col, d in pendentes:
        resultado.blocos.extend(blocos_de(d))

    # As células contam como caractere da página: são texto lido, e é por este
    # número que o relatório do fim da exportação diz se a página rendeu (F72).
    resultado.caracteres = sum(
        len(b.texto) if isinstance(b, Paragrafo)
        else sum(len(c) for fila in b.linhas for c in fila)
        for b in resultado.blocos
        if isinstance(b, (Paragrafo, Tabela)))
    resultado.diagramas_desenhados = sum(
        1 for b in resultado.blocos
        if isinstance(b, Figura) and b.origem == "render")
    _confirmar_titulos(resultado)
    # **Antes do negrito, e não depois** (F115): o corte acrescenta um espaço no
    # meio do parágrafo, e é o negrito que tem de ver o texto final — ele mede
    # palavra a palavra, e uma palavra que se parte em duas passa a ser medida
    # como duas.
    partir_coladas([resultado], lex)
    # O negrito, com esta página por referência (F105). Quem lê o livro inteiro
    # remarca no fim, e acerta 6,5 pontos a mais — ver `negrito.marcar`.
    negrito.marcar([resultado])
    return resultado


def titulo_e_autor(caminho: str) -> Tuple[str, str]:
    """
    `(título, autor)` do livro, para o `dc:title`/`dc:creator` e o DOCX (F111).

    **Os metadados do PDF vêm primeiro, e quase nunca prestam**: dos oito
    livros do corpus, um traz os dois campos, um traz `cipun` como autor, e
    seis não trazem nada. O nome do arquivo é a segunda fonte, e nestes
    livros ele segue `Autor - Título`; quando não segue, o título é o nome e
    o autor fica vazio — vazio e não `python-docx`, que é o que o DOCX
    escrevia.
    """
    titulo = autor = ""
    try:
        doc = fitz.open(caminho)
        try:
            meta = doc.metadata or {}
        finally:
            doc.close()
        titulo = (meta.get("title") or "").strip()
        autor = (meta.get("author") or "").strip()
    except Exception as erro:                            # noqa: BLE001
        log.warning("os metadados do PDF %s não foram lidos (%s); o livro sai sem título e autor",
                    caminho, erro)
    # Um autor sem espaço e sem maiúscula é o `cipun` do Nunn: não é nome.
    if autor and " " not in autor and autor.islower():
        autor = ""
    nome = os.path.splitext(os.path.basename(caminho))[0]
    if not titulo:
        antes, sep, depois = nome.partition(" - ")
        if sep and antes.strip() and depois.strip():
            titulo, autor = depois.strip(), autor or antes.strip()
        else:
            titulo = nome
    return titulo, autor


def _pagina_com_falha(page: fitz.Page, numero: int, erro: Exception, *, dpi: int,
                      dpi_figura: int) -> PaginaExtraida:
    """A página cuja leitura levantou (RG-14, R-20): sai como imagem, com o motivo em
    `falha`, que a conclusão e a fila de revisão mostram. Se nem a imagem sai, fica uma
    frase no lugar — o que o livro não pode é perder a página calado."""
    falha = f"{type(erro).__name__}: {erro}"
    log.warning("Página %d: a leitura falhou (%s); ela sai como imagem.", numero + 1, falha,
                exc_info=erro)
    try:
        img = _pagina_cinza(page, dpi)
        png, larg, alt = _png_do_recorte(img, (0, 0, img.shape[1], img.shape[0]), dpi, dpi_figura)
        return PaginaExtraida(numero=numero, blocos=[Figura(png, larg, alt, origem="pagina")],
                              altura=int(img.shape[0]), largura=int(img.shape[1]),
                              dpi=int(dpi), falha=falha)
    except Exception as outro:  # noqa: BLE001 — a página já falhou; o livro segue
        log.warning("Página %d: nem a imagem dela saiu (%s: %s).", numero + 1,
                    type(outro).__name__, outro)
        return PaginaExtraida(numero=numero, falha=falha,
                              blocos=[Paragrafo(f"[página {numero + 1} não lida]")])


def extrair(input_pdf: str, classificar: Callable, *, dpi: int = 300,
            paginas: Optional[Sequence[int]] = None,
            conf_minima: float = CONF_MINIMA, dpi_figura: int = DPI_FIGURA,
            coletor: Optional[Callable] = None,
            ler_pagina: Optional[Callable] = None,
            ler_faixa: Optional[Callable] = None,
            idioma_ocr: str = "en",
            fusao: str = "palavra",
            diagramas: str = "render", coordenadas=False,
            fonte: str = render_diagrama.FONTE_PADRAO,
            lado_do_diagrama: int = render_diagrama.LADO_PADRAO,
            moldura=render_diagrama.MOLDURA_PADRAO,
            cantos: str = render_diagrama.CANTO_PADRAO,
            lex: Optional["lexico.Lexico"] = None,
            probabilidade: Optional[Callable] = None,
            progress_callback=None,
            camada: str = "nunca",
            candidatas: Optional[Callable] = None,
            variantes=None, leitura_candidata: bool = False,
            observar_linhas: Optional[Callable] = None) -> List[PaginaExtraida]:
    """
    Lê o PDF inteiro (ou as páginas pedidas).

    **`leitura_candidata`** (o motor de estrutura ligado, ME-05a) põe em cada figura de tabuleiro
    lido as duas leituras de cada casa (`Figura.leitura_candidata`); o padrão não as calcula, e o
    livro sai como sempre saiu.

    **`variantes`** (`editorial_legacy.VariantesDeLeitura`, M-84) são as variantes de
    leitura que as fases do motor de estrutura medem lado a lado. `None` ou o padrão é a
    leitura de hoje; uma variante que nenhuma fase implementou ainda é **recusada**, para
    nenhuma medida comparar a leitura de hoje com ela mesma sob outro nome.

    **`camada` diz se a página que já traz o texto é lida dele** (F110). Com
    `"nunca"` — o padrão, e o que os instrumentos do OCR medem — toda página é
    lida como imagem. Com `"auto"`, a página que `pdf_nativo.avaliar_pagina`
    aceita sai da camada do PDF, texto e diagramas, e o resto sai do OCR de
    sempre; com `"sempre"`, sai da camada toda página que tem texto, inclusive
    o OCR de fábrica que a régua recusaria. A página da camada tem as passadas
    dela — a legenda religada entre páginas e a mobília pela régua do vão
    (`pdf_nativo.ligar_legendas`, `retirar_mobilia`) — e fica fora da do
    cabeçalho de baixo; o corte de coladas e o negrito medem o caractere, que
    ela não tem, e a deixam como está.

    `candidatas` liga a caixa pela geometria da linha (F112) — ver
    `extrair_pagina`. `None` é o padrão pela razão do `probabilidade`: quem
    chama sem ela lê como antes, e a exportação a passa.

    **Uma página que levanta não derruba o livro** (RG-14, R-20): a da camada vai ao
    OCR, e a do OCR sai como imagem, com o motivo em `PaginaExtraida.falha`. O
    cancelamento (`Cancelled`, F119) passa; e se nenhuma página se lê — o modelo que
    não carrega —, o primeiro erro sobe, em vez de um livro só de imagens.
    """
    import os
    if not os.path.exists(input_pdf):
        raise FileNotFoundError(f"Arquivo não encontrado: {input_pdf}")
    from core import pdf_nativo
    from core.services.task_service import Cancelled
    if camada not in pdf_nativo.MODOS:
        raise ValueError(f"modo de camada inválido: {camada!r} "
                         f"(use um de {pdf_nativo.MODOS})")
    if variantes is not None and not variantes.padrao:
        raise NotImplementedError("variante de leitura ainda não implementada: "
                                  + ", ".join(variantes.diferentes()))

    # O motor que não volta é desligado para o livro, e não pago página a
    # página até o fim (F124).
    ler_pagina, ler_faixa = _disjuntor_do_motor(ler_pagina, ler_faixa)
    doc = fitz.open(input_pdf)
    try:
        carimbo = pdf_nativo.produtor(doc) if camada != "nunca" else ""
        numeros = pdf_nativo.paginas_pedidas(len(doc), paginas)
        saida: List[PaginaExtraida] = []
        primeiro_erro: Optional[Exception] = None
        for i, numero in enumerate(numeros):
            if progress_callback:
                progress_callback(i, len(numeros))
            veredito = None
            if camada != "nunca":
                veredito = pdf_nativo.avaliar_com_guarda(doc[numero], numero=numero,
                                                         produtor=carimbo)
                if veredito.aceita or (camada == "sempre" and veredito.tem_texto):
                    try:
                        saida.append(pdf_nativo.extrair_pagina(
                            doc[numero], numero=numero, dpi=dpi, dpi_figura=dpi_figura,
                            idioma=idioma_ocr, lex=lex, diagramas=diagramas,
                            coordenadas=coordenadas, fonte=fonte,
                            lado_do_diagrama=lado_do_diagrama, moldura=moldura,
                            cantos=cantos, leitura_candidata=leitura_candidata))
                        continue
                    except Cancelled:
                        raise
                    except Exception as erro:  # noqa: BLE001 — a página vai ao OCR
                        log.warning("Página %d: a leitura da camada falhou (%s: %s); vai ao OCR.",
                                    numero + 1, type(erro).__name__, erro)
            try:
                saida.append(extrair_pagina(doc[numero], classificar, numero=numero,
                                            dpi=dpi, conf_minima=conf_minima,
                                            dpi_figura=dpi_figura, coletor=coletor,
                                            ler_pagina=ler_pagina,
                                            ler_faixa=ler_faixa,
                                            idioma_ocr=idioma_ocr,
                                            fusao=fusao,
                                            diagramas=diagramas,
                                            coordenadas=coordenadas, fonte=fonte,
                                            lado_do_diagrama=lado_do_diagrama,
                                            moldura=moldura, cantos=cantos,
                                            lex=lex,
                                            probabilidade=probabilidade,
                                            candidatas=candidatas,
                                            leitura_candidata=leitura_candidata,
                                            observar_linhas=observar_linhas))
            except Cancelled:
                raise
            except Exception as erro:  # noqa: BLE001 — a página sai como imagem, e o livro segue
                primeiro_erro = primeiro_erro or erro
                saida.append(_pagina_com_falha(doc[numero], numero, erro, dpi=dpi,
                                               dpi_figura=dpi_figura))
                continue
            if veredito is not None and veredito.clearscan:
                # A página que o ClearScan já tinha lido: a prosa dele conserta
                # a palavra que o OCR errou (PD-14). Só com a camada ligada, que
                # é o modo da exportação; os instrumentos leem em "nunca".
                try:
                    camada_da_pagina = pdf_nativo.extrair_pagina(
                        doc[numero], numero=numero, idioma=idioma_ocr,
                        diagramas="recorte")
                    reparar_pela_camada(saida[-1], camada_da_pagina.texto, lex)
                except Cancelled:
                    raise
                except Exception as erro:  # noqa: BLE001 — fica o que o OCR leu
                    log.warning("Página %d: o reparo pela camada falhou (%s: %s); fica a leitura "
                                "do OCR.", numero + 1, type(erro).__name__, erro)
        if progress_callback:
            progress_callback(len(numeros), len(numeros))
        if primeiro_erro is not None and all(p.falha for p in saida):
            raise primeiro_erro

        def da_imagem(paginas_do_livro):
            # **O cabeçalho de página sai antes de tudo** (F109): ele não é prosa,
            # e o que vem depois — o vocabulário do livro, o negrito — mede-se
            # sobre a prosa. Só o livro inteiro o reconhece, e é por isso que ele
            # não sai no `extrair_pagina`.
            retirar_cabecalhos(paginas_do_livro)
            # **Repartido com o livro inteiro por vocabulário** (F115), pela mesma
            # razão que o negrito é remarcado logo abaixo: o portão que decide se
            # `of`+`positions` pode ser um corte é "estas duas palavras existem
            # neste livro", e numa página só quase nada existe duas vezes. Também é
            # idempotente — o que já foi partido está no dicionário, e a primeira
            # condição de `partir_colada` o recusa.
            partir_coladas(paginas_do_livro, lex)
            # **Remarcado com o livro inteiro por referência** (F105). Cada página
            # já saiu marcada contra si mesma, que é o melhor que dá para fazer
            # quando só há uma; com todas, o peso redondo de cada caractere é
            # estimado sobre muito mais texto, e a marcação passa de 90,2% para
            # 96,7% de acerto. A marcação é idempotente — esta é a que vale.
            negrito.marcar(paginas_do_livro)

        pdf_nativo.passadas_de_livro(saida, idioma=idioma_ocr,
                                     lado_do_diagrama=lado_do_diagrama,
                                     moldura=moldura, cantos=cantos,
                                     # Sem dicionário não há prova, e nada se junta.
                                     lex=lex if lex is not None else lexico.Lexico(),
                                     da_imagem=da_imagem)
        return saida
    finally:
        doc.close()
