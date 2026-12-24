"""As duas conferências da L-22 depois do total (ME-02c do motor de estrutura): os pares de confusão se
contam por caso, com a troca, a perda e a marca de dúvida como erro; e o viés entre os dois pesos de
11-09 compara a diferença deles pela verdade auditada com a diferença pela transcrição, e acha o erro
da transcrição que repete o de um dos pesos.
"""
from __future__ import annotations

import json
from collections import Counter

import pytest

from scripts.medidas import pares_de_confusao as pares
from scripts.medidas import real_ampliado as ra
from scripts.medidas import vies_da_transcricao as vies


def _com_as_fontes():
    faltam = pares.fontes_que_faltam()
    if faltam:
        pytest.skip(f"faltam as fontes {', '.join(faltam)}")


def test_cada_lado_tem_os_casos_nas_quatro_combinacoes_de_fontes():
    casos = [c for linha in pares.linhas_compostas() for c in linha]
    assert Counter(c.membro for c in casos) == {m: 36 for par in pares.PARES for m in par}
    por_fonte = Counter((c.membro, c.fonte_do_texto, c.fonte_do_sinal) for c in casos)
    assert len(por_fonte) == 40 and set(por_fonte.values()) == {9}
    # Cada linha numa fonte de texto só, e as duas páginas dividem todas as linhas.
    assert all(len({c.fonte_do_texto for c in linha}) == 1 for linha in pares.linhas_compostas())
    assert sum(len(pares.linhas_da_pagina_composta(n)) for n in (1, 2)) == len(pares.linhas_compostas())


def test_o_caso_so_tem_um_membro_dos_pares():
    """O sinal do caso não traz o outro lado nem outro par junto: a contagem na verdade é a composta."""
    texto = "\n".join(" ".join(c.texto for c in linha) for linha in pares.linhas_compostas())
    conta = pares.contar_casos(texto, texto)
    assert all(v == {"casos": 36, "erros": 0, "trocados": 0} for v in conta.values())


def test_a_conta_por_caso_ve_a_troca_a_perda_e_a_duvida():
    verdade = "12.Rd7 ± 13.♗f3 14.O-O 15.Ke2 ⨀"
    assert pares.contar_casos(verdade, "12.Rd7 ⩲ 13.♗f3 14.0-0 15.Ke2 ⨀")["±"] == {"casos": 1, "erros": 1, "trocados": 1}
    assert pares.contar_casos(verdade, "12.Rd7 ± 13.f3 14.O-O 15.Ke2 ⨀")["♗"] == {"casos": 1, "erros": 1, "trocados": 0}
    duvida = pares.contar_casos(verdade, "12.Rd7 ± 13.⟦♗|♘⟧f3 14.O-O 15.Ke2 O")
    assert duvida["♗"]["erros"] == 1 and duvida["♗"]["trocados"] == 0
    assert duvida["⨀"] == {"casos": 1, "erros": 1, "trocados": 1}
    # O roque escrito com zero é o mesmo, e o lido com o zugzwang não.
    assert pares.contar_casos(verdade, verdade.replace("O-O", "0-0"))["O"]["erros"] == 0
    assert pares.contar_casos(verdade, verdade.replace("O-O", "⨀-O"))["O"] == {"casos": 1, "erros": 1, "trocados": 1}
    # O erro fora do sinal não é erro do caso.
    assert all(v["erros"] == 0 for v in pares.contar_casos(verdade, verdade.replace("Rd7", "Rd1")).values())


def test_limite_superior_de_clopper_pearson():
    assert pares.limite_superior(0, 36) == pytest.approx(1 - 0.05 ** (1 / 36), abs=1e-6)
    assert pares.limite_superior(1, 36) > pares.limite_superior(0, 36)
    assert pares.limite_superior(36, 36) == 1.0 == pares.limite_superior(0, 0)


def test_a_pagina_composta_cabe_na_projecao():
    _com_as_fontes()
    pagina = ra.Pagina.de("composta:1")
    assert pagina.nome == "composta-1"
    cinza, da_grade, original = ra.imagem_da_pagina(pagina)
    assert (da_grade, original) == (150, 150) and set(cinza.ravel().tolist()) == {0, 255}
    linhas = ra.linhas_da_pagina(ra.tinta_da_pagina(ra.sem_moldura(cinza)))
    pedacos, sem_espaco = ra.verdade_da_pagina(pagina)
    verdade, fora = ra.verdade_por_linha(pedacos, linhas)
    assert not sem_espaco and fora == 0
    assert [verdade[n] for n in sorted(verdade)] == [t for _c, t in pedacos]
    assert not ra.figurina_como_letra(pagina, pedacos)


def test_pagina_composta_fora_do_intervalo():
    with pytest.raises(SystemExit, match="de 1 a 2"):
        pares.linhas_da_pagina_composta(3)


def _pagina(conhecida, transcricao, producao, recusado):
    return {"conhecida": conhecida, "transcricao": transcricao, "producao": producao, "recusado": recusado,
            "fora": {"producao": 0, "recusado": 0}}


def test_o_erro_da_transcricao_que_repete_o_de_um_braco_e_coincidencia():
    verdade = "White plays the knight to e5"
    # A transcrição erra como a produção (`e5` lido `c5`): o recusado parece um erro pior do que é.
    m = vies.medir_textos([_pagina(verdade, verdade.replace("e5", "c5"), verdade.replace("e5", "c5"), verdade)])
    assert m["erros"] == {"conhecida": {"producao": 1, "recusado": 0}, "transcricao": {"producao": 0, "recusado": 1}}
    assert m["delta"] == {"conhecida": -1, "transcricao": 1} and m["diferenca"] == 2
    assert m["coincidencias"] == 1 and not m["passa"]
    # O mesmo lugar com outro caractere não é coincidência, e o erro que nenhum braço tem mexe igual nos dois.
    m = vies.medir_textos([_pagina(verdade, verdade.replace("e5", "o5"), verdade.replace("e5", "c5"), verdade)])
    assert m["coincidencias"] == 0 and m["erros_da_transcricao"] == 1
    m = vies.medir_textos([_pagina(verdade, verdade.replace("White", "Whit"), verdade, verdade.replace("e5", "c5"))])
    assert m["diferenca"] == 0 and m["passa"]


def test_o_vies_soma_as_paginas():
    """As diferenças de duas páginas se somam com sinal, e o limite é o do total."""
    a, b = "abcdefgh ijkl", "mnopqrst uvwx"
    m = vies.medir_textos([_pagina(a, a, a, a.replace("c", "")), _pagina(b, b, b.replace("n", ""), b)])
    assert m["paginas"] == 2 and m["caracteres"] == len(a) + len(b)
    assert m["delta"] == {"conhecida": 0, "transcricao": 0} and m["passa"]


def test_as_linhas_do_braco_caem_nas_da_projecao(monkeypatch, tmp_path):
    """A leitura do braço entra na linha da projeção pelo centro da caixa, o que cai fora se conta à
    parte, e a verdade é a auditada."""
    linhas = [{"n": n, "y0": 30 * n, "y1": 30 * n + 20, "x0": 10, "x1": 200, "figura": False, "coordenada": False}
              for n in (1, 2)]
    lados = [{"id": f"B{n}", "linha": n, "x0": 10, "x1": 200, "ordem": 0, "colado": False} for n in (1, 2)]
    ra._gravar(tmp_path / "ladrilhos.json", {"pagina": {"tipo": "dvoretsky", "origem": "9", "nivel": "N0", "dpi": 150},
                                             "linhas": linhas, "A": lados, "B": lados})
    for nome in ("A", "B"):
        ra._gravar(tmp_path / f"{nome}.json", {"B1": "White wins", "B2": "Black draws"})
    ra._gravar(tmp_path / "C.json", {})
    monkeypatch.setattr(ra, "verdade_da_pagina", lambda pagina: (
        [((10, 32, 200, 48), "White wins"), ((10, 62, 200, 78), "Blck draws")], False))
    ra._gravar(tmp_path / "auditoria_chave.json", {
        "V001": {"tipo": "real", "ladrilho": "B2", "linha": 2, "marcada": 1},
        "V002": {"tipo": "canario", "ladrilho": "B1", "linha": 1, "marcada": 2}})
    ra._gravar(tmp_path / "D.json", {"V001": "1", "V002": "2"})
    for braco, segunda in (("producao", "Black draws"), ("recusado", "Black drows")):
        ra._gravar(tmp_path / f"braco_{braco}.json", {"linhas": [
            [segunda, [10, 60, 200, 80]], ["White wins", [12, 31, 198, 49]], ["rodapé", [10, 400, 60, 420]]]})
    textos = vies.textos_da_pagina(tmp_path)
    assert textos["conhecida"] == textos["transcricao"] == textos["producao"] == "White wins Black draws"
    assert textos["recusado"] == "White wins Black drows"
    assert textos["fora"] == {"producao": 6, "recusado": 6}
    m = vies.medir([tmp_path])
    assert m["delta"] == {"conhecida": 1, "transcricao": 1} and m["passa"]
    assert m["por_pagina"][tmp_path.name]["delta"]["conhecida"] == 1


def test_o_braco_le_no_dpi_da_imagem(monkeypatch, tmp_path):
    """A imagem de 150 dpi vai ao leitor com o dpi dela, e as caixas voltam à grade dela; a página já lida
    não se lê de novo."""
    import numpy as np

    from scripts.medidas import medir_por_construcao as mpc

    vistos = []

    class Falso:
        def __init__(self, braco):
            self.peso = tmp_path / f"{braco}.pth"

        def ler(self, img, dpi):
            vistos.append((img.shape, dpi))
            return {"linhas": [["oi", [20, 40, 60, 80], "prose", 0]], "falha": "", "motor_indisponivel": "", "segundos": 1}

    monkeypatch.setattr(mpc, "Leitor", Falso)
    monkeypatch.setattr(ra, "imagem_da_pagina", lambda pagina: (np.zeros((8, 6), dtype=np.uint8), 150, 150))
    ra._gravar(tmp_path / "ladrilhos.json", {"pagina": {"tipo": "rotulada", "origem": "x.box", "nivel": "", "dpi": 150}})
    vies.ler("producao", [tmp_path])
    vies.ler("producao", [tmp_path])
    assert vistos == [((8, 6), 150)]
    assert json.loads((tmp_path / "braco_producao.json").read_text(encoding="utf-8"))["linhas"] == [["oi", [10, 20, 30, 40]]]
