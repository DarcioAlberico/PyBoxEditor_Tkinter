"""
PD-37 — o instrumento que mede o espaço de um comitê de glifo (`scripts/medidas/medir_comite.py`).

As três medidas leem livro, peso e a base de treino, e o número delas está no roadmap. O que se
testa aqui é a parte que decide o número sem ler nada: de onde veio um token, a troca de ordem
que não é erro, a conta por domínio, a família e o tipo do erro, e a origem e o tamanho de um
recorte pelo nome e pelo cabeçalho.
"""

import struct
import zlib

from scripts.medidas import medir_comite as mc


def _item(tipo, ref, lido, dominio="prose", marcado=False, origem=""):
    return {"tipo": tipo, "ref": ref, "lido": lido, "dominio": dominio,
            "errado": tipo != "certo", "marcado": marcado, "motivos": [], "origem": origem}


def test_origem_do_token_pela_ancora_e_pelo_motor():
    assert mc.origem_do_token("e4", ["e4"], ["c4"]) == "glifo"
    assert mc.origem_do_token("But", ["Bnt"], ["But"]) == "motor"
    assert mc.origem_do_token("the", ["the"], ["the"]) == "ambos"
    assert mc.origem_do_token("x", ["a"], ["b"]) == "nenhum"


def test_o_perdido_que_reaparece_inserido_nao_conta_como_erro():
    itens = [_item("remocao", "SECRETS", None), _item("certo", "of", "of"),
             _item("insercao", None, "SECRETS"), _item("insercao", None, "f7")]
    mc.anular_trocas_de_ordem(itens)
    assert [i["tipo"] for i in itens] == ["ordem", "certo", "ordem", "insercao"]
    assert [i["errado"] for i in itens] == [False, False, False, True]


def test_a_anulacao_conta_as_repeticoes():
    itens = [_item("remocao", "to", None), _item("remocao", "to", None),
             _item("insercao", None, "to")]
    mc.anular_trocas_de_ordem(itens)
    assert [i["tipo"] for i in itens] == ["ordem", "remocao", "ordem"]


def test_resumo_separa_marcados_e_silenciosos_por_dominio():
    paginas = {"p": [
        _item("certo", "Black", "Black"),
        _item("troca", "But", "Bur", origem="motor"),
        _item("troca", "♕e1", "♕c1", dominio="notation", origem="glifo"),
        _item("troca", "gxh5", "a6", dominio="notation", marcado=True, origem="glifo"),
        _item("insercao", None, "f7", dominio="notation", origem="glifo"),
    ]}
    resumo = mc.resumir_corpus(paginas)
    assert resumo["prose"]["tokens"] == 2 and resumo["prose"]["silenciosos"] == 1
    assert resumo["prose"]["origem"] == {"silenciosos:motor": 1}
    lance = resumo["notation"]
    assert (lance["tokens"], lance["errados"], lance["marcados"], lance["silenciosos"]) == (2, 3, 1, 2)
    assert lance["origem"] == {"marcados:glifo": 1, "silenciosos:glifo": 2}


def test_familia_e_tipo_do_erro():
    assert [mc.familia(c) for c in ("a", "S", "7", "♘", "±", "Th")] == [
        "minúscula", "maiúscula", "dígito", "figurina", "sinal/pontuação", "ligadura/outro"]
    assert mc.tipo_do_erro("s", "S") == "caixa"
    assert mc.tipo_do_erro("0", "o") == "forma"
    assert mc.tipo_do_erro("l", "1") == "forma"
    assert mc.tipo_do_erro("m", "I") == "outro"


def test_origem_do_recorte_pelo_nome():
    assert mc.origem_do_recorte("0b6f6c1e-6b1a-4c55-9a3e-2f1d0c9e8b7a.png") == "uuid"
    assert mc.origem_do_recorte("c087_p0042_o1a2b3c4d5e6_9f8e7d6c.png") == "coleta_com_livro"
    assert mc.origem_do_recorte("c087_p0042_9f8e7d6c.png") == "coleta_sem_livro"
    assert mc.origem_do_recorte("p0042_c087_9f8e7d6c.png") == "coleta_antiga"
    assert mc.origem_do_recorte("semente_arial.png") == "outro"


def test_tamanho_do_png_pelo_cabecalho():
    ihdr = struct.pack(">IIBBBBB", 18, 21, 8, 0, 0, 0, 0)
    png = (b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR" + ihdr
           + struct.pack(">I", zlib.crc32(b"IHDR" + ihdr)))
    assert mc.tamanho_do_png(png[:24]) == (18, 21)
    assert mc.tamanho_do_png(b"GIF89a" + bytes(18)) == (0, 0)
