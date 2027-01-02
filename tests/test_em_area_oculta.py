"""
O lançador da área de trabalho oculta (`scripts/em_area_oculta.py`): o comando roda fora
da área visível, e a saída e o código de saída continuam sendo os dele.
"""

import os
import subprocess
import sys

import pytest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LANCADOR = os.path.join(RAIZ, "scripts", "em_area_oculta.py")

NOME_DA_AREA = """
import ctypes
from ctypes import wintypes
u, k = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32")
u.GetThreadDesktop.restype = wintypes.HANDLE
u.GetUserObjectInformationW.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p]
nome = ctypes.create_unicode_buffer(256)
u.GetUserObjectInformationW(u.GetThreadDesktop(k.GetCurrentThreadId()), 2, nome, 512, None)
print(nome.value)
"""


def _lancar(*argumentos):
    return subprocess.run([sys.executable, LANCADOR, *argumentos], capture_output=True, text=True, timeout=60)


def test_a_saida_e_o_codigo_sao_os_do_comando():
    feito = _lancar("-c", "import sys; print('dois termos'); print('aviso', file=sys.stderr); sys.exit(7)")
    assert feito.returncode == 7
    assert feito.stdout.strip() == "dois termos"
    assert feito.stderr.strip() == "aviso"


def test_o_comando_e_o_filho_dele_rodam_na_area_oculta():
    if sys.platform != "win32":
        pytest.skip("área de trabalho oculta só existe no Windows")
    direto = _lancar("-c", NOME_DA_AREA)
    assert direto.stdout.startswith("pyboxeditor-oculta-"), direto.stderr
    neto = _lancar("-c", f"import subprocess, sys; subprocess.run([sys.executable, '-c', {NOME_DA_AREA!r}])")
    assert neto.stdout.startswith("pyboxeditor-oculta-"), neto.stderr


def test_sem_comando_mostra_o_uso():
    assert _lancar().returncode == 2
