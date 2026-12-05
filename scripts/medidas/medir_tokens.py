"""A régua dos tokens da ME-03b: o que o tokenizador do núcleo muda no replay (M-80).

    python scripts/medidas/medir_tokens.py --json antes.json        # no HEAD de antes
    python scripts/medidas/medir_tokens.py --comparar-com antes.json

**Por que existe.** A ME-03b corrige o tokenizador do núcleo (`core/estrutura/tokens.py`): a
letra de peça de outro idioma deixa de virar peão, o `g16` deixa de virar `g1`, o número das
negras ganha as formas que faltavam. Cada correção pode também estragar: um token novo pode
fazer o replay jogar o que não estava escrito. Esta régua mede, **antes da primeira edição e
depois de cada uma**, com o tokenizador do núcleo e o replay estrito da régua de estrutura
(`medir_estrutura.replay_estrito`):

- **(a) jogados** — lances que o replay joga; não cai em nenhum livro;
- **(b) falso jogado** — lance jogado na leitura do OCR que não está entre os jogados da
  referência humana da mesma página (`g1` de `g16`, `Nf3e5`); não sobe;
- **(c) lado trocado** — lance jogado pelo lado contrário ao que o número diz; não sobe;
- **(d) controle negativo** — `a1-h8 diagonal`, `h7-g6-f7` não jogam;
- **a tokenização** — os lances de `tokens(leitura)` contra os de `tokens(referência)`, por
  página (iguais ÷ os da referência); nenhuma página com a fração abaixo da da base (a fração, e
  não o número: o token que deixa de ser lance — a colocação `W♔d1` — sai dos dois lados).

Sobre as referências das quatro páginas do corpus e a leitura do OCR delas (a última rodada com
predições), o Kasparov (o EPUB, parágrafos de notação) e o Dvoretsky pela camada. As quatro
regras saem com os valores da base escritos no registro do primeiro commit da fase.
"""

from __future__ import annotations

import argparse
import difflib
import json
import sys
from pathlib import Path
from typing import Iterable, Optional

RAIZ = Path(__file__).resolve().parents[2]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from scripts.medidas import medir_estrutura as me  # noqa: E402
from scripts.medidas import tokens_da_regua as regua  # noqa: E402

REFERENCIAS = RAIZ / "benchmarks" / "corpus_v2" / "references"
PAGINAS = {
    "aagaard-calculation-p030": "aagaard_calculation_p030.txt",
    "nunn-rook-endings-p237": "nunn_rook_endings_p237.txt",
    "yusupov-evolution-1-p034": "yusupov_evolution_1_p034.txt",
    "yusupov-evolution-1-p047": "yusupov_evolution_1_p047.txt",
}
CONTROLES_NEGATIVOS = ("1.e4 e5 and the a1-h8 diagonal is open", "1.e4 e5 the march h7-g6-f7 is slow")


def tokens_do_nucleo(texto: str) -> list:
    """Os tokens do núcleo no formato da régua: número (com o lado) e lance (todo lance do
    núcleo entra como `ancorado`: é o núcleo que se mede, e não o estrato da régua)."""
    from core.estrutura import tokens

    saida = []
    for t in tokens.tokens(texto):
        if t.tipo == "numero":
            saida.append(regua.Token(t.texto, t.inicio, t.fim, "numero", numero=t.numero or 0,
                                     negras=t.lado == "b"))
        elif t.tipo == "lance":
            saida.append(regua.Token(t.texto, t.inicio, t.fim, "lance", estrato="ancorado",
                                     lance=tokens.lance_em_san(t.texto)))
    return saida


def _jogados(blocos: list) -> tuple[list, int]:
    """Os lances jogados pelo replay (o texto de cada um) e os de lado trocado."""
    resultado = me.replay_estrito(blocos, tokenizador=tokens_do_nucleo)
    jogados = [texto for balde, texto in resultado.eventos if balde == "jogado"]
    return jogados, _lado_trocado(blocos)


def _lado_trocado(blocos: list) -> int:
    """Lances que o replay jogaria pelo lado contrário ao do número que os precede."""
    import chess

    trocados = 0
    for bloco in blocos:
        if bloco.tipo != "texto":
            continue
        board: Optional[chess.Board] = None
        esperado = None
        for t in tokens_do_nucleo(bloco.texto):
            if t.tipo == "numero":
                esperado = not t.negras
                if board is None and t.numero == 1 and esperado:
                    board = chess.Board()
                continue
            if board is None:
                continue
            movimento = me.jogar(board, t.lance)
            if movimento is None:
                board = None
                continue
            if esperado is not None and board.turn != esperado:
                trocados += 1
            board.push(movimento)
            esperado = None
    return trocados


def _paginas_da_rodada(predicoes: Path) -> dict:
    return {json.loads(linha)["id"]: json.loads(linha)["texto"]
            for linha in predicoes.read_text(encoding="utf-8").splitlines() if linha.strip()}


def _blocos_de_texto(texto: str) -> list:
    return [me.Bloco(1, "titulo", texto="")] + [me.Bloco(1, "texto", texto=linha)
                                                 for linha in texto.splitlines() if linha.strip()]


def _iguais(referencia: str, leitura: str) -> tuple[int, int]:
    """Os lances de `tokens(referência)` que a leitura tem, na ordem (iguais, total)."""
    from core.estrutura import tokens

    certos = [t.texto for t in tokens.tokens(referencia) if t.tipo == "lance"]
    lidos = [t.texto for t in tokens.tokens(leitura) if t.tipo == "lance"]
    casados = sum(b.size for b in difflib.SequenceMatcher(None, certos, lidos,
                                                          autojunk=False).get_matching_blocks())
    return casados, len(certos)


def medir_paginas(predicoes: Path) -> dict:
    lidas = _paginas_da_rodada(predicoes)
    saida = {}
    for pid, arquivo in PAGINAS.items():
        referencia = (REFERENCIAS / arquivo).read_text(encoding="utf-8")
        leitura = lidas.get(pid, "")
        jog_ref, trocado_ref = _jogados(_blocos_de_texto(referencia))
        jog_lido, trocado_lido = _jogados(_blocos_de_texto(leitura))
        falso = sum(1 for x in jog_lido if x not in jog_ref)
        iguais, total = _iguais(referencia, leitura)
        saida[pid] = {"jogados_referencia": len(jog_ref), "jogados_leitura": len(jog_lido),
                      "falso_jogado": falso, "lado_trocado_referencia": trocado_ref,
                      "lado_trocado_leitura": trocado_lido,
                      "tokenizacao": {"iguais": iguais, "da_referencia": total}}
    return saida


def medir_kasparov(epub: Path) -> dict:
    from core.editor import epub as leitor
    from core.editor import modelo

    livro, _relatorio = leitor.ler(str(epub))
    blocos = []
    for capitulo in livro.capitulos:
        blocos.append(me.Bloco(0, "titulo", texto=capitulo.titulo))
        for bloco in capitulo.blocos:
            if isinstance(bloco, modelo.Diagrama):
                blocos.append(me.Bloco(0, "figura", fen=bloco.fen))
            elif isinstance(bloco, modelo.Titulo):
                blocos.append(me.Bloco(0, "titulo", texto=modelo.texto_de(bloco)))
            elif isinstance(bloco, modelo.Paragrafo):
                # Todo parágrafo: o EPUB convertido não marca a notação com estilo próprio.
                blocos.append(me.Bloco(0, "texto", texto=modelo.texto_de(bloco)))
    jogados, trocado = _jogados(blocos)
    return {"jogados": len(jogados), "lado_trocado": trocado}


def medir_dvoretsky(pdf: Path) -> dict:
    from core import pdf_nativo

    paginas = pdf_nativo.extrair(str(pdf), diagramas="recorte").paginas
    jogados, trocado = _jogados(me.blocos_das_paginas(paginas))
    return {"jogados": len(jogados), "lado_trocado": trocado}


def controle_negativo() -> dict:
    saida = {}
    for texto in CONTROLES_NEGATIVOS:
        jogados, _t = _jogados(_blocos_de_texto(texto))
        # Os dois primeiros (`e4 e5`) são a abertura do controle; o que passa deles é falso.
        saida[texto] = max(0, len(jogados) - 2)
    return saida


def medir(predicoes: Path, kasparov: Optional[Path], dvoretsky: Optional[Path]) -> dict:
    medida = {"regua": regua.sha256_da_regua(), "predicoes": predicoes.name,
              "paginas": medir_paginas(predicoes), "controle_negativo": controle_negativo()}
    if kasparov is not None and kasparov.exists():
        medida["kasparov"] = medir_kasparov(kasparov)
    if dvoretsky is not None and dvoretsky.exists():
        medida["dvoretsky"] = medir_dvoretsky(dvoretsky)
    return medida


def _fracao(tokenizacao: dict) -> float:
    total = tokenizacao.get("da_referencia", 0)
    return tokenizacao.get("iguais", 0) / total if total else 1.0


def comparar(antes: dict, agora: dict) -> list[str]:
    """As quatro regras e a tokenização: o que piorou, em frase."""
    falhas = []
    for pid, a in antes["paginas"].items():
        b = agora["paginas"].get(pid, {})
        for chave in ("jogados_referencia", "jogados_leitura"):
            if b.get(chave, 0) < a[chave]:
                falhas.append(f"{pid}: {chave} caiu ({a[chave]} → {b.get(chave)})")
        for chave in ("falso_jogado", "lado_trocado_leitura", "lado_trocado_referencia"):
            if b.get(chave, 0) > a[chave]:
                falhas.append(f"{pid}: {chave} subiu ({a[chave]} → {b.get(chave)})")
        # A fração dos lances da referência que a leitura casa, e não o número: quando o
        # tokenizador deixa de chamar de lance o que não é (a colocação `W♔d1`), a referência e
        # a leitura perdem o mesmo token, e o número cai sem a leitura piorar.
        if _fracao(b.get("tokenizacao", {})) < _fracao(a["tokenizacao"]) - 1e-9:
            falhas.append(f"{pid}: tokenização abaixo da base")
    for texto, n in agora["controle_negativo"].items():
        if n:
            falhas.append(f"controle negativo jogou {n}: {texto!r}")
    for livro in ("kasparov", "dvoretsky"):
        if livro in antes and livro in agora:
            if agora[livro]["jogados"] < antes[livro]["jogados"]:
                falhas.append(f"{livro}: jogados caiu")
            if agora[livro]["lado_trocado"] > antes[livro]["lado_trocado"]:
                falhas.append(f"{livro}: lado trocado subiu")
    return falhas


def construir_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--predicoes", type=Path, default=None,
                        help="o .predicoes.jsonl de uma rodada; sem ele, o mais recente")
    parser.add_argument("--kasparov", type=Path,
                        default=RAIZ / "Kasparov - The Dynamic Benko Gambit (2012).epub")
    parser.add_argument("--dvoretsky", type=Path, default=None)
    parser.add_argument("--json", type=Path, default=None)
    parser.add_argument("--comparar-com", type=Path, default=None)
    return parser


def _mais_recente() -> Path:
    from config.paths import pasta_das_rodadas
    return sorted(pasta_das_rodadas().glob("*.predicoes.jsonl"))[-1]


def main(argv: Optional[Iterable[str]] = None) -> int:
    for fluxo in (sys.stdout, sys.stderr):
        reconfigurar = getattr(fluxo, "reconfigure", None)
        if callable(reconfigurar):
            reconfigurar(encoding="utf-8", errors="replace")
    args = construir_parser().parse_args(argv)
    dvoretsky = args.dvoretsky
    if dvoretsky is None:
        candidatos = sorted((RAIZ / "PDF").glob("Dvoretsky*/*.pdf"))
        dvoretsky = candidatos[0] if candidatos else None
    medida = medir(args.predicoes or _mais_recente(), args.kasparov, dvoretsky)
    print(json.dumps(medida, ensure_ascii=False, indent=1))
    if args.json:
        args.json.write_text(json.dumps(medida, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    if args.comparar_com:
        falhas = comparar(json.loads(args.comparar_com.read_text(encoding="utf-8")), medida)
        for falha in falhas:
            print("PIOROU:", falha)
        return 1 if falhas else 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
