# PyBoxEditor — regras para quem trabalha neste repositório

OCR de livros de xadrez com editor de livros, em Python e Tkinter. Três fluxos numa base
só: a janela principal (boxes e OCR da página digitalizada), o documento editorial (fila de
suspeitas e exportação) e o editor de livros (`appy.py --editor`). O mapa está em
[README.md](README.md) e [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md); o vocabulário e as
invariantes, em [CONTEXT.md](CONTEXT.md).

## Rodar e testar

- O aplicativo roda com o Python do sistema, onde está o torch que ele usa:
  `py -3.13 appy.py` (ou `--editor livro.epub`). A suíte roda no `.venv`:
  `.venv\Scripts\python.exe -m pytest -q -m "not slow"` (uns cinco minutos) e, à parte,
  `-m "slow and not gui"`. Em testes avulsos, `-p no:cacheprovider` evita o cache de um
  processo anterior.
- No Windows, teste e script que abrem janela rodam sempre na área de trabalho oculta, para
  não atrapalhar quem está usando o computador: `.venv\Scripts\python.exe
  scripts/em_area_oculta.py -m pytest -q -m "not slow"` (os argumentos são os do Python).
- Teste mede o que o código faz, nunca como ele está escrito: espião ou `monkeypatch`
  sobre a chamada, e não `inspect.getsource` (`tests/test_grafia_nominal.py` recusa; os
  dublês das ações da janela estão em `tests/acoes_falsas.py`). Regra sobre um arquivo
  inteiro (as varreduras por AST) lê o arquivo do disco.
- O gate da CI (`.github/workflows/ci.yml`) é `compileall`, `ruff check core ui appy.py
  config scripts tests` (E e F, 120 colunas), a coleta, o wheel conferido por
  `scripts/verificar_empacotamento.py --wheel` e os dois passos do pytest (`-m "not slow"`,
  com os testes de janela, e `-m "slow and not gui"`), em Linux com Xvfb, o Tesseract
  (eng, por), o Java do epubcheck, o torch do índice CPU e as versões de `constraints.txt`
  (PD-27). Rode o mesmo `ruff` antes de todo commit. Atalho de teclado novo se confere
  também no X11: lá os eventos virtuais do Tk têm outros acordes (o `<<SelectAll>>` é só
  `Ctrl+/`). O `pytest.ini` tem `--strict-markers`: marca nova se registra lá.
  Teste sem o dado ou o display de que precisa sai por `pytest.skip("motivo")`, nunca por
  `return` (`tests/test_testes_honestos.py` recusa). O piso é o Python 3.11, o que a matriz
  testa; as versões das dependências estão fixadas em `constraints.txt`, e trocar uma é
  mudança medida. O wheel se confere com `scripts/verificar_empacotamento.py --wheel`.
- Dado e recurso saem de `config.paths`, nunca do cwd: a base de treino é
  `pasta_de_treino()` (a suíte a reaponta por `PYBOXEDITOR_TRAINING_DIR`), e fonte e peça
  são `recurso()`, que acha também o `share` de um wheel instalado.
- Antes de um push, exporte o `HEAD` limpo (`git archive HEAD | tar -x -C pasta`) e rode a
  suíte lá: sem o `custom_model.pth`, sem arquivos sem rastreio — é o que a CI vê. Testes
  que dependem de dado fora do git pulam com `skipif`, nunca falham.
- Janela do Tk só se mede com o processo DPI-aware, como o `appy` faz; senão sai 25 %
  maior. A conferência de DOCX é pelo Word por COM; a de HTML, pelo Edge headless.

## Código

- Português em nomes, docstrings e mensagens. O docstring de módulo diz o que o módulo é,
  por que existe e em que fase entrou (F-nn no `ROADMAP.md`, ED-nn no do editor, PD-nn
  nas pendências); o roadmap registra o que foi medido antes de dar a fase por concluída.
- **Caminho de produção e biblioteca de inspeção são coisas distintas.** O leitor é
  `core/livro.py` (com `pdf_nativo.py` e `diagrama.py`); a fachada editorial de produção
  nasce de `core.editorial_legacy.pipeline_de_producao`. O pacote `core/biblioteca/`
  (`ocr_phase3`, `ocr_phase4`, `ocr_layout`, `abbyy_ocr`) é biblioteca de inspeção: não
  ligue produto novo nele (`docs/ROADMAP_IMPLEMENTACAO_OCR.md`). EPUB e DOCX do OCR saem
  por `core/exportar.py`; os do editor, por `core/editor/` — dois escritores, por decisão
  medida (ED-12).
- Cor de interface só em `ui/tema.py` (um teste recusa `#RRGGBB` à mão em `ui/*.py`; o
  `ui/editor/` fica fora do teste e tem as suas, do papel e do realce de sintaxe);
  caminho de dado só por `config.paths`, nunca um nome solto resolvido no cwd; a suíte
  nunca grava na pasta de dados do usuário (`tests/conftest.py` a reaponta).
- Toda mudança na leitura vem com número: o A/B das páginas de referência
  (`scripts/ab_ocr_livro.py`), a rodada do corpus (`scripts/rodada_do_corpus.py`) ou a
  medida da fase. "Medido, não estimado" é a regra dos documentos.
- Codificação: UTF-8 sem BOM e LF em todo texto (`.gitattributes` normaliza;
  `tests/test_codificacao.py` falha com mojibake ou byte fora de UTF-8;
  `python scripts/conferir_codificacao.py --corrigir` conserta). Mojibake de propósito leva
  `mojibake intencional` na linha. Patch com acento ou figurina vai por arquivo, nunca por
  heredoc no console cp1252. Script em Python que regrava texto abre com
  `newline="\n"`: o modo texto do Windows troca `\n` por CRLF e desfaz a normalização.
- Trabalho pesado nunca toca em widget: passa por `BackgroundTask`/`_run_task`, e o callback
  volta na thread do Tk.
- Log, não `print`: `from core.log import logger` e `log = logger(__name__)` no módulo; o
  `except` que engole uma exceção diz no log o que deixou de fazer — WARNING se a saída
  mudou sem o usuário saber, INFO para a degradação esperada, DEBUG para o que só interessa
  a quem depura; `uma_vez` para o aviso que sairia a cada parágrafo. O arquivo é
  `pyboxeditor.log` na pasta de dados; `tests/test_log.py` recusa `print` e logger fora do
  tronco em `core`.

## Git

- Commits direto no `master`, sem branch de trabalho, salvo pedido explícito. `git add` com
  caminhos explícitos, nunca `-A` nem `.`: bases de treino soltas, PDFs de livros, pesos e
  saída de treino ficam fora (ver `.gitignore`). Push só quando pedido.
- A mensagem é uma frase que diz o que mudou para quem usa o programa, depois o porquê e o
  que foi medido, e fecha com `Suíte: N passed`. Nada de "fix", "wip" ou "update".
- Não se commita `*.pth` (fora `core/dados/`), PDF de livro, base sintética nem relatório
  de treino.

## Onde está o quê

| Quero… | Olho em… |
|---|---|
| mudar a leitura da página digitalizada | `core/livro.py`, `core/services/ocr_service.py`, `core/geometria_da_linha.py` |
| mudar a leitura do PDF nascido digital | `core/pdf_nativo.py` |
| mudar o diagrama | `core/diagrama.py`, `core/deteccao_de_tabuleiro.py`, `core/render_diagrama.py` |
| mudar a exportação EPUB/DOCX do OCR | `core/exportar.py` (o escritor de produção) |
| mudar o documento editorial ou a fila | `core/editorial_model.py`, `editorial_adapters.py`, `editorial_review.py`, `editorial_suspeitas.py` |
| mudar o editor de livros | `core/editor/` (sem Tk) e `ui/editor/` (a janela) |
| mudar a janela principal | `ui/main_window.py` (estado, layout, teclas); os fluxos em `ui/documento.py`, `ui/reconhecimento.py`, `ui/treino.py`, `ui/exportacao.py`; o menu em `ui/menu_principal.py`; diálogos em `ui/dialogo_*.py` |
| medir | `scripts/` e `scripts/medidas/` (os `medir_*.py` de cada fase, rodados da raiz) |
