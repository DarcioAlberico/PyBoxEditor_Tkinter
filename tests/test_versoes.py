"""
As versões das bibliotecas contra as do `constraints.txt` (PD-33): o que difere vai ao log
da abertura, com a versão do módulo carregado acima da do registro do pip (o `cv2` 4.10 do
Python do sistema, que nenhum dos dois pacotes do OpenCV registrados lá instalou), e nada
se carrega só para comparar.
"""

import logging
import subprocess
import sys
from types import SimpleNamespace

import appy
from core import versoes


def _constraints(tmp_path, texto):
    caminho = tmp_path / "constraints.txt"
    caminho.write_text(texto, encoding="utf-8")
    return caminho


def _registro(monkeypatch, instaladas):
    """O registro do pip de mentira: `distribuição → versão`; o que não está nele não está instalado."""
    def version(nome):
        if nome not in instaladas:
            raise versoes.metadata.PackageNotFoundError(nome)
        return instaladas[nome]
    monkeypatch.setattr(versoes.metadata, "version", version)


def test_a_versao_igual_nao_se_diz_e_a_diferente_se_diz_com_a_fixada(tmp_path, monkeypatch):
    _registro(monkeypatch, {"torch": "2.10.0+cpu", "numpy": "2.2.6", "chess": "1.11.2"})
    for modulo in ("torch", "numpy", "chess"):
        monkeypatch.delitem(sys.modules, modulo, raising=False)
    caminho = _constraints(tmp_path, "# fixadas\ntorch==2.10.0\nnumpy==2.4.2  # a da CI\nchess==1.11.2\n"
                                     "ruff==0.16.7\nPillow==12.1.1\n")
    assert versoes.diferencas(caminho) == ["numpy 2.2.6 (fixada 2.4.2)"]   # sem Pillow instalado, nada


def test_o_modulo_carregado_manda_sobre_o_registro_do_pip(tmp_path, monkeypatch):
    _registro(monkeypatch, {"opencv-python-headless": "4.14.0.94", "opencv-python": "4.12.0.88"})
    caminho = _constraints(tmp_path, "opencv-python==4.13.0.92\nopencv-python-headless==4.13.0.92\n")
    monkeypatch.setitem(sys.modules, "cv2", SimpleNamespace(__version__="4.10.0"))
    assert versoes.diferencas(caminho) == ["cv2 4.10.0 (fixada 4.13.0.92)"]
    monkeypatch.setitem(sys.modules, "cv2", SimpleNamespace(__version__="4.13.0"))
    assert versoes.diferencas(caminho) == []


def test_sem_constraints_nada_se_compara_nem_se_avisa(tmp_path, caplog):
    with caplog.at_level(logging.DEBUG, logger="pyboxeditor"):
        assert versoes.avisar_diferencas(tmp_path / "nao_existe.txt") == []
    assert not [r for r in caplog.records if r.levelno >= logging.WARNING]


def test_o_aviso_vai_ao_log_numa_linha_com_o_python(tmp_path, monkeypatch, caplog):
    _registro(monkeypatch, {"torch": "2.14.0+cpu"})
    monkeypatch.delitem(sys.modules, "torch", raising=False)
    caminho = _constraints(tmp_path, "torch==2.10.0\n")
    with caplog.at_level(logging.WARNING, logger="pyboxeditor"):
        assert versoes.avisar_diferencas(caminho) == ["torch 2.14.0+cpu (fixada 2.10.0)"]
    avisos = [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]
    assert len(avisos) == 1 and "torch 2.14.0+cpu (fixada 2.10.0)" in avisos[0] and sys.executable in avisos[0]


def test_o_constraints_do_repositorio_se_le_e_bate_com_o_ambiente_da_suite():
    """A suíte roda com as versões fixadas (o `.venv` e a CI): aqui não há o que avisar."""
    caminho = versoes.recurso_do_constraints()
    assert caminho.is_file()
    assert versoes.versoes_fixadas(caminho)["torch"]
    assert versoes.diferencas(caminho) == []


def test_comparar_nao_carrega_biblioteca_pesada():
    """O editor de livros abre sem torch, cv2 nem fitz; a comparação não pode carregá-los."""
    codigo = ("import sys; from core import versoes; versoes.diferencas(); "
              "print(sorted(m for m in ('torch', 'cv2', 'fitz', 'numpy', 'PIL', 'easyocr') if m in sys.modules))")
    saida = subprocess.run([sys.executable, "-c", codigo], capture_output=True, text=True, check=True,
                           cwd=str(versoes.recurso_do_constraints().parent))
    assert saida.stdout.strip() == "[]"


def test_a_abertura_do_editor_avisa_antes_de_abrir(monkeypatch):
    chamadas = []
    monkeypatch.setattr(appy, "_configurar_log", lambda: None)
    monkeypatch.setattr(appy, "avisar_diferencas", lambda: chamadas.append("avisar"))
    monkeypatch.setattr(appy, "editor", lambda *a, **k: chamadas.append("editor"))
    appy.main(["--editor"])
    assert chamadas == ["avisar", "editor"]
