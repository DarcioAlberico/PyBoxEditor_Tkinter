"""Os pares de confusão da validação da transcrição: `±/⩲`, `∓/⩱`, `♔/♕`, `♗/♘` e `⨀/O` (ME-02c, L-22, 2b).

    python scripts/medidas/real_ampliado.py --faixas composta:1 --lote pares
    python scripts/medidas/pares_de_confusao.py pares/composta-1 pares/composta-2

**Por que existe.** As páginas de verdade conhecida quase não têm os sinais que mais se parecem (o
`⩲` e o `±` aparecem três vezes no Dvoretsky inteiro), e o total da L-22 não diz se a sessão os
distingue. Este módulo compõe linhas de notação com 36 casos de cada lado dos cinco pares, nas fontes
da M-51 que estão na máquina, a 300 dpi, e a página se reduz a 150 dpi em 1 bit como as rotuladas. As
sessões a leem pelo protocolo das outras (`real_ampliado.py`, a página `composta:<n>`), sem auditoria:
a verdade é a composta.

A conta é por **caso**, e não por caractere: o caso erra quando a transcrição adjudicada não tem, na
posição dele, o mesmo sinal — trocado, perdido ou marcado com dúvida. O par com algum erro fica
marcado até a regra por família da L-22 se conferir com o `dev`; estes casos validam o leitor e nunca
viram régua de ganho.
"""

from __future__ import annotations

import argparse
import json
import random
import re
import sys
from dataclasses import dataclass
from math import comb
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFont

RAIZ = Path(__file__).resolve().parents[2]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from config.paths import pasta_do_real_ampliado, recurso  # noqa: E402

PARES: Tuple[Tuple[str, str], ...] = (("±", "⩲"), ("∓", "⩱"), ("♔", "♕"), ("♗", "♘"), ("⨀", "O"))
#: Os casos de cada lado do par (a L-22 pede ≥ 30); múltiplo de 4, as combinações de fontes.
CASOS_POR_LADO = 36
CASOS_POR_LINHA = 5
PAGINAS = 2
SEMENTE = 22

DPI = 300
#: O corpo do texto, em pontos: o `x` da Times fica com 9 px a 150 dpi, a letra dos livros menores.
CORPO = 10
LARGURA, MARGEM, PASSO = 1500, 90, 62

_FONTES = Path("C:/Windows/Fonts")
#: As fontes candidatas da M-51 na máquina: (arquivo, índice na coleção).
FONTES: Dict[str, Tuple[Path, int]] = {
    "times": (_FONTES / "times.ttf", 0), "cambria": (_FONTES / "cambria.ttc", 0),
    "segoe": (_FONTES / "seguisym.ttf", 0), "cambria-math": (_FONTES / "cambria.ttc", 1),
    "skaknew": (recurso("fonts/SkakNew-Figurine.otf"), 0),
}
#: Na SkakNew a figurina está na letra inglesa da peça.
_LETRA_DA_SKAKNEW = {"♔": "K", "♕": "Q", "♗": "B", "♘": "N"}


@dataclass(frozen=True)
class Caso:
    membro: str
    fonte_do_texto: str
    fonte_do_sinal: str
    #: Os pedaços com a fonte de cada um, na ordem.
    pedacos: Tuple[Tuple[str, str], ...]

    @property
    def texto(self) -> str:
        return "".join(t for t, _f in self.pedacos)


def _casa(rng: random.Random) -> str:
    return rng.choice("abcdefgh") + rng.choice("12345678")


def _caso(membro: str, texto: str, sinal: str, rng: random.Random) -> Caso:
    antes = f"{rng.randint(8, 60)}{rng.choice(('.', '...'))}"
    if membro == "O":
        pedacos = ((antes + "O-O", texto),)
    elif membro in "♔♕♗♘":
        pedacos = ((antes, texto), (membro, sinal), (_casa(rng), texto))
    else:
        pedacos = ((antes + rng.choice(("", "K", "Q", "R", "B", "N")) + _casa(rng) + " ", texto), (membro, sinal))
    return Caso(membro, texto, sinal, pedacos)


def linhas_compostas(semente: int = SEMENTE) -> List[List[Caso]]:
    """As linhas, com `CASOS_POR_LINHA` casos cada uma, numa fonte de texto por linha: cada lado de cada
    par vem em `CASOS_POR_LADO` casos, repartidos por igual entre as quatro combinações de fontes."""
    rng = random.Random(semente)
    por_texto: Dict[str, List[Caso]] = {"times": [], "cambria": []}
    for par in PARES:
        for membro in par:
            sinais = ("segoe", "skaknew") if membro in "♔♕♗♘" else ("segoe", "cambria-math")
            for texto in por_texto:
                for sinal in sinais:
                    por_texto[texto] += [_caso(membro, texto, sinal, rng) for _ in range(CASOS_POR_LADO // 4)]
    linhas: List[List[Caso]] = []
    for casos in por_texto.values():
        rng.shuffle(casos)
        linhas += [casos[i:i + CASOS_POR_LINHA] for i in range(0, len(casos), CASOS_POR_LINHA)]
    rng.shuffle(linhas)
    return linhas


def linhas_da_pagina_composta(n: int) -> List[List[Caso]]:
    todas = linhas_compostas()
    por_pagina = -(-len(todas) // PAGINAS)
    if not 1 <= n <= PAGINAS:
        raise SystemExit(f"a página composta vai de 1 a {PAGINAS}, e não {n}")
    return todas[(n - 1) * por_pagina:n * por_pagina]


def fontes_que_faltam() -> List[str]:
    return [nome for nome, (arquivo, _i) in FONTES.items() if not arquivo.is_file()]


def compor(n: int) -> Tuple[np.ndarray, List[Tuple[Tuple[float, float, float, float], str]]]:
    """A página composta em cinza a 300 dpi e a verdade: cada linha com a caixa na grade dela."""
    faltam = fontes_que_faltam()
    if faltam:
        raise SystemExit(f"as fontes {', '.join(faltam)} não estão na máquina")
    corpo = round(CORPO * DPI / 72)
    fontes = {k: ImageFont.truetype(str(a), corpo, index=i) for k, (a, i) in FONTES.items()}
    linhas = linhas_da_pagina_composta(n)
    img = Image.new("L", (LARGURA, 2 * MARGEM + PASSO * len(linhas)), 255)
    desenho = ImageDraw.Draw(img)
    verdade = []
    for k, casos in enumerate(linhas):
        base = MARGEM + PASSO * k + corpo
        x = float(MARGEM)
        for i, caso in enumerate(casos):
            if i:
                x += desenho.textlength(" ", font=fontes[caso.fonte_do_texto])
            for texto, fonte in caso.pedacos:
                impresso = _LETRA_DA_SKAKNEW.get(texto, texto) if fonte == "skaknew" else texto
                desenho.text((x, base), impresso, font=fontes[fonte], fill=0, anchor="ls")
                x += desenho.textlength(impresso, font=fontes[fonte])
        verdade.append(((float(MARGEM), float(base - corpo), x, float(base + corpo // 4)),
                        " ".join(c.texto for c in casos)))
    return np.asarray(img, dtype=np.uint8), verdade


# ----------------------------------------------------------------------
# A conta, por caso
# ----------------------------------------------------------------------

def limite_superior(erros: int, n: int, confianca: float = 0.95) -> float:
    """O limite superior unilateral de Clopper-Pearson da taxa de erro."""
    if n == 0 or erros >= n:
        return 1.0
    baixo, alto = erros / n, 1.0
    for _ in range(60):
        p = (baixo + alto) / 2
        cauda = sum(comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(erros + 1))
        baixo, alto = (p, alto) if cauda > 1 - confianca else (baixo, p)
    return alto


def _na_conta(membro: str) -> str:
    """O membro como a normalização da conta o escreve (o roque com `O` vira `0-0`)."""
    return "0-0" if membro == "O" else membro


def contar_casos(verdade: str, transcricao: str) -> Dict[str, dict]:
    """Por membro: os casos na verdade, os que a transcrição não tem na posição deles e, destes, os lidos
    como o outro lado do par. As duas linhas entram na normalização da L-22."""
    from rapidfuzz.distance import Levenshtein

    from scripts.medidas.real_ampliado import normalizar

    ref, hip = normalizar(verdade, False), normalizar(transcricao, False)
    ops = Levenshtein.editops(ref, hip)
    saida = {}
    for par in PARES:
        for membro, outro in (par, par[::-1]):
            conta = {"casos": 0, "erros": 0, "trocados": 0}
            for m in re.finditer(re.escape(_na_conta(membro)), ref):
                tocam = [op for op in ops if (m.start() <= op.src_pos < m.end() if op.tag != "insert"
                                              else m.start() < op.src_pos < m.end())]
                conta["casos"] += 1
                conta["erros"] += bool(tocam)
                conta["trocados"] += any(op.tag == "replace" and hip[op.dest_pos] in (outro, _na_conta(outro)[0])
                                         for op in tocam)
            saida[membro] = conta
    return saida


def medir(pastas: Sequence[Path]) -> dict:
    """A conta por lado de cada par nas páginas lidas, com o limite superior a 95%, e a do total."""
    from scripts.medidas import real_ampliado as ra

    lados = {m: {"casos": 0, "erros": 0, "trocados": 0} for par in PARES for m in par}
    total = {"caracteres": 0, "erros": 0, "marcas": 0}
    for pasta in pastas:
        resumo = ra._ler(pasta / "ladrilhos.json")
        pagina = ra.Pagina(**resumo["pagina"])
        linhas = [ra.Linha(**x) for x in resumo["linhas"]]
        verdade, fora = ra.verdade_por_linha(ra.verdade_da_pagina(pagina)[0], linhas)
        if fora:
            raise SystemExit(f"{pasta.name}: {fora} caracteres da verdade fora das linhas da projeção")
        lidas = ra.recompor(ra._finais_da_pasta(pasta, resumo), ra._lados(resumo, "B"), ra._linhas_de_a(pasta, resumo))
        for n, ref in verdade.items():
            for membro, conta in contar_casos(ref, lidas.get(n, "")).items():
                for k, v in conta.items():
                    lados[membro][k] += v
            geral = ra.contar(ref, lidas.get(n, ""))
            for k in total:
                total[k] += geral[k]
    for conta in lados.values():
        conta["limite_superior"] = round(limite_superior(conta["erros"], conta["casos"]), 4)
    return {"lados": lados, "total": total,
            "pares_marcados": ["/".join(par) for par in PARES if any(lados[m]["erros"] for m in par)]}


def main(argv: Optional[Iterable[str]] = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("pastas", nargs="+", metavar="PASTA", help="<lote>/<página composta>, já lida e adjudicada")
    args = p.parse_args(list(argv) if argv is not None else None)
    print(json.dumps(medir([pasta_do_real_ampliado() / x for x in args.pastas]), ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
