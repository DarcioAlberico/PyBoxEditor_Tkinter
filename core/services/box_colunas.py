"""
As colunas da página: a mobília e a tabela reconhecidas, os blocos e os vãos, a calha achada
pelos blocos, as colunas de texto e as faixas transversais, e os boxes agrupados em linhas e
em colunas.

Saiu de `core/services/box_service.py` na PD-35, como mixin que `BoxService` herda: os métodos
continuam estáticos, com os mesmos nomes, e chamam uns aos outros por `BoxService.x(...)`, como
antes. É o que faz o `monkeypatch` na classe (nos testes daqui e nos do AbbyChessCraft) valer
para quem chama. O nome `BoxService` chega a este módulo pelo `box_service`, logo depois de a
classe ser montada; o `TYPE_CHECKING` abaixo existe só para o leitor e o ruff.
"""

from typing import TYPE_CHECKING, List, Optional, Tuple

import numpy as np

from core.box_model import BoxEntry

if TYPE_CHECKING:
    from core.services.box_service import BoxService


class _ColunasMixin:
    """Os métodos de `BoxService` deste módulo (a classe os herda)."""

    @staticmethod
    def _e_mobilia(linha: List[BoxEntry], x_min: int, x_max: int,
                   y_min: Optional[int] = None, y_max: Optional[int] = None,
                   isolada: bool = False) -> bool:
        """Linha centrada no texto que é compacta — título corrente, número de
        página, título de seção — ou que está na margem de cima ou de baixo
        do bloco (`MOBILIA_MARGEM`) **e isolada** das vizinhas, como o
        cabeçalho corrente e a legenda de uma tabela. Julgada pelo maior grupo
        de caixas da banda (`_nucleo_da_banda`). Sem `y_min`/`y_max` só vale
        a compacta."""
        nucleo = BoxService._nucleo_da_banda(linha)
        largura = max(1, x_max - x_min)
        inicio = min(b.x1 for b in nucleo)
        fim = max(b.x2 for b in nucleo)
        centrada = abs((inicio + fim) / 2 - (x_min + x_max) / 2) \
            < largura * BoxService.MOBILIA_DESVIO
        if not centrada:
            return False
        if (fim - inicio) < largura * BoxService.MOBILIA_LARGURA:
            return True
        if y_min is None or y_max is None or not isolada:
            return False
        margem = (y_max - y_min) * BoxService.MOBILIA_MARGEM
        topo = min(b.y1 for b in nucleo)
        base = max(b.y2 for b in nucleo)
        return base <= y_min + margem or topo >= y_max - margem

    #: A partir de quantas linhas a página pode desprezar uma delas na calha.
    #:
    #: **Uma linha de cinco é 20% da página, e aí a tolerância inventa calha.**
    #: Medido no recorte de página real do `test_f16_colunas` — cinco linhas,
    #: duas colunas —, tolerar uma abre uma terceira faixa onde a contagem
    #: mínima é 1: o vão entre duas palavras que calham de se alinhar em cinco
    #: linhas seguidas. Na página inteira isso não acontece, porque nenhum x
    #: central sobrevive a quarenta linhas de texto justificado.
    #:
    #: O limiar fica no vão entre o falso e o verdadeiro: 2,4× acima do recorte
    #: de 5 linhas e 1,25× abaixo da **menor** página de prosa medida — 15
    #: linhas no Nunn, contra 23 no Aagaard e 30 no Darcy Lima. Abaixo dele vale
    #: a régua de antes, nenhuma linha tolerada, que é o lado seguro do erro.
    LINHAS_PARA_TOLERAR = 12

    @staticmethod
    def _linhas_por_x(linhas: List[List[BoxEntry]], x_min: int,
                      largura: int) -> np.ndarray:
        """
        Quantas linhas de texto cobrem cada x.

        **O que marca é a união dos boxes da linha, e não a caixa que a
        envolve.** Numa página de duas colunas a banda da `_linhas` recolhe a
        linha da esquerda e a da direita juntas, porque estão na mesma altura;
        envolvê-las numa caixa só encheria a calha, que é exatamente o vão que
        se quer enxergar vazio.
        """
        conta = np.zeros(largura + 2, dtype=np.int32)
        for linha in linhas:
            desta = np.zeros(largura + 2, dtype=bool)
            for b in linha:
                desta[max(0, b.x1 - x_min):max(0, b.x2 - x_min) + 1] = True
            conta += desta
        return conta

    #: Folga vertical, em passos medianos entre bandas, que separa dois blocos
    #: da página (PD-04). O passo é de topo a topo, e a folga é do pé de uma
    #: banda ao topo da seguinte: entre duas linhas do mesmo parágrafo ela é
    #: o entrelinha, cerca de 0,4 passo; acima de um título de seção ou do
    #: quadro «Scoring» ela passa de um passo inteiro.
    FOLGA_ENTRE_BLOCOS = 0.8

    #: Largura mínima da tinta de cada coluna achada pelos blocos, em frações
    #: da largura do texto (PD-04). A coluna de prosa ocupa quase meia página
    #: — 0,45 a 0,48 no Nunn e no Yusupov —, e a coluna de uma tabela de
    #: lances, não: no Rubinstein a partida é impressa em duas colunas
    #: (brancas | pretas) de ~0,2 cada entre dois parágrafos de largura
    #: inteira, e lida como duas colunas de texto ela saía com os lances das
    #: brancas todos antes dos das pretas. Sem esta trava foram 166 páginas
    #: do Rubinstein e 11 do Darcy Lima e do Seirawan, que são de coluna
    #: única.
    COLUNA_DE_TEXTO = 0.35
    #: E as colunas de texto **encostam nas margens**: a primeira começa a
    #: menos disto (em frações da largura) da margem esquerda do texto, e a
    #: última acaba a menos disto da direita. A tabela de lances do Rubinstein
    #: começa recuada, e com várias tabelas na página a tinta somada passava
    #: da largura mínima.
    COLUNA_NA_MARGEM = 0.08
    #: E a calha fica perto do meio do texto: a mais de isto do centro ela é
    #: o vão que o diagrama deixou no texto que o contorna (Darcy Lima, p.
    #: 182: 0,36). No Nunn e no Yusupov ela fica entre 0,46 e 0,53.
    CALHA_FORA_DO_MEIO = 0.08

    #: Duas faixas em que a estreita tem tinta de menos disto da larga, e
    #: cujas linhas casam fileira a fileira com as da outra, são uma tabela
    #: sem moldura e não duas colunas (PD-05): o glossário de símbolos do
    #: Darcy Lima (0,20) e do Attacking Manual (0,27), o quadro de torneios e
    #: a tabela de lances do Rubinstein (0,33–0,34), os títulos de lance
    #: pendurados do Seirawan (0,15). Lidas como colunas, saíam todos os
    #: símbolos e depois todas as descrições. A coluna de texto mais desigual
    #: do corpus — as soluções do Yusupov — fica acima de 0,5; de 0,40 a 0,45
    #: estão as grades de diagramas com legenda, onde nenhuma das leituras
    #: serve, e elas ficam como estavam. O corte é a ponta de baixo desse vão.
    TABELA_RAZAO = 0.40
    #: Fração das linhas da faixa estreita com uma caixa da outra na mesma
    #: altura: 0,65 a 0,98 nas tabelas medidas.
    TABELA_PAR = 0.5
    #: Abaixo disto a faixa estreita não prova nada (título solto, rodapé).
    TABELA_LINHAS = 5

    @staticmethod
    def _e_tabela(boxes: List[BoxEntry], faixas: List[Tuple[int, int]]) -> bool:
        """As duas faixas são as duas casas de uma tabela. Ver `TABELA_RAZAO`."""
        if len(faixas) != 2:
            return False
        meio = (faixas[0][1] + faixas[1][0]) / 2
        lados = ([b for b in boxes if (b.x1 + b.x2) / 2 < meio],
                 [b for b in boxes if (b.x1 + b.x2) / 2 >= meio])
        if not all(lados):
            return False
        tintas = [max(b.x2 for b in lado) - min(b.x1 for b in lado) for lado in lados]
        estreita = 0 if tintas[0] <= tintas[1] else 1
        if tintas[estreita] >= tintas[1 - estreita] * BoxService.TABELA_RAZAO:
            return False
        linhas = BoxService._linhas(lados[estreita])
        if len(linhas) < BoxService.TABELA_LINHAS:
            return False
        outra = lados[1 - estreita]
        com_par = sum(1 for linha in linhas
                      if any(o.y1 < max(b.y2 for b in linha)
                             and o.y2 > min(b.y1 for b in linha) for o in outra))
        return com_par >= len(linhas) * BoxService.TABELA_PAR

    #: Fileiras mínimas do bloco que serve de semente da calha. Na página 355
    #: do Rubinstein um parágrafo de cinco linhas tinha um espaço entre
    #: palavras alinhado por acaso, de 31 px, e as quatro tabelas de lances
    #: da página — de vão largo no meio — o confirmavam. O menor bloco de
    #: duas colunas que precisou servir de semente tem sete (Yusupov, p. 151).
    FILEIRAS_DA_SEMENTE = 6

    @staticmethod
    def _blocos(linhas: List[List[BoxEntry]]) -> List[List[List[BoxEntry]]]:
        """As bandas, de cima para baixo, cortadas onde a folga vertical passa
        de `FOLGA_ENTRE_BLOCOS` passos medianos."""
        if not linhas:
            return []
        bandas = sorted(linhas, key=lambda banda: min(b.y1 for b in banda))
        topos = [min(b.y1 for b in banda) for banda in bandas]
        passos = sorted(b - a for a, b in zip(topos, topos[1:]) if b > a)
        passo = passos[len(passos) // 2] if passos else 0
        blocos = [[bandas[0]]]
        pe = max(b.y2 for b in bandas[0])
        for banda, topo in zip(bandas[1:], topos[1:]):
            if passo and topo - pe > passo * BoxService.FOLGA_ENTRE_BLOCOS:
                blocos.append([])
            blocos[-1].append(banda)
            pe = max(pe, max(b.y2 for b in banda))
        return blocos

    @staticmethod
    def _vaos(livre: np.ndarray, minimo: int) -> List[Tuple[int, int]]:
        """Os vãos de `livre` com pelo menos `minimo` px, fechados dos dois
        lados por algo ocupado: o vão que encosta na margem não é calha."""
        cortes, inicio = [], None
        for i, vago in enumerate(livre):
            if vago:
                if inicio is None:
                    inicio = i
            else:
                if inicio is not None and inicio > 0 and i - inicio >= minimo:
                    cortes.append((inicio, i))
                inicio = None
        return cortes

    @staticmethod
    def _calha_por_blocos(linhas: List[List[BoxEntry]], x_min: int,
                          largura: int, minimo: int
                          ) -> Tuple[List[Tuple[int, int]], List[List[BoxEntry]]]:
        """
        (cortes, bandas transversais): a calha das colunas que um bloco de
        largura inteira interrompe, e as bandas dos blocos que a atravessam
        (PD-04).

        **Várias linhas atravessando a calha a apagam, mesmo sendo de um
        bloco só.** A F70 tolera uma, e a mobília (d1c0b22) tira da conta o
        título centrado e o número da página. Sobravam os blocos de largura
        inteira que não são mobília: no Nunn, o título de seção com o sumário
        dele no meio da página (pp. 128, 202, 210: duas colunas em cima, cinco
        linhas de lado a lado, duas colunas embaixo); no Yusupov, o quadro
        «Scoring» e o parágrafo em itálico no fim de todo capítulo, embaixo
        das duas colunas das soluções. A página saía intercalada.

        A calha sai do **maior** bloco, e cada um dos outros, do maior para o
        menor, entra se ainda deixar um vão de `minimo` px no lugar dela; o
        que não deixa é bloco transversal e fica fora da conta. A conta é sem
        tolerância nenhuma, porque o bloco já separou quem atravessa. Só vale
        quando as linhas que respeitam a calha são pelo menos
        `LINHAS_PARA_TOLERAR` e mais que as que a atravessam: a página de
        coluna única não passa, porque o bloco de prosa justificada não deixa
        vão no meio, e um vão de três linhas não soma doze.

        **Transversal é só o bloco que esta conta rejeitou.** A primeira versão
        chamava de transversal, na ordem de leitura, todo bloco menor com uma
        caixa dentro da calha, e mexia em páginas que a régua da F70 já lia
        certo: no Nunn, as três primeiras linhas das duas colunas, apartadas do
        resto por um diagrama, saíam como uma linha de lado a lado.
        """
        blocos = sorted(BoxService._blocos(linhas), key=len, reverse=True)
        if len(blocos) < 2:
            return [], []

        def livre_de(bloco):
            return BoxService._linhas_por_x(bloco, x_min, largura) == 0

        livres = [livre_de(bloco) for bloco in blocos]
        por_vao = []
        # Todo bloco serve de semente, do maior para o menor: na página 151
        # do Yusupov o maior é o de baixo, o quadro «Scoring», que não tem
        # calha. E cada vão da semente é julgado sozinho: o vão ao lado da
        # orelha do capítulo, na margem, nenhum bloco atravessa — e ele não
        # pode servir de prova de que o quadro respeita a calha do meio.
        for semente, (inicial, livre_inicial) in enumerate(zip(blocos, livres)):
            if len(inicial) < BoxService.FILEIRAS_DA_SEMENTE:
                break
            for inicio, fim in BoxService._vaos(livre_inicial, minimo):
                livre = np.zeros_like(livre_inicial)
                livre[inicio:fim] = True
                dentro, fora, aceitos = len(inicial), [], [inicial]
                for k, (bloco, desse) in enumerate(zip(blocos, livres)):
                    if k == semente:
                        continue
                    junto = livre & desse
                    if BoxService._vaos(junto, minimo):
                        livre, dentro = junto, dentro + len(bloco)
                        aceitos.append(bloco)
                    else:
                        fora.extend(bloco)
                vaos = BoxService._vaos(livre, minimo)
                if (BoxService.LINHAS_PARA_TOLERAR <= dentro
                        and 0 < len(fora) < dentro
                        and BoxService._colunas_de_texto(aceitos, vaos, x_min,
                                                         largura)):
                    por_vao.append((dentro, semente, vaos, fora))
        # Fica a calha que mais linhas respeitam, da primeira semente que a
        # deu. Na página 128 do Nunn a coluna da direita do bloco de baixo é
        # um diagrama e duas linhas, e um espaço entre palavras alinhado nelas
        # é vão de 16 px que o bloco de cima atravessa; a calha de verdade o
        # bloco de cima respeita.
        if not por_vao:
            return [], []
        melhor = max(dentro for dentro, *_ in por_vao)
        primeira = min(semente for dentro, semente, *_ in por_vao
                       if dentro == melhor)
        cortes, transversais, vistas = [], [], set()
        for dentro, semente, vaos, fora in por_vao:
            if dentro != melhor or semente != primeira:
                continue
            cortes.extend(vaos)
            for banda in fora:
                if id(banda) not in vistas:
                    vistas.add(id(banda))
                    transversais.append(banda)
        return sorted(cortes), transversais

    @staticmethod
    def _colunas_de_texto(blocos: List[List[List[BoxEntry]]],
                          vaos: List[Tuple[int, int]], x_min: int,
                          largura: int) -> bool:
        """As colunas entre os `vaos` são de texto, e não de tabela: cada uma
        com tinta de `COLUNA_DE_TEXTO` da largura, a primeira e a última
        encostadas nas margens (`COLUNA_NA_MARGEM`), um terço das fileiras
        começando na margem, e a calha única perto do meio
        (`CALHA_FORA_DO_MEIO`)."""
        if len(vaos) == 1:
            meio = sum(vaos[0]) / 2 / max(1, largura)
            if abs(meio - 0.5) > BoxService.CALHA_FORA_DO_MEIO:
                return False
        cortes = [0] + [v for vao in vaos for v in vao] + [largura + 1]
        # O bloco de uma linha não conta para a margem: o número da página no
        # canto, embaixo da última tabela de lances do Rubinstein (p. 24),
        # alcançava a margem que a tabela não alcança.
        caixas = [b for bloco in blocos if len(bloco) > 1
                  for banda in bloco for b in banda]
        margem = largura * BoxService.COLUNA_NA_MARGEM
        extensoes = []
        for inicio, fim in zip(cortes[::2], cortes[1::2]):
            desta = [b for b in caixas
                     if inicio <= (b.x1 + b.x2) / 2 - x_min <= fim]
            if not desta:
                return False
            extensoes.append((min(b.x1 for b in desta) - x_min,
                              max(b.x2 for b in desta) - x_min))
            if extensoes[-1][1] - extensoes[-1][0] < largura * BoxService.COLUNA_DE_TEXTO:
                return False
        if extensoes[0][0] > margem or extensoes[-1][1] < largura - margem:
            return False
        # E a margem é também de fileira: um terço delas começa na margem
        # esquerda. Na página 203 do Rubinstein a semente eram os rótulos do
        # tabuleiro (nove fileiras a 0,22 da margem) e um parágrafo de três
        # linhas, com um espaço entre palavras alinhado com eles, completava as
        # margens; ali são 2 de 17 fileiras. A coluna de texto que mais recua
        # — as soluções do Yusupov, com título centrado e lance recuado — tem
        # 12 de 26.
        bandas = [banda for bloco in blocos if len(bloco) > 1 for banda in bloco]
        na_margem = sum(1 for banda in bandas
                        if min(b.x1 for b in banda) - x_min <= margem)
        return 3 * na_margem >= len(bandas)

    @staticmethod
    def detectar_colunas(boxes: List[BoxEntry],
                         calha_minima: int = None) -> List[Tuple[int, int]]:
        """As faixas de coluna; ver `_colunas_e_transversais`."""
        return BoxService._colunas_e_transversais(boxes, calha_minima)[0]

    @staticmethod
    def detectar_colunas_e_transversais(boxes: List[BoxEntry]
                                        ) -> Tuple[List[Tuple[int, int]],
                                                   List[List[BoxEntry]]]:
        """As faixas de coluna e os elementos transversais, a detecção que
        `sort_boxes_reading_order` faz: quem já a fez passa o resultado
        (`deteccao=`) e a ordenação dos mesmos boxes não a refaz. É a parte
        mais cara da ordem de leitura (~20 ms numa página de 1.500 boxes)."""
        return BoxService._colunas_e_transversais(boxes)

    @staticmethod
    def _colunas_e_transversais(boxes: List[BoxEntry], calha_minima: int = None
                                ) -> Tuple[List[Tuple[int, int]],
                                           List[List[BoxEntry]]]:
        """
        Faixas horizontais de coluna, em ordem de leitura.

        Projeta a ocupação dos boxes no eixo X e procura vãos verticais sem
        conteúdo nenhum. Usa os boxes, não os pixels: o vão que interessa é
        onde não há *caractere*, e assim funciona igual para página escaneada
        e para imagem já limpa.

        **A projeção conta linhas, e não boxes** (F70). Como OR, ela dava a
        calha por inexistente assim que **um** caractere caía dentro dela — e o
        cabeçalho corrente centralizado cai. Contando linhas, o cabeçalho é uma
        só e passa por `LINHAS_NA_CALHA`, enquanto o miolo de uma página de
        coluna única é coberto por todas as quarenta: o espaço entre palavras do
        texto justificado cai num x diferente a cada linha, e nenhum x central
        sobrevive à conta.

        O limiar é relativo à largura mediana de caractere — uma calha de
        verdade é muito mais larga que o espaço entre palavras. Fixar a busca
        numa faixa central (como faz o DocuVision, 42%–58% da largura) só acha
        duas colunas simétricas; aqui a calha pode estar em qualquer posição, e
        podem ser mais de duas.

        **Achar o vão não basta: a faixa que ele deixa tem de ser uma coluna**
        (F61). O vão entre o título e o número da página de um sumário é largo,
        e tratá-lo como calha faz o livro sair com os títulos todos juntos e os
        números todos juntos. Quem passa é a faixa larga o bastante para ter
        texto dentro; a estreita se funde à vizinha — nenhum box se perde.
        """
        if not boxes:
            return [], []

        # **A tabela não entra na projeção.** As caixas de dentro de uma
        # moldura (F71) são lidas célula a célula, por `livro._tabela_da_pagina`;
        # na projeção elas são treze linhas atravessando a calha — a tabela da
        # página 236 do Nunn ocupa a largura inteira — e a página de duas
        # colunas embaixo dela saía intercalada. Quando tudo é moldura, fica
        # tudo: alguma projeção tem de haver.
        sem_moldura = [b for b in boxes if not getattr(b, "moldura", False)]
        if sem_moldura:
            boxes = sem_moldura

        x_min = min(b.x1 for b in boxes)
        x_max = max(b.x2 for b in boxes)
        largura = x_max - x_min
        if largura <= 1:
            return [(x_min, x_max)], []

        linhas = BoxService._linhas(boxes)
        tolerado = (BoxService.LINHAS_NA_CALHA
                    if len(linhas) >= BoxService.LINHAS_PARA_TOLERAR else 0)
        # A tolerância continua contada sobre todas as linhas; só a projeção
        # deixa a mobília de fora. Ver `MOBILIA_LARGURA`.
        y_min = min(b.y1 for b in boxes)
        y_max = max(b.y2 for b in boxes)
        isoladas = BoxService._bandas_isoladas(linhas)
        contadas = [linha for linha in linhas
                    if not BoxService._e_mobilia(linha, x_min, x_max, y_min, y_max,
                                                 isolada=id(linha) in isoladas)]
        if len(contadas) < BoxService.LINHAS_PARA_TOLERAR:
            # Poucas linhas na projeção não provam nada: a folha de rosto do
            # Seirawan, toda de mobília, ficava com duas ou três linhas
            # contadas e os vãos entre as palavras delas viravam calha. Com
            # menos que o piso da F70, conta-se tudo, como antes.
            contadas = linhas
        livre = BoxService._linhas_por_x(contadas, x_min, largura) <= tolerado

        calha_automatica = calha_minima is None
        if calha_minima is None:
            larguras = sorted(b.x2 - b.x1 for b in boxes)
            mediana = larguras[len(larguras) // 2] or 1
            calha_minima = max(int(mediana * BoxService.CALHA_EM_CARACTERES),
                               int(largura * BoxService.CALHA_DA_PAGINA), 4)

        cortes = []
        inicio = None
        for i, vago in enumerate(livre):
            if vago:
                if inicio is None:
                    inicio = i
            else:
                # **O vão que encosta na margem esquerda não é calha.** Com o OR
                # ele não tinha como existir — algum box começa em `x_min` por
                # definição —, mas a tolerância o cria na página em que só o
                # cabeçalho alcança a margem. Abrir faixa ali deixaria os boxes
                # dele fora de toda coluna, e o `_por_colunas` os despeja no fim
                # da página.
                if (inicio is not None and inicio > 0
                        and i - inicio >= calha_minima):
                    cortes.append((inicio, i))
                inicio = None

        if (not cortes and calha_automatica
                and len(linhas) >= BoxService.LINHAS_PARA_TOLERAR):
            # Páginas escaneadas podem ter duas colunas legítimas separadas
            # por menos de uma largura de caractere. Só relaxa a régua quando
            # há linhas suficientes para confirmar uma calha real.
            larguras = sorted(b.x2 - b.x1 for b in boxes)
            mediana = larguras[len(larguras) // 2] or 1
            calha_adaptada = max(int(mediana * 0.55),
                                 int(largura * 0.006), 4)
            if calha_adaptada < calha_minima:
                adaptados = BoxService._vaos(livre, calha_adaptada)
                # **A calha estreita só vale entre colunas de texto** (PD-05).
                # Com 0,55 caractere, um espaço entre palavras de 16 px alinhado
                # no texto justificado do Seirawan passava, e a página de coluna
                # única saía com uma "coluna" de 10% da largura — o começo de
                # cada linha lido antes de todo o resto. Medido: 19 páginas do
                # Seirawan e 31 do Rubinstein. A calha de 13 px do Yusupov
                # separa duas colunas de quase meia página cada.
                if adaptados and all(
                        fim - ini >= largura * BoxService.COLUNA_DE_TEXTO
                        for ini, fim in BoxService._faixas_dos_cortes(
                            adaptados, x_min, x_max, largura)):
                    cortes.extend(adaptados)

        faixas = (BoxService._faixas_dos_cortes(cortes, x_min, x_max, largura)
                  if cortes else [(x_min, x_max)])
        transversais: List[List[BoxEntry]] = []
        if (len(faixas) == 1 and calha_automatica
                and len(contadas) >= BoxService.LINHAS_PARA_TOLERAR):
            # Uma coluna só pode ser um bloco de largura inteira apagando a
            # calha (PD-04). Depois das faixas, e não dos cortes: o vão ao lado
            # da orelha do capítulo, na margem, é corte e se funde, e a página
            # saía de uma coluna com cortes na mão.
            por_blocos, de_lado = BoxService._calha_por_blocos(
                contadas, x_min, largura, calha_minima)
            if por_blocos:
                faixas = BoxService._faixas_dos_cortes(por_blocos, x_min, x_max,
                                                       largura)
                if len(faixas) > 1:
                    transversais = de_lado
        if calha_automatica and BoxService._e_tabela(boxes, faixas):
            return [(x_min, x_max)], []
        return faixas, transversais

    @staticmethod
    def _faixas_dos_cortes(cortes: List[Tuple[int, int]], x_min: int, x_max: int,
                           largura: int) -> List[Tuple[int, int]]:
        """As faixas de coluna entre os cortes (relativos a `x_min`)."""
        # **O vão que é metade da calha não é calha.** Onde a coluna tem duas
        # linhas — a da direita da página 236 do Nunn, que é um diagrama e
        # duas linhas —, um espaço entre palavras alinhado nas duas passa pela
        # tolerância e abre um terceiro corte de 13 px ao lado da calha de
        # 100. As calhas de uma página têm a mesma largura; o espaço entre
        # palavras tem a metade da menor delas, ou menos.
        maior = max(fim - ini for ini, fim in cortes)
        cortes = [(ini, fim) for ini, fim in cortes
                  if (fim - ini) * BoxService.CALHA_FRACAO_DA_MAIOR >= maior]

        faixas = []
        anterior = 0
        for ini, fim in cortes:
            if ini > anterior:
                faixas.append((x_min + anterior, x_min + ini - 1))
            anterior = fim
        if anterior <= largura:
            faixas.append((x_min + anterior, x_max))

        faixas = [f for f in faixas if f[1] > f[0]] or [(x_min, x_max)]
        return BoxService._fundir_faixas_estreitas(faixas, largura)

    @staticmethod
    def _fundir_faixas_estreitas(faixas: List[Tuple[int, int]],
                                 largura: int) -> List[Tuple[int, int]]:
        """
        Funde na vizinha toda faixa estreita demais para ser coluna.

        Funde, e não descarta: a faixa é o critério de quem entra em qual
        coluna, e uma faixa a menos seria um punhado de boxes lidos no fim da
        página, fora de ordem. Some pela calha **mais estreita** das duas ao
        redor, que é a que menos afirma separação.
        """
        minima = largura * BoxService.COLUNA_MINIMA
        faixas = list(faixas)
        while len(faixas) > 1:
            i = min(range(len(faixas)), key=lambda j: faixas[j][1] - faixas[j][0])
            if faixas[i][1] - faixas[i][0] >= minima:
                break
            esquerda = faixas[i][0] - faixas[i - 1][1] if i else None
            direita = (faixas[i + 1][0] - faixas[i][1]
                       if i + 1 < len(faixas) else None)
            if direita is None or (esquerda is not None and esquerda <= direita):
                faixas[i - 1:i + 1] = [(faixas[i - 1][0], faixas[i][1])]
            else:
                faixas[i:i + 2] = [(faixas[i][0], faixas[i + 1][1])]
        return faixas

    #: O vão, em alturas medianas de caractere, abaixo de uma banda só de
    #: caixas curtas a partir do qual a caixa seguinte já é outra linha. A aspa
    #: que abre a linha tem o fundo **abaixo** do topo da letra que ela abre
    #: (vão negativo); a fileira de estrelas do *A Estratégia no Xadrez* fica
    #: a 2,85 alturas da linha de baixo (117 px, mediana de 41).
    VAO_ABAIXO_DA_BANDA_CURTA = 0.5
    #: Quantas caixas curtas fazem uma fileira. O cisco de 3 a 10 px no alto da
    #: página também abre banda sem fundo e também engole a linha de baixo, mas
    #: separá-lo muda a ordem em metade das páginas do Yusupov Complete e um
    #: terço das do Rubinstein — é outra medida, e não esta. A fileira de
    #: separação tem dezenas; a aspa e o cisco, uma a três.
    FILEIRA_CURTA_MINIMA = 5

    @staticmethod
    def _linhas(boxes: List[BoxEntry]) -> List[List[BoxEntry]]:
        """
        Agrupa em linhas de texto por sobreposição vertical, de cima para baixo.

        Um box entra na linha corrente se o seu centro vertical não passa do
        fundo médio da linha (com folga de 20% da própria altura); senão abre
        uma linha nova. Dentro da linha a ordem é a de entrada — quem precisa
        delas ordenadas usa `_agrupar_em_linhas`.

        **O fundo médio sai só das caixas altas** (F64). O apóstrofo mora na
        altura de ascendente e a ordenação é por `y1`, então ele chega antes da
        letra que ele segue e **abre a banda sozinho** — com o fundo da banda
        cravado na altura de x, nenhuma letra da linha consegue entrar. Medido
        nas 10 páginas rotuladas, 7 bandas feitas só de caixa curta, todas aspas
        ou apóstrofo, e no livro exportado isso é `White's` saindo `' White s`.

        Enquanto a banda só tiver caixa curta ela não tem fundo, e a próxima
        caixa entra sem discussão — que é o certo: uma aspa não estabelece
        linha de base, e a letra que vem depois dela é da linha dela.

        **Sem discussão, mas não a qualquer distância.** Uma fileira inteira de
        caixas curtas — os `*****` que separam os exercícios do *A Estratégia
        no Xadrez*, uma linha de pontos — também não tem fundo, e a primeira
        caixa da linha de baixo, uma entrelinha inteira abaixo, entrava nela:
        a ordenação por x intercalava as estrelas com os lances (`*e**7*
        *2*1**.♖**e*d**1*`). A aspa encosta na letra que ela abre, e o topo da
        letra fica acima do fundo da aspa; a fileira de separação fica longe.
        Na banda de `FILEIRA_CURTA_MINIMA` caixas curtas ou mais, a caixa cujo
        topo passa do fundo delas por mais de `VAO_ABAIXO_DA_BANDA_CURTA`
        alturas medianas abre outra banda.
        """
        if not boxes:
            return []

        # Tardio de propósito: `leitura_de_linha` importa `notacao`, que importa
        # este módulo. Em tempo de execução tudo já está carregado, e a régua da
        # caixa curta tem de ser **uma** — foi cópia divergente que deixou a
        # F1.5 medir uma coisa e a aplicação fazer outra.
        from core.leitura_de_linha import CAIXA_CURTA

        alturas = sorted(b.y2 - b.y1 for b in boxes)
        curto = (alturas[len(alturas) // 2] or 1) * CAIXA_CURTA

        mediana = alturas[len(alturas) // 2] or 1
        vao_da_curta = mediana * BoxService.VAO_ABAIXO_DA_BANDA_CURTA

        grupos: List[List[BoxEntry]] = []
        atual: List[BoxEntry] = []
        altos: List[int] = []           # os fundos do que já é letra na banda

        for b in sorted(boxes, key=lambda b: b.y1):
            if atual and altos:
                fundo = sum(altos) / len(altos)
                if (b.y1 + b.y2) / 2 > fundo + (b.y2 - b.y1) * 0.2:
                    grupos.append(atual)
                    atual, altos = [], []
            elif (len(atual) >= BoxService.FILEIRA_CURTA_MINIMA
                  and b.y1 > max(a.y2 for a in atual) + vao_da_curta):
                grupos.append(atual)
                atual = []
            atual.append(b)
            if (b.y2 - b.y1) >= curto:
                altos.append(b.y2)

        if atual:
            grupos.append(atual)

        return grupos

    @staticmethod
    def _agrupar_em_linhas(boxes: List[BoxEntry]) -> List[BoxEntry]:
        """
        Ordena por linha de texto: agrupa por sobreposição vertical, linhas de
        cima para baixo, itens da esquerda para a direita dentro da linha.
        """
        final_boxes = []
        for linha in BoxService._linhas(boxes):
            final_boxes.extend(sorted(linha, key=lambda b: b.x1))
        return final_boxes

    @staticmethod
    def _por_colunas(boxes: List[BoxEntry],
                     colunas: List[Tuple[int, int]]) -> List[BoxEntry]:
        """
        Coluna a coluna; dentro de cada uma, linha a linha.

        **Quem cai dentro da calha fica com a faixa mais próxima** (F70), e não
        no fim da página. Antes sobrava: o box que não coubesse em faixa nenhuma
        era despejado depois de tudo, e isso era inofensivo enquanto a calha
        tinha 20 px e nada cabia lá dentro. Com a calha de verdade — 56 px no
        Nunn — quem mora ali é o caractere central do cabeçalho corrente, o
        mesmo que apagava a calha, e ele passava a sair depois da página
        inteira. É a regra que o `livro._coluna_de` já usava para decidir de
        quem a figura é vizinha.
        """
        def da_coluna(b: BoxEntry) -> int:
            cx = (b.x1 + b.x2) / 2
            for i, (x1, x2) in enumerate(colunas):
                if x1 <= cx <= x2:
                    return i
            return min(range(len(colunas)),
                       key=lambda i: min(abs(cx - colunas[i][0]),
                                         abs(cx - colunas[i][1])))

        saida = []
        for i in range(len(colunas)):
            desta = [b for b in boxes if da_coluna(b) == i]
            if desta:
                saida.extend(BoxService._agrupar_em_linhas(desta))
        return saida
