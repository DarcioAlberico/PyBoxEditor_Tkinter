"""Caminhos persistentes da aplicação, separados do código instalado."""

from __future__ import annotations

import os
import sys
from pathlib import Path


APP_NAME = "PyBoxEditor"


def projeto_dir() -> Path:
    """Diretório do projeto/aplicação onde ficam os pesos empacotados."""
    return Path(__file__).resolve().parent.parent


def _raizes_de_recursos() -> tuple[Path, ...]:
    """Raízes de dados em ordem de precedência, incluindo um wheel instalado.

    O cwd não entra (RG-02a, R-43 da revisão geral 2): com ele na frente, um
    `custom_model.pth` ou um `core/dados/*.pth` largado na pasta de onde o programa foi
    aberto passava a ser o peso da leitura, sem ninguém saber.
    """
    candidatos = (
        projeto_dir(),
        Path(sys.prefix) / "share" / APP_NAME,
        Path(sys.prefix) / "share" / APP_NAME.lower(),
    )
    resultado = []
    for raiz in candidatos:
        raiz = raiz.resolve()
        if raiz not in resultado:
            resultado.append(raiz)
    return tuple(resultado)


def recurso(relativo: str | Path) -> Path:
    """Um arquivo ou pasta que viaja com o programa (as fontes de diagrama, as peças).

    Procura nas raízes de recurso — o projeto e, instalado por wheel, o `share` onde os
    `data-files` caem — e, sem achar, devolve o caminho no projeto, para a mensagem de
    erro de quem chama apontar onde ele devia estar. Antes, quem lia esses recursos os
    achava por `__file__`, que num wheel aponta o `site-packages`, onde eles não estão
    (RG-02a, R-41 da revisão geral 2).
    """
    for raiz in _raizes_de_recursos():
        candidato = raiz / relativo
        if candidato.exists():
            return candidato
    return projeto_dir() / relativo


def _primeiro_arquivo(nome: str, fallback: Path | None = None) -> Path:
    for raiz in _raizes_de_recursos():
        candidato = raiz / nome
        if candidato.is_file():
            return candidato
    return fallback or (projeto_dir() / nome)


def caminhos_modelo_linha() -> tuple[Path, Path]:
    """Localiza os pesos do OCR de linhas independentemente do cwd.

    A UI pode ser aberta por atalho, IDE ou pelo terminal. Nesses casos o
    diretório de trabalho nem sempre é a raiz do projeto, embora os pesos
    continuem ao lado do código: vale a raiz do projeto (e, instalado, o `share`),
    nunca o cwd.
    """
    candidatos = _raizes_de_recursos()
    for raiz in candidatos:
        modelo, meta = raiz / "text_line_model.pth", raiz / "text_line_model.json"
        if modelo.exists() and meta.exists():
            return modelo, meta
    raiz = projeto_dir()
    return raiz / "text_line_model.pth", raiz / "text_line_model.json"


def completar_modelo_linha(modelo: str | Path | None = None,
                           meta: str | Path | None = None) -> tuple[Path, Path]:
    """Os caminhos do modelo de linha pedidos, com os de `caminhos_modelo_linha`
    onde faltarem.

    É o padrão de todo `destino`/`meta`/`model_path` do treino e da leitura de
    linha. Eram nomes soltos (`"text_line_model.pth"`), e o treino gravava no
    cwd de quem abriu o programa enquanto a leitura procurava na raiz.
    """
    if modelo is None or meta is None:
        padrao, padrao_meta = caminhos_modelo_linha()
        modelo = padrao if modelo is None else modelo
        meta = padrao_meta if meta is None else meta
    return Path(modelo), Path(meta)


def manifesto_do_corpus() -> Path:
    """O manifesto do corpus de referência, que o portão do retreino mede (PD-23).

    O manifesto é versionado; os PDFs e as referências que ele aponta, não — fora
    da máquina de quem tem os livros, ele existe e não mede nada, e o portão diz
    isso em vez de fingir que mediu.
    """
    return projeto_dir() / "benchmarks" / "corpus_v2.json"


def pasta_das_rodadas() -> Path:
    """Onde a rodada do corpus grava o que mediu (ME-00a, M-25 do motor de estrutura).

    Era `Path("benchmarks/rodadas")`, resolvido no cwd: aberta de outra pasta, a rodada
    gravava ali e comparava com nada. O JSON de números de cada rodada é versionado, por
    isso o padrão é a pasta do projeto, e não a de dados do usuário; as predições que
    `--gravar-predicoes` deixa ao lado (`*.predicoes.jsonl`, texto de livro) ficam fora
    do git pelo `.gitignore`. `PYBOXEDITOR_RODADAS_DIR` reaponta a pasta — é o que a
    suíte faz (`tests/conftest.py`).
    """
    base = os.environ.get("PYBOXEDITOR_RODADAS_DIR")
    if base:
        return Path(base)
    return projeto_dir() / "benchmarks" / "rodadas"


def repositorio_do_abbychesscraft() -> Path:
    """A árvore do AbbyChessCraft, o outro programa que importa este `core` (ME-00a).

    Mora ao lado do projeto (`../AbbyChessCraft`); `PYBOXEDITOR_ABBY_DIR` a reaponta.
    Quem a usa — o teste da spec do motor de estrutura, que confere os campos novos
    contra as subclasses de lá, e a contagem de falhas da suíte dele — pula quando
    ela não existe, que é o caso da CI.
    """
    base = os.environ.get("PYBOXEDITOR_ABBY_DIR")
    if base:
        return Path(base)
    return projeto_dir().parent / "AbbyChessCraft"


def gabarito_trancado_dir() -> Path:
    """Onde ficam as anotações trancadas do gabarito do agente (ME-01, M-75 do motor de estrutura).

    Fora do repositório, ofuscadas: quem implementa o motor não pode vê-las nem saber de que páginas
    são (no git fica só `benchmarks/estrutura/trancadas.json`, com os SHA). O padrão é a pasta de
    dados do usuário; `PYBOXEDITOR_TRANCADO_DIR` reaponta — é o que a suíte faz.
    """
    base = os.environ.get("PYBOXEDITOR_TRANCADO_DIR")
    return Path(base) if base else data_dir() / "gabarito_trancado"


def manifesto_de_proveniencia() -> Path:
    """Os livros cujas páginas nunca entram na base de treino (ME-02a, M-26 do motor de estrutura).

    São os da régua: os PDFs do corpus real, o do corpus por construção e as réguas externas, pelo
    SHA-256 do arquivo. O coletor recusa o livro que está nele; sem o manifesto (o wheel não leva o
    `benchmarks/`), não recusa nada e diz isso no log. `PYBOXEDITOR_PROVENIENCIA` reaponta o arquivo.
    """
    base = os.environ.get("PYBOXEDITOR_PROVENIENCIA")
    return Path(base) if base else projeto_dir() / "benchmarks" / "proveniencia_recusada.json"


def deposito_de_predicoes() -> Path:
    """Onde o corpus por construção guarda as predições já lidas (ME-02a, M-69 do motor de estrutura).

    Uma leitura de página degradada custa de 5 a 8 s, e uma rodada do corpus por construção são
    centenas delas por braço: o depósito, chaveado pelo SHA da imagem, pelas versões e pelo hash dos
    arquivos da leitura, devolve o "antes" de uma fase sem ler de novo. É texto de livro, por isso fica
    fora do repositório, na pasta de dados do usuário; `PYBOXEDITOR_DEPOSITO_DIR` reaponta — é o que a
    suíte faz.
    """
    base = os.environ.get("PYBOXEDITOR_DEPOSITO_DIR")
    return Path(base) if base else data_dir() / "deposito_de_predicoes"


def pasta_do_real_ampliado() -> Path:
    """Onde ficam as referências e as folhas do real ampliado (ME-02c, M-86 e M-87 do motor de estrutura).

    As referências são texto de livro, transcrito pelas sessões de agente, e as folhas são recortes
    das páginas: nada disso entra no repositório (no git fica só o manifesto, com os SHA). O padrão é
    a pasta de dados do usuário; `PYBOXEDITOR_REAL_AMPLIADO_DIR` reaponta — é o que a suíte faz.
    """
    base = os.environ.get("PYBOXEDITOR_REAL_AMPLIADO_DIR")
    return Path(base) if base else data_dir() / "real_ampliado"


def pasta_dos_livros() -> Path:
    """Os PDFs digitalizados do usuário de que sai o real ampliado (ME-02c, M-86 do motor de estrutura).

    Não entram no git. O padrão é a pasta `PDF/` do projeto; `PYBOXEDITOR_LIVROS_DIR` reaponta — é o
    que a suíte faz, e o que um worktree, que não tem a pasta, precisa.
    """
    base = os.environ.get("PYBOXEDITOR_LIVROS_DIR")
    return Path(base) if base else projeto_dir() / "PDF"


def corpus_de_epubs() -> Path:
    """A pasta dos EPUBs de terceiros com que se mede a ida e volta do editor (RG-10, R-26).

    Os livros são do usuário e não entram no git: a pasta mora **ao lado** do projeto
    (`../corpus_epub`), e `PYBOXEDITOR_CORPUS_EPUB` a reaponta — num worktree, por
    exemplo, onde "ao lado" é outra pasta. A medida pula com aviso se ela não existe.
    """
    base = os.environ.get("PYBOXEDITOR_CORPUS_EPUB")
    if base:
        return Path(base)
    return projeto_dir().parent / "corpus_epub"


def dado_do_projeto(nome: str) -> Path:
    """Um arquivo ou pasta de dados que vive ao lado do código, sem depender do cwd.

    É a mesma regra de `caminhos_modelo_linha`, para as bases que o treino de
    linhas lê: a rotulada e a sintética. Com o nome solto
    (`Path("training_data_linhas")`), o app aberto por atalho rotulava linhas
    numa pasta e treinava de outra (item 9 da `docs/REVISAO_MODOS_OCR.md`).
    Vale a raiz do projeto, e o cwd não conta: a versão anterior aceitava o que já
    existisse no cwd, e com isso uma pasta de mesmo nome largada noutro lugar
    sombreava a base do projeto (RG-02a, R-43 da revisão geral 2). O que o treino
    **grava** fica ao lado do modelo (`relatorio_de_linhas`, `modelo_de_lingua`).
    """
    return projeto_dir() / nome


def pasta_de_treino() -> Path:
    """A base de amostras do k-NN e da rede de glifos (`training_data/`).

    `PYBOXEDITOR_TRAINING_DIR` reaponta a pasta — é o que mantém a suíte longe da base
    real (`tests/conftest.py`). Numa árvore do projeto, a base mora ao lado do código;
    instalado por wheel, o projeto fica no `site-packages`, onde não se grava, e a base
    vai para a pasta de dados do usuário. Antes, o padrão era o nome solto
    `"training_data"`, resolvido no cwd (RG-02a, R-43 da revisão geral 2).
    """
    base = os.environ.get("PYBOXEDITOR_TRAINING_DIR")
    if base:
        return Path(base)
    raiz = projeto_dir()
    if (raiz / "pyproject.toml").is_file():
        return raiz / "training_data"
    return data_dir() / "training_data"


def pasta_de_linhas() -> Path:
    """A base de linhas rotuladas (`rec_gt.txt` + `images/`)."""
    return dado_do_projeto("training_data_linhas")


def pasta_de_linhas_sinteticas() -> Path:
    """As variações sintéticas que o treino usa quando a base é pequena."""
    return dado_do_projeto("training_data_linhas_sintetico")


def relatorio_de_linhas(extensao: str = ".txt", modelo: str | Path | None = None) -> Path:
    """O relatório do treino de linhas (`.txt` para ler, `.json` para máquina).

    Mora **ao lado do modelo** que o treino gerou, como o
    `ocr_training_state.json` e o manifesto dos pesos: o pacote do modelo de
    linha fica junto, e um treino apontado para outra pasta — a do teste, a de
    um experimento — não escreve na raiz do projeto.
    """
    return completar_modelo_linha(modelo)[0].with_name("text_line_training_report" + extensao)


def avaliacao_de_linhas(modelo: str | Path | None = None) -> Path:
    """O resultado de "Avaliar modelo de linhas", ao lado do modelo avaliado."""
    return completar_modelo_linha(modelo)[0].with_name("text_line_evaluation.json")


def modelo_de_lingua(modelo: str | Path | None = None) -> Path:
    """O léxico estatístico que o treino do pacote grava, ao lado do modelo."""
    return completar_modelo_linha(modelo)[0].with_name("ocr_language_model.json")


def caminhos_dos_pesos() -> dict[str, Path]:
    """Os três pesos que decidem a leitura de uma página.

    São eles que o cache do caminho novo tem de levar na chave: trocar o modelo
    e reaproveitar o resultado gravado é servir a leitura do modelo velho como
    se fosse a do novo (item 7 da revisão de 2026-09-18). Os nomes são os
    mesmos de `core.diagrama.CAMINHO_MODELO`/`CAMINHO_OCUPACAO` e do padrão do
    `LearningService` — e há teste que prende os três a estes caminhos, porque
    a duplicação aqui é o preço de não importar `cv2` para saber onde eles
    estão.
    """
    raiz = projeto_dir()
    return {"glifos": _primeiro_arquivo("custom_model.pth"),
            "diagrama": _primeiro_arquivo("core/dados/diagrama_modelo.pth",
                                          raiz / "core" / "dados" / "diagrama_modelo.pth"),
            "ocupacao": _primeiro_arquivo("core/dados/ocupacao_modelo.pth",
                                          raiz / "core" / "dados" / "ocupacao_modelo.pth")}


def caminhos_modelo_glifos() -> tuple[Path, Path]:
    """Modelo e metadados da rede de glifos, também quando instalada via wheel."""
    modelo = caminhos_dos_pesos()["glifos"]
    return modelo, _primeiro_arquivo("model_meta.json", modelo.parent / "model_meta.json")


def cache_ocr_dir() -> Path:
    """Onde o resultado por página do caminho novo é guardado.

    Fora do projeto, junto do resto do que é do usuário: o cwd de quem abre o
    programa por atalho não é a raiz, e um cache que cai na pasta corrente é um
    cache que nunca acerta duas vezes. `PYBOXEDITOR_CACHE_DIR` reaponta a pasta
    — é o que mantém a suíte de testes fora do `AppData` de quem a roda.

    **Ele não é podado por ninguém.** Cada página guardada é um JSON de alguns
    KB, e a chave inclui os pesos, então uma troca de modelo deixa o que ficou
    para trás sem uso — apagar a pasta é seguro a qualquer momento.
    """
    base = os.environ.get("PYBOXEDITOR_CACHE_DIR")
    return (Path(base) if base else data_dir() / "cache") / "ocr"


def data_dir() -> Path:
    """Diretório gravável por usuário para configurações e diagnósticos."""
    if sys.platform.startswith("win"):
        base = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA")
        if base:
            return Path(base) / APP_NAME
    elif os.environ.get("XDG_DATA_HOME"):
        return Path(os.environ["XDG_DATA_HOME"]) / APP_NAME
    return Path.home() / ".local" / "share" / APP_NAME


def settings_path() -> Path:
    return data_dir() / "settings.json"


def crash_log_path() -> Path:
    return data_dir() / "crash_log.txt"


def ensure_data_dir() -> Path:
    caminho = data_dir()
    caminho.mkdir(parents=True, exist_ok=True)
    return caminho
