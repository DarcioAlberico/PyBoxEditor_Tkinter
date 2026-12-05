"""O relatório de estrutura: a árvore de cada partida de um livro real, para ler e julgar (M-73).

    python scripts/medidas/relatorio_de_estrutura.py "PDF/Dvoretsky…/….pdf" --caminho camada
    python scripts/medidas/relatorio_de_estrutura.py livro.pdf --caminho ocr --paginas 30-60 --saida pasta

**Por que existe** (ME-04a do motor de estrutura, M-73 da spec). É a primeira vez que o usuário vê a
estrutura que o motor reconhece num livro inteiro: lido pelo caminho de produção (a camada do PDF ou
o OCR), o livro passa pela árvore do núcleo (`core/estrutura/arvore.py`, em `marcar`), e o relatório
escreve, na pasta de saída:

- `relatorio.md`: por partida, o estado e o motivo, as páginas, os lances e as variantes; a
  **primeira falha** de cada partida, com o texto lido ao lado das alternativas e o contexto; e uma
  seção só com as **decisões arriscadas** (as hipóteses, os lemas, os empates, a raiz escolhida, as
  propostas, o roque inferido);
- `partidas.pgn`: o PGN do livro, com `{p. N}` em cada lance (a página do PDF, base 1), para abrir no
  ChessBase ou no Lichess — e relido pelo python-chess (ida e volta) antes de gravar;
- `amostra.json` e a seção da amostra no relatório: **o julgamento vira número**. Por semente,
  50 ramos (cada `(` aberto) e 20 partidas; quem julga responde sim ou não a três perguntas (o ponto
  do ramo está certo? o lado está certo? a linha está certa até o fim?), e o registro dá o intervalo
  de Wilson. As âncoras da amostra se gravam pelo SHA do texto em volta, e ficam congeladas: a ME-06
  se julga sobre as mesmas, às cegas. A M-73 é "não piora", e não um teste de ganho.

O que o usuário apontar de errado vira caso de teste e entra na contagem.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import random
import sys
import unicodedata
from pathlib import Path
from typing import Iterable, Optional

RAIZ = Path(__file__).resolve().parents[2]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

#: O que se sorteia para o julgamento.
RAMOS_DA_AMOSTRA = 50
PARTIDAS_DA_AMOSTRA = 20
PERGUNTAS = ("o ponto do ramo está certo?", "o lado está certo?", "a linha está certa até o fim?")
ARRISCADAS = ("hipotese", "lema", "empate", "raiz", "proposta", "roque_inferido")


def itens_das_paginas(paginas: Iterable, leitura: str = "camada") -> list:
    """Os itens neutros das `PaginaExtraida` do leitor (o adaptador mínimo; o `da_pagina.py` com
    os sinais tipográficos é da ME-04c)."""
    from core.estrutura.itens import ItemDeDiagrama, ItemDeTexto, ItemDeTitulo, Sinais
    from core.pagina import Figura, Paragrafo

    sinais = Sinais(None, None, None, None, "", leitura, "")
    itens = []
    for pagina in paginas:
        for k, bloco in enumerate(pagina.blocos):
            if isinstance(bloco, Figura):
                if bloco.fen:
                    itens.append(ItemDeDiagrama(bloco.fen, None, "", "", "", "", (), None))
            elif isinstance(bloco, Paragrafo):
                if bloco.titulo:
                    itens.append(ItemDeTitulo(bloco.texto, 1, None))
                else:
                    itens.append(ItemDeTexto(bloco.texto, (pagina.numero, k), sinais,
                                             tuple(tuple(j) for j in getattr(bloco, "juncoes", ()) or ())))
    return itens


def _sha(texto: str) -> str:
    return hashlib.sha256(unicodedata.normalize("NFKC", " ".join(texto.split())).encode("utf-8")).hexdigest()[:16]


def pgn_da_partida(partida, evento: str = "") -> str:
    """O PGN de uma partida da árvore, com `{p. N}` em cada lance e as variantes no lugar."""
    return str(jogo_da_partida(partida, evento))


def jogo_da_partida(partida, evento: str = ""):
    """O `chess.pgn.Game` de uma partida da árvore."""
    import chess
    import chess.pgn

    game = chess.pgn.Game()
    board = chess.Board(partida.fen_inicial)
    if partida.fen_inicial != chess.STARTING_FEN:
        game.setup(board)
    game.headers["Event"] = evento or "?"
    game.headers["Site"] = "?"
    game.headers["Annotator"] = f"motor de estrutura, partida {partida.id} ({partida.estado}"\
                                + (f"/{partida.motivo}" if partida.motivo else "") + ")"
    if partida.resultado is not None:
        game.headers["Result"] = partida.resultado.valor.replace("½", "1/2").replace("–", "-")

    def descer(no, variante) -> None:
        atual = no
        for lance, filhas in zip(variante.lances, variante.filhas):
            pai = atual
            filho = pai.add_variation(pai.board().parse_san(lance.san), comment=f"p. {lance.ancora.pagina + 1}",
                                      nags=set(lance.nags))
            for alternativa in filhas:
                descer(pai, alternativa)
            atual = filho

    descer(game, partida.principal)
    return game


def pgn_ida_e_volta(partida) -> bool:
    """O PGN gravado, relido pelo python-chess, dá os mesmos lances, variantes e comentários?"""
    import chess.pgn

    jogo = jogo_da_partida(partida)
    relido = chess.pgn.read_game(io.StringIO(str(jogo)))
    return relido is not None and not relido.errors and jogo.accept(
        chess.pgn.StringExporter(headers=False)) == relido.accept(chess.pgn.StringExporter(headers=False))


def _contexto(itens, ancora, largura: int = 70) -> str:
    texto = getattr(itens[ancora.item], "texto", "") or ""
    return " ".join(texto[max(0, ancora.inicio - largura):ancora.fim + largura].split())


def amostra(saida, itens, semente: int, ramos: int = RAMOS_DA_AMOSTRA,
            partidas: int = PARTIDAS_DA_AMOSTRA) -> dict:
    """O sorteio do julgamento: os ramos (cada `(` aberto) e as partidas, pela semente, com a
    âncora de cada um pelo SHA do texto em volta (congelada: a mesma semente sobre a mesma árvore
    sorteia os mesmos)."""
    sorteio = random.Random(semente)
    todos_os_ramos = [(pid, a) for tipo, pid, a, _t in saida.decisoes if tipo == "ramo"]
    escolhidos = sorted(sorteio.sample(range(len(todos_os_ramos)), min(ramos, len(todos_os_ramos))))
    com_lance = [p for p in saida.partidas if p.principal.lances]
    sorteadas = sorted(sorteio.sample(range(len(com_lance)), min(partidas, len(com_lance))))
    return {
        "semente": semente,
        "ramos": [{"partida": todos_os_ramos[k][0], "pagina": todos_os_ramos[k][1].pagina + 1,
                   "sha": _sha(_contexto(itens, todos_os_ramos[k][1])),
                   "texto": _contexto(itens, todos_os_ramos[k][1])} for k in escolhidos],
        "partidas": [{"partida": com_lance[k].id, "pagina": com_lance[k].ancoras[0].pagina + 1,
                      "lances": len(com_lance[k].principal.lances)} for k in sorteadas],
    }


def _contar_variantes(variante) -> int:
    pilha, total = [variante], 0
    while pilha:
        v = pilha.pop()
        for filhas in v.filhas:
            total += len(filhas)
            pilha.extend(filhas)
    return total


def relatorio(saida, itens, livro: str, caminho: str, sorteio: dict) -> str:
    """O relatório em Markdown."""
    linhas = [f"# Relatório de estrutura — {livro}", "", f"Caminho: `{caminho}`. Gerado pelo motor de "
              "estrutura (ME-04a), modo `marcar`.", ""]
    estados: dict[str, int] = {}
    for p in saida.partidas:
        chave = p.estado + (f"/{p.motivo}" if p.motivo else "")
        estados[chave] = estados.get(chave, 0) + 1
    linhas += ["## Resumo", "", f"- partidas: {len(saida.partidas)}"]
    linhas += [f"- {estado}: {n}" for estado, n in sorted(estados.items())]
    linhas += [f"- contagens: `{json.dumps(saida.contagens, ensure_ascii=False, sort_keys=True)}`", ""]
    linhas += ["## Partidas", "", "| partida | página | estado | lances | variantes |", "|---|---:|---|---:|---:|"]
    for p in saida.partidas:
        linhas.append(f"| `{p.id}` | {p.ancoras[0].pagina + 1} | {p.estado}"
                      + (f"/{p.motivo}" if p.motivo else "")
                      + f" | {len(p.principal.lances)} | {_contar_variantes(p.principal)} |")
    linhas += ["", "## A primeira falha de cada item", ""]
    vistas = set()
    for s in saida.suspeitas:
        if s.codigo not in ("lance_ilegal", "numero_fora_de_ordem", "lance_ambiguo") or s.ancora.item in vistas:
            continue
        vistas.add(s.ancora.item)
        alternativas = ", ".join(s.alternativas) or "—"
        proposta = saida.propostas.get(s.id, "")
        linhas.append(f"- p. {s.ancora.pagina + 1}, `{s.codigo}`: **{_contexto(itens, s.ancora, 0)}** — "
                      f"alternativas: {alternativas}" + (f"; proposta: {proposta}" if proposta else "")
                      + f"  \n  …{_contexto(itens, s.ancora)}…")
    linhas += ["", "## Decisões arriscadas", ""]
    for tipo in ARRISCADAS:
        desta = [(pid, a, t) for tp, pid, a, t in saida.decisoes if tp == tipo]
        linhas += [f"### {tipo} ({len(desta)})", ""]
        for pid, a, t in desta[:200]:
            linhas.append(f"- p. {a.pagina + 1} `{pid}`: {t} — …{_contexto(itens, a)}…")
        if len(desta) > 200:
            linhas.append(f"- (mais {len(desta) - 200})")
        linhas.append("")
    linhas += ["## Amostra para julgar", "", f"Semente {sorteio['semente']}. Para cada item: "
               + "; ".join(f"({k + 1}) {q}" for k, q in enumerate(PERGUNTAS)) + " — sim ou não.", "",
               "### Ramos", ""]
    for k, ramo in enumerate(sorteio["ramos"], 1):
        linhas.append(f"{k}. p. {ramo['pagina']}, partida `{ramo['partida']}`: …{ramo['texto']}…  "
                      "\n   (1) [ ] sim [ ] não (2) [ ] sim [ ] não (3) [ ] sim [ ] não")
    linhas += ["", "### Partidas", ""]
    for k, p in enumerate(sorteio["partidas"], 1):
        linhas.append(f"{k}. partida `{p['partida']}`, p. {p['pagina']}, {p['lances']} lances na principal "
                      "(no `partidas.pgn`)  \n   (1) [ ] sim [ ] não (2) [ ] sim [ ] não (3) [ ] sim [ ] não")
    return "\n".join(linhas) + "\n"


def wilson(certos: int, total: int, z: float = 1.96) -> tuple[float, float]:
    """O intervalo de Wilson de uma proporção (o registro da M-73: 48 de 50 dão [0,87; 0,99])."""
    if not total:
        return 0.0, 1.0
    p = certos / total
    centro = (p + z * z / (2 * total)) / (1 + z * z / total)
    meia = z * ((p * (1 - p) / total + z * z / (4 * total * total)) ** 0.5) / (1 + z * z / total)
    return round(centro - meia, 2), round(centro + meia, 2)


def construir_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0],
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--caminho", choices=("camada", "ocr"), default="camada")
    parser.add_argument("--paginas", default=None, help="intervalo, como 30-60 (base 1)")
    parser.add_argument("--idioma", default="en")
    parser.add_argument("--semente", type=int, default=73)
    parser.add_argument("--saida", type=Path, default=None)
    return parser


def main(argv: Optional[list[str]] = None) -> int:
    from core.estrutura import arvore
    from scripts.medidas import medir_estrutura as me

    args = construir_parser().parse_args(argv)
    paginas = None
    if args.paginas:
        inicio, _, fim = args.paginas.partition("-")
        paginas = list(range(int(inicio) - 1, int(fim or inicio)))
    lidas = me.ler_livro(args.pdf, args.caminho, paginas, args.idioma)
    itens = itens_das_paginas(lidas, "camada" if args.caminho == "camada" else "imagem")
    saida = arvore.arvore_do_livro(itens, idioma=args.idioma)
    destino = args.saida or (RAIZ / "benchmarks" / "estrutura" / "relatorios" / f"{args.pdf.stem[:40]}-{args.caminho}")
    destino.mkdir(parents=True, exist_ok=True)
    pgns, voltaram = [], 0
    for partida in saida.partidas:
        if not partida.principal.lances:
            continue
        pgns.append(pgn_da_partida(partida, args.pdf.stem))
        voltaram += pgn_ida_e_volta(partida)
    (destino / "partidas.pgn").write_text("\n\n".join(pgns) + "\n", encoding="utf-8", newline="\n")
    sorteio = amostra(saida, itens, args.semente)
    sorteio.update(livro=args.pdf.name, caminho=args.caminho)
    # A amostra congelada vai ao git sem texto de livro: o SHA do texto em volta, a página e a
    # partida bastam para achar o mesmo ramo depois (o relatório e o PGN ficam fora do git).
    congelada = {**sorteio, "ramos": [{k: v for k, v in r.items() if k != "texto"} for r in sorteio["ramos"]]}
    nome = f"amostra_m73_{args.pdf.stem[:24].strip()}-{args.caminho}.json".replace(" ", "_").replace("'", "")
    (RAIZ / "benchmarks" / "estrutura" / nome).write_text(
        json.dumps(congelada, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    (destino / "relatorio.md").write_text(relatorio(saida, itens, args.pdf.name, args.caminho, sorteio),
                                          encoding="utf-8", newline="\n")
    print(f"{destino}: {len(saida.partidas)} partidas, {len(pgns)} no PGN ({voltaram} voltaram iguais)")
    return 0 if voltaram == len(pgns) else 1


if __name__ == "__main__":
    raise SystemExit(main())
