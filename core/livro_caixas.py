"""
Da imagem da página às caixas de texto da extração do livro (F2.6): os diagramas achados e
excluídos com margem, as gravuras e imagens que o PDF embute, os respingos e as células de
ornamento, a faixa de prosa devolvida à linha, e a figura de cada diagrama recortado.

Saiu do `core/livro.py` na PD-35, quando ele, com 4.580 linhas, foi repartido por assunto. O
`livro.py` reexporta cada nome daqui, e quem os importava de lá continua importando. O que os
testes trocam por `monkeypatch` no `livro` (e quem chama isso) ficou lá, porque a troca vale só
para quem busca o nome no `livro`.
"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass, field
from typing import Callable, List, Optional, Sequence, Tuple

import fitz
import numpy as np
from PIL import Image

from core import diagrama, figura_do_tabuleiro, render_diagrama
from core.box_model import BoxEntry
from core.log import logger
from core.pagina import COMO_NO_LIVRO, DPI_FIGURA, TONS_DA_FIGURA, Figura
from core.services.box_service import BoxService

log = logger(__name__)


#: Quanto o retângulo do tabuleiro cresce antes de excluir o que está dentro
#: dele, em alturas de caractere.
#:
#: **Os rótulos das casas ficam de fora do tabuleiro.** O `diagrama.localizar`
#: devolve a borda do tabuleiro, e as letras `a`–`h` embaixo e os números `8`–`1`
#: ao lado moram fora dela. Sem margem eles entram no texto como linhas de um
#: caractere — medido na página 10 do Yusupov, oito linhas contendo só "8", "7",
#: "6"...
MARGEM_DIAGRAMA = 1.4


#: Área mínima de um contorno para ele ser caractere, em escalas de caractere
#: ao quadrado.
#:
#: A régua decorativa do cabeçalho destes livros é meio-tom, e o que sobra dela
#: depois do `remover_textura` são centenas de contornos de 3×7 e 3×2 px numa
#: página cujo caractere tem 44. Eles não somem por confiança — o modelo lê um
#: respingo como `:` ou `-` com folga.
#:
#: **É área, e não altura, porque altura derruba o ponto final.** A primeira
#: versão cortava por altura a 0,30 da escala e o livro saía sem pontuação
#: nenhuma: `5.♔xf2` virava `5♔d2`, `G.Levenfish` virava `G Levenfish`. Medido
#: nas páginas 10 e 11 do Yusupov, com a área normalizada pela escala:
#:
#:     respingo da régua    0,0021 – 0,0031
#:     ponto final          0,0129 – 0,0514
#:     hífen e travessão    0,0073 – 0,0882
#:     letra minúscula      0,1570 – 0,3315
#:
#: O limiar fica no vão entre a primeira faixa e a segunda, com folga dos dois
#: lados: ~1,6× acima do maior respingo e ~1,5× abaixo do menor traço legítimo.
MIN_AREA_GLIFO = 0.005


#: Quantos respingos numa célula de grade fazem dela ornamento, e o tamanho da
#: célula em escalas de caractere.
#:
#: **Descartar o respingo um a um não basta**, e é o que a medição mostrou: o
#: cabeçalho destes livros traz um leque de meio-tom e um filete pontilhado, e
#: os fragmentos maiores dele passam do limiar de área e entram no texto como
#: `⩲ w + ⩱`, `;♖ : □`, `= = : = : =`. Nem confiança os tira: a 0,97 eles
#: continuam lá e a prosa já perde letra ("Combinations involving bishops" sai
#: `Cmbinatin invlving bihp`, porque `o` e `s` classificam abaixo disso).
#:
#: O que os denuncia é a **companhia**: onde o leque está, há dezenas de marcas
#: pequenas demais para serem caractere no espaço de duas linhas. Texto de
#: verdade quase não gera respingo — medido, a página 11 inteira gera zero.
RESPINGOS_DE_ORNAMENTO = 4


CELULA_DE_ORNAMENTO = 2.0


def _com_margem(rect, margem: float, forma) -> Tuple[int, int, int, int]:
    altura, largura = forma[:2]
    x1, y1, x2, y2 = rect
    m = int(round(margem))
    return (max(0, x1 - m), max(0, y1 - m),
            min(largura, x2 + m), min(altura, y2 + m))


def _dentro(b: BoxEntry, rect) -> bool:
    return rect[0] <= b.x1 and b.x2 <= rect[2] and rect[1] <= b.y1 and b.y2 <= rect[3]


def _centro_dentro(b: BoxEntry, rect) -> bool:
    cx, cy = (b.x1 + b.x2) / 2, (b.y1 + b.y2) / 2
    return rect[0] <= cx <= rect[2] and rect[1] <= cy <= rect[3]


@dataclass
class _ImagemDoPdf:
    """Uma imagem que o PDF embute e que não é tabuleiro — sai como figura."""

    #: (x1, y1, x2, y2) em pixels da página lida.
    caixa: Tuple[int, int, int, int]
    #: O objeto de imagem inteiro, quando a figura é só parte dele (a gravura
    #: com o quadro oval da legenda embaixo) — ver `_moldura_da_gravura`.
    objeto: Optional[Tuple[int, int, int, int]] = None

    @property
    def topo(self) -> int:
        return self.caixa[1]


#: Fração das caixas da página acima da qual a imagem é a página, e não uma
#: figura dentro dela: numa digitalização toda letra está dentro da imagem; nos
#: quatro recortes da p. 21 do Khenkin, 61 das 606.
CAIXAS_DA_IMAGEM = 0.5


def _imagens_do_pdf(page: fitz.Page, forma, boxes: Sequence[BoxEntry],
                    tabuleiros: Sequence["Diagrama"]) -> List[_ImagemDoPdf]:
    """
    As imagens do PDF que entram como figura, e não como texto lido.

    **O caso é o Khenkin do calibre** (p. 21): uma imagem de 273x288 px com
    quatro recortes de canto de tabuleiro, que não são 8x8 e portanto não são
    diagrama. Lida como página, cada peça virava uma figurina solta, e saíam
    seis parágrafos de lixo (`♗`, `⩲ ♖`, `⨼⨼ f⇄`). O PDF diz onde a imagem
    está (`get_image_info`); a leitura por imagem só não perguntava.

    **Só na página cujo texto é tipografia** (`pdf_nativo.Veredito.tipografica`).
    Ali o texto está na camada, e o que o compositor pôs em imagem é imagem. No
    ClearScan e na digitalização a imagem embutida é o resto do scan — as faixas
    de cabeçalho do Yusupov (`A.Yusupov – M.Chandler`, branco sobre cinza) são
    imagem com texto, e virariam figura muda: medido, 9 de 15 páginas dele
    ganhavam figura sem essa porta.

    Fica de fora também, e o texto de dentro continua sendo lido, a imagem que:

      - é pequena demais para ser figura (`AREA_MINIMA_DE_IMAGEM` da F110) — a
        figurina em imagem do calibre, que o OCR lê como figurina;
      - é a digitalização: cobre a página (`COBERTURA_DE_DIGITALIZACAO`, também
        somando todas, para a digitalização em tiras), ou tem dentro mais da
        metade das letras da página (`CAIXAS_DA_IMAGEM`);
      - encosta num tabuleiro achado — o diagrama em imagem é do `figura`.
    """
    from core import pdf_nativo

    # A página girada fica com o caminho de antes: o `bbox` da imagem vem sem o
    # giro, e a página lida vem com ele. Sem `page` (o teste que entrega a
    # imagem pronta a `_pagina_cinza`), não há PDF a quem perguntar.
    if page is None or page.rotation % 360:
        return []
    area = abs(page.rect) or 1.0
    fator = forma[1] / max(1.0, page.rect.width)
    caixas = []
    for info in page.get_image_info():
        rect = fitz.Rect(info.get("bbox") or (0, 0, 0, 0)) & page.rect
        if not rect.is_empty:
            caixas.append(rect)
    if sum(abs(r) for r in caixas) >= pdf_nativo.COBERTURA_DE_DIGITALIZACAO * area:
        return []
    if not any(abs(r) >= pdf_nativo.AREA_MINIMA_DE_IMAGEM * area for r in caixas):
        return []
    if not pdf_nativo.avaliar_pagina(page, produtor=pdf_nativo.produtor(page.parent)).tipografica:
        return []

    saida: List[_ImagemDoPdf] = []
    for rect in caixas:
        if abs(rect) < pdf_nativo.AREA_MINIMA_DE_IMAGEM * area:
            continue
        r = rect * fitz.Matrix(fator, fator)
        caixa = (max(0, int(r.x0)), max(0, int(r.y0)),
                 min(int(forma[1]), int(round(r.x1))), min(int(forma[0]), int(round(r.y1))))
        if caixa[2] <= caixa[0] or caixa[3] <= caixa[1]:
            continue
        if any(min(caixa[2], d.tabuleiro[2]) > max(caixa[0], d.tabuleiro[0])
               and min(caixa[3], d.tabuleiro[3]) > max(caixa[1], d.tabuleiro[1])
               for d in tabuleiros):
            continue
        dentro = sum(1 for b in boxes if _centro_dentro(b, caixa))
        if dentro > CAIXAS_DA_IMAGEM * max(1, len(boxes)):
            continue
        saida.append(_ImagemDoPdf(caixa))
    return saida


def _tabuleiros_das_imagens(img: np.ndarray, imagens: Sequence[_ImagemDoPdf],
                            escala: float, classificar: Callable
                            ) -> Tuple[List[_ImagemDoPdf], List["Diagrama"]]:
    """
    `(as que continuam figura, os tabuleiros achados)`: a imagem do PDF que é
    tabuleiro vira diagrama, e não figura.

    **O caso é a p. 60 do Khenkin.** A moldura do terceiro diagrama sai partida
    em **toda** divisa de fila — a imagem reamostrada tem a linha cinza 158 em
    cada uma —, e sobram dela pedacinhos verticais de 6x156 px. Nada de largura
    de tabuleiro chega ao descarte, e o tabuleiro inteiro saía como figura, sem
    FEN. Desde a PD-50 os pedacinhos também são pista (`diagrama._entre_as_barras`),
    e esta busca fica para a moldura de que nem eles sobram.

    A pista aqui é a do PDF: a imagem embutida está ali, e só falta perguntar
    se ela é tabuleiro. Quem responde é o detector da F96 no recorte dela, com a
    peneira da F95 — como `pdf_nativo._figura_da_imagem` faz com a mesma imagem
    no caminho da camada. Os quatro recortes de canto da p. 21 não passam na
    peneira, e continuam figura.
    """
    from core import deteccao_de_tabuleiro as det

    minimo = max(1.0, escala) * diagrama.MINIMO_EM_CARACTERES
    ficam: List[_ImagemDoPdf] = []
    achados: List[Diagrama] = []
    for imagem in imagens:
        x0, y0, x1, y1 = imagem.caixa
        caixas = [c for c in det.localizar(img[y0:y1, x0:x1],
                                           piso_do_xadrez=diagrama.PISO_DO_XADREZ)
                  if diagrama._quadrado_grande(c[2] - c[0], c[3] - c[1], minimo)]
        if not caixas:
            ficam.append(imagem)
            continue
        c = max(caixas, key=lambda c: (c[2] - c[0]) * (c[3] - c[1]))
        r = (x0 + c[0], y0 + c[1], x0 + c[2], y0 + c[3])
        achados.append(Diagrama(exclusao=_com_margem(r, escala * MARGEM_DIAGRAMA, img.shape),
                                tabuleiro=r,
                                rotulos=diagrama.ler_rotulos(img, r, escala, classificar)))
    return ficam, achados


#: A régua da gravura, medida nas 579 imagens embutidas do Yusupov e nas 509 do
#: Aagaard (*Attacking Manual*), ClearScan os dois. Tinta é o pixel abaixo de
#: 128 no recorte a `DPI_DA_GRAVURA`; a foto em retícula de 1 bit vira, nessa
#: resolução, uma massa só.
#:
#:     imagem                              tinta   maior componente   proporção
#:     foto e gravura (9 no Yusupov)       0,44–0,89     0,99–1,00      1,0–1,8
#:     faixa de cabeçalho (228)            0,58–0,75     0,99–1,00      9–12
#:     quadro de texto com faixa           0,21–0,22     0,87–0,94      3,5
#:     quadro oval da legenda              0,09          0,25           2,7
#:     diagrama                            0,20          0,17–0,19      0,9
#:
#: A faixa passa na tinta e no componente e cai na proporção e na altura
#: (16 pt); o quadro e o diagrama caem na tinta.
GRAVURA_TINTA = 0.35


GRAVURA_MAIOR = 0.9


GRAVURA_ALTURA_PT = 36.0


GRAVURA_PROPORCAO = 3.0


DPI_DA_GRAVURA = 100


#: Folga, em fração do lado da imagem, até a qual a caixa da gravura vai à
#: borda da imagem (a sombra da foto do Yusupov: 10 a 15 px de 900).
GRAVURA_FOLGA = 0.05


def _gravuras_do_pdf(page: Optional[fitz.Page], img: np.ndarray) -> List[_ImagemDoPdf]:
    """
    A foto e a gravura que o PDF embute numa página que **não** é tipografia.

    **O caso é o Yusupov (ClearScan).** O retrato de Morphy da p. 76 é lido
    como texto — o traço fino da gravura vira `= ⯹ ⩲ ♖ ♕`, treze parágrafos de
    sopa —, e nas pp. 148 e 206 a foto engolia a página: a segmentação a via
    como um componente só, a altura de letra da página ia a 359 px, e a página
    saía **vazia**, sem foto e sem legenda. No *Attacking Manual* as aberturas
    de capítulo são foto com o título em branco por cima, que o OCR também não
    lia.

    A página tipográfica tem a sua porta (`_imagens_do_pdf`), em que toda imagem
    é figura. Aqui não: no ClearScan a faixa de cabeçalho `A.Yusupov –
    M.Chandler` é imagem com texto. Quem separa é a tinta (ver a tabela acima).
    A figura é o **maior componente**, e não a imagem inteira: em cinco das
    fotos do Yusupov o objeto de imagem traz embaixo o quadro oval da legenda,
    que tem de continuar sendo lido.
    """
    import cv2

    from core import pdf_nativo

    if page is None or page.rotation % 360:
        return []
    area = abs(page.rect) or 1.0
    caixas = [fitz.Rect(info.get("bbox") or (0, 0, 0, 0)) & page.rect
              for info in page.get_image_info()]
    # A imagem que sozinha cobre a página é o fundo — o scan que o ClearScan do
    # *Attacking Manual* guarda atrás de cada página, com a foto por cima. Ela
    # não é candidata e não entra na soma, que é a da digitalização em tiras.
    caixas = [r for r in caixas if not r.is_empty
              and abs(r) < pdf_nativo.COBERTURA_DE_DIGITALIZACAO * area]
    if sum(abs(r) for r in caixas) >= pdf_nativo.COBERTURA_DE_DIGITALIZACAO * area:
        return []
    candidatas = [r for r in caixas
                  if abs(r) >= pdf_nativo.AREA_MINIMA_DE_IMAGEM * area
                  and r.height >= GRAVURA_ALTURA_PT
                  and max(r.width, r.height) <= GRAVURA_PROPORCAO * min(r.width, r.height)]
    if not candidatas:
        return []
    if pdf_nativo.avaliar_pagina(page, produtor=pdf_nativo.produtor(page.parent)).tipografica:
        return []

    fator = img.shape[1] / max(1.0, page.rect.width)
    reducao = DPI_DA_GRAVURA / 72.0 / fator
    saida: List[_ImagemDoPdf] = []
    for rect in candidatas:
        x0, y0 = max(0, int(rect.x0 * fator)), max(0, int(rect.y0 * fator))
        x1 = min(img.shape[1], int(round(rect.x1 * fator)))
        y1 = min(img.shape[0], int(round(rect.y1 * fator)))
        if x1 - x0 < 8 or y1 - y0 < 8:
            continue
        pequeno = cv2.resize(img[y0:y1, x0:x1],
                             (max(1, int((x1 - x0) * reducao)), max(1, int((y1 - y0) * reducao))),
                             interpolation=cv2.INTER_AREA)
        tinta = pequeno < 128
        total = int(tinta.sum())
        if total < GRAVURA_TINTA * tinta.size:
            continue
        n, _rotulos, medidas, _c = cv2.connectedComponentsWithStats(
            tinta.astype(np.uint8), connectivity=8)
        if n < 2:
            continue
        maior = 1 + int(np.argmax(medidas[1:, cv2.CC_STAT_AREA]))
        if medidas[maior, cv2.CC_STAT_AREA] < GRAVURA_MAIOR * total:
            continue
        mx, my, mw, mh = (int(v) for v in medidas[maior, :4])
        caixa = [x0 + int(mx / reducao), y0 + int(my / reducao),
                 min(x1, x0 + int(round((mx + mw) / reducao))),
                 min(y1, y0 + int(round((my + mh) / reducao)))]
        # A sombra da foto é outro componente, colado na borda: a caixa vai até
        # a borda da imagem quando a folga é pequena. A folga grande é a do
        # quadro da legenda, que fica de fora para ser lido.
        folga_x, folga_y = GRAVURA_FOLGA * (x1 - x0), GRAVURA_FOLGA * (y1 - y0)
        if caixa[0] - x0 <= folga_x:
            caixa[0] = x0
        if caixa[1] - y0 <= folga_y:
            caixa[1] = y0
        if x1 - caixa[2] <= folga_x:
            caixa[2] = x1
        if y1 - caixa[3] <= folga_y:
            caixa[3] = y1
        saida.append(_ImagemDoPdf(tuple(caixa), objeto=(x0, y0, x1, y1)))
    return saida


_PALAVRA = re.compile(r"[A-Za-z]{3,}")


def _moldura_da_gravura(linha: Sequence[BoxEntry], texto: str,
                        gravuras: Sequence[_ImagemDoPdf], lex) -> bool:
    """
    A linha lida dentro do objeto da gravura, fora da foto, que não tem palavra.

    É a moldura dupla do quadro oval da legenda no Yusupov — o objeto de imagem
    traz a foto e, embaixo, o oval —: a legenda é lida (`n r n=n= ⇄` saía
    junto dela, e `Whn n n nn n`, `Ari ar`), e o traço do oval não. A régua é
    ter palavra: a legenda sempre tem uma que o dicionário conhece. Sem
    dicionário, a de letras — três seguidas, em metade do que não é espaço.
    """
    if not gravuras or not linha:
        return False
    cx = (min(b.x1 for b in linha) + max(b.x2 for b in linha)) / 2
    cy = (min(b.y1 for b in linha) + max(b.y2 for b in linha)) / 2
    if not any(g.objeto and g.objeto[0] <= cx <= g.objeto[2] and g.objeto[1] <= cy <= g.objeto[3]
               for g in gravuras):
        return False
    palavras = _PALAVRA.findall(texto)
    if lex is not None and not lex.vazio:
        return not any(lex.conhece(p) for p in palavras)
    visiveis = [c for c in texto if not c.isspace()]
    letras = sum(c.isascii() and c.isalpha() for c in visiveis)
    return not palavras or letras < 0.5 * max(1, len(visiveis))


def _sem_gravuras(img: np.ndarray, gravuras: Sequence[_ImagemDoPdf]) -> np.ndarray:
    """A página que se lê: a gravura pintada de branco (a cópia, e não `img`)."""
    if not gravuras:
        return img
    limpa = img.copy()
    for g in gravuras:
        x0, y0, x1, y1 = g.caixa
        limpa[y0:y1, x0:x1] = 255
    return limpa


@dataclass
class Diagrama:
    """
    Os dois retângulos de um tabuleiro na página, que **não são o mesmo**.

    `exclusao` é a borda mais a margem, e é o que não pode virar texto: sem ela
    os rótulos `a`–`h` entram como linhas de um caractere. `tabuleiro` é a borda
    que o `diagrama.localizar` devolveu, e é o que a leitura exige — o
    `_casas_do_recorte` divide o recorte em 8×8 **iguais**, e a F8.4 mediu que
    moldura de 2% desloca toda casa.

    Eram um retângulo só até a F58, e a confusão não aparecia porque o único uso
    do recorte era virar figura. Ler o tabuleiro pela `exclusao` daria 64 casas
    deslocadas — e um FEN errado sem nada que denunciasse.
    """

    exclusao: Tuple[int, int, int, int]
    tabuleiro: Tuple[int, int, int, int]
    #: O que está impresso **acima** da borda, quando há algo (F60).
    #:
    #: Nestes livros é o cabeçalho do exercício — `➤ Ex. 22-1 ◀ ★★ ▼` —, e o ▼ é
    #: a única coisa na página que diz de quem é o lance. Fica dentro da margem
    #: de exclusão, então não vira texto; e com o diagrama redesenhado deixou de
    #: virar figura. É `None` no diagrama que não tem nada em cima, que é o caso
    #: do diagrama no meio da prosa.
    faixa: Optional[Tuple[int, int, int, int]] = None
    #: As caixas que compõem a faixa, para ela poder virar **texto** (F67) em
    #: vez de imagem. São as mesmas que a margem excluiu; guardá-las custa uma
    #: lista por diagrama e é o que separa um cabeçalho pesquisável de um
    #: retrato dele.
    caixas_da_faixa: List[BoxEntry] = field(default_factory=list)
    #: As coordenadas que o livro imprimiu em volta **deste** tabuleiro (F95).
    #:
    #: É o que faz `coordenadas="auto"` existir: até aqui a exportação recebia
    #: um booleano para o livro inteiro e não tinha como saber o que o livro
    #: trazia. Traz também a orientação, que é a única coisa no diagrama capaz
    #: de dizer se ele foi impresso do lado das pretas.
    rotulos: diagrama.Rotulos = field(default_factory=diagrama.Rotulos)
    #: A legenda impressa **abaixo** da borda, quando há (F95).
    #:
    #: A `faixa` cobre o que está acima, e por seis fases foi o único lado que
    #: alguém olhou. No Nunn a legenda é o número do diagrama e fica embaixo —
    #: `437`, com a avaliação da posição do outro lado da mesma linha —, e ela
    #: some do livro exportado pelo mesmo motivo que o cabeçalho sumia antes da
    #: F60: a margem a exclui do texto, e a figura é só o tabuleiro.
    legenda: diagrama.Titulo = field(default_factory=diagrama.Titulo)

    @property
    def topo(self) -> int:
        return self.exclusao[1]


#: Folga do recorte da faixa, em alturas de caractere.
#:
#: O `➤` e o `▼` do cabeçalho são desenhos, e o contorno deles às vezes sai um
#: pixel curto do que o olho vê. Meia altura de caractere em volta custa fundo
#: branco e evita ponta cortada.
FOLGA_DA_FAIXA = 0.5


def _na_faixa(b: BoxEntry, d: "Diagrama") -> bool:
    """
    A caixa está na altura da faixa deste diagrama e encosta nele.

    Vertical **dentro**, horizontal **sobreposta**: em cima do tabuleiro cabe
    uma linha só, e o que estiver nela é dela; ao lado do tabuleiro cabe a
    coluna vizinha inteira, e ali a continência é o que impede o texto do
    vizinho de ser confundido com rótulo de casa.

    **A altura é medida pelo pé da caixa, e não pelo topo**, e é o que fazia o
    cabeçalho sair pela metade. Medido na página 10 do Yusupov: a margem de
    exclusão começa em y=896, e o `D` de `Diagram` vai de 887 a 916 — a
    maiúscula sobe acima da margem, a minúscula não. Pelo topo, `Di` ficava de
    fora e a faixa saía `"agram -"`; pelo pé, a linha inteira é da faixa. Linha
    de prosa mais acima não entra: o pé dela fica antes do topo da margem.
    """
    return (d.exclusao[1] <= b.y2 <= d.tabuleiro[1]
            and b.x1 < d.exclusao[2] and b.x2 > d.exclusao[0])


def _faixa_acima(d: "Diagrama", caixas: Sequence[BoxEntry], escala: float
                 ) -> Optional[Tuple[int, int, int, int]]:
    """
    O retângulo do que está impresso acima da borda do tabuleiro, ou `None`.

    **A largura é a do tabuleiro, e a folga é só vertical.** As duas figuras
    saem escaladas para a mesma largura no arquivo, então largura diferente aqui
    vira cabeçalho transbordando o diagrama que ele encabeça — meia altura de
    caractere de cada lado já daria 16% a mais, medido na página 220. Na
    horizontal a faixa só cresce se a tinta passar da borda, o que nestes livros
    não acontece.
    """
    acima = [b for b in caixas if b.y2 <= d.tabuleiro[1]]
    if not acima:
        return None
    d.caixas_da_faixa = BoxService.sort_boxes_reading_order(acima)
    folga = int(round(escala * FOLGA_DA_FAIXA))
    return (max(d.exclusao[0], min(d.tabuleiro[0], min(b.x1 for b in acima))),
            max(d.exclusao[1], min(b.y1 for b in acima) - folga),
            min(d.exclusao[2], max(d.tabuleiro[2], max(b.x2 for b in acima))),
            min(d.tabuleiro[1], max(b.y2 for b in acima) + folga))


def _devolver_a_linha_de_prosa(comidas: List[List[BoxEntry]], pela_faixa: set,
                               texto: List[BoxEntry], escala: float,
                               minima: float) -> None:
    """
    A letra que a faixa recolheu pelo pé volta ao texto quando a linha dela
    continua fora da faixa.

    `_na_faixa` mede pelo pé para o cabeçalho `Diagram 1-5` do Yusupov entrar
    inteiro — ali o pé de **toda** letra da linha cai na margem. No Khenkin do
    calibre a linha de cima é prosa, a meia altura de caractere do tabuleiro, e
    só as letras que descem passam do topo da margem: o `j` de `Nedeljkovic` e
    o `g` e o `y` de `Szilagyi` viravam o título `j gy` do diagrama, e a prosa
    ficava sem elas. A régua é a vizinhança: letra recolhida pelo pé que encosta
    (a menos de uma altura de caractere, na mesma faixa de altura) numa letra
    que ficou no texto é da linha do texto. Repete até parar, porque o `g` só
    encosta no `i` de fora pelo `y`.
    """
    fora = [b for b in texto if (b.x2 - b.x1) * (b.y2 - b.y1) >= minima]

    def encosta(a: BoxEntry, b: BoxEntry) -> bool:
        sobre = min(a.y2, b.y2) - max(a.y1, b.y1)
        if sobre < 0.5 * min(a.y2 - a.y1, b.y2 - b.y1):
            return False
        return max(b.x1 - a.x2, a.x1 - b.x2) <= escala

    mudou = True
    while mudou:
        mudou = False
        for caixas in comidas:
            voltam = [b for b in caixas if id(b) in pela_faixa
                      and any(encosta(b, t) for t in fora)]
            if not voltam:
                continue
            ids = {id(b) for b in voltam}
            caixas[:] = [b for b in caixas if id(b) not in ids]
            texto.extend(voltam)
            fora.extend(voltam)
            mudou = True


def caixas_e_diagramas(img: np.ndarray, classificar: Callable
                       ) -> Tuple[List[BoxEntry], List["Diagrama"], int, int,
                                  List[Tuple[int, int]]]:
    """
    (caixas de texto em ordem de leitura, diagramas, escala, respingos, colunas).

    O tabuleiro sai do `boxes_antes_do_descarte`, que é o estágio em que ele
    ainda existe como caixa. Refazer essas etapas aqui fora foi tentado e não
    funciona: falta uma delas e o `localizar` acha 6 tabuleiros onde há 2,
    levando o texto da página junto.

    **As colunas saem junto porque o `extrair_pagina` precisa delas** (F61). A
    ordem de leitura já as respeita desde a F1.6, mas ordem não basta: quem
    monta parágrafo tem de saber onde a coluna acaba, senão o último parágrafo
    da esquerda gruda no primeiro da direita — o salto vertical que abriria
    parágrafo é *negativo* ali, e nenhuma régua de salto pega isso.
    """
    pil = Image.fromarray(img)
    # A mesma máscara limpa precisa alimentar as duas passadas. Sem isso a
    # primeira passava pelo limite de componentes, mas a geração real de texto
    # refazia a binarização original e voltava a analisar centenas de milhares
    # de partículas da trama.
    binaria_inicial = BoxService.binaria_para_segmentacao(
        img, max_contornos=BoxService.MAX_CONTORNOS_DE_TEXTO)
    antes, th, escala, _cinza = BoxService.boxes_antes_do_descarte(
        pil, max_contornos=BoxService.MAX_CONTORNOS_DE_TEXTO,
        binaria_inicial=binaria_inicial)
    escala = escala or 1
    if not antes:
        # Página que é imagem, não texto. Sai inteira como figura: ler caractere
        # dela custaria minutos e devolveria ruído.
        return [], [], escala, 0, []

    # `imagem` e `binaria` abrem a segunda passada da F95, que acha o tabuleiro
    # impresso dentro de um painel — o `th` é o mesmo que já foi calculado aqui,
    # então não é custo novo.
    diagramas = [Diagrama(exclusao=_com_margem(r, escala * MARGEM_DIAGRAMA,
                                               img.shape),
                          tabuleiro=r,
                          rotulos=diagrama.ler_rotulos(img, r, escala,
                                                       classificar))
                 for r in diagrama.localizar(antes, escala=escala,
                                             imagem=img, binaria=th)]

    minima = MIN_AREA_GLIFO * escala * escala
    todas = BoxService.generate_boxes_opencv(
        pil, arbitro=classificar, binaria=binaria_inicial)

    # O que a margem come é justamente o que a F60 foi buscar: os rótulos das
    # casas, que não fazem falta, e o cabeçalho do exercício, que faz.
    comidas: List[List[BoxEntry]] = [[] for _ in diagramas]
    pela_faixa: set = set()
    boxes = []
    for b in todas:
        if (b.x2 - b.x1) * (b.y2 - b.y1) < minima:
            boxes.append(b)          # respingo: separado logo abaixo
            continue
        dentro = [i for i, d in enumerate(diagramas) if _dentro(b, d.exclusao)]
        if not dentro:
            # **A faixa recolhe por sobreposição, e o miolo por continência.**
            # O cabeçalho `Diagram 1-5` é mais largo que o tabuleiro em alguns
            # livros, e exigir continência dele partia a linha ao meio: o `Di`
            # ia para o texto da página e o resto para a faixa, que saía
            # `"agram -"`. Medido na página 10 do Yusupov. Aqui basta a caixa
            # estar na altura da faixa e encostar no retângulo, que é o que
            # define "esta letra é do cabeçalho deste diagrama".
            dentro = [i for i, d in enumerate(diagramas)
                      if _na_faixa(b, d)]
            if dentro:
                pela_faixa.add(id(b))
        elif b.y2 <= diagramas[dentro[0]].tabuleiro[1]:
            # Acima da borda o retângulo de exclusão também é faixa (PD-11):
            # a letra presa nele volta pela mesma vizinhança. Sem isto a
            # corrente de `_devolver_a_linha_de_prosa` quebrava na margem
            # esquerda do tabuleiro — `criação.` dentro dela, `A essência deste
            # método` pelo pé, e o fim da linha de prosa virava título
            # (Darcy Lima, p. 144).
            pela_faixa.add(id(b))
        if dentro:
            comidas[dentro[0]].append(b)
            continue
        boxes.append(b)

    _devolver_a_linha_de_prosa(comidas, pela_faixa, boxes, escala, minima)

    for d, caixas in zip(diagramas, comidas):
        d.faixa = _faixa_acima(d, caixas, escala)

    grandes, respingos = [], []
    for b in boxes:
        (grandes if (b.x2 - b.x1) * (b.y2 - b.y1) >= minima else respingos).append(b)

    ornamento = _celulas_de_ornamento(respingos, escala)
    grandes = [b for b in grandes
               if _celula(b, escala) not in ornamento]

    # **O rótulo que a margem não alcançou** (F109 §3). A exclusão pede a caixa
    # inteira dentro de 1,4 alturas de caractere, e a letra `a`–`h` impressa
    # a 1,2 alturas da borda tem o pé fora dela. Ela chegava ao texto como uma
    # linha de oito caracteres — `a b c d e f g h`, 146 parágrafos no Yusupov
    # exportado — e o `h` que sobrava colava na legenda da figura seguinte. Só
    # nos lados em que `ler_rotulos` achou rótulo, e pela régua dele.
    for d in diagramas:
        usadas = {id(b) for b in diagrama.caixas_dos_rotulos(
            d.tabuleiro, escala, d.rotulos, grandes)}
        if usadas:
            grandes = [b for b in grandes if id(b) not in usadas]

    # **A legenda de baixo é procurada no texto da página, e não no que a
    # margem comeu** (F95). É a assimetria que a F60 não tinha por que notar: o
    # cabeçalho encosta na borda de cima e cabe inteiro na margem, mas a legenda
    # de baixo começa dentro dela e **acaba fora** — o `437` do Nunn nasce a
    # 1,29 escalas do tabuleiro e desce até 2,3, e a exclusão vai a 1,4. Ela
    # chega aqui como texto de página, e é preciso tirá-la de lá para não sair
    # duas vezes no livro.
    #
    # Depois do descarte do respingo, e não antes: um fragmento da régua
    # decorativa caído sob o tabuleiro entraria na legenda, e uma marca ilegível
    # derruba a legenda inteira (`_texto_das_marcas`).
    #
    # Só quem não tem faixa acima é procurado abaixo: nestes livros a legenda é
    # uma só, e o outro lado é o rótulo das casas.
    for d in diagramas:
        if d.faixa is not None:
            continue
        achado = diagrama.ler_titulo(img, d.tabuleiro, escala, classificar,
                                     boxes=grandes, rotulos=d.rotulos)
        # Acima é território da faixa, e ela já respondeu que não há nada.
        if achado.lado != "abaixo":
            continue
        d.legenda = achado
        usadas = {id(b) for b in achado.caixas}
        grandes = [b for b in grandes if id(b) not in usadas]

    # As colunas saem das mesmas caixas que a ordem de leitura ordena, e depois
    # do descarte do ornamento: a régua decorativa do cabeçalho atravessa a
    # calha, e mantê-la na conta apagaria a calha da página inteira.
    return (BoxService.sort_boxes_reading_order(grandes), diagramas, escala,
            len(respingos), BoxService.detectar_colunas(grandes))


def _celula(b: BoxEntry, escala: float) -> Tuple[int, int]:
    lado = max(1.0, escala * CELULA_DE_ORNAMENTO)
    return (int(((b.x1 + b.x2) / 2) // lado), int(((b.y1 + b.y2) / 2) // lado))


def _celulas_de_ornamento(respingos: Sequence[BoxEntry], escala: float) -> set:
    """As células da página onde há respingo demais para ser texto."""
    conta: dict = {}
    for b in respingos:
        chave = _celula(b, escala)
        conta[chave] = conta.get(chave, 0) + 1
    return {c for c, n in conta.items() if n >= RESPINGOS_DE_ORNAMENTO}


# ----------------------------------------------------------------------
# Caixas → linhas → parágrafos
# ----------------------------------------------------------------------

# A quebra em linhas mora em `core.leitura_de_linha` (importada acima). Estava
# duplicada aqui, byte a byte, e o motivo era de versionamento e não de desenho:
# a F17 precisou dela num módulo versionado, e este ainda não estava — um commit
# não pode depender de arquivo que não existe em HEAD. Resolvida a favor de lá,
# que é onde a regra é usada pelos quatro caminhos de reconhecimento.


GLIFOS_DE_XADREZ = frozenset("♔♕♖♗♘♙♚♛♜♝♞♟")


_ERROS_OCR_FREQUENTES = {
    # Confusões recorrentes desta fonte no Tesseract latino. São formas
    # improváveis em prosa inglesa e, ao contrário de um corretor genérico,
    # não alteram nomes próprios nem palavras já legítimas.
    #
    # **Saíram `che`, `chen`, `chis`, `arc`, `payers` e `pointe`** (ME-00b do motor de
    # estrutura, M-61): são palavras de verdade ou nomes — `Zhu Chen`, `Che`, o `arc` da
    # trajetória, os `payers` —, e sobre a camada limpa do Dvoretsky a tabela os trocava
    # (rodada 7 da revisão da spec: 21 trocas, todas erradas). A tabela vale só em token
    # todo em minúsculas (`IC` de um torneio não vira `IT`).
    "buc": "but",
    "wuld": "would",
    "poinc": "point",
    "beauciful": "beautiful",
    "alchough": "although",
    "acurate": "accurate",
    "afrer": "after",
    "ambitius": "ambitious",
    "havc": "have",
    "afcr": "after",
    "ic": "it",
    "rhe": "the",
    "macerial": "material",
    "attempc": "attempt",
    "bese": "best",
    "whice": "white",
    "whie": "white",
    "whitc": "white",
    "befence": "defence",
    "defcnce": "defence",
    "activatcs": "activates",
    "consolation": "consolation",
    "haper": "chapter",
    "apitalise": "capitalise",
    "tisfaction": "satisfaction",
}


# ----------------------------------------------------------------------
# A página inteira
# ----------------------------------------------------------------------


def _png_do_recorte(img: np.ndarray, rect, dpi: int = 300,
                    dpi_figura: int = DPI_FIGURA,
                    tons: int = TONS_DA_FIGURA,
                    largura_px: Optional[int] = None) -> Tuple[bytes, int, int]:
    """
    Um pedaço da página vira PNG. `largura_px` manda mais que o `dpi_figura`.

    Quem passa `largura_px` é a faixa do cabeçalho (F60), e o motivo é o EPUB:
    lá a imagem sai no tamanho natural dela, então uma faixa recortada a 150 dpi
    apareceria com pouco mais da metade da largura de um tabuleiro **desenhado**
    a 528 px, e o cabeçalho ficaria menor que o diagrama que ele encabeça.
    """
    corte = Image.fromarray(img[rect[1]:rect[3], rect[0]:rect[2]])
    if largura_px:
        fator = largura_px / max(1, corte.width)
        corte = corte.resize((max(1, int(round(corte.width * fator))),
                              max(1, int(round(corte.height * fator)))),
                             Image.LANCZOS)
    elif dpi_figura and dpi_figura < dpi:
        fator = dpi_figura / dpi
        corte = corte.resize((max(1, int(corte.width * fator)),
                              max(1, int(corte.height * fator))),
                             Image.LANCZOS)
    largura, altura = corte.width, corte.height
    if tons and tons < 256:
        corte = corte.quantize(colors=tons)
    buffer = io.BytesIO()
    corte.save(buffer, format="PNG", optimize=True)
    return buffer.getvalue(), largura, altura


#: Como a leitura do motor contextual entra na linha. Ver `extrair_pagina`.
MODOS_DE_FUSAO = ("palavra", "linha")


def _quer_coordenadas(escolha, d: Diagrama) -> bool:
    """
    Este diagrama sai com rótulo de casa?

    `escolha` é `True`, `False` ou `COMO_NO_LIVRO`. No terceiro caso quem
    responde é o que `diagrama.ler_rotulos` achou em volta **deste** tabuleiro.
    """
    if escolha == COMO_NO_LIVRO:
        return d.rotulos.presentes
    return bool(escolha)


def _figura_do_diagrama(img: np.ndarray, d: Diagrama, *, dpi: int,
                        dpi_figura: int, modo: str, coordenadas, fonte: str,
                        lado: int,
                        moldura=render_diagrama.MOLDURA_PADRAO,
                        cantos: str = render_diagrama.CANTO_PADRAO,
                        cabecalho: str = "", leitura_candidata: bool = False) -> Figura:
    """
    Um tabuleiro da página vira figura: desenhado, se merecer; recortado, se não.

    **Com `leitura_candidata`** (o motor de estrutura ligado, ME-05a), a figura leva a
    `LeituraCandidata`: as duas leituras de cada casa, da mesma passada da rede — também no
    recorte, o que o porteiro reprovou e o que o usuário escolheu; sem ela, `None`.

    **A leitura entra pelo `tabuleiro` e o recorte sai pela `exclusao`**, e a
    troca dos dois é o defeito que a `Diagrama` existe para tornar impossível.

    Quando não há coordenadas a pedir, o recorte também sai justo: o desenho e o
    recorte convivem no mesmo livro, e um com rótulo e outro sem seria a única
    diferença visível entre uma página em que o modelo se saiu bem e outra em
    que não.

    **`coordenadas` tem três valores desde a F95**, e o terceiro é
    `COMO_NO_LIVRO`: cada diagrama sai com o que o livro imprimiu em volta
    dele. Quem resolve é `_quer_coordenadas`, e ela responde por diagrama.

    **A orientação lida entra no desenho, e não no FEN** (F95). O FEN é sempre o
    da posição; se o livro imprimiu o diagrama do lado das pretas, é o desenho
    que se vira, para a página exportada continuar parecendo a página impressa.

    **O lado a jogar entra no FEN quando a legenda o disser** (item 3 da revisão
    de 2026-09-18). Até aqui o campo saía `w` para todo diagrama, e um FEN abre
    em qualquer programa de xadrez e vira fato: "brancas a jogar" por convenção
    é o tipo de afirmação que ninguém confere e que muda um final inteiro. O que
    está impresso embaixo (`d.legenda`) é lido por `core/lado_a_jogar.py`; o
    cabeçalho de cima é lido pela `figura`, depois, porque só ela tem o texto
    dele. Sem legenda nenhuma, fica a convenção — declarada em `lado_origem`,
    e daí no `alt` e na legenda do arquivo exportado.

    **A decisão é a de `figura_do_tabuleiro.decidir`** (ME-16 do motor de
    estrutura, M-59): a leitura, o porteiro, a leitura estável da borda e o lado
    — o mesmo que o tabuleiro em imagem de um PDF de camada usa. Aqui fica o
    desenho, ou o recorte.
    """
    aviso = None
    quer = _quer_coordenadas(coordenadas, d)
    decisao = figura_do_tabuleiro.decidir(
        img, d.tabuleiro, orientacao=d.rotulos.orientacao,
        legenda=d.legenda.texto or d.legenda.simbolos_do_lado, cabecalho=cabecalho,
        ler=modo == "render", candidatas=leitura_candidata)
    candidata = decisao.candidata
    if decisao.sem_modelo is not None:
        # Falta de modelo não pode derrubar a exportação de um livro de 264
        # páginas: cai para o recorte e diz por quê, uma vez por diagrama, onde
        # quem lê o relatório vai ver.
        if modo == "render":
            aviso = f"não deu para desenhar: {decisao.sem_modelo}"
        else:
            log.info("sem o modelo de diagramas, a figura sai sem a leitura candidata: %s",
                     decisao.sem_modelo)
    elif modo == "render":
        aviso = decisao.motivo
        if decisao.passa:
            leitura, fen = decisao.leitura, decisao.fen
            try:
                png, larg, alt = render_diagrama.desenhar(
                    fen, fonte=fonte, lado_px=lado, coordenadas=quer,
                    moldura=moldura, cantos=cantos,
                    orientacao=leitura.orientacao,
                    # O indicador de quem joga só é desenhado quando o livro
                    # **sabe** o lado (ED-05, DEC-06) — e agora ele às vezes
                    # sabe: é o que a legenda disse.
                    lado_a_jogar=decisao.lado_da_legenda)
                # As linhas de texto seguem o mesmo critério do desenho (F99,
                # F122): com moldura, e havendo os glifos dela, saem
                # emolduradas; não havendo, saem as oito de sempre. Decidir
                # aqui, e não na hora de escrever, é o que faz o EPUB e o DOCX
                # concordarem sobre o que a figura é.
                objeto = render_diagrama.carregar(fonte)
                linhas_da_figura, emolduradas = render_diagrama.linhas_do_diagrama(
                    fen, objeto, leitura.orientacao, moldura, cantos, quer)
                return Figura(png, larg, alt, fen=fen, origem="render",
                              leitura_candidata=candidata,
                              linhas=linhas_da_figura,
                              linhas_emolduradas=emolduradas,
                              fonte=fonte, coordenadas=quer,
                              orientacao=leitura.orientacao,
                              casas_de_largura=(
                                  larg * 8.0
                                  / render_diagrama.lado_efetivo(lado)),
                              caixa=tuple(int(v) for v in d.tabuleiro),
                              lado_a_jogar=decisao.lado_a_jogar,
                              lado_origem=decisao.lado_origem)
            except (render_diagrama.FonteDesconhecida,
                    render_diagrama.FonteIncompleta) as erro:
                # Falta de fonte também não derruba a exportação: o recorte, e o porquê.
                aviso = f"não deu para desenhar: {erro}"

    # O recorte que o usuário escolheu não leu o tabuleiro: com o motor ligado, a decisão o leu só
    # para a candidata (a figura continua o recorte).
    rect = d.exclusao if quer else d.tabuleiro
    png, larg, alt = _png_do_recorte(img, rect, dpi, dpi_figura)
    # O recorte também sabe medir-se em casas: o tabuleiro dele está na página,
    # e é o `d.tabuleiro`. Sem isto o desenho sairia no corpo pedido e o recorte
    # da página ao lado sairia noutro tamanho — no mesmo livro, na mesma página.
    na_pagina = max(1, d.tabuleiro[2] - d.tabuleiro[0])
    return Figura(png, larg, alt, origem="recorte", aviso=aviso,
                  leitura_candidata=candidata,
                  coordenadas=quer,
                  casas_de_largura=8.0 * (rect[2] - rect[0]) / na_pagina,
                  caixa=tuple(int(v) for v in d.tabuleiro),
                  lado_a_jogar=decisao.lado_da_legenda,
                  lado_origem=("legenda" if decisao.lado_da_legenda else "convencao"))
