"""
O PGN do capítulo e do livro (ED-12; SPEC_EDITOR §11.8, §11.3; ME-09 do motor de estrutura, M-41).

## Um escritor só, lido da árvore do motor

Até a ME-09 o PGN saía de um `_Escritor` próprio, que percorria os tokens de novo: o comentário que
abre uma variante ia ao lance de antes, o NAG antes do primeiro lance sumia, o `Round` recomeçava em
cada capítulo, a partida que parava num lance ilegal acabava calada e os exercícios não existiam.
Agora o capítulo (ou o livro inteiro) vira os itens do motor (`estrutura_do_livro`), o motor monta a
árvore (`estruturar`, em `marcar`) e o escritor do núcleo (`core/estrutura/pgn_do_livro.py`) a
escreve: uma partida por partida do livro e uma por exercício, as sete tags, `Round`
"capítulo.partida" único no livro, `[Annotator]` com o autor, a parcial avisada no próprio PGN.

## De onde vem o nome

O nome do cabeçalho ("Kasparov – Karpov") vira `White`/`Black` quando o texto é do usuário (o bloco
sem `Origem`, digitado ou colado no editor) ou foi lido da camada do PDF (`Origem.leitura`, que o
`importar_ir` preenche desde a ME-08a). O lido pelo OCR — e o do documento que não diz a leitura —
vai só como comentário (invariante 23).

## O NAG marcado

O NAG que o usuário marcou com o código (`Trecho.nag`, a paleta) vale pelo código: o símbolo
ambíguo (`=`, `∞`) marcado como `$10` entra no motor como `$10`.
"""

from __future__ import annotations

import dataclasses
import os
import re
from dataclasses import dataclass, field
from typing import Callable, Optional, Sequence

from core.editor import modelo, xadrez
from core.editor.conversao import Cronometro, RelatorioDeConversao
from core.editor.modelo import Bloco, Capitulo, Diagrama, Livro, Paragrafo, Titulo

RESULTADOS = {"1-0": "1-0", "0-1": "0-1", "½-½": "1/2-1/2", "1/2-1/2": "1/2-1/2", "*": "*"}


@dataclass
class Partida:
    """O que uma partida do capítulo tem antes de virar `chess.pgn.Game`."""

    cabecalhos: dict[str, str]
    fen_inicial: str = ""
    blocos: list[Bloco] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)
    lances: int = 0


def _uma_linha(valor: str) -> str:
    return " ".join(str(valor).split())


def cabecalho_proximo(blocos: Sequence[Bloco], inicio: int) -> tuple[str, str]:
    """`(White, Black)` do "Nome – Nome" no título/cabeçalho mais próximo antes (ou no começo) do segmento."""
    for k in range(inicio, -1, -1):
        bloco = blocos[k]
        if isinstance(bloco, Paragrafo) and (isinstance(bloco, Titulo)
                                             or bloco.estilo in ("cabecalho-diagrama", "legenda")):
            m = xadrez._RE_CABECALHO.match(modelo.texto_de(bloco))
            if m:
                return m.group("a").strip(), m.group("b").strip()
            if isinstance(bloco, Titulo) and k < inicio:
                break
    return "?", "?"


def tem_lance(blocos: Sequence[Bloco]) -> bool:
    return any(isinstance(b, Paragrafo) and not isinstance(b, Titulo) and xadrez.e_notacao(b)
               and any(t.tipo == "lance" for t in xadrez.tokens(xadrez._texto_de_notacao(b))) for b in blocos)


# ----------------------------------------------------------------------
# O capítulo e o livro como itens do motor
# ----------------------------------------------------------------------

def _texto_com_nags_marcados(bloco: Paragrafo) -> str:
    """O texto do parágrafo com o NAG marcado pelo código dele (`$n`) onde o símbolo sozinho é ambíguo
    ou não tem código: o motor lê o `$n` como o NAG que o usuário escolheu."""
    from core.estrutura.tokens import codigo_nag

    if not any(t.papel == "nag" and t.nag is not None for t in bloco.trechos):
        return modelo.texto_de(bloco)
    partes = []
    for t in bloco.trechos:
        texto = t.texto
        if t.papel == "nag" and t.nag is not None and codigo_nag(texto.strip()) != int(t.nag):
            texto = f" ${int(t.nag)} "
        partes.append(("\n" if t.quebra_antes else "") + texto)
    return "".join(partes)


def _itens(capitulos: Sequence[tuple[int, Capitulo]]):
    """Os itens do motor dos capítulos (`estrutura_do_livro`, um item por título, parágrafo e
    diagrama), o bloco de cada item e o número do capítulo de cada um."""
    from core.editor.estrutura_do_livro import itens_do_capitulo
    from core.estrutura.itens import ItemDeTexto

    itens, blocos, numeros = [], [], []
    for indice, cap in capitulos:
        dele = [b for b in cap.blocos if isinstance(b, (Titulo, Paragrafo, Diagrama))]
        for item, bloco in zip(itens_do_capitulo(cap, indice), dele):
            if isinstance(item, ItemDeTexto) and isinstance(bloco, Paragrafo):
                texto = _texto_com_nags_marcados(bloco)
                if texto != item.texto:
                    item = dataclasses.replace(item, texto=texto)
            itens.append(item)
            blocos.append(bloco)
            numeros.append(indice + 1)
    return itens, blocos, numeros


def _autor(livro: Livro | None) -> str:
    if livro is None:
        return ""
    return ", ".join(p.nome for p in livro.metadados.autores if getattr(p, "nome", ""))


def _pgn(capitulos: Sequence[tuple[int, Capitulo]], livro: Livro | None, relatorio: RelatorioDeConversao, *,
         latin1: bool = False, cancelar: Optional[Callable[[], None]] = None,
         progresso: Optional[Callable[[int, int], None]] = None) -> str:
    from core.estrutura.motor import estruturar
    from core.estrutura.pgn_do_livro import OpcoesDoPgn, pgn_do_livro

    itens, blocos, numeros = _itens(capitulos)
    idioma = (livro.metadados.idioma if livro is not None else "en") or "en"
    estrutura = estruturar(itens, idioma=idioma.split("-")[0], modo="marcar", cancelar=cancelar,
                           progresso=progresso)
    titulo = livro.metadados.titulo if livro is not None else ""
    opcoes = OpcoesDoPgn(titulo=titulo, autor=_autor(livro), latin1=latin1)

    def nome_vale(k: int) -> bool:
        # O texto do usuário vale, e o lido pela camada; o do OCR (ou sem leitura dita) não.
        if not 0 <= k < len(blocos):
            return False
        origem = getattr(blocos[k], "origem", None)
        return origem is None or origem.leitura == "camada"

    def capitulo(k: int) -> int:
        return numeros[k] if 0 <= k < len(numeros) else 1

    saida = pgn_do_livro(itens, estrutura, opcoes, capitulo_do_item=capitulo, nome_vale=nome_vale)
    for aviso in saida.avisos:
        relatorio.aviso(aviso)
    for suspeita in estrutura.suspeitas:
        if suspeita.codigo in xadrez.CODIGOS_DO_VALIDAR:
            relatorio.aviso(f"capítulo {numeros[suspeita.ancora.item] if suspeita.ancora.item < len(numeros) else '?'}:"
                            f" {suspeita.mensagem}")
    relatorio.metadados["partidas"] = saida.contagens["partidas"]
    relatorio.metadados["contagens"] = dict(saida.contagens)
    # As frases do motor para o topo do relatório (ME-08b, M-43).
    from core.estrutura.relatorio import frases_do_motor, numeros_do_motor

    relatorio.metadados["frases_do_motor"] = frases_do_motor(estrutura, itens=itens)
    relatorio.metadados["numeros_do_motor"] = numeros_do_motor(estrutura)
    return saida.texto


def _indice_do_capitulo(cap: Capitulo, livro: Livro | None) -> int:
    if livro is not None:
        for k, outro in enumerate(livro.capitulos):
            if outro is cap:
                return k
    return 0


def texto_do_capitulo(cap: Capitulo, livro: Livro | None = None,
                      relatorio: RelatorioDeConversao | None = None) -> str:
    """O PGN do capítulo como texto (uma partida por partida e por exercício); os avisos vão ao
    `relatorio`, se dado."""
    relatorio = relatorio if relatorio is not None else RelatorioDeConversao(formato="pgn")
    return _pgn([(_indice_do_capitulo(cap, livro), cap)], livro, relatorio)


def texto_do_livro(livro: Livro, relatorio: RelatorioDeConversao | None = None, *, latin1: bool = False,
                   cancelar: Optional[Callable[[], None]] = None,
                   progresso: Optional[Callable[[int, int], None]] = None) -> str:
    """O PGN do livro inteiro (M-41): o `Round` é único no livro, "capítulo.partida"."""
    relatorio = relatorio if relatorio is not None else RelatorioDeConversao(formato="pgn")
    return _pgn(list(enumerate(livro.capitulos)), livro, relatorio, latin1=latin1, cancelar=cancelar,
                progresso=progresso)


def _gravar(caminho: str, texto: str, latin1: bool) -> None:
    from core.escrita_atomica import gravar_atomico

    if latin1:
        # O texto já vem só com o que o Latin-1 tem (`para_latin1`).
        gravar_atomico(caminho, texto.encode("latin-1"))
    else:
        gravar_atomico(caminho, texto)


def escrever(cap: Capitulo, caminho: str, livro: Livro | None = None) -> RelatorioDeConversao:
    """Exportar PGN do capítulo…: grava o PGN em `caminho` (UTF-8, `\\n`) e devolve o relatório (§10.8)."""
    caminho = os.fspath(caminho)
    relatorio = RelatorioDeConversao(formato="pgn", arquivos=[caminho])
    with Cronometro(relatorio):
        texto = texto_do_capitulo(cap, livro, relatorio)
        _gravar(caminho, texto, False)
        relatorio.capitulos = 1
        relatorio.blocos = len(cap.blocos)
        relatorio.diagramas_png = sum(1 for b in cap.blocos if isinstance(b, Diagrama) and b.modo == "png")
        relatorio.diagramas_fonte = sum(1 for b in cap.blocos if isinstance(b, Diagrama) and b.modo == "fonte")
        relatorio.notas = len(cap.notas)
    return relatorio


def escrever_livro(livro: Livro, caminho: str, *, latin1: bool = False,
                   cancelar: Optional[Callable[[], None]] = None,
                   progresso: Optional[Callable[[int, int], None]] = None) -> RelatorioDeConversao:
    """Exportar PGN do livro… (M-41): o livro inteiro num arquivo; `latin1` grava para o ChessBase."""
    caminho = os.fspath(caminho)
    relatorio = RelatorioDeConversao(formato="pgn", arquivos=[caminho])
    with Cronometro(relatorio):
        texto = texto_do_livro(livro, relatorio, latin1=latin1, cancelar=cancelar, progresso=progresso)
        _gravar(caminho, texto, latin1)
        relatorio.capitulos = len(livro.capitulos)
        relatorio.blocos = sum(len(c.blocos) for c in livro.capitulos)
        relatorio.notas = sum(len(c.notas) for c in livro.capitulos)
    return relatorio


def partidas_do_livro(livro: Livro) -> list[tuple[Capitulo, int, str, str]]:
    """`(capítulo, número da partida no livro, White, Black)` de todo segmento — é o que o índice de partidas lista."""
    saida: list[tuple[Capitulo, int, str, str]] = []
    n = 0
    for cap in livro.capitulos:
        blocos = list(cap.blocos)
        for seg in xadrez.segmentos(blocos):
            if not tem_lance(blocos[seg.inicio:seg.fim]):
                continue
            n += 1
            white, black = cabecalho_proximo(blocos, seg.inicio)
            saida.append((cap, n, white, black))
    return saida


_RE_TAG = re.compile(r'^\[(\w+)\s+"(.*)"\]$', re.M)


def tags(texto_pgn: str) -> list[dict[str, str]]:
    """Os cabeçalhos de cada partida de um texto PGN (o que os testes conferem sem o `chess.pgn`)."""
    saida: list[dict[str, str]] = []
    atual: dict[str, str] = {}
    for linha in texto_pgn.splitlines():
        m = _RE_TAG.match(linha)
        if m:
            atual[m.group(1)] = m.group(2)
        elif atual and linha.strip():
            saida.append(atual)
            atual = {}
    if atual:
        saida.append(atual)
    return saida


__all__ = ["escrever", "escrever_livro", "texto_do_capitulo", "texto_do_livro", "partidas_do_livro", "tags",
           "cabecalho_proximo", "tem_lance", "Partida", "RESULTADOS"]
