"""O consenso de motores na faixa de fallback: um voto por palavra, sem perder a posição dela (PD-38).

O consenso comparava a linha inteira: só valia o texto que dois motores escreviam igual do começo ao
fim. Na prática ele nunca corrigia o Tesseract — a linha aceita era a que ele já tinha lido —, e a
aceita ainda perdia as caixas das palavras, o que tirava a linha da fusão por palavra. Medido em
2026-12-22 nas quatro páginas do corpus: o PaddleOCR lia `J.Bolbochan` e `S.Tarrasch`, e ficava o
`].Bolbochan` e o `§.Tarrasch`.

Aqui o leitor principal continua dono da linha e das caixas, e os outros motores votam em cada
palavra dela (`votar`):

- a palavra que outro motor também leu fica;
- a que `minimo` motores **independentes** leram igual entre si, e diferente do principal, é trocada
  no lugar, com a caixa que tinha;
- a de prosa que ninguém confirma fica como está e é uma **disputa**: a linha vai à revisão, com o
  que cada motor leu.

O lance e o sinal solto não se disputam: o lance é da rede de glifos, que os motores não leem
(nenhuma das 81 linhas com figurina saiu exata em motor nenhum), e o traço que cada motor escreve do
seu jeito não é leitura. Caixa alta e baixa são leituras diferentes: a troca silenciosa de uma pela
outra, que a comparação sem caixa permitia, acabou.

**O motor que falta não é defeito da linha.** `MotorComPrazo` o desliga para o resto do livro, com um
aviso no log, em vez de tentar de novo em cada faixa; e a chamada tem prazo, porque um motor preso
prenderia a exportação (a F124 fez o mesmo com o Tesseract).
"""
from __future__ import annotations

import queue
import threading
import weakref
from collections import defaultdict
from difflib import SequenceMatcher
from typing import Any, Mapping, Sequence

from core.log import logger
from core.ocr_ab import _dominio_do_token, normalizar_tipografia
from core.ocr_result import OCRHypothesis

log = logger(__name__)

#: Quanto um motor pode levar numa faixa. Medido em 88 faixas: mediana de 0,12 s no EasyOCR e 0,24 s
#: no PaddleOCR; é o prazo do motor que não volta, e não o do lento, o mesmo da faixa do Tesseract.
PRAZO_DA_FAIXA_S = 30.0
#: A primeira chamada carrega o modelo (5 s e 14 s medidos) e pode baixar os pesos.
PRAZO_DA_CARGA_S = 180.0
#: Quantas falhas seguidas desligam o motor que já respondeu neste livro. O que falha na primeira
#: chamada não está instalado, ou não carrega, e se desliga ali mesmo.
FALHAS_ATE_DESISTIR = 3


# ---------------------------------------------------------------------- o voto

def _chave(texto: str) -> str:
    """O que se compara: a tipografia dobrada (traço, aspa) e sem espaço, com a caixa."""
    return "".join(normalizar_tipografia(texto).split())


def _tem_letra_ou_digito(texto: str) -> bool:
    return any(c.isalnum() for c in texto)


def _compacto(texto: str) -> tuple[str, list[int], set[int]]:
    """`(texto sem espaços, posição de cada caractere no original, onde começa palavra)`."""
    letras, posicoes, inicios = [], [], set()
    anterior = " "
    for i, c in enumerate(texto):
        if not c.isspace():
            if anterior.isspace():
                inicios.add(len(letras))
            letras.append(c)
            posicoes.append(i)
        anterior = c
    return "".join(letras), posicoes, inicios


def leituras_por_palavra(palavras: Sequence[str], texto: str) -> list[str]:
    """O que `texto` diz no lugar de cada uma das `palavras`; vazio onde não diz nada.

    O alinhamento é por caractere, sem os espaços: um motor cola o travessão no nome
    (`J.Bolbochan-L.Pachman`), e por palavra a linha inteira desalinhava. O que o outro leu a
    mais, entre duas palavras, é da vizinha em que está colado; solto, é de ninguém.
    """
    base = "".join("".join(p.split()) for p in palavras)
    outro, posicoes, inicios = _compacto(texto)
    dobra = str.maketrans({"–": "-", "—": "-", "‘": "'", "’": "'", "“": '"', "”": '"'})
    par: dict[int, int] = {}
    for a, b, n in SequenceMatcher(None, base.translate(dobra), outro.translate(dobra),
                                   autojunk=False).get_matching_blocks():
        par.update((a + k, b + k) for k in range(n))
    faixas: list[list[int] | None] = []
    cursor = 0
    for palavra in palavras:
        tamanho = len("".join(palavra.split()))
        casados = [par[i] for i in range(cursor, cursor + tamanho) if i in par]
        faixas.append([casados[0], casados[-1] + 1] if casados else None)
        cursor += tamanho
    # Estica cada faixa sobre o que ficou sem dono, até a borda da palavra do outro motor.
    for i, faixa in enumerate(faixas):
        if faixa is None:
            continue
        piso = max((f[1] for f in faixas[:i] if f), default=0)
        teto = min((f[0] for f in faixas[i + 1:] if f), default=len(outro))
        while faixa[0] > piso and faixa[0] not in inicios:
            faixa[0] -= 1
        while faixa[1] < teto and faixa[1] not in inicios:
            faixa[1] += 1
    # A palavra sem nenhum caractere em comum fica com o que sobrou entre as vizinhas.
    for i, faixa in enumerate(faixas):
        if faixa is not None:
            continue
        piso = max((f[1] for f in faixas[:i] if f), default=0)
        teto = min((f[0] for f in faixas[i + 1:] if f), default=len(outro))
        if piso < teto:
            faixas[i] = [piso, teto]
    return [texto[posicoes[f[0]]:posicoes[f[1] - 1] + 1] if f and f[0] < f[1] else ""
            for f in faixas]


def votar(palavras: Sequence[str], leituras: Mapping[str, tuple[str, float]],
          minimo: int = 2) -> tuple[list[tuple[str, float | None]], list[dict], list[str]]:
    """`(palavras votadas, trocas, disputas)` de uma linha do leitor principal.

    `leituras` traz `(texto, confiança)` por motor, sem o principal, que conta como um voto. Há uma
    votada por palavra, na ordem, com a confiança de quem a trocou, ou `None` na que ficou. O sinal
    solto que `minimo` motores não veem sai (a votada é vazia): é o `_` ou a aspa que o Tesseract
    faz da borda da faixa.
    """
    minimo = max(1, int(minimo))
    lidas = {motor: leituras_por_palavra(palavras, texto)
             for motor, (texto, _conf) in leituras.items() if str(texto or "").strip()}
    votadas: list[tuple[str, float | None]] = []
    trocas: list[dict] = []
    disputas: list[str] = []
    for i, palavra in enumerate(palavras):
        votos: dict[str, list[str]] = defaultdict(list)
        for motor, por_palavra in lidas.items():
            votos[_chave(por_palavra[i])].append(motor)
        de_palavra = _tem_letra_ou_digito(palavra)
        if 1 + len(votos.get(_chave(palavra), ())) >= minimo:
            votadas.append((palavra, None))
            continue
        if _dominio_do_token(palavra) == "notation":
            votadas.append((palavra, None))
            continue
        # Só outros motores trocam, e nunca um sozinho: com `minimo` 1, a palavra já ficou acima.
        chave, a_favor = max(votos.items(), key=lambda v: len(v[1]), default=("", []))
        if len(a_favor) >= minimo and (_tem_letra_ou_digito(chave) or (not chave and not de_palavra)):
            melhor = max(a_favor, key=lambda m: leituras[m][1])
            nova = lidas[melhor][i]
            trocas.append({"de": palavra, "para": nova, "motores": sorted(a_favor)})
            votadas.append((nova, sum(leituras[m][1] for m in a_favor) / len(a_favor)))
            continue
        votadas.append((palavra, None))
        if de_palavra and lidas:
            disputas.append(palavra)
    return votadas, trocas, disputas


# ---------------------------------------------------------------------- o motor

def _servir(pedidos: "queue.SimpleQueue") -> None:
    """O corpo da thread de um motor: atende um pedido por vez, até o `None`."""
    while True:
        pedido = pedidos.get()
        if pedido is None:
            return
        funcao, resposta = pedido
        try:
            resposta.put((funcao(), None))
        except Exception as erro:  # noqa: BLE001 — devolvida a quem pediu
            resposta.put((None, erro))


class MotorComPrazo:
    """Um adapter de `core.ocr_engines` que tem prazo e sabe desistir.

    O motor roda numa thread própria, a mesma por todo o livro (o torch monta um grupo de threads
    por thread que o chama). A que passa do prazo não se mata: ela é `daemon`, fica para trás, e o
    motor sai do consenso. `motivo` diz por que saiu; vazio enquanto está em uso.
    """

    def __init__(self, adapter: Any, *, prazo: float = PRAZO_DA_FAIXA_S,
                 prazo_da_carga: float = PRAZO_DA_CARGA_S):
        self.adapter = adapter
        self.nome = str(adapter.name)
        self.prazo, self.prazo_da_carga = prazo, prazo_da_carga
        self.motivo = ""
        self._respondeu = False
        self._seguidas = 0
        self._pedidos: "queue.SimpleQueue | None" = None

    def ler(self, faixa: Any) -> tuple[OCRHypothesis | None, str]:
        """`(leitura, erro)`: um dos dois. Desligado, o erro é o motivo, sem chamar o motor."""
        if self.motivo:
            return None, self.motivo
        if self._pedidos is None:
            self._pedidos = queue.SimpleQueue()
            threading.Thread(target=_servir, args=(self._pedidos,), daemon=True,
                             name=f"consenso-{self.nome}").start()
            weakref.finalize(self, self._pedidos.put, None)
        resposta: "queue.SimpleQueue" = queue.SimpleQueue()
        adapter = self.adapter
        self._pedidos.put((lambda: adapter.recognize(faixa, level="line"), resposta))
        prazo = self.prazo if self._respondeu else self.prazo_da_carga
        try:
            lida, erro = resposta.get(timeout=prazo)
        except queue.Empty:
            return None, self._desligar(f"não respondeu em {prazo:g} s")
        if erro is None and not isinstance(lida, OCRHypothesis):
            erro = TypeError("o adapter devolveu um tipo inválido")
        if erro is None:
            self._respondeu, self._seguidas = True, 0
            return lida, ""
        texto = f"{type(erro).__name__}: {erro}"
        self._seguidas += 1
        if not self._respondeu or self._seguidas >= FALHAS_ATE_DESISTIR:
            return None, self._desligar(texto)
        return None, texto

    def _desligar(self, motivo: str) -> str:
        self.motivo = motivo
        log.warning("o consenso de motores segue sem o %s até o fim deste livro: %s", self.nome, motivo)
        return motivo


# ---------------------------------------------------------------------- a linha

def linha_votada(registro: Sequence[Any], leituras: Mapping[str, tuple[str, float]],
                 minimo: int = 2) -> tuple[tuple[Any, ...], list[dict], list[str]]:
    """`(registro, trocas, disputas)`: o registro do leitor principal com as palavras votadas.

    O registro é o de `livro._registro_da_faixa`: `(texto, confiança, caixa, detalhes)`. A palavra
    trocada herda a caixa da que saiu, e a linha continua na fusão por palavra.
    """
    texto, confianca, caixa = str(registro[0]).strip(), registro[1], registro[2]
    detalhes = tuple(registro[3]) if len(registro) > 3 else ()
    palavras = [str(d[0]) for d in detalhes] or texto.split()
    votadas, trocas, disputas = votar(palavras, leituras, minimo)
    if not trocas:
        return (texto, confianca, caixa, detalhes), trocas, disputas
    novos = tuple((palavra, detalhe[1] if conf is None else conf, *detalhe[2:])
                  for detalhe, (palavra, conf) in zip(detalhes, votadas) if palavra)
    return (" ".join(p for p, _c in votadas if p), confianca, caixa, novos), trocas, disputas
