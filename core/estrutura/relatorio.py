"""As frases do motor de estrutura para o usuário, no topo dos relatórios (ME-08b, M-43).

**Por que existe.** Os relatórios — o do "Exportar → Livro", o do documento editorial e o do editor —
contavam páginas, caracteres e figuras, e nada do que o motor achou. Este módulo diz, em frases, o que
o usuário pode conferir: quantas partidas se leram inteiras e onde a primeira para, quantos
diagramas conferem com os lances, quantos itens foram à fila, quantos lances o PGN deixa de fora
depois da parada de uma partida, e se o motor falhou ou foi cancelado. Nenhuma métrica que precise de
referência (o CER, a precisão): o motor não sabe o que o livro diz, só o que o texto joga. Os números
da §5 (as contagens dos baldes) vão à parte, em `numeros_do_motor`, para a seção recolhida ou o JSON.
"""

from __future__ import annotations

from typing import Any, Optional, Sequence

from core.estrutura.modelo import EstruturaDoLivro, PartidaDoLivro


def frases_do_motor(estrutura: Optional[EstruturaDoLivro], *, itens: Sequence[Any] = (),
                    na_fila: Optional[int] = None, tempo_s: Optional[float] = None, falhou: bool = False,
                    cancelado: bool = False, abrir_no_editor: bool = False) -> list[str]:
    """As frases do topo do relatório. `itens` são os dados ao motor (para a página e o lance da
    primeira parada); `na_fila`, quantos itens do motor foram à fila (o modo `propor`)."""
    if cancelado:
        return ["Motor de estrutura cancelado: o livro já estava gravado, sem a conferência dos lances."]
    if falhou:
        return ["Motor de estrutura falhou: o livro saiu como no modo desligado (o motivo está no log)."]
    if estrutura is None:
        return []
    frases: list[str] = []
    partidas = list(estrutura.partidas)
    inteiras = sum(1 for p in partidas if p.estado == "integra")
    parciais = [p for p in partidas if p.estado == "parcial"]
    frase = f"{inteiras} partida(s) lida(s) inteira(s)"
    if parciais:
        primeira = min(parciais, key=lambda p: _ordem_da_parada(p))
        onde = _onde_parou(primeira, itens)
        frase += f"; {len(parciais)} param num lance" + (f" — a primeira {onde}" if onde else "")
    frases.append(frase + ".")
    conferem = sum(1 for lig in estrutura.ligacoes if lig.veredito == "confere")
    nao_conferem = sum(1 for lig in estrutura.ligacoes if lig.veredito in ("difere", "difere_por_marca"))
    if conferem or nao_conferem:
        frases.append(f"{conferem} diagrama(s) conferem com os lances, {nao_conferem} não conferem.")
    if na_fila is not None:
        frases.append(f"{na_fila} item(ns) do motor na fila de revisão.")
    perdidos = sum(_lances_depois_da_parada(p) for p in parciais)
    if perdidos:
        frases.append(f"Lances perdidos por truncamento (depois da parada de uma partida, fora do PGN): {perdidos}.")
    if partidas and abrir_no_editor:
        frases.append(f"{len(partidas)} partida(s) estruturada(s); para vê-las, Abrir no editor.")
    if tempo_s is not None:
        frases.append(f"Tempo do motor de estrutura: {tempo_s:.1f} s.")
    return frases


def numeros_do_motor(estrutura: Optional[EstruturaDoLivro]) -> dict:
    """Os números da §5 (os baldes, as suspeitas por código, as partidas por estado) para a seção
    recolhida do relatório ou o JSON."""
    if estrutura is None:
        return {}
    estados: dict[str, int] = {}
    for p in estrutura.partidas:
        estados[p.estado] = estados.get(p.estado, 0) + 1
    return {"contagens": dict(estrutura.contagens), "partidas": estados, "exercicios": len(estrutura.exercicios),
            "ligacoes": len(estrutura.ligacoes)}


def _ordem_da_parada(partida: PartidaDoLivro) -> tuple:
    a = partida.parada or (partida.ancoras[0] if partida.ancoras else None)
    return (a.pagina, a.item, a.inicio) if a is not None else (1 << 30, 0, 0)


def _onde_parou(partida: PartidaDoLivro, itens: Sequence[Any]) -> str:
    """"na p. 47, «Txe5»": a página impressa (a do PDF, contada de 1) e o trecho da parada."""
    parada = partida.parada
    if parada is None:
        return ""
    partes = []
    if parada.pagina >= 0:
        partes.append(f"na p. {parada.pagina + 1}")
    if 0 <= parada.item < len(itens) and parada.fim > parada.inicio:
        texto = getattr(itens[parada.item], "texto", "") or ""
        lido = texto[parada.inicio:parada.fim].strip()
        if lido:
            partes.append(f"em «{lido}»")
    return ", ".join(partes)


def _lances_depois_da_parada(partida: PartidaDoLivro) -> int:
    """Os lances da árvore da parcial que o PGN deixa de fora: os da linha principal depois da parada e
    todos os das variantes (M-41: variante só de partida íntegra)."""
    def contar(variante) -> int:
        return sum(1 + sum(contar(f) for f in filhas) for _l, filhas in zip(variante.lances, variante.filhas))

    total = contar(partida.principal)
    if partida.parada is None:
        return total - len(partida.principal.lances)
    k = 0
    caminho = partida.ultimo_lance_jogado
    while k < len(partida.principal.lances) and k < len(caminho) and partida.principal.lances[k].san == caminho[k]:
        k += 1
    return total - k


__all__ = ["frases_do_motor", "numeros_do_motor"]
