"""Contrato barato dos recursos usados pelo bundle desktop."""

from pathlib import Path

from scripts.verificar_empacotamento import RECURSOS_OBRIGATORIOS, verificar_raiz


RAIZ = Path(__file__).resolve().parent.parent


def test_recursos_do_bundle_estao_presentes():
    assert verificar_raiz(RAIZ) == []


def test_spec_preserva_as_arvores_de_recursos_e_nao_embute_pesos_grandes():
    spec = (RAIZ / "pyboxeditor.spec").read_text(encoding="utf-8")
    for diretorio in ("assets", "config/profiles", "core/dados", "fonts", "pieces"):
        assert f'_data("{diretorio}")' in spec
    assert "custom_model.pth" not in spec
    assert "exclude_binaries=True" in spec
    assert "COLLECT(" in spec
    assert "PyInstaller" in spec


def test_verificador_detecta_recurso_ausente(tmp_path):
    ausentes = verificar_raiz(tmp_path)
    assert set(ausentes) == set(RECURSOS_OBRIGATORIOS)


def test_wheel_sem_um_pacote_do_core_e_acusado(tmp_path):
    """Todo `core/**/__init__.py` da árvore tem de estar no wheel (ME-03, M-63): o
    `pyproject.toml` lista os pacotes um a um, e o esquecido sairia do wheel calado."""
    import zipfile

    from scripts.verificar_empacotamento import nome_no_wheel, pacotes_do_core, verificar_wheel

    pacotes = pacotes_do_core(RAIZ)
    assert "core/estrutura/__init__.py" in pacotes
    wheel = tmp_path / "pyboxeditor-0.1.0-py3-none-any.whl"
    with zipfile.ZipFile(wheel, "w") as arquivo:
        for recurso in RECURSOS_OBRIGATORIOS:
            arquivo.writestr(nome_no_wheel(recurso, "pyboxeditor-0.1.0"), "")
        for pacote in pacotes:
            if pacote != "core/estrutura/__init__.py":
                arquivo.writestr(pacote, "")
    assert verificar_wheel(wheel, RAIZ) == ["core/estrutura/__init__.py"]
