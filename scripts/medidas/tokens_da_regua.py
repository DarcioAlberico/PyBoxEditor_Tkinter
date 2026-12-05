"""O tokenizador da régua do motor de estrutura (ME-00c, M-27 da spec).

**Por que existe.** A régua não pode usar o motor para se medir: os denominadores das
medidas de estrutura (lances achados, cobertura, legalidade, NAG-F1) saem daqui, de um
tokenizador **do instrumento**, que `core/` nunca importa
(`tests/test_medir_estrutura.py::test_core_nao_importa_a_regua`). Ele é congelado pelo
SHA-256 deste arquivo (`sha256_da_regua()`), que toda medida grava: mudar uma regra aqui é
mudar de régua, e a medida de antes deixa de ser comparável.

**O que faz.** Varre um parágrafo inteiro — não depende de "item de notação", que antes do
motor não existe — e devolve os tokens: os **números** de lance (`12.`, `12...`, `12. ...`,
`12…`, e o `1 ♖e1!` sem ponto da Nunn, que só vale seguido de lance), os **lances** (a SAN
com as letras de peça de oito idiomas e as figurinas, a promoção `=X`, `(X)` ou `/X`, o roque
com `O`, `0` ou `o`, e a algébrica longa `e2-e4` como um token só), os lances **descritivos**
(`P-K4`) e os **NAG** soltos logo depois de um lance (`Rxe4 +–`). Cada lance cai num
**estrato**: `ancorado` (num trecho aberto por um número de lance, com no máximo 3 palavras
entre um lance e outro), `figurina` (tem glifo de peça e está fora de trecho ancorado),
`solto` (a casa na prosa, `on f3`) ou `descritiva`. Os lances achados da spec (A) são os dos
estratos `ancorado` e `figurina`.

O tokenizador é só biblioteca padrão; o NAG-F1 (`nag_f1`, M-05) alinha os tokens com o
`ocr_ab.alinhar_tokens`, o mesmo alinhamento do CER, e nada do motor.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path

ESTRATOS = ("ancorado", "figurina", "solto", "descritiva")

#: Quantas palavras de prosa podem ficar entre dois lances de um trecho ancorado.
PALAVRAS_NO_TRECHO = 3

FIGURINAS = "♔♕♖♗♘♙♚♛♜♝♞♟"
#: As letras de peça da SAN em oito idiomas (en, pt, de, es, fr, it, nl) mais as figurinas.
PECAS = "KQRBN" + "DTLSCAFP" + FIGURINAS

#: A canonização dos NAG da régua: cada grafia, o código. **Sem dobra entre códigos**
#: (`±` não é `⩲`); só as grafias do mesmo código se juntam (`+-`, `+–`, `+−`). O xeque
#: (`+`, `†`) e o mate (`#`, `‡`) não são NAG e não entram.
NAG_POR_GRAFIA = {
    "!": 1, "?": 2, "!!": 3, "??": 4, "!?": 5, "?!": 6, "□": 7,
    "=": 10, "∞": 13, "⩲": 14, "⩱": 15, "±": 16, "∓": 17,
    "+-": 18, "+–": 18, "+−": 18, "-+": 19, "–+": 19, "−+": 19,
    "⨀": 22, "○": 26, "↑": 36, "→": 40, "⯹": 44, "⇄": 132, "Δ": 140,
}
_GRAFIAS = sorted(NAG_POR_GRAFIA, key=len, reverse=True)
_RE_NAG = "|".join(re.escape(g) for g in _GRAFIAS)

_PECA = f"[{re.escape(PECAS)}]"
_PROMOCAO = rf"(?:=(?:{_PECA})|\((?:{_PECA})\)|/(?:{_PECA}))?"
# O `+` seguido de traço é o NAG `+–` (brancas vencem), e não xeque: `5.bxc7+–`.
_SUFIXO = rf"(?P<xeque>(?:[+#†‡](?![-–−]))?)(?P<nags>(?:{_RE_NAG})*)"
_FIM = r"(?![A-Za-z0-9])"
_INICIO = r"(?<![A-Za-z0-9])"

_RE_TOKEN = re.compile(
    # O roque, com `O`, `0` ou `o` — antes do número, que leria o `0` de `0-0`.
    rf"(?P<roque>{_INICIO}[O0o]-[O0o](?:-[O0o])?"
    rf"{_SUFIXO.replace('xeque', 'xeque_r').replace('nags', 'nags_r')}{_FIM})"
    # O número das negras: `12...`, `12. ...`, `12…`, `12 ...`.
    rf"|(?P<negras>(?<![\d.,/])\d{{1,3}}(?!\d)\s*\.?\s*(?:\.\.\.|…))"
    # O número das brancas: `12.` sem dígito depois (o placar `2.5-1.5` não é número).
    rf"|(?P<brancas>(?<![\d.,/])\d{{1,3}}\.(?![\d.]))"
    # O número sem ponto: só vale seguido de lance (`1 ♖e1!`); confere-se depois.
    rf"|(?P<nu>(?<![\d.,/])\d{{1,3}}(?![\d.,/]))"
    # A algébrica longa, um token só: `e2-e4`, `e2 – e4`, `Ng1-f3`, `e5xd6`.
    rf"|(?P<longa>{_INICIO}(?:{_PECA})?[a-h][1-8]\s*[-–—x:×]\s*[a-h][1-8]{_PROMOCAO}"
    rf"{_SUFIXO.replace('xeque', 'xeque_l').replace('nags', 'nags_l')}{_FIM})"
    # A SAN.
    rf"|(?P<san>{_INICIO}(?:{_PECA})?[a-h]?[1-8]?[-x:×]?[a-h][1-8]{_PROMOCAO}"
    rf"{_SUFIXO.replace('xeque', 'xeque_s').replace('nags', 'nags_s')}{_FIM})"
    # A descritiva: `P-K4`, `N-KB3`, `PxP`, `Q-R5ch`.
    r"|(?P<descritiva>(?<![A-Za-z])(?:[KQ]?[RBN]|[KQP])(?:\([KQ]?[RBN]?[1-8]?\))?[-x]"
    r"(?:[KQ]?[RBN]?[1-8]|[KQ]?[RBNP])(?:ch|\+)?(?![A-Za-z0-9]))"
    # O NAG solto (só conta logo depois de um lance).
    rf"|(?P<nag>(?<!\S)(?:{_RE_NAG})+(?!\S))"
)


@dataclass(frozen=True)
class Token:
    """Um token da régua: o texto, onde está, o que é e em que estrato caiu."""

    texto: str
    inicio: int
    fim: int
    #: `numero`, `lance`, `descritiva` ou `nag`.
    tipo: str
    #: Só nos lances: `ancorado`, `figurina`, `solto` ou `descritiva`.
    estrato: str = ""
    #: Só nos números: o número e se é das negras.
    numero: int = 0
    negras: bool = False
    #: O lance sem o sufixo de xeque e de NAG (`Rxe4`), para o replay.
    lance: str = ""
    xeque: str = ""
    #: Os códigos NAG colados ao token (ou o do NAG solto).
    nags: tuple = field(default=())


def sha256_da_regua() -> str:
    """O SHA-256 deste arquivo: a identidade da régua que toda medida grava."""
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


def codigos_nag(texto: str) -> tuple:
    """Os códigos NAG de uma sequência de grafias coladas (`!?±` → `(5, 16)`)."""
    codigos = []
    resto = texto
    while resto:
        for grafia in _GRAFIAS:
            if resto.startswith(grafia):
                codigos.append(NAG_POR_GRAFIA[grafia])
                resto = resto[len(grafia):]
                break
        else:
            resto = resto[1:]
    return tuple(codigos)


def _bruto(paragrafo: str) -> list[Token]:
    saida = []
    for achado in _RE_TOKEN.finditer(paragrafo):
        tipo = achado.lastgroup
        texto = achado.group(0)
        inicio, fim = achado.start(), achado.end()
        if tipo == "negras":
            saida.append(Token(texto, inicio, fim, "numero",
                               numero=int(re.match(r"\d+", texto).group(0)), negras=True))
        elif tipo == "brancas":
            saida.append(Token(texto, inicio, fim, "numero", numero=int(texto[:-1])))
        elif tipo == "nu":
            saida.append(Token(texto, inicio, fim, "numero_nu", numero=int(texto)))
        elif tipo in ("longa", "roque", "san"):
            sufixo = {"longa": "_l", "roque": "_r", "san": "_s"}[tipo]
            xeque = achado.group("xeque" + sufixo) or ""
            nags = achado.group("nags" + sufixo) or ""
            lance = texto[:len(texto) - len(xeque) - len(nags)]
            saida.append(Token(texto, inicio, fim, "lance", lance=re.sub(r"\s+", "", lance),
                               xeque=xeque, nags=codigos_nag(nags)))
        elif tipo == "descritiva":
            saida.append(Token(texto, inicio, fim, "descritiva", estrato="descritiva",
                               lance=texto))
        else:
            saida.append(Token(texto, inicio, fim, "nag", nags=codigos_nag(texto)))
    return saida


def _palavras_entre(paragrafo: str, inicio: int, fim: int) -> int:
    return len(paragrafo[inicio:fim].split())


def tokens(paragrafo: str) -> list[Token]:
    """Os tokens da régua num parágrafo, na ordem, com o estrato de cada lance."""
    brutos = _bruto(paragrafo or "")
    saida: list[Token] = []
    ancorado = False
    fim_anterior = 0
    for i, token in enumerate(brutos):
        entre = _palavras_entre(paragrafo, fim_anterior, token.inicio)
        if ancorado and entre > PALAVRAS_NO_TRECHO:
            ancorado = False
        if token.tipo == "numero_nu":
            # Sem ponto, só é número de lance se o lance vem logo depois.
            seguinte = brutos[i + 1] if i + 1 < len(brutos) else None
            if (seguinte is None or seguinte.tipo != "lance"
                    or paragrafo[token.fim:seguinte.inicio].strip()):
                continue
            token = Token(token.texto, token.inicio, token.fim, "numero", numero=token.numero)
        if token.tipo == "numero":
            ancorado = True
        elif token.tipo == "lance":
            if ancorado:
                estrato = "ancorado"
            elif any(c in FIGURINAS for c in token.lance):
                estrato = "figurina"
            else:
                estrato = "solto"
            token = Token(token.texto, token.inicio, token.fim, "lance", estrato=estrato,
                          lance=token.lance, xeque=token.xeque, nags=token.nags)
        elif token.tipo == "nag":
            # O NAG solto só vale logo depois de um lance (`Rxe4 +–`).
            anterior = saida[-1] if saida else None
            if anterior is None or anterior.tipo != "lance" or entre:
                fim_anterior = token.fim
                continue
        saida.append(token)
        fim_anterior = token.fim
    return saida


def lances_achados(paragrafo: str) -> list[Token]:
    """Os lances achados da spec (A): os dos estratos `ancorado` e `figurina`."""
    return [t for t in tokens(paragrafo)
            if t.tipo == "lance" and t.estrato in ("ancorado", "figurina")]


def nags_dos_lances(texto: str) -> list[int]:
    """Os NAG que contam num trecho: colados a um lance ou soltos logo depois dele.

    O `!` da prosa (`Wow! He played`) não conta: só o que está preso a um lance.
    """
    saida = []
    for token in tokens(texto):
        if token.tipo in ("lance", "nag"):
            saida.extend(token.nags)
    return saida


def _e_so_nag(token: str) -> bool:
    return bool(token) and re.fullmatch(rf"(?:{_RE_NAG})+", token) is not None


def _nags_por_posicao(lado: list) -> dict:
    """`{posição no alinhamento: [códigos]}`: o NAG colado a um lance fica na posição do
    lance; o NAG solto logo depois de um lance (`Rxe4 +–`) também. O resto não conta."""
    saida: dict = {}
    ultimo_lance = None
    for k, bruto in lado:
        if bruto is None:
            continue
        toks = tokens(bruto)
        lances = [t for t in toks if t.tipo == "lance"]
        if lances:
            ultimo_lance = k
            for t in lances:
                saida.setdefault(k, []).extend(t.nags)
        elif _e_so_nag(bruto) and ultimo_lance is not None:
            saida.setdefault(ultimo_lance, []).extend(codigos_nag(bruto))
        else:
            ultimo_lance = None
    return saida


def nag_f1(referencia: str, predicao: str) -> dict:
    """O NAG-F1 por código, **sem dobra** (M-05 da spec).

    Os tokens brutos (`texto.split()`, sem a tipografia que o CER dobra) se alinham com o
    `ocr_ab.alinhar_tokens`; o NAG se casa na posição do lance a que está preso, colado
    (`Rxe4+–`) ou solto logo depois dele (`Rxe4 +–`), e só conta o que está preso a um lance
    — o `!` da prosa, não. Cada grafia vira código pela tabela da régua (`NAG_POR_GRAFIA`):
    `±` e `⩲` são códigos diferentes, e `+-`/`+–` o mesmo. Devolve, por código e no total,
    `tp`, `fp`, `fn` e `f1` (`None` sem nenhum dos três).
    """
    import collections

    from core.ocr_ab import alinhar_tokens

    pares = alinhar_tokens(str(referencia or "").split(), str(predicao or "").split())
    certos = _nags_por_posicao([(k, r) for k, (r, _p) in enumerate(pares)])
    lidos = _nags_por_posicao([(k, p) for k, (_r, p) in enumerate(pares)])
    contas: dict = collections.defaultdict(lambda: {"tp": 0, "fp": 0, "fn": 0})
    for k in set(certos) | set(lidos):
        c = collections.Counter(certos.get(k, []))
        p = collections.Counter(lidos.get(k, []))
        for codigo in set(c) | set(p):
            comum = min(c[codigo], p[codigo])
            contas[codigo]["tp"] += comum
            contas[codigo]["fn"] += c[codigo] - comum
            contas[codigo]["fp"] += p[codigo] - comum

    def f1(conta):
        base = 2 * conta["tp"] + conta["fp"] + conta["fn"]
        return {**conta, "f1": (2 * conta["tp"] / base) if base else None}

    total = {"tp": sum(c["tp"] for c in contas.values()),
             "fp": sum(c["fp"] for c in contas.values()),
             "fn": sum(c["fn"] for c in contas.values())}
    return {"por_codigo": {str(codigo): f1(conta) for codigo, conta in sorted(contas.items())},
            "total": f1(total), "regua": sha256_da_regua()}
