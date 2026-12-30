"""
A geração dos boxes da página: a binarização para segmentar, o ponto escuro e o miolo da moldura
tirados, os boxes antes do descarte e o descarte dos blocos que não são texto, e a largura de
referência e os cortes que o classificador endossa.

Saiu de `core/services/box_service.py` na PD-35, como mixin que `BoxService` herda: os métodos
continuam estáticos, com os mesmos nomes, e chamam uns aos outros por `BoxService.x(...)`, como
antes. É o que faz o `monkeypatch` na classe (nos testes daqui e nos do AbbyChessCraft) valer
para quem chama. O nome `BoxService` chega a este módulo pelo `box_service`, logo depois de a
classe ser montada; o `TYPE_CHECKING` abaixo existe só para o leitor e o ruff.
"""

import itertools
from typing import TYPE_CHECKING, List, Optional, Tuple

import cv2
import numpy as np
from PIL import Image

from core import negativo, preprocess, trama, vertical
from core.box_model import BoxEntry

if TYPE_CHECKING:
    from core.services.box_service import BoxService


class _GeracaoMixin:
    """Os métodos de `BoxService` deste módulo (a classe os herda)."""

    @staticmethod
    def generate_boxes_opencv(image: Image.Image, threshold: int = 180,
                              method: str = "auto",
                              separar_colados="auto",
                              descartar_nao_texto: bool = True,
                              arbitro=None,
                              binaria: Optional[np.ndarray] = None
                              ) -> List[BoxEntry]:
        """
        Gera boxes automaticamente a partir de uma imagem PIL (grayscale).

        `method` é passado a `preprocess.binarize`; "fixed" com `threshold`
        reproduz o comportamento anterior à F1.5.

        `arbitro` é o classificador que confirma cada corte de glifo colado
        (F1.5b), na forma `(recorte_cinza) -> (char, confiança)`.

        **`separar_colados` tem três valores, e o padrão não é `True` por um
        motivo medido.** Sem árbitro, o separador tira 2,3 pontos de F1 da
        página — corta 182 glifos bons para acertar 73 colagens. Com árbitro,
        devolve 0,3 acima de não separar. Deixar `True` como padrão seria
        deixar armada a única configuração que a medição reprova.

            "auto"  (padrão) separa só se houver árbitro
            True             separa mesmo sem árbitro (a configuração ruim,
                             mantida para reproduzir as medições da F1.5)
            False            nunca separa
        """
        boxes, th, escala, img_cv = BoxService.boxes_antes_do_descarte(
            image, threshold=threshold, method=method, arbitro=arbitro,
            binaria_inicial=binaria)
        # Depois do merge, não antes: medido, o box do diagrama absorve os
        # respingos em volta dele (borda serrilhada, legenda encostada), e
        # descartá-lo depois leva esse lixo junto. Descartando antes, os
        # respingos sobram soltos — na página 0108, 11 boxes espúrios viram 29.
        if descartar_nao_texto:
            boxes = BoxService.descartar_blocos_nao_texto(boxes, escala=escala)
        # Antes do corte de glifo colado, e não depois: partir a linha primeiro
        # deixa cada metade com a largura certa para o separador da F1.5b medir.
        boxes = BoxService.dividir_linhas_coladas(boxes, th, escala)
        # Antes do corte: o glifo que a digitalização partiu volta inteiro, e o
        # separador o mede com a largura certa. Só com árbitro, que é quem diz se
        # a união faz mais sentido que as partes.
        if arbitro is not None and separar_colados is not False:
            boxes = BoxService.juntar_fragmentos(boxes, img_cv, arbitro)
        if separar_colados is True or (separar_colados == "auto"
                                       and arbitro is not None):
            # Depois do merge vertical: fundir o pingo do 'i' primeiro evita
            # que ele seja tratado como peça solta na hora de cortar.
            boxes = BoxService.dividir_glifos_colados(
                boxes, th, arbitro=arbitro, imagem_cinza=img_cv)
        boxes = BoxService.sort_boxes_reading_order(boxes)
        return boxes

    #: Acima disto a página não é de texto, e não vale medi-la.
    #:
    #: **O custo é do `merge_vertical_boxes`.** Medido nas páginas do Yusupov a
    #: 300 dpi: a 11, de texto, dá 2.131 contornos e o merge leva 0,4 s; a 8,
    #: que é quase toda imagem, dá **78.558** e o mesmo merge levava **160 s** —
    #: 37× mais contorno, 400× mais tempo. O limiar fica uma ordem de grandeza
    #: acima da página de texto mais carregada.
    #:
    #: **A premissa da primeira linha é falsa, e a F96 tem o contraexemplo.** A
    #: página 96 do mesmo livro dá **85.903** contornos e é uma página de texto
    #: comum: duas colunas de prosa, um diagrama e um painel de sumário. Quem
    #: produz os contornos é a trama do painel, não a ausência de texto. Ou
    #: seja, quem passa este teto perde a página inteira — o texto e o diagrama
    #: junto —, e é por isso que ele continua sendo `None` por omissão.
    #:
    #: O índice espacial da F96 tirou 4× do merge e **não** resolve isto: a
    #: página 96 saiu de 250,81 s para 62,77 s, que ainda não é tempo de tela.
    #: Quem responde nela em 0,76 s, e achando o diagrama, é
    #: `core.deteccao_de_tabuleiro` — ver o que a F96 deixou em aberto.
    MAX_CONTORNOS_DE_TEXTO = 20000

    @staticmethod
    def binaria_para_segmentacao(img_cv: np.ndarray, threshold: int = 180,
                                 method: str = "auto",
                                 max_contornos: Optional[int] = None
                                 ) -> np.ndarray:
        """Produz a máscara usada por todas as passadas de segmentação.

        A abertura 2x2 é uma recuperação específica para scans com trama:
        só entra quando a máscara original passa do limite de componentes.
        Assim, páginas normais preservam exatamente a binarização anterior.

        **E só dentro da trama.** A abertura come todo traço de 1 px, não só o
        ponto. Na página 47 do Chess Evolution 1 quem estoura o teto é o painel
        do capítulo, e a prosa ao lado, sem ponto nenhum, perdia a ligação fina
        das letras: `m` saía `n1`, `h` saía `l1`. Medido nela, com a abertura
        só no painel: CER de 22,6% para 9,3%. Tirar a abertura de vez não
        serve: o painel solta 683 tokens inventados.
        """
        crua = preprocess.binarize(img_cv, method, fixed_threshold=threshold)
        th = preprocess.remover_textura(img_cv, crua)
        if max_contornos is None:
            return BoxService._tirar_o_ponto_escuro(th)

        contornos, _ = cv2.findContours(
            th, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if len(contornos) <= max_contornos:
            return BoxService._tirar_o_ponto_escuro(th)

        limpa = cv2.morphologyEx(
            th, cv2.MORPH_OPEN, np.ones((2, 2), dtype=np.uint8))
        contornos_limpos, _ = cv2.findContours(
            limpa, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        # O ponto escuro sai **depois** da abertura, e não no lugar dela: a
        # abertura come o ponto de 2 px e o traço fino de trama; o que sobra
        # dela, o ponto de 3×3, é o que este passo tira.
        if len(contornos_limpos) > max_contornos:
            return BoxService._tirar_o_ponto_escuro(th)
        limpa = BoxService._tirar_o_ponto_escuro(limpa)
        mista = np.where(BoxService._zona_de_trama(crua), limpa, th)
        contornos_mistos, _ = cv2.findContours(
            mista, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        # Ponto espalhado, sem zona que o junte: a página ainda tem de caber no
        # teto, e aí vale a abertura na página inteira.
        return mista if len(contornos_mistos) <= max_contornos else limpa

    #: O que faz de um lugar da página uma zona de trama: pelo menos
    #: `ZONA_PONTOS` componentes-ponto (menos de `TRAMA_ALTURA_PX` nos dois
    #: eixos) numa janela de `ZONA_JANELA_PX` de lado, cerca de duas linhas de
    #: texto a 300 dpi. Medido nas 23 páginas de texto do Chess Evolution 1 que
    #: passam do teto: a prosa tem no máximo 17 por janela, e com o corte em 15,
    #: 30 ou 45 os tabuleiros saem iguais aos da abertura na página inteira. A
    #: folga alcança o ponto da beira do painel, onde a janela já pega papel.
    ZONA_JANELA_PX = 61
    ZONA_PONTOS = 30
    ZONA_FOLGA_PX = 15

    @staticmethod
    def _zona_de_trama(crua: np.ndarray) -> np.ndarray:
        """A máscara dos lugares da binária em que os pontos se juntam em trama.

        **Na binária crua, antes de `remover_textura`.** Aquele passo apaga a
        parte clara do painel e deixa uns respingos; medida depois dele, ela
        parece papel, e os respingos escapam da abertura. Na página 77 do Chess
        Evolution 1 eles grudavam na moldura do tabuleiro, a caixa crescia 29 px
        e a posição saía com cinco damas brancas.

        **O que a trama cerca é trama também:** na beira do tabuleiro impresso
        no painel, metade da janela cai dentro dele, sem ponto.
        """
        _n, _rotulos, medidas, centros = cv2.connectedComponentsWithStats(crua, connectivity=8)
        pontos = ((medidas[:, cv2.CC_STAT_HEIGHT] < BoxService.TRAMA_ALTURA_PX)
                  & (medidas[:, cv2.CC_STAT_WIDTH] < BoxService.TRAMA_ALTURA_PX))
        pontos[0] = False                                # o fundo
        x, y = centros[pontos].astype(int).T
        marcas = np.zeros(crua.shape, np.float32)
        marcas[y, x] = 1
        janela = (BoxService.ZONA_JANELA_PX, BoxService.ZONA_JANELA_PX)
        densidade = cv2.boxFilter(marcas, -1, janela, normalize=False)
        folga = np.ones((BoxService.ZONA_FOLGA_PX, BoxService.ZONA_FOLGA_PX), np.uint8)
        # Meio ponto abaixo: a soma do filtro é em ponto flutuante.
        densa = (densidade >= BoxService.ZONA_PONTOS - 0.5).astype(np.uint8)
        zona = cv2.morphologyEx(cv2.dilate(densa, folga), cv2.MORPH_CLOSE,
                                np.ones(janela, np.uint8))
        # O papel é o que se alcança pela beira da página; o resto está cercado.
        papel = cv2.copyMakeBorder(1 - zona, 1, 1, 1, 1, cv2.BORDER_CONSTANT, value=1)
        _n, rotulos = cv2.connectedComponents(papel, connectivity=4)
        return rotulos[1:-1, 1:-1] != rotulos[0, 0]

    #: A página está dominada por trama escura quando os componentes de
    #: menos de `TRAMA_ALTURA_PX` de altura são mais que esta fração de todos
    #: — e são mais que `TRAMA_MINIMO` em número, para uma página quase vazia
    #: não passar por trama. Na página 47 do Chess Evolution 1 são 5.603 de
    #: 6.252 (90%): o painel do capítulo sobre meio-tom, com ponto escuro
    #: demais para `remover_textura`, que só tira o ponto **claro**. Numa
    #: página de prosa limpa a fração fica abaixo de um terço.
    TRAMA_FRACAO = 0.7
    TRAMA_ALTURA_PX = 4
    TRAMA_MINIMO = 1000

    @staticmethod
    def _tirar_o_ponto_escuro(th: np.ndarray) -> np.ndarray:
        """Tira o ponto escuro da binária da página dominada por ele.

        A página 47 do Chess Evolution 1 tem 130 mil componentes, 97% deles o
        meio-tom do painel do capítulo, escuro demais para `remover_textura`,
        que só tira o ponto **claro**. A abertura 2×2 da página com contorno
        demais (`max_contornos`) deixa 9 mil, e 75% ainda são ponto: o ponto
        de 3×3 sobrevive a ela. Com eles a mediana das alturas dos boxes cai
        para 2 px, o pingo do `i` deixa de fundir na prosa inteira, e a cadeia
        lê os pontos do painel como figurinas (`T♕ fet♖[ias` por `Two
        methods`). Aqui o componente com menos de `TRAMA_ALTURA_PX` nos dois
        eixos sai, e só ele: o pingo do `i`, a vírgula e o ponto final medem
        5 px ou mais a 300 dpi, e o traço da letra não é tocado — não há
        erosão, ao contrário da abertura.
        """
        total, rotulos, medidas, _c = cv2.connectedComponentsWithStats(th, connectivity=8)
        if total - 1 < BoxService.TRAMA_MINIMO:
            return th
        pontos = ((medidas[1:, cv2.CC_STAT_HEIGHT] < BoxService.TRAMA_ALTURA_PX)
                  & (medidas[1:, cv2.CC_STAT_WIDTH] < BoxService.TRAMA_ALTURA_PX))
        if int(pontos.sum()) < BoxService.TRAMA_FRACAO * (total - 1):
            return th
        e_ponto = np.concatenate([[False], pontos])
        limpa = th.copy()
        limpa[e_ponto[rotulos]] = 0
        return limpa

    @staticmethod
    def boxes_antes_do_descarte(image: Image.Image, threshold: int = 180,
                                method: str = "auto", arbitro=None,
                                max_contornos: Optional[int] = None,
                                binaria_inicial: Optional[np.ndarray] = None
                                ) -> Tuple[List[BoxEntry], np.ndarray, int, np.ndarray]:
        """
        As caixas no estágio anterior ao descarte da F1.8, com `th`, escala e a
        imagem em cinza. É o estágio que o `diagrama.localizar` espera.

        **Existe porque não havia como pedir esse estágio.** O `localizar`
        procura o contorno grande e quase quadrado do tabuleiro, e o descarte é
        justamente quem o joga fora — então quem quer achar diagrama precisa
        das caixas de antes. As duas saídas que havia para isso não servem:

        - `generate_boxes_opencv(descartar_nao_texto=False)` **não para aqui**:
          segue para `dividir_linhas_coladas`, que passa a medir perfil de
          tinta dentro dos blocos grandes que o descarte teria tirado. Medido
          na página 8 do Yusupov, **158 segundos** contra 1,4 do caminho
          normal. É o que a leitura de diagramas da UI faz hoje
          (`main_window.py`), e é o mesmo custo.
        - refazer as etapas por fora, como um chamador tentou, dá 6 tabuleiros
          onde há 2 assim que uma delas falta — e o texto da página some junto
          com os retângulos falsos.

        Devolver `th` e `escala` junto não é conveniência: são o mesmo `th`
        **depois** da inversão das tarjas (F10) e a mesma escala que o resto do
        pipeline usa, e recalculá-los por fora daria outros valores.

        `max_contornos` devolve a lista **vazia** quando a página tem contorno
        demais para ser texto — ver `MAX_CONTORNOS_DE_TEXTO`. Não é limite de
        segurança inventado: é o que separa uma página de livro de uma página
        que é uma fotografia, e sem ele a segunda custa três minutos para
        devolver lixo. O padrão é `None`, sem limite, para não mudar o que os
        chamadores de hoje recebem.
        """
        img_cv = np.array(image)
        if binaria_inicial is None:
            th = BoxService.binaria_para_segmentacao(
                img_cv, threshold=threshold, method=method,
                max_contornos=max_contornos)
        else:
            th = np.asarray(binaria_inicial)
            if th.ndim == 3:
                th = cv2.cvtColor(th, cv2.COLOR_RGB2GRAY)
            th = np.where(th > 0, 255, 0).astype(np.uint8)
        # A trama de meio-tom sai antes de qualquer coisa medir caractere: ela
        # é 95,8% dos contornos da página 18 do Yusupov e envenena toda régua
        # relativa do pipeline.
        escala = preprocess.escala_de_texto(th)

        contours, _ = cv2.findContours(th, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

        boxes = []
        for c in contours:
            x, y, w, h = cv2.boundingRect(c)
            if w < 2 or h < 2:
                continue
            boxes.append(BoxEntry("", x, y, x + w, y + h))

        if max_contornos is not None and len(boxes) > max_contornos:
            # Scans com meio-tom podem produzir centenas de milhares de
            # componentes de 1 px mesmo depois da remoção de textura. Antes
            # de desistir e transformar a página inteira em figura, elimina
            # partículas que não sobrevivem a um kernel 2x2. Em 300 dpi isso
            # preserva os traços das letras e reduz a página 9 do Yusupov de
            # 200.943 para cerca de 1.900 componentes.
            th_limpa = cv2.morphologyEx(
                th, cv2.MORPH_OPEN, np.ones((2, 2), dtype=np.uint8))
            contornos_limpos, _ = cv2.findContours(
                th_limpa, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            if len(contornos_limpos) <= max_contornos:
                th = th_limpa
                escala = preprocess.escala_de_texto(th)
                boxes = []
                for c in contornos_limpos:
                    x, y, w, h = cv2.boundingRect(c)
                    if w >= 2 and h >= 2:
                        boxes.append(BoxEntry("", x, y, x + w, y + h))
            else:
                return [], th, escala, img_cv

        boxes.sort(key=lambda b: (b.y1, b.x1))
        # Antes de tudo o que mede caractere: a tarja preta é um box só, e os
        # caracteres de dentro dela ainda não existem (F10). O `th` volta com
        # as tarjas invertidas, para o separador de colados ver o perfil de
        # tinta do texto e não o do fundo.
        boxes, th, _faixas = negativo.aplicar(img_cv, th, boxes)
        # E antes de o descarte jogar fora o bloco grande: dentro dele pode
        # haver uma linha de texto que a trama soldou ao fundo (F11).
        boxes, _blocos = trama.aplicar(img_cv, boxes, escala)
        # Antes do merge, e não depois: o merge vertical cola exatamente o que
        # numa pilha girada são letras vizinhas — medido, uma linha real de 17
        # caracteres saía como 7 caixas (F8.1). Quem sai daqui marcado fica
        # fora dele.
        boxes, _pilhas = vertical.aplicar(img_cv, boxes, arbitro)
        return (BoxService._marcar_o_miolo_da_moldura(
            BoxService.merge_vertical_boxes(boxes, escala)), th, escala, img_cv)

    @staticmethod
    def _marcar_o_miolo_da_moldura(boxes: List[BoxEntry]) -> List[BoxEntry]:
        """Tudo que está dentro do retângulo da moldura é da moldura.

        `trama.glifos` só marca o componente com altura de caractere; os dois
        pontos, as reticências e os pedaços das réguas da tabela ficam sem a
        marca, e na página 236 do Nunn eram seis bandas atravessando a calha
        de lado a lado — a página de duas colunas embaixo da tabela saía
        intercalada, e a pontuação das células saía depois da tabela como
        linhas de `: : :`. Uma moldura por página (F72), então o retângulo
        envolvente das caixas marcadas é a régua.
        """
        de_moldura = [b for b in boxes if getattr(b, "moldura", False)]
        if not de_moldura:
            return boxes
        x1 = min(b.x1 for b in de_moldura)
        y1 = min(b.y1 for b in de_moldura)
        x2 = max(b.x2 for b in de_moldura)
        y2 = max(b.y2 for b in de_moldura)
        for b in boxes:
            if (not getattr(b, "moldura", False)
                    and x1 <= (b.x1 + b.x2) / 2 <= x2
                    and y1 <= (b.y1 + b.y2) / 2 <= y2):
                b.moldura = True
        return boxes

    # Abaixo disto a linha tem amostra pequena demais para uma mediana confiável
    # (número de página, cabeçalho de uma palavra) e volta a usar a da página.
    MIN_BOXES_PARA_MEDIANA_LOCAL = 5

    # Múltiplo da altura mediana de caractere acima do qual um contorno deixa de
    # ser texto. Precisa valer nos DOIS eixos: um travessão é largo e legítimo.
    FATOR_NAO_TEXTO = 4.0
    # Múltiplo da altura mediana de caractere a partir do qual um contorno
    # **baixo** é filete, e não texto: a régua dupla do topo da tabela da
    # página 236 do Nunn sai como dois boxes de 937×49 px, e o eixo baixo os
    # deixava passar. Depois eram lidos como `T` e cruzavam a calha inteira,
    # dois contra uma linha tolerada. O travessão mais longo do material tem 4
    # alturas; um filete de mesa tem trinta. Vale só depois de `negativo` e
    # `trama` terem trocado tarja e moldura pelos caracteres de dentro, que é
    # a ordem de `boxes_antes_do_descarte`.
    FATOR_FILETE = 10.0
    # Com poucos boxes a mediana não é confiável (uma página que é só diagrama
    # teria "altura mediana de caractere" do tamanho do diagrama).
    MIN_BOXES_PARA_DESCARTE = 20

    @staticmethod
    def descartar_blocos_nao_texto(boxes: List[BoxEntry],
                                   fator: float = None,
                                   escala: int = None) -> List[BoxEntry]:
        """
        Remove contornos grandes demais para serem caractere — o diagrama.

        **`escala` é a altura de caractere da página, e omiti-la é perigoso numa
        página com trama.** Sem ela, a referência é a mediana das alturas dos
        próprios boxes; no painel de meio-tom da página 18 do Yusupov essa
        mediana é **2 px**, o limite vira 8, e o que esta função descarta deixa
        de ser o diagrama e passa a ser *o texto* — medido, o painel inteiro
        saiu sem um box. Quem tem a imagem passa `preprocess.escala_de_texto`,
        que pesa por tinta e não desaba (31–43 px nas mesmas páginas).

        **O problema aqui é menor do que o roadmap supunha, e isso foi medido.**
        A F1.8 previa que "em página escaneada o tabuleiro vira milhares de boxes
        de lixo". Não vira: `findContours` roda com `RETR_EXTERNAL` e o tabuleiro
        destes livros tem moldura fechada, então as 64 casas e as peças são
        contornos *filhos* e não são devolvidos. O tabuleiro inteiro sai como
        **um** box de 479x478. Medido em 8 páginas com diagrama: 1 box por
        tabuleiro, e a detecção de colunas da F1.6 não muda com ele nem sem ele.

        Por isso não há detecção de grade nem transformada de Hough aqui — seria
        maquinário para um problema que não existe neste formato. Um limiar de
        tamanho relativo resolve o que sobra, sem risco: medido nas 9 páginas
        rotuladas, 19 boxes caem e **nenhum** deles casava com caractere
        rotulado.

        O limiar é relativo à altura mediana de caractere, não absoluto. O
        pipeline de lote usava `w > 150 or h > 150`, que depende do DPI da
        digitalização: a 600 dpi corta letra legítima, a 150 dpi deixa o
        tabuleiro passar.
        """
        fator = BoxService.FATOR_NAO_TEXTO if fator is None else fator
        if len(boxes) < BoxService.MIN_BOXES_PARA_DESCARTE:
            return boxes

        if not escala:
            alturas = sorted(b.y2 - b.y1 for b in boxes)
            escala = alturas[len(alturas) // 2]
        limite = (escala or 1) * fator
        filete = (escala or 1) * BoxService.FATOR_FILETE

        # A letra grande de título colada às vizinhas passa do limite nos dois eixos sem ser
        # bloco: o "ryt" de "everything" (Aagaard, p. 9) mede 132x128 com a escala em 19,
        # e só 1,75 vez a linha dele. O diagrama tem a linha de texto em volta 20 vezes menor.
        return [b for b in boxes
                if (b.x2 - b.x1) <= filete
                and ((b.y2 - b.y1) <= limite or (b.x2 - b.x1) <= limite
                     or BoxService.da_altura_da_linha(b, boxes, escala))]

    @staticmethod
    def _largura_de_referencia(boxes: List[BoxEntry]) -> dict:
        """
        Largura mediana de caractere **local a cada box**, indexada por `id`.

        A mediana da página inteira só serve quando a página tem um tamanho de
        fonte só. Nestes livros a linha principal da partida é maior que o texto
        de variantes: medido na página 0108, mediana de 21 px na linha principal
        contra 17 px nas variantes, com a mediana da página em 17. Com o limiar
        preso à mediana global, glifos grandes e legítimos passavam de
        `mediana * fator_largo` e viravam candidatos a corte — 147 dos 1.404
        caracteres rotulados, quase todos figurina (R, N, Q, B).

        **A referência local nunca fica abaixo da global**, e isso foi medido, não
        suposto. A mediana de uma linha não mede só o tamanho da fonte: mede
        também quais caracteres calharam de cair nela. Uma linha carregada de
        'i', 'l', '1' e pontuação tem mediana pequena sem ser fonte pequena, e
        baixar o limiar ali só fabrica candidato a corte. Medido nas 8 páginas
        rotuladas, a mediana da linha pura leva os cortes falsos de 221 para 182,
        mas *piora* a página 0020 (2 -> 9); tomando o máximo com a global, caem
        para 162 e a 0020 melhora (2 -> 1). O máximo também deixa a mudança
        segura por construção: o limiar só sobe, então nenhum corte que hoje não
        acontece passa a acontecer.

        Linha curta demais não tem mediana confiável e volta para a global.
        """
        larguras = sorted(b.x2 - b.x1 for b in boxes)
        global_ = larguras[len(larguras) // 2] or 1

        referencia = {}
        for linha in BoxService._linhas(boxes):
            local = global_
            if len(linha) >= BoxService.MIN_BOXES_PARA_MEDIANA_LOCAL:
                ls = sorted(b.x2 - b.x1 for b in linha)
                local = max(ls[len(ls) // 2], global_)
            for b in linha:
                referencia[id(b)] = local
        return referencia

    #: Quanto as partes precisam superar o inteiro para o corte valer (F1.5b).
    #:
    #: **Era 0,30, decidido pelo F1 da página; é 0,00 desde a F33, decidido pelo
    #: que sobra errado no texto final.** A F30 mediu que o F1 é plano de 0,05 a
    #: 0,30 e não decide mais nada; a F31 e a F32 trocaram a moeda para "erro que
    #: atravessa a fila de revisão e o léxico". Contra a de produção, em 10
    #: páginas e 10.613 caracteres rotulados:
    #:
    #:     margem  saldo do texto  saldo invisível  ganha em  cortes falsos
    #:     0,00           +47            +4          7 de 10        16
    #:     0,05           +33            +7          6 de 10        11
    #:     0,10           +22            +6          6 de 10         8
    #:     0,15           +14            +6          5 de 10         5
    #:     0,30             0             0             —            2
    #:
    #: "Saldo do texto" é caractere rotulado que passou a sair certo menos o que
    #: deixou de sair. "Saldo invisível" soma os dois lados **sem sobrepô-los** —
    #: somar as duas colunas de erro invisível foi o defeito da F31, porque os
    #: pedaços de um corte falso que não casam com rótulo *são* boxes espúrios.
    #:
    #: O 0,00 ganha em toda coluna e **não perde em página nenhuma** (a única
    #: regressão de caractere em 10 páginas está numa que ganha 4).
    #:
    #: **O risco que este número carrega, e que a medida não cobre:** ele sobe os
    #: cortes falsos de 2 para 16, e 7 dos 16 saem de **uma** digitalização ruim.
    #: Fora destas dez páginas, um livro pior escaneado paga mais caro — e cada
    #: corte falso custa ~0,8 erro que ninguém vê (F31). Se aparecer livro assim,
    #: é aqui que se mexe, e `medir_corte_falso.py` é quem diz quanto.
    MARGEM_ARBITRO = 0.00

    #: Até quantos cortes candidatos o árbitro prova os subconjuntos deles. São 2^k - 1
    #: partições, mas os pedaços distintos são só (k+1)(k+2)/2, e cada um é lido uma vez:
    #: com 6 cortes, 28 leituras. Acima disto vale o conjunto inteiro, como antes.
    MAX_CORTES_PROVADOS = 6

    @staticmethod
    def _recorte_do_arbitro(imagem_cinza, box, ini, fim):
        """As colunas `ini` a `fim` do box como o árbitro as lê: o negativo vem positivado."""
        pedaco = imagem_cinza[box.y1:box.y2, box.x1 + ini:box.x1 + fim]
        if pedaco.size and getattr(box, "negativo", False):
            return negativo.positivar(pedaco)
        return pedaco

    @staticmethod
    def _cortes_endossados(imagem_cinza, box, cortes, arbitro, margem):
        """
        O classificador confirma o corte? Devolve os cortes endossados, ou lista vazia.

        Compara a pontuação do box inteiro com a **menor** pontuação entre as
        partes. A menor, e não a média: basta um pedaço sem sentido para o
        corte ter sido estrago, e a média deixaria um pedaço bom encobrir o
        outro.

        **Endossado o corte, o árbitro escolhe quais dos cortes valem.** Até
        17/12/2026 era tudo ou nada, e o perfil acha vale também *dentro* do
        glifo: no Xadrez Básico o "ur" colado de "Durante" tem vale na junta e
        outro no fundo do "u", e os dois cortes juntos davam "1", "1", "r", com a
        menor parte a 0,87 contra o inteiro, que não é letra nenhuma. Provando os
        subconjuntos, o corte só da junta dá "u" e "r" a 0,99 e ganha. Entre
        partições de mesma nota fica a de mais cortes, que é a de antes: o
        subconjunto só substitui o conjunto inteiro quando é estritamente melhor.

        **O subconjunto refina um corte que já ia acontecer; não cria corte.**
        Quem decide se o box se corta continua sendo o conjunto inteiro contra o
        inteiro. Medido nas 13 páginas rotuladas, deixar o subconjunto também
        *decidir* o corte subia os cortes bons de 47 para 57, mas os falsos de
        17 para 29, e os erros que chegam ao texto sem ninguém ver
        (`medir_corte_falso.py`) de 21 para 42.

        **O "(" seguido de ")" não é corte: é o "O" partido ao meio** (30/12/2026). As
        metades leem 0,9999 e ganham do "O" inteiro, que lê 0,9998 ("One" virava "()ne").
        A partição que os traz lado a lado não vale; no "Or" colado fica a que dá "O" e "r".

        Box em negativo é positivado antes de chegar ao árbitro (F10): aqui o
        recorte sai da página em tom de cinza, e branco sobre preto é o que o
        modelo lê pior — o árbitro recusaria todo corte de tarja pelo motivo
        errado.
        """
        def recorte_de(ini, fim):
            return BoxService._recorte_do_arbitro(imagem_cinza, box, ini, fim)

        largura = box.x2 - box.x1
        recorte = recorte_de(0, largura)
        if recorte.size == 0:
            return []
        _, p_inteiro = arbitro(recorte)

        leituras = {}

        def leitura(ini, fim):
            if (ini, fim) not in leituras:
                pedaco = recorte_de(ini, fim)
                leituras[(ini, fim)] = arbitro(pedaco) if pedaco.size else None
            return leituras[(ini, fim)]

        def partes(escolhidos):
            limites = [0, *escolhidos, largura]
            return [leitura(ini, fim) for ini, fim in zip(limites, limites[1:])]

        def menor_parte(escolhidos):
            lidas = partes(escolhidos)
            return None if None in lidas else min(float(p) for _, p in lidas)

        def parte_o_redondo(escolhidos):
            chars = [char for char, _ in partes(escolhidos)]
            return ("(", ")") in zip(chars, chars[1:])

        cortes = list(cortes)
        minimo = float(p_inteiro) + margem
        melhor = menor_parte(cortes)
        if melhor is None or melhor <= minimo:
            return []
        escolhidos = cortes
        if parte_o_redondo(cortes):
            melhor, escolhidos = minimo, []
        if len(cortes) <= BoxService.MAX_CORTES_PROVADOS:
            for k in range(len(cortes) - 1, 0, -1):
                for sub in itertools.combinations(cortes, k):
                    valor = menor_parte(sub)
                    if valor is not None and valor > melhor and not parte_o_redondo(sub):
                        melhor, escolhidos = valor, list(sub)
        return escolhidos
