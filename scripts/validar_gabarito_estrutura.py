"""O validador do gabarito de estrutura (ME-01 do motor de estrutura, M-07 e M-74).

    python scripts/validar_gabarito_estrutura.py                 # todo gabarito de benchmarks/estrutura/
    python scripts/validar_gabarito_estrutura.py arquivo.json …

**Por que existe.** O motor de estrutura se mede contra um gabarito: por **exemplo** (do diagrama
numerado até o próximo delimitador, com todas as páginas que ele cobre), a função de cada parágrafo,
os diagramas (caixa, FEN, `tipo`, lado, orientação, a âncora no nó da árvore), as partidas em PGN com o
início e a continuação, os exercícios e se o exemplo foi `conferido`. Um gabarito errado mede o motor
errado; este script recusa o que não pode estar certo:

- o FEN do diagrama de `tipo` `posicao` é legal para o lado (`chess.Board.is_valid()`); o
  `ilustrativo` só precisa das 64 casas (no Dvoretsky há diagrama sem os dois reis) — conta para a
  posição exata, nunca para o FEN exato;
- o lado é `w`, `b` ou `"?"` (nem a legenda nem o primeiro lance o provam): o `"?"` sai do
  denominador do FEN exato (`denominador_do_fen_exato`);
- a função de cada parágrafo é do vocabulário da §4.5; a âncora do diagrama aponta uma partida que
  existe, ou é `null` com um motivo da §4.6c (g);
- o PGN de cada partida reabre no python-chess sem erro;
- **não há texto de livro** (M-74: o formato não espera a D-2): de cada parágrafo só o prefixo de até
  30 caracteres, o SHA-256 do texto em NFKC e a caixa; os comentários do PGN, idem. O texto se
  rederiva da fonte na hora de medir;
- com a referência de texto da página à mão (as 4 páginas do corpus), o SHA e o prefixo de cada
  parágrafo existem nela.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import sys
import unicodedata
from pathlib import Path
from typing import Iterable, Optional

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

#: O vocabulário das funções (§4.5).
FUNCOES = ("principal", "variante", "comentario", "misto", "cabecalho_partida", "enunciado", "solucao",
           "titulo", "regra", "")
#: Os motivos da âncora nula (§4.6c (g)).
MOTIVOS_SEM_ANCORA = ("abre_partida", "exercicio", "hipotetico", "ilustrativo")
TIPOS_DE_DIAGRAMA = ("posicao", "ilustrativo")
LADOS = ("w", "b", "?")
#: O tamanho máximo de um texto vindo do livro no gabarito (o prefixo; um comentário do PGN).
PREFIXO_MAXIMO = 30


def sha_do_texto(texto: str) -> str:
    """O SHA-256 do texto do parágrafo, em NFKC e com os espaços normalizados."""
    return hashlib.sha256(" ".join(unicodedata.normalize("NFKC", texto).split()).encode("utf-8")).hexdigest()


def _fen_valido(fen: str, tipo: str, lado: str) -> Optional[str]:
    import chess

    campos = str(fen or "").split()
    if not campos:
        return "sem FEN"
    try:
        board = chess.Board(None)
        board.set_board_fen(campos[0])
    except ValueError:
        return f"FEN ilegível: {fen}"
    if tipo == "ilustrativo":
        return None
    board.turn = lado != "b"
    if lado == "?":
        if not any(_valido_para(board, t) for t in (True, False)):
            return f"FEN de posição inválido para os dois lados: {fen}"
        return None
    return None if _valido_para(board, lado == "w") else f"FEN de posição inválido para o lado {lado}: {fen}"


def _valido_para(board, brancas: bool) -> bool:
    b = board.copy()
    b.turn = brancas
    return b.is_valid()


def _comentarios_do_pgn(pgn: str) -> tuple[list[str], list[str]]:
    """Os comentários do PGN e os erros da leitura."""
    import chess.pgn

    jogo = chess.pgn.read_game(io.StringIO(pgn))
    if jogo is None:
        return [], ["PGN vazio"]
    comentarios, pilha = [jogo.comment], [jogo]
    while pilha:
        no = pilha.pop()
        for filho in no.variations:
            comentarios.append(filho.comment)
            pilha.append(filho)
    return [c for c in comentarios if c], [str(e) for e in jogo.errors]


def validar(gabarito: dict, referencia: Optional[Iterable[str]] = None) -> list[str]:
    """Os erros do gabarito (vazio quando está bom). `referencia` são os parágrafos de texto da
    página, quando se tem (as 4 páginas do corpus): o SHA e o prefixo de cada parágrafo têm de estar lá."""
    erros: list[str] = []
    for chave in ("exemplo", "paginas", "paragrafos", "diagramas", "partidas", "conferido"):
        if chave not in gabarito:
            erros.append(f"falta a chave `{chave}`")
    if erros:
        return erros
    paginas = set(gabarito["paginas"])
    if not isinstance(gabarito["conferido"], bool):
        erros.append("`conferido` não é true nem false")
    por_sha = None
    if referencia is not None:
        por_sha = {sha_do_texto(t): t for t in referencia if t.strip()}
    for k, p in enumerate(gabarito["paragrafos"]):
        onde = f"parágrafo {k}"
        if p.get("pagina") not in paginas:
            erros.append(f"{onde}: a página {p.get('pagina')} não está em `paginas` do exemplo")
        if p.get("funcao") not in FUNCOES:
            erros.append(f"{onde}: função fora do vocabulário: {p.get('funcao')!r}")
        prefixo = p.get("prefixo", "")
        if len(prefixo) > PREFIXO_MAXIMO:
            erros.append(f"{onde}: o prefixo passa de {PREFIXO_MAXIMO} caracteres (texto de livro)")
        sha = p.get("sha", "")
        if len(sha) != 64:
            erros.append(f"{onde}: o SHA não é um SHA-256")
        caixa = p.get("caixa")
        if caixa is not None and (len(caixa) != 4 or not all(isinstance(v, (int, float)) for v in caixa)):
            erros.append(f"{onde}: a caixa não tem 4 números")
        if por_sha is not None:
            texto = por_sha.get(sha)
            if texto is None:
                erros.append(f"{onde}: o SHA não está na referência da página")
            elif not " ".join(unicodedata.normalize("NFKC", texto).split()).startswith(prefixo.strip()):
                erros.append(f"{onde}: o prefixo não começa o parágrafo da referência")
    ids = {p.get("id") for p in gabarito["partidas"]}
    for k, d in enumerate(gabarito["diagramas"]):
        onde = f"diagrama {k}"
        tipo, lado = d.get("tipo"), d.get("lado")
        if tipo not in TIPOS_DE_DIAGRAMA:
            erros.append(f"{onde}: tipo fora de {TIPOS_DE_DIAGRAMA}: {tipo!r}")
        if lado not in LADOS:
            erros.append(f"{onde}: lado fora de {LADOS}: {lado!r}")
        problema = _fen_valido(d.get("fen"), tipo, lado)
        if problema:
            erros.append(f"{onde}: {problema}")
        if d.get("pagina") not in paginas:
            erros.append(f"{onde}: a página {d.get('pagina')} não está em `paginas` do exemplo")
        ancora = d.get("ancora")
        if ancora is None:
            if d.get("motivo") not in MOTIVOS_SEM_ANCORA:
                erros.append(f"{onde}: âncora nula sem motivo de {MOTIVOS_SEM_ANCORA}")
        elif ancora.get("partida") not in ids or not isinstance(ancora.get("caminho"), list):
            erros.append(f"{onde}: a âncora aponta uma partida que não existe")
    for k, partida in enumerate(gabarito["partidas"]):
        onde = f"partida {partida.get('id', k)}"
        comentarios, falhas = _comentarios_do_pgn(partida.get("pgn", ""))
        erros += [f"{onde}: o PGN não reabre: {f}" for f in falhas]
        if any(len(c) > PREFIXO_MAXIMO for c in comentarios):
            erros.append(f"{onde}: comentário de PGN com mais de {PREFIXO_MAXIMO} caracteres (texto de livro)")
        inicio = partida.get("inicio") or {}
        if not {"fen", "numero", "lado", "pilha"} <= set(inicio):
            erros.append(f"{onde}: `inicio` sem fen, numero, lado e pilha")
    return erros


def denominador_do_fen_exato(gabarito: dict) -> int:
    """Os diagramas que entram no FEN exato: de `posicao`, com o lado conhecido (o `ilustrativo` e o
    lado `"?"` contam só para a posição exata)."""
    return sum(1 for d in gabarito["diagramas"] if d.get("tipo") == "posicao" and d.get("lado") in ("w", "b"))


def gabaritos() -> list[Path]:
    """Os gabaritos do repositório: `benchmarks/estrutura/<livro>-p<NNN>.json` e os do agente."""
    pasta = RAIZ / "benchmarks" / "estrutura"
    do_agente = {p for p in (pasta / "gabarito_do_agente").glob("*.json") if p.name.startswith("dvoretsky-")}
    return sorted(set(pasta.glob("*-p[0-9][0-9][0-9]*.json")) | do_agente)


def referencia_de(gabarito: dict) -> Optional[list[str]]:
    """Os parágrafos da referência de texto da página, quando o exemplo é de uma das 4 do corpus."""
    nome = gabarito.get("referencia")
    if not nome:
        return None
    caminho = RAIZ / "benchmarks" / "corpus_v2" / "references" / nome
    return caminho.read_text(encoding="utf-8").splitlines() if caminho.exists() else None


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("arquivos", nargs="*", type=Path)
    args = parser.parse_args(argv)
    arquivos = args.arquivos or gabaritos()
    falhou = 0
    for caminho in arquivos:
        gabarito = json.loads(caminho.read_text(encoding="utf-8"))
        erros = validar(gabarito, referencia_de(gabarito))
        print(f"{caminho.name}: {'ok' if not erros else f'{len(erros)} erro(s)'}")
        for erro in erros:
            print(f"  - {erro}")
        falhou += bool(erros)
    return 1 if falhou else 0


if __name__ == "__main__":
    raise SystemExit(main())
