"""
A ordem de leitura e a manutenção dos boxes: a ordenação da página (com as pilhas giradas
valendo por um elemento só), a grade de vizinhos, a fusão vertical (o pingo do `i`, o `:`),
a divisão de um box no vão entre os glifos e o box preso à página.

Saiu de `core/services/box_service.py` na PD-35, como mixin que `BoxService` herda: os métodos
continuam estáticos, com os mesmos nomes, e chamam uns aos outros por `BoxService.x(...)`, como
antes. É o que faz o `monkeypatch` na classe (nos testes daqui e nos do AbbyChessCraft) valer
para quem chama. O nome `BoxService` chega a este módulo pelo `box_service`, logo depois de a
classe ser montada; o `TYPE_CHECKING` abaixo existe só para o leitor e o ruff.
"""

from dataclasses import replace
from typing import TYPE_CHECKING, List, Optional, Tuple

import numpy as np

from core import negativo, preprocess, vertical
from core.box_model import BoxEntry
from core.linha_de_base import LinhasDeBase

if TYPE_CHECKING:
    from core.services.box_service import BoxService


class _OrdemMixin:
    """Os métodos de `BoxService` deste módulo (a classe os herda)."""

    @staticmethod
    def sort_boxes_reading_order(boxes: List[BoxEntry], deteccao: Optional[
            Tuple[List[Tuple[int, int]], List[List[BoxEntry]]]] = None
            ) -> List[BoxEntry]:
        """
        Ordena boxes como um humano leria.

        Antes, agrupava tudo por linha ignorando colunas: numa página de duas
        colunas o resultado intercalava as duas (linha 1 da esquerda, linha 1
        da direita, linha 2 da esquerda...), embaralhando o texto. Medido numa
        página real do Kasparov: 9 saltos entre colunas onde o correto é 1.

        Elementos que atravessam a calha — título, diagrama largo — não podem
        ser jogados numa coluna. Servem de separador horizontal: o que está
        acima deles é lido coluna a coluna, depois vem o elemento, depois o que
        está abaixo.

        **Uma pilha de texto girado é um elemento só** (F8.1). Cada letra dela
        cai numa linha de texto diferente, e sem isto o rótulo ao lado do
        diagrama entra letra a letra no meio de seis linhas do parágrafo
        vizinho — foi o que a medição mostrou. A pilha entra na ordem pelo
        lugar da sua caixa, e por dentro segue o sentido do ângulo.

        `deteccao` é a de `detectar_colunas_e_transversais` **destes mesmos
        boxes** (os mesmos objetos: os transversais vêm por identidade), para
        quem já a fez não pagá-la duas vezes.
        """
        if not boxes:
            return []

        pilhas = vertical.runs(boxes)
        if pilhas:
            return BoxService._ordenar_com_pilhas(boxes, pilhas)

        colunas, de_lado = (deteccao if deteccao is not None
                            else BoxService._colunas_e_transversais(boxes))
        if len(colunas) <= 1:
            return BoxService._agrupar_em_linhas(boxes)

        def bandas_cobertas(b):
            return sum(1 for x1, x2 in colunas if b.x1 <= x2 and b.x2 >= x1)

        # Cada elemento transversal é uma lista de caixas: o box largo que
        # cruza a calha, sozinho, ou **a linha de mobília que a cruza** — o
        # título «Solutions» centrado sobre as duas colunas, que é letra a
        # letra e nenhuma letra cruza a calha, mas a linha cruza. Sem isto o
        # título saía partido: `Solu` no fim da coluna da esquerda e `tions`
        # no começo da direita. Ver `_e_mobilia`.
        x_min = min(b.x1 for b in boxes)
        x_max = max(b.x2 for b in boxes)
        y_min = min(b.y1 for b in boxes)
        y_max = max(b.y2 for b in boxes)
        elementos: List[List[BoxEntry]] = [
            [b] for b in boxes if bandas_cobertas(b) > 1]
        ids_transversais = set(id(b) for e in elementos for b in e)

        # A tabela é um elemento só: as caixas de dentro da moldura (F71) saem
        # juntas, linha a linha, no lugar dela — e não repartidas pelas
        # colunas, que `detectar_colunas` achou sem contar com elas.
        de_moldura = [b for b in boxes if getattr(b, "moldura", False)
                      and id(b) not in ids_transversais]
        if de_moldura:
            elementos.append(BoxService._agrupar_em_linhas(de_moldura))
            ids_transversais.update(id(b) for b in de_moldura)

        # A linha cruza a calha quando tem caixa **dentro** dela. A banda que
        # junta a linha da esquerda e a da direita, na mesma altura, também é
        # larga e centrada — mas não tem caixa nenhuma na calha, que é o que
        # a define; tratá-la como transversal intercalaria as duas colunas de
        # volta, linha a linha.
        calhas = [(colunas[i][1], colunas[i + 1][0])
                  for i in range(len(colunas) - 1)]

        def cruza_a_calha(caixas) -> bool:
            return any(b.x1 < fim and b.x2 > inicio
                       for b in caixas for inicio, fim in calhas)

        bandas = BoxService._linhas(boxes)
        isoladas = BoxService._bandas_isoladas(bandas)
        for banda in bandas:
            if any(id(b) in ids_transversais for b in banda):
                continue
            nucleo = BoxService._nucleo_da_banda(banda)
            if (cruza_a_calha(nucleo)
                    and BoxService._e_mobilia(banda, x_min, x_max, y_min, y_max,
                                              isolada=id(banda) in isoladas)):
                elementos.append(sorted(banda, key=lambda b: b.x1))
                ids_transversais.update(id(b) for b in banda)

        # O bloco de largura inteira entre as colunas ou embaixo delas (PD-04)
        # — o sumário da seção no Nunn, o quadro «Scoring» no Yusupov — sai
        # linha a linha no lugar dele, e não repartido pelas colunas.
        for banda in de_lado:
            if any(id(b) in ids_transversais for b in banda):
                continue
            elementos.append(sorted(banda, key=lambda b: b.x1))
            ids_transversais.update(id(b) for b in banda)

        elementos.sort(key=lambda e: min(b.y1 for b in e))
        restantes = [b for b in boxes if id(b) not in ids_transversais]

        if not elementos:
            return BoxService._por_colunas(restantes, colunas)

        saida = []
        for elemento in elementos:
            topo = min(b.y1 for b in elemento)
            acima = [b for b in restantes if b.y2 <= topo]
            if acima:
                ids = set(id(b) for b in acima)
                restantes = [b for b in restantes if id(b) not in ids]
                saida.extend(BoxService._por_colunas(acima, colunas))
            saida.extend(elemento)

        saida.extend(BoxService._por_colunas(restantes, colunas))
        return saida

    @staticmethod
    def _ordenar_com_pilhas(boxes: List[BoxEntry],
                            pilhas: List[List[BoxEntry]]) -> List[BoxEntry]:
        """
        Ordena a página com cada pilha girada valendo por um elemento só.

        Troca a pilha por uma caixa que a representa, ordena a página com o
        algoritmo de sempre e depois desfaz a troca. Assim a pilha entra na
        ordem pelo lugar que ocupa na página — inclusive como elemento
        transversal, se ela cruzar a calha entre colunas — sem que a ordem
        precise saber que ela existe.
        """
        substitutos = {}
        restantes = list(boxes)
        for pilha in pilhas:
            ids = set(id(b) for b in pilha)
            restantes = [b for b in restantes if id(b) not in ids]
            marca = BoxEntry("", min(b.x1 for b in pilha),
                             min(b.y1 for b in pilha),
                             max(b.x2 for b in pilha),
                             max(b.y2 for b in pilha))
            substitutos[id(marca)] = pilha
            restantes.append(marca)

        saida = []
        for b in BoxService.sort_boxes_reading_order(restantes):
            saida.extend(substitutos.get(id(b), [b]))
        return saida

    #: Folga vertical máxima para colar um pedaço curto num glifo **alto** —
    #: o pingo do 'i' e do 'j', o ponto do '?' e do '!', o acento. Em alturas
    #: medianas de box.
    #:
    #: Medido nas 11 páginas rotuladas, a folga do diacrítico de verdade é bem
    #: menor que 0,30: 'i' (386 casos) vai a 0,23, '?' e '!' a 0,23, 'j' a 0,25,
    #: '±' a 0,17. Do outro lado do vale, a pontuação da **linha de cima** colada
    #: num glifo alto começa em 0,55 (',' e 'P') e vai a 0,79. Nada da população
    #: medida cai entre 0,25 e 0,55.
    #:
    #: **Era 0,30, e a página 30 do Aagaard «Calculation» caía do lado errado.**
    #: Naquela digitalização o pingo fica a 6 px de uma haste de 18 (0,33): 36
    #: pares de curto-sobre-alto em 0,32, o maior grupo da página, contra 27 em
    #: 0,21 — e o próximo grupo só em 0,74. Com 0,30 o pingo do 'i' saía como
    #: '.' mais uma haste lida como 'l' a 0,37, que caía: `1n.ssed`, `b.s`,
    #: `on]y`; e o '?' e o '!' saíam como '.' mais um gancho derrubado, em
    #: todo lance anotado. Com 0,40, nas 11 páginas rotuladas nada muda (F1
    #: 94,9 nas duas), e naquela página a cadeia sozinha vai de 31,6% para
    #: 27,3% de CER na prosa e de 20,5% para 17,0% de WER na notação. Fica no
    #: vale, longe dos dois lados: 0,33 de um, 0,55 do outro.
    FOLGA_DE_DIACRITICO = 0.40

    #: O pingo do título é "alto" pela régua da prosa: no Chess Evolution 1 ele tem 13 px, a
    #: mediana da página é 19, e "Solutions" saía "Solutl.ons". Contra uma letra a partir de
    #: `LETRA_DE_TITULO` medianas, é curto o que tem até `PINGO_DE_TITULO` da altura dela (o
    #: medido é 0,33), e que é mais baixo que a letra da prosa (`PINGO_NA_PROSA` medianas): sem
    #: isso uma letra inteira era o pingo da coluna de letras já fundida. A folga é a mesma do
    #: diacrítico.
    LETRA_DE_TITULO = 1.5
    PINGO_DE_TITULO = 0.40
    PINGO_NA_PROSA = 0.9

    #: Fração da escala de texto abaixo da qual um box não entra na mediana
    #: que dá a régua do merge: é o ponto da trama (2–5 px numa escala de
    #: 30), que na página 47 do Chess Evolution 1 é a maioria dos boxes.
    ALTURA_MINIMA_NA_MEDIANA = 0.25

    #: A mesma folga quando os **dois** pedaços são curtos: ':' e ';', que são
    #: dois pontos separados por meia altura de x e por isso precisam de mais
    #: espaço que um pingo. Medido, ':' fica em 0,45 e ';' em 0,43.
    #:
    #: São duas folgas e não uma porque a maior delas, aplicada ao par
    #: curto+alto, é justamente o que deixa o ponto da linha de cima entrar.
    FOLGA_DE_PONTUACAO = 0.50

    @staticmethod
    def _grade_de_caixas(boxes: List[BoxEntry], celula: int) -> dict:
        """Índice espacial das caixas: célula quadrada -> índices que a tocam (F96).

        Uma caixa entra em todas as células que o seu retângulo cruza, e não só
        na do canto: o tabuleiro e a tarja cruzam dezenas delas, e indexá-los
        por um ponto só os faria sumir da busca de quase todo vizinho.
        """
        grade: dict = {}
        for k, b in enumerate(boxes):
            for cx in range(b.x1 // celula, b.x2 // celula + 1):
                for cy in range(b.y1 // celula, b.y2 // celula + 1):
                    grade.setdefault((cx, cy), []).append(k)
        return grade

    @staticmethod
    def _vizinhos_na_grade(grade: dict, celula: int, i: int, usados: set,
                           x1: int, y1: int, x2: int, y2: int) -> List[int]:
        """Os índices maiores que `i` cujas caixas tocam o retângulo, **em ordem**.

        A ordem é a de índice, e não é detalhe de implementação: o merge fica
        com o *primeiro* candidato que passa nas duas provas, então devolver
        outra ordem trocaria qual caixa cresce e qual é absorvida.

        A limpeza de `usados` acontece aqui, na célula visitada. Sem ela, uma
        região densa pagaria de novo, a cada busca, por caixas já consumidas —
        que é metade do custo que esta fase foi tirar.
        """
        achados = set()
        for cx in range(x1 // celula, x2 // celula + 1):
            for cy in range(y1 // celula, y2 // celula + 1):
                chave = (cx, cy)
                lista = grade.get(chave)
                if not lista:
                    continue
                vivos = [k for k in lista if k not in usados]
                if len(vivos) != len(lista):
                    grade[chave] = vivos
                achados.update(k for k in vivos if k > i)
        return sorted(achados)

    @staticmethod
    def merge_vertical_boxes(boxes: List[BoxEntry],
                             escala: Optional[int] = None) -> List[BoxEntry]:
        """
        Mescla boxes verticalmente alinhados e próximos (ex: pingo do 'i', ':', ';').

        **A escala peneira a população da mediana, quando quem chama a tem.**
        A mediana simples das alturas dos boxes é a que `preprocess.escala_de_texto` recusou:
        na página 47 do Chess Evolution 1 ela dá **2 px** (os 8.321 boxes são
        em maioria os pontos do painel sobre a trama), o piso de 10 a segura
        em 10, e a folga do pingo vira 4 px onde o pingo do `i` da prosa está
        a 5 — nenhum `i` fundia, e a prosa saía `1.s used`, `1.mportant`. A
        escala por tinta dá 30 na mesma página; com ela, o box de menos de
        um quarto de escala sai da população e a mediana volta a 19. Sem
        `escala`, fica a mediana de todos: é o que `vertical.fundir_pingos` e
        os testes chamam.

        **Box de texto girado não entra** (F8.1). Numa pilha vertical as letras
        vizinhas são exatamente o que esta regra procura — alinhadas em x e
        encostadas em y —, e o merge as fundiria numa caixa só: medido, uma
        linha real de 17 caracteres colada girada saía como 7 boxes. O
        diacrítico de um glifo girado fica ao lado, não em cima, e quem o funde
        é `vertical.fundir_pingos`, no eixo certo.

        **A folga depende de quem está sendo colado** (F3.11). A régua única de
        antes — `max(10, min(30, mediana * 0,8))` — media 0,8 alturas medianas
        nas páginas medidas, e o ponto final da linha de cima está a 0,55–0,79
        de um glifo alto da linha de baixo: cabia inteiro dentro dela. Como o
        laço refaz a busca com a caixa já crescida, o primeiro ponto engolido
        abria caminho para os vizinhos, e um '...' entrava com os três.
        """
        if not boxes:
            return []

        girados = [b for b in boxes if getattr(b, "angulo", 0)]
        if girados:
            de_pe = [b for b in boxes if not getattr(b, "angulo", 0)]
            return BoxService.merge_vertical_boxes(de_pe, escala) + girados

        heights = [b.y2 - b.y1 for b in boxes]
        if not heights:
            return boxes

        # A escala por tinta não substitui a mediana: ela mede o corpo do
        # texto (37 no Chess Evolution 1) onde a mediana dos boxes mede a
        # altura de x (20), e as folgas foram medidas nesta — com a escala
        # no lugar dela o pingo da linha de cima passava a caber. O que a
        # escala faz é **tirar o ponto de trama da população**: o box com
        # menos de um quarto dela não é caractere, e a mediana é dos outros.
        if escala:
            de_texto = [h for h in heights if h >= escala * BoxService.ALTURA_MINIMA_NA_MEDIANA]
            heights = de_texto or heights
        median_h = sorted(heights)[len(heights) // 2]
        if median_h < 10:
            median_h = 10

        SHORT_THRESH = median_h * 0.6
        MIN_HORIZ_OVERLAP_RATIO = 0.3

        # **O que tirava minutos de uma página aqui (F96).** O laço de dentro
        # varria a página inteira para cada caixa, e **cada fusão o reiniciava**.
        # Medido no Yusupov a 300 dpi, a mesma página antes e depois do índice:
        #
        #     página   caixas   saída     antes    depois
        #        198   11.457   3.745    9,70 s    1,96 s
        #        134   38.964   2.749   95,74 s   21,75 s
        #         96   85.903   2.252  250,81 s   62,77 s
        #
        # A terceira coluna é o que explica as outras duas: 38.964 caixas viram
        # 2.749, isto é, ~36 mil fusões, cada uma seguida de uma varredura nova
        # do começo. Não é o `n²` da varredura só; é o `n²` vezes as fusões.
        #
        # **E não fica linear**: a página que cresce absorve milhares de caixas,
        # e o retângulo de busca cresce com ela. O que o índice tira é o custo
        # de olhar a página inteira; o que sobra é o custo de olhar a mancha,
        # que numa página de trama é grande. Ver o que a F96 deixou em aberto.
        #
        # **As duas condições de merge são locais**, e é isso que o índice usa:
        # nenhum critério aceita distância vertical acima de `folga_maxima`, e a
        # prova horizontal exige sobreposição em `x` — logo o candidato tem de
        # tocar o retângulo `(x1, y1) .. (x2, y2 + folga_maxima)` da caixa que
        # está crescendo. `_vizinhos_na_grade` devolve exatamente quem toca
        # esse retângulo, **em ordem de índice**, que é a ordem em que o laço de
        # antes os encontraria. Mesma escolha, mesma saída — o que muda é não
        # olhar as outras 85 mil.
        #
        # **`ordenada` não é suposição, e o índice depende dela.** Numa lista
        # ordenada por `y1`, toda caixa de índice maior começa em `y1` maior ou
        # igual, e o retângulo acima é um limite de verdade. Quem vem de
        # `boxes_antes_do_descarte` chega ordenado — conferido nas páginas 10,
        # 40, 96 e 198 do Yusupov, zero pares fora de ordem —, mas
        # `vertical.fundir_pingos` chama isto com as coordenadas transpostas, e
        # ali `y1` é o `x1` de origem. Quando a lista não chega ordenada, o laço
        # é exatamente o de antes: o índice sai de cena, e com ele qualquer
        # risco de mudar resultado. `tests/test_f311_merge.py` prende os dois
        # caminhos contra uma transcrição do laço original.
        ordenada = all(boxes[k].y1 <= boxes[k + 1].y1
                       for k in range(len(boxes) - 1))
        folga_maxima = max(2.0, median_h * max(BoxService.FOLGA_DE_DIACRITICO,
                                               BoxService.FOLGA_DE_PONTUACAO))
        celula = max(16, int(median_h))
        grade = BoxService._grade_de_caixas(boxes, celula) if ordenada else None

        # A vírgula e a perna do `g` da linha de cima não são diacrítico da linha de baixo.
        linhas = LinhasDeBase(boxes, median_h)

        merged_boxes = []
        used_indices = set()

        for i in range(len(boxes)):
            if i in used_indices:
                continue

            b1 = boxes[i]
            # `moldura` viaja junto com `negativo`, e pelo mesmo motivo: o merge
            # constrói uma caixa nova, e o que não for copiado aqui se perde
            # calado. Medido na página 236 do Nunn, os 277 boxes lidos de dentro
            # da tabela chegavam marcados e saíam daqui sem marca nenhuma (F72).
            current_merged = BoxEntry(
                b1.char, b1.x1, b1.y1, b1.x2, b1.y2,
                negativo=getattr(b1, "negativo", False),
                moldura=getattr(b1, "moldura", False),
            )
            used_indices.add(i)

            merged_something = True
            while merged_something:
                merged_something = False

                # **O índice só vale enquanto a busca for pequena.** Uma caixa
                # do tamanho da página — a tarja do `negativo`, a moldura de
                # uma tabela — faz o retângulo cobrir tudo, e aí percorrer as
                # células custa mais que percorrer as caixas: medido, 3.000
                # caixas mais **uma** do tamanho da página iam de 0,03 s para
                # 10,52 s. Quando as células passam de quantas caixas ainda
                # restam, a varredura direta é a barata, e é ela que roda.
                limite_y = current_merged.y2 + int(folga_maxima) + 1
                celulas = ((current_merged.x2 // celula
                            - current_merged.x1 // celula + 1)
                           * (limite_y // celula
                              - current_merged.y1 // celula + 1))

                if grade is not None and celulas <= len(boxes) - i:
                    candidatos = BoxService._vizinhos_na_grade(
                        grade, celula, i, used_indices,
                        current_merged.x1, current_merged.y1,
                        current_merged.x2, limite_y)
                else:
                    candidatos = range(i + 1, len(boxes))

                for j in candidatos:
                    if j in used_indices:
                        continue

                    b2 = boxes[j]

                    # Numa lista ordenada por `y1` — e os candidatos da grade
                    # também saem em ordem de índice —, a primeira caixa longe
                    # demais garante que o resto está mais longe ainda.
                    if ordenada and b2.y1 - current_merged.y2 > folga_maxima:
                        break
                    dist_vert = b2.y1 - current_merged.y2

                    h1 = current_merged.y2 - current_merged.y1
                    h2 = b2.y2 - b2.y1

                    is_tall_1 = h1 > SHORT_THRESH
                    is_tall_2 = h2 > SHORT_THRESH
                    # O bloco — diagrama, painel, moldura — não recebe
                    # diacrítico: a folga do pingo, medida para uma haste,
                    # levava para dentro do tabuleiro os rótulos `a`–`h` e
                    # `1`–`8` impressos em volta dele, e o retângulo crescido
                    # deslocava as 64 casas. O respingo encostado continua
                    # entrando, pela régua de dois altos.
                    e_bloco = (h1 > median_h * BoxService.FATOR_NAO_TEXTO
                               or h2 > median_h * BoxService.FATOR_NAO_TEXTO)

                    do_titulo = (max(h1, h2) >= median_h * BoxService.LETRA_DE_TITULO
                                 and min(h1, h2) <= min(
                                     max(h1, h2) * BoxService.PINGO_DE_TITULO,
                                     median_h * BoxService.PINGO_NA_PROSA))

                    if (is_tall_1 and is_tall_2 and not do_titulo) or e_bloco:
                        max_vert_dist = 2
                    elif is_tall_1 or is_tall_2:
                        # curto + alto: diacrítico. É o par que o ponto da linha
                        # de cima imita, e por isso o mais apertado dos três.
                        max_vert_dist = median_h * BoxService.FOLGA_DE_DIACRITICO
                    else:
                        max_vert_dist = median_h * BoxService.FOLGA_DE_PONTUACAO

                    if dist_vert > max_vert_dist:
                        continue

                    ox1 = max(current_merged.x1, b2.x1)
                    ox2 = min(current_merged.x2, b2.x2)
                    overlap = max(0, ox2 - ox1)

                    width1 = current_merged.x2 - current_merged.x1
                    width2 = b2.x2 - b2.x1
                    min_width = min(width1, width2)

                    if min_width <= 0:
                        continue

                    if ((overlap / min_width) > MIN_HORIZ_OVERLAP_RATIO
                            and (e_bloco or not linhas.separa(current_merged, b2))):
                        new_x1 = min(current_merged.x1, b2.x1)
                        new_y1 = min(current_merged.y1, b2.y1)
                        new_x2 = max(current_merged.x2, b2.x2)
                        new_y2 = max(current_merged.y2, b2.y2)

                        current_merged.x1 = new_x1
                        current_merged.y1 = new_y1
                        current_merged.x2 = new_x2
                        current_merged.y2 = new_y2
                        # Basta um dos dois ter vindo de dentro da moldura: o
                        # pingo e o corpo do 'i' são o mesmo caractere, e a
                        # caixa fundida está onde os dois estavam.
                        current_merged.moldura = (current_merged.moldura
                                                  or getattr(b2, "moldura", False))

                        used_indices.add(j)
                        merged_something = True
                        break

            merged_boxes.append(current_merged)

        return merged_boxes

    #: O corte manual procura o vale só no miolo do box: perto da borda todo
    #: perfil de tinta desce, e cortar ali devolve uma lasca em vez de um
    #: caractere. É a fração descartada de **cada** ponta. Medido nos 5.747
    #: pares descritos em `split_box`, tem platô entre 0,10 e 0,20 (0,3% de eixo
    #: errado) e piora a partir de 0,25 (0,6%).
    MARGEM_DO_CORTE = 0.15

    #: Fundura mínima para o vale mandar no lugar da geometria. A população
    #: medida é **insensível** a este número — de 0,00 a 0,50 o resultado não
    #: muda —, porque par de caracteres vizinhos sempre tem vale de verdade. Ele
    #: existe para o caso que a medição não tem: o box sem vale nenhum (um glifo
    #: só, um box vazio), onde a resposta certa é "não sei, corte no meio".
    MIN_FUNDURA_DO_VALE = 0.25

    @staticmethod
    def _vale_mais_fundo(perfil: np.ndarray, margem: float):
        """
        `(posição, fundura)` do vale interno mais nítido de um perfil de tinta.

        **A fundura é medida contra o menor dos dois picos que ladeiam o vale**,
        e é isso que distingue um vale de uma descida. Num box com 'ba' o perfil
        por linha *cai* na faixa do ascendente do 'b' — pouca tinta lá em cima,
        muita embaixo, onde estão as duas letras. Comparado com o pico geral
        aquilo pontua como vale fundo; comparado com o pico *de cima*, que é o
        próprio ascendente, pontua zero, que é o que ele é.

        Devolve `None` quando não há vale interno — perfil curto demais, sem
        tinta, ou monotônico.
        """
        perfil = np.asarray(perfil, dtype=float)
        n = len(perfil)
        if n < 3:
            return None

        ini = max(1, int(round(n * margem)))
        fim = n - ini
        if fim <= ini:
            return None

        # Pico acumulado de cada lado: `pico_esq[i]` é o máximo de tudo até `i`,
        # `pico_dir[i]` o de tudo a partir de `i`. Com eles o vale largo sai de
        # graça — o flanco de uma posição no meio do vão ainda é o pico da letra.
        pico_esq = np.maximum.accumulate(perfil)
        pico_dir = np.maximum.accumulate(perfil[::-1])[::-1]

        pos = np.arange(ini, fim)
        flanco = np.minimum(pico_esq[pos - 1], pico_dir[pos + 1])
        fundura = np.where(flanco > 0, 1.0 - perfil[pos] / np.maximum(flanco, 1e-9), 0.0)

        melhor = float(fundura.max())
        if melhor <= 0:
            return None
        # Empate resolve pelo mais central: num vão de várias colunas todas
        # empatam em zero de tinta, e o meio do vão é o corte que o olho espera.
        centro = (n - 1) / 2.0
        escolhida = min(pos[fundura >= melhor - 1e-9], key=lambda p: abs(p - centro))
        return int(escolhida), melhor

    @staticmethod
    def split_box(box: BoxEntry, imagem_cinza: np.ndarray = None) -> List[BoxEntry]:
        """
        Divide um box em dois, **no vão entre os glifos**. Char vazio nos dois.

        **A regra antiga era a proporção do box, e ela erra o eixo em 9,3% dos
        casos.** "Mais largo que alto corta em X, senão em Y, sempre no meio":
        num box com 'it', 'is', 'ba' ou 'll' — letra alta ao lado de letra baixa
        — a caixa sai mais alta que larga, e o Ctrl+D devolvia as duas metades
        *uma embaixo da outra*. Era o defeito relatado, e ele tem nome: as letras
        estreitas e altas do inglês corrido.

        **O corte é sempre lado a lado, ao longo da leitura** (2026-11-09, a
        pedido do usuário: "a divisão horizontal não faz sentido no nosso
        programa"). Quem divide um box divide letras coladas; duas linhas
        coladas num box são do `dividir_linhas_coladas`, na geração. No box
        girado (F8.1, 90° ou 270°), ao longo da leitura é o eixo y da imagem.

        **O lugar do corte é onde a tinta abre**: o vale mais nítido do perfil
        de tinta ao longo da leitura (`_vale_mais_fundo`); sem imagem, ou sem
        vale, o meio.

        **Até aqui o eixo era escolhido pelo vale mais fundo dos dois** (F4.7,
        que já tinha trocado a proporção do box por isso), e o acento perdia
        o corte: entre o acento do `í` e a haste há sempre um vão horizontal
        limpo, e o Ctrl+D em `aí` de `saída` devolvia o acento por cima e o
        resto embaixo. Medido unindo cada par de vizinhos num box só — que é o
        box que o usuário manda dividir —, com "corte bom" a menos de 10% da
        largura do box do vão verdadeiro:

            pares                                   antes              agora
                                             eixo errado  bom   eixo errado  bom
            11 páginas rotuladas (n=12.414)      0,3%   99,5%      0,0%   99,7%
              com pingo ou acento (n=1.178)      1,1%   98,2%      0,0%   99,3%
            acentuados do português (n=768)     62,2%   33,9%      0,0%   79,8%

        A última linha são 32 palavras acentuadas em quatro fontes serifadas,
        com as letras encostadas de 2 a 4 px como no scan. Com 2 px o corte
        acerta 94%; com 4 px, 62%, porque o miolo do `o`, do `a` e do `e`
        também é vale no perfil e compete com a junção. Tirar o acento do
        perfil foi medido e piora (75,7%): o acento é o que enche o vale falso
        do miolo.

        **A régua que siga o contorno foi medida e não paga** (2026-11-09). Três
        tentativas, nas mesmas populações:

            regra                              páginas  c/ pingo  acent. 2-4 px
            vale do perfil (esta)                99,7%    99,3%      79,8%
            costura de menor tinta, binária      99,7%    98,8%      82,3%
            costura pela tinta em cinza          99,7%    98,9%      78,4%
            a rede escolhe entre os vales          —        —        57,4%

        A costura (caminho de cima a baixo, um passo lateral por linha, de
        menor tinta; o corte no meio entre a tinta de cada lado) só ganha com 3
        e 4 px de sobreposição, que nas páginas rotuladas não aparece, e perde
        cinco pares com pingo. Ela falha pelo mesmo motivo do perfil: na
        serifada o traço horizontal é um fio, e a costura atravessa o arco do
        `m` e o miolo do `o` tão barata quanto a junção. A rede, perguntada
        pela menor confiança das duas metades, erra até com vão limpo (66% no
        aperto 0): ela lê lasca de letra como `l`, `i` ou `r` com confiança
        alta, que é o que a F1.1 já tinha visto.

        A binarização é a do **recorte**, com Otsu, e não a da página: sai igual
        e poupa binarizar a folha inteira a cada Ctrl+D.

        As metades herdam o ângulo (F8.1) e a polaridade (F10): quem parte um
        box de rótulo vertical — ou de tarja preta — em dois quer dois pedaços
        do mesmo rótulo, não dois boxes normais.
        """
        x1, y1, x2, y2 = box.x1, box.y1, box.x2, box.y2
        angulo = getattr(box, "angulo", 0)
        neg = getattr(box, "negativo", False)
        # O rótulo girado (F8.1) é lido de cima para baixo: ao longo da
        # leitura, na imagem, é o eixo y.
        girado = angulo in (90, 270)
        # Menos de 2 px ao longo da leitura não se parte: sairia um box de largura
        # zero. Volta o box inteiro, sem levantar (RG-05b, R-54) — o AbbyChessCraft
        # também chama esta função.
        if ((y2 - y1) if girado else (x2 - x1)) < 2:
            return [box]

        def partir(corte):
            if girado:
                return [BoxEntry("", x1, y1, x2, corte, angulo=angulo, negativo=neg),
                        BoxEntry("", x1, corte, x2, y2, angulo=angulo, negativo=neg)]
            return [BoxEntry("", x1, y1, corte, y2, angulo=angulo, negativo=neg),
                    BoxEntry("", corte, y1, x2, y2, angulo=angulo, negativo=neg)]

        inicio = y1 if girado else x1
        tinta = BoxService._tinta_do_box(box, imagem_cinza)
        if tinta is not None:
            perfil = (tinta.sum(axis=1) if girado else tinta.sum(axis=0))
            vale = BoxService._vale_mais_fundo(perfil, BoxService.MARGEM_DO_CORTE)
            if vale and vale[1] >= BoxService.MIN_FUNDURA_DO_VALE:
                return partir(inicio + vale[0])

        # Sem imagem ou sem vão: o meio, ao longo da leitura.
        return partir((inicio + (y2 if girado else x2)) // 2)

    @staticmethod
    def _tinta_do_box(box: BoxEntry, imagem_cinza: np.ndarray):
        """Máscara booleana da tinta dentro do box, ou `None` se não der."""
        if imagem_cinza is None:
            return None
        recorte = imagem_cinza[max(0, box.y1):box.y2, max(0, box.x1):box.x2]
        if recorte.size == 0 or min(recorte.shape[:2]) < 3:
            return None
        if getattr(box, "negativo", False):
            # Tarja preta (F10): sem positivar, o perfil mediria o fundo e o
            # vale cairia no meio da letra em vez de no vão entre duas.
            recorte = negativo.positivar(recorte)
        # Otsu e não "auto": recorte de caractere é bimodal por construção, e o
        # `auto` cairia no adaptativo — que numa área do tamanho de duas letras
        # não tem vizinhança suficiente para estimar fundo nenhum.
        return preprocess.binarize(recorte, "otsu") > 0

    @staticmethod
    def clamp_box(box: BoxEntry, max_w: int, max_h: int) -> BoxEntry:
        """Garante que as coordenadas do box fiquem dentro dos limites da imagem.

        Por `replace`, e não por construtor campo a campo (RG-05b, R-54): o
        construtor perdia `margem` e `moldura`, e o canvas, que passa a limitar o
        box à página a cada arrasto, os apagaria.
        """
        return replace(box, x1=max(0, box.x1), y1=max(0, box.y1),
                       x2=min(max_w, box.x2), y2=min(max_h, box.y2))
