"""
A decisão da figura de um tabuleiro: o que a leitura, o porteiro e a legenda dizem dele.

**Por que existe** (ME-16 do motor de estrutura, M-59; T-9 da spec): dois caminhos decidiam a figura
de um tabuleiro — `livro._figura_do_diagrama`, o do OCR, e `pdf_nativo._figura_da_imagem`, o do
tabuleiro em imagem dentro de um PDF de camada —, e o segundo era cópia pobre do primeiro: sem a
leitura estável da borda e sem o lado pela legalidade. A decisão mora aqui, uma só: a leitura
(`diagrama.ler`, com o árbitro legal da ME-15), o porteiro (`diagrama.confiavel`), a leitura estável
que recupera a borda de scan, o lado que a legenda diz e o que a legalidade desambigua. O **desenho**
fica em cada caminho (a `Figura` do `livro`, `_desenhada` no `pdf_nativo`): ele depende das opções de
cada um, e não do que o tabuleiro é.

Importa `diagrama` e `lado_a_jogar`; **nunca** `livro` nem `pdf_nativo` — o ciclo que a PD-22 desfez
não volta (`tests/test_homografia.py` lê os imports do arquivo).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Tuple

import chess
import numpy as np

from core import diagrama
from core import lado_a_jogar as lado_jogar
from core.log import logger

log = logger(__name__)


@dataclass
class DecisaoDaFigura:
    """O que se decidiu sobre um tabuleiro, antes de desenhá-lo ou recortá-lo.

    `passa` diz se a leitura merece virar desenho; `fen` só existe quando passa, já com o lado.
    `lado_a_jogar` e `lado_origem` são os da figura (a legenda, a legalidade ou a convenção);
    `lado_da_legenda` é só o que o texto impresso disse — é o que o desenho mostra, porque o
    indicador de quem joga só se desenha quando o livro **sabe** o lado (ED-05, DEC-06).
    `sem_modelo` guarda o `diagrama.ModeloAusente` quando a rede não carregou: cada caminho diz
    isso com as palavras dele.
    """

    leitura: Optional["diagrama.Leitura"] = None
    passa: bool = False
    motivo: str = ""
    fen: Optional[str] = None
    lado_a_jogar: Optional[str] = None
    lado_origem: str = "convencao"
    lado_da_legenda: Optional[str] = None
    candidata: Optional[object] = None
    sem_modelo: Optional[Exception] = None


def ajustar_lado_por_legalidade(fen: str) -> Tuple[str, Optional[str], str]:
    """Corrige só a convenção de turno quando a posição o desambigua.

    Um diagrama não informa o turno, então ``w`` continua sendo a convenção.
    Há, porém, posições impressas depois de um lance das brancas nas quais
    ``w`` torna o FEN inválido porque o rei preto fica em xeque fora do turno.
    Nesse caso, e somente nesse caso, ``b`` pode ser inferido sem alterar as
    peças lidas. A origem continua explícita para a revisão editorial.
    """
    texto = str(fen or "").strip()
    try:
        atual = chess.Board(texto)
    except ValueError:
        return texto, None, "convencao"
    if atual.is_valid() or atual.status() != chess.STATUS_OPPOSITE_CHECK:
        return texto, None, "convencao"

    campos = texto.split()
    lado_atual = campos[1] if len(campos) > 1 else "w"
    lado_oposto = "b" if lado_atual == "w" else "w"
    candidato = lado_jogar.com_lado(texto, lado_oposto)
    try:
        if chess.Board(candidato).is_valid():
            return candidato, lado_oposto, "legalidade"
    except ValueError:
        log.debug("lado pela legalidade: o FEN %r não forma tabuleiro", candidato)
    return texto, None, "convencao"


def leitura_estavel(cinza: np.ndarray, tab: Tuple[int, int, int, int], leitura: "diagrama.Leitura", *,
                    orientacao: Optional[str] = None) -> Optional["diagrama.Leitura"]:
    """Recupera uma leitura boa que perdeu o porteiro por uma borda de scan.

    Em páginas com trama, a divisão de uma casa pode cair um ou dois pixels
    fora do tabuleiro e derrubar a confiança de uma única peça/casa vazia.
    Não basta baixar o porteiro: isso aceitaria tabuleiros errados. Aqui a
    leitura original precisa ser plausível, ficar próxima do corte e produzir
    exatamente o mesmo FEN em duas pequenas expansões da borda.
    """
    if not leitura.plausivel:
        return None

    pecas = [c.confianca for c in leitura.casas if c.simbolo]
    ocupacoes = [c.confianca_ocupacao for c in leitura.casas]
    if not pecas or min(min(pecas), min(ocupacoes)) < 0.85:
        return None

    x1, y1, x2, y2 = tab
    delta = max(1, min(4, int(round(min(x2 - x1, y2 - y1) * 0.004))))
    candidatos = [leitura]
    forma = cinza.shape[:2]
    for sinal in (-1, 1):
        margem = sinal * delta
        caixa = (max(0, x1 + margem), max(0, y1 + margem),
                 min(forma[1], x2 - margem), min(forma[0], y2 - margem))
        alternativa = diagrama.ler(cinza, caixa, orientacao=orientacao or "branca", arbitro="legal")
        if alternativa.plausivel:
            candidatos.append(alternativa)

    mesmo_fen = [c for c in candidatos if c.fen() == leitura.fen()]
    if len(mesmo_fen) < 3:
        return None

    def firmeza(c):
        pecas = [p.confianca for p in c.casas if p.simbolo]
        return min(min(pecas, default=0.0),
                   min((p.confianca_ocupacao for p in c.casas), default=0.0))

    return max(mesmo_fen, key=firmeza)


def decidir(cinza: np.ndarray, tab: Tuple[int, int, int, int], *, orientacao: Optional[str] = None,
            legenda: str = "", cabecalho: str = "", ler: bool = True,
            candidatas: bool = False) -> DecisaoDaFigura:
    """A decisão sobre o tabuleiro `tab` (x1, y1, x2, y2 em pixels de `cinza`).

    `orientacao` é a que os rótulos impressos disseram (`None`: as brancas embaixo, por convenção);
    `legenda` e `cabecalho`, o texto de baixo e o de cima, de onde sai o lado a jogar
    (`lado_a_jogar.ler_varios`). `ler=False` é o recorte escolhido: não se lê para desenhar, e
    com `candidatas` lê-se só para a leitura candidata (o motor de estrutura ligado, ME-05a).

    Passando o porteiro — ou recuperada pela leitura estável —, o FEN leva o lado da legenda; sem
    legenda, o da legalidade quando a posição o desambigua, e senão a convenção, declarada.
    """
    lido = lado_jogar.ler_varios(lado_jogar.normalizar_legenda(cabecalho),
                                 lado_jogar.normalizar_legenda(legenda))
    decisao = DecisaoDaFigura(lado_a_jogar=lido.lado, lado_da_legenda=lido.lado,
                              lado_origem="legenda" if lido else "convencao")
    if not (ler or candidatas):
        return decisao
    try:
        leitura = diagrama.ler(cinza, tab, orientacao=orientacao or "branca", candidatas=candidatas,
                               arbitro="legal")
        passa, motivo = diagrama.confiavel(leitura)
        if candidatas:
            decisao.candidata = diagrama.candidata(leitura, motivo)
        if not ler:
            decisao.leitura, decisao.motivo = leitura, motivo
            return decisao
        if not passa:
            # A borda da digitalização pode deslocar a divisão de uma casa sem alterar a posição.
            # Só aceita a recuperação se as duas expansões repetirem a mesma posição legal.
            estavel = leitura_estavel(cinza, tab, leitura, orientacao=orientacao)
            if estavel is not None:
                leitura, passa, motivo = estavel, True, ""
    except diagrama.ModeloAusente as erro:
        decisao.sem_modelo = erro
        return decisao
    decisao.leitura, decisao.passa, decisao.motivo = leitura, passa, motivo
    if passa:
        fen = lado_jogar.com_lado(leitura.fen(), lido.lado)
        inferido = None
        if not lido:
            fen, inferido, decisao.lado_origem = ajustar_lado_por_legalidade(fen)
        decisao.fen = fen
        decisao.lado_a_jogar = lido.lado or inferido
    return decisao
