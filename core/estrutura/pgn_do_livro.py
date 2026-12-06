"""O PGN do livro lido da árvore do motor de estrutura (ME-09, M-41).

**Por que existe.** O PGN do editor saía do `_Escritor._lances` do `pgn_io`, que percorria os
tokens de novo, com regras próprias: o comentário que abre uma variante ia ao lance de antes, o NAG
escrito antes do primeiro lance sumia, o `Round` recomeçava em cada capítulo, a partida que parava
num lance ilegal acabava calada e os exercícios não existiam. O motor já tem a árvore de cada partida
(`PartidaDoLivro`, com o começo de cada variante, os NAG pelo replay e a parada da parcial) e os
exercícios pareados com a solução (M-17): este módulo só a escreve. Um escritor para o capítulo e
para o livro, e para os dois caminhos — o editor (`core/editor/pgn_io.py`) e, na ME-08b, o "Exportar
→ Livro".

**O que sai.** Uma partida por partida do livro e uma por exercício, na ordem do texto; as sete tags
sempre (`?` no que falta), `[Annotator]` com o autor do livro, `[SetUp]`/`[FEN]` quando a partida não
começa na posição inicial (a raiz da árvore, M-49, com o número de lance do livro); as variantes só
das partidas `integra`. A `parcial` sai até onde parou, com um comentário fixo e o texto do livro dali
em diante, `Result "*"` e `[PyBoxEstado]`; a `descritiva` e a `sem_posicao`, sem lances, com o texto
em comentário. O exercício leva o `[FEN]` do diagrama, o enunciado no comentário inicial e a solução
como linha principal; sem solução, `{solução não encontrada no livro}`.

**O nome lido não vira tag sem confirmação** (invariante 23): `White`, `Black`, `Event`, `Site` e
`Date` saem dos campos do cabeçalho (M-16) só quando o texto é da camada ou do usuário (`nome_vale`)
ou o campo foi confirmado; o do OCR vai como comentário. Nos comentários, a figurina vira a letra
inglesa (o peão some) e `½` vira `1/2`; a letra de peça da prosa nunca muda.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any, Callable, Optional, Sequence

from core.estrutura.itens import ItemDeDiagrama, ItemDeTexto, ItemDeTitulo
from core.estrutura.modelo import EstruturaDoLivro, Exercicio, PartidaDoLivro, Variante

RESULTADOS = {"1-0": "1-0", "0-1": "0-1", "½-½": "1/2-1/2", "1/2-1/2": "1/2-1/2", "½–½": "1/2-1/2",
              "1–0": "1-0", "0–1": "0-1", "*": "*"}
#: As sete tags do padrão (o STR), sempre presentes.
SETE_TAGS = ("Event", "Site", "Date", "Round", "White", "Black", "Result")
#: A figurina vira a letra inglesa nos comentários; o peão some (M-41).
FIGURINAS = {"♔": "K", "♕": "Q", "♖": "R", "♗": "B", "♘": "N", "♙": "",
             "♚": "K", "♛": "Q", "♜": "R", "♝": "B", "♞": "N", "♟": ""}
#: O que o Latin-1 (ChessBase) não tem, na forma mais próxima que ele tem.
_LATIN1 = {"–": "-", "—": "-", "−": "-", "…": "...", "‘": "'", "’": "'", "“": '"', "”": '"',
           "„": '"', "•": "*", "→": "->", "←": "<-", "⩲": "+/=", "⩱": "=/+", "∓": "-/+", "∞": "oo"}
MENSAGEM_SEM_SOLUCAO = "solução não encontrada no livro"
#: O número de lance colado antes do trecho da parada ("23." de "23.Txe5", "23..." de "23...Rf8").
_RE_NUMERO_ANTES = re.compile(r"\d{1,3}\s?\.(?:\.\.|…)?\s*$")
#: Quantos itens depois do rótulo da solução a partida dela pode começar.
ITENS_DA_SOLUCAO = 6


@dataclass(frozen=True)
class OpcoesDoPgn:
    """`titulo` é o `Event` de reserva (o título do livro, dado editorial); `autor`, o `Annotator`;
    `latin1` troca o que o Latin-1 não tem (o arquivo do ChessBase); `simbolo_dos_nags` põe o
    símbolo do NAG acima de 139 (fora do padrão) num comentário, ao lado do `$n`."""

    titulo: str = ""
    autor: str = ""
    latin1: bool = False
    simbolo_dos_nags: bool = False


@dataclass
class PgnDoLivro:
    """O texto PGN, as partidas (`chess.pgn.Game`) na ordem, os avisos e as contagens."""

    texto: str
    jogos: list = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)
    contagens: dict = field(default_factory=dict)


def pgn_do_livro(itens: Sequence[Any], estrutura: EstruturaDoLivro, opcoes: OpcoesDoPgn = OpcoesDoPgn(), *,
                 capitulo_do_item: Optional[Callable[[int], int]] = None,
                 nome_vale: Optional[Callable[[int], bool]] = None) -> PgnDoLivro:
    """O PGN dos `itens` (os mesmos dados ao `estruturar`) pela `estrutura` deles.

    `capitulo_do_item(k)` dá o número do capítulo do item `k` (o `Round` é "capítulo.partida");
    sem ela, conta os títulos de nível 1. `nome_vale(k)` diz se o nome lido no item `k` vale como
    tag; sem ela, vale o da camada e o do editor (a leitura do item, ou a do texto seguinte no
    título)."""
    escritor = _Escritor(list(itens), estrutura, opcoes, capitulo_do_item or _capitulos_pelos_titulos(itens),
                         nome_vale or _nome_pela_leitura(itens))
    return escritor.escrever()


def _capitulos_pelos_titulos(itens: Sequence[Any]) -> Callable[[int], int]:
    numeros, atual = [], 0
    for item in itens:
        if isinstance(item, ItemDeTitulo) and item.nivel <= 1 and (item.texto or "").strip():
            atual += 1
        numeros.append(max(atual, 1))
    return lambda k: numeros[k] if 0 <= k < len(numeros) else max(atual, 1)


def _nome_pela_leitura(itens: Sequence[Any]) -> Callable[[int], bool]:
    def vale(k: int) -> bool:
        for item in itens[k:k + ITENS_DA_SOLUCAO]:
            if isinstance(item, ItemDeTexto) and item.sinais is not None:
                return item.sinais.leitura in ("camada", "editor")
        return False
    return vale


def comentario_pgn(texto: str) -> str:
    """O texto como comentário PGN: uma linha, as figurinas em letras inglesas (o peão some), `½` em
    `1/2`, e as chaves trocadas por parênteses (a chave fecharia o comentário)."""
    texto = " ".join(str(texto or "").split())
    if texto.startswith("{") and texto.endswith("}") and texto.count("{") == 1 and texto.count("}") == 1:
        texto = texto[1:-1].strip()                 # o comentário que o livro já pôs entre chaves
    texto = "".join(FIGURINAS.get(c, c) for c in texto).replace("½", "1/2")
    return texto.replace("{", "(").replace("}", ")").strip()


def para_latin1(texto: str) -> str:
    """O texto só com o que o Latin-1 tem: a tabela, depois a decomposição, depois `?`."""
    saida = []
    for c in texto:
        c = _LATIN1.get(c, c)
        if all(ord(x) < 256 for x in c):
            saida.append(c)
            continue
        base = "".join(x for x in unicodedata.normalize("NFKD", c) if ord(x) < 256 and not unicodedata.combining(x))
        saida.append(base or "?")
    return "".join(saida)


def _simbolo_do_nag(codigo: int) -> str:
    from core import nags

    nag = nags.POR_CODIGO.get(codigo)
    return nag.simbolo if nag is not None and nag.simbolo else f"${codigo}"


def _juntar(*partes: str) -> str:
    return " ".join(p for p in (comentario_pgn(x) for x in partes) if p)


class _Escritor:
    def __init__(self, itens, estrutura: EstruturaDoLivro, opcoes: OpcoesDoPgn, capitulo_do_item, nome_vale):
        self.itens = itens
        self.estrutura = estrutura
        self.opcoes = opcoes
        self.capitulo_do_item = capitulo_do_item
        self.nome_vale = nome_vale
        self.avisos: list[str] = []
        self.contagens = {"partidas": 0, "lances": 0, "exercicios": 0, "exercicios_com_solucao": 0,
                          "parciais": 0, "sem_lances": 0, "nomes_sugeridos": 0, "nomes_nas_tags": 0}
        self.rounds: set[str] = set()
        self.proximo: dict[int, int] = {}
        #: Onde o motor achou lance ilegal (o aviso da parcial diz "não é legal").
        self.ilegais = {(s.ancora.item, s.ancora.inicio) for s in estrutura.suspeitas
                        if s.codigo in ("lance_ilegal", "lance_ambiguo")}

    # ------------------------------------------------------------------ a ordem
    def escrever(self) -> PgnDoLivro:
        import chess.pgn

        partidas = list(self.estrutura.partidas)
        consumidas: dict[int, int] = {}                # índice da partida → índice do exercício
        for e_idx, exercicio in enumerate(self.estrutura.exercicios):
            alvo = self._partida_do_exercicio(exercicio, partidas, consumidas)
            if alvo is not None:
                consumidas[alvo] = e_idx
        da_partida = {e: p for p, e in consumidas.items()}
        ordem = []
        for indice, partida in enumerate(partidas):
            if indice not in consumidas:
                ordem.append((_primeiro_item(partida), 1, "partida", indice))
        for e_idx, exercicio in enumerate(self.estrutura.exercicios):
            ordem.append((exercicio.enunciado.item, 0, "exercicio", e_idx))
        ordem.sort()
        jogos = []
        for _item, _desempate, tipo, indice in ordem:
            if tipo == "partida":
                jogo = self._jogo_da_partida(partidas[indice])
            else:
                exercicio = self.estrutura.exercicios[indice]
                p = da_partida.get(indice)
                jogo = self._jogo_do_exercicio(exercicio, partidas[p] if p is not None else None)
            if jogo is not None:
                jogos.append(jogo)
        textos = [j.accept(chess.pgn.StringExporter(headers=True, variations=True, comments=True)) for j in jogos]
        texto = "\n\n".join(textos) + ("\n" if textos else "")
        if self.opcoes.latin1:
            texto = para_latin1(texto)
        self.contagens["partidas"] = len(jogos)
        return PgnDoLivro(texto, jogos, self.avisos, self.contagens)

    def _partida_do_exercicio(self, exercicio: Exercicio, partidas, consumidas) -> Optional[int]:
        """A partida que é a solução do exercício: a pareada (M-17), que começa logo depois do rótulo
        da solução; ou a que abre no diagrama do exercício, sem outra figura entre os dois (o livro
        que resolve no próprio texto, como o Dvoretsky)."""
        if exercicio.diagrama is None:
            return None
        casas = _casas(getattr(self.itens[exercicio.diagrama], "fen", None))
        if not casas:
            return None
        for indice, partida in enumerate(partidas):
            if indice in consumidas or _casas(partida.fen_inicial) != casas:
                continue
            primeiro = _primeiro_item(partida)
            if exercicio.estado == "pareado" and exercicio.solucao is not None:
                if exercicio.solucao.item < primeiro <= exercicio.solucao.item + ITENS_DA_SOLUCAO:
                    return indice
            elif exercicio.diagrama < primeiro and not any(
                    isinstance(self.itens[k], ItemDeDiagrama) for k in range(exercicio.diagrama + 1, primeiro)):
                return indice
        return None

    # ------------------------------------------------------------------ as tags
    def _round(self, capitulo: int, numero: Optional[int] = None) -> str:
        """`capítulo.número`, único no livro: o número impresso do exercício quando está livre; senão
        o próximo livre do capítulo."""
        if numero is not None and f"{capitulo}.{numero}" not in self.rounds:
            valor = f"{capitulo}.{numero}"
        else:
            k = self.proximo.get(capitulo, 1)
            while f"{capitulo}.{k}" in self.rounds:
                k += 1
            self.proximo[capitulo] = k + 1
            valor = f"{capitulo}.{k}"
        self.rounds.add(valor)
        return valor

    def _cabecalhos(self, jogo, partida: Optional[PartidaDoLivro], rodada: str) -> list[str]:
        """As sete tags e o `Annotator`; devolve os comentários: o autor do estudo e os nomes que não valem
        como tag."""
        jogo.headers.clear()
        valores = {"Event": comentario_pgn(self.opcoes.titulo) or "?", "Site": "?", "Date": "????.??.??",
                   "Round": rodada, "White": "?", "Black": "?", "Result": "*"}
        sugeridos: list[str] = []
        comentarios: list[str] = []
        campos = partida.cabecalho if partida is not None else {}
        for nome, campo in campos.items():
            vale = campo.confirmado or self.nome_vale(campo.ancora.item)
            valor = comentario_pgn(campo.valor)
            if not valor:
                continue
            tag = {"brancas": "White", "pretas": "Black", "evento": "Event", "lugar": "Site"}.get(nome)
            if nome == "ano":
                tag, valor = "Date", f"{valor}.??.??"
            if nome == "autor":
                # O autor do estudo ("K.Behting 1906") não tem tag no padrão: o parágrafo dele já é o
                # começo do comentário da partida; o do OCR vai também na lista do não confirmado.
                if not vale:
                    sugeridos.append(f"Autor: {valor}")
                continue
            if tag is None:
                continue
            if vale:
                valores[tag] = valor
                self.contagens["nomes_nas_tags"] += tag in ("White", "Black")
            elif tag in ("White", "Black", "Event", "Site", "Date"):
                sugeridos.append(f"{tag}: {comentario_pgn(campo.valor)}")
                self.contagens["nomes_sugeridos"] += tag in ("White", "Black")
        for tag in SETE_TAGS:
            jogo.headers[tag] = valores[tag]
        if self.opcoes.autor.strip():
            jogo.headers["Annotator"] = comentario_pgn(self.opcoes.autor)
        if sugeridos:
            comentarios.append("PyBoxEditor: cabeçalho lido pelo OCR, não confirmado — " + "; ".join(sugeridos) + ".")
        return comentarios

    # ------------------------------------------------------------------ a partida
    def _jogo_da_partida(self, partida: PartidaDoLivro):
        import chess
        import chess.pgn

        jogo = chess.pgn.Game()
        capitulo = self.capitulo_do_item(_primeiro_item(partida))
        sugeridos = self._cabecalhos(jogo, partida, self._round(capitulo))
        texto_inicial = [partida.comentario_inicial, *sugeridos]
        if partida.estado in ("descritiva", "sem_posicao"):
            jogo.headers["PyBoxEstado"] = partida.estado
            jogo.comment = _juntar(*texto_inicial, self._texto_dos_itens(partida))
            self.contagens["sem_lances"] += 1
            return jogo
        try:
            board = chess.Board(partida.fen_inicial)
        except ValueError:
            self.avisos.append(f"partida {jogo.headers['Round']}: a posição de partida não é um FEN "
                               f"({partida.fen_inicial})")
            jogo.headers["PyBoxEstado"] = "sem_posicao"
            jogo.comment = _juntar(*texto_inicial, self._texto_dos_itens(partida))
            self.contagens["sem_lances"] += 1
            return jogo
        if board.fen() != chess.STARTING_FEN:
            jogo.setup(board)
        principal = partida.principal
        texto_inicial.append(self._comeco(principal, board))
        jogo.comment = _juntar(*texto_inicial)
        if partida.estado == "parcial":
            self.contagens["parciais"] += 1
            jogo.headers["PyBoxEstado"] = f"parcial: {partida.motivo or '?'}"
            ultimo, anterior = self._linha_ate_a_parada(jogo, board, partida)
            aviso = self._aviso_da_parada(partida, anterior)
            resto = self._texto_depois_da_parada(partida)
            destino = ultimo if ultimo is not jogo else jogo
            destino.comment = _juntar(destino.comment, aviso, resto)
            return jogo
        self._linha(jogo, board, principal, com_variantes=True)
        resultado = partida.resultado.valor if partida.resultado is not None else "*"
        jogo.headers["Result"] = RESULTADOS.get(resultado.strip(), "*")
        return jogo

    def _comeco(self, variante: Variante, board) -> str:
        """O começo de uma variante como texto: os NAG escritos antes do primeiro lance, o rótulo do
        ramo e a prosa (M-41: o python-chess grudaria o NAG no lance anterior)."""
        nags = " ".join(_simbolo_do_nag(c) for c in variante.nags_iniciais)
        rotulo = f"{variante.rotulo})" if variante.rotulo else ""
        return _juntar(rotulo, nags, variante.comentario_inicial)

    def _linha(self, no, board, variante: Variante, *, com_variantes: bool, ate: Optional[int] = None):
        """Escreve a `variante` a partir do nó `no` (posição `board`); devolve o último nó. As
        alternativas de cada lance partem da posição antes dele e ficam depois dele no nó."""
        lances = variante.lances if ate is None else variante.lances[:ate]
        atual = no
        for i, lance in enumerate(lances):
            try:
                movimento = board.parse_san(lance.san)
            except ValueError:
                self.avisos.append(f"{lance.lido}: o lance da árvore não joga na posição do PGN ({board.fen()})")
                return atual
            filho = atual.add_variation(movimento)
            self._anotar(filho, lance)
            self.contagens["lances"] += 1
            if com_variantes:
                for alternativa in variante.filhas[i]:
                    if not alternativa.lances:
                        continue
                    copia = board.copy(stack=False)
                    try:
                        primeiro = copia.parse_san(alternativa.lances[0].san)
                    except ValueError:
                        self.avisos.append(f"{alternativa.lances[0].lido}: a variante não joga na posição do PGN")
                        continue
                    ramo = atual.add_variation(primeiro)
                    ramo.starting_comment = self._comeco(alternativa, board)
                    self._anotar(ramo, alternativa.lances[0])
                    self.contagens["lances"] += 1
                    copia.push(primeiro)
                    resto = Variante(alternativa.lances[1:], alternativa.filhas[1:])
                    self._linha(ramo, copia, resto, com_variantes=True)
            board = board.copy(stack=False)
            board.push(movimento)
            atual = filho
        return atual

    def _anotar(self, no, lance) -> None:
        no.nags.update(lance.nags)
        extras = []
        if self.opcoes.simbolo_dos_nags:
            extras = [_simbolo_do_nag(c) for c in sorted(lance.nags) if c > 139]
        no.comment = _juntar(*extras, lance.comentario)

    # ------------------------------------------------------------------ a parcial
    def _linha_ate_a_parada(self, jogo, board, partida: PartidaDoLivro):
        """A linha principal até onde a partida parou (o `ultimo_lance_jogado`), sem as variantes;
        devolve o último nó e o lance antes da parada, como o livro o numera."""
        caminho = partida.ultimo_lance_jogado if partida.parada is not None else None
        lances = partida.principal.lances
        n = len(lances)
        if caminho is not None:
            n = 0
            while n < len(lances) and n < len(caminho) and lances[n].san == caminho[n]:
                n += 1
        ultimo = self._linha(jogo, board, partida.principal, com_variantes=False, ate=n)
        anterior = None
        if ultimo is not jogo and partida.comentario_da_parada is not None and n == len(caminho or ()):
            ultimo.comment = comentario_pgn(partida.comentario_da_parada)
        if ultimo is not jogo:
            antes = ultimo.parent.board()
            anterior = f"{antes.fullmove_number}{'.' if antes.turn else '...'}{ultimo.san()}"
        return ultimo, anterior

    def _aviso_da_parada(self, partida: PartidaDoLivro, anterior) -> str:
        """O comentário fixo da parcial (M-41): onde e por quê a partida para."""
        depois = f" depois de {anterior}" if anterior else ""
        lido = ""
        if partida.parada is not None and partida.parada.fim > partida.parada.inicio:
            texto = getattr(self.itens[partida.parada.item], "texto", "") or ""
            lido = texto[partida.parada.inicio:partida.parada.fim].strip()
        ilegal = partida.parada is not None and (partida.parada.item, partida.parada.inicio) in self.ilegais
        quebra = f"«{lido}» não é legal{depois}" if ilegal else f"«{lido}» não segue a partida{depois}"
        motivos = {"dessincronia": quebra if lido else f"o texto não segue a partida{depois}",
                   "lacuna": f"o livro omite lances{depois}",
                   "ruido": f"o texto não se lê como lances{depois}",
                   "parentese_sem_par": f"um parêntese ficou sem par{depois}",
                   "profundidade": f"as variantes passam do limite de profundidade{depois}",
                   "erro_interno": f"o motor falhou neste trecho{depois}",
                   "fora_do_intervalo": "a partida atravessa a borda do trecho pedido"}
        motivo = motivos.get(partida.motivo or "", f"a partida não se completa{depois}")
        return f"PyBoxEditor: a partida para aqui; {motivo}. O texto do livro segue:"

    def _texto_depois_da_parada(self, partida: PartidaDoLivro) -> str:
        """O texto dos itens da partida da parada em diante (o do item da parada, a partir dela)."""
        itens = sorted({a.item for a in partida.ancoras})
        if not itens:
            return ""
        if partida.parada is None:
            return ""
        inicio = partida.parada.item
        partes = []
        for k in range(inicio, max(max(itens), inicio) + 1):
            item = self.itens[k]
            texto = getattr(item, "texto", None)
            if not isinstance(item, (ItemDeTexto, ItemDeTitulo)) or not texto:
                continue
            if k == inicio:
                # Do número do lance em diante ("23.Txe5", e não só "Txe5").
                comeco = partida.parada.inicio
                numero = _RE_NUMERO_ANTES.search(texto[:comeco])
                texto = texto[numero.start() if numero else comeco:]
            partes.append(texto)
        return " ".join(partes)

    def _texto_dos_itens(self, partida: PartidaDoLivro) -> str:
        itens = sorted({a.item for a in partida.ancoras})
        return " ".join(t for k in itens if (t := getattr(self.itens[k], "texto", None)))

    # ------------------------------------------------------------------ o exercício
    def _jogo_do_exercicio(self, exercicio: Exercicio, partida: Optional[PartidaDoLivro]):
        import chess
        import chess.pgn

        self.contagens["exercicios"] += 1
        jogo = chess.pgn.Game()
        capitulo = self.capitulo_do_item(exercicio.enunciado.item)
        numero = None
        if exercicio.chave:
            capitulo = exercicio.chave[0] if len(exercicio.chave) > 1 and isinstance(exercicio.chave[0], int) \
                else capitulo
            numero = exercicio.chave[-1] if isinstance(exercicio.chave[-1], int) else None
        sugeridos = self._cabecalhos(jogo, partida, self._round(capitulo, numero))
        enunciado = self._enunciado(exercicio)
        fen = partida.fen_inicial if partida is not None else self._fen_do_exercicio(exercicio)
        if not fen:
            jogo.headers["PyBoxEstado"] = "sem_posicao"
            jogo.comment = _juntar(enunciado, *sugeridos, "PyBoxEditor: o livro não diz quem joga; o exercício "
                                   "sai sem posição.")
            self.contagens["sem_lances"] += 1
            return jogo
        board = chess.Board(fen)
        jogo.setup(board)
        if partida is None or not partida.principal.lances:
            jogo.comment = _juntar(enunciado, *sugeridos, MENSAGEM_SEM_SOLUCAO)
            return jogo
        self.contagens["exercicios_com_solucao"] += 1
        jogo.comment = _juntar(enunciado, partida.comentario_inicial, *sugeridos,
                               self._comeco(partida.principal, board))
        if partida.estado == "parcial":
            self.contagens["parciais"] += 1
            jogo.headers["PyBoxEstado"] = f"parcial: {partida.motivo or '?'}"
            ultimo, anterior = self._linha_ate_a_parada(jogo, board, partida)
            ultimo.comment = _juntar(ultimo.comment, self._aviso_da_parada(partida, anterior),
                                     self._texto_depois_da_parada(partida))
            return jogo
        self._linha(jogo, board, partida.principal, com_variantes=partida.estado == "integra")
        resultado = partida.resultado.valor if partida.resultado is not None else "*"
        jogo.headers["Result"] = RESULTADOS.get(resultado.strip(), "*")
        return jogo

    def _enunciado(self, exercicio: Exercicio) -> str:
        """O rótulo e o enunciado: os itens de texto do rótulo até o diagrama."""
        fim = exercicio.diagrama if exercicio.diagrama is not None and exercicio.diagrama > exercicio.enunciado.item \
            else exercicio.enunciado.item + 1
        partes = [getattr(self.itens[k], "texto", "") or "" for k in range(exercicio.enunciado.item, fim)
                  if isinstance(self.itens[k], (ItemDeTexto, ItemDeTitulo))]
        if exercicio.estipulacao and exercicio.estipulacao not in " ".join(partes):
            partes.append(exercicio.estipulacao)
        return " ".join(p for p in partes if p)

    def _fen_do_exercicio(self, exercicio: Exercicio) -> str:
        """O FEN do diagrama com o lado do exercício; sem lado, nada (nenhuma convenção, M-41)."""
        if exercicio.diagrama is None or exercicio.lado not in ("w", "b"):
            return ""
        fen = getattr(self.itens[exercicio.diagrama], "fen", None) or ""
        campos = fen.split()
        if not campos:
            return ""
        import chess

        board = chess.Board(None)
        try:
            board.set_board_fen(campos[0])
        except ValueError:
            return ""
        board.turn = exercicio.lado == "w"
        if len(campos) >= 6 and campos[5].isdigit():
            board.fullmove_number = int(campos[5])
        return board.fen()


def _primeiro_item(partida: PartidaDoLivro) -> int:
    itens = [a.item for a in partida.ancoras] or [lance.ancora.item for lance in partida.principal.lances[:1]]
    return min(itens) if itens else 0


def _casas(fen: Optional[str]) -> str:
    return str(fen or "").split(" ")[0]


__all__ = ["pgn_do_livro", "OpcoesDoPgn", "PgnDoLivro", "comentario_pgn", "para_latin1", "SETE_TAGS",
           "RESULTADOS", "MENSAGEM_SEM_SOLUCAO"]
