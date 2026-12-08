"""O portão por classe do retreino da rede de glifos (ME-02b do motor de estrutura: M-34, L-07).

O portão do retreino (`core/portao_do_modelo.py`, PD-23) mede o peso novo no corpus de quatro páginas.
É pouco para ver uma classe rara: o retreino de 2026-11-09 dobrou o erro da notação lendo `h` como `b`,
e uma classe que caísse sozinha — o `⨀`, o `♗`, o `=` — sumiria no CER de páginas de prosa. Aqui o peso
anterior e o novo leem **os mesmos recortes** de cada classe de uma lista fechada, e a decisão é por
classe, pareada:

- **o McNemar exato unilateral** sobre b (certo no anterior, errado no novo) e c (o contrário), com
  **Holm** sobre os p de toda classe com régua; recusa quando alguma classe com n ≥ o **n mínimo** dela
  piora com p ajustado < 0,05;
- **o n mínimo** é o que dá poder 0,80 contra +5 pontos de erro, com α/K, pelo modelo de pareamento em
  que o peso novo conserta metade dos erros do anterior (`poder`); a classe abaixo dele sai com o
  **efeito mínimo detectável** e não recusa sozinha.

Os recortes (o **conjunto do portão**) são os 32×32 que a rede recebe, com o rótulo e a régua de onde
vieram: o real, do corpus por construção do Dvoretsky (a camada pelo mapa, nos níveis da M-03), e o
renderizado da M-51. Nenhum peso muda o conjunto, e ele se grava uma vez no depósito
(`config.paths.deposito_de_predicoes()`), fora do git, porque é imagem de livro. Sem ele na máquina, o
L-07 sai "sem medida" e o portão decide só pelo corpus.

O gabarito por construção **só recusa**, nunca promove (invariante 12 da spec): o peso que passa aqui
ainda passa pelo L-01 no corpus real.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Callable, Dict, List, Mapping, Optional, Sequence

import numpy as np

from core.log import logger

log = logger(__name__)

#: O nível do teste, o poder pedido e o aumento de erro que o portão precisa ver (L-07).
ALFA = 0.05
PODER = 0.80
EFEITO = 0.05

#: O passo da busca do n mínimo e do efeito mínimo detectável.
PASSO_DO_N = 10
PASSO_DO_EFEITO = 0.005
TETO_DO_N = 5000

#: Quantos recortes de cada classe, em cada nível, entram no conjunto; e a semente do sorteio.
TETO_POR_CLASSE_E_NIVEL = 200
SEMENTE = 2

REAL = "real"
RENDERIZADA = "renderizada"

RECUSA = "recusa"
PASSA = "passa"
SEM_MEDIDA = "sem_medida"

ARQUIVO_DAS_IMAGENS = "recortes.npz"
ARQUIVO_DOS_DADOS = "conjunto.json"


def _classes_do_portao() -> tuple:
    from core.nags import NAGS

    lista = (list("♔♕♖♗♘♙") + [s for s, _ in NAGS] + ["x", "+"] + list("abcdefgh")
             + list("12345678") + ["0", "."])
    saida: List[str] = []
    for c in lista:
        if c not in saida:
            saida.append(c)
    return tuple(saida)


#: A lista fechada da L-07: as figurinas, os NAGs da barra rápida, `x` e `+` (o `#` e o `=` já são da
#: barra), as letras e os algarismos de casa, e as duas que o peso de 11-09 quebrou fora delas — o `0`
#: lido `O` e o `.` das reticências do lance das pretas. Nenhuma entra depois de medir.
CLASSES_DO_PORTAO = _classes_do_portao()


# ----------------------------------------------------------------------
# A estatística: o McNemar exato, o Holm, o poder
# ----------------------------------------------------------------------

@lru_cache(maxsize=None)
def _log_fatoriais(teto: int) -> np.ndarray:
    return np.concatenate([[0.0], np.cumsum(np.log(np.arange(1, teto + 1, dtype=float)))])


def _pmf(n: int, p: float) -> np.ndarray:
    """A massa de Bin(n, p) em 0..n."""
    k = np.arange(n + 1)
    if p <= 0.0:
        return (k == 0).astype(float)
    if p >= 1.0:
        return (k == n).astype(float)
    lf = _log_fatoriais(max(n, 1))
    return np.exp(lf[n] - lf[k] - lf[n - k] + k * np.log(p) + (n - k) * np.log1p(-p))


def cauda_binomial(k: int, n: int, p: float) -> float:
    """P(X ≥ k), X ~ Bin(n, p)."""
    if k <= 0:
        return 1.0
    if k > n:
        return 0.0
    return float(min(1.0, _pmf(n, p)[k:].sum()))


def mcnemar_unilateral(b: int, c: int) -> float:
    """O p do McNemar exato unilateral (o novo pior): P(Bin(b + c, ½) ≥ b); 1 sem discordantes."""
    return cauda_binomial(b, b + c, 0.5) if b + c else 1.0


def holm(p_valores: Mapping[str, float]) -> Dict[str, float]:
    """Os p ajustados de Holm, pela mesma chave."""
    ordem = sorted(p_valores, key=lambda k: p_valores[k])
    m = len(ordem)
    saida: Dict[str, float] = {}
    corrente = 0.0
    for i, chave in enumerate(ordem):
        corrente = max(corrente, min(1.0, (m - i) * p_valores[chave]))
        saida[chave] = corrente
    return saida


@lru_cache(maxsize=None)
def _criticos(alfa: float, teto: int) -> np.ndarray:
    """Para cada número de discordantes d, o menor b com P(Bin(d, ½) ≥ b) ≤ α (d + 1 se nenhum)."""
    saida = np.empty(teto + 1, dtype=int)
    for d in range(teto + 1):
        cauda = np.cumsum(_pmf(d, 0.5)[::-1])[::-1]   # cauda[b] = P(B ≥ b)
        abaixo = np.nonzero(cauda <= alfa)[0]
        saida[d] = int(abaixo[0]) if abaixo.size else d + 1
    return saida


def poder(n: int, erro_base: float, efeito: float = EFEITO, alfa: float = ALFA / len(CLASSES_DO_PORTAO)) -> float:
    """O poder do McNemar exato unilateral com n recortes, pelo modelo de pareamento da ME-02b.

    O peso novo conserta metade dos erros do anterior e erra em outros recortes até somar `efeito`:
    por recorte, P(b) = efeito + e/2 e P(c) = e/2. É o modelo que reproduz os números da L-07 (~400
    recortes com e = 2% e ~600 com 5%); com os erros independentes, o n sairia maior.
    """
    pb = efeito + erro_base / 2
    pc = erro_base / 2
    pd = pb + pc
    if n <= 0 or pd <= 0:
        return 0.0
    q = pb / pd
    criticos = _criticos(alfa, max(n, TETO_DO_N))
    pesos = _pmf(n, min(pd, 1.0))
    total = 0.0
    for d in np.nonzero(pesos > 1e-12)[0]:
        total += pesos[d] * cauda_binomial(int(criticos[d]), int(d), q)
    return float(total)


def n_minimo(erro_base: float, efeito: float = EFEITO, alvo: float = PODER,
             alfa: float = ALFA / len(CLASSES_DO_PORTAO)) -> Optional[int]:
    """O menor n, de `PASSO_DO_N` em `PASSO_DO_N`, com poder ≥ `alvo`; `None` acima de `TETO_DO_N`."""
    for n in range(PASSO_DO_N, TETO_DO_N + 1, PASSO_DO_N):
        if poder(n, erro_base, efeito, alfa) >= alvo:
            return n
    return None


def efeito_minimo_detectavel(n: int, erro_base: float, alvo: float = PODER,
                             alfa: float = ALFA / len(CLASSES_DO_PORTAO)) -> Optional[float]:
    """O menor aumento de erro, de 0,5 em 0,5 ponto, com poder ≥ `alvo` em n recortes."""
    passos = int(round((1.0 - erro_base) / PASSO_DO_EFEITO))
    for i in range(1, passos + 1):
        efeito = i * PASSO_DO_EFEITO
        if poder(n, erro_base, efeito, alfa) >= alvo:
            return round(efeito, 4)
    return None


# ----------------------------------------------------------------------
# A decisão
# ----------------------------------------------------------------------

@dataclass
class Classe:
    """Uma linha do portão: a classe, a régua e o que os dois pesos fizeram nos recortes dela."""

    classe: str
    regua: str
    n: int
    erro_anterior: float
    erro_novo: float
    b: int
    c: int
    p: float
    p_ajustado: float = 1.0
    n_minimo: Optional[int] = None
    efeito_minimo: Optional[float] = None
    recusa: bool = False
    marcada: bool = False

    def frase(self) -> str:
        texto = (f"{self.classe} ({self.regua}, n = {self.n}): erro {self.erro_anterior * 100:.1f}% → "
                 f"{self.erro_novo * 100:.1f}%, {self.b} pioras e {self.c} melhoras, p ajustado "
                 f"{self.p_ajustado:.2g}")
        if self.n_minimo is None or self.n < self.n_minimo:
            minimo = "acima do teto" if self.n_minimo is None else str(self.n_minimo)
            texto += f" (abaixo do n mínimo, {minimo}"
            if self.efeito_minimo is not None:
                texto += f"; vê só +{self.efeito_minimo * 100:.1f} pontos"
            texto += ")"
        return texto


@dataclass
class VereditoPorClasse:
    """O que o L-07 decidiu, classe a classe."""

    situacao: str
    motivo: str = ""
    classes: List[Classe] = field(default_factory=list)
    sem_regua: List[str] = field(default_factory=list)

    def pioras(self) -> List[str]:
        """As classes que recusam, em frase."""
        return [c.frase() for c in self.classes if c.recusa]

    def marcadas(self) -> List[str]:
        """As que pioram com p ajustado < α mas estão abaixo do n mínimo: não recusam sozinhas."""
        return [c.frase() for c in self.classes if c.marcada]


def decidir(rotulos: Sequence[str], certo_antes: Sequence[bool], certo_depois: Sequence[bool],
            reguas: Optional[Sequence[str]] = None) -> VereditoPorClasse:
    """O L-07 sobre os mesmos recortes lidos pelos dois pesos (`certo_*[i]` é o recorte `i`)."""
    certo_antes = np.asarray(certo_antes, dtype=bool)
    certo_depois = np.asarray(certo_depois, dtype=bool)
    rotulos = list(rotulos)
    if not (len(rotulos) == len(certo_antes) == len(certo_depois)):
        raise ValueError("rótulos e acertos de tamanhos diferentes")
    reguas = list(reguas) if reguas is not None else [REAL] * len(rotulos)
    por_classe: Dict[str, List[int]] = {}
    for i, r in enumerate(rotulos):
        por_classe.setdefault(r, []).append(i)

    linhas: Dict[str, Classe] = {}
    for classe in CLASSES_DO_PORTAO:
        idx = por_classe.get(classe)
        if not idx:
            continue
        a, d = certo_antes[idx], certo_depois[idx]
        b = int((a & ~d).sum())
        c = int((~a & d).sum())
        linhas[classe] = Classe(
            classe=classe, regua="+".join(sorted({reguas[i] for i in idx})), n=len(idx),
            erro_anterior=float(1.0 - a.mean()), erro_novo=float(1.0 - d.mean()),
            b=b, c=c, p=mcnemar_unilateral(b, c))
    if not linhas:
        return VereditoPorClasse(SEM_MEDIDA, "nenhum recorte de classe da lista")

    ajustados = holm({k: v.p for k, v in linhas.items()})
    for classe, linha in linhas.items():
        linha.p_ajustado = ajustados[classe]
        linha.n_minimo = n_minimo(linha.erro_anterior)
        piora = linha.p_ajustado < ALFA
        if linha.n_minimo is not None and linha.n >= linha.n_minimo:
            linha.recusa = piora
        else:
            linha.efeito_minimo = efeito_minimo_detectavel(linha.n, linha.erro_anterior)
            linha.marcada = piora
    veredito = VereditoPorClasse(PASSA, classes=list(linhas.values()),
                                 sem_regua=[c for c in CLASSES_DO_PORTAO if c not in linhas])
    if any(c.recusa for c in veredito.classes):
        veredito.situacao = RECUSA
    return veredito


# ----------------------------------------------------------------------
# O conjunto do portão
# ----------------------------------------------------------------------

@dataclass
class ConjuntoDoPortao:
    """Os 32×32 de cada recorte, com o rótulo, a régua e o nível; e de onde vieram (`dados`)."""

    imagens: np.ndarray
    rotulos: List[str]
    reguas: List[str]
    niveis: List[str]
    dados: dict = field(default_factory=dict)

    def __len__(self) -> int:
        return len(self.rotulos)


def pasta_do_conjunto() -> Path:
    from config.paths import deposito_de_predicoes

    return deposito_de_predicoes() / "portao_por_classe"


def gravar(conjunto: ConjuntoDoPortao, pasta: Optional[Path] = None) -> Path:
    pasta = Path(pasta) if pasta is not None else pasta_do_conjunto()
    pasta.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(pasta / ARQUIVO_DAS_IMAGENS, imagens=conjunto.imagens.astype(np.uint8))
    dados = dict(conjunto.dados, rotulos=conjunto.rotulos, reguas=conjunto.reguas, niveis=conjunto.niveis)
    with open(pasta / ARQUIVO_DOS_DADOS, "w", encoding="utf-8", newline="\n") as f:
        json.dump(dados, f, ensure_ascii=False)
        f.write("\n")
    return pasta


def carregar(pasta: Optional[Path] = None) -> Optional[ConjuntoDoPortao]:
    """O conjunto gravado, ou `None` se não há (o L-07 sai "sem medida")."""
    pasta = Path(pasta) if pasta is not None else pasta_do_conjunto()
    imagens, dados = pasta / ARQUIVO_DAS_IMAGENS, pasta / ARQUIVO_DOS_DADOS
    if not imagens.is_file() or not dados.is_file():
        return None
    try:
        with np.load(imagens) as z:
            matriz = z["imagens"]
        with open(dados, encoding="utf-8") as f:
            meta = json.load(f)
    except (OSError, ValueError, KeyError) as erro:
        log.warning("o conjunto do portão em %s não abriu; o L-07 fica sem medida: %s", pasta, erro)
        return None
    rotulos, reguas, niveis = meta.pop("rotulos"), meta.pop("reguas"), meta.pop("niveis")
    if not (len(rotulos) == len(reguas) == len(niveis) == len(matriz)):
        log.warning("o conjunto do portão em %s está inconsistente; o L-07 fica sem medida", pasta)
        return None
    return ConjuntoDoPortao(matriz, rotulos, reguas, niveis, meta)


def limitar(rotulos: Sequence[str], niveis: Sequence[str], teto: int = TETO_POR_CLASSE_E_NIVEL,
            semente: int = SEMENTE) -> List[int]:
    """Os índices que ficam: no máximo `teto` por (classe, nível), sorteados pela semente, em ordem."""
    grupos: Dict[tuple, List[int]] = {}
    for i, (r, n) in enumerate(zip(rotulos, niveis)):
        grupos.setdefault((r, n), []).append(i)
    rng = np.random.default_rng(semente)
    ficam: List[int] = []
    for chave in sorted(grupos):
        idx = grupos[chave]
        if len(idx) > teto:
            idx = sorted(rng.choice(idx, size=teto, replace=False).tolist())
        ficam.extend(idx)
    return sorted(ficam)


def recortes_casados(img: np.ndarray, rotulados) -> tuple:
    """(recortes de 32×32, rótulos): as caixas do OpenCV casadas com as rotuladas, só das classes da lista.

    A mesma segmentação certa de `medir_simbolos` (`BoxService.generate_boxes_opencv`, casada pelo
    `avaliacao_pagina.comparar`); o recorte vai reduzido aos 32×32 que a rede recebe.
    """
    import cv2
    from PIL import Image

    from core.avaliacao_pagina import comparar
    from core.services.box_service import BoxService

    boxes = BoxService.generate_boxes_opencv(Image.fromarray(img), separar_colados=True)
    recortes, rotulos = [], []
    if not boxes:
        return recortes, rotulos
    for i, j in comparar(boxes, rotulados).pares:
        rotulo = rotulados[j].char
        if rotulo not in CLASSES_DO_PORTAO:
            continue
        b = boxes[i]
        recorte = img[b.y1:b.y2, b.x1:b.x2]
        if recorte.size == 0:
            continue
        recortes.append(cv2.resize(recorte, (32, 32)))
        rotulos.append(rotulo)
    return recortes, rotulos


def aceitaveis(meta: dict) -> Dict[str, List[int]]:
    """Para cada rótulo normalizado, as classes do modelo que o leem certo."""
    from core.avaliacao_pagina import normalizar

    saida: Dict[str, List[int]] = {}
    for k, c in meta["idx_to_char"].items():
        saida.setdefault(normalizar(c), []).append(int(k))
    return saida


def acertos(model, meta: dict, device, conjunto: ConjuntoDoPortao, lote: int = 512) -> np.ndarray:
    """Para cada recorte do conjunto, se o peso o lê entre as classes aceitáveis do rótulo."""
    import torch

    from core.avaliacao_pagina import normalizar

    aceita = aceitaveis(meta)
    x = torch.from_numpy(conjunto.imagens.astype(np.float32) / 255.0).unsqueeze(1)
    previstos = []
    with torch.no_grad():
        for i in range(0, len(x), lote):
            previstos.append(model(x[i:i + lote].to(device)).argmax(dim=1).cpu().numpy())
    previsto = np.concatenate(previstos) if previstos else np.zeros(0, dtype=int)
    return np.array([int(p) in aceita.get(normalizar(r), ()) for p, r in zip(previsto, conjunto.rotulos)],
                    dtype=bool)


def carregar_peso(model_path, meta_path):
    """O peso e o meta para ler o conjunto (o carregamento do `calibrar_modelo`, sem script)."""
    import torch

    from core.neural_model import SimpleCNN, get_device

    with open(meta_path, encoding="utf-8") as f:
        meta = json.load(f)
    device = get_device()
    model = SimpleCNN(meta["num_classes"]).to(device)
    # weights_only: um peso trocado não executa código ao ser lido (RG-02a, R-08).
    model.load_state_dict(torch.load(model_path, map_location=device, weights_only=True))
    model.eval()
    return model, meta, device


def medir_par(model_path, meta_path, conjunto: ConjuntoDoPortao) -> np.ndarray:
    """Os acertos de um par de pesos no conjunto."""
    model, meta, device = carregar_peso(model_path, meta_path)
    return acertos(model, meta, device, conjunto)


def avaliar(anterior: tuple, novo: tuple, conjunto: Optional[ConjuntoDoPortao] = None,
            medir: Callable = medir_par) -> VereditoPorClasse:
    """O L-07 do par novo contra o anterior; "sem medida" sem o conjunto na máquina."""
    if conjunto is None:
        conjunto = carregar()
    if conjunto is None or not len(conjunto):
        return VereditoPorClasse(SEM_MEDIDA, "o conjunto do portão por classe não está nesta máquina "
                                             f"({pasta_do_conjunto()})")
    antes = medir(anterior[0], anterior[1], conjunto)
    depois = medir(novo[0], novo[1], conjunto)
    return decidir(conjunto.rotulos, antes, depois, conjunto.reguas)
