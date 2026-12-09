"""
Os tabuleiros compostos em fonte na camada do PDF: os glifos juntados em componentes, a grade
das casas, a orientação pelos votos, a peça solta que é texto, e os rótulos das casas em fonte
de texto.

Saiu do `core/pdf_nativo.py` na PD-35, quando ele, com 3.223 linhas, foi repartido por
assunto. O `pdf_nativo.py` reexporta cada nome daqui, e quem os importava de lá (o
AbbyChessCraft entre eles) continua importando. O que os testes e as medidas trocam no
`pdf_nativo` (e quem chama isso) ficou lá, porque a troca vale só para quem busca o nome nele.
"""

from __future__ import annotations

import collections
import statistics
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

from core.pdf_nativo_fontes import MapaDeDiagrama, mapa_de_diagrama

# ----------------------------------------------------------------------
# Os glifos da página
# ----------------------------------------------------------------------

@dataclass(slots=True, eq=False)
class _Glifo:
    c: str
    x0: float
    y0: float
    x1: float
    y1: float
    base: float
    tamanho: float
    fonte: str
    negrito: bool
    #: `(bloco, linha)` do MuPDF: a linha que ele montou, antes de qualquer
    #: regra nossa.
    linha: Tuple[int, int]
    #: O span é itálico (PD-06). Por último e com padrão, para quem monta o
    #: glifo à mão continuar montando.
    italico: bool = False

    @property
    def cx(self) -> float:
        return (self.x0 + self.x1) / 2

    @property
    def cy(self) -> float:
        return (self.y0 + self.y1) / 2


# ----------------------------------------------------------------------
# Os tabuleiros compostos em fonte
# ----------------------------------------------------------------------

@dataclass(eq=False)
class _Tabuleiro:
    """Um diagrama composto em fonte, já decodificado — como impresso."""

    caixa: Tuple[float, float, float, float]
    casa: float
    #: 8×8, linha 0 = a de cima **como impressa**; `None` é casa vazia.
    impresso: List[List[Optional[str]]]
    #: `(linha, coluna)` impressas das casas marcadas.
    marcas: List[Tuple[int, int]]
    fonte_pdf: str
    #: A orientação que a moldura em glifo disse, quando ela traz rótulo.
    orientacao_da_moldura: Optional[str] = None
    glifos: List[_Glifo] = field(default_factory=list)


#: A folga, em casas, com que um glifo encosta no vizinho do mesmo tabuleiro.
#:
#: Casas vizinhas distam exatamente uma casa, de centro a centro — na diagonal
#: também, porque a distância é por eixo. A folga de 0,2 é o que separa dois
#: diagramas lado a lado: com 1,5, dois tabuleiros a menos de meia casa um do
#: outro viravam um grupo de 128 glifos que não fecha 8×8, e os dois se perdiam.
VIZINHANCA = 1.2


#: Casas impressas que um tabuleiro precisa ter para valer como tal. A casa
#: clara vazia pode vir como espaço (é uma das duas formas do teclado da
#: Merida), e um PDF pode omitir o espaço; a escura nunca — são 32 por
#: tabuleiro, e com elas a grade inteira fica determinada.
CASAS_MINIMAS = 32


class _Conjuntos:
    """União-busca mínima para juntar glifos vizinhos em tabuleiros."""

    def __init__(self, n: int):
        self.pai = list(range(n))

    def raiz(self, i: int) -> int:
        while self.pai[i] != i:
            self.pai[i] = self.pai[self.pai[i]]
            i = self.pai[i]
        return i

    def unir(self, a: int, b: int) -> None:
        ra, rb = self.raiz(a), self.raiz(b)
        if ra != rb:
            self.pai[rb] = ra


def _componentes(glifos: Sequence[_Glifo], passo: float) -> List[List[_Glifo]]:
    """Os glifos agrupados por vizinhança — cada grupo é candidato a tabuleiro."""
    alcance = max(passo * VIZINHANCA, 1e-6)
    grade: Dict[Tuple[int, int], List[int]] = collections.defaultdict(list)
    for i, g in enumerate(glifos):
        grade[(int(g.cx // alcance), int(g.cy // alcance))].append(i)
    conjuntos = _Conjuntos(len(glifos))
    for (gx, gy), indices in grade.items():
        vizinhos = [j for dx in (-1, 0, 1) for dy in (-1, 0, 1)
                    for j in grade.get((gx + dx, gy + dy), ())]
        for i in indices:
            gi = glifos[i]
            for j in vizinhos:
                if j > i:
                    gj = glifos[j]
                    if abs(gi.cx - gj.cx) <= alcance and abs(gi.cy - gj.cy) <= alcance:
                        conjuntos.unir(i, j)
    grupos: Dict[int, List[_Glifo]] = collections.defaultdict(list)
    for i, g in enumerate(glifos):
        grupos[conjuntos.raiz(i)].append(g)
    return list(grupos.values())


def _orientacao_dos_votos(votos: "collections.Counter[str]") -> Optional[str]:
    """Quatro rótulos concordando e nenhum contra — a régua de
    `diagrama._orientacao_dos_rotulos` para o scan."""
    if votos["branca"] >= 4 and not votos["preta"]:
        return "branca"
    if votos["preta"] >= 4 and not votos["branca"]:
        return "preta"
    return None


def _juntar_fundos(grupo: Sequence[_Glifo], mapa: MapaDeDiagrama) -> List[_Glifo]:
    """
    O fundo de casa escura e a peça desenhada em cima dele viram um glifo só.

    O par está no mesmo lugar (a menos de um quarto de casa); o glifo junto
    leva o texto `fundo + peça` (`wq`), que é a chave dele em `mapa.casas`, e a
    caixa do fundo, que é a casa inteira. Fundo sem peça em cima fica de fora:
    não é casa que o teclado conheça.
    """
    fundos = [g for g in grupo if g.c in mapa.fundos]
    if not fundos:
        return list(grupo)
    usados: set = set()
    juntos: List[_Glifo] = []
    for fundo in fundos:
        # O fundo tem largura zero na camada: a régua é o corpo da fonte.
        tolerancia = 0.25 * max(fundo.tamanho, fundo.x1 - fundo.x0, 1e-6)
        par = next((g for g in grupo
                    if id(g) not in usados and g is not fundo and g.c not in mapa.fundos
                    and (fundo.c + g.c) in mapa.casas
                    and abs(g.x0 - fundo.x0) <= tolerancia
                    and abs(g.y0 - fundo.y0) <= tolerancia), None)
        usados.add(id(fundo))
        if par is None:
            continue
        usados.add(id(par))
        # O fundo do ChessBase tem largura zero na camada; a casa é a da peça.
        juntos.append(_Glifo(fundo.c + par.c, min(fundo.x0, par.x0), min(fundo.y0, par.y0),
                             max(fundo.x1, par.x1), max(fundo.y1, par.y1),
                             fundo.base, fundo.tamanho, fundo.fonte, fundo.negrito,
                             fundo.linha, fundo.italico))
    return [g for g in grupo if id(g) not in usados] + juntos


def _passo_das_filas(casas: Sequence[_Glifo], passo: float) -> float:
    """
    A distância entre duas filas do tabuleiro, medida, e não suposta igual à largura.

    A Merida do Dvoretsky compõe casas quadradas; o ChessBase imprime as
    filas com 19,5 pt de entrelinha e as casas com 18 de largura, e a grade
    com o passo da largura saía 4,3 filas abaixo da quinta. É a mediana dos
    saltos entre as alturas distintas das casas, entre meia e duas larguras;
    sem saltos, a largura.
    """
    alturas = sorted({round(g.y0, 1) for g in casas})
    saltos = [b - a for a, b in zip(alturas, alturas[1:]) if 0.5 * passo <= b - a <= 2 * passo]
    return statistics.median(saltos) if saltos else passo


def _grade(grupo: Sequence[_Glifo], mapa: MapaDeDiagrama) -> Optional[_Tabuleiro]:
    """
    Um grupo de glifos vira tabuleiro — ou `None`, se não fecha 8×8.

    **A paridade das casas é a prova do mapa.** Cada glifo de casa diz a cor da
    casa em que está (a Merida tem uma letra para o rei em casa clara e outra
    para o rei em casa escura), e a casa tem a cor que a posição dela manda —
    a8 é clara, e girar o tabuleiro não muda isso. Um mapa errado, ou uma grade
    deslocada de uma casa, erra a cor de metade das 64; aqui uma só já recusa.
    É o que impede o decodificador de afirmar uma posição lida com o teclado de
    outra fonte.
    """
    original = list(grupo)
    if mapa.fundos:
        grupo = _juntar_fundos(grupo, mapa)
    casas = [g for g in grupo if mapa.de_casa(g.c)]
    if len(casas) < CASAS_MINIMAS:
        return None
    passo = statistics.median(g.x1 - g.x0 for g in casas)
    if passo <= 0:
        return None
    x0 = min(g.x0 for g in casas)
    y0 = min(g.y0 for g in casas)
    passo_y = _passo_das_filas(casas, passo)
    posicoes: Dict[Tuple[int, int], _Glifo] = {}
    for g in casas:
        coluna = round((g.x0 - x0) / passo)
        linha = round((g.y0 - y0) / passo_y)
        if not (0 <= coluna < 8 and 0 <= linha < 8):
            return None
        if (abs(g.x0 - x0 - coluna * passo) > 0.25 * passo
                or abs(g.y0 - y0 - linha * passo_y) > 0.25 * passo_y):
            return None
        if (linha, coluna) in posicoes:
            return None
        posicoes[(linha, coluna)] = g
    if max(c for _l, c in posicoes) != 7 or max(lin for lin, _c in posicoes) != 7:
        return None
    for (linha, coluna), g in posicoes.items():
        esperada = "clara" if (linha + coluna) % 2 == 0 else "escura"
        if mapa.cor(g.c) != esperada:
            return None

    impresso: List[List[Optional[str]]] = [[None] * 8 for _ in range(8)]
    marcas: List[Tuple[int, int]] = []
    for (linha, coluna), g in posicoes.items():
        if g.c in mapa.casas:
            impresso[linha][coluna] = mapa.casas[g.c][0]
        else:
            marcas.append((linha, coluna))

    votos: "collections.Counter[str]" = collections.Counter()
    for g in grupo:
        if g.c in mapa.filas:
            linha = round((g.y0 - y0) / passo_y)
            fila = mapa.filas[g.c]
            votos["branca" if fila == 8 - linha else
                  "preta" if fila == linha + 1 else "?"] += 1
        elif g.c in mapa.colunas:
            coluna = round((g.x0 - x0) / passo)
            letra = mapa.colunas[g.c]
            votos["branca" if letra == coluna else
                  "preta" if letra == 7 - coluna else "?"] += 1
    caixa = (x0, y0, max(g.x1 for g in casas), max(g.y1 for g in casas))
    # O que está a mais de uma casa e meia do tabuleiro não é dele, mesmo na
    # fonte de diagrama: o `13.` que o ChessBase compõe embaixo, na mesma
    # fonte, é o lance do texto, e não moldura.
    folga = 1.5 * passo
    # Os glifos do PDF, e não os juntados: é por eles que `extrair_pagina`
    # sabe o que não volta ao texto.
    dele = [g for g in original
            if caixa[0] - folga <= g.cx <= caixa[2] + folga
            and caixa[1] - folga <= g.cy <= caixa[3] + folga]
    return _Tabuleiro(caixa, (caixa[2] - caixa[0]) / 8.0, impresso, sorted(marcas),
                      grupo[0].fonte, _orientacao_dos_votos(votos), dele)


def _tabuleiros(glifos: Sequence[_Glifo]
                ) -> Tuple[List[_Tabuleiro], List[List[_Glifo]], List[_Glifo]]:
    """
    Os tabuleiros compostos em fonte de diagrama, os pedaços que não fecham e
    o que sobra solto.

    Os pedaços são grupos de quatro ou mais glifos de diagrama que não formam
    8×8 — o meio-tabuleiro que alguns livros imprimem para mostrar um canto.
    Eles não viram texto (seriam `l+*+` no meio da frase) e não viram FEN (não
    há posição inteira): saem como figura recortada do próprio PDF. Os soltos
    são os grupos menores — a figurina que o livro compôs na fonte do
    diagrama, no meio da frase, e o resto; quem decide o que fazer com cada um
    é `extrair_pagina`.
    """
    por_fonte: Dict[Tuple[str, int], List[_Glifo]] = collections.defaultdict(list)
    for g in glifos:
        mapa = mapa_de_diagrama(g.fonte)
        if mapa is None or not (mapa.de_casa(g.c) or g.c in mapa.moldura
                                or g.c in mapa.fundos):
            continue
        por_fonte[(mapa.nome, round(g.tamanho))].append(g)

    tabuleiros: List[_Tabuleiro] = []
    pedacos: List[List[_Glifo]] = []
    soltos: List[_Glifo] = []
    for grupo in por_fonte.values():
        mapa = mapa_de_diagrama(grupo[0].fonte)
        passo = statistics.median(g.x1 - g.x0 for g in grupo) or grupo[0].tamanho
        for componente in _componentes(grupo, passo):
            tabuleiro = _grade(componente, mapa)
            if tabuleiro is not None:
                tabuleiros.append(tabuleiro)
                # O que a grade deixou de fora (longe demais) volta ao texto.
                dele = {id(g) for g in tabuleiro.glifos}
                soltos.extend(g for g in componente if id(g) not in dele)
            elif len(componente) >= 4 and not mapa.solto_e_texto:
                pedacos.append(componente)
            else:
                soltos.extend(componente)
    return tabuleiros, pedacos, soltos


def _solto_e_texto(g: _Glifo) -> bool:
    """O glifo solto é de uma fonte de diagrama que também escreve texto."""
    mapa = mapa_de_diagrama(g.fonte)
    return mapa is not None and mapa.solto_e_texto


def _peca_solta(g: _Glifo) -> bool:
    """O glifo solto de fonte de diagrama que é peça — e por isso figurina."""
    mapa = mapa_de_diagrama(g.fonte)
    return mapa is not None and g.c in mapa.casas and mapa.casas[g.c][0] is not None


# ----------------------------------------------------------------------
# Rótulos das casas em fonte de texto
# ----------------------------------------------------------------------

_FILAS = "12345678"


_COLUNAS = "abcdefgh"


#: A distância, em casas, até onde o rótulo impresso pode estar da borda.
ALCANCE_DO_ROTULO = 1.6


def _rotulos(tabuleiro: _Tabuleiro, glifos: Sequence[_Glifo],
             linhas_do_mupdf: Dict[Tuple[int, int], List[_Glifo]]
             ) -> Tuple[List[_Glifo], Optional[str]]:
    """
    Os rótulos `a`–`h` e `8`–`1` em volta do tabuleiro, e a orientação que eles dizem.

    **Só vale rótulo o glifo cuja linha do MuPDF é só rótulo** — `8`, `a b c`.
    Sem isso o `a` de "a pawn", começando a linha logo abaixo do diagrama,
    seria rótulo de coluna e sumiria do texto.
    """
    x0, y0, x1, y1 = tabuleiro.caixa
    casa = tabuleiro.casa
    alcance = casa * ALCANCE_DO_ROTULO
    folga = casa * 0.3
    usados: List[_Glifo] = []
    votos: "collections.Counter[str]" = collections.Counter()
    for g in glifos:
        if g.c not in _FILAS and g.c not in _COLUNAS:
            continue
        companheiros = [o for o in linhas_do_mupdf.get(g.linha, ()) if not o.c.isspace()]
        if len(companheiros) > 8 or any(o.c not in _FILAS + _COLUNAS
                                        for o in companheiros):
            continue
        lateral = (y0 <= g.cy <= y1
                   and ((x0 - alcance <= g.x0 and g.x1 <= x0 + folga)
                        or (x1 - folga <= g.x0 and g.x1 <= x1 + alcance)))
        horizontal = (x0 <= g.cx <= x1
                      and ((y1 - folga <= g.y0 and g.y1 <= y1 + alcance)
                           or (y0 - alcance <= g.y0 and g.y1 <= y0 + folga)))
        if lateral and g.c in _FILAS:
            fila = int(g.c)
            impressa = min(7, max(0, int((g.cy - y0) / casa)))
            votos["branca" if fila == 8 - impressa else
                  "preta" if fila == impressa + 1 else "?"] += 1
            usados.append(g)
        elif horizontal and g.c in _COLUNAS:
            coluna = min(7, max(0, int((g.cx - x0) / casa)))
            letra = _COLUNAS.index(g.c)
            votos["branca" if letra == coluna else
                  "preta" if letra == 7 - coluna else "?"] += 1
            usados.append(g)
    return usados, _orientacao_dos_votos(votos)
