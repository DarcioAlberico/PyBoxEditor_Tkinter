# Roadmap — O editor de livros com a ergonomia do Sigil

Versão: 0.1 (rascunho para o usuário aprovar)
Data: 2026-12-03
Estado: **série concluída** (ED-19 a ED-26 commitadas em 2026-12-03)
Base: `master` em `69d599f`
Spec: [SPEC_EDITOR_SIGIL.md](SPEC_EDITOR_SIGIL.md) (requisitos `S-nn`; decisões D-1 a D-4 na §8)

As fases continuam a numeração do [ROADMAP_EDITOR.md](ROADMAP_EDITOR.md) (a última é a
ED-18). Se o usuário já tiver usado algum desses números, o dele fica e o nosso vai para o
próximo livre, conferido na hora do commit. Quando uma fase fecha, a linha dela entra
também no "Registro de execução" do `ROADMAP_EDITOR.md`.

## A ordem

1. **ED-19 primeiro:** conserta o que impede de trabalhar (a Busca sem campo) e cria o
   instrumento de medida que todas as outras usam.
2. **Depois a disposição** (ED-20, ED-21): é a mudança que o usuário mais vai sentir, e
   muda a largura que as fases seguintes medem.
3. **Depois o que é independente** (ED-22, ED-24), em qualquer ordem.
4. **Por último o que depende de decisão** (ED-23 depende da D-1; ED-25 da D-2; ED-26 da
   D-4): não começa antes da resposta do usuário.

```
ED-19 ──► ED-20 ──► ED-21
   │
   ├──► ED-22          (independente)
   ├──► ED-24          (independente)
   ├──► ED-23  [D-1]
   ├──► ED-25  [D-2]   (refaz cores: depois da ED-23, que traz os ícones claro/escuro)
   └──► ED-26  [D-4]
```

## Como uma fase fecha

1. O teste do requisito é escrito primeiro e falha pelo motivo do requisito.
2. A menor mudança que o faz passar. Sem Tk em `core/editor/`; cor só por token
   (`ui/tema.py` na janela); caminho de recurso por `config.paths.recurso()`.
3. `scripts/medidas/medir_janela_do_editor.py` antes e depois, a saída no registro da fase;
   conferência visual DPI-aware a 1360×768 a 125% com o Kasparov (`pagina-0021.xhtml`).
4. Atalho novo conferido também no X11 (a CI roda os testes `gui` em Xvfb).
5. Gate: `compileall`; `ruff check core ui appy.py config scripts tests`;
   `.venv\Scripts\python.exe -m pytest -q -m "not slow"` e `-m "slow and not gui"`, sem
   editar a árvore durante a suíte. Commit no `master` com `Suíte: N passed`.

---

## ED-19 — A Busca que se usa, e a régua da janela

**Requisitos:** S-01, S-02, S-05; o instrumento da spec §6.

**Entrega:**
- `scripts/medidas/medir_janela_do_editor.py` (spec §6), commitado **antes** da mudança, com a
  linha de base da spec §2 reproduzida.
- `ui/editor/busca.py`: os campos numa fileira própria que estica (`columnconfigure`), os
  botões numa grade que reflui pela largura (`<Configure>`): quatro por fileira acima de
  700 px, dois abaixo, e "Mais ▾" com os de baixo uso (Listar, Contar) abaixo de 480 px.
- Rótulo de resultado na faixa (S-02), apagado por `after(20000)`; `Esc` recolhe o caderno e
  devolve o foco ao editor.
- Regex conferido 300 ms depois da última tecla (S-05), com borda e dica; o estilo de erro
  vem de um token.

**AC:**
- AC-ED19-1 `test_busca_tem_campo_em_qualquer_largura`: a 600, 800 e 1280 px, os dois campos
  ≥ 200 px e mapeados.
- AC-ED19-2 `test_faixa_de_busca_diz_o_resultado`: Contar com 3 ocorrências → "3 ocorrências";
  sem ocorrência → "Nenhuma ocorrência"; o rótulo some (o `after` adiantado no teste).
- AC-ED19-3 `test_esc_recolhe_a_busca`: `Esc` no campo recolhe o caderno e o foco vai ao editor.
- AC-ED19-4 `test_regex_invalido_avisa_ao_digitar`: `a(b` com Regex → dica com a posição; `a(b)`
  → limpa.
- AC-ED19-5 Medido: campos da busca ≥ 200 px nas quatro vistas (hoje 0); nada mais muda de
  largura.

**Feito (2026-12-03):**
- `scripts/medidas/medir_janela_do_editor.py` e `tests/test_editor_busca_ed19.py` (12 testes:
  larguras 480, 600, 800 e 1280; menu "Mais"; resultado na faixa; `Esc`; regex; a régua).
- `ui/editor/busca.py`: campos com `minsize` de 200 px; os quatro botões de uso frequente
  (Próximo, Anterior, Substituir, Substituir todos) ao lado dos campos quando cabem duas
  colunas deles, senão numa fileira própria; "Substituir e localizar", "Contar" e "Listar" no
  menu **Mais**; as opções num `Fluxo` que reflui pela largura; o rótulo de resultado; a
  conferência do regex. `Buscador._dizer` manda cada resultado à barra de status **e** à faixa.
- `ui/editor/janela.py`: `escape` com o foco na busca recolhe o caderno e devolve o foco.
- **Medido** (Kasparov, `pagina-0021.xhtml`, DPI-aware), vista Dividido + `Ctrl+F`:

  | Geometria | Campos (antes → depois) | Editor de código, altura (antes → depois) |
  |---|---|---|
  | 1280×648 | 0 → 221 px | 398 → 377 px |
  | 1024×640 | 0 → 349 px | 369 → 315 px |

  As outras vistas não mudaram uma medida. O editor perde altura porque o painel agora
  mostra tudo o que tem (a fileira de resultado; na janela estreita, a fileira de botões).

**Divergências:**
- O script de medida entrou no mesmo commit do conserto; a linha de base foi tirada com ele
  na árvore de antes (os números "antes" acima e na spec §2 são do mesmo script).
- Regex inválido: o texto do campo fica vermelho (`Erro.TCombobox`) e a mensagem vai à faixa;
  **não há borda vermelha**: o tema `vista` do `ttk` não pinta a borda da caixa (o mesmo
  limite da §13.2 da SPEC_EDITOR).
- **Achado na conferência:** na janela de 1024 px os botões apareciam esmagados (5 px de
  altura). Duas causas: o `grid` guarda o `rowspan=2` da disposição "ao lado" quando a caixa
  de botões desce (agora cada chamada declara `rowspan` e `columnspan`), e a divisória do
  centro não sabia que o painel ficou mais alto (agora `Buscador._dar_altura` sobe a
  divisória até a altura que o caderno pede, deixando ao editor ≥ 160 px; nunca a abaixa). O
  teste de largura passou a conferir também a altura de cada botão.

## ED-20 — Cada vista com a sua disposição

**Requisitos:** S-03, S-04.

**Entrega:**
- `ui/editor/janela.py`: a coluna da direita passa a ter um conteúdo por vista — texto:
  Propriedades + Xadrez; código: nada (ou Sumário, pela preferência "Coluna da direita no
  código"); dividido: a prévia. A troca acontece em `operacoes.vista`/`abas.trocar_widget`,
  onde a vista já é decidida.
- `operacoes.previa`/`por_ao_lado`: no Dividido, a prévia sai do `PanedWindow` do centro e vai
  para a coluna da direita; o original do PDF (ED-18) continua ao lado do editor, no centro.
- Larguras por vista na chave de layout (`VERSAO_DO_LAYOUT` 16 → 19, com migração: o layout
  de antes vale para a vista texto, as outras nascem no padrão).
- Divisórias aplicadas depois do primeiro mapa (S-04); fora da faixa → padrão.

**AC:**
- AC-ED20-1 `test_coluna_da_direita_acompanha_a_vista`: o widget da coluna em cada vista; a
  volta ao texto devolve Propriedades e Xadrez com a largura de antes.
- AC-ED20-2 `test_layout_aplicado_depois_do_mapa`, `test_divisoria_fora_da_faixa_volta_ao_padrao`.
- AC-ED20-3 `test_layout_de_antes_migra`: um `settings.json` com `versao` 16 abre sem erro e
  grava 19.
- AC-ED20-4 Medido: código ≥ 55% da janela no modo código (hoje 561/1280 = 44%), ≥ 40% no
  Dividido (hoje 20%); prévia ≥ 30% no Dividido; texto igual a hoje no modo texto.
- AC-ED20-5 Os testes de foco (`F6`) e de layout das ED-13/16/16b continuam verdes; o que
  mudar de propósito é listado no registro.

**Feito (2026-12-03):**
- `ui/editor/janela.py`: `_painel_a_vista` (o painel da direita só está na tela na vista
  Texto, ou sem aba) decide `_ajustar_laterais` e o `F6`; `atualizar` chama `_ajustar_laterais`,
  então a coluna sai e volta com a troca de vista e de aba. A escolha do usuário
  (`paineis[...].visivel`, o menu Exibir, o layout gravado) não muda.
- Larguras: `_lembrar_largura`/`_repor_largura` guardam a coluna que sai e a repõem no próximo
  `<Configure>` dela; a outra coluna fica com a largura que tinha (o `ttk` dava a sobra também
  ao navegador: 285 → 361 px); a divisória Propriedades | Xadrez também volta ao lugar.
- Layout: chave `colunas` (`esquerda`, `direita`, em px) no layout gravado, aplicada no primeiro
  `<Map>`/`<Configure>` com largura (S-04); fora de 120 px … 45% da janela, descartada.
- `tests/test_editor_vistas_ed20.py` (6 testes).
- **Medido** (Kasparov, `pagina-0021.xhtml`, DPI-aware; colunas pelas divisórias):

  | 1280×648 | Texto | Código | Dividido |
  |---|---|---|---|
  | navegador | 285 | 285 | 285 |
  | coluna da direita | 378 | — (era 373) | — (era 373) |
  | editor (área de texto) | 569 (44%) | **939 (73%)**, era 561 (44%) | **446 (35%)**, era 257 (20%) |
  | prévia | — | — | **487 (38%)**, era 298 (23%) |

  A 1024×640: código 726 px (71%), Dividido 339 + prévia 381 (33% + 37%).

**Divergências:**
- **A prévia não foi para a coluna da direita como widget**: ela continua na divisória da aba
  (ED-14), que agora vai até a borda da janela — na tela é o mesmo arranjo do Sigil (código à
  esquerda, prévia à direita). Mover o widget pediria uma prévia por janela em vez de uma por
  aba e refaria a ED-14 e a ED-18 (três painéis em terços) sem ganho visível.
- **Dividido: 35% para o texto do código, não os 40% do AC-ED20-4.** A metade do código na
  divisória (0,5, `previa_fracao`) tem ~490 px, mas a calha dos números de linha come ~40; a
  fração arrastada pelo usuário continua lembrada. Não mudei o padrão para bater o número.
- Sem `VERSAO_DO_LAYOUT` 19: a chave `colunas` é opcional (ausente = padrão), não há o que
  migrar.
- "Coluna da direita no código: Sumário" (preferência opcional da S-03) não entrou.
- O script de medida passou a medir as colunas laterais pelas divisórias: o `winfo_width` do
  navegador ficava com o tamanho de antes da divisória mudar (361 com ela em 285). Por isso o
  navegador e a coluna da direita da spec §2 (277 e 369) aparecem aqui como 285 e 373–378.
- A captura do script agora põe o editor por cima de tudo antes de fotografar a tela: sem
  isso, uma janela do usuário na frente saía no PNG.
- **Teste antigo ajustado:** `test_propriedades_vazias_encolhem_e_devolvem_a_altura`
  (ED-16b) usava o modo código como gatilho de "nada sob o cursor"; agora provoca o vazio no
  modo texto e confere também que a ida e volta pelo código não muda a altura.

## ED-21 — A prévia como painel

**Requisitos:** S-06.

**Entrega:**
- `F10` liga e desliga a prévia em qualquer vista (no modo texto, a prévia vai para a coluna
  da direita no lugar de Propriedades + Xadrez até ser fechada); `F12` continua.
- Título "Prévia — arquivo"; preferência "Atraso da prévia (ms)" (100–2000, padrão 300) em
  Preferências; o `after` da `ui/editor/previa.py` lê a preferência.
- Link na prévia: o `Desenho` (`core/editor/previa_story.py`) passa a devolver os retângulos dos
  `<a href>`; o clique num deles abre o capítulo e rola ao fragmento (o mesmo caminho do
  `ir_ao_alvo`).

**AC:**
- AC-ED21-1 `test_previa_em_qualquer_vista` (texto, código, dividido; `F10` duas vezes volta
  ao estado de antes).
- AC-ED21-2 `test_link_da_previa_abre_o_alvo` com um livro de dois capítulos e uma nota.
- AC-ED21-3 `test_atraso_da_previa_vem_da_preferencia` (espião no `after`).
- AC-ED21-4 Medido: o redesenho do capítulo de 9 KB continua ≤ 60 ms (ED-14 mediu 22 ms).

**Feito (2026-12-03):**
- `core/editor/previa_story.py`: `Desenho.links` (página, retângulo, `href`) e `link_em`; o
  MuPDF informa cada link em pedaços (as palavras e os espaços), e `_juntar_link` junta os
  seguidos da mesma linha.
- `ui/editor/previa.py`: `ao_link` (o clique num link ganha do clique no bloco), a mão sobre o
  link, o título "Prévia — arquivo" e o texto como função (no modo texto o XHTML só é escrito
  na hora de desenhar, não a cada tecla).
- `ui/editor/operacoes.py`: `previa` vale nos dois modos; no texto, desenha
  `xhtml.escrever(widget.sincronizar())` e redesenha no `<<Mudou>>`; `atraso_da_previa`.
  `ui/editor/janela.py`: `seguir_href` (externo no navegador; no código como "Ir ao alvo", no
  texto como "Seguir link"); a coluna da direita sai também com a prévia aberta no texto.
- `F10` e `F12` (os dois `AMBOS`); Exibir → Prévia nos dois modos; Preferências → "Atraso da
  prévia (ms)", 100–2000, aplicado também às prévias abertas.
- O script de medida ganhou a vista `texto_previa`. `tests/test_editor_previa_ed21.py` (6 testes).
- **Medido** (Kasparov, 1280×648): texto com a prévia → texto 455 px, prévia 486 px, coluna da
  direita fora; as outras vistas iguais às da ED-20.

**Divergências:**
- No modo texto não há sincronia de cursor nem clique-no-bloco → texto: o bloco do `TextoRico`
  não tem a linha do XHTML que a prévia conhece. O clique no link funciona nos dois modos.
- O AC-ED21-4 não foi re-medido à parte: o desenho é o mesmo `fitz.Story` da ED-14; o texto
  do modo texto só acrescenta o `xhtml.escrever` do capítulo, uma vez por redesenho.
- **Teste antigo ajustado:** `test_f12_liga_a_previa_ao_lado_do_codigo_e_ela_segue_o_cursor`
  (ED-14) esperava a recusa no modo texto; agora confere que a prévia abre e fecha ali.
- O valor gravado `previa_ms` aceita 0 (os testes desenham na hora); só o formulário exige
  100–2000.

## ED-22 — O navegador e as abas como os do Sigil

**Requisitos:** S-07, S-08, S-09 (com a decisão D-3).

**Entrega:**
- `ui/editor/navegador.py`: rótulo pelo título do capítulo (função pura em
  `core/editor/livro_ops.py`: `rotulo_do_capitulo(livro, arquivo)`, com o nome do arquivo só
  quando o título falta ou se repete); elisão no meio pela largura da coluna; dica com caminho,
  semântica e propriedades; grupos que não são Texto recolhidos ao abrir.
- `selectmode="extended"`; as ações do `CONTEXTO` que aceitam vários (excluir, juntar,
  vincular folhas, marcar para a busca) recebem a lista; confirmação com a contagem.
- `ui/editor/abas.py`: menu de contexto da aba; comandos `aba_seguinte`, `aba_anterior`,
  `fechar_outras` nos menus e na tabela de atalhos (tecla pela D-3), desabilitados com uma
  aba; `Alt+PgUp/PgDn` = arquivo anterior/seguinte do navegador.

**AC:**
- AC-ED22-1 `test_navegador_mostra_o_titulo`, `test_nome_longo_elidido_no_meio`,
  `test_dica_do_arquivo`.
- AC-ED22-2 `test_navegador_selecao_multipla`, `test_juntar_os_marcados` (três capítulos
  marcados fora de ordem juntam na ordem da espinha), `test_excluir_varios_confirma`.
- AC-ED22-3 `test_menu_da_aba`, `test_aba_seguinte_com_volta`, `test_fechar_as_outras`;
  `test_atalhos_sem_conflito` (o que já existe) continua verde.
- AC-ED22-4 Conferência: o Kasparov mostra os títulos das páginas, não "pagina-NNNN.xhtml —
  Página N" repetido.

**Feito (2026-12-03):**
- `core/editor/livro_ops.py`: `rotulos_do_navegador` (título; `título (arquivo)` quando o
  título se repete; o arquivo sozinho sem título; `[semântica]`) e `juntar_varios` (os
  escolhidos entram no primeiro deles na ordem da espinha; os de longe são trazidos para
  junto antes, pelo `mover`, e cada um entra pelo `juntar` de sempre).
- `ui/editor/navegador.py`: `selectmode="extended"`, `selecionados()`, `elidir` (meio a meio,
  refeito no `<Configure>` da árvore), `dica_de` e a dica ao parar o mouse (600 ms), arrasto do
  bloco escolhido. Os grupos que não são Texto já nasciam recolhidos (ED-08).
- `ui/editor/operacoes.py`: `juntar_selecionados` (Livro → "Juntar os escolhidos no navegador" e
  o menu do navegador; confirma e cria um ponto de verificação antes, como a limpeza da ED-15),
  `excluir` com vários (uma pergunta, com a contagem e a lista; recusa excluir todos os
  capítulos), `vincular_folhas` nos escolhidos; `busca.marcar_arquivo` marca (ou desmarca) todos.
- `ui/editor/abas.py`: menu de contexto da aba (Fechar, Fechar as outras, Mostrar no navegador).
  `ui/editor/janela.py`: `fechar_outras`, `aba_vizinha` (com volta), `arquivo_vizinho`;
  `disponivel` desliga os três de aba com uma aba só.
- Atalhos (decisão D-3 pela proposta da spec): `Ctrl+Shift+PgDn/PgUp` = aba seguinte/anterior,
  `Alt+PgDn/PgUp` = arquivo seguinte/anterior do navegador; `Ctrl+PgDn/PgUp` continua o capítulo.
- `tests/test_editor_navegador_ed22.py` (11 testes). Conferência: o Kasparov mostra "Página 1",
  "Página 2"…, e o nome `pagina-NNNN.xhtml` vai para a dica.

**Divergências:**
- **"Fechar as outras" sem atalho.** O do Sigil é `Ctrl+Alt+W`, mas no Windows o Tk lê o AltGr
  como Ctrl+Alt, e AltGr+W é o "?" do teclado ABNT2 — o atalho roubaria o "?" das anotações de
  lance. Fica no menu Arquivo e no menu da aba.
- A decisão D-3 não foi respondida pelo usuário: segui a proposta da spec, que não muda nenhuma
  tecla que já existia. Trocar depois é uma linha em `atalhos.py`.
- Arrastar com vários escolhidos move o bloco, mas o clique que começa o arrasto deixa só um
  escolhido na árvore (é a ligação de classe do `Treeview`); a ordem nova vale para todos.

## ED-23 — Barras de ícones  *(espera a D-1)*

**Requisitos:** S-10.

**Entrega:**
- `scripts/gerar_icones.py`: rasteriza o conjunto escolhido na D-1 (SVG → PNG 16/20/24/32,
  claro e escuro) para `ui/editor/icones/`; licença em `ui/editor/icones/LICENCA.txt`; o
  `pyproject` e o `verificar_empacotamento.py` passam a levar a pasta.
- `ui/editor/barra.py`: `adicionar(comando, texto, dica)` ganha o ícone pelo nome do comando;
  sem ícone, fica o texto (nada quebra se faltar um). A dica junta o atalho da tabela de
  `atalhos.py` ("Salvar (Ctrl+S)"). Tamanho pela escala (`tk scaling`) e pela preferência.
- Exibir → Barras: um item marcável por barra, lembrado.

**AC:**
- AC-ED23-1 `test_dica_tem_o_atalho` para todos os botões com atalho na tabela.
- AC-ED23-2 `test_icone_acompanha_a_escala` (escala 1,0 → 16 px; 1,25 → 20 px).
- AC-ED23-3 `test_barras_ligaveis`.
- AC-ED23-4 `scripts/verificar_empacotamento.py --wheel` acha os ícones no wheel.
- AC-ED23-5 Medido: a fileira de barras a 1280 px é uma só; altura das barras ≤ a de hoje.

**Feito (2026-12-03, decisão D-1 do usuário: Lucide):**
- `scripts/baixar_icones.py` baixou, com a permissão do usuário, 21 SVG do `lucide-static` 1.87.0
  pelo jsDelivr (≈ 9 KB; só os arquivos da lista, não o pacote de 60 MB) e a licença, que é **ISC**
  (permissiva, como a MIT que a spec supunha). Os SVG foram lidos antes de usar: só `<path>`, sem
  script nem link. Ficam no git em `ui/editor/icones/` com `LICENCA-lucide.txt`.
- O mesmo script desenha cada SVG em PNG (`ui/editor/icones/png/<tema>/<tamanho>/`), na cor `texto`
  de cada tema da janela e nos tamanhos 16, 20, 24 e 32: 168 arquivos.
- `ui/editor/icones.py`: o mapa comando → ícone, `tamanho_para` (16 px a 100%, 20 a 125%, 24 a 150%,
  32 a 200%) e o cache dos `PhotoImage` lidos dos PNG. Sem o PNG, o botão fica com o texto.
- `ui/editor/barra.py`: arquivo, desfazer/refazer, alinhamentos, listas, fonte, limpar e a barra de
  código em ícone (`Icone.Toolbutton`, folga de 1 px); as vistas e o N/I/S/T continuam em texto. A
  dica junta o atalho que vale (`tabela_de_atalhos`, com os do usuário). `recolorir` troca os ícones
  com o tema.
- Empacotamento: `package-data` de `ui.editor` (`icones/*.svg`, `icones/*.txt`, `icones/png/*/*/*.png`),
  quatro itens novos em
  `RECURSOS_OBRIGATORIOS` e a pasta no `pyboxeditor.spec`. Wheel conferido:
  `scripts/verificar_empacotamento.py --wheel` → "Wheel completo".
- `tests/test_editor_icones_ed23.py` (10 testes).
- **Medido** (Kasparov, 1280×648): a fileira de barras tem 29 px com e sem ícones; a área do texto
  ficou em 570 px, a mesma da ED-22.

**Divergências:**
- **Achado no gate:** a primeira versão desenhava o PNG na hora, pelo PyMuPDF; os testes que garantem
  que o editor abre sem módulos pesados (`test_ac7_repetido…`, `test_ac9_repetido…`, DEC-07) a
  recusaram. Ficou o que a spec previa: PNG pronto no pacote, e o PyMuPDF só no script.
- "Exibir → Barras" já ligava e desligava a barra do modo e a de xadrez (ED-16); a barra de arquivo
  continua fixa.
- **Achado na medição (da ED-24):** os botões de zoom da barra de status, no *Toolbutton* comum,
  deixavam a barra 2 px mais alta (25 contra 23) e o texto com 567 px. Com o `Icone.Toolbutton` a
  barra voltou a 23 px.

## ED-24 — Status, código e validação

**Requisitos:** S-11, S-12, S-13.

**Entrega:**
- Barra de status: campo do caractere sob o cursor (`unicodedata.name`, com o código U+),
  nos dois modos; zoom com −/%/+; mensagem passageira com prazo de 10 s.
- Código (`ui/editor/codigo.py`, `calha.py`, `realce.py`): linha atual que esmaece no
  `<FocusOut>`; clique e arrasto na calha; tag de espaços especiais (U+00A0, U+202F, U+2009,
  U+2002, U+2003, U+00AD) com sublinhado — o `tk.Text` não tem tracejado (DEC-03), então é
  fundo tênue + sublinhado simples; "Quebra de linha" no menu de contexto, lembrada por vista;
  caixa do mal-formado com "Consertar automaticamente" e "Ir ao erro".
- Validação: `ttk.Treeview` com colunas e ordenação pelo cabeçalho, cor por gravidade de
  `ui/tema.py`, "Exportar…" em CSV (UTF-8, `newline=""`).

**AC:**
- AC-ED24-1 `test_status_mostra_o_caractere` (`⩲` → "PLUS SIGN ABOVE EQUALS SIGN U+2A72"; fim do texto →
  vazio), `test_zoom_da_barra`.
- AC-ED24-2 `test_linha_atual_esmaece`, `test_calha_seleciona_linha`,
  `test_espacos_especiais_marcados`, `test_quebra_de_linha_do_codigo`, `test_caixa_do_malformado`.
- AC-ED24-3 `test_validacao_em_tabela` (ordenar por linha inverte), `test_validacao_exporta_csv`.

**Feito (2026-12-03):**
- Barra de status (`ui/editor/janela.py`): campo `caractere` com o caractere depois do cursor, o
  nome Unicode e o código (nos dois modos; no fim da linha, vazio); `− 100% +` à direita, que
  acompanha o zoom do modo texto e o do código; a mensagem passageira some em
  `PRAZO_DO_STATUS_MS` (10 s) se ninguém a trocou.
- Código (`ui/editor/codigo.py`): a linha atual passa à cor da calha no `<FocusOut>` e volta no
  `<FocusIn>`; clique na calha seleciona a linha e arrastar estende (`selecionar_linhas`); a tag
  `espaco_especial` (U+00A0, U+202F, U+2009, U+2002, U+2003, U+00AD) com sublinhado e fundo
  tênue, na mesma faixa visível que o realce pinta.
- Quebra de linha: no menu de contexto do código (item marcável) e lembrada na preferência
  `quebra_codigo`; sem preferência, o Dividido liga a quebra; Exibir → Quebra automática
  acompanha a aba.
- Mal-formado ao sair do código: a pergunta oferece "Sim — Consertar automaticamente e voltar ao
  texto" (o `consertar` do código, que entra no desfazer) e "Não — Ir ao erro".
- Validação (`ui/editor/resultados.py`): coluna Gravidade (erro/aviso, pela gravidade do
  epubcheck ou pelo `✖`/`⚠`) com as cores de `ui/tema.py`; clique no cabeçalho ordena (Onde pela
  linha, como número; de novo, inverte) — em Resultados também; menu de contexto "Exportar…" em
  CSV; "Nenhum problema encontrado." quando a validação volta vazia (o `limpar` não a mostra).
- `tests/test_editor_status_codigo_ed24.py` (14 testes). Conferido na janela (Kasparov,
  1280×648): a barra diz `< LESS-THAN SIGN U+003C` na linha 1 e o código quebra no Dividido.

**Divergências:**
- A pergunta do mal-formado é a caixa Sim/Não do sistema, com o que cada botão faz escrito no
  texto: o `messagebox` do Tk não deixa trocar o rótulo dos botões.
- O espaço especial tem sublinhado reto, não tracejado: o `tk.Text` não desenha tracejado
  (DEC-03); o fundo tênue completa a marca.
- **Testes antigos ajustados:** `test_ac5_xhtml_mal_formado_fica_em_codigo…` (ED-02) e
  `test_ac004_nenhuma_falha_silenciosa` (ED-13) respondiam "Sim" a toda pergunta; agora
  respondem "Não" à do conserto, que é o caminho "fica no código com o erro" que eles medem.

## ED-25 — Aparência e atalhos  *(espera a D-2)*

**Requisitos:** S-14, S-15.

**Entrega:**
- `ui/tema.py`: tokens da janela para claro e escuro; aplicação pelo `ttk.Style` (tema "clam"
  recolorido, se a D-2 for "sim"); `ui/editor/` passa a pedir as cores da janela ao `tema`.
- Preferências → Aparência: fonte da interface, tema da janela, borda de foco.
- Preferências → Atalhos: tabela com filtro, captura, conflito, Atribuir / Remover / Restaurar;
  gravado por nome de comando; `atalhos.py` passa a montar a tabela com a sobreposição do
  usuário.

**AC:**
- AC-ED25-1 `test_tema_escuro_pinta_a_janela` (fundo de cada `ttk.Style` usado = token escuro).
- AC-ED25-2 `test_contraste_dos_tokens`: texto/fundo ≥ 4,5:1 e foco/fundo ≥ 3:1 nos dois temas.
- AC-ED25-3 `test_editor_de_atalhos_mostra_conflito`, `test_atalho_do_usuario_sobrevive_ao_reabrir`.
- AC-ED25-4 O teste que recusa `#RRGGBB` à mão em `ui/*.py` continua verde.

**Feito (2026-12-03, decisão D-2 do usuário: escuro na janela inteira):**
- `ui/tema.py`: `TEMAS_DA_JANELA` (claro e escuro: fundo, campo, texto, secundário, borda, seleção,
  foco, botão, erro, alerta, ok, andamento), `razao_de_contraste` (WCAG 2), `cor(token)` do tema em
  uso e `aplicar_tema_da_janela`: o claro volta ao tema nativo do `ttk` (o "vista" no Windows); o
  escuro usa o "clam" recolorido pelos tokens, com os estilos de texto (`Erro.TLabel`…) nas cores
  do escuro.
- `ui/editor/janela.py`: `aplicar_tema` (ao abrir, pela preferência `tema_janela`, e na hora pelas
  Preferências), que refaz os estilos com nome (N/I/S/T, `Erro.TCombobox`), recolore a gravidade da
  validação e o resultado da busca (`recolorir`) e os widgets clássicos do Tk com o fundo padrão.
- Atalhos: `atalhos.sequencia_do_evento`, `rotulo_de_sequencia`, `aplicar_sobreposicao`,
  `conflitos_com`; `ui/editor/dialogo_atalhos.py` (`EditorDeAtalhos`: filtro, captura do acorde,
  "Conflita com: …", Atribuir tira o atalho do outro, Remover, Restaurar tudo); Editar → "Atalhos
  de teclado…"; preferência `atalhos` por nome de comando; a janela liga a tabela com a
  sobreposição (`tabela_de_atalhos`).
- `tests/test_editor_aparencia_ed25.py` (8 testes; o contraste dos dois temas passa ≥ 4,5:1 para
  todo texto e ≥ 3:1 para o foco).
- **Conferido** na janela (Kasparov, DPI-aware): barras, navegador, abas, busca, Propriedades e
  barra de status no escuro; o papel do livro continua branco.

**Divergências:**
- **O atalho novo vale ao reabrir o editor**, não na hora: os acordes são ligados uma vez, na
  janela e em cada editor, e religar tudo ao vivo mexeria em muitas ligações. O diálogo e a barra
  de status dizem isso. O texto do acelerador nos menus continua o de fábrica.
- Ficam claros no escuro: os botões clássicos (`tk.Button`) da paleta de xadrez, que têm relevo
  próprio, e o menu da barra, que no Windows é nativo e não aceita cor. O papel do livro e a
  prévia ficam brancos de propósito (é a página).
- O `ttk` é um só por processo: aberto pela janela principal, o editor escuro escurece também a
  janela principal.

## ED-26 — A primeira impressão  *(espera a D-4)*

**Requisitos:** S-16, S-17, S-18.

**Entrega:**
- `core/editor/livro_ops.py`: `primeiro_capitulo_de_texto(livro)` (semântica `bodymatter`;
  sem ela, o primeiro com ≥ 200 caracteres que não é capa nem nav).
- `ui/editor/propriedades.py`: forma resumida com "Editar parágrafo…"; os campos com valor
  aparecem sempre.
- Preferência "Abrir capítulos em" (S-18).

**AC:**
- AC-ED26-1 `test_abre_no_primeiro_capitulo_de_texto` (com e sem semântica; com sessão, a sessão
  manda).
- AC-ED26-2 `test_propriedades_resumidas`.
- AC-ED26-3 `test_vista_inicial_da_preferencia`.
- AC-ED26-4 Conferência: o Kasparov abre num capítulo com texto, não no "—" da capa.

**Feito (2026-12-03, decisão D-4 do usuário: Texto por padrão):**
- `core/editor/livro_ops.py`: `primeiro_capitulo_de_texto` (`bodymatter`; senão o primeiro linear
  que não é capa, rosto, sumário nem direitos e tem ≥ 200 caracteres; senão o primeiro). A janela
  o usa ao abrir o projeto e quando a sessão não deixa aba.
- `ui/editor/propriedades.py`: o parágrafo sem formatação direta mostra o Estilo, "Sem formatação
  direta." e o botão "Mais propriedades…" (`expandir`); com qualquer campo com valor, o
  formulário inteiro; `definir` num campo escondido expande. O botão de ação do objeto ou da
  suspeita ("Marcar como revisto") continua sendo o `botao_acao`.
- Preferências → "Abrir capítulos em:" texto / codigo / dividido (`vista_inicial`), aplicada em
  `abrir_capitulo` quando o modo não é dado.
- `tests/test_editor_primeira_impressao_ed26.py` (7 testes).
- **Conferido:** o Kasparov abre na `pagina-0005.xhtml` (88 palavras), não no "—" da
  `pagina-0001.xhtml`.

**Divergências:**
- A página em que o Kasparov abre é a de direitos autorais: o livro não marca semântica, e a de
  direitos é a primeira com 200 caracteres. Sem a semântica, não há como saber.
- **Achado na conferência:** a janela abria o projeto por um segundo caminho (`capitulos[0]`
  direto, em `_abrir_projeto`); o primeiro teste não pegou porque no livro de teste o primeiro
  capítulo já é de texto. O teste agora abre um EPUB que começa pela capa.
- **Teste antigo ajustado:** `test_ac8_o_painel_so_grava_em_aplicar_e_o_foco_e_visivel` (ED-04) lê
  o formulário inteiro do parágrafo; agora chama `expandir()` antes.

## ED-27 — A página do PDF numa aba da coluna direita  *(pedido do usuário, 2026-12-03)*

**Pedido:** a coluna da direita em duas abas — uma com a página do PDF, a outra com as
Propriedades de hoje — para ver a página e editar o texto ao mesmo tempo.

**Feito (2026-12-03):**
- `ui/editor/janela.py`: a coluna direita é um `ttk.Notebook` (`coluna_direita`) com "Página do
  PDF" (`quadro_pagina`) e "Propriedades" (a divisória `direita` de antes, com Propriedades e
  Xadrez). As larguras da ED-20 passam a medir o caderno. A escolha da aba vai no layout
  (`pagina_do_pdf`).
- `ui/editor/original.py`: o `PainelOriginal` mora na aba, um só para a janela, e segue o cursor
  da aba ativa (texto e código). `F9` põe a página à frente ou volta às Propriedades; o clique na
  aba faz o mesmo. A aba só aparece quando o livro veio de um PDF. Fora da vista Texto, a aba
  Propriedades fica desabilitada e a coluna só aparece com a página à frente.
- Alt+Enter, Exibir → Propriedades/Xadrez e o F6 trazem a aba Propriedades à frente.
- A divisória ao lado do editor deixa de receber o original (`PAINEIS_AO_LADO` só tem a prévia).
- `tests/test_editor_original.py`: o teste do F9 refeito para a aba, mais
  `test_o_clique_na_aba_escolhe_e_a_escolha_fica_no_layout` e
  `test_livro_sem_pdf_nao_tem_a_aba_da_pagina`; os testes da ED-16b/20/21 que perguntavam pela
  coluna na tela perguntam pelo `coluna_direita`.
- **Medido** (janela de 1340×700, DPI-aware, `F9` no capítulo 1 do documento sintético): o texto
  com a página aberta tinha 324 px de 648 (a divisória cortava pela metade) e a página 301 px;
  agora o texto fica com 645 px e a página com 366 px.

**Divergências:**
- A página no modo Código ocupa a coluna que a ED-20 tirava da tela nessa vista: é escolha do
  usuário (`F9`) e serve ao código, que também tem origem por linha.
- **Achado no Karpov (usuário, mesmo dia):** no modo Texto a aba ficava cinza. O cursor
  começava na marca "— página 9 —", que não tem origem; o painel apagava a página e escrevia o
  aviso no topo, mas a rolagem da página de antes ficava, e o aviso caía fora da vista. Conserto:
  `core.editor.original.origem_vizinha` dá à marca a página dela e ao texto escrito à mão a do
  vizinho (sem caixa), como o código já fazia pela tag da linha; sem página, a rolagem volta ao
  topo. "Reler a página" continua exigindo a origem do próprio bloco. Conferido no Karpov: a
  marca da página 9 mostra a página 9 (antes, `pagina=None`).

---

## ED-28 — Zoom na página do PDF  *(pedido do usuário, 2026-12-03)*

**Pedido:** "a página do PDF poderia ter zoom".

**Feito (2026-12-03):**
- `core/editor/original.py`: `escala_da_pagina` (o ajuste "largura", "pagina" ou um número, vezes a
  largura do painel, com teto de 6000 px na imagem) e `ajuste_do_zoom` (o valor do layout lido e
  preso entre 0,25 e 6, arredondado a três casas).
- `ui/editor/original.py`: a barra do painel tem `−`, o zoom em % do tamanho real (pela escala do
  Tk), `+`, "Largura" e "Página" (o ajuste ligado fica pressionado). Ctrl+roda amplia em volta do
  ponto do mouse; `+`/`−` e Ctrl+`+`/`−` com o foco na página, Ctrl+0 volta à largura;
  Shift+roda anda de lado, e o botão do meio arrasta. A rolagem horizontal só aparece quando a
  página passa da largura; a página mais estreita que o painel fica no meio, e o clique desconta a
  margem. O cursor noutro bloco leva a vista à caixa dele também de lado.
- O zoom vai no layout (`zoom_do_pdf`) e vale para o próximo livro.
- O canvas rola de 1 em 1 px (a roda e as setas andam 20 px por unidade, como antes): com o
  incremento de 20, o Tk arredondava a posição do zoom ancorado a 20 px, e o ponto sob o mouse
  andava 4,5 pt.
- `tests/test_editor_original.py`: `test_ajuste_e_escala_do_zoom` e
  `test_zoom_da_pagina_amplia_em_volta_do_mouse_e_fica_no_layout`.
- **Medido** (Karpov, p. 9, janela de 1340×760, DPI-aware, coluna de 366 px): na largura, 72 %;
  com Ctrl+roda e `+` a 2× a largura, 144 %, com a rolagem de lado e o ponto sob o mouse parado
  (no teste, a menos de 2 pt).

**Divergências:**
- O zoom é relativo à largura do painel, não absoluto: arrastar a divisória muda o tamanho da
  página na mesma proporção, como na "Largura". O número na barra é o tamanho real.

---

## ED-29 — A página segue o cursor na vista Código  *(pedido do usuário, 2026-12-03)*

**Pedido:** "a página do PDF poderia seguir o cursor no modo código também".

**O que havia:** a ED-27 já fazia a página seguir a linha do código, mas só com a página à frente
(`F9`). Quem deixava as Propriedades à frente no texto (o layout do usuário tinha
`pagina_do_pdf: false`) passava ao Código e via a coluna da direita sumir (ED-20: as
Propriedades são da vista Texto). E o código abre com o cursor na linha 1, antes de qualquer
bloco: a página ficaria cinza, como a marca de página ficava no texto antes do 12f35d5.

**Feito (2026-12-03):**
- `ui/editor/original.py`: na vista Código (capítulo, sem a prévia), a página aparece sozinha
  quando o livro tem PDF — `Original.no_codigo`, ligado de saída. O `F9` nessa vista alterna só
  essa escolha; a do texto (`ligado`) fica como estava. A vista Dividido segue a escolha do texto
  (a prévia já ocupa o lado). A aba da página só existe com o PDF no disco (`co.existe`).
- `core/editor/original.py`: `origem_na_linha(..., vizinha=True)` dá ao cabeçalho e à marca de
  página a página do bloco seguinte, sem caixa; a página sem bloco do PDF fica sem página. A
  regra sem `vizinha` (a do "Reler" e do `F4`) não muda.
- O layout guarda `pagina_no_codigo`.
- `tests/test_editor_original.py`: `test_origem_vizinha_na_linha_do_codigo`,
  `test_a_vista_codigo_mostra_a_pagina_sem_o_f9_e_segue_o_cursor`, e o teste do `F9` refeito
  (o `F9` no código não muda a aba do texto).
- **Medido** (Karpov, layout com as Propriedades à frente, DPI-aware): ao passar ao Código a
  coluna fica, com a aba "Página do PDF" à frente; linha 1 e linha 9 (a marca) → página 9 sem
  caixa (antes: coluna fora da tela, e sem página na linha 1); linhas 10, 40, 120, 264 → páginas
  9, 11, 18, 29 com a caixa do bloco.

**Divergências:**
- O `F9` passa a ter uma escolha por vista (texto e código), em vez de uma só.

---

## ED-30 — Reler só um trecho da página do PDF  *(escolha do usuário, 2026-12-04)*

**Pedido:** "Reler só um trecho do PDF" — escolhido entre as próximas implementações, quando os
roadmaps estavam fechados. O "Reler a página" (ED-18) refazia a página inteira.

**Feito (2026-12-04):**
- `ui/editor/original.py`: arrastar com o botão esquerdo na página do PDF marca um retângulo
  (azul, tracejado); o clique sem arrasto continua levando ao bloco. A faixa de baixo diz quantos
  blocos estão na área, com o começo do texto deles, e tem "Reler o trecho…" e ×; Esc tira a marca,
  a página que muda também. O retângulo atravessa o zoom. Ferramentas → "Reler o trecho marcado do
  PDF…" faz o mesmo.
- `core/editor/original.py`: `recortar_pagina` grava um PDF de uma página recortada no trecho
  (`set_cropbox`, também na página girada); o recorte limita a imagem **e** o texto do PDF (no
  Karpov, p. 11: 2.321 caracteres na página, 591 numa faixa), e então os três modos de leitura
  servem. O recorte vai ao mesmo processo do "Abrir PDF". `trazer_do_recorte` devolve os blocos à
  página de origem (`page_id`, página, caixa em pixels da leitura dela); `trocar_regiao` tira só os
  blocos do trecho e põe os relidos no lugar do primeiro (sem bloco no trecho, depois do último que
  começa acima dele).
- Quais blocos saem: a caixa põe no trecho o bloco com o centro dentro ou com 40 % da área coberta
  (`COBERTURA_MINIMA`), e o texto confirma: sai o bloco de texto cujo texto volta no relido (60 %
  dos caracteres, na ordem: `COBERTURA_DO_TEXTO`), e o sem texto (diagrama, figura); o outro
  fica, e a confirmação diz qual ficou e por quê.
- `tests/test_editor_original.py`: `test_recortar_pagina_corta_a_imagem_e_o_texto_tambem_na_pagina_girada`,
  `test_trazer_do_recorte_e_trocar_so_os_blocos_do_trecho`,
  `test_arrastar_na_pagina_marca_o_trecho_e_o_clique_ainda_vai_ao_bloco` e
  `test_reler_o_trecho_troca_so_os_blocos_dele` (com o leitor de mentira, que confere que recebeu
  só o recorte).
- **Medido** (Karpov, p. 11, leitor real, "Automático"): reler um parágrafo de 4 linhas da coluna
  da esquerda leva 6,0 s, contra 9,0 s da página inteira; o parágrafo volta inteiro ("18...f4?
  Black closes the kingside…") e os outros 12 blocos da página ficam.

**Achados (medidos, e o que se fez com eles):**
- **A caixa de margem a margem.** O leitor dá a cada bloco a largura da página, também nas
  duas colunas. Marcar a coluna da esquerda deixava o centro do bloco de fora (190,2 pt contra a
  borda em 190) — daí os 40 % de área — e punha no trecho o bloco da direita na mesma altura
  ("18...fxe4 Opening the position…"), que sumiria do livro. Daí o texto decidir: no Karpov, 1,00
  para o bloco certo e 0,18 para o da outra coluna; o mesmo texto com 25 % e 40 % das letras
  trocadas dá 0,86 e 0,68; blocos diferentes do livro, mediana 0,25 e p90 0,47. Depois do conserto:
  1 → 1, o da direita fica.
- **Duas linhas, a segunda curta.** O recorte de "had a different plan in mind to hurt the rook /
  on b6." volta como duas cópias da primeira linha com a mesma caixa (uma com "b6." no lugar do
  "a"), em "Automático" e em "Só OCR", com ou sem 18 pt de margem branca em volta. É o leitor com
  essa entrada, não o recorte; trechos de 4 linhas ou mais voltam certos. Fica registrado, sem
  conserto aqui: mudar a leitura pede o A/B das páginas de referência.

---

## Registro de execução

| Fase | Status | Data | Commit(s) | Medido (antes → depois) | O que divergiu da spec |
|---|---|---|---|---|---|
| ED-19 | **commitada** | 2026-12-03 | (ver "Feito" da fase) | campos da busca 0 → 221 px (1280×648) e 0 → 349 px (1024×640) | ver "Feito" |
| ED-20 | **commitada** | 2026-12-03 | (ver "Feito" da fase) | código 44% → 73% (Código) e 20% → 35% (Dividido) | prévia fica na divisória da aba; Dividido 35%, não 40% |
| ED-21 | **commitada** | 2026-12-03 | (ver "Feito" da fase) | texto com prévia: 455 + 486 px | sem sincronia de cursor no modo texto |
| ED-22 | **commitada** | 2026-12-03 | (ver "Feito" da fase) | navegador pelo título; 11 testes | "Fechar as outras" sem atalho (AltGr+W); D-3 pela proposta |
| ED-23 | **commitada** | 2026-12-03 | (ver "Feito" da fase) | fileira de barras 29 px com e sem ícones; texto 570 px | PNG gerado pelo script (desenhar na hora puxava o PyMuPDF) |
| ED-24 | **commitada** | 2026-12-03 | (ver "Feito" da fase) | caractere e zoom na barra; validação ordenável e em CSV; 14 testes | caixa Sim/Não do sistema no mal-formado |
| ED-25 | **commitada** | 2026-12-03 | (ver "Feito" da fase) | contraste ≥ 4,5:1 nos dois temas; 8 testes | atalho novo vale ao reabrir; paleta de xadrez clara no escuro |
| ED-26 | **commitada** | 2026-12-03 | (ver "Feito" da fase) | Kasparov abre na p. 5, não no "—" da p. 1; 7 testes | abre na página de direitos (sem semântica no livro) |
| ED-27 | **commitada** | 2026-12-03 | (ver "Feito" da fase) | texto com a página aberta 324 → 645 px; página 301 → 366 px | a página fica também no modo Código |
| ED-28 | **commitada** | 2026-12-03 | (ver "Feito" da fase) | Karpov p. 9: 72 % na largura, 144 % a 2×, ponto do mouse parado | zoom relativo à largura do painel |
| ED-29 | **commitada** | 2026-12-03 | (ver "Feito" da fase) | Karpov no Código: coluna fica, linha 1 → p. 9 (antes, sem coluna) | uma escolha do F9 por vista |
| ED-30 | **commitada** | 2026-12-04 | (ver "Feito" da fase) | Karpov p. 11: trecho 6,0 s contra 9,0 s da página; 1 → 1 com a outra coluna intacta | o texto confirma o que a caixa põe no trecho; duas linhas com a segunda curta saem duplicadas pelo leitor |
