"""A tabela de paridade da função única (ME-03 do motor de estrutura, M-46).

    python scripts/medidas/gravar_paridade.py              # grava tests/dados/estrutura/paridade.jsonl
    python scripts/medidas/gravar_paridade.py --kasparov   # e a do Kasparov, fora do git

**Por que existe.** A ME-03 tira de `core/editor/xadrez.py` e de `core/notacao.py` as
primitivas de texto da notação (os tokens, a linha de jogo, o custo da troca, o melhor
lance legal) e as põe em `core/estrutura/`, com os nomes de hoje reexportados. Antes de
mexer, esta tabela grava o que cada função devolve **hoje**, defeitos incluídos — `Cf3` lido
como `f3`, o `g16` que vira `g1`, o `57..` que passa o lance ao outro lado: a ME-03b e a
ME-04a os corrigem, cada um pela sua linha da lista fechada de desvios (M-20, M-21, M-49,
M-50, M-12, M-13, M-10), e a linha da tabela ganha `desvio: "M-nn"`, `saida_desvio` e o
`teste` que prova o desvio. Mudança sem marca é regressão.

Cada linha é `{id, funcao, entrada, saida}`; a primeira é o cabeçalho, com o commit em
que a tabela foi gravada. O script recusa sobrescrever. As funções `calcular_*` daqui são
as mesmas que `tests/test_estrutura_paridade.py` chama para conferir: o instrumento é um só.

A tabela do Kasparov (o EPUB inteiro, `--kasparov`) fica fora do git
(`benchmarks/estrutura/kasparov.paridade.jsonl`, pelo `.gitignore`), só com o SHA de cada bloco
e a saída; o teste dela é `slow` e pula sem o livro.
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

RAIZ = Path(__file__).resolve().parents[2]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

TABELA = RAIZ / "tests" / "dados" / "estrutura" / "paridade.jsonl"

#: Os textos de notação da tabela: os casos dos testes do editor e do `notacao`, e os
#: defeitos que a spec provou (§4.2, "Paridade não é preservar defeito").
TEXTOS = [
    "1.e4 e5 2.Nf3 Nc6 3.Bb5 a6",
    "1.♘f3 ♘f6 2.c4 g6 3.♘c3 ♗g7",
    "23...♖xe4 24.♕xe4 ♘f6",
    "23…♖xe4 24.♕xe4",
    "12.Re1 Qa5 12...Ra6; 12...Ra7; 12...Nb6 13.Qc2",
    "1.e4 (1.d4 d5) (1.c4) 1...e5 2.Nf3",
    "1.e4 e5 [2.Nf3 Nc6] 2.Bc4",
    "41.fxg1=♕+ ♔h7 42.♕g8#",
    "O-O 0-0-0 o-o",
    "5.bxc7+– cxd4–+ Rxe4 +– 14.Nf5! Qd4!? 15.Rc1?! Kh8?? ±",
    "1.Cf3 Cf6 2.Dxd4 Txd4",
    "gxh6 lido g16, e 57.. Bd5",
    "(D) a) 1.e4 A1) 1...e5 W3a) 2.Nf3",
    "1.e4 e5 2.Ke2 Ke7 3.Qh5 1-0",
    "½-½ 1/2-1/2 * 0-1",
    "1.e4 e5 2.Bc4 Bc5 3.Qh5 Nf6?? 4.Qxf7#",
    "e8=Q exd8=N+ a1=♕ b8♘",
    "1.e4 e5 2.Nf3 Nc6 3.Bb6 a6 4.Ba4",
    "The knight on f3 is strong; after Nf3 the bishop goes to b5.",
    "Kasparov 1985. won 2.5-1.5 in round 3",
    "1 e4 e5 2 Nf3",
    "W♔d1 W♔c1 B♖h8",
    "17.♖e1! ♗f5 18.♘h4 ♗g4 19.f3 ♗e6 20.♘xe6 fxe6 21.♖xe6 ♕d7 22.♖e2",
    "1.d4 ♘f6 2.c4 c5 3.d5 b5 4.cxb5 a6 5.bxa6 g6 6.♘c3 ♗xa6 7.e4 ♗xf1 8.♔xf1 d6",
    "14.♕b3 ⩲ ⩱ ∓ = ∞ □ ⨀ ⇄ ⌓ △ ▼ ⯹ +- -+",
    "1.e4 e5 2.f4 exf4 3.♘f3 g5 4.h4 g4 5.♘e5 ♘f6 6.♗c4 d5 7.exd5 ♗d6 8.d4 ♘h5",
    "Rad1 Rfe1 N1d2 Nbd2 R8a7 Qh4xe7",
    "33...♔f7?! (33...♖c8 34.♖xa5 ♖c1+ 35.♔h2 ♖c2=) 34.♖xa5±",
]

#: Os lances lidos para o `melhor_lance_legal`, com a posição (`fen` "" = a inicial) e o
#: caminho até ela.
MELHORES = [
    ("", [], "Nf4"), ("", [], "e5"), ("", [], "Nb3"),
    ("", ["e4", "e5", "Nf3", "Nc6"], "Bb6"), ("", ["e4", "e5", "Nf3", "Nc6"], "Bc5"),
    ("", ["e4", "e5", "Nf3", "Nc6", "Bb5", "a6"], "Bxc7"),
    ("", ["d4", "d5", "c4", "e6", "Nc3", "Nf6"], "Bg6"),
    ("r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3", [], "Bb6"),
    ("8/8/8/8/8/5k2/8/4K2R w K - 0 1", [], "O-O"),
    ("6k1/5ppp/8/8/8/8/5PPP/3R2K1 w - - 0 1", [], "Rd9"),
]

#: Os pares do custo da troca.
CUSTOS = [("Bxe5", "Be5"), ("Qx4", "Qxf4"), ("Nf3", "Nf3"), ("e4", "e5"), ("Rad1", "Rd1"),
          ("Nbd2", "Nd2"), ("O-O", "O-O-O"), ("", "e4"), ("Kh8", "")]

FEN_DEPOIS_DE_E4_E5 = "rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 2"
FEN_OUTRO = "8/8/8/4k3/8/8/4K3/8 w - - 0 1"

#: Os capítulos de mentira: `t` é título, `p` parágrafo (com o estilo), `d` diagrama.
CENARIOS = {
    "partida_com_ilegal": [{"t": "Partida 1"},
                           {"p": "1.e4 e5 2.Nf3 Nc6 3.Bb6 a6 4.Ba4 Nf6", "estilo": "notacao"}],
    "diagrama_que_bate": [{"d": FEN_DEPOIS_DE_E4_E5, "numero": 1},
                          {"p": "2.Nf3 Nc6 3.Bc4 Bc5", "estilo": "notacao"}],
    "diagrama_que_nao_bate": [{"p": "1.e4 e5 2.Nf3 Nc6", "estilo": "notacao"},
                              {"d": FEN_OUTRO, "numero": 2},
                              {"p": "1.Kd3 Kd5 2.Ke3", "estilo": "notacao"}],
    "variantes": [{"p": "1.e4 e5 2.Nf3 (2.Bc4 Nf6 3.d3) 2...Nc6 3.Bb5 [3.Bc4 Bc5] 3...a6",
                   "estilo": "notacao"}],
    "duas_partidas": [{"p": "1.e4 e5 2.Nf3", "estilo": "notacao"},
                      {"p": "texto de prosa com Nf3 dentro", "estilo": "corpo"},
                      {"p": "1.d4 d5 2.c4", "estilo": "notacao"}],
    "letras_em_portugues": [{"p": "1.e4 e5 2.Cf3 Cc6 3.Bb5 a6 4.Dxd4", "estilo": "notacao"}],
    "comentario_com_nags": [{"t": "Kasparov – Karpov [B90]"},
                            {"p": "1.e4! c5 2.Nf3 d6!? 3.d4 cxd4 4.Nxd4 Nf6 5.Nc3 a6 ±",
                             "estilo": "comentario"},
                            {"d": "rnbqkb1r/1p2pppp/p2p1n2/8/3NP3/2N5/PPP2PPP/R1BQKB1R w KQkq - 0 6",
                             "numero": 3},
                            {"p": "6.Be3 e5 7.Nb3 ⩲ =", "estilo": "notacao"}],
    "figurinas_e_resultado": [{"p": "1.♘f3 ♘f6 2.c4 g6 3.♘c3 ♗g7 4.e4 d6 1/2-1/2",
                               "estilo": "notacao"}],
    "numero_negras_e_57": [{"p": "56.Kf3 Kf5 57.. Bd5 58.Ke2", "estilo": "notacao"}],
}

#: As conversões de figurina e letra: `(funcao, texto, argumentos)`.
CONVERSOES = [
    ("para_letras", "1.♘f3 ♘f6 2.♕xd4 ♔e7 O-O", {"de": "figurinas", "idioma": "en"}),
    ("para_letras", "1.♘f3 ♘f6 2.♕xd4 ♔e7", {"de": "figurinas", "idioma": "pt"}),
    ("para_letras", "1.Cf3 Cf6 2.Dxd4 Re7 Tb1", {"de": "pt", "idioma": "en"}),
    ("para_letras", "1.Sf3 Sf6 2.Dxd4 Ke7 Lb5", {"de": "de", "idioma": "en"}),
    ("para_figurinas", "1.Nf3 Nf6 2.Qxd4 Ke7 Rb1 Bb5", {"de": "en"}),
    ("para_figurinas", "1.Cf3 Cf6 2.Dxd4 Re7 Tb1 Bb5", {"de": "pt"}),
    ("_para_en", "1.Cf3 Cf6 2.Dxd4 Re7 Tb1 Bb5 Casa Rei", {"letras": "RDTBC"}),
    ("_para_en", "1.Sf3 Sf6 2.Lb5 Dxd4 Tb1", {"letras": "KDTLS"}),
]

#: O que se digita: `(texto, deslocamento, idioma, estilo)`.
DIGITACOES = [("1.Nf3", 5, "en", "notacao"), ("1.Cf3", 5, "pt", "notacao"),
              ("1.Nf3", 5, "en", "corpo"), ("1.e4", 4, "en", "notacao"),
              ("12...Qxd4+", 10, "en", "comentario"), ("1.Dd4", 5, "pt", "notacao")]


# ----------------------------------------------------------------------
# O cálculo: o mesmo para gravar e para conferir
# ----------------------------------------------------------------------

def _tokens(texto: str) -> list:
    from core.editor import xadrez
    return [[t.tipo, t.texto, t.inicio, t.fim, t.numero, t.lado] for t in xadrez.tokens(texto)]


def _board(fen: str, caminho: list):
    import chess
    board = chess.Board(fen) if fen else chess.Board()
    for lance in caminho:
        board.push_san(lance)
    return board


def _blocos(especificacao: list) -> list:
    from core.editor import modelo
    saida = []
    for k, item in enumerate(especificacao):
        if "t" in item:
            saida.append(modelo.Titulo(trechos=[modelo.Trecho(texto=item["t"])], id=f"b{k}"))
        elif "d" in item:
            saida.append(modelo.Diagrama(fen=item["d"], numero=item.get("numero"), id=f"b{k}"))
        else:
            saida.append(modelo.Paragrafo(trechos=[modelo.Trecho(texto=item["p"])],
                                          estilo=item.get("estilo", "notacao"), id=f"b{k}"))
    return saida


def _trechos(blocos: list) -> list:
    from core.editor import modelo
    saida = []
    for bloco in blocos:
        if isinstance(bloco, modelo.Paragrafo):
            saida.append([[t.texto, t.papel, t.nag, t.chave] for t in bloco.trechos])
    return saida


def _cenario(nome: str, especificacao: list) -> dict:
    """Tudo que o editor faz sobre um capítulo: segmentos, posição, validação, marcar,
    sugerir, legenda, PGN, NAGs usados."""
    from core.editor import modelo, pgn_io, xadrez

    blocos = _blocos(especificacao)
    saida: dict[str, Any] = {}
    saida["segmentos"] = [[s.inicio, s.fim, s.fen_inicial, s.diagrama_id, s.aviso]
                          for s in xadrez.segmentos(blocos)]
    ultimo = len(blocos) - 1
    texto_final = modelo.texto_de(blocos[ultimo]) if isinstance(blocos[ultimo], modelo.Paragrafo) else ""
    posicao = xadrez.posicao_apos(blocos, (ultimo, len(texto_final)))
    saida["posicao_apos"] = [posicao.board.fen(), posicao.lado, posicao.erro, posicao.avisos,
                             posicao.numero]
    saida["validar"] = [[p.i_bloco, p.inicio, p.fim, p.texto, p.sugestao, p.mensagem]
                        for p in xadrez.validar(blocos)]
    saida["legenda_sugerida"] = [list(xadrez.legenda_sugerida(blocos, i))
                                 for i, b in enumerate(blocos) if isinstance(b, modelo.Diagrama)]
    saida["sugerir"] = [[s.i_bloco, s.inicio, s.fim, s.texto, s.papel, s.chave]
                        for s in xadrez.sugerir_jogadores_e_aberturas(blocos)]
    saida["tem_lance"] = pgn_io.tem_lance(blocos)
    capitulo = modelo.Capitulo(arquivo=f"{nome}.xhtml", titulo=nome, blocos=blocos)
    livro = modelo.Livro(metadados=modelo.Metadados(titulo="paridade"), capitulos=[capitulo])
    saida["pgn"] = pgn_io.texto_do_capitulo(capitulo, livro)
    marcados = _blocos(especificacao)
    saida["marcar_lances"] = [xadrez.marcar_lances(marcados), _trechos(marcados)]
    com_nag = _blocos(especificacao)
    n, ambiguos = xadrez.marcar_nags(com_nag)
    saida["marcar_nags"] = [n, ambiguos, _trechos(com_nag)]
    capitulo_nags = modelo.Capitulo(arquivo="n.xhtml", titulo="n", blocos=com_nag)
    livro_nags = modelo.Livro(metadados=modelo.Metadados(titulo="n"), capitulos=[capitulo_nags])
    saida["nags_usados"] = [[u.simbolo, u.codigo, u.descricao, u.quantos]
                            for u in xadrez.nags_usados(livro_nags)]
    return saida


def _linha(texto: str) -> list:
    """A `Linha` sobre os tokens do texto: o resultado e a posição depois de cada passo."""
    from core.editor import xadrez
    linha = xadrez.Linha()
    passos = []
    for t in xadrez.tokens(texto):
        if t.tipo == "abre":
            linha.abre()
            passos.append(["abre", None, linha.board.board_fen(), linha.profundidade])
        elif t.tipo == "fecha":
            linha.fecha()
            passos.append(["fecha", None, linha.board.board_fen(), linha.profundidade])
        elif t.tipo == "lance":
            deu = linha.jogar(t.texto)
            passos.append(["jogar", deu, linha.board.board_fen(), linha.profundidade])
    return passos


def _melhor(entrada: dict) -> dict:
    from core import notacao
    from core.editor import xadrez
    board = _board(entrada["fen"], entrada["caminho"])
    lido = entrada["lido"]
    editor = xadrez.melhor_lance_legal(board, lido)
    producao = notacao._melhor_lance_legal(board, lido, [1.0] * len(lido))
    return {"editor": [editor[0], editor[1], round(editor[2], 6)],
            "notacao": [producao[0], producao[1], round(producao[2], 6)]}


def _custo(entrada: dict) -> list:
    from core import notacao
    from core.editor import xadrez
    lido, candidato = entrada["lido"], entrada["candidato"]
    confiancas = [1.0] * len(lido)
    return [round(xadrez.custo_da_troca(lido, candidato, confiancas), 6),
            round(notacao.custo_da_troca(lido, candidato, confiancas), 6)]


def _conversao(entrada: dict) -> str:
    from core.editor import xadrez
    funcao = getattr(xadrez, entrada["funcao"])
    if entrada["funcao"] == "_para_en":
        return funcao(entrada["texto"], entrada["argumentos"]["letras"])
    return funcao(entrada["texto"], **entrada["argumentos"])


def _digitacao(entrada: dict) -> list:
    from core.editor import modelo, xadrez
    paragrafo = modelo.Paragrafo(trechos=[modelo.Trecho(texto=entrada["texto"])], estilo=entrada["estilo"],
                                 id="p0")
    deu = xadrez.figurina_ao_digitar(paragrafo, entrada["deslocamento"], entrada["idioma"])
    return [deu, modelo.texto_de(paragrafo)]


def _constantes(_entrada: dict) -> dict:
    from core import notacao
    from core.editor import xadrez
    return {"xadrez.FIGURINAS": sorted(xadrez.FIGURINAS.items()),
            "notacao.FIGURINAS": sorted(notacao.FIGURINAS.items()),
            "notacao.GLIFOS_DE_XADREZ": sorted(notacao.GLIFOS_DE_XADREZ),
            "xadrez.FIGURINA_DA_LETRA": sorted(xadrez.FIGURINA_DA_LETRA.items()),
            "xadrez.NAGS_AMBIGUOS": sorted(xadrez.NAGS_AMBIGUOS),
            "codigo_do_simbolo": sorted(xadrez._codigo_do_simbolo().items())}


CALCULAR = {
    "tokens": lambda e: _tokens(e["texto"]),
    "lance_em_san": lambda e: [__import__("core.editor.xadrez", fromlist=["x"]).lance_em_san(t[1])
                               for t in _tokens(e["texto"]) if t[0] == "lance"],
    "linha": lambda e: _linha(e["texto"]),
    "cenario": lambda e: _cenario(e["nome"], e["blocos"]),
    "melhor_lance_legal": _melhor,
    "custo_da_troca": _custo,
    "conversao": _conversao,
    "figurina_ao_digitar": _digitacao,
    "constantes": _constantes,
}


def casos() -> list[dict]:
    """As entradas da tabela, com o `id` de cada uma."""
    saida = []
    for k, texto in enumerate(TEXTOS):
        for funcao in ("tokens", "lance_em_san", "linha"):
            saida.append({"id": f"{funcao}-{k:02d}", "funcao": funcao, "entrada": {"texto": texto}})
    for nome, blocos in CENARIOS.items():
        saida.append({"id": f"cenario-{nome}", "funcao": "cenario",
                      "entrada": {"nome": nome, "blocos": blocos}})
    for k, (fen, caminho, lido) in enumerate(MELHORES):
        saida.append({"id": f"melhor-{k:02d}", "funcao": "melhor_lance_legal",
                      "entrada": {"fen": fen, "caminho": caminho, "lido": lido}})
    for k, (lido, candidato) in enumerate(CUSTOS):
        saida.append({"id": f"custo-{k:02d}", "funcao": "custo_da_troca",
                      "entrada": {"lido": lido, "candidato": candidato}})
    for k, (funcao, texto, argumentos) in enumerate(CONVERSOES):
        saida.append({"id": f"conversao-{k:02d}", "funcao": "conversao",
                      "entrada": {"funcao": funcao, "texto": texto, "argumentos": argumentos}})
    for k, (texto, deslocamento, idioma, estilo) in enumerate(DIGITACOES):
        saida.append({"id": f"digitar-{k:02d}", "funcao": "figurina_ao_digitar",
                      "entrada": {"texto": texto, "deslocamento": deslocamento, "idioma": idioma,
                                  "estilo": estilo}})
    saida.append({"id": "constantes", "funcao": "constantes", "entrada": {}})
    return saida


def calcular(caso: dict) -> Any:
    """A saída de hoje de um caso (o que a tabela grava e o teste confere)."""
    return json.loads(json.dumps(CALCULAR[caso["funcao"]](caso["entrada"]), ensure_ascii=False))


# ----------------------------------------------------------------------
# O Kasparov, fora do git
# ----------------------------------------------------------------------

def tabela_do_kasparov() -> Path:
    """Ao lado da régua, e fora do git pelo `*.paridade.jsonl` do `.gitignore`."""
    from config.paths import projeto_dir
    return projeto_dir() / "benchmarks" / "estrutura" / "kasparov.paridade.jsonl"


def kasparov_epub() -> Path:
    return RAIZ / "Kasparov - The Dynamic Benko Gambit (2012).epub"


def casos_do_kasparov(epub: Path) -> list[dict]:
    """Por capítulo: os tokens de cada parágrafo de notação (pelo SHA do texto) e a validação."""
    from core.editor import epub as leitor
    from core.editor import modelo, xadrez

    livro, _relatorio = leitor.ler(str(epub))
    saida = []
    for capitulo in livro.capitulos:
        notacao = [b for b in capitulo.blocos if xadrez.e_notacao(b)]
        textos = [xadrez._texto_de_notacao(b) for b in notacao]
        saida.append({
            "id": f"kasparov-{capitulo.arquivo}", "funcao": "kasparov",
            "entrada": {"capitulo": capitulo.arquivo,
                        "sha_dos_blocos": [hashlib.sha256(t.encode("utf-8")).hexdigest()[:16]
                                           for t in textos]},
            "saida": {"tokens": [[[t.tipo, t.inicio, t.fim, t.numero, t.lado] for t in xadrez.tokens(x)]
                                 for x in textos],
                      "validar": [[p.i_bloco, p.inicio, p.fim, p.sugestao]
                                  for p in xadrez.validar(capitulo.blocos)],
                      "segmentos": [[s.inicio, s.fim, s.aviso] for s in xadrez.segmentos(capitulo.blocos)]},
            "n_paragrafos": sum(1 for b in capitulo.blocos if isinstance(b, modelo.Paragrafo))})
    return saida


def _commit() -> str:
    try:
        feito = subprocess.run(["git", "rev-parse", "HEAD"], cwd=RAIZ, capture_output=True,
                               text=True, timeout=30)
        return feito.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def gravar(destino: Path, linhas: list[dict]) -> None:
    destino.parent.mkdir(parents=True, exist_ok=True)
    cabecalho = {"cabecalho": {"commit": _commit(), "gravado": datetime.date.today().isoformat(),
                               "casos": len(linhas)}}
    with open(destino, "x", encoding="utf-8", newline="\n") as arquivo:
        for linha in [cabecalho, *linhas]:
            arquivo.write(json.dumps(linha, ensure_ascii=False, sort_keys=True) + "\n")


def marcar(ids: list[str], desvio: str, teste: str) -> list[str]:
    """Marca as linhas `ids` da tabela com o desvio (`M-nn`), a saída de agora e o teste que o
    prova. A `saida` gravada fica: é ela que diz que a marca não está morta."""
    linhas = [json.loads(linha) for linha in TABELA.read_text(encoding="utf-8").splitlines()
              if linha.strip()]
    marcadas = []
    for linha in linhas[1:]:
        if linha["id"] in ids:
            linha.update(desvio=desvio, teste=teste, saida_desvio=calcular(linha))
            marcadas.append(linha["id"])
    with open(TABELA, "w", encoding="utf-8", newline="\n") as arquivo:
        for linha in linhas:
            arquivo.write(json.dumps(linha, ensure_ascii=False, sort_keys=True) + "\n")
    return marcadas


def construir_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--kasparov", action="store_true",
                        help="grava também a tabela do Kasparov (fora do git)")
    parser.add_argument("--marcar", nargs="+", metavar="ID", default=None,
                        help="marca estas linhas com --desvio e --teste, em vez de gravar")
    parser.add_argument("--desvio", default=None)
    parser.add_argument("--teste", default=None)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = construir_parser().parse_args(argv)
    if args.marcar:
        if not (args.desvio and args.teste):
            raise SystemExit("--marcar pede --desvio e --teste")
        marcadas = marcar(args.marcar, args.desvio, args.teste)
        print(f"marcadas ({args.desvio}): {', '.join(marcadas)}")
        return 0 if len(marcadas) == len(args.marcar) else 1
    linhas = [{**caso, "saida": calcular(caso)} for caso in casos()]
    gravar(TABELA, linhas)
    print(f"{TABELA}: {len(linhas)} casos")
    if args.kasparov:
        epub = kasparov_epub()
        if not epub.exists():
            print(f"sem o Kasparov em {epub}")
            return 1
        kasparov = casos_do_kasparov(epub)
        gravar(tabela_do_kasparov(), kasparov)
        print(f"{tabela_do_kasparov()}: {len(kasparov)} capítulos")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
