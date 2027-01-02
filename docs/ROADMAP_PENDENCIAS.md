# Roadmap — o que sobrou dos outros roadmaps

Versão: 1.1
Data: 2026-09-29, revista em 2026-11-25
Status: código fechado — das PD da revisão geral 2 (PD-24 a PD-28), as quatro de código fecharam
em 2026-11-25, e a PD-28 espera dado do usuário; Onda 6 aberta (dado do usuário)

Documento de fechamento. Reúne, num lugar só, o que os quatro roadmaps anteriores
registraram como aberto e não retomaram:
[`../ROADMAP.md`](../ROADMAP.md) (fases `F`), [`ROADMAP_EDITOR.md`](ROADMAP_EDITOR.md)
(`ED-`), [`ROADMAP_OCR.md`](ROADMAP_OCR.md) (`OCR-`) e
[`ROADMAP_IMPLEMENTACAO_OCR.md`](ROADMAP_IMPLEMENTACAO_OCR.md) com a §5 de
[`REVISAO_MODOS_OCR.md`](REVISAO_MODOS_OCR.md). As fases daqui usam o prefixo `PD-`
para não colidir com a numeração `F`, que o usuário continua usando em paralelo. Cada
fase cita a origem (fase e linha do documento de origem, em 2026-09-29).

## Princípios

- **Medir antes de decidir** continua valendo: uma regra nova só entra com a tabela que a
  escolhe (o molde é o da F118→F119, onde o teto de candidatos sugerido foi medido e
  **reprovado** — não reintroduzir).
- Toda fase termina com teste que falha sem ela, a suíte `-m "not slow"` verde no `.venv`,
  e uma seção de registro aqui.
- Mexer só no que a fase precisa; a árvore tem trabalho alheio sem commit. Commit apenas a
  pedido, com `git add` seletivo.
- O que depende de **dado do usuário** (rótulo, transcrição, conferência à mão) ou de
  **retreino** do modelo fica na Onda 6: está escrito o que falta, e ninguém o simula.

## Visão geral

| Onda | Fases | Natureza | Depende de |
|---|---|---|---|
| 0 | PD-00 | Trazer para a árvore o que já está pronto em worktrees | — |
| 1 | PD-01, PD-02 | Robustez da interface (nada trava a thread do Tk) | — |
| 2 | PD-03, PD-04, PD-05 | Tabela e layout | — |
| 3 | PD-06, PD-07, PD-08, PD-09, PD-21 | Exportação e tipografia | — |
| 4 | PD-10, PD-11, PD-12 | Texto corrido | — |
| 5 | PD-13, PD-14 | Medidas que podem virar produção | medição |
| 6 | PD-15 … PD-19 | Bloqueadas | rótulo, retreino, material externo |
| 7 | PD-22, PD-23 | A forma do código: a janela principal por fluxos, a outra metade do ciclo do leitor, e o portão do retreino | — |

---

## Onda 0 — o que está pronto e solto

### PD-00 — Integrar os worktrees

Trabalho feito, testado e nunca levado à árvore principal:

- **F121** (worktree `elegant-napier-6cb645`): a referência do veto de tamanho pergunta à
  linha — o sumário pontilhado deixa de sair `'` (ROADMAP F112, "achado de passagem").
- **Zip com data em UTC** (worktree `beautiful-grothendieck-cd2add`): EPUB/DOCX
  byte-idênticos — fecha a oscilação de `test_o_epub_do_round_trip_e_byte_identico` (F120).
- **`tests/conftest.py`** (worktree `angry-bell-bc2ffb`): a suíte deixa de gravar no
  `%LOCALAPPDATA%` do usuário.

**Aceite:** os três testes novos (`test_f121_pontilhado.py`, `test_exportacao_reprodutivel.py`,
`test_pasta_de_dados_da_suite.py`) passam na árvore principal junto com a suíte.

---

## Onda 1 — nada trava a thread da interface

### PD-01 — A sondagem do Tesseract com prazo, e o disjuntor na janela

Origem: F124, "O que fica registrado" (ROADMAP.md ~14343).

- `tesseract_disponivel` chama `--version`/`--list-langs` por `subprocess.run(timeout=)`
  em vez do pytesseract (que não aceita prazo nessas chamadas); prazo curto, e o
  executável que não responde conta como indisponível, com motivo.
- A janela ganha o disjuntor que o `livro.extrair` já tem: depois de N boxes/páginas
  seguidos com `TesseractSemResposta`, desiste do motor para o resto da tarefa e avisa.

**Aceite:** com um executável falso que dorme, a sondagem volta dentro do prazo; o
preenchimento da janela para de consultar o motor depois do limite.

### PD-02 — A régua da camada fora da thread, e a prova por programação dinâmica

Origem: F119, "O que fica registrado" (~13885).

- `pdf_nativo.amostrar` (5,5 s no livro do Darcy Lima) sai da thread do Tk: a caixa de
  exportação abre na hora e a régua chega depois.
- `provar_letras` deixa de enumerar `5^(n-1)` partições: é um máximo de mínimos numa
  cadeia, e sai por programação dinâmica — com resultado **idêntico** ao atual (teste de
  equivalência contra a enumeração em entradas pequenas).

---

## Onda 2 — tabela e layout

### PD-03 — As três pendências da tabela

Origem: F72 (~9524, 9631–9640).

- duas tabelas na mesma página saem como duas;
- a célula de duas linhas guarda a quebra;
- a moldura da tabela deixa de virar box descartado na janela.

### PD-04 — O título de duas linhas sobre a calha

Origem: F70 (~9418). Primeiro contar quantas páginas do corpus têm o caso; só então
consertar.

### PD-05 — A coluna larga sem moldura (glossário)

Origem: F61/F70 (~8603, 9423). Distinguir tabela sem moldura de duas colunas. Medir antes.

---

## Onda 3 — exportação e tipografia

### PD-06 — Itálico

Origem: F111 (~12373). No molde da F105 (negrito): um campo para o run itálico, detecção
pela inclinação do traço ou pela camada de texto (F110) quando houver, e saída em
EPUB/DOCX/HTML.

### PD-07 — Capítulos pela camada de texto, e a aspa curva

Origem: F111 (~12366–12377). `DETECTAR_CAPITULOS` volta a ligar onde a camada tipográfica
(F110) diz o corpo do título; aspa reta vira curva na exportação.

### PD-08 — O cabeçalho do diagrama como texto

Origem: F60 (~8482). A faixa acima do diagrama sai pesquisável (texto), com `alt` que diz
o que é.

### PD-09 — A SkakNew no DOCX e no Word

Origem: F59 (~8438), F122 (~14115).

- conferir no Word (COM) se a SkakNew-Diagram CFF embutida renderiza; se não, converter
  com fontTools e renomear a família (LPPL);
- a SkakNew ganha rótulo de coordenada em glifo, e o DOCX deixa de cair para imagem;
- o escape do `"` igual no exportador e no editor.

### PD-21 — Dois escritores, não três

Origem: análise geral de 2026-10-06 (item 4), ED-12 (registro de 2026-09-21),
`docs/REVISAO_MODOS_OCR.md` §4.6.

Há três escritores de EPUB e DOCX: `core/exportar.py`, a primeira saída do OCR, que sai
direto das `PaginaExtraida` sem editor e é o que a fila de revisão regrava;
`core/editor/epub.py` e `docx_io.py`, os do editor de livros; e `editorial_export._epub`
e `_docx`, que escrevem o IR só na biblioteca (a fachada sem leitor e o `--biblioteca` do
`processar_editorial.py`), porque com páginas do leitor a fachada já desvia para o
`exportar.py` (`_export_legacy`).

**Decisão sobre os dois primeiros: convive** (ED-12), confirmada pela medição de
2026-10-06 (`scripts/medir_editor_vs_exportar.py --sintetico --paginas 30 --repeticoes 3`,
mediana):

| Formato | Quem escreve | Tempo | Tamanho | O que saiu |
|---|---|---|---|---|
| epub | histórico (`exportar.exportar`) | 15 ms | 172 KB | 31 capítulos, 210 parágrafos, 30 imagens |
| epub | editor (`epub.escrever`) | 30 ms | 48 KB | 31 capítulos, 210 parágrafos, 30 diagramas, 1 imagem |
| docx | histórico (`exportar.exportar`) | 260 ms | 42 KB | 30 capítulos, 539 parágrafos, 30 diagramas |
| docx | editor (`docx_io.escrever`) | 745 ms | 53 KB | 30 capítulos, 601 parágrafos, 30 diagramas |
| pdf | editor (`pdf_io.escrever`) — o histórico não faz | 912 ms | 879 KB | 90 páginas |

Cada um tem o seu dono, e nenhum é reescrito (§16 do editor).

**O terceiro é a pendência.** Dobrá-lo sobre o `exportar.py` pela volta sem perdas do IR
(`editorial_adapters.pagina_editorial_para_extraida`) é a simplificação certa, mas ele é
o único que carrega o sinal "não revisado" do diagrama que a §4.6 pinou como aceite
("sinal de não revisado mesmo em modo limpo"), e `core/exportar.py` não o tem — a dobra
apagaria um aceite. Na ordem:

- o `exportar.py` passa a levar o estado de revisão do diagrama ao `alt`/`figcaption` do
  EPUB e à legenda do DOCX, como já leva o lado a jogar lido ou assumido (§4.6);
- `tests/test_editorial_export_phase6.py`, `test_lado_a_jogar.py` (o EPUB e o DOCX do IR) e
  `test_adapter_sem_perdas.py` passam a conferir a semântica do escritor de produção —
  mimetype primeiro, o texto e o diagrama no XHTML do capítulo, o negrito em `run` — e
  não os nomes de arquivo do escritor do IR;
- `_epub` e `_docx` viram `pagina_editorial_para_extraida` + `exportar.exportar`, e
  `_export_legacy` deixa de ser um caminho à parte.

Aceite: o EPUB do IR de um diagrama `review_required` traz o sinal no `alt` e na
`figcaption`; `tests/test_aceitacao_formatos.py` passa sem mudar (a mesma sequência de
blocos); `core/` tem dois escritores de EPUB, e não três.

**Feita em 2026-10-10, na ordem do plano.** (1) A `Figura` ganhou `revisao_pendente`
(`None`, `True`, `False`), que `aplicar_revisao` preenche do estado do bloco
(`editorial_export.revisao_pendente`) — na cópia que vai ao escritor, nunca na página
do leitor, e só copia o que muda —, e o `exportar.py` carimba "não revisado" atrás do
lado a jogar no `alt` do EPUB e no `descr` do DOCX, e visível numa `<figcaption>` (nos
dois modos de diagrama, dentro de um `<figure>` que o editor de livros lê de volta como
legenda) e numa legenda do DOCX — só quando é `True`: o livro exportado direto da
leitura não muda um byte, e a ressalva sai em todos os modos, inclusive no limpo. (2)
`tests/test_editorial_export_phase6.py` e `test_lado_a_jogar.py` passaram a conferir o
escritor de produção: `mimetype` primeiro e sem compressão, `content.opf`, uma página
por XHTML, o PNG no zip, o FEN no `descr` da figura do DOCX. (3)
`EditorialExporter._epub`/`_docx` viraram `_pelo_escritor_de_producao` —
`aplicar_revisao` + `exportar.exportar` — e `EditorialPipeline._export_legacy` sumiu: a
fachada entrega ao exportador as páginas da leitura (as do seu extrator, ou as que a
janela lhe passa, cruas) com a revisão aplicada, e a janela deixou de aplicá-la por
conta própria. De quebra, a volta do IR reconhece o diagrama da Fase 4 (pelo `kind`,
sem PNG) e o desenha do FEN, e o ramo "de volta do IR" só redesenha o que veio sem
desenho ou cujo FEN difere do `original_value` da decisão (o diálogo da fila grava o
valor inteiro, com o FEN novo e o desenho velho): redesenhar todo `render` no tamanho
padrão, como fazia, trocava o livro — 333 KB e 761 ms contra 172 KB e 17 ms.

Medido nas 30 páginas sintéticas de `scripts/medir_editor_vs_exportar.py` (mediana de
3): antes, o escritor do IR fazia o EPUB em 5 ms e 288 KB (um `content.xhtml` só, 30
imagens em base64, sem PNG nem fonte) e o DOCX em 220 ms e 44 KB; depois, pelo
`EditorialExporter`, o EPUB sai em 17 ms e 172 KB e o DOCX em 280 ms e 42 KB — **byte a
byte iguais** ao `exportar.exportar` direto das mesmas páginas (13 ms e 254 ms), e
iguais entre a fachada com leitor, a fachada sem leitor e o exportador sozinho
(`test_a_fachada_escreve_o_mesmo_epub_das_paginas_do_leitor_e_de_volta_do_ir`).
`core/editorial_export.py` caiu de 651 para 608 linhas, e quem grava `mimetype`
de EPUB em `core/` são dois arquivos (`test_o_core_tem_dois_escritores_de_epub`). O
que a dobra tirou: o `[auditoria: status]` dos modos `faithful`/`hybrid` no DOCX, que
só o HTML mantém. Aceite: `test_o_epub_do_ir_carimba_o_nao_revisado_no_alt_e_na_figcaption`,
`tests/test_aceitacao_formatos.py` sem mudar, `tests/test_pd21_dois_escritores.py`;
suíte 3535 verdes.

---

## Onda 4 — texto corrido

### PD-10 — A poda geométrica no «Híbrido», e o pingo do `i`

Origem: F123 (~14266–14269).

### PD-11 — A faixa que come prosa, e as junções de hífen

Origem: F115 (~13475–13491).

### PD-12 — A isenção por fonte no PDF pesquisável

Origem: F116 (~13601). O contrato de `reconhecer` passa a carregar a fonte.

---

## Onda 5 — medidas que podem virar produção

### PD-13 — A régua do `easyocr_so`

Origem: F57 (~8120). Validar fora da amostra o corte "concorda com o k-NN" (como na F56) e
medir o custo (+75% na ação «OCR (EasyOCR)»). Entra só se as duas contas fecharem.

### PD-14 — A prosa do ClearScan

Origem: F110 (~12199). Prosa da camada tipográfica e lance do OCR na mesma linha. Medir.

---

## Onda 6 — bloqueadas (o que falta está escrito, e não é código)

### PD-15 — Rótulos do usuário

- F112 com rótulo: 3 páginas do Yusupov Complete e 3 do Dvoretsky.
- F15: uma página do Yusupov com painel de pontuação (remoção do meio-tom).
- F46: páginas na faixa de distância 1.400–1.700.
- Revisão §5 item 5 (OCR-14): conferir a quarentena dos erros confiantes.
- Revisão §5 item 6: transcrever páginas das famílias imagem, tabela, trama, negativo e
  diagramas (menos de 3 cada).

### PD-16 — Retreino

- F106/F107: recorte em 32×32 sem esticar (+2,8 pontos medidos).
- F94: efeito da semente de letras.
- F69/F115: refazer a `NOTA_MINIMA` com `medir_reparo.py --nota`.
- F1.3: retreino em 100% dos dados na melhor época.

### PD-17 — Motor de linha afinado (F113)

Afinar o Kraken nestes livros; depende do corpus da PD-15.

### PD-18 — OCR-17

Comparação com Acrobat/ABBYY: depende de ter as saídas deles.

### PD-19 — Antigas

F8 (ângulo não múltiplo de 90°, sem material), F1.7 (linha principal × variante),
F9.2 (lista de palavras sem frequência — precisa de uma fonte de frequências).

---

## Onda 7 — a forma do código (da análise geral de 2026-10-06)

### PD-22 — A janela principal por fluxos, e a outra metade do ciclo do leitor

Origem: `docs/ANALISE_GERAL_2026-10-06.md`, item 6.

**O que já saiu (2026-10-06).** O modelo da página — `Paragrafo`, `Figura`, `Tabela`,
`Bloco`, `PaginaExtraida` — tem módulo próprio, `core/pagina.py`; `livro.py` o re-exporta
e `pdf_nativo.py` o toma de lá, e não do leitor inteiro. O primeiro fluxo da janela
principal saiu para `ui/exportacao.py`: a classe `Exportacao`, com os oito métodos de
exportar (644 linhas), que a janela cria no `__init__` e para a qual delega com o mesmo
nome. É o padrão para o que falta, e a `MainWindow` foi de 5.703 para 5.105 linhas.

**O que falta, na ordem, com o tamanho medido pelo AST da análise:**

- **boxes e reconhecimento** — 32 métodos, 996 linhas (`generate_boxes_opencv`,
  `generate_and_fill_neural`, `generate_and_fill_combined`, `_preencher_por_linha`,
  `extrair_diagramas`, `train_line_ocr`, `_acao_ocr_pdf`, `split_selected_box`,
  `aplicar_aos_semelhantes`…) → `ui/reconhecimento.py`;
- **documento e navegação** — 30 métodos, 568 linhas (`open_pdf`, `open_image`,
  `save_all_pages`, `_load_pdf_page`, `ir_para_pagina`, `abrir_documento`,
  `abrir_editor_de_livro`, `_on_close`…) → `ui/documento.py`;
- **treino e modelo** — 16 métodos, 530 linhas (`_treinar_rede`, `corrigir_base_treino`,
  `verificar_base_treino`, `avaliar_modelo_linhas`, `validar_dataset_linhas`…) →
  `ui/treino.py`;
- **o menu numa tabela declarativa**, como `ui/editor/menus.py`: `_build_menu` (199
  linhas), `_build_menu_notacao` e `_build_context_menu`; `tests/test_menu_por_fluxo.py`
  é a rede;
- **a outra metade do ciclo `livro` ↔ `pdf_nativo`**: `pdf_nativo` ainda chama de volta
  `livro.extrair_pagina` (a página de imagem), `retirar_cabecalhos`, `_coluna_de`,
  `_candidato_a_cabecalho`, `_assinatura`, `_imagens_do_pdf`, `_figura_do_diagrama`, e lê
  `MARGEM_DE_PAGINA`, `DPI_FIGURA`, `PAGINAS_DE_CABECALHO`, `MODOS_DE_DIAGRAMA`,
  `COMO_NO_LIVRO` e `_TRACOS_DO_MOTOR`. O caminho é: as constantes e os auxiliares de
  página para `core/pagina.py` (ou um `core/leitura_comum.py`), e a leitura da página de
  imagem como parâmetro (`ler_imagem=`) que `livro.extrair` passa ao chamar `pdf_nativo`,
  em vez do import de volta; depois conferir `livro` ↔ `negrito`.

**O padrão de cada fluxo** (o de `ui/exportacao.py`): uma classe com `janela`; os métodos
verbatim, com todo `self` — o `self.`, o `getattr(self, …)` e o `self` passado como pai de
diálogo — virando `self.janela`, **salvo dentro de uma classe aninhada no método**, cujo
`self` é dela (o `Token` de cancelamento do processamento editorial); as chamadas internas
pelo delegado da janela, para quem
troca um método dela num teste continuar sendo ouvido; um delegado de uma linha por
método, com o mesmo nome; e os testes que leem a fonte pela classe (`inspect.getsource`
em `test_f117`, `test_f123`, `test_detectar_e_preencher_neural`) passam a ler pela classe
nova. Os imports que só o fluxo usava saem da janela (`ruff --fix --select F401`).

Aceite: `ui/main_window.py` abaixo de 2.000 linhas, sem corpo de método de fluxo — só o
estado, a composição e os delegados; `test_menu_por_fluxo` e os testes de fonte verdes; o
ciclo `livro` ↔ `pdf_nativo` ausente do grafo de importações (o script da análise).

**Feita em 2026-10-10, na ordem.** (1) Os três fluxos saíram com um extrator geral
dirigido por tabela, no padrão da `Exportacao`: `ui/reconhecimento.py`
(`Reconhecimento`, 42 métodos, 1.394 linhas de corpo, com os limiares da cadeia e a
medição de cada um — a janela os reexporta para `scripts/medidas/medir_cadeia.py` e os
testes), `ui/documento.py` (`Documento`, 39 métodos, 771 linhas) e `ui/treino.py`
(`Treino`, 20 métodos, 799 linhas, com o `_validar_dataset_adicional_linhas`). O
`@staticmethod` delega à classe; o `ruff --fix F401` tira o import que só o fluxo usava
e o nome local que parecia módulo (`fontes`); um `noqa: F401` de reexporte multilinha
só vale para a sua linha — cada reexporte vai numa linha própria. (2) O menu virou a
tabela de `ui/menu_principal.py` (`BARRA`: dez menus, 73 itens com rótulo, nome do
método da janela, acelerador e mnemônico, conferidos um a um contra o `_build_menu`
de 199 linhas; o comando resolve na hora do clique), com o Notação, o de contexto e os
diálogos do Ajuda em código; `tests/test_menu_por_fluxo.py` passou sem mudar. A
`MainWindow` ficou com o estado, os controladores, o layout, as teclas, a lista e
115 delegados: **5.105 → 1.961 linhas**. Os nove testes que liam a fonte pela
janela ou trocavam globais dela leem e trocam no módulo do fluxo. (3) O ciclo: as
constantes de página e de figura e o `_coluna_de` foram para `core/pagina.py`;
`_assinatura`, `_candidato_a_cabecalho` e `_lance_limpo` para `core/leitura_comum.py`
(precisam de `notacao`); `idioma_do_pdf` e as suas constantes para o `pdf_nativo`; o
`livro` reexporta tudo com o nome de sempre, e o `negrito` toma o `Paragrafo` de
`core/pagina.py`. Ciclos diretos do grafo da análise: 18 antes, 16 depois — `livro` ↔ `pdf_nativo` e `livro` ↔ `negrito` saíram; restam 16, entre eles o `editorial_export` ↔ `editorial_legacy` que a PD-21 abriu por import tardio, e os de `core/services/box_service` com `leitura_de_linha` e `vertical`.
Suíte: 3535 verdes.

### PD-23 — O portão do retreino

**Por quê.** O treino da rede de glifos gravava o peso novo por cima do `custom_model.pth`,
sem cópia e sem medida. O retreino de 2026-11-09 entrou assim em produção: 99,7% de
validação no split e, no corpus de referência, a notação com o dobro de erro (ver a linha
PD-16 de 2026-11-12). O peso anterior só existia ainda numa cópia esquecida num worktree.

**O que mudou.** (1) O miolo da rodada do corpus saiu de `scripts/rodada_do_corpus.py`
para `core/rodada.py` (`medir_paginas` recebe o serviço de glifos pronto; o script
importa de lá e grava, compara e aplica o portão de qualidade como antes), porque o
núcleo não importa script. (2) `core/portao_do_modelo.py`: `guardar_anterior` copia o par
de produção para `custom_model_<data>_antes_do_retreino.pth`/`model_meta_<data>_antes_do_retreino.json`
antes do treino; `avaliar` mede os dois pares no corpus **com o código de agora** e
recusa o novo se uma página piorar mais que 0,1 ponto de CER, ou o corpus inteiro —
recusado, ele vai para `_recusado` e o anterior volta ao lugar. Sem corpus (manifesto sem
os PDFs, página sem medida, Tesseract quebrado) o novo fica, e o veredito diz que não
houve medida. (3) `LearningService.train_neural(portao=True)`, que só a janela pede; o
veredito aparece no log da tarefa e numa caixa antes do "treinamento concluído".
`config.paths.manifesto_do_corpus()` aponta o manifesto.

**Medido.** O portão de verdade, com o par de 2026-11-09 como novo e o de produção como
anterior, em cópias: **recusado**, com os mesmos números da medida à mão (CER total
1,24% → 1,47%, três páginas e o corpus inteiro além da tolerância), em 96 s — contra as
horas do treino. A rodada pelo script refatorado repete a de 2026-11-07 página a página.

---

## Registro de execução

| Fase | Status | Data | O que divergiu |
|---|---|---|---|
| PD-00 | **feita** | 2026-09-29 | Os três patches aplicaram limpo. A seção F121 entrou no `ROADMAP.md` entre a F120 e a F122, e o parágrafo da F112 e a nota da F120 passaram a apontar para o conserto. |
| PD-01 | **feita** | 2026-09-29 | A sondagem saiu do pytesseract e passou a chamar o executável por `_sondar` (`Popen` + `communicate(timeout=)`, `PRAZO_DA_SONDAGEM_S = 10`); `--list-langs` sem resposta também conta como indisponível. O disjuntor da janela ficou por box (`BOXES_SEM_RESPOSTA_ATE_DESISTIR = 2`). Antes, o primeiro prazo vencido derrubava a tarefa inteira e perdia o que já estava lido. Os dois disjuntores só existem no «OCR (Tesseract)», a única ação da janela que consulta o motor por box. |
| PD-02 | **feita** | 2026-09-29 | `_esperar_sem_travar`: a sondagem roda numa thread e a interface processa eventos depois de 0,2 s. Nesse intervalo, `_busy` recusa outra tarefa e o fechamento pede para aguardar. Vale para a régua da camada, o idioma e o Tesseract da caixa de exportação, e para a sondagem do `_confirmar_motor_de_prosa`. `provar_letras` passou a usar programação dinâmica, com a nota igual bit a bit à da enumeração (400 casos aleatórios no teste). |
| PD-03 | **parcial** | 2026-09-29 | A célula guarda o `\n`: sai `<br/>` no EPUB e no HTML do IR, quebra no run do DOCX e `quebra_antes` no editor. O texto corrido e a evidência do IR continuam com espaço. **Não entraram:** (1) duas tabelas na mesma página, porque não há caso no material e a marca `moldura` é booleana (separar exigiria um id por bloco em `trama`, `box_service` e `livro`); (2) a pontuação miúda, que já estava resolvida no código (o retângulo da tabela pega o que a marca não pegou), faltava só o registro; (3) a moldura como box descartado, que não chega a nenhuma saída. |
| PD-06 | **feita (camada)** | 2026-09-29 | O itálico vem pela bandeira `TEXT_FONT_ITALIC` ou pelo nome da fonte e vai para `Paragrafo.italico`. Sai `<em>` no EPUB e no HTML do IR, `run.italic` no DOCX, `italic_spans` no IR (só quando há) e itálico no editor. Medido: 4,4% dos glifos no Dvoretsky e 2,0% no Darcy Lima, e zero nos outros livros. Nas p. 21–60 do Dvoretsky caiu nas 12 regras e definições que o livro destaca. **O OCR continua sem itálico**: detectar pela inclinação precisa de régua medida (a F105 é o molde) e de página rotulada com itálico. |
| PD-07 | **feita** | 2026-09-29 | A detecção de capítulo pela camada já existia (`pdf_nativo._capitulo`, `nivel=1`). Nas páginas digitalizadas, `DETECTAR_CAPITULOS = False` continua pelo motivo que a F111 mediu. **Aspa curva:** `exportar.aspas_curvas` troca um caractere por um, então as fatias de negrito e itálico continuam valendo. Vale no parágrafo, no título, na célula e no sumário do EPUB, e no DOCX. O texto da página fica como o OCR leu. |
| PD-08 | **já feita (F67)** | 2026-09-29 | A faixa do cabeçalho já sai como título pesquisável desde a F67. Volta a ser imagem quando uma letra é fraca, por escolha medida lá (o buraco seria o número do exercício). |
| PD-09 | **feita (Word)** | 2026-09-29 | **O Word 16 usa a SkakNew-Diagram CFF embutida.** Conferido por COM com a família renomeada para um nome que não existe no sistema: o tabuleiro sai com as peças, e sem o embutimento cai em Calibri. Não é preciso converter para TrueType. **Achado de passagem:** o DOCX do exportador de livro quebrava toda fila do tabuleiro no Word (a oitava casa descia), nas duas fontes, e isso já estava no HEAD. A caixa tinha a largura exata e o teste lia o XML, não o Word. Corrigido com `FOLGA_DA_CAIXA_PT = 1,5`, a folga que o editor já usa desde a ED-09. **Não entraram:** coordenada em glifo na SkakNew e a diferença no escape do `"` (as duas de baixo valor). |
| pingo do `i` | **medido, não compensa** | 2026-09-29 | A família A caiu de 2,03% (F109) para **0,18%** no Yusupov CE1, p. 8–60 (9 palavras em 4.877, e várias delas são nomes abreviados, como `M.Tal` e `T.Von`). Uma régua de diacrítico nova não se paga nesse resíduo. |
| PD-20 | **feita** (nova) | 2026-09-29 | Apareceu na medição do pingo. As aberturas de lição do Yusupov (p. 9, 19, 29, 37, 47, 57) têm prosa sobre trama, e a cadeia própria lê a letra partida em duas: `tlie`, `vvith`, `niake`, `bisliop`, `diagona[`, `veryr`. `livro._corrigir_juncoes` desfaz as junções `li`→`h`, `vv`→`w`, `ni`→`m`, `rn`→`m`, `Li`→`u`, `[`→`l`, `yr`→`y`. Só atua nas linhas que ficam com a cadeia própria, só em palavra que o léxico não conhece, e só quando há uma única variante conhecida que seja comum (`zipf` ≥ 3,5) ou termo de xadrez (`pawns` tem 2,99; `ther`, que é lixo, tem 3,10). `tl`→`d`, `cl`→`d` e `ii`→`u` foram medidas e recusadas. **Resultado (Yusupov p. 8–60):** palavras com defeito de 651 para 520 (13,35% → 10,62%), com 143 trocas conferidas uma a uma e uma duvidosa (`niar`→`mar`). **Controle negativo:** zero trocas em 228 mil palavras de texto limpo (camada do Dvoretsky, do Aagaard e do Nunn). |
| PD-13 | **feita** | 2026-09-29 | **As duas condições que a F57 deixou estão atendidas.** (1) Fora da amostra: a tabela `--regua` ganhou a coluna em que o corte de cada página é ajustado nas outras, ao orçamento de hoje delas. "Concorda, e a confiança dentro" pega **2.918 erros em 4.731 marcados, contra 2.079 em 4.741**. Nos boxes que a base não tem, são 1.444 contra 1.092. (2) Custo: aceito, mais uma consulta ao k-NN por box lido na ação «OCR (EasyOCR)». **Em produção entrou a regra conservadora:** a leitura que o k-NN não confirma sai `easyocr_discorda`, que está em `FONTES_SEMPRE_REVISADAS`, e a confiança continua a do EasyOCR. Na medição ela marca 5.657 de 11.484 (hoje 4.739) e pega 2.928 dos 2.977 erros; os que escapam caem de 898 para 49. **Registrado, não embarcado:** a binária pura ("só o que o k-NN não confirma") marcaria 3.018 e pegaria 2.897, mais barata, mas tiraria da fila boxes que hoje são revisados. A ação «por linha» não mudou, porque a F55 mediu outra separação lá. |
| PD-14 | **feita** | 2026-09-29 | `scripts/medir_prosa_da_camada.py` mede, contra a referência, as três páginas do corpus com camada ClearScan. **A camada inteira perde:** a prosa dela tem 30% de CER e a notação 56%, contra 13% e 3% da produção, porque a ordem de leitura dela cruza colunas e tabelas. **A palavra dela ganha:** `livro.reparar_pela_camada` troca só a palavra de prosa que o OCR leu e o léxico não conhece pela palavra alinhada da camada, desde que essa seja conhecida, parecida (`SEMELHANCA_DA_CAMADA = 0,5`) e se encaixe de ponta a ponta (`_pontas_casam`). Essa última trava recusa o pedaço (`ofstud`→`study`, `J.Nunn`→`Nunn`), achado na listagem de 12 mil palavras e não na medida. Com o léxico ligado dos dois lados, a p. 47 do Yusupov (trama) vai de 11,51% para **9,93%** de CER na prosa, e as outras duas saem iguais. Na listagem (Nunn p. 20–40, Yusupov p. 8–30) são 103 trocas, todas certas (`B1ack`, `r00k`, `xiuares`, `()therwise`, `Brudoky`). Só vale com a camada ligada (`extrair(camada="auto")`, o modo da exportação), e só na página recusada por fonte do ClearScan (`Veredito.clearscan`). O Paper Capture (texto invisível, Darcy Lima) não foi medido e fica de fora. |
| PD-10 | **recusada** | 2026-09-29 | A F123 já tinha recusado com medida: no «Híbrido» as candidatas são do k-NN, cuja confiança é distância, e a massa do grupo não quer dizer nada ali. O pingo do `i` (`Thi.s`) segue pendente e pede uma régua de diacrítico. |
| PD-12 | **recusada** | 2026-09-29 | A F116 mediu o que ela abriria: cerca de 0,05 ponto (97,52% contra 97,50%). Não compensa mudar o contrato de `reconhecer`. |
| PD-04 | **feita** (maior que o previsto) | 2026-10-05 | **Contado antes:** o "título de duas linhas" quase não existe — a mobília (d1c0b22) já o tirava da conta. O que sobrava eram **blocos de largura inteira que não são mobília**: no Nunn, o título de seção com o sumário dele no meio da página (duas colunas em cima, cinco linhas de lado a lado, duas embaixo); no Yusupov, o quadro «Scoring» e o parágrafo em itálico do fim de todo capítulo. A página saía de uma coluna, intercalada. `BoxService._calha_por_blocos` parte a página pelos vãos verticais (`FOLGA_ENTRE_BLOCOS = 0,8` passo), toma cada bloco de `FILEIRAS_DA_SEMENTE = 6`+ como semente, julga cada vão dela sozinho e fica com a calha que mais linhas respeitam; o bloco que a atravessa sai, na ordem de leitura, no lugar dele (`_colunas_e_transversais`). Só entra quando a régua da F70 dá uma coluna. **Travas, cada uma achada no A/B do corpus inteiro** (3.200 páginas; instrumento de sessão, não versionado): sem elas a regra mexia em 166 páginas do Rubinstein (tabela de lances brancas \| pretas entre parágrafos), 7 do Seirawan e 4 do Darcy Lima, que são de coluna única. `_colunas_de_texto` exige tinta de `COLUNA_DE_TEXTO = 0,35` da largura em cada coluna, colunas encostadas nas margens (`COLUNA_NA_MARGEM = 0,08`, contando só blocos de 2+ fileiras — o número da página no canto completava a margem), um terço das fileiras começando na margem, e calha a menos de `CALHA_FORA_DO_MEIO = 0,08` do meio. A primeira versão também chamava de transversal todo bloco menor com caixa na calha e mexia em páginas que a F70 já lia certo (as três linhas do alto do Nunn, apartadas por um diagrama, saíam de lado a lado): transversal agora é só o bloco que a conta rejeitou. **Resultado:** Nunn 19 páginas consertadas, Yusupov Complete 8 (amostra de 1 em 5), CE1 2; Seirawan, Calculation, Attacking e Dvoretsky **0** mudanças; restam 5 no Rubinstein (páginas de foto: o ruído da foto vira "coluna", a legenda de largura inteira sai inteira, no lugar) e 2 no Darcy (texto contornando diagrama: o texto sai contíguo). Fica fora a p. 151 do Yusupov Complete. Testes: `tests/test_pd04_bloco_sobre_a_calha.py` (geometria + Nunn, Yusupov e Darcy quando estão na máquina). |
| PD-05 | **feita** | 2026-10-05 | **Medido antes:** a varredura das páginas de várias colunas (instrumento de sessão; razão entre a tinta da coluna mais estreita e a da mais larga) achou um defeito antigo maior que o glossário: a **régua adaptada** (calha de 0,55 caractere, feita para os 13 px do Yusupov) aceitava um espaço entre palavras de 16 px alinhado no texto justificado, e a página de coluna única saía com uma "coluna" de 10% da largura — o começo de cada linha lido antes de todo o resto. Agora a calha adaptada só vale se toda faixa tiver `COLUNA_DE_TEXTO` da largura. Páginas de várias colunas: Seirawan 25 → 17, Rubinstein 55 → 40, e as duas perdas fora deles também eram erro (o índice do Calculation, nome \| páginas, passa a sair fileira a fileira; a bibliografia do Attacking Manual); Nunn, Yusupov, CE1 e Dvoretsky **iguais**. **O glossário, na segunda passada:** `BoxService._e_tabela` lê fileira a fileira as duas faixas em que a estreita tem tinta de menos de `TABELA_RAZAO = 0,40` da larga, 5+ linhas (`TABELA_LINHAS`) e metade delas com par na mesma altura do outro lado (`TABELA_PAR`). Medido antes de cortar: as tabelas ficam de 0,15 a 0,34 (glossário do Darcy 0,20, «List of symbols» do Attacking 0,27, torneios e lances do Rubinstein 0,33–0,34, títulos de lance pendurados do Seirawan 0,15); o primeiro caso que não é tabela está a 0,40 (as grades de diagramas com legenda do Attacking, onde nenhuma leitura serve, e ficam como estavam); a coluna de texto mais desigual, as soluções do Yusupov, passa de 0,5. Três faixas ou mais não entram, e os índices de três colunas do Calculation não mudam. **A/B no corpus inteiro: mudam exatamente as 5 páginas-alvo, e nenhuma outra.** |
| PD-11 | **feita** | 2026-10-05 | **Medido antes** na amostra da F115 (60 págs/livro, semente 11): das 23 linhas de prosa que a faixa comia, o `_devolver_a_linha_de_prosa` do Khenkin (c5289df) já tinha devolvido quase todas — Dvoretsky 6 → 0. Sobravam as do Darcy Lima (5), e a causa era uma só: a vizinhança só devolvia letra pega **pelo pé**, e a letra **dentro** do retângulo de exclusão acima do tabuleiro (`criação.`, à esquerda dele) ficava presa e quebrava a corrente — `A essência deste método` virava título (p. 144). Agora a letra dentro da exclusão e acima da borda do tabuleiro também pode voltar. Darcy 8 → 3 linhas recolhidas (as 5 de prosa e os pontos soltos voltam; sobram «Peões» e `♘ ♙`); Calculation perde 2 vírgulas soltas; os cabeçalhos dos dois Yusupov (129 e 102), Nunn e Razuvaev ficam idênticos. A direção do vão vertical acima da linha não precisou ser usada. As junções de hífen da F115 estão na PD-20 e no 85edc47. |
| PD-16 (recorte encaixado) | **medida, recusada com a base de hoje** | 2026-10-05 | **Antes de retreinar, duas premissas caíram.** (1) 56% da base (356.209 de 630.909 PNGs) foi gravada já esticada em 32×32, antes da F107, com nome UUID e sem rastro de página: a proporção não é recuperável, e as letras são justamente as mais esticadas (`s` 95%, `o` 95%, `S`/`0`/`W`/`g`/`k` 98–99%, `x` 100%); 76 das 316 classes só existem esticadas. (2) O +2,8 da F107 foi do braço encaixado **com** tamanho; o só-imagem não tinha sido medido. `medir_tamanho.py` ganhou `--so-imagem` e `--misto`; 7 turnos, um livro de fora, 15 épocas: esticado (produção) 93,70% (família de caixa 92,53%); encaixado com a base toda original **95,55%** (94,20%); **misto — cada amostra esticada com a fração real da classe dela, lido encaixado, que é o que o retreino daria — 93,36% (90,06%)**, quebrando 538 acertos da família e consertando 369 (`W` 0%, `c` 78,7%). O ganho existe, mas só com a base regravada em tamanho original, e o que falta regravar é a rotulagem feita na tela: vai para a Onda 6 como dado do usuário. O modelo de produção não mudou. |
| PD-16 (F1.3, base inteira) | **medida, empate — produção mantida** | 2026-10-06 | `NeuralTrainer.train(base_inteira=True)`: 100% das amostras (630.909, 316 classes, já com o que foi rotulado depois de 25/08) por 24 epochs fixas — a melhor epoch do último treino com validação — e grava a última; sem relatório, porque a validação mediria o que o modelo viu (`tests/test_pd16_base_inteira.py`). 150 min de CPU, T = 1,926. **Comparado com a produção:** corpus de referência, CER total 1,59% contra 1,59% (prosa 1,44% → 1,29%, notação 1,88% → 2,16%, Aagaard p. 30 1,30% → 1,71%, além da tolerância da rodada); páginas rotuladas por caractere 94,46% contra 94,46%, com 10 consertos e 11 quebras em 11.597. Os 20% a mais de amostras são dos mesmos livros, e o erro que sobra é o de livro novo (93,7% com um livro de fora, na medida da PD-16 encaixado). Não troca o modelo. O modo fica para o próximo retreino que tiver base nova de verdade. |
| PD-19 (F9, poda por frequência) | **medida, recusada** | 2026-10-06 | O bloqueio era a falta de frequência, e ela existe desde a PD-20 (`wordfreq`). `medir_troca.py --poda` tira da parte de idioma as palavras abaixo de um `zipf` e mantém os nomes inteiros, rodando o OCR de verdade nas páginas rotuladas: de zipf 0,5 a 2,5 o recall fica em 35,0% (35 erros pegos em todos os cortes) e o alarme falso sobe de 4,0% para 5,0%. Nenhum erro de OCR desta amostra cai numa palavra rara da lista — a hipótese `glans`-por-`plans` não aparece —, então a poda só custa. **Achado de passagem:** os "erros escondidos" que o arnês lista são quase todos erro da **verdade rotulada**: no `Kasparov…_page-0020.box`, `Nirst` (y≈162), `prospectt` (y≈412), `diagonaL` (y≈464), `seCond` e `whiTe` (y≈1760); no `_page-0108.box`, `frst` (y≈928); e `theoy`, `Opn`, que a busca por linha não localizou. É dado do usuário (Onda 6): corrigidos, sobem o recall medido do léxico. |
| PD-21 (nova) | **registrada** — decisão: convive; a dobra do terceiro fica pendente | 2026-10-06 | A análise geral recomendava eleger o escritor do editor; a ED-12 já tinha medido e decidido "convive", e a medição de hoje repete a dela (EPUB 15 ms/172 KB pelo histórico contra 30 ms/48 KB pelo editor; DOCX 260 ms contra 745 ms). O que sobra é o terceiro escritor, `editorial_export._epub`/`_docx`, que só a biblioteca usa e é o único com o sinal "não revisado" do diagrama (§4.6); dobrá-lo sobre o `exportar.py` pede esse sinal lá antes. No mesmo dia a biblioteca de inspeção virou o pacote `core/biblioteca/` e o `ocr_structure` saiu. |
| PD-22 (nova) | **registrada** — a primeira metade feita | 2026-10-06 | `core/pagina.py` recebe o modelo da página (seis trechos, 267 linhas) e `pdf_nativo` passa a tomá-lo de lá (38 usos); `ui/exportacao.py` recebe o fluxo de exportar da janela (oito métodos, 644 linhas) por composição, com delegados do mesmo nome; a janela cai de 5.703 para 5.105 linhas. Dois tropeços do script de extração que viraram regra do padrão: a regex de `self.` não cobre `getattr(self, …)` nem o `self` passado como pai de diálogo, e um detector de globais por nome confunde a variável local `fontes` com o módulo `ui.fontes` — o `ruff` acusa. O que falta está na seção. |
| PD-19 (F1.7) | **encerrada pela medida da F7** | 2026-10-06 | Linha principal × variante por tipografia já foi medida e refutada (AUROC 0,55–0,67 nas páginas rotuladas); a regra que vale é a do número de jogada que retrocede, e ela já está no analisador. Nada a fazer. |
| PD-21 | **feita** | 2026-10-10 | O carimbo "não revisado" foi para a `Figura` (`revisao_pendente`) e para o `exportar.py` (`alt`, `figcaption`, legenda do DOCX, só quando `True`); EPUB e DOCX do documento editorial saem do escritor de produção pela fachada, sobre as páginas lidas com a revisão aplicada ou de volta do IR, e o `_export_legacy` e o terceiro escritor sumiram. A volta reconhece o diagrama da Fase 4 e o desenha do FEN; o ramo "de volta do IR" só redesenha o que veio sem desenho ou cujo FEN a revisão trocou. Medido em 30 páginas sintéticas: EPUB 17 ms/172 KB e DOCX 280 ms/42 KB pelo IR, byte a byte iguais ao direto (13 e 254 ms); redesenhar tudo custava 333 KB/761 ms. |
| PD-22 | **feita** | 2026-10-10 | A janela por fluxos (`reconhecimento`, `documento`, `treino`, mais a `exportacao` de 10-06) e o menu numa tabela (`ui/menu_principal.py`, 73 itens conferidos contra o `_build_menu`): `MainWindow` 5.105 → 1.961 linhas, com 115 delegados, e nenhum fluxo importa a janela. O ciclo `livro` ↔ `pdf_nativo` (e `livro` ↔ `negrito`) desfeito: constantes e `_coluna_de` em `core/pagina.py`, auxiliares de cabeçalho em `core/leitura_comum.py`, `idioma_do_pdf` no `pdf_nativo`, o `livro` reexportando. Ciclos diretos: 18 antes, 16 depois — `livro` ↔ `pdf_nativo` e `livro` ↔ `negrito` saíram. |
| PD-16 (retreino de 2026-11-09) | **medido, recusado — produção mantida** | 2026-11-12 | O usuário retreinou com a base nova (635.809 amostras, 317 classes — três ligaduras novas, `fy`, `kn` e `xh`, com uma amostra cada; teste 99,73%, T = 1,905) e o peso foi para a árvore sem medida. **Corpus de referência**, mesmo código, só o peso trocado: CER total 1,24% → **1,47%**, prosa 1,38% → 1,20%, **notação 0,97% → 1,99%**; o portão reprova Aagaard p. 30 (1,10% → 1,44%), Yusupov p. 34 (0,71% → 1,10%) e p. 47 (2,50% → 2,64%). O modelo anterior reproduz a rodada de 2026-11-07 caractere a caractere. Os erros novos são de lance: `h` lido `b` (`hxg7` → `bxg7`, `♕xh6` → `♕xb6`), `♕xf7+` → `♕xf3+`, `exf4` → `e44`, `♗xf7` → `Exf7`, e as reticências do lance das pretas somem (`5...♕d6` → `5♕d6`, `6...f6` → `6.f6`); a prosa ganha `YusuPv` → `Yusupov` e menos cisco. **Páginas rotuladas**, caractere a caractere sem árbitro (13 páginas, 13.939): 95,86% contra 95,82%, 24 consertos e 30 quebras — empate, e a favor do novo, que já viu as três páginas rotuladas em 2026-11-07. **Não é rótulo errado:** o modelo anterior discorda com confiança ≥ 0,9 de só 40 das 10.852 amostras gravadas desde 2026-08-26 (8 `l`→`]`, 8 `p`→`P`, nenhuma `h`/`b`); a piora é da rodada de treino. O peso anterior (`6b613d…`) voltou a ser o de produção, e o de 2026-11-09 ficou guardado como `custom_model_2026-11-09_recusado.pth`/`model_meta_2026-11-09_recusado.json`. Retreino novo se aceita pela rodada do corpus, não pela validação do split. |
| PD-23 (nova) | **feita** | 2026-11-12 | O treino pela janela guarda o par de produção com data antes de começar e, no fim, mede o novo contra ele no corpus de referência (`core/portao_do_modelo.py`, sobre `core/rodada.py`, o miolo que saiu do script da rodada); se ler pior, o novo vai para `_recusado` e o anterior volta. Provado com o peso de 2026-11-09: recusado com 1,24% → 1,47%, em 96 s. Sem corpus, o novo fica e o veredito diz que não mediu. |
| PD-24 (nova) | **registrada** | 2026-11-21 | Aberta pela RG-10 da revisão geral 2 (R-26), na medida da ida e volta do corpus de EPUBs: o negrito em volta de uma ilha inline some, calado. É o `<b><span class="f9" data-imt-…>` que a extensão Immersive Translate põe — o `<span>` com atributo que o dialeto não conhece vira `Trecho.ilha`, e o `<b>` de fora não volta: 708 dos 728 `<b>` do Grooten (*Finais de xadrez*, NIC 2022). O requisito que cobriria: formato do trecho em volta de ilha inline (o escritor embrulhar a ilha no `<strong>`/`<em>` do trecho), com o teste `ler → escrever → ler` do caso. |
| PD-25 (nova) | **registrada** | 2026-11-21 | Aberta pela RG-10 da revisão geral 2 (R-26), na mesma medida: o `nav.xhtml` de um livro de terceiro é regenerado pelo escritor (decisão da §10.1 da `SPEC_EDITOR.md`), e o que ele tinha além do sumário some sem aviso — no Grooten, 121 atributos (`lang`, `dir` e `data-imt-*` dos links, do `h1`, do `body` e do `html`), 4 `<style>` e 1 `<meta>` da cabeça. O requisito que cobriria: o relatório de conversão avisar que o nav de terceiro foi regenerado (a perda vira declarada), ou o escritor levar a cabeça e os atributos do nav de origem para o regenerado. |
| PD-26 (nova) | **registrada** | 2026-11-25 | Transferida da RG-01b da revisão geral 2 (R-39): os 19 testes que conferem a grafia do código por `inspect.getsource` (27 chamadas) — os do falso vermelho quando se edita com a suíte rodando. Já entrou: a lista nominal, conferida por `tests/test_grafia_nominal.py` (um `getsource` fora dela falha). Falta: trocar cada um por espião ou `monkeypatch` onde a chamada é observável, a partir de `test_f43_navegacao` e `test_f123_poda_na_janela`, tirando-o da lista no mesmo commit; se ela zerar, a regra "não edite com a suíte rodando" sai do `CLAUDE.md`. |
| PD-27 (nova) | **registrada** — espera o usuário | 2026-11-25 | Transferida da RG-02b da revisão geral 2 (R-42): a CI com `-c constraints.txt`, `epub-validacao`, `tesseract-ocr`, os testes `gui` sob Xvfb, `tests` no lint e o torch do índice CPU. O piso 3.11 e o `constraints.txt` já entraram (RG-02a). Falta a autorização para a série de pushes de prova: workflow só se testa no GitHub, e o push leva junto os commits locais. Risco: o Tesseract do apt pode ler diferente em oito testes. |
| PD-24 | **feita** | 2026-11-25 | O elemento inline que vira ilha (`Trecho.ilha`) leva o formato de onde está: `xhtml._ilha_inline` copia o estado (negrito, itálico, link, `lang`…) e o escritor embrulha a ilha nas mesmas camadas do texto (`_camadas`); comentário e PI seguem sem formato; o DOCX põe o negrito, o itálico, o sublinhado e o tachado no run da ilha. O link em volta de uma ilha, que também sumia, volta. **A régua mentia junto:** `medir_ida_e_volta_epub.py` contava o `<b>` que volta `<strong>` como perdido; conta agora pelo nome canônico do dialeto (`SINONIMOS_INLINE`), e o antes foi re-medido com a régua nova numa exportação do `HEAD`. **Medido** no corpus de 12 EPUBs: elementos perdidos 1.073 → 365 — no Grooten, `strong` 708 → 0; os 11 outros livros não mudam. Os 365 que sobram são os 4 `<style>` e o `<meta>` do nav do Grooten (a PD-25) e os 360 `<p>` do Schandorff, que são as filas dos diagramas em `div.diagrama` voltando num `<pre>` (a F120, de propósito; conferido num capítulo: 32 `<p>` das filas de 4 diagramas → 4 `<pre>`). Teste da ida e volta do caso, conferido contra o código de antes. |
| PD-25 | **feita** — a perda declarada | 2026-11-25 | O nav segue refeito a cada gravação (§10.1 da `SPEC_EDITOR`), e a abertura passa a dizer o que fica de fora: `sumario.perdas_do_nav` conta o que o nav de origem tem além do que `escrever_nav` gera, e o relatório de conversão avisa — no Grooten, "4 <style>, 1 <meta>, 39 atributos dir, 38 atributos lang, 38 atributos xml:lang, 37 atributos data-imt-translation-only…". Escolhida das duas saídas da PD por ser a que a §10.1 sustenta: a cabeça e os atributos do nav de um tradutor de navegador não têm onde morar no modelo. **Medido** no corpus: o aviso sai num livro (o Grooten) e nos outros 11 não; o nav que o próprio editor escreve, com marcos e lista de páginas, dá lista vazia (é o teste). As contagens de perda da régua não mudam: a perda é a mesma, agora declarada. |
| PD-28 | **segue esperando dado do usuário** | 2026-11-25 | Procurado de novo em `C:\Python-Chess2`, na pasta de dados, em Documentos, Desktop e Downloads: os únicos `*.review.jsonl` são os da própria suíte, nas pastas temporárias do pytest. Um diário de uma versão anterior, gravado no uso, é o que falta. |
| PD-26 | **feita** | 2026-11-25 | Os 19 testes da lista nominal da RG-01b (27 chamadas de `inspect.getsource` em 13 arquivos) passaram a olhar o que o código faz: os da janela chamam o método com uma janela de mentira (`SimpleNamespace`) e espiam o canvas, as ligações de tecla e o guard de foco; os das duas ações «Detectar e Preencher» usam os dublês novos de `tests/acoes_falsas.py` (`janela_das_acoes`, `rodar_o_laco` com `ler_pagina` espiado, `ler_uma_linha_do_pdf` para o `searchable_pdf._ler_boxes`); os do metadado do treino rodam um treino de verdade de duas classes e uma época (`tests/modelo_minusculo.py`, ~1 s); o do `appy.main` troca o Tk e a janela por dublês e confere a ordem montar → restaurar → laço; a metade da exportação do teste da F117 foi para `test_f26_livro` (`test_a_exportacao_le_no_idioma_da_caixa`), que tem a janela montada. As duas varreduras por AST de arquivo inteiro (`test_f23`, a do aviso do modelo na `test_f73`) leem o arquivo do disco: não fatiam a fonte de uma função, e o falso vermelho era o fatiamento. **Conferido contra o código de antes:** 26 defeitos plantados um a um no código de produção (o zoom de volta na seleção, um `isinstance` próprio no F4, o F4 desligado, a poda montada antes de `preparar`, o PDF sem a trava, o metadado aberto sem encoding, o descarte antes do merge, o treino herdando a temperatura…), e os 26 ficaram vermelhos. **Antes → depois:** 27 chamadas em 19 testes → 0; a lista nominal zerou, e o `tests/test_grafia_nominal.py` recusa qualquer `getsource` em teste; a regra "não edite com a suíte rodando" saiu do `CLAUDE.md` (R-44). |
| PD-27 | **feita** | 2026-11-25 | A CI instala com `-c constraints.txt` e o torch do índice CPU (2.10.0+cpu, PyMuPDF 1.27.1), o extra `epub-validacao`, o Tesseract 5.5.0 (eng, por, osd) e o OpenJDK 25 do apt; o lint cobre `tests`, o wheel passa por `verificar_empacotamento.py --wheel` e o passo `-m "not slow"` leva os testes `gui` sob Xvfb; as ações foram para a v7 (o Node 20 sai). **A primeira prova (run 45710998900) achou um defeito real:** no X11 o `<<SelectAll>>` do Tk é só `Ctrl+/`, e o `Ctrl+A` do editor de livros ia à classe `Text`, que leva o cursor ao começo da linha sem selecionar nada; o `Ctrl+Y` não refazia (lá o `<<Redo>>` é `Ctrl+Shift+Z`). `atalhos.sequencias_a_ligar` liga os dois acordes ao despacho do evento virtual fora do Windows; o teste novo falha sem o conserto. **Medido** (run 45712514014, verde em 3.11/3.12/3.13): `not slow` 4097 passed, 37 skipped, 24 deselected → 4109 passed, 32 skipped, 18 deselected; `slow and not gui` 5 passed, 13 skipped → 9 passed, 9 skipped. Nenhum pulado diz mais "epubcheck", "Java" ou "tesseract"; os que sobram são de dado fora do git (PDFs de livro, pesos, base de treino, páginas de referência) e de fonte do Windows. O risco dos oito testes do Tesseract não se confirmou. |
| PD-28 (nova) | **registrada** — espera dado do usuário | 2026-11-25 | Aberta pela RG-07 da revisão geral 2: abrir um diário de revisão **real** gravado por uma versão anterior. Até 2026-11-25 não há nenhum `*.review.jsonl` nesta máquina; o formato antigo está coberto por um diário escrito pelo código da base (RG-07). |
| PD-29 (nova) | **registrada** — espera um livro com o caso | 2026-12-05 | Transferida da M-58 do motor de estrutura (ME-05b), o resgate pelo replay: um diagrama que o porteiro barrou vira `diagrama_confirmado` quando a leitura candidata dele é igual à posição do replay, com raiz aprovada e todos os lances `jogado_lido`. A condição da fase era contar o caso no Yusupov CE1 antes de implementar: dos 9 diagramas barrados no livro inteiro, **nenhum** tem a candidata igual a alguma posição da árvore do motor — um teto mais largo que a condição — e com ≤ 1 a M-58 fecha transferida. Reabrir num livro com ≥ 2 barrados que casem (`scratchpad` da sessão: `contagem_m58.py`, a mesma conta).
| PD-30 (nova) | **registrada** — espera um livro girado | 2026-12-07 | Transferida da M-38 do motor de estrutura (ME-16), a leitura do tabuleiro pelo quadrilátero do `localizar` (a homografia). A condição da fase era medir antes o giro real dos tabuleiros nos livros, que o `livro` lê sem endireitar a página: nos oito livros do `PDF/` lidos pelo OCR (até 120 páginas espaçadas de cada) e nas páginas de `Box/`, a 300 dpi, **1.340 tabuleiros, p95 do |giro| 0,45°**, p99 0,75°, máximo 1,35°, nenhum com 3° ou mais; o livro mais girado é o Darcy Lima (p95 0,77°). Os 346 recortes da F8.4 dão p95 0,27°. Com o p95 abaixo de 3°, a M-38 fecha transferida sem implementar (o instrumento, calibrado: uma página girada de 0,5° a 10° é lida com erro ≤ 0,25°). Reabrir num livro com o p95 do giro ≥ 3° (`scratchpad` da sessão: `me16_giro.py`, a mesma conta), e então com a ME-02b (o `teste` do M-60) fechada. |
| PD-23 (o portão, pela ME-02b) | **mudado** | 2026-12-08 | A tolerância de 0,1 ponto de CER saiu (M-34 do motor de estrutura): o corpus de 4 páginas decide pelo L-01 da linha de melhoria (nenhuma página ganha mais de 1 erro de caractere, e o total não sobe), e, com o conjunto do portão na máquina (os 33.516 recortes do `dev` do Dvoretsky no depósito), o portão por classe decide junto — o McNemar exato unilateral com Holm sobre 49 classes de símbolo e de lance, que só recusa (`core/portao_por_classe.py`). O par de 2026-11-09 sai recusado pelos dois: no conjunto, pela classe `c` (6,25% → 9,50%); no corpus, pelo L-01, 47 → 63 erros de caractere (três páginas com +5 ou +6). |
| PD-31 (nova) | **registrada** — espera uma fonte de diagrama fora do treino | 2026-12-08 | Transferida da M-60 do motor de estrutura (ME-02b): o desenho dos diagramas por construção, a L-20 (o FEN exato por estrato contra os 346 da F8.4) e o τ da M-70 (o piso do rei promovido, a pendência da ME-00e). As duas fontes do `core/dados/fontes_de_diagrama.json` saem `fora_do_treino: false` pela regra da M-51 (`medir_por_construcao.py diagramas --fontes`): o cavalo na casa clara tem gêmeo em 2/3 das variantes nas bases de diagrama. As posições já estão sorteadas por estrato (`diagramas --posicoes`; a cota de 50 por cela fecha no estrato de 17 a 24 e fica curta nas damas e nos cavalos dos dois estratos do Dvoretsky e no rei preto em casa escura do de 25 a 32), e o `por_construcao.diagrama_por_construcao` desenha assim que o mapa tiver uma fonte `true`. Reabrir com uma fonte de diagrama rastreada pelo git, com o SHA no mapa e as 24 casas `nao_vista` — nunca as soltas de `fonts/` fora do git (`AlphaDia.otf`, `SkakNew-DiagramT.otf`). A PD-30 espera esta também (o `teste` do M-60). |
| PD-32 (nova) | **registrada** — espera uma régua de fonte vista que passe a calibração | 2026-12-08 | Transferido da M-51 do motor de estrutura (ME-02b): o gabarito de símbolos renderizado das 16 classes sem real (`♙`, `⩱ ± ∓ +- -+`, `!! ?? !? ?!`, `□`, `⯹ ⇄ ⌓`, `△ ▼`) e a validade dele (L-13). A régua registrada — o pHash de 24 variantes por fonte e classe, gêmeo a Hamming ≤ 4 na base de treino — não passa a própria calibração: a Times New Roman, que se sabe vista, sai `vista` em 2 das 26 letras, e todo par (fonte, classe) sai `desconhecida`; nenhuma fonte vai ao renderizado, e as 16 classes ficam "sem régua" no portão por classe. Reabrir com a outra régua que a M-51 admite — o cosseno da penúltima camada da rede, com o limiar calibrado na Times —, pré-registrada antes de medir; o `medir_simbolos.py --fontes` e o `por_construcao.variantes_do_glifo` servem a ela. |
| PD-33 (nova) | **feita** — o alinhamento do Python do sistema espera o usuário | 2026-12-08 | O programa é aberto com `py -3.13` (o Python do sistema), e a suíte e a CI rodam com o `constraints.txt`. Medido hoje, 7 das 12 bibliotecas do programa diferem: torch 2.14.0 (fixada 2.10.0), PyMuPDF 1.26.6 (1.27.1), numpy 2.2.6 (2.4.2), Pillow 12.0.0 (12.1.1), pytesseract 0.3.13 (0.3.10), rapidfuzz 3.14.6 (3.14.5) e um `cv2` 4.10.0 que nenhum dos dois pacotes do OpenCV registrados lá instalou (`opencv-python` 4.12, `opencv-python-headless` 4.14). A suíte rápida nesse Python: 4.853 passed e 1 falha, a prévia do editor (`test_f12_liga_a_previa_ao_lado_do_codigo_e_ela_segue_o_cursor`). A causa: no PyMuPDF 1.26.6 o `Story` de um capítulo com figura termina, devolve "tem mais" e recomeça do começo, até o teto de 2.000 fatias (o capítulo de prova: 2.001 fatias contra 4 no 1.27.1; 50 ids abertos em mais de uma fatia contra 0, e 0 também no parágrafo de 6.000 palavras em 13 fatias). O PDF do editor (`pdf_io`) sai igual nas duas versões (9 páginas, 810 KB). **Entrou:** a prévia para na fatia em que um id abre de novo e diz no rodapé e no log (`previa_story._desenhar`; 2.001 → 6 fatias no 1.26.6, o teste da prévia passa nele), e a abertura do programa escreve no log o que difere do `constraints.txt` (`core/versoes.py`, a versão do módulo carregado acima da do registro do pip). **Não entrou:** a prévia no 1.26.6 continua sem 8 dos 89 elementos do capítulo de prova (75 linhas contra 83); o conserto disso é o Python do sistema com as versões do `constraints.txt`, que é decisão do usuário (o torch desceria de 2.14 para 2.10). |
| PD-34 (nova) | **feita** | 2026-12-08 | A conversão de figurinas (`chess_pdf_processor.analisar_substituicao`) pintava os tabuleiros que o Dvoretsky de 2025 compõe casa a casa: cada casa é um texto à parte, precedido de um espaço de 0,7 pt acima da linha de base, e o MuPDF abre um bloco por casa, que `is_block_a_diagram` (quatro linhas num bloco) não reconhece. Medido no livro inteiro em dry-run: **162.944 substituições, todas dentro dos 1.273 tabuleiros** que o `pdf_nativo` acha, e nenhum diagrama registrado. A correção, escrita em 2026-09-22 depois da F110 e parada desde então num worktree, entrou: `diagramas_em_fonte` acha os tabuleiros e os pedaços pela página inteira com o decodificador da camada (`pdf_nativo._tabuleiros`), e o span cujo centro cai numa caixa (com folga de um quarto de corpo) não é substituído e conta para o registro do diagrama. Depois: **0 substituições, 1.273 diagramas registrados**; a simulação do livro foi de 6,8 s para 12,0 s. Nos outros 12 PDFs de `PDF/` o resultado não muda (0 substituições e 0 tabuleiros antes e depois), e o tempo fica no ruído (o Yusupov completo, repetido: 64,2 e 59,0 s antes, 59,7 e 56,3 s depois). `tests/test_substituicao_diagrama_casa_a_casa.py`: 7 testes, 5 falham sem a correção. |
| PD-35 (nova) | **feita** | 2026-12-08 | Os cinco maiores arquivos do código foram repartidos por assunto, sem mudar comportamento nem nome: `core/livro.py` 4.579 → 1.628 linhas (mais `livro_caixas`, `livro_linhas`, `livro_motor`, `livro_fusao`, `livro_correcao`), `ui/editor/texto_rico.py` 3.626 → 1.090 (seis mixins `texto_*` e `texto_rico_comum`), `ui/editor/janela.py` 3.584 → 1.289 (seis mixins `janela_*` e `janela_comum`), `core/pdf_nativo.py` 3.223 → 937 (`pdf_nativo_fontes`, `_tabuleiros`, `_linhas`, `_figuras`, `_livro`) e `core/services/box_service.py` 2.415 → 103 (mixins `box_geracao`, `box_divisao`, `box_colunas`, `box_ordem`); o maior módulo agora tem 1.628 linhas. Cada módulo de origem reexporta os nomes que saíram, e quem os importava de lá (os testes, os scripts e o AbbyChessCraft) não muda. O que os testes e as medidas trocam por `monkeypatch` no `livro` e no `pdf_nativo` ficou lá, com quem chama, porque a troca vale só para quem busca o nome no módulo; os mixins do `BoxService` seguem chamando `BoxService.x(...)`, e o nome chega a eles depois de a classe ser montada. Conferido pela AST: as definições movidas são as mesmas do `HEAD` (177 do `livro`, 235 do `pdf_nativo`, 83 do `BoxService`, 229 da janela, 236 do texto rico), fora três métodos que mudaram só o modo de chegar à própria classe (`_recolorir_classicos` a chama pelo mixin; `_criar_celula` e `ativo` a importam no corpo). O wheel leva os módulos novos, e a suíte do AbbyChessCraft contra o `core` repartido dá 3.016 passed. |
| PD-37 (nova) | **medida** — o comitê de glifo não entra; espera uma régua maior | 2026-12-16 | O AbbyChessCraft planejou um OCR por comitê (`docs/SPEC-ocr-comite.md` de lá, 0.2): cinco classificadores de glifo votando em cada caractere, a discordância indo à revisão, para baixar o **erro silencioso** (token errado sem marca). Antes de trazer o plano, medido aqui com `scripts/medidas/medir_comite.py`. **Corpus v2** (4 páginas, 1.087 tokens, caminho da régua, fila por linha): 30 tokens errados, 19 marcados; **11 silenciosos**, e só 5 deles da rede de glifos — 4 em lance (`±`→`⩲`, `♕e1`→`♕c1` e dois tokens espúrios) e 1 na prosa; os outros 6 são do Tesseract (3) e linhas perdidas (3). A prosa já vem do Tesseract, pela fusão `palavra`: o argumento central do plano de lá ("o problema é o texto normal, ponha um leitor de linha") já está cumprido aqui. **Glifo**, nas 13 páginas rotuladas (13.946 glifos), com três pesos votando sobre a mesma segmentação (produção, o recusado de 11-09 e o de 08-24): a produção erra 584 (4,2%), 232 com p ≥ 0,9; o recusado erra junto em 560 (96%); 212 dos 232 confiantes são unânimes nos três; a discordância acha 147 erros (25%) e marca 74 acertos (0,55%), e a maioria acerta onde a produção erra em só 9. Muitos erros confiantes são de caixa mal cortada (`m`→`I` em 140, `Th`→`I`, `f`→`fi`, `o`→`(`), que classificador nenhum conserta. Três pesos da mesma rede em dados quase iguais são o pior caso de diversidade: é um piso, não uma previsão do que arquiteturas diferentes dariam. **Base de treino**: 649.012 recortes em 326 classes; **356.211 em 32×32 e 292.801 no tamanho cru** (3.642 tamanhos) — não os 608 mil esticados que o comentário de `core/learner.py` e a spec de lá contam; 58,1% com nome UUID (o lote que rotula pela classe prevista, `batch_extract_and_classify`, ou a mescla), 242 mil deles num dia só (2026-02-16); **nenhum recorte com o SHA do livro** (`_o…`, M-26), então treino e teste não se separam por livro. 76 das 88 classes com 500 ou mais têm 200 crus ou mais, mas faltam exatamente as do tamanho relativo (`upper_S`, `digit_0`, `upper_I`, `upper_P`, `upper_W`, `lower_k`, `lower_x`, `lower_y`). **Decisão:** o comitê de glifo não entra agora; o que renderia mais é o corte da caixa e o tamanho relativo (o terreno da F112) e a limpeza dos recortes sem origem. Reabrir com uma régua que tenha poder para medir o ganho — o critério do próprio plano pede 160 silenciosos de lance, e o corpus tem 4 —, como as 28 páginas da ME-02c depois de validadas. **O consenso de motores que já existe** (2026-12-19), a opção "Combinar engines independentes" da exportação (`usar_ensemble`: Tesseract, EasyOCR e PaddleOCR nas faixas de fallback; troca o texto só quando dois concordam com o principal ou ele não leu, e marca a faixa quando divergem), medido no Python do sistema, o único com o PaddleOCR — onde a linha de base já sai 0,99%, e não os 0,91% do `.venv` (as versões da PD-33): `rodada_do_corpus.py --usar-ensemble` dá **0,99% → 0,93%** (prosa 0,91 → 0,82, notação igual 1,14) e o tempo das 4 páginas vai de 38 s para 82 s. O texto muda em três linhas: some o `f7` espúrio do p34 e o travessão a mais do p47 (dois acertos), e o `CHAPTER` sem o `5` vira `CHAPTER )` (segue errado). Na conta do silencioso (`medir_comite.py corpus --usar-ensemble`, o mesmo Python): errados 34 → 32, silenciosos 13 → 10, e os tokens em linha marcada vão de 89 para 116 — das 27 marcas novas, uma pega um erro antes silencioso (`methods:`). Ganho real e pequeno, pelo dobro do tempo. **O usuário decidiu ligá-la por padrão** (2026-12-19): `OpcoesDeExportacao.usar_ensemble` passa a `True` na exportação e no Documento editorial, e quem já desmarcou a caixa continua sem ela; o `OpcoesDeLeitura` do core segue desligado, e a régua e o AbbyChessCraft não mudam. No `.venv`, que não tem o PaddleOCR, o modo também ajuda (silenciosos 13 → 9, tokens em linha marcada 89 → 125), e o motor que falta entrava no motivo de **toda** linha com faixa de fallback (esta linha dizia o contrário até 2026-12-22; conserto na PD-38). |
| PD-38 (nova) | **feita** | 2026-12-22 | O consenso de motores comparava a linha inteira, e por isso quase nunca corrigia: a linha aceita era a que o Tesseract já tinha. E tinha cinco defeitos: (1) a linha aceita perdia as caixas das palavras e saía da fusão por palavra; (2) o ganho de 0,99% → 0,93% medido na PD-37 vinha em parte dessa perda; (3) a comparação sem caixa trocava maiúscula por minúscula sem aviso; (4) o motor não instalado era tentado de novo em cada faixa e marcava a linha para revisão (90 linhas nas 4 páginas, sem nenhum motor); (5) não havia prazo, e um motor preso prendia a exportação. Agora `core/consenso.py` vota **palavra a palavra**: o Tesseract é dono da linha e das caixas, a palavra só muda quando os outros dois leem igual, a de prosa sem apoio vira disputa, e o lance não se disputa. O motor que falta se desliga até o fim do livro, com um aviso no log; o prazo é de 30 s por faixa e 180 s na carga. A revisão mostra o que cada motor leu, com um botão para usar. Junto, o modelo de linha entregava à faixa um par no lugar da lista de registros, e a leitura caía com `TypeError`. **Medido** (Python do sistema, 4 páginas, HEAD 2efaabd): CER **1,06% → 1,04%** (o voto por linha dava 1,03%), errados 34 → 33, silenciosos 13 → 13 (o voto por linha: 11), tokens em linha marcada 89 → 93 (o voto por linha: 116), tempo 40 s → 75 s. A única palavra que muda é `§.Tarrasch` → `S.Tarrasch`. No `.venv`, sem o PaddleOCR, nada se troca: silenciosos 13 → 12 e tokens em linha marcada 89 → 110. Em 4 páginas de cada um de outros três livros, sem texto de referência, as três trocas de palavra que houve foram certas (`peôs` → `peõs`, `ass` → `preciso`, `+h` → `h`). O ganho segue pequeno, e a PD-37 já dizia por quê: são poucas as faixas de fallback. O PaddleOCR sozinho lê essas faixas muito melhor (2,46% de CER contra 15,98% do Tesseract, em só 12 faixas com referência); trocá-lo de lugar pede mais páginas de referência. |
| PD-39 (nova) | **feita** | 2026-12-23 | O EasyOCR da janela lia todo livro com o modelo em inglês, que não tem letra acentuada: num livro em português ele escreve `posicao`, e a leitura por linha trocava a letra certa pela sem acento. Agora as ações por caractere, por linha, «Detectar e preencher» (as duas) e o PDF pesquisável usam o modelo do idioma do documento (`idiomas_do_easyocr`); a imagem solta segue em inglês, e o PDF pesquisável pergunta o idioma quando o PDF não tem camada de texto que o diga. **Medido** no Darcy Lima, contra a camada do PDF: 73 linhas lidas inteiras, CER 5,8% → 1,9% na prosa e 7,1% → 2,6% onde há lance; nas ações da janela, em 41 linhas (1.995 caracteres), por caractere 33,4% → 24,6% e por linha 8,5% → 4,9%. |
| PD-40 (nova) | **feita** | 2026-12-23 | O PaddleOCR desempata a palavra que ninguém confirma. A régua que faltava à PD-38 veio da camada de texto dos PDFs: 200 faixas de fallback em 35 páginas de três livros. O Tesseract devolve 35 delas em branco, quase todas cabeçalhos de partida, e o PaddleOCR as lê. Agora, com 0,90 de confiança ou mais, ele troca letra ou dígito da palavra em disputa e preenche a faixa em branco; a divisão em palavras, o travessão, o lance e o pontilhado seguem sendo da cadeia própria (`na_divisao_da_ancora`). A linha que ele mudou sozinho **continua na fila**: sem a marca, os silenciosos subiam de 13 para 15. **Medido**: no corpus, CER 1,04% → 1,01%, errados 33 → 31, silenciosos 13 → 13, tokens em linha marcada 93 → 93, sem motor nem chamada a mais. Em 24 páginas do Yusupov (12 fora das que escolheram o corte), 23 linhas mudam, quase todas nomes (`VTukinakov` → `V.Tukmakov`, `EMarshall` → `F.Marshall`, `A.AleMine` → `A.Alekhine`); a única perda vista é um travessão trocado por hífen na p. 117. Em 12 páginas do Nunn, do Aagaard e do Darcy Lima nada muda. **A p. 47 que piorou no PR #14** (1,49% → 1,83%) foi vista e fica: são 5 caracteres, sinais soltos e um travessão, e o nome da partida saiu certo. |
| PD-41 (nova) | **feita** | 2026-12-23 | A palavra colada ganha o espaço que um dos dois leitores viu. Procurando onde o PaddleOCR ainda ajudaria, apareceu que boa parte dos erros que sobram na prosa é de espaço, e que nenhum ia à fila. Duas regras na fusão, sem motor a mais: (1) o Tesseract lia `rook` e `is` a 0,12, a leitura fraca era descartada e ficava o `rookis` da cadeia; agora, se as letras são as mesmas, o espaço dele vale (`_separadas_pelo_motor`); (2) o Tesseract colava `witha`, `atempo`, `Notso`, e a cadeia tinha visto o espaço; agora ele volta, se a colada não está no dicionário e cada pedaço está (`_separada_pela_ancora`). A passada da F115 não alcançava esses: ela não parte palavra de uma letra e, numa página só, falta vocabulário. **Medido** em 140 páginas de cinco livros, contra a camada do PDF: 10 linhas mudam, 10 certas (40 dessas páginas só foram lidas depois das regras prontas). Sem a trava do dicionário, a (2) partiria `just`, `find` e `This`. O corpus de 4 páginas não tem o caso e não muda (1,01% no Python do sistema). A colada nos dois leitores (`Withthe`) segue sendo da F115. **Medido e não ligado: o PaddleOCR na linha que a página já leu.** Em 5.468 palavras de 22 páginas, onde ele discorda com 0,95 ou mais, acerta 9 e erra 10. Só onde o Tesseract leu a palavra abaixo de 0,80 a troca é segura (7 certas e nenhuma errada; em 38 páginas novas, 5 e nenhuma), mas são cerca de três linhas a mais por página no motor para uma palavra a cada cinco páginas. |
| PD-42 (nova) | **feita** | 2026-12-23 | O livro em português é lido, e conferido na janela, com o dicionário português. A leitura e a janela carregavam o inglês sempre, e o destaque de palavra suspeita era inútil nesses livros: acendia em mais da metade das palavras certas. Agora `lexico.carregar_do_idioma` dá o léxico do idioma: em português, o Hunspell que o editor já usava (raízes e flexões), os nomes próprios, os termos de xadrez que faltavam (`zugzwang`, `fianqueto`, `contrajogo`) e a grafia de antes do Acordo (`idéia`, `freqüente`), que o livro impresso até 2009 usa; essa última só na leitura, e não no corretor do editor. A janela lê o idioma na camada do PDF, sem abrir pergunta; na digitalização sem camada começa em inglês e troca quando uma ação pergunta. A exportação usa o idioma marcado na caixa. **Medido** no Darcy Lima, contra a camada: palavras certas acusadas, 2.763 de 5.149 (54%) → 25 (0,5%) em 30 páginas, e 2.975 de 5.495 (54%) → 27 (0,5%) em 30 páginas novas; o que sobra é sobretudo nome próprio e erro do próprio livro. No texto exportado o efeito é pequeno: 6 diferenças nas 60 páginas, todas para melhor (hífen de fim de linha, `cria da` → `criada`, `com um` → `comum`, um parágrafo emendado entre páginas). O corpus, em inglês, não muda (1,06% com o dicionário). Carga de 0,6 s, uma vez por documento. É a parte de conserto da M-30; a régua externa em português segue guardada para a ME-13. **Fica de fora** a imagem solta, que não diz de que livro é e segue em inglês. |
| PD-43 (nova) | **feita** | 2026-12-24 | «Ler posição dos diagramas» perdia um dos dois diagramas da p. 217 do Chess Evolution 1. O comando recebia de `boxes_antes_do_descarte` as caixas, a binária e a escala, passava só as caixas, e a `diagrama.ler_pagina` refazia as outras duas sem tirar a trama do painel: a moldura grudava na fila `a`–`h`, o contorno descia 47 px e o xadrez caía de 33,8 para 9,6, abaixo do piso. Antes do e7e2924 (12-17) a primeira passada aceitava a caixa errada; com a peneira, o diagrama some. Agora a `ler_pagina` recebe `binaria` e `escala` de quem segmentou, e sem elas faz a conta de antes. A exportação e o AbbyChessCraft já usavam as certas, e não mudam. **Medido** no livro inteiro (264 páginas): 537 → 538 diagramas, e 15 páginas mudam. A posição muda em três, todas para a certa, conferidas na página: a p. 57 (uma torre e um peão trocados), a p. 97 (saía `RRRKQQk1/1PrRrNpr/…`) e a p. 237 (a torre de g2 é branca). A fila `a`–`h` passa a ser achada nas que não a tinham, e o lado a jogar da p. 169 sai da legenda. O tempo da `ler_pagina` cai de 69 s para 27 s. Em 449 páginas de outros seis livros nada muda. Só a p. 29 piorava, e a PD-44 a conserta: a faixa do título, agora do tamanho certo, alcança o `▼` e também o hífen de `3-1`, que a rede não lê. |
| PD-44 (nova) | **feita** | 2026-12-24 | O `▼` da legenda dizia pretas a jogar, e «Ler posição dos diagramas» respondia brancas. Um caractere fraco apaga o título inteiro, de propósito (a regra da F67: um buraco nele é o número do exercício), e o triângulo caía junto. Medido no Chess Evolution 1 inteiro: 538 diagramas, 504 com a legenda achada (as outras 34 são a PD-46), **89 legendas apagadas** (quase sempre pelo hífen de `3-1` ou pelo `ag` colado de `Diagram`), e em 87 delas o triângulo tinha sido lido, com 0,79 de confiança ou mais. Agora o `Titulo` guarda os símbolos do lado à parte (`simbolos_do_lado`), e valem quando o texto foi apagado; o texto continua com a regra de antes, e os dois símbolos na mesma legenda seguem não decidindo. **Depois:** 33 diagramas passam de brancas para pretas e 54 passam de brancas por convenção para brancas pela legenda, os 87 conferidos na imagem; os 415 lados que já eram lidos não mudam, nem nenhum dos 597 diagramas medidos em outros seis livros. Vale só para a `diagrama.ler_pagina`; a exportação lê a faixa por outro caminho, e é a PD-45. |
| PD-45 (nova) | **feita** | 2026-12-24 | O livro exportado dava brancas a jogar em diagramas em que o cabeçalho diz pretas. É o defeito da PD-44 no caminho da exportação: a `livro._faixa_em_texto` devolve nada quando um caractere da faixa é fraco, e o `▼` lido com firmeza caía junto. Agora ela devolve também os símbolos do lado, que servem só ao lado; a faixa continua saindo como imagem. A legenda de baixo segue a mesma regra. **Medido** no Chess Evolution 1 inteiro (538 diagramas): 99 cabeçalhos apagados, dos quais 32 com `▼` saíam com `w` no FEN. **Depois:** o lado sai do cabeçalho em 535 (eram 439), os 32 passam a pretas, e nenhum discorda do triângulo impresso. Sobram três, todos `△` que a rede não lê (p. 9, 57 e 97), certos por convenção. Medido sem o Tesseract, e com a leitura da prosa pulada, que não entra na decisão do lado. |
| PD-46 (nova) | **feita** | 2026-12-24 | Uma legenda comprida acima do tabuleiro (`➤ Ex. 11-1 ◀ ★★★ ▼`, `Diagram 3-6 (analysis) ▼`) era tomada por fila de coordenadas, porque ocupa sete das oito raias. O «Ler posição dos diagramas» pulava esse lado, e o `▼` se perdia. No livro exportado, a prosa encostada no tabuleiro sofria o mesmo: as letras saíam do texto, e o diagrama ganhava coordenadas que o livro não imprimiu. Agora o rótulo também precisa cair sempre no mesmo ponto da casa (`DESVIO_DE_ROTULO`, 0,2 de casa no segundo maior desvio). **Medido** em 1.187 tabuleiros de sete livros: as 1.497 bandas de rótulo ficam até 0,154, e as 45 de legenda ou prosa começam em 0,262. **Depois**, no Chess Evolution 1, o comando acha 33 das 34 legendas perdidas, e 10 diagramas passam de brancas para pretas; comando e exportação dão o mesmo lado em todas as páginas. No Darcy Lima e no Seirawan, 11 diagramas deixam de ter coordenadas falsas, conferidos na imagem, e voltam ao texto linhas que sumiam (`Diagrama 37. Jogam as pretas.`). A linha de prosa que volta por baixo do tabuleiro sai como legenda dele, e não no meio do parágrafo, como já acontecia nos outros diagramas. |
| PD-47 (nova) | **feita** | 2026-12-30 | O k-NN da janela volta a conhecer 28.028 desenhos que estavam na base e ele não via desde agosto. **O que foi achado:** os 649.012 PNGs dão 206.144 desenhos distintos em 32×32, e o cache tinha 178.242: faltavam 28.028 que estão no disco e sobravam 126 que já não estão, com a contagem por pasta igual nas 326 classes. **A causa** é a R-53 da revisão geral 2, consertada pela metade em 2026-11-21 (`9ec6bd0`): todos os que faltam foram gravados em 20 e 24 de agosto, com nome de coleta e nenhum com UUID, isto é, são promoções da quarentena feitas por outro learner; o da janela, que não os viu, gravou a matriz dele com a contagem do disco. Os 126 (travessões e `Á`) entraram até 22 de agosto e saíram da base depois. O conserto de novembro impede caches novos assim, mas não reconhecia os que já existiam: a contagem deles bate, a carga os aceita, e cada «Aprender» os regravava em dia. Não é diferença de leitura: o OpenCV 4.13 do `.venv` e o 4.10 do Python do sistema dão os mesmos 32×32 nos 649.012. **Agora** o cache traz o formato (`FORMATO_DO_CACHE`), e o que não o traz é refeito do disco, uma vez. A releitura lê oito PNGs por vez: 704,9 s → 121,7 s nesta máquina (a em série dividiu a máquina com a suíte), com a mesma matriz, byte a byte e na mesma ordem. **Medido**, cache de hoje contra o refeito, sobre cópias: no A/B das quatro páginas (`ab_ocr_livro.py`, modos glifo e palavra) texto e roteamento saem idênticos — Aagaard p. 30 1,23%, Yusupov p. 34 0,79% e p. 47 1,83%, Nunn p. 237 0,00% —, e **não podia ser diferente: a exportação não consulta o k-NN** (zero consultas, contadas na p. 237 do Nunn); quem o usa são as ações de reconhecimento da janela. Por isso a medida que vale é a das 13 páginas rotuladas, 14.018 glifos: o k-NN sozinho acerta 13.840 → 13.837, e nos 373 em que a rede fica em 0,80 ou menos, com o piso de 0,30 da janela, 326 → 325; sem contar o próprio recorte quando ele está na base, 13.764 → 13.760 e 286 → 284. É empate: as faltantes são sobretudo `!`, `?`, `f` e `⩲`, e duas classes que o cache não tinha nenhuma (`h2` e `sp`). O ganho é o k-NN responder pela base que o usuário rotulou, e não acerto. |
| PD-48 (nova) | **feita** | 2027-01-02 | O texto fora de lugar do Yusupov, o segundo defeito da rodada do real ampliado (ME-02c, passo 5). Parecia ordem de leitura, e não é: as colunas e as caixas das linhas saem certas. **A causa** é a fusão por palavra. O Tesseract lê a página inteira e junta a coluna estreita de diagramas com o texto ao lado numa linha só; o registro casava com a linha da direita pela altura, e toda palavra dele que não coincidia com nada entrava no texto: a legenda (`Diagram 16-9` no meio de um lance), a caixa "Contents", as coordenadas `abcdefgh` e o desenho do tabuleiro lido como letra (`WY If`). **Agora** (`livro_fusao._partir_registro_na_coluna`) a linha recebe só a parte dela, e o resto volta à lista como registro próprio, para a coluna vizinha. Sai a palavra dentro de um tabuleiro, e o grupo que está fora da coluna **e** a mais de três larguras de box da linha. **Recusado, medido**: só a borda da coluna como regra. Dava três erros a menos na p. 670 do Yusupov, mas tirava palavra boa onde o segmentador parte numa calha a linha que a atravessa (o `Manual` do cabeçalho do Attacking Manual; `bloqueio e` e `lado que se` na p. 192 do Darcy Lima). **Medido** contra o `def3a9f`: nas seis páginas da régua do real ampliado, 391 → 327 erros em 5.044 caracteres (7,8% → 6,5%); Yusupov p. 670 81 → 35, p. 436 119 → 101, as outras quatro e as duas do Seirawan iguais; os lances inexatos não mudam. O corpus de quatro páginas não muda (55 erros em 5.170). Em 47 páginas de quatro livros sem referência (Chess Evolution 1, Nunn, Attacking Manual, Darcy Lima) mudam 14 linhas em quatro páginas: a p. 192 do Darcy Lima, conferida contra a imagem, fica com cada legenda no seu diagrama; nas outras três some lixo no começo ou no fim da linha (`Yy In this`, `win H, Wi,`, `os @ $7`). **Fica**: a palavra curta do motor que cobre um pedaço da âncora ainda a substitui (`niethods` → `ds`, p. 670). |
| PD-49 (nova) | **feita** | 2027-01-02 | O traço da notação longa volta: `f7–f5` saía `f7f5`, `♖f8–e8` saía `♖Wh8` e `♗d2–c3` saía `♗d`. Era o maior defeito que o `dev` do real ampliado mostrou (registro da ME-02c). **A causa não era a rede, era o recorte**, em dois pontos: (1) o travessão do *Akiba Rubinstein* encosta nos vizinhos, e o separador de colados corta no centro do vale de tinta, que ali é o traço inteiro; o corte saía no meio dele, o árbitro recusava, e a rede lia `e8–e` como uma letra larga; (2) o traço que já saía solto lia de 0,1 a 0,4 e caía no piso de confiança. **O conserto** (`core/traco.py`): antes do corte por perfil, o box com um risco deitado, fino e à meia altura é cortado nas **duas pontas** dele; e o box que é um traço pelo desenho passa com a confiança do piso quando a rede o leria abaixo dela. **Medido** com a mesma árvore, com e sem: no `dev`, os lances inexatos da régua vão de 67 a **29** de 245, a notação de 176 a 122 erros, a prosa de 215 a 193, o total de 391 a **315**, e nenhuma das oito páginas piora; no Rubinstein, de 53 a 16 dos 110 lances. Fora da régua, nas p. 514 a 520 (apêndice, fora do miolo sorteado), os lances longos bem formados vão de 261 a **477**, e a p. 516 foi conferida contra a imagem. **Os controles**: no corpus, CER de 1,06% a 1,03% com e sem léxico, nenhuma página pior (L-01 de conserto, passa); em nove páginas de cinco outros livros, duas trocas, e as duas são o traço de um `+–` que o livro tem; nas 13 páginas rotuladas, nenhum corte falso e nenhum erro invisível a mais (18 e 27, os mesmos), e uma caixa nova, o hífen de um `0-0`. A primeira versão partia letras falhadas da página de 1 bit do Xadrez Básico (5 cortes falsos a mais); a exigência de que o risco seja 2,5 vezes mais comprido que espesso os tirou: os traços vão de 5,2 a 8,8, os falsos iam de 0,7 a 2,3. **Fica**: a janela ganha o corte, que é o mesmo, e não o traço solto, que segue para a revisão com a leitura da rede; o `.` e o `1` do número do lance que ainda somem nesse livro são outro defeito. Teste: `tests/test_traco_da_notacao_longa.py`. |
| PD-50 (nova) | **feita** | 2027-01-02 | «Ler posição dos diagramas» volta a achar os tabuleiros do *1000 Checkmate Combinations* (Khenkin) que o PR #18 perdeu. **O defeito**: a moldura desses diagramas sai partida nas divisas das filas, e a pista que chamava o detector era a borda de baixo (667x10 px), grossa só porque o merge vertical colava nela o hachurado da última fila (667x91). A linha de base passou a separar os dois, com razão, e a pista sumiu. A CI não viu: o teste pula sem o PDF. **O conserto** (`diagrama._entre_as_barras`): duas barras finas em pé, na mesma altura da página e a uma distância de tabuleiro, são os dois lados da moldura e também chamam o detector; a linha de base não muda, e quem decide se há tabuleiro continua sendo a peneira do xadrez. **Medido** a 300 dpi: em 199 das 458 páginas do livro, 543 tabuleiros antes do PR #18, 524 depois e **548** agora: voltam os 19 perdidos e entram 5 (pp. 60, 67, 132, 175 e 186) que nunca tinham sido achados, conferidos um a um na imagem. Controle em 120 páginas de cinco outros livros (Nunn, *A Estratégia no Xadrez*, *Attacking Manual*, *Chess Evolution 1*, *Dvoretsky's*): 198 tabuleiros nas três versões, e o detector, que é a parte cara, roda o mesmo número de vezes que depois do PR #18. **A exportação não tinha perdido**: nas pp. 20, 28, 100 e 186 saem três figuras com e sem a pista, porque ali a imagem embutida no PDF já diz onde procurar (`_tabuleiros_das_imagens`). O corpus não mexe: 1,03%. |
