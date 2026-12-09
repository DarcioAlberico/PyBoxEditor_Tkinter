"""
O `BoxService`: o serviço puro (sem UI) que gera, ordena, funde e divide os boxes da página.

Com 2.415 linhas, a classe foi repartida na PD-35 em mixins que ela herda, com os mesmos
métodos estáticos: `box_geracao` (gerar e descartar), `box_divisao` (provar e dividir o que
colou), `box_colunas` (mobília, tabela, calhas e colunas) e `box_ordem` (ordem de leitura,
fusão vertical e divisão de um box). Aqui ficam a classe e a faixa vertical da linha (F14).
"""

from core.services import box_colunas, box_divisao, box_geracao, box_ordem
from core.services.box_colunas import _ColunasMixin
from core.services.box_divisao import _DivisaoMixin
from core.services.box_geracao import _GeracaoMixin
from core.services.box_ordem import _OrdemMixin


class BoxService(_GeracaoMixin, _DivisaoMixin, _ColunasMixin, _OrdemMixin):
    """
    Serviço puro (sem UI) para geração, ordenação, merge e manipulação de boxes.
    """

    #: Quanto a prova visual desloca o corte para cada lado da repartição igual,
    #: em frações da largura de uma letra, e de quanto em quanto.
    #:
    #: **A repartição igual sozinha erraria por construção**: as letras que
    #: colam não têm a mesma largura — `y`+`n`, `w`+`n`, `v`+`i` —, e cortar no
    #: meio parte a maior. Um vale do perfil resolveria, mas de cada quatro
    #: colagens uma não tem vale nenhum (F66): em negrito e itálico os traços se
    #: soldam, e é justamente onde a prova precisa falar.
    #:
    #: Varrer ±40% de uma letra em passos de 20% custa 5 posições por junta e
    #: cobre de `il` a `wn` sem depender do perfil.
    DESLOCAMENTO_DE_PROVA = 0.4
    PASSO_DE_PROVA = 0.2


# Os métodos dos mixins chamam uns aos outros por `BoxService.x(...)`, como antes da PD-35: é o
# que faz o `monkeypatch` na classe valer para quem chama. O nome só existe depois da classe, e
# chega a cada módulo aqui.
for _modulo in (box_geracao, box_divisao, box_colunas, box_ordem):
    _modulo.BoxService = BoxService
del _modulo


# ----------------------------------------------------------------------
# A faixa vertical da linha (F14 — a caixa alta que a normalização apaga)
# ----------------------------------------------------------------------

#: Quanto dois boxes precisam se sobrepor em y, em frações da menor altura,
#: para contarem como da mesma linha.
SOBREPOSICAO_DE_LINHA = 0.5

#: Altura máxima de um box, em medianas da página, para ele entrar na faixa.
#: Um diagrama ou uma capitular esticaria a faixa até engolir a linha inteira.
ALTURA_MAXIMA_DE_LINHA = 2.5


def faixas_de_linha(boxes):
    """
    `(topo, base)` da linha de cada box, na ordem de `boxes`.

    Existe para o último elo da cadeia de OCR. O recorte justo de um box é
    normalizado em altura antes de chegar ao classificador, e isso apaga a
    única coisa que separa `c` de `C` — o tamanho. Esticado até a faixa da
    linha, o glifo mantém a altura relativa e a caixa volta a ser legível;
    medido, 66,9% para 74,2% de acerto no EasyOCR.

    **É vizinhança de um salto, não fecho transitivo.** Cada box olha quem se
    sobrepõe a ele em y, e para. Encadear levaria uma faixa a atravessar a
    página por uma corrente de sobreposições parciais.

    **Box girado fica com a própria caixa.** Para texto vertical (F8.1) a faixa
    da linha é horizontal, e `recorte_de_pe` ainda vai girar o recorte; misturar
    as duas voltas aqui trocaria um ganho medido por um caso não medido. O box
    girado devolve `(y1, y2)` dele mesmo e segue como estava.
    """
    if not boxes:
        return []

    alturas = sorted(b.y2 - b.y1 for b in boxes)
    mediana = alturas[len(alturas) // 2] or 1
    teto = mediana * ALTURA_MAXIMA_DE_LINHA
    plausiveis = [b for b in boxes if (b.y2 - b.y1) <= teto
                  and not getattr(b, "angulo", 0)]

    saida = []
    for b in boxes:
        if getattr(b, "angulo", 0):
            saida.append((b.y1, b.y2))
            continue

        topo, base = b.y1, b.y2
        altura_b = max(b.y2 - b.y1, 1)
        for outro in plausiveis:
            cobertura = min(b.y2, outro.y2) - max(b.y1, outro.y1)
            if cobertura <= 0:
                continue
            menor = min(altura_b, max(outro.y2 - outro.y1, 1))
            if cobertura >= menor * SOBREPOSICAO_DE_LINHA:
                topo = min(topo, outro.y1)
                base = max(base, outro.y2)
        saida.append((topo, base))
    return saida
