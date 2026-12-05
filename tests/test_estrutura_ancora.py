"""
A âncora estável do motor de estrutura (ME-04b: M-19 e M-44).

A junção entre páginas fica gravada no parágrafo (`Paragrafo.juncoes`), vai e volta pelo IR
(`style.junctions`) e dá a página certa ao lance que vem depois dela; o texto que muda depois da
junção a invalida. O contexto da âncora é local, e o id da suspeita não muda com uma edição longe
do trecho. A partida que atravessa a borda de um intervalo de páginas sai `parcial`/
`fora_do_intervalo`, sem suspeita nascida do corte. A árvore é determinística entre processos.
"""

from __future__ import annotations

import copy
import json
import os
import subprocess
import sys
from dataclasses import asdict
from pathlib import Path

import chess

from core import pdf_nativo
from core.estrutura import arvore
from core.estrutura.itens import (Ancora, ItemDeDiagrama, ItemDeTexto, ItemDeTitulo, Sinais, contexto_local,
                                  pagina_do_trecho, relocalizar)
from core.pagina import PaginaExtraida, Paragrafo

RAIZ = Path(__file__).resolve().parents[1]
_SINAIS = Sinais(None, None, None, None, "", "camada", "")


def _paginas(*textos_por_pagina):
    return [PaginaExtraida(numero=n, blocos=[Paragrafo(t) for t in textos])
            for n, textos in enumerate(textos_por_pagina, start=10)]


# ----------------------------------------------------------------------
# M-19: a junção entre páginas
# ----------------------------------------------------------------------

def test_juncao():
    """A junção grava `(deslocamento, página seguinte, comprimento)`; o texto `fim + " " + começo`
    e a página seguinte sem o bloco que subiu continuam como eram; o IR leva `style.junctions` só
    quando há, e a volta a repõe."""
    from core.editorial_adapters import blocos_de_volta, pagina_extraida_para_pagina

    paginas = _paginas(["Title.", "the game went 12.Qc3 Re6+"], ["13.Kf7 and won.", "Next."])
    paginas[1].blocos[0].texto = "and then 13.Kf7 won."
    segundo = paginas[1].blocos[1]
    assert pdf_nativo.juntar_entre_paginas(paginas) == 1
    juntado = paginas[0].blocos[-1]
    assert juntado.texto == "the game went 12.Qc3 Re6+ and then 13.Kf7 won."
    assert juntado.juncoes == [(len("the game went 12.Qc3 Re6+") + 1, 11, len(juntado.texto))]
    assert paginas[1].blocos[0] is segundo
    assert paginas[0].blocos[0].juncoes == []
    ir = pagina_extraida_para_pagina(paginas[0])
    assert [b.style.get("junctions") for b in ir.blocks] == [None, [list(juntado.juncoes[0])]]
    assert "junctions" not in pagina_extraida_para_pagina(paginas[1]).blocks[0].style
    _bloco, volta = blocos_de_volta(ir)[1]
    assert volta.juncoes == juntado.juncoes


def test_uma_juncao_por_paragrafo():
    """A página que fica sem blocos depois da junção não junta de novo com a seguinte: no máximo uma
    junção por parágrafo."""
    paginas = _paginas(["the line goes on"], ["and on"], ["and stops."])
    assert pdf_nativo.juntar_entre_paginas(paginas) == 1
    assert paginas[1].blocos == []
    assert all(len(b.juncoes) <= 1 for p in paginas for b in p.blocos)


def test_juncao_ignorada_se_o_texto_mudou():
    """O lance depois da junção é da página seguinte; com o texto mudado depois da junção (o
    comprimento não bate), a junção se ignora e tudo fica na página do item."""
    texto = "1.e4 e5 2.Nf3 Nc6 3.Bb5 a6"
    juncoes = ((texto.index("3.Bb5"), 8, len(texto)),)
    assert pagina_do_trecho(7, texto, juncoes, 0) == 7
    assert pagina_do_trecho(7, texto, juncoes, texto.index("Bb5")) == 8
    assert pagina_do_trecho(7, texto + " 4.Ba4", juncoes, texto.index("Bb5")) == 7
    item = ItemDeTexto(texto + " 4.Bb6", (7, 0), _SINAIS, juncoes=((texto.index("3.Bb5"), 8, len(texto) + 6),))
    saida = arvore.arvore_do_livro([ItemDeTitulo("P", 1, None), item])
    lances = saida.partidas[0].principal.lances
    assert [lance.ancora.pagina for lance in lances] == [7, 7, 7, 7, 8, 8]
    assert [s.ancora.pagina for s in saida.suspeitas if s.codigo == "lance_ilegal"] == [8]


def test_bloco_revisado_zera_juncoes():
    """O texto revisado fora do leitor não leva a junção do texto velho (o `copy.copy` compartilha
    a lista, e o legado fica como estava); o evento que muda o valor tira `style.junctions` e
    `metadata.estrutura` do bloco do IR."""
    from core import editorial_legacy
    from core.editorial_model import DERIVADOS_DO_METADATA, _fundir_metadata

    legado = Paragrafo("the game went 12.Qc3 Re6+ and then 13.Kf7 won.", juncoes=[(26, 11, 46)])

    class Bloco:
        class decision:
            value = "the game went 12.Qc3 Re6+ and then 13.Kf8 won."
        style: dict = {}

    novo = editorial_legacy._bloco_revisado(legado, Bloco, editorial_legacy.OpcoesDeFigura())
    assert novo.juncoes == [] and legado.juncoes == [(26, 11, 46)]

    class Evento:
        before, after, metadata = "a", "b", {}

    class BlocoDoIR:
        style = {"junctions": [[26, 11, 46]], "bold_spans": []}
        metadata = {"estrutura": {"versao": 1}, "top": 3}

    bloco = copy.deepcopy(BlocoDoIR())
    bloco.style, bloco.metadata = dict(BlocoDoIR.style), dict(BlocoDoIR.metadata)
    _fundir_metadata(bloco, Evento)
    assert "junctions" not in bloco.style and "estrutura" not in bloco.metadata and bloco.metadata["top"] == 3
    assert DERIVADOS_DO_METADATA == ("estrutura",)


def test_id_do_bloco():
    """`id_do_bloco` é o id que o adapter dá ao bloco: o motor, que roda antes dele, converte a
    chave `(número, ordem)` por ele."""
    from core.editorial_adapters import id_do_bloco, pagina_extraida_para_pagina

    pagina = _paginas(["um.", "dois."])[0]
    ir = pagina_extraida_para_pagina(pagina, document_id="livro")
    assert [b.id for b in ir.blocks] == [id_do_bloco(10, k, document_id="livro") for k in range(2)]


# ----------------------------------------------------------------------
# A árvore é idempotente e determinística
# ----------------------------------------------------------------------

_ITENS = [ItemDeTitulo("P", 1, None),
          ItemDeTexto("1.e4 e5 2.Nf3 Nc6 3.Bb5 (3.Bc4 Bc5) 3...a6 4.Bb6", (0, 1), _SINAIS),
          ItemDeTexto("If 4.Ba4 Nf6, then 5.O-O Be7 with play.", (0, 2), _SINAIS)]


def test_idempotente():
    """A mesma entrada dá a mesma saída, nas duas vezes."""
    assert arvore.arvore_do_livro(_ITENS) == arvore.arvore_do_livro(_ITENS)


def test_determinismo_entre_processos(tmp_path):
    """Dois processos com `PYTHONHASHSEED` 0 e 1 dão o mesmo JSON (nenhuma ordem de `set` ou de
    `hash` vaza para a saída)."""
    programa = tmp_path / "arvore_json.py"
    programa.write_text(
        "import json, sys\n"
        f"sys.path.insert(0, {str(RAIZ)!r})\n"
        "from dataclasses import asdict\n"
        "from tests.test_estrutura_ancora import _ITENS\n"
        "from core.estrutura import arvore\n"
        "saida = arvore.arvore_do_livro(_ITENS)\n"
        "print(json.dumps([asdict(p) for p in saida.partidas] + [asdict(s) for s in saida.suspeitas],"
        " sort_keys=True, ensure_ascii=False))\n", encoding="utf-8")
    saidas = []
    for semente in ("0", "1"):
        ambiente = dict(os.environ, PYTHONHASHSEED=semente, PYTHONIOENCODING="utf-8")
        feito = subprocess.run([sys.executable, str(programa)], capture_output=True, text=True,
                               encoding="utf-8", env=ambiente, cwd=str(RAIZ), check=True)
        saidas.append(feito.stdout)
    assert saidas[0] == saidas[1] and json.loads(saidas[0])


# ----------------------------------------------------------------------
# M-44: o intervalo de páginas e a âncora local
# ----------------------------------------------------------------------

def test_intervalo():
    """O pedido que começa no meio de uma partida: os lances sem raiz não acusam nada, e a partida
    que a posição nova abre antes do primeiro delimitador sai `parcial`/`fora_do_intervalo`; o
    pedido que acaba no meio deixa a última partida assim também. Sem o corte, `integra`."""
    board = chess.Board("8/8/8/8/8/5k2/8/R3K3 w - - 0 1")
    itens = [ItemDeTexto("22.Rf8 Kg7 23.Rf7+ and the game goes on.", (0, 0), _SINAIS),
             ItemDeDiagrama(board.board_fen() + " w - - 0 1", None, "", "", "", "", (), None),
             ItemDeTexto("23.Ra3+ Kf4 24.Kf2", (0, 2), _SINAIS)]
    cortado = arvore.arvore_do_livro(itens, intervalo_cortado=(True, False))
    partida, = cortado.partidas
    assert (partida.estado, partida.motivo) == ("parcial", "fora_do_intervalo")
    assert not [s for s in cortado.suspeitas if s.codigo == "lance_ilegal"]
    inteiro, = arvore.arvore_do_livro(itens).partidas
    assert inteiro.estado == "integra"
    fim = [ItemDeTitulo("P", 1, None), ItemDeTexto("1.e4 e5 2.Nf3", (0, 1), _SINAIS)]
    partida, = arvore.arvore_do_livro(fim, intervalo_cortado=(False, True)).partidas
    assert (partida.estado, partida.motivo) == ("parcial", "fora_do_intervalo")
    fechada = fim + [ItemDeTitulo("Q", 1, None)]
    assert arvore.arvore_do_livro(fechada, intervalo_cortado=(False, True)).partidas[0].estado == "integra"
    depois_do_titulo = [ItemDeTitulo("P", 1, None), *itens[1:]]
    partida, = arvore.arvore_do_livro(depois_do_titulo, intervalo_cortado=(True, False)).partidas
    assert partida.estado == "integra"


def test_assinatura():
    """O contexto é o da janela de 24 caracteres em volta do trecho, com os espaços normalizados; a
    âncora anda com o texto editado longe dela, e fica desatualizada (`None`) quando a edição a toca
    ou quando o contexto se repete."""
    texto = "Long introduction of the chapter. Then 1.e4 e5 2.Nf3 Nc6 and Black is fine."
    inicio = texto.index("Nf3")
    ancora = Ancora(3, 5, inicio, inicio + 3, contexto_local(texto, inicio, inicio + 3))
    espacado = texto.replace("Then ", "Then  ")
    assert ancora.contexto == contexto_local(espacado, inicio + 1, inicio + 4)
    assert contexto_local(texto, inicio - 1, inicio + 2) != ancora.contexto
    longe = texto.replace("Long introduction", "A long, long introduction")
    andou = relocalizar(ancora, longe)
    assert andou is not None and longe[andou.inicio:andou.fim] == "Nf3"
    assert relocalizar(ancora, texto) == ancora
    assert relocalizar(ancora, texto.replace("e5 2.Nf3", "e5 2.Nc3")) is None
    trecho = "Some filler words, and more. Then 1.e4 e5 2.Nf3 Nc6 and Black. Some more filler words here."
    k = trecho.index("Nf3")
    sozinho = Ancora(0, 0, k, k + 3, contexto_local(trecho, k, k + 3))
    assert relocalizar(sozinho, trecho + " " + trecho) is None          # o mesmo contexto duas vezes


def test_edicao_longe_nao_muda_o_id():
    """O id da suspeita leva o contexto local: a vírgula trocada longe do lance não o muda; o lance
    trocado, sim."""
    def ids(texto):
        saida = arvore.arvore_do_livro([ItemDeTitulo("P", 1, None), ItemDeTexto(texto, (4, 1), _SINAIS)])
        return [s.id for s in saida.suspeitas if s.codigo == "lance_ilegal"]

    base = "This game, played in a long tournament, saw 1.e4 e5 2.Nf3 Nc6 3.Bb6 a6 quickly."
    antes = ids(base)
    assert len(antes) == 1
    assert ids(base.replace("a long tournament", "a short tournament")) == antes
    assert ids(base.replace("3.Bb6", "3.Bb7")) != antes
    assert asdict(arvore.arvore_do_livro(_ITENS).partidas[0])["id"]


def test_desfazer_repoe_a_juncao():
    """O evento que muda o texto de um bloco com junção guarda a junção para o desfazer, e o de um
    bloco sem ela fica como era (nada novo no diário)."""
    from core.editorial_review import _metadata_de_antes

    class Bloco:
        style = {"bold_spans": [], "junctions": [[26, 11, 46]]}
        metadata: dict = {}

    class SemJuncao:
        style = {"bold_spans": []}
        metadata: dict = {}

    assert _metadata_de_antes(Bloco, {}, True)["style"]["junctions"] == [[26, 11, 46]]
    assert "junctions" not in _metadata_de_antes(SemJuncao, {}, True)["style"]
