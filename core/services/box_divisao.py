"""
A divisão do que a segmentação colou: a prova das letras pelo desenho do box (F69) e a do
reparo, os glifos e as linhas coladas divididos pelo perfil, e o núcleo e as bandas isoladas
de cada faixa.

Saiu de `core/services/box_service.py` na PD-35, como mixin que `BoxService` herda: os métodos
continuam estáticos, com os mesmos nomes, e chamam uns aos outros por `BoxService.x(...)`, como
antes. É o que faz o `monkeypatch` na classe (nos testes daqui e nos do AbbyChessCraft) valer
para quem chama. O nome `BoxService` chega a este módulo pelo `box_service`, logo depois de a
classe ser montada; o `TYPE_CHECKING` abaixo existe só para o leitor e o ruff.
"""

import itertools
from typing import TYPE_CHECKING, List, Optional, Tuple

import numpy as np

from core import negativo, traco
from core.box_model import BoxEntry
from core.linha_de_base import LinhasDeBase, partir_entre_linhas

if TYPE_CHECKING:
    from core.services.box_service import BoxService

#: As peças da notação figurina, e o que pode vir colado depois de uma delas num lance.
FIGURINAS = frozenset("♔♕♖♗♘♙♚♛♜♝♞♟")
DEPOIS_DA_FIGURINA = frozenset("abcdefghx12345678")


class _DivisaoMixin:
    """Os métodos de `BoxService` deste módulo (a classe os herda)."""

    @staticmethod
    def provar_letras(imagem_cinza: np.ndarray, box: BoxEntry, letras: str,
                      probabilidade, pedacos: Optional[dict] = None) -> float:
        """
        Quanto o desenho deste box sustenta **estas** letras, de 0 a 1 (F69).

        É a pergunta invertida do árbitro. O `_cortes_endossados` pergunta "vale
        a pena cortar aqui?" e deixa o modelo escolher o que leu; aqui o
        dicionário já disse o que deveria estar escrito, e o que falta é saber
        se o papel concorda. `probabilidade(recorte, char) -> float` é quem
        responde, injetado como o `arbitro` é — este módulo não conhece o modelo.

        **A nota é a do pedaço mais fraco**, e não a média, pela mesma razão que
        o `_cortes_endossados` usa a menor: `dynamic` só está ali se o `y` e o
        `n` estiverem os dois, e uma média deixaria um `y` convincente pagar por
        um `n` que não existe.

        **O corte é o melhor entre os que se experimenta**, porque a partição
        certa não se conhece: parte-se da repartição igual e varre-se em volta
        (`DESLOCAMENTO_DE_PROVA`). Uma letra só dispensa corte, e é o caso do
        box largo que escondia uma ligadura inteira.

        **A varredura repete pedaço, e o pedaço é que custa.** Com três letras
        são 25 partições e 75 perguntas, mas só 35 pedaços distintos: a primeira
        letra tem 5 recortes possíveis, e cada um deles reaparece nas 5
        partições que só diferem da segunda junta em diante. Guardar a resposta
        por `(início, fim, letra)` não muda nota nenhuma — o modelo é
        determinístico — e é o que faz a fase caber em minutos.

        **`pedacos` estende essa memória à página** (F119): é o dicionário que
        `prova_de_reparo` passa a todas as chamadas, um por box. Os candidatos
        de uma palavra caem sobre os mesmos boxes e perguntam as mesmas letras
        aos mesmos recortes — o alfabeto é pequeno e os cortes são cinco por
        junta —, e com a memória só desta chamada cada candidato repagava o
        modelo. Sem ele, a memória é desta chamada, como sempre foi.
        """
        largura = box.x2 - box.x1
        if not letras or largura <= 0:
            return 0.0

        def recorte_de(ini, fim):
            pedaco = imagem_cinza[box.y1:box.y2, box.x1 + ini:box.x1 + fim]
            if pedaco.size and getattr(box, "negativo", False):
                return negativo.positivar(pedaco)
            return pedaco

        visto = ({} if pedacos is None else pedacos.setdefault(
            (box.x1, box.y1, box.x2, box.y2, bool(getattr(box, "negativo", False))),
            {}))

        def pontuar(ini, fim, c):
            chave = (ini, fim, c)
            if chave not in visto:
                pedaco = recorte_de(ini, fim)
                visto[chave] = (0.0 if pedaco.size == 0
                                else float(probabilidade(pedaco, c)))
            return visto[chave]

        def nota(limites):
            menor = 1.0
            for (ini, fim), c in zip(zip(limites, limites[1:]), letras):
                menor = min(menor, pontuar(ini, fim, c))
                if menor == 0.0:
                    return 0.0
            return menor

        if len(letras) == 1:
            return nota([0, largura])

        # Cada junta desliza em volta da repartição igual, independente das
        # outras: com três letras, a primeira pode estar larga e a segunda
        # estreita, e uma varredura única não alcançaria as duas.
        letra = largura / len(letras)
        passos = []
        d = -BoxService.DESLOCAMENTO_DE_PROVA
        while d <= BoxService.DESLOCAMENTO_DE_PROVA + 1e-9:
            passos.append(d)
            d += BoxService.PASSO_DE_PROVA

        # **Por programação dinâmica, e não pelas `5^(n-1)` partições** (PD-02,
        # registrado na F119). O corte da junta `j` depende só do corte da
        # junta anterior — a repartição igual, o deslocamento, e o "cada pedaço
        # com alguma coisa dentro" que o empurra para depois dele —, e a nota é
        # a do pedaço mais fraco: é um caminho de gargalo, em que o melhor até
        # um corte basta para continuar dele. `estados` guarda, por posição do
        # último corte, a melhor nota até ali. A nota é **a mesma** da
        # enumeração, até o último bit — `min` e `max` não arredondam —, e um
        # teste compara as duas; a enumeração do `Matewith` (oito letras,
        # 78.125 partições) custava 1,7 s de Python por candidato.
        estados = {0: 1.0}
        for j in range(1, len(letras)):
            c = letras[j - 1]
            proximos = {}
            for ini, ate_aqui in estados.items():
                for desloc in passos:
                    corte = int(round(letra * (j + desloc)))
                    # Cada pedaço precisa sobrar com alguma coisa dentro.
                    fim = min(largura - 1, max(ini + 1, corte))
                    valor = min(ate_aqui, pontuar(ini, fim, c))
                    if valor > proximos.get(fim, -1.0):
                        proximos[fim] = valor
            # Um caminho que já zerou não sobe mais: é o `return 0.0` do `nota`.
            estados = {fim: v for fim, v in proximos.items() if v > 0.0}
            if not estados:
                return 0.0
        return max(min(v, pontuar(ini, largura, letras[-1]))
                   for ini, v in estados.items())

    @staticmethod
    def prova_de_reparo(imagem_cinza: np.ndarray, boxes: List[BoxEntry],
                        probabilidade):
        """
        O `provar` que o `lexico.reparar` consome (F69), pronto para injetar.

        O léxico raciocina em índices de box e em letras; a prova mora na
        imagem. Esta função é a única costura entre os dois, e existe para que
        `core.lexico` continue sem saber o que é um pixel — como
        `generate_boxes_opencv` não sabe o que é um modelo, e recebe o
        `arbitro`.

        A assinatura devolvida é `(caixas, letras) -> nota`, onde `caixas` são
        índices em `boxes`, na ordem em que a palavra os atravessa.

        **Um trecho mascarado pode cair sobre mais de um box**, quando duas
        colagens se encostam, e aí não se sabe quantas letras couberam em cada
        um: reparte-se o pedaço do candidato entre eles de todos os modos com
        pelo menos uma letra por box, e vale o melhor. A nota da repartição é a
        do box mais fraco, pelo mesmo motivo que a de `provar_letras` é a da
        letra mais fraca — a palavra só está ali se **todos** os pedaços
        estiverem.

        **Menos letras que boxes é impossível**, e sai 0,0: cada caractere
        mascarado veio de um box largo, então o candidato traz pelo menos uma
        letra por box. Chegar aqui seria máscara e boxes discordando, e a
        resposta segura é não autorizar a troca.

        A memória é o que torna a fase pagável: os candidatos de uma mesma
        palavra caem todos sobre os mesmos boxes, e muitos repetem as letras do
        trecho (`dynamic` e `dynamics` perguntam o mesmo `yn`). Sem ela cada
        candidato repagaria a varredura inteira de `provar_letras`.

        **E são três memórias** (F119), da maior para a menor: a do trecho
        inteiro (`memoria`), a das letras que cabem num box (`por_box`) e a do
        recorte (`pedacos`), que `provar_letras` consulta antes de perguntar ao
        modelo. A primeira só acerta quando o candidato repete o trecho inteiro;
        as outras duas acertam sempre que ele repete o pedaço de um box ou uma
        letra num recorte já visto — que é quase sempre. No `Matewith` do
        sumário do Rabinovich são 22.852 candidatos sobre os mesmos sete boxes.
        """
        memoria = {}
        por_box = {}
        pedacos = {}

        def provar_box(i, letras):
            chave = (i, letras)
            if chave not in por_box:
                por_box[chave] = BoxService.provar_letras(
                    imagem_cinza, boxes[i], letras, probabilidade, pedacos)
            return por_box[chave]

        def provar(caixas, letras: str) -> float:
            caixas = tuple(caixas)
            if not letras or not caixas or len(letras) < len(caixas):
                return 0.0
            chave = (caixas, letras)
            if chave in memoria:
                return memoria[chave]

            if len(caixas) == 1:
                nota = provar_box(caixas[0], letras)
            else:
                nota = 0.0
                for cortes in itertools.combinations(range(1, len(letras)),
                                                     len(caixas) - 1):
                    limites = (0,) + cortes + (len(letras),)
                    menor = 1.0
                    for (ini, fim), i in zip(zip(limites, limites[1:]), caixas):
                        menor = min(menor, provar_box(i, letras[ini:fim]))
                        if menor == 0.0:
                            break
                    nota = max(nota, menor)
                    if nota == 1.0:
                        break

            memoria[chave] = nota
            return nota

        return provar

    @staticmethod
    def dividir_glifos_colados(boxes: List[BoxEntry], imagem_bin: np.ndarray,
                               fator_largo: float = 1.6,
                               razao_vale: float = 0.30,
                               arbitro=None, imagem_cinza: np.ndarray = None,
                               margem: float = None) -> List[BoxEntry]:
        """
        Separa boxes que contêm mais de um glifo encostado.

        Em notação figurina o espaçamento é apertado e os contornos se tocam:
        `findContours` com RETR_EXTERNAL devolve "♞e5" como um box só, que o
        classificador então lê como um caractere errado. Era a origem de todos
        os erros de figurina observados na página real.

        **O critério é a largura do vale, não a profundidade.** Medido (largura
        mediana de caractere = 19 px), contando colunas cuja tinta fica abaixo
        de 30% do pico:

            ♞e5  (3 glifos)  vale de 10 colunas, fundo a  8% do pico
            ♞a6  (3 glifos)  vale de 10 colunas, fundo a 10% do pico
            W    (1 glifo)   vale de  2 colunas, fundo a 25% do pico
            ♛    (1 glifo)   vale de  0 colunas, fundo a 41% do pico

        Cortar por profundidade partiria a coroa da dama, que tem vales
        internos fundos entre as pontas.

        **A escala é local à linha** (ver `_largura_de_referencia`). Com a
        mediana da página, uma página que mistura tamanhos de fonte transforma
        os glifos da linha maior em candidatos a corte.

        **Sozinho, o perfil de tinta não separa as duas populações, e isso está
        medido.** Nas páginas de notação *figurina* ele paga: as figurinas
        coladas têm vale largo e os vizinhos não. Onde a figurina aparece
        isolada entre texto normal, largura e profundidade do vale ficam
        indistinguíveis — na página 0108, vale de colagem com largura mediana de
        7 colunas e fundo a 13% do pico, contra 7 colunas e 10% para vales
        *internos* de glifo inteiro. Nas 9 páginas rotuladas o perfil propõe 73
        cortes bons contra 182 falsos: **precisão de 28,6%**.

        **`arbitro` é o que inverte esse sinal (F1.5b).** É o classificador,
        `(recorte_cinza) -> (char, confiança)`. A ideia: um `N` em negrito
        partido ao meio vira dois fragmentos sem sentido e o modelo os pontua
        baixo; um `♞e5` inteiro não é caractere nenhum, e as partes pontuam mais
        que o todo. Medido nos mesmos 255 candidatos:

            grupo (pelo rótulo)   inteiro   menor parte   partes > inteiro
            colagem   (n=73)       0,604       0,857           57,5%
            glifo inteiro (n=182)  1,000       0,481            6,6%

        E, variando a margem exigida:

            margem   colagens cortadas   glifos partidos   precisão do corte
            (sem árbitro)   73/73            182/182          28,6%
             0,00           42/73             12/182          77,8%
             0,10           33/73              6/182          84,6%
             0,30           23/73              2/182          92,0%

        **A margem é 0,30, e quem decidiu foi o F1 da página, não a precisão do
        corte.** As duas medidas discordariam: mais cortes bons (margem 0,0)
        parecia melhor pela contagem, mas o que chega ao texto diz outra coisa.
        Nas 9 páginas rotuladas, com o classificador lendo o resultado:

            modo         recall   precisão    F1
            desligado    94,1%     93,0%    93,5
            sem árbitro  94,0%     88,5%    91,2
            margem 0,00  94,7%     92,7%    93,7
            margem 0,30  94,5%     93,0%   *93,8*
            margem 0,50  94,3%     93,0%    93,6
            margem 1,00  94,1%     93,0%    93,5

        **O pico no meio é o que prova que o árbitro faz algo.** Se ele fosse
        só uma maneira lenta de cortar menos, o F1 subiria monotonicamente até
        o valor de "desligado" — e com margem 1,00 ele de fato converge para
        93,5, que é o desligado. O máximo em 0,30 é ganho de verdade.

        **O tamanho do ganho, dito sem enfeite: +0,3 de F1 sobre não separar.**
        O que mudou de fato foi o sinal — antes, manter o separador ligado
        custava 2,3 pontos. Continua sendo o caso que a segmentação por
        projeção é fraca para este material; o árbitro a torna inofensiva e
        levemente positiva, não a conserta.

        **O box que fica sem corte tem uma segunda tentativa** (`_corte_entre_letras`): se a
        rede lê mal o inteiro, o corte é provado nas colunas de menos tinta.

        **Sem `arbitro` o comportamento é o antigo**, cortes falsos e tudo. O
        parâmetro é opcional porque `BoxService` não conhece o modelo, e quem
        chama é que sabe se há um carregado — mas por isso mesmo o padrão de
        `generate_boxes_opencv` é `separar_colados="auto"`, que não separa sem
        árbitro. A configuração reprovada não fica armada por omissão.
        """
        if not boxes or imagem_bin is None:
            return boxes
        if arbitro is not None and imagem_cinza is None:
            raise ValueError("o árbitro precisa da imagem em tom de cinza: "
                             "o modelo foi treinado nela, não no binarizado")
        margem = BoxService.MARGEM_ARBITRO if margem is None else margem

        referencia = BoxService._largura_de_referencia(boxes)
        boxes, soltos = BoxService._separar_tracos(boxes, imagem_bin, imagem_cinza, arbitro,
                                                   referencia)

        saida = []
        for b in boxes:
            if id(b) in soltos:
                saida.append(b)
                continue
            # Box girado não se corta aqui: o corte é por coluna de tinta, e
            # num glifo deitado a coluna atravessa o caractere no eixo errado
            # — cortaria um 'M' girado ao meio por parecer largo demais (F8.1).
            if getattr(b, "angulo", 0):
                saida.append(b)
                continue

            mediana = referencia[id(b)]
            cortes = []
            if (b.x2 - b.x1) > mediana * fator_largo:
                cortes = BoxService._cortes_do_perfil(
                    imagem_bin[b.y1:b.y2, b.x1:b.x2], razao_vale,
                    max(3, int(mediana * 0.25)), max(3, int(mediana * 0.40)))
                if cortes and arbitro is not None:
                    cortes = BoxService._cortes_endossados(
                        imagem_cinza, b, cortes, arbitro, margem)

            if (not cortes and arbitro is not None
                    and (b.x2 - b.x1) > mediana * BoxService.LARGURA_DO_PAR):
                cortes = BoxService._corte_entre_letras(
                    imagem_cinza, imagem_bin, b, arbitro, mediana)

            if not cortes:
                saida.append(b)
                continue

            limites = [0] + cortes + [b.x2 - b.x1]
            for ini, fim in zip(limites, limites[1:]):
                saida.append(BoxEntry(b.char, b.x1 + ini, b.y1, b.x1 + fim,
                                      b.y2, negativo=b.negativo))

        return saida

    @staticmethod
    def _separar_tracos(boxes: List[BoxEntry], imagem_bin: np.ndarray, imagem_cinza: np.ndarray,
                        arbitro, referencia: dict) -> Tuple[List[BoxEntry], set]:
        """`(boxes, ids dos traços)`: o traço da notação longa sai do box em que está colado.

        Vem antes do corte por perfil, que só conhece o centro do vale e partia o traço ao meio
        (`core.traco`). O que sobra dos dois lados segue para ele com a régua do box de origem:
        `f7–` ainda são dois glifos. Sem árbitro nada muda, como no resto do separador.
        """
        if arbitro is None:
            return boxes, set()
        saida, tracos = [], set()
        for b in boxes:
            mediana = referencia[id(b)]
            pecas = []
            letra = min(mediana, traco.LETRA_MAXIMA * (b.y2 - b.y1))
            if (not getattr(b, "angulo", 0) and b.x2 - b.x1 > letra * BoxService.LARGURA_DO_PAR):
                pecas = traco.partes(b, imagem_bin, mediana, lambda b=b: float(arbitro(
                    BoxService._recorte_do_arbitro(imagem_cinza, b, 0, b.x2 - b.x1))[1]))
            if not pecas:
                saida.append(b)
                continue
            for peca, e_traco in pecas:
                referencia[id(peca)] = mediana
                saida.append(peca)
                if e_traco:
                    tracos.add(id(peca))
        return saida, tracos

    #: A segunda tentativa do corte (29/12/2026): o par de letras que o perfil não separa.
    #:
    #: **Medido no Aagaard** (*A Matter of Endgame Technique*, 72 páginas, 116 pares colados
    #: que saíam sem leitura ou como outra letra: "es", "ca", "km", "al", "yw"). 34 não passavam
    #: de `fator_largo`, 18 não tinham vale e em 64 o árbitro recusava os cortes do perfil. Nas
    #: colunas de menos tinta, as partes leem de 0,95 a 1,00.
    #:
    #: Nas páginas rotuladas são 29 cortes novos: 27 dão as letras impressas ("rr" do Darcy
    #: Lima, que saía "f7", "gy", "ik", "te"), nenhum parte letra boa e 2 caem onde não há
    #: rótulo. `medir_corte_falso.py` acusa 6 deles como falsos porque o rótulo do par é uma
    #: caixa só ("kn", "am") ou guarda só a primeira letra ("t" no "th" de "with"). Em 32
    #: páginas relidas do Aagaard, 24 palavras melhoram e 2 pioram.
    #:
    #: O box só é provado acima desta largura, em larguras de referência: o "o" gordo fica em
    #: 1,18, e o par mais estreito que se recuperou em 1,22.
    LARGURA_DO_PAR = 1.2
    #: ... se a rede lê o inteiro abaixo disto: o "m" bem lido não é provado como "r" e "n".
    PAR_MAL_LIDO = 0.90
    #: ... e o corte vale se as duas partes são **letras** lidas ao menos assim. Letras, porque
    #: o "o" partido ao meio lê "(" e ")" com 1,00, e o "k" com sujeira, "k" e ":".
    LETRA_DO_PAR = 0.95
    #: Quantas colunas de menos tinta se provam em cada box (duas leituras cada uma).
    COLUNAS_PROVADAS = 8

    @staticmethod
    def _corte_entre_letras(imagem_cinza: np.ndarray, imagem_bin: np.ndarray, box: BoxEntry,
                            arbitro, mediana: float) -> List[int]:
        """O corte que separa o box mal lido em duas letras bem lidas, ou lista vazia."""
        inteiro = BoxService._recorte_do_arbitro(imagem_cinza, box, 0, box.x2 - box.x1)
        if inteiro.size == 0 or float(arbitro(inteiro)[1]) >= BoxService.PAR_MAL_LIDO:
            return []

        melhor, corte = 0.0, []
        for x in BoxService._colunas_de_menos_tinta(
                imagem_bin[box.y1:box.y2, box.x1:box.x2], max(3, int(mediana * 0.25))):
            nota, letras = 1.0, []
            for ini, fim in ((0, x), (x, box.x2 - box.x1)):
                char, confianca = arbitro(
                    BoxService._recorte_do_arbitro(imagem_cinza, box, ini, fim))
                nota = min(nota, float(confianca) if char and (
                    char.isalpha() or BoxService._par_de_lance(letras, char)) else 0.0)
                if nota < BoxService.LETRA_DO_PAR:
                    break
                letras.append(char)
            if letras and letras[0] in FIGURINAS and not BoxService._par_de_lance(
                    letras[:1], letras[-1] if len(letras) == 2 else ""):
                continue
            # A lasca da própria figurina lê "1": a casa tem largura de letra.
            if letras and letras[0] in FIGURINAS and box.x2 - box.x1 - x < mediana * 0.5:
                continue
            # Maiúscula depois de minúscula não é par de palavra nenhuma: é o "w" itálico do
            # Chess Evolution 1, que se partia em "z" (0,98) e "U" (0,99).
            if len(letras) == 2 and letras[0].islower() and letras[1][0].isupper():
                continue
            if nota >= BoxService.LETRA_DO_PAR and nota > melhor:
                melhor, corte = nota, [x]
        return corte

    @staticmethod
    def _par_de_lance(antes: List[str], char: str) -> bool:
        """`char` serve de parte num par de figurina com o que a segue no lance: a figurina em
        primeiro, e depois dela a casa ou o `x` (♕b, ♘x, ♖1). No Suba (*The Hedgehog*) a base
        da dama encosta no `b` e no `h`, e o par saía sem leitura."""
        if not antes:
            return char in FIGURINAS
        return antes[0] in FIGURINAS and char in DEPOIS_DA_FIGURINA

    @staticmethod
    def _colunas_de_menos_tinta(recorte_bin: np.ndarray, borda: int) -> List[int]:
        """Os mínimos locais do perfil de tinta, a `borda` colunas das pontas, do mais fundo
        ao mais raso."""
        perfil = (recorte_bin > 0).sum(axis=0)
        minimos = [x for x in range(borda, len(perfil) - borda + 1)
                   if perfil[x] <= perfil[max(0, x - 2):x + 3].min()]
        return sorted(minimos, key=lambda x: perfil[x])[:BoxService.COLUNAS_PROVADAS]

    #: A folga, em pixels, entre dois vizinhos da linha para a junção os provar: o braço solto
    #: do "v" do Xadrez Básico encosta no resto da letra (vão 0); o par de aspas fica a 1 ou 2.
    VAO_DE_FRAGMENTO = 2
    #: Um dos dois precisa ter menos que esta fração da área mediana dos boxes da linha: é o
    #: que separa o fragmento de duas letras inteiras encostadas.
    AREA_DE_FRAGMENTO = 0.5
    #: A pior das duas leituras tem de ficar abaixo disto. Duas peças que a rede lê bem são
    #: dois caracteres, e juntar um "r" e um "n" que leem 0,95 num "m" é o erro clássico.
    FRAGMENTO_FRACO = 0.90
    #: A união precisa ler ao menos isto, além de vencer a pior das partes.
    UNIAO_MINIMA = 0.80
    #: A peça menor começa na altura da maior: o topo dela fica a até esta fração da altura
    #: da maior, para cima ou para baixo. O pedaço de letra partida está no corpo da letra
    #: (o braço do "v", as aspas lado a lado); a pontuação encostada não. A vírgula e o ponto
    #: ficam embaixo, o hífen no meio, o apóstrofo acima.
    #:
    #: **Medido nas junções de 21/12/2026.** No Aagaard (*A Matter of Endgame Technique*,
    #: p. 1 a 10) eram 19, e esta regra recusa 17: 16 eram pontuação grudada na letra
    #: ("all-time" saía "alLtime", "it," saía "ib", "don't" saía "dont") e uma, o "is" de
    #: "bishop", duas letras inteiras. O topo da peça menor fica de 0,36 a 0,74 da altura da
    #: maior para baixo, ou de 0,48 a 0,72 para cima. As duas que ficam são as aspas e o "se"
    #: de "beset" lido "e", que esta regra não pega. No Xadrez Básico (15 páginas), das 100
    #: junções, as 94 do "v" partido, do "A" e do "M" partidos e das aspas ficam de -0,14 a
    #: 0,08; as 6 recusadas são o ponto, a vírgula, o travessão e a aspa grudados na letra, e o
    #: "al" de "valor".
    TOPO_DO_FRAGMENTO = 0.25

    @staticmethod
    def _no_corpo_da_letra(a: BoxEntry, c: BoxEntry) -> bool:
        """A peça menor dos dois começa na altura da maior (`TOPO_DO_FRAGMENTO`)."""
        menor, maior = sorted((a, c), key=lambda b: (b.x2 - b.x1) * (b.y2 - b.y1))
        altura = max(1, maior.y2 - maior.y1)
        return abs(menor.y1 - maior.y1) <= BoxService.TOPO_DO_FRAGMENTO * altura

    @staticmethod
    def juntar_fragmentos(boxes: List[BoxEntry], imagem_cinza: np.ndarray, arbitro,
                          margem: float = None, fator_largo: float = 1.6
                          ) -> List[BoxEntry]:
        """
        Junta o glifo que a digitalização partiu em pedaços lado a lado.

        É a pergunta do `dividir_glifos_colados` ao contrário: lá, as partes
        fazem mais sentido que o todo? Aqui, o todo faz mais sentido que as
        partes? No Xadrez Básico (17/12/2026), escaneado em 1 bit, o traço fino
        do braço direito do "v" some **na própria imagem de 600 dpi**, e a letra
        chega em duas manchas: "livre" saía "li'□re", "vantagem" saía
        "'□antagem". Os pedaços não se tocam, então o merge vertical, que junta
        o pingo do "i" pela sobreposição em x, não os vê.

        Só prova o par que tem cara de fragmento, para não perguntar ao
        classificador por toda letra encostada: vizinhos na linha, a até
        `VAO_DE_FRAGMENTO` px, um deles pequeno (`AREA_DE_FRAGMENTO`) e começando
        na altura do outro (`TOPO_DO_FRAGMENTO`, que deixa de fora a pontuação
        encostada), e um deles lido fraco (`FRAGMENTO_FRACO`). Junta se a união lê ao menos
        `UNIAO_MINIMA`, vence a pior das partes pela margem do árbitro e não
        fica larga a ponto de o separador de colados a querer cortar de novo.
        Encadeia: o "v" que juntou pode juntar com o pedaço seguinte.
        """
        if not boxes or arbitro is None or imagem_cinza is None:
            return boxes
        margem = BoxService.MARGEM_ARBITRO if margem is None else margem
        referencia = BoxService._largura_de_referencia(boxes)
        notas = {}

        def ler(b):
            chave = (b.x1, b.y1, b.x2, b.y2, bool(getattr(b, "negativo", False)))
            if chave not in notas:
                pedaco = imagem_cinza[b.y1:b.y2, b.x1:b.x2]
                if pedaco.size and getattr(b, "negativo", False):
                    pedaco = negativo.positivar(pedaco)
                char, valor = arbitro(pedaco) if pedaco.size else ("", 0.0)
                notas[chave] = (char, float(valor) if char else 0.0)
            return notas[chave]

        def juntos(a, c, area_mediana, largura_maxima):
            if getattr(a, "angulo", 0) or getattr(c, "angulo", 0):
                return None
            if bool(getattr(a, "negativo", False)) != bool(getattr(c, "negativo", False)):
                return None
            if abs(c.x1 - a.x2) > BoxService.VAO_DE_FRAGMENTO:
                return None
            menor_area = min((a.x2 - a.x1) * (a.y2 - a.y1), (c.x2 - c.x1) * (c.y2 - c.y1))
            if menor_area >= BoxService.AREA_DE_FRAGMENTO * area_mediana:
                return None
            if not BoxService._no_corpo_da_letra(a, c):
                return None
            uniao = BoxEntry("", min(a.x1, c.x1), min(a.y1, c.y1), max(a.x2, c.x2),
                             max(a.y2, c.y2), negativo=a.negativo)
            if uniao.x2 - uniao.x1 > largura_maxima:
                return None
            pior = min(ler(a)[1], ler(c)[1])
            if pior >= BoxService.FRAGMENTO_FRACO:
                return None
            char, valor = ler(uniao)
            if not char or valor < BoxService.UNIAO_MINIMA or valor <= pior + margem:
                return None
            return uniao

        saida = []
        for linha in BoxService._linhas(boxes):
            linha = sorted(linha, key=lambda b: (b.x1, b.y1))
            areas = sorted((b.x2 - b.x1) * (b.y2 - b.y1) for b in linha)
            area_mediana = areas[len(areas) // 2]
            atual = linha[0]
            for prox in linha[1:]:
                largura_maxima = referencia[id(prox)] * fator_largo
                uniao = juntos(atual, prox, area_mediana, largura_maxima)
                if uniao is None:
                    saida.append(atual)
                    atual = prox
                else:
                    atual = uniao
            saida.append(atual)
        return saida

    #: Altura, em escalas de texto, acima da qual um box não é um caractere e
    #: sim duas linhas grudadas. Medido nas 10 páginas rotuladas: 109 boxes
    #: passam de 1,6 escalas, e o corte por vale de linha acha **todos** os 71
    #: que cobrem rótulos de duas linhas — nenhum escapa.
    ALTURA_DUAS_LINHAS = 1.6

    #: Teto: acima disto é bloco (diagrama, painel, moldura) e não é assunto
    #: deste corte. `descartar_blocos_nao_texto` usa 4,0 para o mesmo fim.
    ALTURA_MAXIMA_DE_CORTE = 6.0

    #: Pedaço menor que isto, em escalas, não vira box: é a **lasca** que sobra
    #: da linha vizinha, e é ela que decide se a fase paga. Medido nas 10
    #: páginas rotuladas, com o resto do pipeline igual:
    #:
    #:     lasca vira box       recall 94,96  precisão 92,96   F1 93,95   (pior)
    #:     descarta abaixo 0,8  recall 94,84  precisão 93,93   F1 94,38
    #:     descarta abaixo 0,9  recall 94,81  precisão 94,13   F1 94,47
    #:     descarta abaixo 1,0  recall 94,80  precisão 94,17   F1 94,48
    #:     descarta abaixo 1,2  recall 94,74  precisão 94,24   F1 94,49
    #:     sem cortar (antes)   recall 94,50  precisão 93,66   F1 94,08
    #:
    #: Emitir a lasca **piora** o F1: cada caractere recuperado custa 2,2 boxes
    #: espúrios. O valor é 1,0 por ficar no meio do platô 0,9–1,2 e por ser o que
    #: dá para dizer em voz alta: pedaço mais curto que um caractere não é
    #: caractere.
    PECA_MINIMA_DE_LINHA = 1.0

    #: O box de duas linhas também passa da **letra alta da página** (h, d, l,
    #: T, f), e não só de 1,6 escalas: acima de `ACIMA_DA_LETRA_ALTA` vezes
    #: ela, e nunca abaixo do piso de antes.
    #:
    #: **A escala é a altura do x, e a letra alta não é 1,6 dela em toda
    #: fonte.** No *A Matter of Endgame Technique* do Aagaard (p. 10) a escala
    #: dá 19 px e as ascendentes medem 31 a 35 — 1,63 a 1,84 escalas. O `h`
    #: passava do piso, a haste dele é um vale no perfil (uma haste de tinta
    #: contra a linha inteira do x), e o topo, mais curto que um caractere, ia
    #: fora como lasca. Na página eram 240 boxes aparados: o `Th` virava `m`,
    #: o `fi` virava `h` ou nada, o `f` virava `r`, o `i` sem pingo `1`, o `y`
    #: sem rabo `v`. A rede lê o inteiro certo (1,00); o toco não.
    #:
    #: E não é do livro, é da página: a escala é a mediana ponderada pela
    #: tinta (`preprocess.escala_de_texto`), e na pg100 rotulada do mesmo livro
    #: ela sobe o bastante para o piso passar das ascendentes. Por isso a letra
    #: alta é medida na página, e não fixada.
    #:
    #: Medido, com a rede lendo cada box contra o gabarito:
    #:
    #:     18 páginas rotuladas     certos 13.506 → 13.508, aparados 74 → 72,
    #:                              casados, espúrios e perdidos iguais
    #:     Aagaard p. 10, 11, 12    ~700 boxes voltam inteiros; m→Th 28, h→fi 16,
    #:                              r→f 12, 1→i 5, tr→fr 4, v→y 2 e outros, nenhuma
    #:                              leitura certa ficou errada
    #:     Aagaard p. 13, 20, 30,   nada muda
    #:     50 e 100
    #:
    #: 1,1, 1,2 e 1,3 dão o mesmo nas páginas rotuladas; 1,2 fica no meio, com
    #: folga para o `j` e o parêntese, que passam da ascendente.
    ACIMA_DA_LETRA_ALTA = 1.2

    #: A faixa, em escalas, em que um box conta como letra alta: acima do x
    #: com folga (o `o` com overshoot não entra) e abaixo de duas linhas.
    FAIXA_DA_LETRA_ALTA = (1.25, 2.2)

    #: Com menos letras altas que isto, a medida não vale e fica o piso de antes.
    MINIMO_DE_LETRAS_ALTAS = 10

    #: O box de duas linhas grudadas é bem mais alto que **as letras da linha dele**: acima
    #: de `ACIMA_DA_LINHA` vezes a mediana das alturas dos boxes em volta (`altura_da_linha`).
    #: A escala e a letra alta são da página, e o título não é do tamanho da página.
    #:
    #: **Medido em 21/12/2026: o corte partia letra de título, e não duas linhas.** Nas 13
    #: páginas rotuladas o corte age em 6 boxes. Os dois que eram duas linhas de verdade
    #: medem 3,74 e 11,5 vezes a linha. Os outros quatro, de 1,39 a 1,67, são o "h", o "d" e
    #: o "h" de "handle the" e o rei de "10...Kh8", no negrito do Grandmaster versus Amateur.
    #: No Aagaard (*A Matter of Endgame Technique*), de 0,88 a 2,0: o "a", o "v" e o "e" do
    #: título "You don't have to read everything!" (p. 9; o "a" saía em dois pedaços sem
    #: leitura), o "TT" de "A MATTER OF" (p. 2), o "l" e o "h" de "deal with" (p. 10) e o
    #: "j" de "justification", com o pingo e a perna.
    #:
    #: Duas linhas grudadas medem ao menos o passo entre as linhas mais a altura do x, que
    #: é perto de 3 vezes a letra da linha. 2,5 fica entre o "j" (2,0) e o 3,74.
    ACIMA_DA_LINHA = 2.5
    #: Os boxes da linha em volta: com o centro na faixa de altura do box, a até este
    #: tanto de escalas do centro dele na horizontal.
    ALCANCE_DA_LINHA = 12
    #: Com menos vizinhos que isto a linha não se mede, e vale a regra de antes.
    MINIMO_DE_VIZINHOS_DA_LINHA = 3

    @staticmethod
    def altura_da_linha(box: BoxEntry, boxes: List[BoxEntry], escala: float
                        ) -> Optional[float]:
        """A mediana das alturas dos boxes da linha em volta de `box` (`ALCANCE_DA_LINHA`),
        ou `None` com menos de `MINIMO_DE_VIZINHOS_DA_LINHA` deles."""
        meio = (box.x1 + box.x2) / 2
        alcance = BoxService.ALCANCE_DA_LINHA * escala
        alturas = [o.y2 - o.y1 for o in boxes
                   if o is not box and not getattr(o, "angulo", 0)
                   and box.y1 <= (o.y1 + o.y2) / 2 <= box.y2
                   and abs((o.x1 + o.x2) / 2 - meio) <= alcance]
        if len(alturas) < BoxService.MINIMO_DE_VIZINHOS_DA_LINHA:
            return None
        return float(np.median(alturas))

    @staticmethod
    def da_altura_da_linha(box: BoxEntry, boxes: List[BoxEntry], escala: float) -> bool:
        """O box não passa de `ACIMA_DA_LINHA` vezes a linha em volta: é letra dela, ainda
        que grande para a página. Sem linha para medir, `False`."""
        linha = BoxService.altura_da_linha(box, boxes, escala)
        return linha is not None and (box.y2 - box.y1) <= BoxService.ACIMA_DA_LINHA * linha

    @staticmethod
    def altura_da_letra_alta(boxes: List[BoxEntry], escala: float) -> Optional[float]:
        """A mediana das alturas dos boxes da faixa da letra alta (ascendentes,
        maiúsculas, `i` com pingo), ou `None` quando há poucos para medir."""
        baixo, alto = BoxService.FAIXA_DA_LETRA_ALTA
        alturas = [b.height for b in boxes
                   if not getattr(b, "angulo", 0)
                   and baixo * escala <= b.height <= alto * escala]
        if len(alturas) < BoxService.MINIMO_DE_LETRAS_ALTAS:
            return None
        return float(np.median(alturas))

    @staticmethod
    def dividir_linhas_coladas(boxes: List[BoxEntry], imagem_bin: np.ndarray,
                               escala: int,
                               razao_vale: float = 0.30) -> List[BoxEntry]:
        """
        Parte o box que engoliu duas linhas de texto.

        **É o corte da F1.5b transposto**, e o defeito que ele ataca é o
        simétrico daquele: lá dois glifos vizinhos se tocam na horizontal e o
        contorno sai largo; aqui o descendente de uma linha ('y', 'g', 'p')
        encosta na linha de baixo e o contorno sai **alto**. Medido nas 10
        páginas rotuladas, 231 caracteres ficam sem box por estarem colados a um
        vizinho, e 71 boxes cobrem rótulos de duas linhas ao mesmo tempo.

        **Nem todos nascem no merge, e isso mudou o desenho.** Dos 131 boxes
        altos das páginas rotuladas, só 29 são criados por
        `merge_vertical_boxes`; os outros 102 já vêm assim do `findContours`,
        porque os glifos se tocam de verdade no papel. Proibir o merge não
        resolveria — é preciso cortar.

        O critério é o vale do perfil de tinta **por linha**, e a transposição
        é literal: `_cortes_do_perfil` já sabe achar vale numa direção, e
        passar o recorte transposto o faz olhar na outra. É a manobra de
        `vertical.fundir_pingos`.

        **Sem árbitro, ao contrário da F1.5b, e isso foi medido nas duas
        posições.** Lá o classificador é o que salva o corte, porque box largo é
        comum e o perfil sozinho acerta 28,6%. Aqui a geometria já é decisiva —
        um box 1,6 vez mais alto que um caractere é anômalo por construção, e
        são 109 em 10 páginas —, e submeter o corte ao árbitro **derruba** o
        ganho: F1 94,06 com ele contra 94,48 sem. O que ele recusa é justamente
        o corte certo, porque a lasca da linha vizinha pontua baixo.
        """
        if not boxes or imagem_bin is None or escala <= 0:
            return boxes

        piso = escala * BoxService.ALTURA_DUAS_LINHAS
        letra_alta = BoxService.altura_da_letra_alta(boxes, escala)
        if letra_alta is not None:
            piso = max(piso, letra_alta * BoxService.ACIMA_DA_LETRA_ALTA)
        teto = escala * BoxService.ALTURA_MAXIMA_DE_CORTE
        vale_minimo = max(3, int(escala * 0.4))
        peca_minima = escala * BoxService.PECA_MINIMA_DE_LINHA

        alturas = [b.height for b in boxes if b.height >= escala * BoxService.ALTURA_MINIMA_NA_MEDIANA]
        linhas = LinhasDeBase(boxes, float(np.median(alturas)) if alturas else escala)

        saida = []
        for b in boxes:
            # A linha de base dos vizinhos prova as duas linhas melhor que a altura: a perna
            # do `g` que toca a dama de baixo dá 65 px, e a letra alta da página já tem 30.
            faixa = (linhas.entre_as_linhas(b) if piso < b.height <= teto
                     and not getattr(b, "angulo", 0) else None)
            lados = (partir_entre_linhas(b, imagem_bin, faixa, linhas.contato_maximo, boxes)
                     if faixa is not None else [])
            if lados:
                for lado in lados:
                    saida.extend(BoxService.merge_vertical_boxes(lado, escala))
                continue

            # Box girado fica de fora pelo mesmo motivo da F8.1: numa pilha
            # vertical as linhas correm no outro eixo.
            if (getattr(b, "angulo", 0) or not (piso < b.height <= teto)
                    or BoxService.da_altura_da_linha(b, boxes, escala)):
                saida.append(b)
                continue

            recorte = imagem_bin[b.y1:b.y2, b.x1:b.x2]
            cortes = BoxService._cortes_do_perfil(
                np.ascontiguousarray(recorte.T), razao_vale, 2, vale_minimo)
            if not cortes:
                saida.append(b)
                continue

            limites = [0] + list(cortes) + [b.height]
            pedacos = [(ini, fim) for ini, fim in zip(limites, limites[1:])
                       if fim - ini >= peca_minima]
            if not pedacos:
                # Nenhum pedaço tem tamanho de caractere: o box não era duas
                # linhas, era outra coisa alta. Fica como estava.
                saida.append(b)
                continue

            for ini, fim in pedacos:
                saida.append(BoxEntry(b.char, b.x1, b.y1 + ini, b.x2, b.y1 + fim,
                                      negativo=b.negativo))

        return saida

    @staticmethod
    def _cortes_do_perfil(recorte_bin: np.ndarray, razao_vale: float,
                          largura_min_vale: int, largura_min_peca: int) -> List[int]:
        """Posições de corte dentro de um box, a partir do perfil de tinta."""
        if recorte_bin.size == 0:
            return []

        perfil = (recorte_bin > 0).sum(axis=0)
        pico = int(perfil.max())
        if pico <= 0:
            return []

        limiar = max(1.0, pico * razao_vale)
        baixo = perfil <= limiar

        cortes = []
        inicio = None
        for i, e_baixo in enumerate(list(baixo) + [False]):
            if e_baixo:
                if inicio is None:
                    inicio = i
                continue
            if inicio is None:
                continue

            largura = i - inicio
            centro = (inicio + i) // 2
            # o vale precisa ser largo, interno, e deixar pedaços utilizáveis
            if (largura >= largura_min_vale
                    and centro - (cortes[-1] if cortes else 0) >= largura_min_peca
                    and len(perfil) - centro >= largura_min_peca):
                cortes.append(centro)
            inicio = None

        return cortes

    #: Largura mínima de uma calha, em larguras medianas de caractere.
    #:
    #: **Eram 3,0 até a F61, e é por isso que o livro de duas colunas saía
    #: embaralhado.** A régua nunca foi medida: 3,0 é largo demais para a calha
    #: que estes livros usam de verdade. Medido em 33 páginas de 6 livros, com a
    #: segmentação de produção e o vão da projeção em larguras medianas:
    #:
    #:     calha de verdade   Nunn        1,00 – 1,18   (17–20 px)
    #:                        Kasparov    2,58 – 3,31   (49–58 px)
    #:                        Yusupov     2,59 – 2,94   (44–46 px)
    #:     vão que não é      Aagaard AM  0,06 – 0,12   (1–2 px)   ← ver abaixo
    #:                        Yusupov     0,17 – 0,75
    #:
    #: **A linha do Aagaard não vale, e a F70 mostrou por quê.** O `Attacking
    #: Manual` é de **duas** colunas, e o que se mediu ali foi a calha dele
    #: apagada pelo cabeçalho corrente — não um vão inocente. Ele entrou na
    #: medição como controle de coluna única e não era um; o controle de
    #: verdade é o Darcy Lima. Pelo mesmo motivo, os 1,00–1,18 do Nunn são o
    #: resto que o cabeçalho deixou, e não a calha: ela tem ~3,3 (56 px). Com a
    #: projeção por linhas da F70 a régua deixa de depender desses números —
    #: mas 0,8 continua sendo o limiar, porque baixá-lo nunca foi o remédio.
    #:
    #: A 3,0, o Nunn nunca é detectado e o Kasparov é detectado **em algumas
    #: páginas e não em outras** — que é exatamente a queixa: o texto da coluna
    #: da esquerda se mistura com o da direita "em muitos trechos". O limiar cai
    #: para 0,8: 1,25× abaixo da menor calha medida e 6,7× acima do maior vão
    #: que não é calha. O espaço entre palavras não chega perto porque a
    #: projeção é da **página inteira** — para sobreviver a ela, toda linha
    #: teria de ter espaço no mesmo x.
    CALHA_EM_CARACTERES = 0.8

    #: O piso da calha em frações da largura do texto, para a página cuja
    #: largura mediana de caractere não vale nada.
    #:
    #: Existe desde a F1.6 (a 0,02) e continua existindo pelo mesmo motivo que
    #: `escala_de_texto`: numa página com trama a mediana simples desaba para 2
    #: px, e `0,8 × 2` deixaria qualquer respiro virar coluna. Medido na página
    #: 66 do Chess Evolution 1 — trama de scan na margem, mediana 2 px, calha de
    #: verdade com 34 px —, 1% da largura do texto dá 18 px: barra o respingo e
    #: deixa passar a calha. A 2% barrava também a do Nunn.
    CALHA_DA_PAGINA = 0.01

    #: Largura mínima de uma coluna, em frações da largura do texto.
    #:
    #: **É o que separa duas colunas de uma tabela de duas casas.** Sem ele, o
    #: sumário do Practical Chess Defence — número do capítulo, título, número
    #: da página — vira três colunas, e o livro exportado sai com dez números,
    #: dez títulos e dez páginas em vez de dez linhas. Medido, a "coluna" de
    #: número de capítulo tem 2% da largura do texto e a de número de página 4%,
    #: contra 48% de cada coluna de verdade no Kasparov e 45% da mais estreita
    #: no Chess Evolution 1. O limiar fica no vão: 2,5× acima do maior falso e
    #: 4,5× abaixo da menor coluna de verdade.
    COLUNA_MINIMA = 0.10

    #: Quantas linhas de texto podem cruzar a calha sem que ela deixe de existir.
    #:
    #: **Uma letra do cabeçalho apagava a calha da página inteira** (F70). A
    #: projeção era um OR — `ocupado[x]` valia para qualquer box —, e o cabeçalho
    #: corrente centralizado pousa justamente em cima da calha. Medido no Nunn,
    #: um único box de 25×27 px em y≈105 derruba a calha de 31 px para 7, e a
    #: página sai com as duas colunas intercaladas: é a queixa da F61 na sua
    #: última forma, e explica por que o defeito era errático — a variável é onde
    #: a letra do cabeçalho calha de cair.
    #:
    #: **A calha de verdade do Nunn tem ~56 px (3,3 larguras medianas)**, e não
    #: os 14–20 que a régua via. O que a F61 mediu foi o resto que o cabeçalho
    #: deixou, e é por isso que `CALHA_EM_CARACTERES` precisou descer tanto.
    #:
    #: Tolerar **uma** linha, medido nas 456 páginas de prosa de 4 livros:
    #:
    #:     Nunn (2 colunas)           298 → 316 de 352 páginas
    #:     Aagaard (2 colunas)          3 →  28 de 30
    #:     Yusupov Complete (2 col)    23 →  26 de 35
    #:     Darcy Lima (1 coluna)        0 →   0 de 39   ← o controle
    #:
    #: Duas linhas não acrescentam nada no Nunn e começam a partir o Yusupov
    #: (32 de 35), então o ponto é uma.
    LINHAS_NA_CALHA = 1

    #: A mobília da página não entra na projeção da calha: a linha **compacta**
    #: — a tinta dela, de ponta a ponta, ocupa menos de `MOBILIA_LARGURA` da
    #: largura do texto — e **centrada** — o centro dela a menos de
    #: `MOBILIA_DESVIO` do centro do texto. É a resposta ao que a F70 deixou
    #: em aberto, "o título de duas linhas sobre a calha ainda a apaga": na
    #: página 34 do Chess Evolution 1 são o título «Solutions» em cima (12% da
    #: largura) e o número da página centrado embaixo (2%), duas linhas de
    #: mobília cruzando a calha contra uma tolerada, e a página de duas colunas
    #: saía intercalada.
    #:
    #: **Só a mobília, e não toda linha curta.** A primeira versão tirava da
    #: projeção toda linha com menos de 30% de tinta, e abriu calha falsa em
    #: duas páginas de coluna única: o sumário do «Calculation», cujas linhas
    #: têm o título à esquerda e o número à direita (pouca tinta, mas de ponta
    #: a ponta), e uma página do Seirawan com títulos encostados à esquerda —
    #: tiradas elas, os vãos entre as palavras das poucas linhas que sobravam
    #: viravam calha. A linha do sumário não é compacta e o título do Seirawan
    #: não é centrado, e os dois continuam contando. A página só de mobília não
    #: abre calha: sem linha na projeção o vão começa em zero, e vão que
    #: encosta na margem não é calha.
    MOBILIA_LARGURA = 0.30
    MOBILIA_DESVIO = 0.10
    #: Vão, em larguras medianas de caractere da banda, que separa dois
    #: grupos de caixas dentro dela. A banda de `_linhas` junta o que está na
    #: mesma altura: o título «Solutions» e, na mesma banda, as letras da
    #: orelha do capítulo lá na margem direita, a 800 px. Julgar a banda pelo
    #: seu maior grupo é o que deixa o título ser mobília apesar da orelha —
    #: e deixa a linha do sumário (título à esquerda, número à direita) ser
    #: julgada pelo título, que não é centrado.
    MOBILIA_VAO_ENTRE_GRUPOS = 4.0
    #: Fração da altura do bloco de texto, em cima e embaixo, onde a linha
    #: **centrada** é mobília mesmo sendo larga: o cabeçalho corrente
    #: (`236   SECRETS OF ROOK ENDINGS`) e a legenda da tabela da página 236 do
    #: Nunn, de lado a lado sobre as duas colunas, são duas linhas cruzando a
    #: calha contra uma tolerada. No miolo da página a linha larga centrada é
    #: a prosa justificada de coluna única, e continua contando; nas margens
    #: a coluna de texto começa e acaba encostada à esquerda, e a linha
    #: centrada ali é a mobília. É a mesma margem de `livro.MARGEM_DE_PAGINA`.
    MOBILIA_MARGEM = 0.12

    @staticmethod
    def _nucleo_da_banda(linha: List[BoxEntry]) -> List[BoxEntry]:
        """O maior grupo de caixas da banda, cortada nos vãos largos."""
        caixas = sorted(linha, key=lambda b: b.x1)
        larguras = sorted(b.x2 - b.x1 for b in caixas)
        folga = (larguras[len(larguras) // 2] or 1) * BoxService.MOBILIA_VAO_ENTRE_GRUPOS
        grupos: List[List[BoxEntry]] = [[caixas[0]]]
        for b in caixas[1:]:
            if b.x1 - max(c.x2 for c in grupos[-1]) > folga:
                grupos.append([b])
            else:
                grupos[-1].append(b)
        return max(grupos, key=len)

    #: A banda larga da margem só é mobília quando está **isolada**: a folga
    #: até a banda vizinha mais próxima é maior que isto vezes o passo mediano
    #: entre bandas. O cabeçalho corrente fica a três passos da primeira linha
    #: e a legenda da tabela a dois; as duas últimas linhas de uma página de
    #: duas colunas — juntas numa banda larga e centrada, na margem de baixo —
    #: estão a um passo da linha de cima, e são texto: tirá-las da projeção
    #: apagava a única prova de que a coluna da direita existia, na página em
    #: que ela tem duas linhas e um diagrama.
    MOBILIA_ISOLAMENTO = 1.5

    #: Um corte só vale se a largura dele vezes isto alcança a do maior corte
    #: da página. Ver o comentário em `detectar_colunas`.
    CALHA_FRACAO_DA_MAIOR = 2

    @staticmethod
    def _bandas_isoladas(linhas: List[List[BoxEntry]]) -> set:
        """Os `id` das bandas cuja folga até a vizinha mais próxima passa de
        `MOBILIA_ISOLAMENTO` passos medianos."""
        if len(linhas) < 3:
            return set()
        faixas = sorted(((min(b.y1 for b in banda), max(b.y2 for b in banda), id(banda))
                         for banda in linhas), key=lambda f: f[0])
        passos = sorted(b[0] - a[0] for a, b in zip(faixas, faixas[1:]) if b[0] > a[0])
        if not passos:
            return set()
        passo = passos[len(passos) // 2]
        isoladas = set()
        for k, (topo, base, ident) in enumerate(faixas):
            folga_acima = topo - faixas[k - 1][1] if k else None
            folga_abaixo = faixas[k + 1][0] - base if k + 1 < len(faixas) else None
            vizinhas = [f for f in (folga_acima, folga_abaixo) if f is not None]
            if vizinhas and min(vizinhas) > passo * BoxService.MOBILIA_ISOLAMENTO:
                isoladas.add(ident)
        return isoladas
