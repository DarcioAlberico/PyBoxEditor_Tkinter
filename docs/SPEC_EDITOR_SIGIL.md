# Spec — O editor de livros com a ergonomia do Sigil

Versão: 0.1 (rascunho para o usuário aprovar)
Data: 2026-12-03
Estado: **especificação — nada implementado**
Base: `master` em `69d599f`
Roadmap: [ROADMAP_EDITOR_SIGIL.md](ROADMAP_EDITOR_SIGIL.md) (fases `ED-19` a `ED-26`, que seguem a
numeração do [ROADMAP_EDITOR.md](ROADMAP_EDITOR.md))
Antecessoras: [SPEC_EDITOR.md](SPEC_EDITOR.md) (o editor, ED-pré a ED-13) e
[ANALISE_JANELA_EDITOR.md](ANALISE_JANELA_EDITOR.md) (a análise de 2026-09-30, que deu a ED-14 a ED-16b)

## 1. O pedido e o que não é

O usuário pediu: estudar como o Sigil funciona, no código dele, e melhorar o nosso editor e
a nossa prévia a partir disso, porque o editor "está muito estranho para uma pessoa
trabalhar bem nele".

**O que esta spec é:** a lista do que tem de ser verdade na **janela** do editor de livros
(`ui/editor/`) para que ela se use como o Sigil se usa — onde está cada coisa, quanto espaço
cada região ganha, o que o teclado faz, o que a tela diz depois de cada ação. Cada
requisito (`S-nn`) diz como se confere: um teste com o nome dado ou um número tirado pelo
script de medida da §6.

**O que não é:**

- não copia código do Sigil (C++/Qt, GPL-3.0): copia **comportamento**, citado pelo arquivo
  do repositório deles para quem quiser conferir;
- não mexe no modelo, no dialeto, nos escritores de EPUB/DOCX/PDF nem na leitura do OCR
  (`core/editor/` só ganha o que for puro e sem Tk, como sempre);
- não troca o Tk por outro toolkit e não põe navegador embutido: a prévia continua no
  `fitz.Story` (DEC-05, ED-14), sem dependência nova (DEC-07);
- não tira o modo texto. O Sigil tirou o dele (§3.6); nós temos um motivo para ficar com ele
  (o autor de xadrez escreve lances e diagramas, não marcação), mas a lição do Sigil muda
  **o lugar** do modo texto na janela (S-03).

## 2. O que foi medido no nosso editor (2026-12-03)

Editor aberto como o `appy.py --editor` abre (processo DPI-aware, `tk scaling` do monitor),
na geometria que o `appy` escolhe para a tela do usuário (1360×768 a 125% → janela
**1280×648**), com `settings.json` vazio (o layout de quem abre pela primeira vez) e o livro
`Kasparov - The Dynamic Benko Gambit (2012).epub`, capítulo `pagina-0021.xhtml`.

| Medida | Texto | Código | Dividido | Dividido + `Ctrl+F` |
|---|---|---|---|---|
| Navegador (largura) | 277 | 277 | 277 | 277 |
| Coluna da direita: Propriedades + Xadrez (largura) | 369 | 369 | 369 | 369 |
| Editor (`Text`, largura × altura) | 569×570 | 561×553 | **257**×553 | **257×398** |
| Campo "Localizar" da Busca | — | — | — | **não aparece (0 px)** |
| Campo "Substituir por" | — | — | — | **não aparece (0 px)** |

O que as capturas mostram, além dos números:

1. **A Busca não tem onde digitar.** Os rótulos "Localizar:" e "Substituir por:" aparecem,
   mas os campos ficam com largura zero: o painel (`ui/editor/busca.py:51-75`) põe os campos
   na coluna 1 (`weight=1`) e a grade de oito botões na coluna 2, e quando a largura não
   chega (o caderno de baixo tem a largura do centro, ~590 px), o `grid` tira da coluna
   elástica primeiro. É o defeito mais grave: quem aperta `Ctrl+F` não consegue buscar.
2. **No modo código e no Dividido, 29% da janela é de ferramentas do modo texto.** O painel
   Xadrez (figurinas, avaliações, lances, ideias, lado, todos os NAGs) e a moldura vazia de
   Propriedades continuam à direita, e o código fica com 257 px (20% da janela) — as linhas
   do XHTML aparecem cortadas no meio da primeira tag.
3. **A prévia disputa o centro com o código** em vez de ter o lugar dela. No Sigil, a prévia
   é um painel à direita (ver §3.1); aqui ela divide os 569 px do centro com o editor.
4. **O navegador é uma lista de 322 linhas iguais** ("pagina-0001.xhtml — Página 1", …): o
   nome do arquivo e o título repetem a mesma informação, e não se escolhe mais de um
   arquivo (`selectmode="browse"`, `ui/editor/navegador.py:36`), então "juntar", "excluir"
   e "buscar nos marcados" só se fazem um por um.
5. **Todos os botões pesam o mesmo:** três grupos de botões de texto cinza ("Novo", "Abrir",
   "Salvar", "Desfazer", …, "Esq", "Centro", "Dir", "Just", "• Lista") — o olho vai às barras
   antes do texto. São 230 itens de menu (`ui/editor/menus.py`: Arquivo 18, Editar 37,
   Exibir 29, Inserir 27, Formatar 36, Xadrez 29, Ferramentas 23, Livro 27, Ajuda 4), e as
   barras não dizem qual é o atalho de cada botão.
6. **A janela abre na capa** (`pagina-0001.xhtml`, um parágrafo "—"), com Propriedades
   mostrando um formulário de parágrafo inteiro para esse traço.

A crítica de design completa (método `design:design-critique`) está na §7.

## 3. Como o Sigil faz (lido no código, `Sigil-Ebook/Sigil`, `master` de 2026-12)

Os caminhos são relativos a `src/` no repositório deles. Só entra aqui o que foi lido na
fonte; o que não se achou está marcado.

### 3.1 A janela (`MainUI/MainWindow.cpp`, `ExtendUI()`; `Form_Files/main.ui`)

- **Centro:** as abas (`TabManager`) e, **embaixo delas**, a faixa de Localizar e
  Substituir (`FindReplace`), escondida até `Ctrl+F`, `Esc` a esconde. Não é um painel
  acoplável: é uma faixa sob o editor, com margem zero.
- **Painéis acopláveis**, cada um com um item em Exibir que o liga e desliga:
  Navegador do livro (esquerda, `Alt+F1`), Clipes (esquerda, escondido), Sumário (direita,
  `Alt+F3`), **Prévia (direita, em abas com o Sumário, visível por padrão, `F10`)**,
  Resultados da validação (embaixo, escondido na primeira vez, `Alt+F2`). Exibir tem ainda
  "Foco no código / navegador / prévia / sumário / clipes".
- **Barras:** 26 barras pequenas de ícones em duas fileiras; Exibir → Barras liga e desliga
  cada uma; duas nascem escondidas. O tamanho do ícone acompanha a fonte da interface
  (`sizeMenuIcons()`: altura da linha × fator da preferência, entre 12 e 48 px).
- **Barra de status:** mensagem passageira (`ShowMessageOnStatusBar(msg, ms)`); à direita,
  **o nome Unicode do caractere sob o cursor** ("BLACK CHESS KNIGHT (U+265E) - Line: L,
  Col: C"), a zona de soltar arquivos, o zoom em % e um **controle deslizante de zoom**.
- **Layout guardado:** geometria e `saveState` das barras e painéis; o `restoreState` só é
  aplicado **na primeira ativação da janela**, não no construtor, porque antes disso os
  painéis não têm geometria real (comentário que cita QTBUG-46620).
- **Título:** `nome[*] - epubN - Sigil`; o `*` é do livro inteiro, não da aba.

### 3.2 O navegador do livro (`MainUI/BookBrowser.cpp`, `MainUI/OPFModel.cpp`)

- Grupos fixos nesta ordem: Text, Styles, Images, Fonts, Misc, Audio, Video; OPF e NCX no
  topo. Só o grupo Text aceita soltar (reordenar a espinha).
- **Seleção múltipla** (`ExtendedSelection`); renomear só por `F2` ou menu (o clique lento
  não renomeia); nome longo **elidido no meio**; altura de linha uniforme.
- Dica de cada arquivo: caminho, semântica `(…)` e propriedades do manifesto `[…]`.
- Abrir: o gesto de "ativar" da plataforma (duplo clique, `Enter`); `Alt+PgUp`/`Alt+PgDown`
  vão ao arquivo anterior/seguinte.
- Menu de contexto **conforme a seleção** (HTML, grupo Text, folhas, imagens, fontes); as
  ações em massa destrutivas confirmam com "não pode ser desfeito".

### 3.3 As abas (`Tabs/TabManager.cpp`, `Tabs/TabBar.cpp`)

- Uma aba por arquivo: abrir um arquivo já aberto **reaproveita** a aba e rola até a linha.
- Abas móveis, com botão de fechar, menu de contexto "Fechar as outras".
- `Ctrl+PgDown`/`Ctrl+PgUp` = aba seguinte/anterior, com volta; `Ctrl+W` fecha;
  `Ctrl+Alt+W` fecha as outras; os quatro ficam desabilitados com uma aba só.
- Ao sair do código mal-formado: caixa com **"Consertar automaticamente"** e **"Consertar à
  mão"** (vai à linha do erro).

### 3.4 O editor de código (`ViewEditors/CodeViewEditor.cpp`, `Misc/XHTMLHighlighter2.cpp`)

- Realce por regras; **espaços especiais (nbsp e parentes) com sublinhado tracejado** na cor
  da entidade; erro de ortografia com sublinhado ondulado.
- Calha de números de linha: **clicar na calha seleciona a linha**, arrastar estende.
- **Linha atual** com fundo de largura inteira, que **esmaece quando o editor perde o foco**.
- Caret dentro de uma tag → a tag de abertura e a de fechamento correspondente se acendem.
- Sem autocompletar; há "Inserir tag de fechamento" (`Ctrl+.`), apagar linha, ir para a
  linha, dividir no cursor.
- "Ir ao link ou estilo" (`F3`) e **Voltar** (`Ctrl+\`), com pilha de posições.
- "Quebra de linha" liga e desliga pelo menu de contexto. Zoom guardado por tipo de vista.

### 3.5 A prévia (`MainUI/PreviewWindow.cpp`, `ViewEditors/ViewPreview.cpp`)

- Painel à direita com o motor web; barra pequena: Inspecionar, Selecionar tudo, Copiar,
  Atualizar, Trocar a CSS de usuário, Imprimir.
- Redesenha o **texto em memória** da aba (não o arquivo salvo), com **atraso de 1000 ms
  configurável** (`uiPreviewTimeout`), reiniciado a cada mudança. Com uma CSS na frente,
  redesenha o último HTML mostrado.
- Sincronia nos dois sentidos pelo caminho do elemento (`{tag, índice do filho}` desde a
  raiz); clique num link da prévia abre o arquivo e o fragmento.
- Título "Prévia (L×A) arquivo".

### 3.6 A lição da BookView (`ChangeLog.txt`)

O Sigil teve um modo de edição visual (BookView) até a 0.9.15, quando o tirou: ele dependia
do WebKit, **sujava a marcação** (spans de estilo, CSS no `body`) e manter duas vistas
editáveis em sincronia foi uma fonte constante de defeitos (0.9.3, 0.9.8 e várias correções
de cursor). O que ficou: **uma fonte de verdade editável** (o código), **uma prévia só de
leitura ao vivo** com cursor sincronizado, e a edição visual num programa à parte (PageEdit),
aberto com uma tecla.

**O que isso nos ensina:** o nosso modo texto não suja a marcação (o modelo e o dialeto o
impedem; é o que a DEC-02 resolveu), mas a janela ainda o trata como "a" vista e põe em
volta dele tudo o que é dele (Propriedades, Xadrez) — inclusive quando se está no código. O
Sigil organiza a janela em volta do **código + prévia**. Nós temos três vistas; cada uma
tem de ter a sua disposição (S-03).

### 3.7 Localizar e substituir (`MainUI/FindReplace.cpp`, `Form_Files/FindReplace.ui`)

- Modos: Normal, Maiúsculas, Regex (com dica que explica cada um); o regex é **conferido
  enquanto se digita** ("Regex válido" / "Regex inválido: … posição N" na dica do campo).
- Opções do regex num menu (DotAll, Mínimo, escapar a seleção, propriedades Unicode); caixas
  **Circular** e **Só texto** (fora das tags).
- Escopo: arquivo atual, todo o HTML, HTML marcado no navegador, HTML em abas, CSS…; e
  "texto marcado". `Ctrl`+clique num botão limita aquela busca ao arquivo atual.
- `Shift`+"Substituir todas" abre a **escolha das substituições**; `Shift`+"Contar" faz o
  ensaio sem trocar.
- A faixa tem **o seu próprio rótulo de resultado**: "Ocorrências: n", "Substituições: n",
  "Nenhuma ocorrência", "Fim da busca" — apagado depois de 20 s.
- Campos com histórico e completar; opções lembradas; buscas salvas em árvore com grupos.

### 3.8 Validação, preferências, atalhos

- Resultados da validação numa **tabela ordenável** (Arquivo, Linha, Posição, Mensagem),
  cor por gravidade, duplo clique abre na linha, "Exportar tudo…" em CSV/TXT, "Nenhum
  problema encontrado!" quando vazio (`MainUI/ValidationResultsView.cpp`).
- Preferências em páginas (Aparência, Geral, Atalhos, Idioma, Ortografia, Entidades,
  Plugins). Aparência: fonte e cores do código (dois jogos completos, claro e escuro), fontes
  da prévia, **tamanho do ícone e fonte da interface, tema escuro**, **borda de foco** e
  **cursor de largura dupla** (acessibilidade).
- Atalhos: árvore com filtro, captura do acorde, **conflito mostrado** ("Conflita com: X"),
  Atribuir/Remover/Restaurar tudo; cada ação tem um id estável (`MainWindow.NextTab`).

### 3.9 O que não se achou na fonte do Sigil

`Ctrl+Tab` para trocar de aba; autocompletar no código; marca de alterado por aba;
gravação automática. Não entram como requisito "porque o Sigil tem".

## 4. Onde estamos em relação ao Sigil

| Sigil | Nós (arquivo) | Lacuna |
|---|---|---|
| Faixa de busca sob o editor, `Esc` fecha | caderno de baixo com Busca/Resultados/Mensagens/Validação, nasce recolhido (ED-16) | **campos somem** (§2.1); resultado da busca vai à barra de status, não à faixa |
| Regex conferido ao digitar | erro do regex só ao buscar | S-05 |
| Contar, escolher substituições, ensaio | Contar, Listar, Substituir todos (`busca.py`) | escolher quais trocar |
| Prévia em painel à direita, visível | prévia no centro, ao lado do código, só no Dividido/`F12` (ED-14) | S-03 |
| Painéis conforme a vista | Propriedades + Xadrez em todas as vistas | S-03 |
| Navegador com grupos, seleção múltipla, elide | grupos e menu completos (ED-08), arrastar, `F2`, **seleção única**, nome + título | S-07, S-08 |
| Abas: reaproveita, "Fechar as outras", `Ctrl+PgUp/PgDn` | reaproveita; `Ctrl+PgUp/PgDn` = **capítulo** anterior/seguinte; sem menu na aba | S-09 (decisão D-3) |
| Ícones que escalam com a fonte, barras ligáveis | botões de texto, três barras | S-10 (decisão D-1) |
| Nome Unicode do caractere sob o cursor, zoom deslizante | capítulo, bloco, palavras, idioma, modo, estado | S-11 |
| Linha atual que esmaece, calha que seleciona linha, nbsp visível | linha atual e casamento (`codigo.py`, `realce.py`), calha (`calha.py`) | S-12 |
| Validação em tabela ordenável, exportar | lista na aba Validação, clique leva à linha | S-13 |
| Tema escuro da janela, fonte da interface, borda de foco | tema claro/escuro **só do código** (`preferencias.py:29`), anel de foco nos botões (ED-13) | S-14 (decisão D-2) |
| Editor de atalhos com conflito | tabela de atalhos + teste de conflito (`atalhos.py:227`), sem editor | S-15 |
| Pontos de verificação (git) | pontos de verificação (ED-01) | — (temos) |
| Ir ao link e voltar | `ir_ao_alvo`/`voltar` no código (ED-02) | — (temos) |
| Consertar ao sair do mal-formado | `consertar.py`, "Bem-formado"/"Consertar" na barra | caixa com as duas saídas (S-12) |

## 5. Requisitos

Cada requisito diz **o que tem de ser verdade**, **como se confere** e a fase. "Medido"
quer dizer: o script `scripts/medidas/medir_janela_do_editor.py` (§6) imprime o número, na
geometria 1280×648 DPI-aware com o Kasparov, e o número entra no registro da fase.

### Tema A — o que hoje impede de trabalhar

**S-01 — A Busca sempre tem onde digitar.** Em qualquer largura a partir da mínima da
janela (`LARGURA_MINIMA` do `appy`, 1024 px), os campos Localizar e Substituir têm **≥ 200 px** e
ficam na mesma fileira do rótulo; os botões que não cabem descem para uma segunda fileira
ou viram um menu "Mais". *Confere:* `test_busca_tem_campo_em_qualquer_largura` (painel a
600, 800 e 1280 px; `winfo_width` dos dois campos ≥ 200 e `winfo_ismapped`); medido nas
quatro vistas. Fase ED-19.

**S-02 — A faixa de busca diz o resultado nela mesma.** Depois de Localizar, Contar,
Substituir ou Substituir todos, um rótulo na faixa mostra "n ocorrências", "n
substituições", "Nenhuma ocorrência" ou "Fim do capítulo — recomeça do início" e some
depois de 20 s; `Esc` com o foco na faixa a recolhe e devolve o foco ao editor. *Confere:*
`test_faixa_de_busca_diz_o_resultado`, `test_esc_recolhe_a_busca`. Fase ED-19.

### Tema B — cada vista com a sua disposição

**S-03 — A coluna da direita é da vista.** No modo **texto**: Propriedades e Xadrez à
direita (como hoje). No **código**: a coluna da direita some (ou mostra o Sumário, se o
usuário quiser), e o editor ganha a largura. No **Dividido**: a **prévia ocupa a coluna da
direita** (como o painel de Prévia do Sigil), não o centro. A largura de cada coluna é
lembrada **por vista**. *Confere:* `test_coluna_da_direita_acompanha_a_vista`; medido: editor
de código ≥ 55% da largura da janela no modo código e ≥ 40% no Dividido (hoje 44% e 20%),
prévia ≥ 30% no Dividido. Fase ED-20.

**S-04 — O layout lembrado é aplicado depois do primeiro desenho.** As posições das
divisórias gravadas só se aplicam depois do primeiro `<Map>`/`update_idletasks` da janela
(a lição do `restoreState` adiado do Sigil, §3.1); uma divisória gravada fora da faixa
(janela menor que a da gravação) cai para a proporção padrão. *Confere:*
`test_layout_aplicado_depois_do_mapa`, `test_divisoria_fora_da_faixa_volta_ao_padrao`. Fase ED-20.

**S-05 — O regex é conferido enquanto se digita.** Com Regex marcado, o campo Localizar
ganha borda vermelha e a dica "Regex inválido: <mensagem do `re`>, posição N" 300 ms depois
da última tecla; válido, volta ao normal. *Confere:* `test_regex_invalido_avisa_ao_digitar`.
Fase ED-19.

**S-06 — A prévia é um painel de primeira classe.** `F10` (como no Sigil; `F12` continua)
liga e desliga a prévia **em qualquer vista**, inclusive no modo texto; o título diz
"Prévia — arquivo"; o atraso do redesenho é preferência (padrão 300 ms, entre 100 e
2000); clique num link da prévia abre o capítulo e o fragmento. *Confere:*
`test_previa_em_qualquer_vista`, `test_link_da_previa_abre_o_alvo`,
`test_atraso_da_previa_vem_da_preferencia`. Fase ED-21.

### Tema C — o navegador e as abas

**S-07 — O navegador mostra o que distingue os arquivos.** Cada linha do grupo Texto mostra
**o título do capítulo** (o `<title>` ou o primeiro título do corpo) e, só quando o título
falta ou se repete, o nome do arquivo; nomes longos são encurtados no meio ("Kasparov… –
Capítulo 3"); a dica mostra o caminho, a semântica e as propriedades do manifesto. Os grupos
que não são Texto nascem recolhidos. *Confere:* `test_navegador_mostra_o_titulo`,
`test_nome_longo_elidido_no_meio`, `test_dica_do_arquivo`. Fase ED-22.

**S-08 — O navegador aceita seleção múltipla.** `Ctrl`+clique e `Shift`+clique marcam
vários; excluir, juntar (os capítulos marcados, na ordem da espinha), vincular folhas e
"buscar nos marcados" valem para todos; ações em massa que não se desfazem confirmam com a
contagem. Arrastar com vários marcados move o bloco. *Confere:*
`test_navegador_selecao_multipla`, `test_juntar_os_marcados`, `test_excluir_varios_confirma`.
Fase ED-22.

**S-09 — As abas se trocam e se fecham como no Sigil.** Menu de contexto na aba (Fechar,
Fechar as outras, Mostrar no navegador); atalhos para aba seguinte/anterior com volta, e
"Fechar as outras"; desabilitados com uma aba só. A tecla depende da decisão D-3.
*Confere:* `test_menu_da_aba`, `test_aba_seguinte_com_volta`, `test_fechar_as_outras`. Fase ED-22.

### Tema D — barras, status e código

**S-10 — Barras de ícones com peso certo.** Os botões das barras viram ícone + dica (a dica
diz o nome **e o atalho**: "Salvar (Ctrl+S)"); o ícone acompanha a fonte da interface (como
o `sizeMenuIcons` do Sigil: 16 px a 100%, 20 a 125%) e tem versão clara e escura; Exibir →
Barras liga e desliga cada barra; a barra de arquivo e a da vista nunca passam de uma
fileira a 1280 px. Os ícones são arquivos do pacote (`recurso()`), com licença registrada
(decisão D-1). *Confere:* `test_dica_tem_o_atalho`, `test_icone_acompanha_a_escala`,
`test_barras_ligaveis`; o wheel conferido leva os ícones
(`scripts/verificar_empacotamento.py --wheel`). Fase ED-23.

**S-11 — A barra de status diz o caractere e o zoom.** Um campo mostra o caractere sob o
cursor com o nome Unicode e o código ("♞ BLACK CHESS KNIGHT U+265E") — no livro de xadrez é
o que distingue `⩲` de `±` e a figurina do caractere latino; um controle de zoom (−, %, +)
com o mesmo efeito do `Ctrl+roda`. A mensagem passageira (`status`) some depois de 10 s.
*Confere:* `test_status_mostra_o_caractere`, `test_zoom_da_barra`. Fase ED-24.

**S-12 — O código se lê como no Sigil.** No modo código: linha atual que esmaece sem foco;
clique na calha seleciona a linha e arrastar estende; espaço inseparável e os outros espaços
especiais com sublinhado tracejado; "Quebra de linha" no menu de contexto (lembrada, padrão
**ligada** no Dividido); ao sair de um XHTML mal-formado, uma caixa com "Consertar
automaticamente" e "Ir ao erro". *Confere:* `test_linha_atual_esmaece`,
`test_calha_seleciona_linha`, `test_espacos_especiais_marcados`, `test_quebra_de_linha_do_codigo`,
`test_caixa_do_malformado`. Fase ED-24.

**S-13 — A validação é uma tabela.** Colunas Arquivo, Linha, Mensagem, Gravidade,
ordenáveis pelo cabeçalho; cor por gravidade (de `ui/tema.py`); duplo clique ou `Enter`
leva à linha; "Exportar…" em CSV; vazia diz "Nenhum problema encontrado." *Confere:*
`test_validacao_em_tabela`, `test_validacao_exporta_csv`. Fase ED-24.

### Tema E — aparência e teclado

**S-14 — Aparência da janela inteira.** Preferências → Aparência: tamanho da fonte da
interface, tema **claro/escuro da janela** (não só do código; decisão D-2), borda de foco
ligável. As cores saem de tokens (`ui/tema.py` para a janela; as do papel e do realce
continuam em `ui/editor/`), com contraste ≥ 4,5:1 para texto e ≥ 3:1 para a borda de foco nos
dois temas. *Confere:* `test_tema_escuro_pinta_a_janela`, `test_contraste_dos_tokens` (conta
a razão de contraste de cada par texto/fundo dos dois temas). Fase ED-25.

**S-15 — Editor de atalhos.** Preferências → Atalhos: tabela com filtro, captura do acorde,
conflito mostrado pelo nome do outro comando (a regra que `atalhos.py:227` já sabe), Atribuir
/ Remover / Restaurar; o acorde gravado nas preferências por nome de comando (id estável), e
conferido também no X11 (CLAUDE.md). *Confere:* `test_editor_de_atalhos_mostra_conflito`,
`test_atalho_do_usuario_sobrevive_ao_reabrir`. Fase ED-25.

### Tema F — a primeira impressão

**S-16 — O livro abre no primeiro capítulo de texto.** Ao abrir um livro sem sessão
gravada, a aba é o primeiro capítulo da espinha que não é capa nem sumário (pela semântica
e, sem ela, pelo primeiro com ≥ 200 caracteres de texto). Com sessão, as abas da sessão.
*Confere:* `test_abre_no_primeiro_capitulo_de_texto`. Fase ED-26.

**S-17 — Propriedades não mostra formulário para o que não se edita.** Num parágrafo de
estilo padrão sem nada definido, Propriedades mostra uma linha ("Parágrafo · estilo
primeira") e um botão "Editar parágrafo…", não os dez campos vazios; os campos aparecem ao
pedir ou quando há valor. *Confere:* `test_propriedades_resumidas`. Fase ED-26.

**S-18 — A vista inicial é escolha do usuário.** Preferência "Abrir capítulos em: Texto /
Código / Dividido" (decisão D-4), valendo para as abas novas. *Confere:*
`test_vista_inicial_da_preferencia`. Fase ED-26.

## 6. Como se mede

`scripts/medidas/medir_janela_do_editor.py` (entra na ED-19, antes de qualquer mudança, e
tira a linha de base da §2): abre o editor DPI-aware como o `appy`, com `settings.json`
temporário, na geometria do `_geometria_que_cabe` da tela (ou `--geometria 1280x648`), abre
o livro e o capítulo dados, passa pelas vistas Texto, Código, Dividido e Dividido + busca, e
imprime em JSON a largura e a altura de: navegador, coluna da direita, editor de texto, editor
de código, prévia, campos da busca; com `--capturas pasta`, grava um PNG por vista. O teste
`test_medir_janela_do_editor` (marca `gui`) roda o script com um livro montado por
`tests/editor_livros.py` e confere o formato da saída.

Toda fase da série registra a saída do script antes e depois, e a conferência visual a
1360×768 a 125% (memória do projeto: só vale com o processo DPI-aware).

## 7. Crítica de design (método `design:design-critique`, sobre as capturas da §2)

**Impressão geral.** A janela tem tudo — menus completos, xadrez de primeira classe,
validação, prévia de verdade —, mas não diz **o que fazer primeiro**: três barras de botões
iguais, duas colunas de painéis e o texto espremido no meio. O maior ganho não é ferramenta
nova; é dar o espaço ao que se edita e tirar da tela o que não serve à vista atual.

| Achado | Gravidade | Requisito |
|---|---|---|
| Busca sem campo para digitar | 🔴 | S-01 |
| Código com 257 px no Dividido; coluna de xadrez no modo código | 🔴 | S-03 |
| Prévia no centro em vez de ter coluna própria | 🟡 | S-03, S-06 |
| Navegador de 322 linhas iguais, seleção única | 🟡 | S-07, S-08 |
| Botões de texto todos com o mesmo peso, sem o atalho na dica | 🟡 | S-10 |
| Abre na capa, com formulário vazio em Propriedades | 🟡 | S-16, S-17 |
| Resultado da busca longe de onde se buscou | 🟢 | S-02 |

- **Hierarquia:** o olho vai às barras (alto contraste, muitos elementos) antes do texto;
  deveria ir ao texto e, em segundo lugar, à aba ativa e à vista.
- **Consistência:** "Aplicar" em três painéis, rótulo de texto ao lado de botão de símbolo;
  a vista ativa só se vê no botão afundado e na barra de status.
- **Acessibilidade:** texto preto no branco passa; os botões de avaliação têm ~44×44 px
  (bom), as figurinas da barra ~16 px de glifo (pequeno a 125%); o anel de foco da ED-13
  fica. A S-14 mede o contraste dos dois temas.
- **O que funciona:** a prévia pelo `fitz.Story` com a CSS do livro e os diagramas; o
  painel Xadrez completo; o título com "•" quando há alteração; as três vistas na barra
  (ED-15); o navegador com grupos e menu de contexto inteiro (ED-08).

## 8. Decisões do usuário

| # | Pergunta | Proposta |
|---|---|---|
| D-1 | De onde vêm os ícones da S-10? | Um conjunto livre (Lucide ou Tabler, licença MIT), rasterizado em PNG 16/20/24/32 px claro e escuro por um script em `scripts/`, os PNG no pacote; sem dependência nova. Alternativa: só os glifos da fonte "Segoe Fluent Icons" do Windows — não existe no Linux da CI. |
| D-2 | Tema escuro da janela inteira na S-14? | Sim, com o `ttk` "clam" recolorido pelos tokens; o "vista" do Windows não aceita cor de fundo nos botões. Custo: o anel de foco e os testes de cor da ED-13 se refazem. |
| D-3 | `Ctrl+PgUp/PgDn` vai ao capítulo (hoje) ou à aba (Sigil)? | Ficar com o capítulo (é o hábito de quem já usa) e dar à aba `Ctrl+Shift+PgUp/PgDn`; `Alt+PgUp/PgDn` para o arquivo anterior/seguinte do navegador, como o Sigil. |
| D-4 | A vista inicial (S-18) padrão é Texto? | Sim; Dividido para quem escolher. A ED-15 já recusou mudar a vista sozinha. |

## 9. Fora do escopo

- O "Só texto" (buscar fora das tags) e a função de substituição em Python do Sigil: a nossa
  busca já é sobre o modelo no modo texto; fica para quando o usuário pedir.
- Plugins, automação, Inspector da prévia, zona de soltar arquivos.
- Painel de Clipes acoplável: os clipes já existem (ED-08) e têm menu e atalhos.
