"""
Roda um comando numa área de trabalho oculta do Windows, e nenhuma janela aparece.

**Por que isto existe.** Os testes de janela abrem dezenas de janelas do Tk, que piscam
na tela e tomam o foco de quem está usando o computador para outra coisa. O Windows
permite mais de uma área de trabalho por sessão (`CreateDesktopW`); um processo criado
numa que não é a visível desenha lá as suas janelas, e os filhos dele herdam a área.
É o papel que o Xvfb faz na CI.

Uso, da raiz do projeto:

    .venv\\Scripts\\python.exe scripts/em_area_oculta.py -m pytest -q -m "not slow"
    .venv\\Scripts\\python.exe scripts/em_area_oculta.py --comando programa.exe argumento

Sem `--comando`, os argumentos vão para o mesmo Python que roda este script. A saída e o
código de saída são os do comando, e interrompê-lo encerra também os processos que ele
abriu. Fora do Windows o comando roda direto.

**O que não cobre:** a área de transferência é da sessão, e não da área de trabalho; e um
programa aberto por COM (o Word da conferência de DOCX) nasce na área visível, porque quem
o cria é o Windows, e não o comando.
"""

import os
import subprocess
import sys

INFINITO = 0xFFFFFFFF
GENERIC_ALL = 0x10000000
STARTF_USESTDHANDLES = 0x100
HANDLE_FLAG_INHERIT = 1
CREATE_SUSPENDED = 0x4
JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x2000
JOB_EXTENDED_LIMIT_INFORMATION = 9


def _rodar_no_windows(comando):
    import ctypes
    from ctypes import wintypes

    class StartupInfo(ctypes.Structure):
        _fields_ = [
            ("cb", wintypes.DWORD), ("lpReserved", wintypes.LPWSTR),
            ("lpDesktop", wintypes.LPWSTR), ("lpTitle", wintypes.LPWSTR),
            ("dwX", wintypes.DWORD), ("dwY", wintypes.DWORD),
            ("dwXSize", wintypes.DWORD), ("dwYSize", wintypes.DWORD),
            ("dwXCountChars", wintypes.DWORD), ("dwYCountChars", wintypes.DWORD),
            ("dwFillAttribute", wintypes.DWORD), ("dwFlags", wintypes.DWORD),
            ("wShowWindow", wintypes.WORD), ("cbReserved2", wintypes.WORD),
            ("lpReserved2", ctypes.c_void_p), ("hStdInput", wintypes.HANDLE),
            ("hStdOutput", wintypes.HANDLE), ("hStdError", wintypes.HANDLE),
        ]

    class ProcessInformation(ctypes.Structure):
        _fields_ = [
            ("hProcess", wintypes.HANDLE), ("hThread", wintypes.HANDLE),
            ("dwProcessId", wintypes.DWORD), ("dwThreadId", wintypes.DWORD),
        ]

    class LimitesDoJob(ctypes.Structure):
        # JOBOBJECT_EXTENDED_LIMIT_INFORMATION; só `LimitFlags` interessa aqui.
        _fields_ = [
            ("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
            ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
            ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
            ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD),
            ("SchedulingClass", wintypes.DWORD), ("IoInfo", ctypes.c_uint64 * 6),
            ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t),
            ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t),
        ]

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.CreateDesktopW.restype = wintypes.HANDLE
    user32.CreateDesktopW.argtypes = [
        wintypes.LPCWSTR, ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p]
    user32.CloseDesktop.argtypes = [wintypes.HANDLE]
    kernel32.GetStdHandle.restype = wintypes.HANDLE
    kernel32.GetStdHandle.argtypes = [wintypes.DWORD]
    kernel32.SetHandleInformation.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.DWORD]
    kernel32.CreateProcessW.argtypes = [
        wintypes.LPCWSTR, wintypes.LPWSTR, ctypes.c_void_p, ctypes.c_void_p, wintypes.BOOL, wintypes.DWORD,
        ctypes.c_void_p, wintypes.LPCWSTR, ctypes.POINTER(StartupInfo), ctypes.POINTER(ProcessInformation)]
    kernel32.CreateJobObjectW.restype = wintypes.HANDLE
    kernel32.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
    kernel32.SetInformationJobObject.argtypes = [
        wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    kernel32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    kernel32.ResumeThread.argtypes = [wintypes.HANDLE]
    kernel32.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
    kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]

    def conferir(resultado):
        if not resultado:
            raise ctypes.WinError(ctypes.get_last_error())
        return resultado

    nome = f"pyboxeditor-oculta-{os.getpid()}"
    area = conferir(user32.CreateDesktopW(nome, None, None, 0, GENERIC_ALL, None))
    job = None
    processo = ProcessInformation()
    try:
        job = conferir(kernel32.CreateJobObjectW(None, None))
        limites = LimitesDoJob(LimitFlags=JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE)
        conferir(kernel32.SetInformationJobObject(
            job, JOB_EXTENDED_LIMIT_INFORMATION, ctypes.byref(limites), ctypes.sizeof(limites)))

        inicio = StartupInfo(cb=ctypes.sizeof(StartupInfo), lpDesktop=nome, dwFlags=STARTF_USESTDHANDLES)
        for campo, padrao in (("hStdInput", -10), ("hStdOutput", -11), ("hStdError", -12)):
            alca = kernel32.GetStdHandle(padrao & 0xFFFFFFFF)
            if alca:
                kernel32.SetHandleInformation(alca, HANDLE_FLAG_INHERIT, HANDLE_FLAG_INHERIT)
                setattr(inicio, campo, alca)

        # Suspenso até entrar no job: assim nenhum neto escapa do encerramento.
        linha = ctypes.create_unicode_buffer(subprocess.list2cmdline(comando))
        conferir(kernel32.CreateProcessW(
            None, linha, None, None, True, CREATE_SUSPENDED, None, None,
            ctypes.byref(inicio), ctypes.byref(processo)))
        if not kernel32.AssignProcessToJobObject(job, processo.hProcess):
            erro = ctypes.WinError(ctypes.get_last_error())
            kernel32.TerminateProcess(processo.hProcess, 1)
            raise erro
        kernel32.ResumeThread(processo.hThread)

        # Em fatias, para o Ctrl+C ser atendido durante a espera.
        while kernel32.WaitForSingleObject(processo.hProcess, 200) != 0:
            pass
        codigo = wintypes.DWORD()
        conferir(kernel32.GetExitCodeProcess(processo.hProcess, ctypes.byref(codigo)))
        return codigo.value
    finally:
        for alca in (processo.hThread, processo.hProcess, job):
            if alca:
                kernel32.CloseHandle(alca)
        user32.CloseDesktop(area)


def rodar(comando):
    """Roda `comando` (uma lista) fora da vista e devolve o código de saída dele."""
    if sys.platform != "win32":
        return subprocess.call(comando)
    return _rodar_no_windows(comando)


def main(argumentos=None):
    argumentos = list(sys.argv[1:] if argumentos is None else argumentos)
    if argumentos[:1] == ["--comando"]:
        comando = argumentos[1:]
    else:
        comando = [sys.executable, *argumentos] if argumentos else []
    if not comando:
        print(__doc__)
        return 2
    try:
        return rodar(comando)
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    # `os._exit` aceita os códigos do Windows acima de 2**31 (0xC0000005), que `sys.exit` recusa.
    codigo_de_saida = main()
    sys.stdout.flush()
    os._exit(codigo_de_saida if codigo_de_saida < 2 ** 31 else codigo_de_saida - 2 ** 32)
