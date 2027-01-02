# Roadmap — Os motores de leitura revistos, e o motor de estrutura

Versão: 2.3 (11 rodadas de um crítico e 11 rodadas de três críticos especialistas; a 22ª reviu a régua do ganho depois da parada da ME-02a; a v2.2 e a v2.3, sem rodada, levam as decisões do usuário na L-22)
Data: 2026-12-23 (a v2.2 é de 2026-12-08; a v2.1, de 2026-12-07; a v2.0, de 2026-12-04)
Estado: **em execução** (o registro abaixo); a v2.1 — a ME-02c, o real ampliado, como régua do ganho — aprovada pelo usuário em 2026-12-07; a v2.2 — a auditoria cega da verdade conhecida e o teto da ampliação em 600 e 1.200 dpi — pelas decisões dele de 2026-12-08; a v2.3 — a validação da L-22 sem o N4_134 — pela de 2026-12-23; a v2.4 — cada volume do *Yusupov Complete* como uma obra — pela de 2026-12-30
Base: `master` em `1869944` (a v2.0); a v2.1 sobre `89c4bd2`; a v2.2 sobre `ae869b5`; a v2.3 sobre `4076e92`; a v2.4 sobre `b01a804`
Spec: [SPEC_MOTOR_DE_ESTRUTURA.md](SPEC_MOTOR_DE_ESTRUTURA.md) (requisitos `M-nn`, limiares `L-nn`,
decisões `D-n`; o registro do crítico na §11)

As fases se chamam `ME-nn` (com letra quando uma fase foi partida). Se o usuário já tiver usado um
desses números, o dele fica e o nosso vai para o próximo livre, conferido na hora do commit. A
linha **Requisitos** de cada fase é a fonte da matriz requisito × fase, e a tabela "As
dependências" é a fonte do grafo, que `tests/test_spec_motor_de_estrutura.py` (M-47) confere: cada
`M-nn` em exatamente uma fase, e toda dependência antes na ordem.

## A ordem

1. **A régua mínima, e os defeitos vivos, primeiro** (Onda 0: ME-00a, ME-00b, ME-00c, ME-00e). A régua que
   prova identidade e "sem piora" (ME-00a) vem antes de tudo; logo depois, os **consertos** de
   defeitos que hoje estragam a saída em silêncio (o corretor de prosa, o `"?"` do `predict`, a
   SkakNew, o rei inventado), que não precisam da régua de ganho.
2. **Ao lado do núcleo, os gabaritos** (ME-01, que espera o usuário; ME-02a e ME-02b, o corpus por
   construção, descritivo desde a ME-02a; ME-02c, o real ampliado, a régua do ganho desde a v2.1). São
   `scripts/` e `benchmarks/` (a ME-02c toca também `core/coleta.py`, `config/paths.py` e
   `tests/conftest.py`): correm em paralelo com a Onda 1, e a ME-02c fecha antes da primeira
   melhoria da Onda 4.
3. **O núcleo puro** (Onda 1: ME-03, ME-03b, ME-04a, ME-04b, ME-04c): a migração do que o editor já faz,
   com paridade; a correção dos defeitos de xadrez herdados (o editor que o usuário usa hoje
   melhora aqui: `Cf3` deixa de virar `f3`, o diagrama deixa de ser "brancas, lance 1"); a árvore,
   a âncora e a integração — sem mudar o texto lido.
4. **Os sinais de xadrez e a entrega** (Ondas 2 e 3: ME-05a, ME-05b, ME-06, ME-09, ME-08a, ME-08b): ligação,
   funções e exercícios, PGN (sobe para logo depois da ME-06: é defeito vivo do editor), o editor e a
   janela principal.
5. **Os consertos e as melhorias dos motores existentes** (Onda 4) (ME-15, ME-16, ME-11a, ME-12, ME-11b,
   ME-13, ME-14, ME-10), pela ordem do valor para o leitor — o diagrama errado estraga o exercício
   inteiro, o lance errado quebra a linha e o PGN, e o erro de prosa o leitor corrige de cabeça —, em
   série, cada uma com L-01 e L-03, e cada uma pode terminar "recusada".
6. **O fecho** (ME-18).

**Ordem topológica:** ME-00a → ME-00b → ME-00c → ME-00e → ME-03 → ME-03b → ME-04a → ME-04b →
ME-04c → ME-05a → ME-05b → ME-06 → ME-09 → ME-08a → ME-08b → ME-15 → ME-16 → ME-11a → ME-12 →
ME-11b → ME-13 → ME-14 → ME-10 → ME-06b → ME-18; em paralelo, ME-01 depois da ME-00a, e ME-02a → ME-02b e
ME-02a → ME-02c depois da ME-00e (a ME-02c antes da ME-11a).

## As dependências

"Duro" = a fase não começa sem a outra num estado `fechada*` (`fechada` ou `fechada: recusada`: a
ME-14 começa mesmo com a ME-13 recusada, usando o léxico de produção que estiver valendo). "Usa se houver" = a fase fecha sem ela, e a parte que
dependia dela fica "pendente de" (não é estado da fase; é uma linha do registro).

| Fase | Depende de (duro) | Usa se houver |
|---|---|---|
| ME-00a | — | — |
| ME-00b | ME-00a | — |
| ME-00c | ME-00a | D-1 (o `.json` dos 2 FEN da M-06) |
| ME-00e | ME-00c (a contagem da M-53) | — |
| ME-01 | ME-00a | D-1, D-2 (só as páginas do usuário), D-6 |
| ME-02a | ME-00e | — |
| ME-02b | ME-02a | — |
| ME-02c | ME-02a | D-1 (a conferência de ≥ 4 páginas, M-87) |
| ME-03 | ME-00a, ME-01 (o gabarito do agente congelado por SHA, M-75) | — |
| ME-03b | ME-03, ME-00e (a régua M-27 e a base de estrutura) | D-1 (a página anotada da M-12) |
| ME-04a | ME-03b | — |
| ME-04b | ME-04a | — |
| ME-04c | ME-04b | — |
| ME-05a | ME-04c | os 346 da F8.4, se na máquina |
| ME-05b | ME-05a | os 346 da F8.4, se na máquina |
| ME-06 | ME-05b | — |
| ME-09 | ME-06 (M-16), ME-04a (M-49) | — |
| ME-08a | ME-09 | — |
| ME-08b | ME-08a | — |
| ME-15 | ME-08b, ME-00e, ME-02b (M-60) | os 346; D-7 |
| ME-16 | ME-15, ME-02b (M-60) | D-7 |
| ME-11a | ME-16, ME-03b, ME-02b, ME-02c (a régua do ganho) | D-7 |
| ME-12 | ME-11a, ME-02b (M-51, o portão M-34), ME-02c | D-7 |
| ME-11b | ME-12 (o crivo e a família medidos sobre o peso que fica) | — |
| ME-13 | ME-11b, ME-00b | — |
| ME-14 | ME-13 (o léxico da M-32), ME-02c (a régua do ganho e o estrato "trama" da M-62) | D-8 (a variante `best`) |
| ME-10 | ME-14, ME-08b (o diário), ME-05b (M-58), ME-02c (os casos reais do L-06) | D-3 |
| ME-06b | ME-06, ME-10 | ME-01 conferido pelo usuário (D-1): sem ele, `transferida: PD-nn` |
| ME-18 | todas | D-4 |

## Paralelismo

Duas fases só correm em paralelo (worktrees próprios) quando não tocam o mesmo arquivo e não
trocam a base de medida uma da outra: todo merge que muda a leitura troca o "antes" das outras
(item 5 da revisão geral 2) e invalida o depósito da M-69 (chaveado pelo hash dos arquivos da
leitura).

| Arquivo | Fases que o tocam |
|---|---|
| `core/livro.py` | ME-00b, ME-04c, ME-05a, ME-11a, ME-11b, ME-14, ME-16 |
| `core/pdf_nativo.py` | ME-00e, ME-04b, ME-05a, ME-06, ME-16 |
| `core/diagrama.py`, `core/pagina.py` | ME-00e, ME-05a, ME-15, ME-16 |
| `core/editor/xadrez.py`, `core/editor/pgn_io.py` | ME-03, ME-03b, ME-06, ME-09 |
| `core/editor/importar_ir.py`, `ui/editor/` | ME-08a |
| `core/editorial_*`, `ui/exportacao.py` | ME-04c, ME-08b |
| `core/notacao.py` | ME-03, ME-03b, ME-11a |
| `scripts/`, `benchmarks/` | ME-00a, ME-00c, ME-01, ME-02a, ME-02b, ME-02c |
| `core/coleta.py`, `config/paths.py`, `tests/conftest.py` | ME-02a, ME-02c, ME-12 |
| `custom_model.pth`, `model_meta.json` (o peso da rede de glifos) | ME-12 |

Por isso: **em paralelo** só a ME-01 e a ME-02a/02b/02c ao lado das fases do núcleo; o resto, em série,
na ordem topológica. Fase que muda a leitura (ME-00b, ME-00e e toda a Onda 4) refaz o "antes" das
seguintes depois do merge.

## Defeitos vivos e onde se consertam

Defeitos que a análise **provou** na saída de hoje (§3 e §11 da spec):

| Defeito | Onde aparece hoje | Fase |
|---|---|---|
| O corretor de prosa troca palavra certa e destrói captura (21 de 21 trocas erradas no Dvoretsky) | leitura de produção | ME-00b (M-61) |
| `predict` devolve `"?"` (um NAG) sem modelo | leitura | ME-00b (M-56) |
| A `SkakNew-Figurine` sai `12.♘f3 f` no lugar de `⩲`, calada | camada | ME-00e (M-54) |
| O árbitro inventa rei (invariante 7) | diagrama do OCR | ME-00e (M-70) |
| `Cf3` vira `f3`, `R` torre × rei, sem aviso | "Validar" e PGN do editor | ME-03b (M-12) |
| Todo diagrama vira "brancas, sem roque, lance 1" | editor, PGN | ME-04a (M-49) |
| A `Linha` joga pelo lado errado depois de uma falha | editor | ME-04a (M-20) |
| PGN com o comentário no nó errado e o NAG perdido | PGN do editor | ME-09 (M-41) |
| "Validar" do livro inteiro na thread do Tk | editor | ME-08a (M-67) |
| Livro em português lido com o léxico inglês | leitura | ME-13 (M-30); a troca do léxico entrou antes, na PD-42 |

## Se a D-1 não vier

O usuário pode nunca anotar nada. Sem a D-1, a série ainda entrega: a régua (ME-00a, ME-00c); os
consertos (ME-00b, ME-00e); o corpus por construção (ME-02a, ME-02b); o núcleo, a árvore e a âncora
(ME-03 a ME-04c); a ligação medida pela camada (ME-05a, ME-05b, L-05); as funções sem a medida de função
(ME-06); os exercícios (ME-06); o editor, a fila e o PGN (ME-08a, ME-08b, ME-09); e a Onda 4 pelo
real ampliado (ME-02c), que o agente transcreve e a L-22 valida sem o usuário. Fica sem: a medida de
função e de árvore contra gabarito (M-28, L-08); o `.json` dos 2 FEN reais; a página descritiva
anotada da M-12; e a conferência do usuário nas transcrições do agente. A D-6 (PGN público) daria a árvore da linha principal sem a D-1.

## Como uma fase fecha

Vale, inteira, a seção "Como uma fase fecha" do
[ROADMAP_REVISAO_GERAL_2.md](ROADMAP_REVISAO_GERAL_2.md) (itens 1 a 10: teste que falha primeiro;
a menor mudança; gate; medida antes da primeira edição e no commit com os PDFs do manifesto; portão
da rodada contra duas rodadas; o que fazer se piora; worktree com os três pesos copiados; o diff do
usuário em `core/livro.py` montado à mão no índice; a suíte do AbbyChessCraft contra a fase). O que
esta série muda ou acrescenta:

1. **Limiar antes da medida.** O registro da fase escreve o limiar (`L-nn` da spec, com o valor da
   base quando ele depende dela) e a métrica primária **antes** de rodar o "depois": é o **primeiro
   commit** do worktree da fase, antes de qualquer edição de código, e leva a suíte da base
   (`Suíte: N passed (base)`); o hash dele entra no commit de fecho (um commit não contém o próprio
   hash). Que ele é ancestral do `commit` gravado no JSON do "depois" (M-25) se confere [local], fora
   da M-47, porque a exportação limpa não tem `.git`. Limiar escrito depois do resultado invalida a
   fase.
2. **Fase sem mudança de texto prova identidade, com o fecho do tamanho dela.** Se o
   `git diff --name-only` da fase não toca nenhum "arquivo da leitura" (o mesmo conjunto que a M-69
   hasheia), a L-02 vale por construção e o registro só lista os arquivos do diff. Senão: ME-03,
   ME-03b, ME-04a, ME-04b, ME-04c, ME-05a, ME-05b e ME-06 não mudam o texto lido de nenhuma página nem de
   nenhum bloco do IR: L-02 sobre as predições da rodada (`--gravar-predicoes`) e do A/B nas quatro
   páginas do corpus. O Dvoretsky inteiro pela camada (o fecho pesado) só nas fases que tocam a
   leitura da camada ou o adapter — ME-04b, ME-04c, ME-05a, ME-05b, ME-06; nas outras, as quatro páginas e os
   testes bastam.
3. **Fase que muda saída sem mudar leitura** escreve, antes, **o que o usuário vê**, e prova que o
   resto é idêntico (L-02): a ME-03b (o "Validar" do editor acusa o que antes deixava passar), a
   ME-04a (o FEN e o PGN do diagrama no editor), a ME-08a (a classe dos parágrafos de notação no EPUB
   do editor), a ME-08b (as entradas novas da fila e do relatório), a ME-09 (o PGN).
4. **Fase que muda leitura** fecha numa das saídas abaixo, escrita no registro. **Conserto** (ME-00b,
   ME-00e) entra por teste, controle negativo, L-01 e L-02 fora do que ela toca, sem L-03.
   **Conserto** também é a ME-15 (M-37), a M-79 da ME-11a e a M-62, a M-77 e a M-85 da ME-14. **Melhoria**
   (ME-10, ME-11a pela M-52, ME-11b, ME-12, ME-13, ME-14 pela M-31 e a M-32, ME-16) entra por L-01 no corpus de 4 páginas (a linha de melhoria: o
   total não sobe; o peso novo também no `dev` do real ampliado) e L-03 na métrica primária da
   §6.5 da spec; sem L-03, é recusada (inclui "sem efeito mensurável" e "a régua não decide", quando
   a ME-02c não passa a L-22).
5. **Teste pulado não fecha requisito.** Verificação [local] é medida: o JSON vai ao registro com o
   SHA-256 do livro e as versões (M-25).
6. **O núcleo é puro** (M-29).
7. **O AbbyChessCraft.** Ele usa (conferido na rodada 8 nos testes de contrato e no código dele):
   `Paragrafo`, `Figura`, `PaginaExtraida` (monta por posição só os três primeiros campos de
   `Figura`); `pdf_nativo.extrair`, `_juntar_entre_paginas`, `lados_pelos_lances`, `trocar_lado`,
   `amostrar` e os mapas de fonte; `core.diagrama` (`ler`, `ler_rotulos`, `ler_titulo`,
   `confiavel`); `notacao.e_token_de_notacao`, `normalizar_saida`, `FIGURINAS`;
   `_predictor.predict`/`predict_topk`; `OCRService`; `BoxService.sort_boxes_reading_order`; e o
   `BoxEntry`, que **ninguém toca** (ele recusa página com `BoxEntry` de outro tamanho). A ME-00a
   tira a contagem de base da suíte dele. Toda fase que muda algum desses — ME-00b, ME-00c (mapas de
   fonte), ME-00e, ME-03b,
   ME-03 (move `FIGURINAS`), ME-04a, ME-04b, ME-04c, ME-05a, ME-05b, ME-06, ME-11a, ME-12 (peso novo), ME-15,
   ME-16 — roda a suíte dele contra o
   worktree antes do merge (item 10 da revisão geral 2), com a contagem antes e depois no registro,
   e o campo novo entra por último e com padrão. **A base dele é o conjunto de testes que já falham**
   (a de 2026-11-20 tinha 6 falhas, `ROADMAP_REVISAO_GERAL_2.md:576-580`): a ME-00a grava os nodeids
   que falham, o commit dele e o `core.__file__`, rodando contra a exportação limpa do `HEAD` (cwd
   em `C:\Python-Chess2\AbbyChessCraft`, `$env:PYTHONPATH` apontando a exportação, o `.venv` dele,
   `pytest -q -n 4 -p no:cacheprovider`); **"verde" passa a ser "o mesmo conjunto de falhas"**.
   **A suíte dele não passa por todo caminho** (o `addopts` dele tira o `livro_real`,
   `pyproject.toml:39`; a caracterização roda com `ocr=None` e a rede falsa): cada fase lista os testes
   dele que de fato passam pelo nome tocado; a ME-15 e a ME-16 rodam também `ABBY_PORTAO=1 pytest -m
   livro_real` (o `test_diagramas.py:298-313` é o único que passa por `diagrama.ler`/`confiavel` numa
   página real); a ME-12 e a ME-14 registram "a suíte dele não passa por este caminho; o programa dele
   muda quando o peso for promovido", e o usuário é avisado. **Mudança de leitura de propósito** que
   altera o golden dele segue a **D-7** (propaga com as falhas declaradas, ou só no PyBoxEditor por
   parâmetro). **Suíte dele vermelha** (falha nova não declarada): a fase não faz merge e não
   grava nada no outro repositório; o registro escreve a diferença (qual golden, qual nome) e o
   usuário decide lá. Golden dele nunca se regrava daqui. O motor **não** entra em `livro.extrair`,
   `pdf_nativo.extrair` nem `passadas_de_livro`.
8. **Os livros.** Os PDFs ficam fora do git; os caminhos saem do manifesto
   (`config.paths.manifesto_do_corpus()` para o corpus real; o manifesto versionado do por
   construção, M-26), e medida de livro inteiro registra o nome do arquivo e o SHA-256 dele.
9. **A spec acompanha.** Fase que muda um requisito, um limiar ou um nome atualiza a spec no mesmo
   commit, e `tests/test_spec_motor_de_estrutura.py` continua verde.
10. **Arquivo fora do git.** Prova que depende de arquivo que não está no git (as páginas de `Box/`,
    as fontes soltas de `fonts/`, o `model_meta_2026-11-09_recusado.json`) é [local], com o SHA no
    registro, e esses arquivos **nunca** entram num `git add`.
11. **A base muda no meio.** Se o usuário commita em `core/livro.py` ou troca o peso durante uma
    fase, o "antes" se refaz sobre a base nova depois do `rebase`, e o depósito da M-69 se invalida
    (molde do item 5 da revisão geral 2).

## Desfazer uma fase

Vale a seção "Desfazer uma fase" da revisão geral 2 (`git revert` do commit da fase, suíte, e a
rodada de volta à base), com três casos desta série:

- **ME-08b e ME-10 gravam no diário do usuário** (eventos com `metadata.estrutura_dispensadas`;
  eventos do autor `motor`). O código revertido os ignora, e as decisões somem calado da exportação.
  Antes de reverter: avisar o usuário e copiar o diário; reverter a ME-10 antes da ME-08b.
- **ME-04b e ME-04c gravam chaves novas no IR** (`style.chess_role`, `metadata.estrutura`,
  `style.junctions`). Documentos salvos com elas têm de abrir no código revertido: é pronto da ME-04c,
  com teste (o leitor velho ignora `style` e `metadata` desconhecidos; a perda é aceitável porque a
  estrutura é derivada, invariante 24). A chave `motor_de_estrutura` no `settings.json` é inofensiva.
- **ME-03** (a função única): quase tudo depende dela; depois que a ME-03b fechar, conserta-se para a
  frente, não se reverte.

## Riscos

| Risco | Prob. | Impacto | Mitigação |
|---|---|---|---|
| A L-22 ou a L-23 não passam no real ampliado (o agente não lê com a precisão pedida, ou sobram menos de 4 livros fora do treino), e as melhorias não decidem; o custo das transcrições (duas sessões por página, a releitura dos glifos, a adjudicação e as anotadoras: da ordem de 200 sessões de agente) | média | alto | o piloto de 2 páginas mede a precisão e o custo antes da validação cheia (ME-02c); a 5c fecha "sem poder" sem gastar α; os consertos não dependem disso |
| Suíte do AbbyChessCraft vermelha | média | alto (13 fases a tocam; a ME-04a está no caminho crítico) | contagem de base na ME-00a; regra de parada (abaixo); nada se grava lá |
| O usuário commita em `livro.py` ou troca o peso no meio | alta | médio | item 11 do "Como uma fase fecha" |
| A D-1 nunca vem | alta | médio | "Se a D-1 não vier" |
| O diff do `dazzling-fermat` em `importar_ir.py` | média | baixo | conferido no começo da ME-08a |
| O custo da ME-02a e da ME-02b | alta | médio | M-69 (depósito, paralelo, fumaça, amostra) |
| L-02 só vale numa máquina (o Tesseract da CI é outro) | certa | baixo | as versões gravadas (M-25); identidade só na máquina de medida |

**Regra de parada.** Duas fases seguidas paradas pelo mesmo motivo (o AbbyChessCraft vermelho, a régua
que não decide, a mesma decisão do usuário) param a série; o motivo vai ao usuário, e as fases
afetadas viram `transferida: PD-nn`.

---

## Onda 0 — A régua mínima e os consertos

### ME-00a. A régua de identidade e de "sem piora"

**Requisitos:** M-01, M-25, M-47, M-78.

**Entrega:** `scripts/rodada_do_corpus.py` e `scripts/ab_ocr_livro.py` com `--com-lexico` (léxico
congelado), `--camada {nunca,auto}`, `--gravar-predicoes` (com as versões, M-25) e `--livro` (M-78),
cada script com `construir_parser()`; `config.paths.pasta_das_rodadas()`; a L-01 em contagem em
`core/rodada.py` (`pioras_em_contagem`), com `--comparar-com` (`action="append"`) para as duas bases,
`--linha {conserto,melhoria}` e `--paginas`; `config.paths.repositorio_do_abbychesscraft()`, que lê
`PYBOXEDITOR_ABBY_DIR` (o caminho do outro app deixa de estar escrito à mão); `tests/test_spec_motor_de_estrutura.py` (M-47), cujo commit escreve a linha `em andamento` da ME-00a no
registro. O registro escreve: duas
execuções no `HEAD` com `--gravar-predicoes` (determinismo, L-02), com e sem léxico; se a
`2026-11-25-1815` reproduz as contagens (informativo); a M-78 no Dvoretsky, duas vezes, para a
identidade dele; o conjunto de falhas da suíte do AbbyChessCraft; a **recontagem da L-18 (b)**: os
erros **de notação** que a fila de hoje deixa passar, e quantos deles o motor pode alcançar (o teto).
**A base de texto da série é o
`HEAD` desta fase** (47 erros de caractere, medidos na rodada 13).

**Pronto quando:** os testes de M-01, M-25, M-47 e M-78 passam; as duas execuções no `HEAD` saem iguais; o
registro tem as versões e a contagem do AbbyChessCraft.

### ME-00b. Os consertos da leitura: o corretor de prosa e o `"?"`

**Requisitos:** M-56, M-61.

O corretor (A-6) faz 21 trocas erradas em 132.679 palavras certas do Dvoretsky, inclusive capturas
destruídas, e roda depois da fusão: viria antes de qualquer variante de prosa de qualquer jeito. No
corpus real, a parte lexical dele faz zero trocas, e o ganho está nas normalizações (rodada 13).

**Entrega:** o `lex` por palavra-chave **até `_ler_linha`** (a chamada de `livro.py:4039`, a única com
a busca aproximada ligada, está lá), e o `fuzzy=` passa a exigir `lex`; o controle negativo em
`scripts/medidas/controle_do_corretor.py`, com a lista dos PDFs da PD-20 (nome e SHA) no registro.

**Pronto quando:** os testes passam; zero trocas da parte lexical no controle negativo (os PDFs da
PD-20, só as páginas que a camada aceita); L-01 nas duas configurações da rodada; suíte do
AbbyChessCraft (M-56 toca `_predictor`). **Saídas:** entra (conserto); se a parte lexical não passa,
**ela** sai (as normalizações ficam: tirar o corretor inteiro custa +2 erros na Nunn p237, medido na
rodada 13), e o registro dá os números das opções.

### ME-00c. A régua de estrutura, de símbolo e de diagrama

**Requisitos:** M-02, M-05, M-06, M-08, M-27, M-53, M-84.

**Entrega:** na rodada, a fração da cadeia em caracteres (M-02), o NAG-F1 sem dobra (M-05), o FEN
casado por IoU com `--diagramas {recorte,render}` (M-06; corrige o metadado do `corpus_v2.json`), a
contagem de glifos sem tradução (M-53); `scripts/medidas/tokens_da_regua.py` (M-27), congelado antes
de medir a base, e `scripts/medidas/medir_estrutura.py` (M-08) sobre o **leitor e o editor de hoje**
(`notacao.analisar` sobre o texto, com o adaptador texto → `BoxEntry` do instrumento para a camada;
a base pelo **replay estrito** do instrumento, com o `segmentos` só para delimitar, spec §5). O
registro escreve a contagem da M-53 e prova os instrumentos num livro; **a base de estrutura sai no
fecho da ME-00e**, que muda justamente a camada do Dvoretsky (M-54) e os FEN do OCR (M-70).

**Pronto quando:** os testes de M-02, M-05, M-06, M-08, M-27, M-53 e M-84 passam (`VariantesDeLeitura` com o
padrão de hoje: a rodada sai idêntica); os instrumentos provados
num livro, com o SHA-256 dele. O `.json` dos 2 FEN reais fica **pendente de D-1**.

### ME-00e. Os consertos da camada e do árbitro

**Requisitos:** M-54, M-70.

**Pronto quando:** os testes passam (a SkakNew provada pela fixture `fonts/SkakNew.pdf`: nenhum PDF da
base a usa); o Dvoretsky e o corpus saem idênticos fora dos diagramas tocados pela M-70 (L-02, pela
M-78); zero violações da conta de promoção no Dvoretsky; L-01; suíte do AbbyChessCraft (mapas de
fonte, `core.diagrama`). **No fecho, a base de estrutura da série**: os estratos e os baldes,
cobertura, legalidade, os controles (A) e (B) da spec §5 e ligação em Dvoretsky (camada), Yusupov CE1 e Nunn (OCR), com a
divisão recomeça / começa acima / continua das figuras do Dvoretsky e o conjunto de lados versionado
(M-24) recontado; preenche os valores de L-04 e L-05. **Saídas:** entra (conserto).

---

## Os gabaritos (em paralelo com a Onda 1)

### ME-01. O gabarito de estrutura

**Requisitos:** M-07, M-74, M-75.

**Entrega:**
- O formato (`benchmarks/estrutura/<livro>-p<NNN>.json`): `paragrafos` (função, profundidade,
  partida, prefixo do texto e hash), `diagramas` (caixa, FEN, lado, orientação, lance de ancoragem
  ou `null`), `partidas` (PGN com variantes), `exercicios` (número, página da solução),
  `"conferido": true|false`.
- `scripts/validar_gabarito_estrutura.py`: FEN legal (`chess.Board.is_valid()`), PGN que reabre,
  funções do vocabulário, âncora que existe na referência de texto.
- Rascunho gerado pelo programa para as 4 páginas do corpus, `"conferido": false`. O instrumento
  **não conta** página não conferida.
- Quando o usuário conferir (D-1): mais 10 a 15 páginas com diagrama, de pelo menos 4 livros, 2
  idiomas e 3 famílias de fonte de peça; com a D-6, a linha principal das partidas com PGN público.

- O gabarito do agente (M-74): 20 **exemplos** da camada do Dvoretsky, sorteados por semente entre
  capítulos, anotados pelo manual da spec §4.6c e pelo protocolo da M-75 (duas anotações cegas e
  independentes, κ ≥ 0,8, divergências ao usuário), no formato sem texto de livro (prefixo, SHA,
  caixa: não espera a D-2), com `"conferido_por": "agente"`, contados à parte, **congelados por SHA
  antes da ME-03**. Os 10 trancados são anotados por uma **sessão anotadora** distinta da que
  implementa, num worktree sem commit; no repositório fica só `trancadas.json` (os SHA e a lista de
  páginas com sal, o sal com o usuário). O usuário confere ≥ 4 exemplos.

**Pronto quando:** o validador e o teste dele passam nas 4 e nas 20 do agente; o registro diz quantas
o usuário conferiu. Com zero conferidas pelo usuário, a fase fecha com "gabarito do usuário
**pendente de D-1**" no registro, e as fases seguintes medem função e árvore no gabarito do agente,
à parte.

### ME-02a. O corpus por construção e a validade dele

**Requisitos:** M-03, M-04, M-09, M-26, M-69.

**Entrega:** os níveis N0–N4 pela tabela fechada da M-03 (com binarização: o corpus real é 1 bit),
calibrados nas 13 páginas rotuladas de `Box/`; depois a **fumaça do L-10** (15 páginas, M-69): o par
recusado contra o de produção, e o controle A/A — se não saem como devem nem em pequeno, a fase fecha
cedo "o por construção não decide". Depois
`scripts/medidas/medir_simbolos.py` e `scripts/medidas/medir_por_construcao.py`: as páginas do
Dvoretsky (e de qualquer PDF aceito inteiro pela camada e com fonte de figurina no mapa) rasterizadas
a 300 dpi, degradadas em níveis fixos com semente (incluindo trama e "nativo 150"), lidas pelo OCR de
produção, e comparadas à verdade da camada (spans crus por linha, antes das passadas): CER, NAG-F1,
recall e precisão por classe, estratificados por "fonte vista no treino". Saída em
`benchmarks/por_construcao/` (números, sem imagem nem texto do livro); o manifesto versionado ali.

**Pronto quando:** os testes de M-03, M-09, M-26 e M-69 passam; a auditoria de 20 páginas passa o
L-11; o conjunto (N ≥ 150, os cinco níveis N0–N4, `dev`/`teste` por capítulo, semente) está fixado, com o
contador `consultas_ao_teste` zerado e m = 6 consultas declarado (L-03 1b), com o selo em
`pasta_das_rodadas()/selado/` e os capítulos do `teste` com sal; as três medidas da M-09
(reconhecimento, ordem, fim a fim) separadas;
o **pareto por causa** dos erros do corpus real e do `dev` no registro (é ele que ordena as variantes
da Onda 4); L-09 e L-10
medidos — se não passam, a fase fecha "o por construção não decide" (desde a v2.1, a régua do ganho
passa ao real ampliado da ME-02c; na v2.0, as melhorias da Onda 4 fechariam "recusada: a régua não
decide"); o tempo de parede de cada braço no registro; a tabela da rede atual
(`6b613d…`) por nível e por "fonte vista no treino".

### ME-02b. O renderizado, os diagramas por construção e o portão por classe

**Requisitos:** M-34, M-51, M-60.

**Pronto quando:** os testes passam; o n mínimo por classe do L-07, calculado com α/K e o erro de base
de cada classe, no registro; cada par (fonte, classe) do renderizado classificado `vista`,
`nao_vista` ou `desconhecida` por medida (M-51), e só os `nao_vista` usados; o gabarito renderizado
com L-13 conferido classe a classe, e a lista do L-07 dizendo a régua de cada classe; os diagramas
por construção por **estrato de peças** (≤ 8, 9–16, 17–24, 25–32), com as cotas da M-60 e os
estratos altos tirados do replay do Kasparov, com o FEN exato da produção por estrato no registro e
a L-20 conferida; o portão por classe recusa o par
sintético, e o par de 11-09 continua recusado.

### ME-02c. O real ampliado

**Requisitos:** M-86, M-87.

A régua do ganho desde a v2.1 (spec §7, L-03), no lugar do corpus por construção, que não passou a
validade na ME-02a. Páginas digitalizadas dos livros do usuário, fora do treino (L-23 (a)),
transcritas por duas sessões de agente cegas ao OCR — uma delas sem contexto de partida — e validadas
em páginas de verdade conhecida (L-22); o usuário não transcreve nada. A D-1 é "usa se houver": a
conferência do usuário entra na L-22 se vier, e a fase não a espera.

**Ordem:** (1) o **piloto** do protocolo (2 páginas de verdade conhecida), com o custo por página —
tempo e sessões — no registro; (2) a **validação** cheia da L-22: 10 páginas do Dvoretsky em N0, N1
e N4_150 (v2.3), até 6 rotuladas promovidas como estão e a 150 dpi em 1 bit, os pares de confusão e o viés
do par de 11-09; (3) a **recusa** ligada antes do sorteio: as obras do manifesto (todos os SHA)
inteiras em `proveniencia_recusada.json` e o `promover` recusando-as; depois, a régua da
**elegibilidade** conferida nos dois controles, ≥ 10 páginas examinadas por livro, o **miolo** de cada
livro e o **sorteio** (L-23 (a)): 6 páginas por família tipográfica, o `dev` por semente e o `teste`
pelo HMAC do sal, a ≥ 20 páginas do `dev`; (4) as **transcrições** e a adjudicação do `dev`, por
sessões novas; (5) a leitura de produção do `dev` (`--rodada dev`), a regra por família da L-22
contra as taxas do `dev` e o **tamanho** (L-23 (b)), com os lotes se preciso; (6) as 5 aberturas de
lição do *Chess Evolution 1* do estrato "trama" da M-62 (p9, 19, 29, 37 e 57), transcritas pelo mesmo
protocolo, fora do real ampliado (o livro está no treino); (7) o `teste` transcrito pelas sessões
anotadoras e trancado, sem ser lido por nenhum braço.

**Pronto quando:** os testes da M-86 e da M-87 passam; L-22 e L-23 no registro, com a discordância
bruta e a adjudicada, as marcas por família e o viés do par de 11-09; o manifesto
`pyboxeditor.real-ampliado/v1` com as obras (nome, todos os SHA-256, idioma, família tipográfica,
página de símbolos), o miolo, o `dev` (as páginas e o SHA de cada referência) e o `teste` só pela
contagem e pelo HMAC da lista — no git não entra página nenhuma do `teste`; as obras recusadas
inteiras pela M-26 e pelo `promover`; o **pareto por causa** e os tetos da triagem 5c recontados no
`dev` (é ele que ordena as variantes da Onda 4, no lugar do da ME-02a; o da ME-12 em lances inexatos);
a contagem de erros por domínio no `dev`, a projeção do `teste` e o efeito mínimo detectável de cada
fase que decide; o par de 11-09 medido no `dev` (descritivo, L-03 item 2, com a PD pré-registrada); o
contador `consultas_ao_teste` da série em 0 no manifesto, o do `conjunto.json` congelado, m = 6
mantido e o selo em `pasta_das_rodadas()/selado/`; o termo **Real ampliado** e a exceção à invariante
13 no `CONTEXT.md`.
**Saídas:** fechada; **parada** se a L-22 não passa no piloto ou na validação (o agente não lê com a
precisão que a régua pede), se a régua da L-23 (a) não separa os controles, ou se sobram menos de 4
livros fora do treino ou de 2 famílias tipográficas — a decisão vai ao usuário, e as melhorias
esperam.

---

## Onda 1 — O núcleo puro

### ME-03. A função única

**Requisitos:** M-29, M-46, M-63.

**Entrega:**
- `tests/test_estrutura_paridade.py` **primeiro**: `core.editor.xadrez` (`tokens`, `Linha`,
  `segmentos`, `posicao_apos`, `validar`, `custo_da_troca`, `melhor_lance_legal`, `marcar_nags`,
  `sugerir_jogadores_e_aberturas`) sobre os casos dos testes atuais e sobre o Kasparov (EPUB) inteiro,
  gravados como tabela esperada.
- Só as **primitivas de texto** vão ao núcleo (spec §4.2, primeiro tempo); `segmentos`,
  `posicao_apos`, `validar` e `sugerir` ficam no editor sobre elas, e a regra do número que retrocede
  fica no `notacao` até a ME-04a.
- `core/estrutura/` (`itens` com a `Ancora`, `tokens`, `replay`, `cabecalho`) e
  `core/editor/estrutura_do_livro.py`;
  o editor e `core/notacao.py` passam a chamar o núcleo, com os nomes de hoje reexportados (`Linha` =
  `LinhaDeJogo`); `core.estrutura` no `packages` do wheel.

**Os passos**, cada um um commit com a suíte verde (~6 commits): (1) a paridade, só acrescentando
arquivos (`gravar_paridade.py` e a `paridade.jsonl`, no `HEAD` de antes); (2) `tokens.py`, junto com
`core.estrutura` no `packages` e na conferência do wheel (M-63) — o `xadrez` e o `notacao` reexportam,
e o `pgn_io` e a `paleta` passam a usar `codigo_nag` (o nome `codigo_do_simbolo` já é público na
paleta); (3) `cabecalho.py`; (4) `replay.py`, com
`Linha = LinhaDeJogo` e o `desempate_por_prefixo` obrigatório; (5) `itens.py` e `estrutura_do_livro.py`,
com o `test_estrutura_pura`; (6) o fecho.

**Pronto quando:** os testes de M-29 e M-63 passam (o wheel instalado importa `core.estrutura`);
paridade verde — a tabela grava o comportamento de hoje, **com** os defeitos que a ME-03b e a ME-04a
vão corrigir; L-02 no A/B, na rodada e no EPUB do editor salvo sem edição; "Validar" dá os mesmos
problemas de antes no Kasparov.

### ME-03b. Os tokens corrigidos

**Requisitos:** M-10, M-11, M-12, M-50, M-80.

**Antes:** o registro escreve o que o usuário vê, com a contagem de antes: no editor, o "Validar", o
"Marcar lances", a conversão letras ↔ figurinas, o PGN e a paleta passam a ler `Cf3` e `Dxd4` num livro
em português, `+–`, `Rxe4+-`, `(D)` e a algébrica longa; na janela principal, o PGN e o "Validar
notação" (pela expansão de ligadura no `analisar`), com a contagem de lances do `analisar` nas quatro
páginas antes e depois. O texto lido **não** muda (o `č\t` foi para a ME-11a, M-79).

**Entrega:** os 25 desvios da lista fechada (spec §4.2), cada um marcando a sua linha na
`paridade.jsonl` como `desvio: M-nn`, com o teste que o prova; a régua dos tokens (M-80), medida antes
da primeira edição; ~8 a 9 commits (o `formas.json`; a M-10; a M-11; a M-12 em quatro partes — peça
bruta e mapas, notação longa e número das negras, promoção e `e.p.`, e a descritiva por último, à
espera da D-1; a M-50); `tests/dados/estrutura/formas.json`
(as formas reais da Nunn p237 e da Aagaard p30, e a lista de grafias).

**Pronto quando:** os testes passam; a tabela de paridade só difere nas linhas marcadas; a M-80 nas
quatro regras e na tokenização, nenhuma página abaixo da base; L-02 no texto das páginas; no Kasparov, o "Validar" muda só pelas linhas marcadas (diff no registro); L-12
**por token** (a parte da ME-03b: ≥ 95% dos tokens descritivos anotados e ≤ 1% de marcador de
descritiva nos três algébricos; a página descritiva anotada, **pendente de D-1**); o resíduo `{R, B}` sai
`idioma_indeciso` com o `MAPA_EN`; suíte do
AbbyChessCraft (`normalizar_saida`, `FIGURINAS`).

### ME-04a. O replay

**Requisitos:** M-13, M-20, M-21, M-49, M-66, M-73, M-82.

**Antes:** o registro escreve o que o usuário vê: no editor, o diagrama passa a ter o lado, o roque e
o número de lance do livro, e a linha deixa de jogar pelo lado errado depois de uma falha.

**Entrega:** `core/estrutura/modelo.py` e o replay (`LinhaDeJogo` com o número conferido,
`posicao_de_partida`, a regra do número que retrocede em dicionário, que sai de `core/notacao.py`
aqui, com a tabela de paridade dela); o segundo tempo da função única — `segmentos`,
`posicao_apos`, `validar` e `sugerir` viram o adaptador do editor sobre o núcleo; o relatório de estrutura
(M-73) — **a primeira vez que o usuário vê a estrutura reconhecida** num livro real (PGN com
variantes e a árvore de cada partida do Dvoretsky e do Yusupov CE1), e o que ele apontar de errado
vira caso de teste. A invariante 21 no `CONTEXT.md`.

**Pronto quando:** os testes passam, com cada desvio de paridade marcado; L-16 do replay no Dvoretsky
e no Yusupov (tempo, memória, taxa de falha e empates no registro); `medir_estrutura.py` mostra L-04
— **o rendimento** não cai e o **falso jogado** não sobe nos três livros, com os controles (A) e (B), e
a fração `nao_ancorado` ÷ A abaixo do teto escrito com a base; o Dvoretsky é **censo**, e decide por
comparação exata —; a parte da partida da L-12 (nenhuma `lance_ilegal` no Xadrez Básico, ≤ 1% de
`descritiva` nos três algébricos, **pendente de D-1**); o título com lance ancorado no tronco (o teste
da Najdorf);
**a árvore conferida**: a árvore exata e a distância em lances nos 10 exemplos **não trancados** da
M-74, a ligação do instrumento (M-08) aplicada à árvore do motor sem nenhuma figura que a base dá
`confere` virar `difere` (no Dvoretsky o FEN e o texto são exatos: os diagramas são pontos de
controle), e o falso jogado nas 4 páginas; o relatório da M-73 com a amostra julgada e o intervalo; o
p95 da M-82 no editor; L-02 no texto; suíte do AbbyChessCraft.

### ME-04b. A âncora

**Requisitos:** M-19, M-44.

**Pronto quando:** os testes passam (junção, intervalo, contexto local, determinismo entre
processos); L-02 no texto, e o IR em `desligado` difere do `HEAD` só na `style.junctions`; o p95 da
M-82; suíte do AbbyChessCraft (`_juntar_entre_paginas` é do contrato dele: o texto `fim + " " +
começo` e o `seguinte.blocos[0] is primeiro` não mudam).

### ME-04c. O motor na fachada, em modo `marcar`

**Requisitos:** M-18, M-39, M-65, M-81.

**Entrega:** `estruturar(itens, idioma, modo, cancelar, progresso)`, `da_pagina.py`; a chave
`motor_de_estrutura`; a fachada editorial chama `estruturar` sobre a lista inteira quando o modo não é
`desligado` e grava `metadata.estrutura` (com `versao`), a projeção `style.chess_role` e
`style.junctions`. Invariantes 22 e 24 e os termos "Estrutura do livro" e "Marca de estrutura" no
`CONTEXT.md`.

**Pronto quando:** os testes passam; L-02 (texto) no corpus e no Dvoretsky, e o IR difere só nas
chaves da M-18, pelo diff estrutural; `estrutura_do_documento` medida no L-16; o p95 da M-82; um documento salvo com as chaves novas abre no código de antes (teste, para o
desfazer); L-16 com o motor inteiro; suíte do AbbyChessCraft.

---

## Ondas 2 e 3 — Os sinais de xadrez (ME-05a, ME-05b, ME-06) e a entrega (ME-09, ME-08a, ME-08b)

### ME-05a. A leitura candidata do diagrama

**Requisitos:** M-57.

Muda o contrato da `Figura` (o leitor, o adapter, o IR e a suíte do AbbyChessCraft), por isso sozinha.

**Pronto quando:** os testes passam; a cobertura das top-2 nas casas erradas dos 346 da F8.4 no
registro (se na máquina); a candidata vai e volta pelo IR; L-02 no texto e nos FEN aceitos (a
candidata só se acrescenta); `None` em `desligado`; o p95 da M-82; suíte do AbbyChessCraft.

### ME-05b. Diagrama ↔ lance, orientação e lado pelo replay

**Requisitos:** M-22, M-23, M-24, M-58.

**Antes:** a contagem, no Yusupov, dos diagramas barrados pelo porteiro que cumprem a condição da
M-58; com ≤ 1, a M-58 fecha `transferida` sem implementar.

**Entrega:** `core/estrutura/ligacao.py`; `benchmarks/estrutura/lados_yusupov.json` (os 6 diagramas:
página e figura); o termo "Ligação de diagrama" no `CONTEXT.md`.

**Pronto quando:** os testes passam; L-05 no Dvoretsky, com o oráculo e o piso (`confere` ≥ 95% do conjunto recontado na ME-00e); a paridade de lado com o
conjunto versionado; o motor não escreve na `Figura` (teste); L-16 com a ligação ligada; o p95 da M-82;
os 1.273 girados com zero sugestões falsas (com o teto 3/N); a amostra de 20 `difere` do Yusupov
classificada (com "erro do livro"); a injeção ♗↔♘ sem confirmação falsa (M-58); L-02 no texto.

### ME-06. Funções pela tipografia da camada, cabeçalho de partida e exercícios

**Requisitos:** M-14, M-15, M-16, M-17, M-45.

**Ordem:** a M-14 é o primeiro commit (o contrato do `Paragrafo` e o `style["typography"]`); os
limiares da M-15 se calibram nos 10 exemplos não trancados da M-74 e se congelam por SHA antes de
abrir os trancados.

**Pronto quando:** os testes passam; o p95 da M-82; a amostra da M-73, com as âncoras congeladas na
ME-04a, julgada às cegas — "não piora" (os discordantes com Wilson); a L-19 nos 10 exemplos
trancados da M-74 (o macro-F1 > −0,05 contra o da ME-04a); no Yusupov CE1, precisão e recall
dos pares exercício ↔ solução sobre a população toda, com o intervalo; L-02; nenhum campo de cabeçalho
sem âncora no Dvoretsky inteiro; suíte do AbbyChessCraft (M-14). Invariante 23 (a parte da âncora) no
`CONTEXT.md`.

### ME-09. O PGN do livro inteiro

**Requisitos:** M-41.

**Antes:** o registro escreve o que o usuário vê: o item de menu novo "Exportar PGN do livro…"; o PGN
com o `[FEN]` certo, uma partida por exercício, as sete tags, o comentário de variante no lugar dela,
o NAG antes do primeiro lance preservado, e a partida parcial avisada no próprio PGN. Ela reescreve o
`_Escritor._lances` do `pgn_io` e já nasce no `j.task` do editor (a ME-09 vem antes da ME-08a).

**Pronto quando:** os testes passam; o PGN do Dvoretsky e do Yusupov reabre em `chess.pgn` com a
mesma árvore, e a árvore do PGN relido confere com os exemplos da M-07 e da M-74; no Dvoretsky, os
lances da camada presentes no PGN ÷ A no registro; nenhum cabeçalho de OCR sem confirmação (antes da fila da ME-08b, o nome do OCR só vai
como comentário); o PGN de hoje (`core/pgn.py`) segue igual. Invariante 23 (a parte do PGN) no
`CONTEXT.md`.

### ME-08a. O editor recebe a estrutura

**Requisitos:** M-40, M-64, M-67.

**Antes:** o registro escreve o que muda — a classe dos parágrafos de notação no EPUB do editor e o
campo `Origem.leitura` (`camada` ou `ocr`) que o `importar_ir` passa a preencher para a M-41 — e
nada mais. **Trabalho do usuário:** o worktree `dazzling-fermat` tinha, em 2026-12-04, 22 linhas sem
commit em `core/editor/importar_ir.py`, o arquivo da M-40; a fase confere `git worktree list` e o
diff dele antes de começar, e se ainda houver, pergunta ao usuário (molde do item 9 da revisão geral
2).

**Pronto quando:** os testes passam; o p95 da M-67 medido; `test_aceitacao_formatos.py` verde; HTML,
TXT e PDF pesquisável idênticos (L-02); o diff do EPUB do editor contém só a mudança anunciada (a
classe dos parágrafos de notação e as classes `solucao`, `enunciado`, `regra` pela `Bloco.classe`,
sem estilo novo); a introdução e o índice do Dvoretsky dão zero problemas e zero partidas.

### ME-08b. A fila, o relatório e o "Exportar → Livro"

**Requisitos:** M-42, M-43, M-48, M-71, M-83.

**Antes:** o registro escreve as entradas novas da fila e do relatório. A UI da fila é a maior parte
da fase (a coluna de código, "Dispensar" com tecla conferida no X11, os dois tabuleiros do
`diagrama_difere`; ~250 a 400 linhas).

**Pronto quando:** os testes passam; EPUB e DOCX do "Exportar → Livro" idênticos em `propor`; os
itens de hoje com a ordem relativa de antes (τ = 1); a posição do primeiro erro real e a precisão@20
sem piora; os códigos do motor fora do gate de release; o **L-18** medido por caminho e por código
(M-83, julgamento cego da M-75), com o (b) relativo ao teto recontado na ME-00a (descritivo se o teto
fica abaixo de 3). **No fecho, a D-4 vai ao usuário** com o L-18 código a código e o
relatório da M-73: os códigos que passam podem sair ligados em `propor`; os que não passam ficam só no
relatório.

---

## Onda 4 — Os consertos e as melhorias dos motores existentes (em série)

Ordem pelo valor para o leitor. As fases de **conserto** (ME-15; a M-79 da ME-11a; a M-62, a M-77 e a
M-85 da ME-14) entram por teste, controle negativo, L-01 e L-02 fora do que tocam; as de **melhoria**,
por L-01 no corpus de 4 páginas e L-03 na métrica primária, no `teste` do real ampliado (ME-02c), com
α/m (m = 6) e a triagem 5c; "sem efeito mensurável"
e "a régua não decide" são recusas. Cada variante existe como campo de `VariantesDeLeitura` (M-84),
com o padrão de hoje até o fecho que a aceita.

### ME-15. O árbitro com legalidade

**Requisitos:** M-37.
**Conserto** (veto, nunca arbitragem nova). **Pronto quando:** zero falso positivo nos 1.273 FEN do
Dvoretsky e nos 346 da F8.4 (se na máquina; senão "346 não medidos"); nenhum certo perdido além dos 8
de hoje; a injeção de 1 casa errada com a detecção por tipo de troca no registro; L-01; suíte do
AbbyChessCraft com `ABBY_PORTAO=1 -m livro_real`, e a D-7 se o golden dele muda.

### ME-16. Homografia e a figura única

**Requisitos:** M-38, M-59.
**Métrica primária:** posição exata entre 4° e 10° na varredura sintética, no `teste` do M-60, com a
não inferioridade de 0° a 3° pela L-19 (Δ > −1 ponto). **Ordem:** M-59 primeiro (`core/figura_do_tabuleiro.py`, com paridade), o giro real dos livros
medido, depois M-38 — só se o p95 do giro real for ≥ 3°; senão a M-38 fecha `transferida` sem
implementar. O Khenkin é descritivo. Suíte do AbbyChessCraft com `-m livro_real`; o lado por
legalidade no `pdf_nativo.extrair` vai à D-7.

### ME-11a. Uma gramática, e o `č\t`

**Requisitos:** M-52, M-79.
**Ordem:** a M-79 primeiro (conserto); o congelamento do domínio da régua (M-52, primeira metade); a
gramática nova convive com a velha (`VariantesDeLeitura.gramatica`), medida pela NAG-F1 no `teste`
do real ampliado; aceita, os outros cinco consumidores de `e_token_de_notacao` trocam, com o diff listado.
**Pronto quando** também: os seis consumidores conferidos e a suíte do AbbyChessCraft (`busca.py:81-85`
dele), com a D-7.

### ME-12. O retreino aumentado da rede de glifos

**Requisitos:** M-76.
**Métrica primária:** os lances inexatos por 100 lances no `teste` do real ampliado (L-03: os tokens
da régua, estratos ancorado e figurina, com o sufixo, depois das equivalências da spec §4.6d (c); o
CER de notação e o NAG-F1 por sinal como relato; o renderizado e o por construção nunca entram no L-03, só no portão), com o portão por classe (L-07, com `a–h` e `1–8`, só recusa), o
portão de não desaprender (L-21: ≥ 99,5% de acordo nas 13 páginas rotuladas fora dos símbolos) e o L-01 na linha de melhoria (o total não sobe), no corpus de 4 páginas e no `dev` do real ampliado (troca de sinal; a Aagaard p30 à parte; spec §8b, risco 10); a L-23 (a) se reconfere contra a lista de amostras do treino dela. É **ajuste fino**
do `6b613d…` (só a `fc2`, com rehearsal de 75%), não treino do zero — o molde que a PD-16 recusou não
se repete. As fontes do treino são disjuntas das da M-51 pelo SHA do arquivo, e a base aumentada mora
em `pasta_de_treino_aumentado()`. **Custo:** ~9,5 min por época sem o cache de recortes e ~7 s com ele
(`neural_trainer.py:261-263`); o treino é reproduzível e uma época rodada duas vezes dá o mesmo
`state_dict`. **Saídas:** entra (o `_candidato` vira o de produção com o veredito `PROMOVIDO`, e o
anterior fica guardado com data); recusada (`_recusado`, molde da PD-16); **sem medida** é recusada.
O programa do AbbyChessCraft muda quando o peso for promovido: aviso ao usuário, e a D-7.

### ME-11b. O crivo e a confiança por família, sobre o peso que ficou

**Requisitos:** M-35, M-55.
**Métrica primária:** NAG-F1 no `teste` do real ampliado (no corpus de 4 páginas o teto é 0: nenhum erro de hoje é sufixo NAG).
Duas variantes, crivo e família, k = 2, Holm, nessa ordem, medidas sobre o peso que a ME-12 deixou; uma consulta ao `teste` (o
retreino muda o top-k e a temperatura, que é o que elas usam).

### ME-13. Léxico por idioma

**Requisitos:** M-30.
**Métrica primária:** palavras erradas na régua externa em português (as 3 páginas `manual` do
Seirawan e a `pg003` do Xadrez Básico, n ≈ 500 palavras), pelo L-17 (McNemar exato, α próprio); não
depende da ME-02a nem da ME-02c, nem consulta o `teste`. A M-30 é uma fábrica em `core.lexico`, que não importa
`core.editor`; a assinatura de `lexico.carregar` não muda.
**Adiantado pela PD-42 (2026-12-23), como conserto:** a fábrica (`lexico.carregar_do_idioma`: flexões, nomes,
termos de xadrez), a escolha pelo idioma do livro na janela, na exportação e na régua. Medido só no Darcy
Lima. **Fica para esta fase:** a régua externa e a L-17, que não foram consultadas, e a lista de termos que
ela pede congelada é a `TERMOS_DE_XADREZ_PT` de então; os candidatos do reparo com as flexões; a volta do
acento.

### ME-14. O Tesseract, a fusão e a trama

**Requisitos:** M-31, M-32, M-62, M-77, M-85.
**Ordem:** os consertos primeiro — M-85 (a linha só de pontuação), M-62 (`core/trama.py`, o gatilho
por densidade, com o estrato "trama" reportado à parte — as aberturas de lição do Yusupov, transcritas pela M-87 na
ME-02c) e M-77 (o
negativo na página) —; depois as melhorias, por `scripts/medidas/medir_tesseract.py --variante`: a
M-31 (dpi e `best` — este **pendente de D-8**) e a M-32 numa **consulta só** ao `teste` (Holm k = 3;
o Sauvola na trama e o user-words, que pediriam uma segunda, vão a uma PD), na ordem do pareto por causa da ME-02c, com a régua secundária real (L-15), a triagem no `dev` (só
palavras de prosa) e o Holm sobre as que sobrarem; o ganho de prosa se repete em ≥ 2 livros de fonte
diferente (spec §7, 5b); `disjuntor_disparou` invalida o par; o p95 por página do `best` antes do
Holm. Cada variante entra ou é recusada por si. A suíte do AbbyChessCraft não passa por este caminho:
aviso ao usuário.

### ME-10. A correção por legalidade em `aplicar`

**Requisitos:** M-33, M-72.
**Métrica primária:** precisão da troca **por classe** (L-06: A sufixo, B peça, C casa, com
Bonferroni, com o redesenho da L-14 na mesma família: 4 hipóteses, 121 casos sem erro); o redesenho é
**esperado em `propor`** (o teto da M-58 é 8 em 346). **Saídas:** cada classe entra (L-06 e L-01) ou fica em `propor`; a
parte real do L-06 sai do `teste` do real ampliado, na consulta única da fase (as trocas propostas nas páginas dele, com a verdade da leitura sem contexto da M-87;
a classe sem 10 casos reais fica em `propor`); com D-3 "não",
`fechada: recusada` pelo usuário. Os eventos do motor ficam fora do treino, da pilha de desfazer do
usuário e do gate.

---

### ME-06b. A medida de função e de árvore contra o gabarito do usuário

**Requisitos:** M-28.

Espera o gabarito conferido pelo usuário (D-1). O gabarito do agente (M-74) já mede função e árvore à
parte, desde a ME-04a; esta fase é a medida contra o do usuário, com o L-08. **Saídas:** fechada (L-08
medido); sem a D-1, `transferida: PD-nn` — teste pulado não fecha requisito.

---

## ME-18. O fecho

**Requisitos:** nenhum novo; confere os da série.

`CONTEXT.md` (o que ainda não tiver entrado nas fases), `docs/ARCHITECTURE.md` (o motor no caminho
de produção), o `README.md`; a decisão D-4, perguntada na ME-08b (sem resposta, `desligado` e uma PD); as linhas "pendente
de" do registro, a D-5 e as candidatas da spec §9 passadas à `ROADMAP_PENDENCIAS.md`; o selo do
`teste` aberto, com os hashes conferidos contra os SHA do registro.

**A série fecha** quando toda fase está em `fechada`, `fechada: recusada` ou `transferida: PD-nn`; a
suíte passa numa exportação limpa do `HEAD`; a suíte do AbbyChessCraft está verde contra o `master`; e
`tests/test_spec_motor_de_estrutura.py` está verde.

## Riscos aceitos

Os dez da spec §8b — um livro só no corpus por construção (descritivo desde a ME-02a), o `teste`
reusado em série (erro da série ~0,10), pouco poder ("recusada" pode ser "não detectado"), anotações
do agente correlacionadas, o portão cego às classes raras, a identidade numa máquina só, 58% da base
de treino sem proveniência, a verdade do real ampliado dada pelo agente, o tamanho dele, e três das
quatro páginas do corpus real com recortes no treino —
ficam aceitos; nenhuma fase os resolve, e o registro de cada uma não os repete.

## Registro de execução

Estados: `em andamento`, `fechada`, `fechada: recusada`, `transferida: PD-nn`, `parada: motivo`.
"Pendente de" não é estado: é a parte de uma fase fechada que espera dado ou decisão. A tabela é um
**índice** de uma linha por fase; o que cada fase mediu e decidiu vai numa subseção "Registro da
ME-nn" abaixo dela, em prosa, no molde da revisão geral 2 (o worktree, as medidas antes e depois,
os comandos, o diff do AbbyChessCraft). A M-47 lê o estado daqui.

| Fase | Estado | Base | Limiar (commit) | Commits | AbbyChessCraft (falhas antes → depois) | Pendente de |
|---|---|---|---|---|---|---|
| ME-00a | fechada | `facfaf8`: 47 erros de caractere (16/0/9/22), CER 0,91% | L-02 (`facfaf8`) | `facfaf8`, o deste registro | 6 → 6 (o mesmo conjunto) | — |
| ME-00b | fechada | `9d55632` (a da ME-00a: 47 erros) | controle negativo, L-01 (conserto) | o deste registro | 6 → 6 (o mesmo conjunto) | — |
| ME-00c | fechada | `89689f8`; o corpus corrigido (`0ab06cc8…`): 47 erros, rodadas `2026-12-04-205818` e `-205906` | L-02 (o padrão da M-84) | o deste registro | 6 → 6 (o mesmo conjunto) | D-1 (o `.json` dos 2 FEN da M-06) |
| ME-00e | fechada | `a8a1688` (a da ME-00c: 47 erros) | L-01 (conserto), L-02, zero violações da conta | o deste registro | 6 → 6 (o mesmo conjunto) | PD-31 (o τ da M-70; a ME-02b fechou sem fonte de diagrama fora do treino) |
| ME-01 | em andamento | — | M-75: κ ≥ 0,8 (0,845), árvore exata das duas anotações (10 de 10) | o deste registro | — | usuário (as 9 divergências, ≥ 4 exemplos conferidos, o sal e a chave dos 10 trancados) |
| ME-02a | fechada | `1aefa9b`: nenhum corpus por construção; o real, 4 páginas, CER 0,91% (rodada `2026-12-07-171501`); os pesos `6b613d…` (produção) e `1a5300…` (recusado em 11-09) | os testes da M-03, M-09, M-26 e M-69; L-11; o conjunto fixado e selado; L-09; L-10 (a fumaça primeiro); L-02 do gancho; AbbyChessCraft (`4930160`) | `4930160`, `89c4bd2`, o da v2.1 | 6 → 6 (o mesmo conjunto) | — |
| ME-02b | fechada | `96d0b1c`: o portão do retreino pela CER com tolerância de 0,1 ponto; nenhum gabarito renderizado; nenhum diagrama por construção; `_PISO_DO_REI_PROMOVIDO = 0` | L-07 (o portão por classe: 21 das 49 classes decidem; o par de 11-09 recusado pela classe `c` e pelo L-01 no corpus, 47 → 63 erros), a fonte vista da M-51 (a calibração na Times não passa, 2 de 26 letras: todo par `desconhecida`), L-13 (sem fonte: nada renderizado entra (PD-32)), L-20 e o τ da M-70 (sem fonte: as duas fontes de diagrama `fora_do_treino: false`) (`d5f7415`) | `d5f7415`, o deste registro | 6 → 6 (o mesmo conjunto) | — (transferidos: o desenho da M-60, a L-20 e o τ à PD-31; o renderizado e a L-13 à PD-32) |
| ME-02c | em andamento | `9c3d1fe`: nenhum real ampliado; o piloto e as 28 leituras da validação pela semente 22 | L-22 (o piloto, `4e4e34c`: passou, 2,92 a cada 1.000; a validação, `43b05a4`: ≤ 1 a cada 1.000 contra a verdade auditada — não passou, 3,79; a segunda, v2.3, `29e9e19`: 0,48, passou, com os pares de confusão em 0 erros de 360 e o viés em 0); L-23 (a): os controles separam, 7 obras de 2 famílias fora do treino, 0 de 2.304 páginas acima de 1%; o `dev` e o `teste` sorteados; o `dev` transcrito (8 páginas, 5,3 discordâncias brutas a cada 1.000 na régua, nenhuma marca); o `dev` lido: 7,7% de erro, 6,2% depois da PD-49 e 5,0% com a PD-48, e o tamanho só basta à prosa | `4e4e34c`, `ae869b5`, `43b05a4`, `4076e92`, `29e9e19`, `bab8af8`, `b01a804`, `6e91d09`, `a610655`, `48bfe61`, `af69612`, `f73c065`, `5a39ddb`, `6782e18`, `23ba5b8`, `1d3b2d4`, o deste registro | — | — |
| ME-03 | fechada | `eebb98c` (a paridade gravada nele) | L-02 (rodada, A/B, EPUB do editor), paridade | `a85cc04`, `8a877c2`, `d08ad6a`, `d38c221`, `5b81d46`, o deste registro | 6 → 6 (o mesmo conjunto) | — |
| ME-03b | fechada | `2451959`: a régua dos tokens, `benchmarks/estrutura/tokens_base.json` | M-80 (as quatro regras e a tokenização), L-02 (rodada), L-12 por token (a parte dos algébricos), paridade | `bb098d3`, `e747c01`, `bea0e4a`, `0c73ee3`, `93446e9`, `95cec2a`, `8b0c8d9`, `33465c3`, `09da776`, o deste registro | 6 → 6 (o mesmo conjunto; 21 no `bea0e4a`, consertado no `09da776`) | D-1 (a página descritiva anotada da L-12) |
| ME-04a | em andamento | `aee953e`: a paridade dos cenários da árvore (`d403c8a`); a base da L-04 (ME-00e) | L-04 (rendimento, abandonado, `nao_ancorado`; os controles pareados), L-16, p95 da M-82, L-12 da partida | `d403c8a`, `42f247d`, `b22ef51`, `9bce749`, `96e682e`, `d8008e3`, o deste registro | 6 → 6 (o mesmo conjunto) | ME-01 (a árvore conferida, o falso jogado); usuário (a amostra da M-73, os 30 abandonos, as duas células dos controles); D-1 (o Xadrez Básico) |
| ME-04b | fechada | `8c17a1e`: o IR do Dvoretsky inteiro (camada) e a rodada do corpus com as predições | L-02 (texto das páginas e dos blocos do IR; o IR difere só em `style.junctions`), p95 da M-82 (`83ce79e`) | `83ce79e`, o deste registro | 6 → 6 (o mesmo conjunto) | — |
| ME-04c | fechada | `7d487be`: o IR do Dvoretsky inteiro (camada) em `desligado`; a L-16 da ME-04a | L-02 (o `desligado` igual ao `7d487be`; o `marcar` difere só em `style.chess_role` e `metadata.estrutura`), L-16, p95 da M-82 (`24b5b91`) | `24b5b91`, o deste registro | 6 → 6 (o mesmo conjunto) | — |
| ME-05a | fechada | `caceaa0`: os IR do Dvoretsky inteiro em `desligado` e em `marcar`; o p95 da ME-04c | L-02 (o `desligado` igual ao `caceaa0`; no `marcar`, texto e FEN aceitos iguais, só a candidata a mais), a cobertura das top-2 nos 346 da F8.4, p95 da M-82 (`8065182`) | `8065182`, o deste registro | 6 → 6 (o mesmo conjunto) | — |
| ME-05b | fechada | `b9034df`: a base da ME-00e (84 `confere` nas 387 que continuam), os conjuntos de lado, a L-16 e o p95 da ME-05a; a L-16 retomada no `d2f5ed9` (mediana 11,55%) | L-05 (`confere` ≥ 368, `difere` do motor ≤ 2), zero sugestões falsas nos 1.273 girados, paridade de lado, L-16 (a mediana de três rodadas, `beaf422`), p95 da M-82 | `dcfb0eb`, `a90a75d`, `467397e`, `fa6d144`, `49f1aa5`, `0ae7491`, `4044d75`, `fc9d9b1`, `beaf422`, o deste registro | 6 → 6 (o mesmo conjunto) | — |
| ME-06 | em andamento | `fc9d9b1` (o núcleo do `4044d75`): os IR do Dvoretsky inteiro em `desligado` e em `marcar`; o macro-F1 das funções nos 10 abertos da M-74 (0,608); o p95 da ME-05b | os testes da M-14 à M-17 e da M-45, os limiares da M-15 congelados por SHA, L-19 nos trancados, nenhum campo de cabeçalho sem âncora, L-02, p95 da M-82 | `7cec873`, `b375ed8`, o deste registro | 6 → 6 (o mesmo conjunto) | ME-01 (os trancados da L-19); usuário (a amostra da M-73) |
| ME-09 | em andamento | `60e4c70`: a árvore do motor no Dvoretsky (camada) e no Yusupov (OCR); o PGN do capítulo de hoje (`test_editor_pgn.py`); o IR do Dvoretsky em `marcar` da ME-06 | os testes da M-41, a reabertura pelo `chess.pgn`, os lances da árvore no PGN, nenhum nome do OCR sem confirmação, `Round` único, L-02, p95 da M-82 | `5069940`, o deste registro | 6 → 6 (o mesmo conjunto) | usuário (a amostra da M-73); ME-01 (os exemplos conferidos da M-07) |
| ME-08a | fechada | `1876e78`: o Dvoretsky (IR em `marcar` da ME-09) importado no editor — 9.626 parágrafos `corpo`, zero problemas no "Validar", 800 nomes do PGN em comentário; o EPUB do editor dele | os testes da M-40, M-64 e M-67, função → estilo igual às marcas do IR, a árvore do editor sem "Marcar lances", introdução e índice sem problema nem partida, o diff do EPUB do editor, p95 da M-67 | `f57a947`, o deste registro | 6 → 6 (o mesmo conjunto) | — |
| ME-08b | fechada | `4269186`: a fila de hoje nas 4 páginas (17 itens, o primeiro erro real na posição 1 em todas, precisão@20 17/17) e no Dvoretsky (1 item); as suspeitas do motor no Dvoretsky (547 que iriam à fila, 0,67 por página) | os testes da M-42, M-43, M-48, M-71 e M-83; EPUB e DOCX idênticos em `propor`; a ordem de hoje (τ = 1); o primeiro erro real e a precisão@20 sem piora; L-18 por caminho e por código | `d502ba1`, o deste registro | 6 → 6 (o mesmo conjunto) | — (a D-4 decidida: só o `lado_sugerido` pelo OCR, em `propor` por padrão) |
| ME-15 | fechada | `ce1416c`: os 346 da F8.4 (322 certos, o porteiro passa 316, escapam 2, perde 8); os 1.273 FEN do Dvoretsky (o veto de hoje só recusa o ilustrativo sem reis); a injeção de 1 casa errada | os testes da M-37; zero falso positivo no Dvoretsky e nos 346; nenhum certo perdido além dos 8; a injeção por tipo; L-01 (conserto); AbbyChessCraft com o portão | `9edd243`, `f0f3f38`, o deste registro | 6 → 6 (o mesmo conjunto) | — (a contagem de capturas da M-37 saiu, pela decisão do usuário) |
| ME-16 | fechada | `13f5150`: as figuras do caminho do livro em 73 páginas de seis livros digitalizados (sem e com a leitura candidata); as do Khenkin pelo `pdf_nativo` | os testes da M-59; a paridade do caminho do livro (L-02) e a rodada; o Khenkin descritivo; o giro real (a condição da M-38: p95 0,45°); AbbyChessCraft com o portão | `73e0f17`, o deste registro | 6 → 6 (o mesmo conjunto) | — (a M-38 transferida: PD-30) |
| ME-11a | em andamento | `8f3bcb9`: a rodada `2026-12-08-173803` (47 erros de caractere, predições `730dbcf656b1`); a classe 104 em nenhuma das 4 páginas | M-79: o teste que falha primeiro, o controle negativo (só a classe 104 muda na saída), L-01 (conserto) e L-02; a primeira metade da M-52 (o domínio da régua congelado) | `660aefb`, o deste registro | 6 → 6 (o mesmo conjunto) | ME-02c (a gramática nova da M-52, o L-03 dela e a troca dos consumidores) |

### Registro da ME-00a

**Fechada em 2026-12-04.** O código entrou em `facfaf8` (que escreveu a linha `em andamento`, como a
M-47 pede); este registro a fecha. Entregues: os leitores da rodada e do A/B montados por
`ExtratorDeLivro._leitores()` e `OpcoesDeLeitura.kwargs()`, com o padrão de antes preservado (um
espião compara os argumentos de `livro.extrair` com os da exportação, e a rodada sem opção pede o
que sempre pediu); `--com-lexico` (o léxico congelado, `lexico.carregar(caminho_usuario=None)`, com o
SHA dos dois arquivos, e a prova visual do reparo, como a janela com o dicionário), `--camada
{nunca,auto}`, `--gravar-predicoes` (o `<rodada>.predicoes.jsonl` fora do git pelo
`*.predicoes.jsonl` do `.gitignore`, o SHA-256 e as versões no JSON), `--livro` com `--paginas` e
`--idioma` (M-78, em `<rodadas>/livros/`, fora do glob da última rodada), `--linha
{conserto,melhoria}` com `--comparar-com` repetível (a L-01 por `pioras_em_contagem`; a base de outra
configuração — léxico, camada, dpi, geometria, ensemble, interpretador — é recusada só nessa linha,
e o portão de CER de antes segue como era), `construir_parser()` nos dois scripts;
`config.paths.pasta_das_rodadas()` (`PYBOXEDITOR_RODADAS_DIR`, reapontada pelo `tests/conftest.py`)
e `repositorio_do_abbychesscraft()` (`PYBOXEDITOR_ABBY_DIR`); o nome da rodada com segundos, e a
rodada recusa sobrescrever. Testes: `tests/test_rodada_motor.py` (14) e
`tests/test_spec_motor_de_estrutura.py` (18; a colisão com o AbbyChessCraft roda nesta máquina e pula
na CI).

**Medidas** (no `HEAD` `facfaf8`, árvore sem mudança rastreada, `.venv` com Python 3.13.2, torch
2.10.0+cpu em 6 threads, PyMuPDF 1.27.1, Tesseract 5.5.0.20241111 com o `eng` do `tessdata_fast`
— SHA `7d4322bd2a77…` —, pesos `6b613d07…` / `efc8b3c5…` / `1b4631f1…`, gravados em cada JSON):

- **Identidade do corpus (L-02).** Quatro rodadas com `--gravar-predicoes`, duas sem e duas com
  `--com-lexico` (`benchmarks/rodadas/2026-12-04-200114`, `-200149`, `-200223`, `-200256`): as quatro
  `.predicoes.jsonl` têm o mesmo SHA-256, `730dbcf656b1…`; as versões gravadas são iguais; nenhuma
  `falha`. Os números: **47 erros de caractere** (Aagaard p30 16, Nunn p237 0, Yusupov p34 9, p47 22),
  CER 0,91%, os mesmos da `2026-11-25-1815` (informativo). **O léxico congelado não muda um byte do
  corpus** — o que a rodada 13 da revisão da spec mediu para a parte lexical do corretor (zero trocas
  no corpus real), agora também para o reparo com a prova visual. A base de texto da série é esta: 47.
- **Identidade de um livro sem referência (M-78).** O Dvoretsky inteiro com `--livro --camada auto
  --gravar-predicoes`, duas vezes (`benchmarks/rodadas/livros/…-2026-12-04-200332`, `-200446`): 816
  páginas, 815 pela camada (a página 1 é recusada: "sem camada de texto"), nenhuma falha, 72 s cada;
  as predições iguais byte a byte (`16268c652afc…`).
- **AbbyChessCraft** (`91a4576`, `.venv` dele, `pytest -q -n 4 -p no:cacheprovider`, `PYTHONPATH` na
  exportação limpa, `core.__file__` conferido): contra `1869944`, 6 falhas, 2.914 passam, 4 pulados;
  contra `facfaf8`, **as mesmas 6**. Elas são a base dele para a série:
  `test_editar_boxes.py::test_dividir_empilhados_de_verdade_continua_no_eixo_do_core`,
  `test_espaco.py::test_os_editores_cabem_no_inspetor_de_296_px[palavra]`,
  `test_espaco.py::test_o_cartao_saude_cabe_na_gaveta_de_150`,
  `test_espaco.py::test_f9_em_1366_abre_a_gaveta_de_150_sem_estreitar_a_imagem`,
  `test_espaco.py::test_abrir_e_fechar_a_gaveta_nao_deixa_os_tamanhos_derivarem`,
  `test_estilo.py::test_o_tema_escuro_pinta_os_controles_pelo_fusion`.
- **A recontagem da L-18 (b)** (`scripts/fila_de_suspeitas.py --limite 0`, as quatro páginas contra
  as referências de `preview_ocr/referencia/`): a fila de hoje deixa passar **7** linhas erradas
  (eram 11 em `REVISAO_MODOS_OCR.md:323-335`): Aagaard p30 3, Nunn p237 0, Yusupov p34 2, p47 2. **De
  notação, 2**, as duas na p30: o `⩲` lido no lugar do `±` (`26.♘g3⩲`) e o `♕c1` no lugar do `♕e1`
  (`58...♕c1!`). O resto é prosa (`Bur`), cisco (`Solutions f7`, `33`) e tipografia (`🗸`, `—`).
  **O teto do motor é no máximo 1**: o `⩲`/`±` é um NAG válido dos dois jeitos, e o replay não o vê;
  o `♕c1` só se ele deixar o lance ilegal ou quebrar o seguinte. Com teto abaixo de 3, **o (b) da L-18
  é descritivo** (a regra da spec §7). De passagem: a Nunn p237 tem hoje 2 falsos positivos na fila
  (4 linhas suspeitas certas, 2 não), que em setembro não tinha — fica para a ME-08b, que mede a fila.

**Comandos.** `scripts/rodada_do_corpus.py --gravar-predicoes [--com-lexico]`;
`scripts/rodada_do_corpus.py --livro "PDF/Dvoretsky…/….pdf" --camada auto --gravar-predicoes`; a suíte
do AbbyChessCraft como acima; `scripts/fila_de_suspeitas.py <pdf> --paginas N --referencia <pasta>
--limite 0`. **Saída:** entra (é régua; não muda leitura).

### Registro da ME-00b

**Fechada em 2026-12-04, saída "a parte lexical que não passa sai".** Entregues:

- **M-56.** `NeuralPredictor.predict` sem modelo e o índice que o mapa não tem, em `predict` e em
  `predict_topk`, devolvem `""`, e não `"?"` (o `?` é NAG, e o crivo o aceitaria como leitura).
  `tests/test_neural_trainer.py::test_sem_modelo_nao_e_nag` e `::test_indice_desconhecido_nao_e_nag`.
- **M-61.** O corretor de prosa em duas partes, `livro._normalizar_prosa` (o `¥` da trama, a
  pontuação, o traço, a figurina com a casa, as frases, o descritivo em português) e
  `livro._corrigir_palavras` (a tabela direta), e `_corrigir_prosa_contextual` é as duas em
  sequência. A tabela vale só em palavra toda em minúsculas, nunca em token com dígito ou figurina,
  e perdeu `che`, `chen`, `chis`, `arc`, `payers` e `pointe`. **A busca aproximada saiu**, e com ela
  o `fuzzy=`, o vocabulário do wordfreq e a memória de respostas (`_aproximar`,
  `tests/test_cache_do_corretor.py`); o `lex` não desce mais ao corretor, porque só existia para a
  busca. O controle negativo é `scripts/medidas/controle_do_corretor.py`.

**O controle negativo** (a camada dos PDFs da PD-20, só as páginas que `pdf_nativo.avaliar_pagina`
aceita; as normalizações não contam):

| PDF | SHA-256 | Páginas da camada | Palavras |
|---|---|---|---|
| `Dvoretsky - Dvoretsky's Endgame Manual 6ª Edição (2025).pdf` | `87dc42e279f7…` | 815 de 816 | 165.038 |
| `Aagaard - Grandmaster Preparation - Calculation (2012) (2).pdf` | `83ead3069442…` | 0 de 475 (ClearScan) | 0 |
| `Nunn - Secrets of Rook Endings (1999).pdf` | `2d5934d1bb54…` | 0 de 354 (ClearScan) | 0 |

As opções medidas: **a tabela e a busca com as regras da M-61** (o token com dígito ou figurina de
fora, a tabela só em minúsculas, a busca só com `lex` e só em palavra que ele não conhece, com o
léxico congelado) — **15 trocas, todas da busca e todas erradas**: `unobvious` → `obvious` ×2,
`gfile` → `file` ×2, `masterstva` → `masters` ×2, `guideposts` → `deposits`, `cruder` → `crude`,
`“knight’smove` → `“knight’move`, `newlypromoted` → `promoted`, `misjudging` → `judging`,
`antiopposition,` → `opposition,`, `problemist` → `problems`, `rook-versusknight` →
`rook-overnight`, `elementarily)` → `elementary)` (o léxico de produção não conhece `misjudging`,
`antiopposition` nem `problemist`, e só o editor carrega as flexões); **a tabela sozinha — 0
trocas**. Na rodada 7 da revisão da spec, o corretor de antes fizera 21. O controle da PD-20 contava
228 mil palavras com as páginas do Nunn e do Aagaard; a régua de hoje recusa as duas cópias
(ClearScan), e o controle fica com as 165 mil do Dvoretsky.

**L-01, linha de conserto** (`--linha conserto`, contra a base da fase, que é a da série): sem
léxico, `benchmarks/rodadas/2026-12-04-202624` contra a `-200114`; com léxico, `-202655` contra a
`-200223`. **As predições saem iguais byte a byte às da base** (`730dbcf656b1…` nas duas): 47 erros,
nenhuma página muda. A busca nunca trocava nada no corpus (rodada 13), e as entradas que saíram da
tabela e a regra da caixa também não. As duas rodadas foram medidas na árvore com a mudança ainda
sem commit (`mudancas_sem_commit: true` no JSON).

**AbbyChessCraft** (`91a4576`, `PYTHONPATH` na árvore com a mudança, `core.__file__` conferido): as
mesmas 6 falhas da base; 2.915 passam e 3 pulam, um a mais que na exportação limpa porque a árvore
principal tem a rede de glifos que a exportação não tem. A M-56 toca `_predictor`, que ele chama, e
ele trata `""` como sem palpite (`abbychess/leitor.py:191-199`).

**Comandos.** `scripts/medidas/controle_do_corretor.py` (sem argumentos, os três da PD-20 em `PDF/`);
`scripts/rodada_do_corpus.py --gravar-predicoes [--com-lexico] --linha conserto --comparar-com
<base>`; a suíte do AbbyChessCraft como no registro da ME-00a.

### Registro da ME-00c

**Fechada em 2026-12-04, pendente de D-1** (o `.json` com os 2 FEN reais da M-06). Entregues:

- **M-84.** `VariantesDeLeitura` e `ConfigTesseract` em `core/editorial_legacy.py`, com o padrão =
  a leitura de hoje; `OpcoesDeLeitura.variantes` (o último campo, com padrão), repassado por
  `kwargs()`; `livro.extrair(variantes=)` e `ExtratorDeLivro._leitores` **recusam** a variante
  que nenhuma fase implementou (nenhuma medida compara a leitura de hoje com ela mesma sob outro
  nome); a identidade entra na chave do cache da fachada pela versão do pipeline, só fora do padrão
  (o cache de hoje continua valendo); `--variante nome=valor` na rodada e no A/B; a identidade e o
  `disjuntor_disparou` no JSON, e o disjuntor derruba o par; `use_cache=False` em todo
  `ProcessOptions` dos scripts de medida (o `medir_passadas_de_livro.py` ganhou o dele).
- **M-02, M-05, M-06 na rodada.** A fração da cadeia por página e por motivo; o NAG-F1 sem dobra
  por página e no corpus (também no A/B); `--diagramas {recorte,render}` e o casamento por IoU
  (`rodada._casar_diagramas`), com a caixa da `Figura` em pontos do PDF; o metadado do
  `corpus_v2.json` corrigido (Aagaard p30 e Yusupov p34 sem `diagram`/`diagramas`), o que muda o
  SHA do corpus (`6d187d98…` → `0ab06cc8…`); a rodada passa a escolher sozinha a última base **do
  mesmo corpus**.
- **M-27.** `scripts/medidas/tokens_da_regua.py`, SHA `971e157260da…`; `core/` não o importa (teste
  por AST).
- **M-08 e M-53.** `scripts/medidas/medir_estrutura.py`: o replay estrito da §5 (a raiz no último
  diagrama, com os dois lados e o roque inferido do rei e das torres; a posição inicial só depois
  de um título e num `1.`; o número que já passou volta à posição dele), os baldes, rendimento,
  cobertura e legalidade, os controles (A) e (B), a ligação, o `notacao.analisar` descritivo e os
  glifos sem tradução. O delimitador é o título (a M-08 foi atualizada: o `xadrez.segmentos` ficou
  de fora). O conjunto de lados da M-24 em `benchmarks/estrutura/` — a pasta nasce aqui, e não na ME-01, como a
  §4.7 dizia (a M-47 acusou; a §4.7 foi corrigida).

**A identidade com as variantes no padrão (L-02).** No corpus corrigido, sem e com léxico
(`benchmarks/rodadas/2026-12-04-205818`, `-205906`) e com `--diagramas render` (`-205943`): as
predições saem iguais byte a byte às da base da série (`730dbcf656b1…`), 47 erros. São as bases da
série no corpus novo. Uma execução que eu tinha interrompido continuou e rodou em paralelo com
estas (a rodada duplicada que ela gravou foi apagada); as predições saíram iguais mesmo assim, e
nenhum disjuntor disparou.

**O que a rodada mede de novo no corpus** (descritivo): **NAG-F1** 0,928 (64 certos, 2 a mais, 8 a
menos — o `+–` é o que mais escapa: 5 de 12; `±`/`⩲` uma vez cada lado); **fração da cadeia**
1,69% da prosa da referência (3.425 caracteres: 31 sem registro compatível, 14 em linha só de
lances, 13 de prosa caídos em linha que o domínio chamou notação; Nunn p237 3,4%, Yusupov p34 2,8%,
p47 1,7%, Aagaard p30 0,1%) — passa de 1%, e rotear pela função do motor fica como proposta. Com
`--diagramas render` o FEN é lido; as referências são `.txt`, sem diagrama, e o IoU só roda quando
o `.json` vier (D-1).

**Os instrumentos provados num livro** — o Dvoretsky pela camada, SHA `87dc42e279f7…`, 816
páginas, 1 min 47 s sem o `analisar`. Não é a base de estrutura (ela sai no fecho da ME-00e, que
muda a camada dele):

| | |
|---|---:|
| lances achados (A): ancorado / figurina; soltos à parte | 46.125: 45.927 / 198; 1.982 |
| baldes: sem posição / tentado / jogado / abandonado | 18 / 31.782 / 27.147 / 14.325 |
| rendimento · cobertura · legalidade | 58,9% · 68,9% · 85,4% |
| jogados de candidata única / escolhidos entre as duas raízes; empates | 23.498 / 3.649; 2.172 |
| controle (A), 5% dos jogados com uma troca (semente 11) | 1.230: 1.117 detectados no lance, 1.156 em até 2; **113 continuam legais (9,2%)** |
| controle (B), o trecho jogado da raiz de outro diagrama (4 meios-lances) | 4 aceitos em 1.240 (0,3%) |
| ligação: confere / difere / sem lance / sem FEN | 90 / 195 / 987 / 1 de 1.273 (7,1%) |
| `notacao.analisar` de hoje: lances lidos (legal / corrigido / ambíguo / perdido) | 1.395 (154 / 111 / 562 / 568) |
| glifos sem tradução (M-53) | **0** |

Dois resultados de passagem. O primeiro rendeu um conserto da própria régua: a M-53 contava 1.348
"sem tradução" na `SemFigNormal`, e eram os 1.337 `–` do `+–` e os `=`, `±`, `∞` que a fonte já
escreve em Unicode — a régua passou a aceitar o que já é o sinal certo, e a M-53 diz isso. O segundo
é o `notacao.analisar` de hoje ler 1.395 lances onde a régua acha 46.125, o que a §5 previa.

**O conjunto de lados (M-24), recontado.** O Dvoretsky (`lados_dvoretsky.json`): **1.235** figuras
com o lado da legenda (o mesmo número da F110), 1.112 com lance numerado logo depois, **1.085
concordam e 27 discordam** — as 27 começam por um lance hipotético do outro lado (`1...♔g6` depois
de uma legenda das brancas, na p. 42) —, e em 1.081 o lance joga da posição. A F110 contara "315 de
315" com outro critério, que não se reproduziu. O Yusupov (`lados_yusupov.json`, pelo OCR, p. 30–45
do `… - mapeamento corrigido.pdf`): os "6 de 6 pelo triângulo" da análise não estavam identificados
em lugar nenhum; recontado o trecho, **33** figuras com o triângulo, 9 com lance numerado depois, 7
concordam e 2 discordam (p. 30, figura 1, e p. 33, figura 6).

**AbbyChessCraft**: as mesmas 6 falhas da base (2.915 passam, 3 pulam). A M-84 toca
`OpcoesDeLeitura` (campo novo, por último e com padrão) e `livro.extrair` (parâmetro novo, com
padrão).

**Comandos.** `scripts/rodada_do_corpus.py --gravar-predicoes [--com-lexico] [--diagramas render]`;
`scripts/medidas/medir_estrutura.py <pdf> --caminho camada --lados benchmarks/estrutura/lados_dvoretsky.json`;
`scripts/medidas/medir_estrutura.py <yusupov> --caminho ocr --paginas 30-45 --lados …`.

### Registro da ME-00e

**Fechada em 2026-12-04, saída "entra (conserto)", pendente da ME-02b** (o τ da M-70, que a M-60
mede; a ME-02b fechou em 2026-12-08 sem fonte de diagrama fora do treino, e o τ foi com o desenho da M-60
para a PD-31). Entregues:

- **M-54.** `pdf_nativo.FIGURINAS_SKAKNEW`, antes da `figurine` genérica: as peças (`p` é o peão;
  o `P` é `‖`), o `X` da captura e os símbolos, pela tabela da p. 2 de `fonts/SkakNew.pdf`. A
  tabela tem nove teclas que a M-54 não transcrevia (`G ⇗`, `H ⇔`, `I ⊞`, `L ⊥`, `M «`, `l —`, `m #`,
  `v ∟`, além do `w`, que é da partida de exemplo e não da tabela); os glifos sem código NAG viram o
  símbolo desenhado, e não a letra; a letra de coluna seguida de dígito fica casa (`f3`, nunca
  `⩲3`), pelo glifo seguinte em `_caractere`. A tabela é composta só na regular; a bold é a mesma
  codificação. A M-54 na spec foi atualizada.
- **M-70.** O árbitro (`diagrama._arbitrar`) não inventa rei quando faltam os dois; faltando um só,
  promove a casa mais barata se p(rei) ≥ `_PISO_DO_REI_PROMOVIDO` — **0 até a M-60 medir o τ**, que
  é a regra de antes. `diagrama_modelo._cabe_na_conta`, a conta de promoção por lado, substitui as
  regras "peões ≤ 8, peças ≤ 16" do `_plausivel`. O diagrama sem os dois reis ou fora da conta é
  **ilustrativo**: as 64 casas ficam como a rede as leu, `AVISO_SEM_REI`/`AVISO_FORA_DA_CONTA` em
  `avisos`, e o porteiro (`confiavel`) diz o motivo.
- **A régua** ganhou a divisão das figuras (recomeça / começa acima / continua / sem número, com os
  vereditos de cada parte), que é o conjunto da L-05.

**Identidade e L-01** (no `HEAD` `a8a1688` mais a mudança, árvore sem commit): no corpus, sem e com
léxico, `--linha conserto` contra as bases da ME-00c (`2026-12-04-212956` contra `-205818`,
`-213028` contra `-205906`), e com `--diagramas render` (`-213101` contra `-205943`): as predições
saem iguais byte a byte (`730dbcf656b1…`), 47 erros. O Dvoretsky inteiro pela camada
(`livros/…-2026-12-04-213136`): iguais (`16268c652afc…`). Nenhum diagrama do corpus nem do
Dvoretsky muda: os do corpus são dois, e os do Dvoretsky saem da fonte, sem árbitro.

**A conta de promoção nos 1.273 FEN do Dvoretsky**: **zero violações**; um FEN sem os dois reis
(o ilustrativo que a F110 já tinha visto). **AbbyChessCraft**: as mesmas 6 falhas da base (2.915
passam, 3 pulam).

**A base de estrutura da série** (`benchmarks/estrutura/base_dvoretsky.json`, `base_yusupov.json`,
`base_nunn.json`; régua `971e157260da…`, a ME-00c; o Yusupov CE1 do `… - mapeamento corrigido.pdf`
e a Nunn pelo OCR de produção com `--diagramas render`, 16 min 48 s e 24 min 20 s, lidos em
paralelo):

| | Dvoretsky (camada) | Yusupov CE1 (OCR) | Nunn (OCR) |
|---|---:|---:|---:|
| páginas | 815 | 264 | 354 |
| lances achados (A): ancorado / figurina; soltos à parte | 46.125: 45.927 / 198; 1.982 | 12.068: 11.983 / 85; 264 | 31.184: 29.664 / 1.520; 1.917 |
| sem posição / tentado / jogado / abandonado | 18 / 31.782 / 27.147 / 14.325 | 83 / 2.877 / 1.860 / 9.108 | 663 / 11.325 / 7.205 / 19.196 |
| **rendimento** · cobertura · legalidade | **58,9%** · 68,9% · 85,4% | **15,4%** · 23,8% · 64,7% | **23,1%** · 36,3% · 63,6% |
| abandonado ÷ A (o teto da L-04) | 31,1% | 75,5% | 61,6% |
| jogados de candidata única / escolhidos; empates | 23.498 / 3.649; 2.172 | 1.727 / 133; 89 | 5.772 / 1.433; 859 |
| controle (A): trocados · detectados no lance · em até 2 · continuam legais | 1.230 · 1.117 · 1.156 · 113 (9,2%) | 90 · 83 · 86 · 7 (7,8%) | 330 · 276 · 286 · 54 (16,4%) |
| controle (B): testados · raiz errada aceita | 1.240 · 4 (0,3%) | 190 · 1 (0,5%) | 378 · 5 (1,3%) |
| figuras: confere / difere / sem lance / sem FEN | 90 / 195 / 987 / 1 | 0 / 51 / 480 / 9 | 0 / 183 / 388 / 11 |
| divisão: continua / recomeça / começa acima / sem número | 387 / 536 / 331 / 19 | 13 / 90 / 132 / 305 | 96 / 164 / 180 / 142 |
| `notacao.analisar` de hoje: lances lidos | 1.395 | 458 | 7 |

O que a base diz. A legalidade do replay estrito fica em 64% nos dois livros pelo OCR (85% na
camada), e o rendimento em 15% e 23%: três quartos dos lances do Yusupov ficam **abandonados**
depois da primeira falha, que é o espaço da ME-04a. A ligação é 7% na camada e **zero** pelo OCR —
nenhuma figura do Yusupov nem da Nunn confere com a posição do replay. O controle (A) da Nunn
deixa passar 16% das trocas (o dobro dos outros), e a legalidade sozinha não basta, como a §5
dizia. O `notacao.analisar` de hoje lê 7 lances na Nunn inteira.

**L-04 e L-05 preenchidos** na spec: o teto do `abandonado` é a base de cada livro, e o de
`nao_ancorado` ÷ A, 5%; o conjunto da L-05 são as **387** figuras do Dvoretsky que continuam o número
de antes (a rodada 6 contava 232), e a base dá `confere` em 84 delas (21,7%) — o piso é 95%, isto é
368.

**O conjunto de lados (M-24), recontado** com a régua de agora: o Dvoretsky sai igual ao da ME-00c
(1.235 / 1.112 / 1.085 / 27). O Yusupov inteiro pelo OCR dá 436 legendas do triângulo, 163 com
lance numerado depois, 128 concordam e 35 discordam; o conjunto versionado continua o das p. 30–45
(`lados_yusupov.json`), e o do livro inteiro fica só no registro.

**Comandos.** `scripts/rodada_do_corpus.py --gravar-predicoes [--com-lexico] [--diagramas render]
--linha conserto --comparar-com <base>`; `--livro "PDF/Dvoretsky…" --camada auto --gravar-predicoes`;
`scripts/medidas/medir_estrutura.py <pdf> --caminho {camada,ocr} --json …`.

### Registro da ME-01

**Em andamento** (começou em 2026-12-05, depois da ME-03b: o roadmap a punha antes da ME-03, e ela
ficou para trás; o fecho da ME-04a depende dela). Feito:

1. **O validador** (`scripts/validar_gabarito_estrutura.py`, M-07) e **o protocolo de julgamento**
   (`scripts/medidas/julgamento.py`, M-75): κ de Cohen por função, árvore exata e distância em lances
   (a ordem dos irmãos não conta), o pacote cego, o trancamento em HMAC-SHA256 em modo contador fora do
   repositório (`config.paths.gabarito_trancado_dir()`, a chave em `PYBOXEDITOR_CHAVE_TRANCADA`), o
   `--trancar`, o `--medir-trancadas` só com agregados e a reabertura com motivo.
2. **O rascunho das 4 páginas do corpus** (`scripts/medidas/rascunho_do_gabarito.py`,
   `benchmarks/estrutura/<página>.json`, `conferido: false`): as funções estimadas pela notação
   ancorada; as partidas saem quase vazias (as páginas começam no meio da partida, sem raiz), e os
   diagramas ficam para o usuário.
3. **Os 10 exemplos abertos do Dvoretsky** (M-74): sorteados com a semente pública 74, um por
   capítulo (1, 3, 4, 5, 7, 8, 11, 12, 13, 15), do diagrama ao próximo delimitador
   (`scripts/medidas/exemplos_do_gabarito.py`; no git, `gabarito_do_agente/sorteio_aberto.json`, sem
   texto). **Duas anotações cegas e independentes** (dois agentes, só com o texto e o manual da §4.6c,
   sem a saída do motor): **κ por função 0,845** em 73 parágrafos (o teto é 0,8) e **árvore exata em 10
   de 10** (distância 0: as duas árvores são iguais). As 9 divergências estão em
   `gabarito_do_agente/julgamento_aberto.json`, cada uma com a resolução proposta e a regra: 6 legendas
   "W?"/"B?" (`enunciado` × `""` → `""`, §4.6c (f)) e 3 parágrafos do exemplo 07 com lances da partida
   que não saem do diagrama (`comentario` × `principal`/`misto` → `comentario`, §4.6c (c)). **Vão ao
   usuário**: nenhuma está decidida por ele.

**A árvore conferida** (o item da ME-04a): a árvore do motor contra o gabarito nos 10 abertos, com o
texto rederivado da camada — **6 de 10 exatas** (01, 03, 06, 07 com 76 nós, 08, 09); diferem 02
(distância 67: o ramo do `Re4` pendurado no `Re2`, mesmo número e lado), 04 (30: o motor joga a partir
do diagrama as linhas que o texto põe em posições hipotéticas), 05 (3: o motor pendura "otherwise
4...♔f3 5.♖xg2", que os anotadores deixaram fora) e 10 (28: variantes aninhadas em outro ponto). Os
quatro viram casos de teste da árvore.

**A árvore conferida, depois do conserto** (2026-12-05): os 4 exemplos que diferiam viraram casos de
teste (sem texto de livro, com as mesmas formas) e regras da árvore; os 10 abertos saem **exatos** (o
número vale pouco sozinho: as regras saíram desses exemplos; a medida honesta é a dos 10 trancados).
As regras:

1. **A retomada vence o desvio** (§4.6c (b)): o nó aberto num item que começa em prosa ("Both
   11...♖e1 …", "After 1...♕d2+ …") ou marcado `?`/`??`/`?!` é desvio; o item que começa no lance e
   joga no mesmo ponto passa à frente, e o que retoma um nó que a prosa abriu o promove (02, 04, 10).
2. **A hipótese que falha no primeiro lance fala de outra posição** ("If 1.♔f4, then …, while after
   1.♔d5 …"): os lances dela, até o fim da frase — também no item seguinte que continua a frase e no
   parêntese dentro dela —, ficam abandonados em vez de jogar por coincidência; a hipótese recém-aberta
   não fecha no próprio primeiro número; o item que começa no lance a fecha (04).
3. **A negação** ("4.♔d5!, otherwise … after 4...♔f3"): o lance que continuaria o lance negado fica sem
   posição até o fim da frase (05).
4. **O empate pela principal não tira o item da alternativa em que ele já jogou** ("3.♕d6+! … Even a
   move earlier 2.♕h8+"), e o número que volta procura primeiro na última linha jogada fora de
   parênteses ("draws: 3...♔c4", "However, White has 3.♕h4+!"); os dois-pontos não fecham a hipótese (10).
5. **A casa solta não esconde o fim da frase** (M-50, `replay.ancorados`): o lance sem número depois
   dela não herda a sequência da frase anterior (04).
6. **O diagrama decide o nó** (M-20 (f)), achado na varredura do livro inteiro: o diagrama cuja posição
   é a de um nó da partida, com o número do lance seguinte, põe o lance nesse nó (antes do número que
   volta e do empate); e a linha só continua depois de um diagrama se a posição dele é a dela, com uma
   casa de folga (`CASAS_DO_DIAGRAMA`).

**A varredura do Dvoretsky inteiro** (a árvore do `HEAD` contra a nova, nos mesmos itens): 115
partidas que a árvore velha abria num diagrama agora continuam a partida dele, e **as 115 começam
exatamente na posição do diagrama** (eram diagramas do meio da linha que a árvore velha não achava);
`lance_ilegal` 1.219 → 838, `xeque_nao_confere` 71 → 21 (o `+` que não dá xeque é sinal de lance na
posição errada), `numero_fora_de_ordem` 58 → 53, jogados +4.862.

**L-04 de novo** (mesmo A, mesmas páginas):

| | Dvoretsky (camada) | Yusupov CE1 (OCR) | Nunn (OCR) |
|---|---|---|---|
| rendimento, motor antes → agora | 0,759 → **0,865** | 0,183 → **0,191** | 0,314 → **0,333** |
| legalidade | 0,966 → 0,980 | 0,809 → 0,819 | 0,833 → 0,842 |
| abandonado, % de A | 17,0 → **9,0** | 30,3 → **29,2** | 34,8 → **32,1** |
| `nao_ancorado` ÷ A | 0,41% | 0,65% | 1,86% |
| controle (A) pareado, detecção imediata (base / motor) | 1.044 / 1.053 de 1.151 | 57 / **56** de 61 | 198 / 204 de 233 |
| controle (B) pareado, raiz errada aceita (base / motor) | 4 / **5** de 1.240 | 1 / 1 de 190 | 5 / 5 de 378 |
| empates; partidas | 595; 879 | 12; 165 | 60; 311 |
| a medida do motor com os dois controles | 39 s | 6,7 s | 19 s |

As duas células abaixo da base continuam as mesmas duas (o Yusupov com um lance a menos detectado,
o Dvoretsky com uma raiz errada a mais — agora 5, eram 6); a da Nunn, que estava acima, empata.

**Falta, e é do usuário**: (1) confirmar as 9 resoluções e conferir ≥ 4 exemplos (o acordo com o
usuário abaixo de 95% derruba o gabarito do agente); (2) os **10 trancados**: o usuário escolhe um sal
e uma chave, e uma sessão anotadora distinta da que implementa roda
`exemplos_do_gabarito.py --sal <sal> --pacote <pasta fora do git>` (sorteia entre os capítulos que
sobram), anota pelo mesmo manual, e tranca com
`PYBOXEDITOR_CHAVE_TRANCADA=<chave> julgamento.py --trancar <pasta> --sal <sal>`; no git entra só o
`benchmarks/estrutura/trancadas.json`.

### Registro da ME-03

**Fechada em 2026-12-04**, em seis commits com a suíte verde em cada um. A função única, primeiro
tempo (M-46): as primitivas de texto da notação saem das duas cópias — `core/editor/xadrez.py` e
`core/notacao.py` — para `core/estrutura/`, com os nomes de hoje reexportados (os mesmos objetos, e
um teste confere a identidade):

1. **`a85cc04`, a paridade.** `scripts/medidas/gravar_paridade.py` grava, no `HEAD` `eebb98c` de
   antes, `tests/dados/estrutura/paridade.jsonl` (127 casos: tokens, linha de jogo, validação,
   segmentos, posição, PGN, marcar lances e NAGs, conversões, figurina ao digitar, custo da troca,
   melhor lance legal das duas cópias, constantes), **com os defeitos de hoje** (o `g16` vira o
   lance `g1`, o `57..` vira número das brancas, `Cf3` vira `f3`); e a do Kasparov (322 capítulos,
   tokens, validação e segmentos), fora do git pelo `*.paridade.jsonl`.
2. **`8a877c2`, `tokens.py`.** Um só dicionário de figurinas (o editor tinha uma cópia),
   `Token`, `tokens(texto, *, mapa=MAPA_EN)`, `lance_em_san`, `codigo_nag` (o `pgn_io` e a paleta
   passam a usá-la); o `__init__` vazio; `core.estrutura` no wheel, e o verificador confere todo
   `core/**/__init__.py`.
3. **`d08ad6a`, `cabecalho.py`** (`RE_CABECALHO`).
4. **`d38c221`, `replay.py`.** `LinhaDeJogo` (`xadrez.Linha` é ela), o custo da troca (igual nas
   duas cópias) e `melhor_lance_legal(..., *, desempate_por_prefixo)` **sem padrão**: o editor
   passa `True` e o `notacao` `False`, porque as cópias já eram funções diferentes.
5. **`5b81d46`, `itens.py` e `core/editor/estrutura_do_livro.py`**, com o teste de pureza (M-29): o
   núcleo só importa a biblioteca padrão, o `python-chess`, `core.nags` e `core.log`; o núcleo e o
   xadrez do editor sobem sem `numpy`, `cv2`, `fitz`, `PIL`, `torch`, `core.notacao` nem
   `core.box_model`; `import core.notacao` traz só os tokens e o replay.

**Medidas do fecho** (no `HEAD` `5b81d46`): **a paridade** e **a do Kasparov** saem iguais em todo
commit — o "Validar" do Kasparov dá os mesmos problemas de antes, capítulo a capítulo; **a rodada**
(`benchmarks/rodadas/2026-12-04-230532`, `--linha conserto` contra a `-212956`) sai com as predições
iguais byte a byte (`730dbcf656b1…`); **o A/B** (Aagaard p30 e Nunn p237, modo `palavra`, com
`--gravar-predicoes`) lê as duas páginas iguais às da rodada; **o EPUB do editor salvo sem edição**
(o Kasparov, lido e regravado pelo código de `eebb98c` e pelo de agora) sai com as 929 entradas
iguais depois de normalizar o carimbo `dcterms:modified` e os `id` sorteados dos blocos sem id
persistente — duas gravações do **mesmo** código já diferem nesses dois pontos, que não são da
ME-03; **o wheel** construído com `pip wheel` passa no `verificar_empacotamento.py --wheel` e leva
`core/estrutura/`. **AbbyChessCraft**: as mesmas 6 falhas da base. Um teste de janela do editor (o
zoom da página do PDF, ED-28) falhou uma vez numa suíte inteira e passou 3 de 3 sozinho e na suíte
seguinte: intermitente, de fora da ME-03.

### Registro da ME-03b

**Fechada**, com a parte positiva da L-12 pendente de D-1. O primeiro commit grava a régua dos tokens (M-80,
`scripts/medidas/medir_tokens.py`) e a **base dela, medida antes de qualquer mudança no
tokenizador** (`HEAD` `2451959`, a leitura da rodada `2026-12-04-230532`;
`benchmarks/estrutura/tokens_base.json`):

| | Aagaard p30 | Nunn p237 | Yusupov p34 | Yusupov p47 | Kasparov (EPUB) | Dvoretsky (camada) |
|---|---:|---:|---:|---:|---:|---:|
| tokenização: lances da leitura iguais aos da referência | 73 / 77 | 86 / 86 | 113 / 113 | 42 / 42 | — | — |
| jogados pelo replay (referência / leitura) | 0 / 0 | 0 / 0 | 1 / 1 | 0 / 0 | 5.699 | 22.211 |
| falso jogado; lado trocado | 0; 0 | 0; 0 | 0; 0 | 0; 0 | —; 0 | —; 0 |

O controle negativo (`a1-h8 diagonal`, `h7-g6-f7`) não joga nada. **As quatro regras**, que cada
commit da fase confere com `--comparar-com benchmarks/estrutura/tokens_base.json`: os jogados não
caem em nenhum livro; o falso jogado e o lado trocado não sobem; o controle negativo fica em zero;
nenhuma página fica com a tokenização abaixo da base. As quatro páginas começam no meio da partida,
sem `1.` nem diagrama de raiz, e quase nada joga nelas: ali quem decide é a tokenização. A Nunn p237
dá 86/86 (eram 83/86 na rodada 15 da revisão da spec; a leitura melhorou desde então).
`tests/dados/estrutura/formas.json` traz as formas reais das duas páginas e as grafias da M-10.

**O que o usuário vê**, commit a commit (os 25 desvios da lista fechada, cada um com o seu teste):

1. **`e747c01`, a M-10.** Os sinais colados ao lance se leem certos: `Rxe4+-` é a vitória das
   brancas (`$18`) e não xeque, `Qe1+-+` é xeque e `$19`, `+/=`, `oo`, `N`, `Δ` e `1–0` viram o NAG
   e o resultado certos no PGN; o NAG de lado sai pelo replay, e o `?` de pergunta fica no texto.
2. **`bea0e4a`, a M-11.** O "Validar notação" e o PGN da janela principal leem o lance que a rede
   leu como ligadura (um box `♗x`). **`09da776`** conserta o modo: a M-11 partia o box em um
   símbolo por caractere dentro de `notacao.palavras_da_pagina`, que é pública, e o AbbyChessCraft
   (que conta um símbolo por box) montava `fifi` da ligadura `fi` — a suíte dele foi de 6 para 21
   falhas no `bea0e4a` (bissecção: `e747c01` passa) e volta às 6 com o box sendo um símbolo só,
   a figurina de dentro traduzida. Sobre os nove arquivos reais de `Box/` o `analisar` dá a mesma
   contagem antes da fase (`2451959`) e depois (5 lances legais na Aagaard GvA p12, 9 no Kasparov
   p108 com 1 corrigido, 4 no Petrosian); a contagem nas quatro páginas do corpus não se fez — os
   boxes da janela principal delas não ficam gravados.
3. **`0c73ee3`, a M-12 parte 1.** Num livro em português o editor joga `Cf3` como cavalo e `Dxd4`
   como dama, e em nenhum idioma a letra de peça desconhecida vira lance de peão: a `peca_bruta`,
   um mapa por idioma (en, pt, es, it, fr, de, nl), o idioma pelo **inventário de letras** (o
   resíduo `{R, B}` sai indeciso com o `MAPA_EN`; o livro de figurinas não é indeciso), a colocação
   de peças por prefixo de cor e o `idioma_local` da citação.
4. **`93446e9`, a parte 2.** A algébrica longa (`e2-e4`, `1. e2 – e4`, `Ng1-f3`, `e5xd6`) é um
   lance só, jogado pela casa de origem; `:` e `×` são captura; o número das negras em todas as
   formas; placar, decimal e ano deixam de abrir número; o lance tem fronteira (`g16` não vira
   `g1`); `♘ g8` é `lance_quebrado`, nunca jogado; `(D)` é o token `diagrama`; o número sem ponto
   (`1 ♖e1!`) vale no livro em que domina.
5. **`95cec2a`, a parte 3.** A promoção em quatro formas (`=X`, `X`, `(X)`, `/X`, com as letras do
   idioma), só na primeira e na última fila (`e4N` é `e4` com a novidade); o `e.p.`.
6. **`8b0c8d9`, a M-50.** Só o lance **ancorado** anda na linha do editor (o "Validar", a posição
   do cursor, os segmentos) e no PGN: a casa em prosa, o `/X`, o plano solto numa frase, o placar
   `0-0` e a ameaça (`threat of ...♗c3+`) ficam no comentário como texto; o cabeçalho
   `n. Nome – Nome` deixa de casar `3. Bd3 – Bc2`. De passagem, o PGN deixava sumir o texto da
   colocação (`W♔d1`) e do lance quebrado: agora ficam no comentário. A tabela de teoria não chega
   ao parágrafo de notação, e a regra das colunas numeradas fica sem caso.
7. **`33465c3`, a parte 4.** A descritiva (`P-K4`, `N-KB3`, `QPxB`, `P4R`, `C3BR`, `PDxB`) é
   reconhecida e fica fora da partida e do inventário; no PGN, no comentário.

**A paridade** só difere nas linhas marcadas: `tokens-11`, `-12`, `-19`, `lance_em_san-11`, `-16`,
`linha-11`, `-12` (M-12) e as da M-10, cada uma com o teste. **A do Kasparov** sai igual em todo
commit, mas prova pouco: dos 322 capítulos do EPUB nenhum tem parágrafo com estilo de notação, e o
"Validar" do editor sai vazio antes e depois. O efeito da M-50 sobre o Kasparov se mede pelo
replay estrito da régua sobre todo parágrafo, com e sem o filtro do lance ancorado: **5.883 →
6.028** jogados (o lance falso deixava de quebrar a linha); no Dvoretsky pela camada, **27.086 →
27.210**; dos que saíram, 77 e 92, todos os olhados são casa ou plano em prosa (`the d5-square`,
`by playing a2-a3`, `the threat is b5-b6`) ou o número espaçado pelo OCR do Kasparov
(`23 . . .`, que o tokenizador não lê); nas quatro páginas de referência nenhum jogado muda.

**A régua dos tokens (M-80)** no fim, contra a base: as quatro regras passam (`--comparar-com`
sai 0). Jogados pelo replay da régua: Kasparov 5.699 → **5.883**, Dvoretsky 22.211 → **27.086**;
falso jogado e lado trocado 0 em toda página; o controle negativo 0. Tokenização: Aagaard 73/77,
Nunn **75/75** (eram 86/86: a colocação `W♔d1` deixou de ser lance dos dois lados, e a fração não
cai), Yusupov p34 113/113, p47 42/42.

**L-12 por token**, a parte dos algébricos: nenhum token descritivo em 31.618 lances do Kasparov,
48.109 do Dvoretsky e nas quatro páginas (o teto é 1%). A parte positiva (≥ 95% dos tokens de uma
página descritiva anotada) espera a D-1: a página do Xadrez Básico que está em `Box/` é o sumário.

**L-02**: a rodada `benchmarks/rodadas/2026-12-05-013235` (`--linha conserto` contra a `-230532`)
sai com as predições iguais byte a byte (`730dbcf656b1…`), CER 0,91% como antes. **AbbyChessCraft**:
as mesmas 6 falhas da base (com o `09da776`). **A M-47**: todo teste que a spec nomeia para a
ME-03b existe (os 25 desvios, `::test_inventario_sem_replay`,
`::test_voto_da_predicao_igual_ao_da_referencia` e os quatro da M-50 em
`tests/test_estrutura_replay.py`).

### Registro da ME-04a

**Em andamento**: a árvore, o editor sobre ela e o relatório estão no master; faltam três coisas que
não são de código (abaixo). Os commits:

1. **`d403c8a`, a paridade de antes.** O `gravar_paridade.py --acrescentar` grava no `HEAD` `aee953e`
   20 casos novos, sem tocar nos da ME-03: 12 cenários da árvore (o diagrama na forma em que o
   editor o guarda, `w - - 0 1`; o lado errado depois de uma falha; os rótulos de ramo; o `(D)`; a
   hipótese; o `1.` sem delimitador; a fonte dentro da variante; a lacuna; o lema; o resultado no
   fim), 6 do `notacao.analisar` e 2 do `indice._partidas`.
2. **`42f247d`, M-49 e M-66.** `posicao_de_partida` (lado e número do primeiro número depois do
   diagrama, pulando a hipótese e o parêntese; roque inferido e anulado pelo texto; en passant pedido
   pelo lance seguinte; o tabuleiro do replay quando confere; `None` para o que não é posição) e o
   histórico do número que retrocede em dicionário, com a cópia sem a pilha (20 mil lances em até 3×
   um laço de `push_san`). No editor o diagrama ganha lado, roque e número, e o PGN o FEN completo.
3. **`b22ef51`, a árvore** (M-13, M-20, M-21), em `core/estrutura/arvore.py` — fora do `replay.py`,
   onde a §4.2 a punha, porque `import core.notacao` só pode carregar os tokens e o replay (M-29).
4. **`9bce749`, o `validar` do editor sobre a árvore** (M-82, primeira parte) e a proposta da M-21
   (só passa com os lances seguintes confirmando; o replay não segue sobre ela).
5. **`96e682e`, a posição do cursor sobre a árvore** (M-82, segunda parte), com a memória por
   capítulo da árvore e dos segmentos. Os segmentos continuam delimitando as partidas do editor
   (título, `1.`, diagrama que não bate) com as primitivas do núcleo: são a partição do PGN e do
   índice, e a árvore os segue.
6. **`d8008e3`, o relatório da M-73** (`scripts/medidas/relatorio_de_estrutura.py`), com as decisões
   arriscadas da árvore e a amostra por semente.
7. **o deste registro**: a régua de estrutura mede o motor (`medir_estrutura.py --motor`, os
   controles pareados), a partida `descritiva` (L-12), a posição nova pela primeira linha inteira e a
   invariante 21 no `CONTEXT.md`.
8. **a árvore conferida** (depois da ME-01): seis regras da árvore saídas dos exemplos abertos do
   gabarito — a retomada vence o desvio, a hipótese que falha fala de outra posição, a negação, o
   empate que não tira o item da alternativa, a casa solta que não esconde o fim da frase e o
   diagrama que decide o nó; os números estão no registro da ME-01 (a L-04 de novo: rendimento
   0,865 / 0,191 / 0,333, abandonado 9,0 / 29,2 / 32,1% de A).

**Paridade**: só diferem as linhas marcadas — M-49 (os três cenários de diagrama), M-20
(`numero_negras_e_57`, `lado_errado_depois_da_falha`, `lema_repetido`, `hipotese_e_but`,
`lacuna_de_lances`), M-21 (`letras_em_portugues`, sem o "talvez d4" para `Dxd4`) e M-13
(`rotulos_de_ramo`), cada uma com o teste; a do Kasparov, igual (ela não tem parágrafo de notação).

**L-04**, pela régua (o mesmo A da base; base e motor nas mesmas páginas — o Yusupov CE1 e a Nunn
pelo OCR de agora, 902 s e 1.276 s, que dá o mesmo A e o mesmo rendimento da base gravada):

| | Dvoretsky (camada) | Yusupov CE1 (OCR) | Nunn (OCR) |
|---|---|---|---|
| lances achados (A) | 46.125 | 12.068 | 31.184 |
| rendimento, base → motor | 0,589 → **0,759** | 0,154 → **0,183** | 0,231 → **0,314** |
| legalidade, base → motor | 0,854 → 0,966 | 0,647 → 0,809 | 0,636 → 0,833 |
| abandonado, % de A (teto = a base) | 31,1 → **17,0** | 75,5 → **30,3** | 61,6 → **34,8** |
| `nao_ancorado` ÷ A (teto 5%) | 0,40% | 0,65% | 1,85% |
| controle (A) pareado, detecção imediata (base / motor) | 943 / 949 de 1.040 | 60 / **59** de 64 | 193 / 199 de 228 |
| controle (A) pareado, em até 2 lances | 976 / 981 | 62 / 62 | 200 / 205 |
| controle (B) pareado, raiz errada aceita (base / motor) | 4 / **6** de 1.240 | 1 / 1 de 190 | 5 / 4 de 378 |
| empates; partidas | 754; 980 | 10; 168 | 88; 311 |

Os controles **pareados** usam as mesmas trocas e as mesmas raízes erradas que a base sorteou (a
amostra própria de cada um sai dos jogados dele, e o motor joga outros lances: as duas não se
comparam). Duas células ficam abaixo da base na comparação exata: no Yusupov, um lance a menos
detectado — o `3...c5` trocado por `3...c6`, os dois legais na posição do motor, que é a certa; a
base "detecta" porque estava em outra posição ali —, e no Dvoretsky, 6 raízes erradas aceitas
contra 4 (0,48% contra 0,32%; eram 9 antes da posição nova pedir a primeira linha inteira através
dos itens, e os que sobram são finais de rei e torre em que os 4 primeiros meios-lances jogam nas
duas posições). **O falso jogado** pede a árvore de referência (o gabarito da ME-01) e sai `null`, como
na base. A amostra de 30 abandonos (M-75) espera o julgamento.

**L-16**: no Dvoretsky, 4,1 s (7,6% dos 54,6 s do `extrair`; o teto é 10%) e 60 MB de pico; no
Yusupov e na Nunn, o motor com os dois controles leva 6 e 18 s contra 902 e 1.276 s de OCR (o teto é
1%: o motor sozinho é um terço disso). Para caber, o inventário tokeniza cada texto uma vez, a
árvore cada item uma vez, e o `lance_em_san` tem cache (de 27 s para 4 s no Dvoretsky).

**M-82**: no maior capítulo do Dvoretsky (2.980 blocos, todos de notação), 50 pontos: p95 de 9 ms
no `posicao_apos`, 9 ms no `diagrama_dos_lances`, 12 ms na `legenda_sugerida` (teto 200 ms); a
primeira chamada, que monta a árvore e os segmentos do capítulo, 2,3 s.

**L-12**, a parte da partida: nenhum lance achado em partida `descritiva` nos três algébricos (o teto
é 1%); a parte do Xadrez Básico (nenhuma `lance_ilegal`) espera a página anotada da D-1.

**M-73**: o relatório do Dvoretsky (camada), do Yusupov CE1 e da Nunn (OCR) fica em
`benchmarks/estrutura/relatorios/` (fora do git: leva o texto do livro); todas as partidas do PGN
voltam iguais pelo python-chess. As amostras congeladas (50 ramos e 20 partidas por semente, só com
SHA, página e partida) estão em `benchmarks/estrutura/amostra_m73_*.json`. **O julgamento é do
usuário** (ou da M-75 sem ele), com o intervalo de Wilson no registro.

**Falta, e não é de código**: (1) a ME-01, que o roadmap pôs antes da ME-03 e ficou para trás — sem o
gabarito do agente não há a "árvore conferida" nos 10 exemplos não trancados da M-74 nem o falso
jogado; (2) o julgamento da amostra da M-73 e dos 30 abandonos; (3) a decisão sobre as duas
células dos controles. **AbbyChessCraft**: as mesmas 6 falhas da base. **L-02**: no registro do fecho.

### Registro da ME-04b

**Fechada em 2026-12-05.** **Começou com a ME-04a `em andamento`**, por decisão do
usuário: a dependência dura da tabela pede a ME-04a fechada, e o que a segura é dele (a amostra da
M-73, os 30 abandonos, as duas células dos controles e o gabarito da ME-01); a ME-04b não usa nenhum
desses (mexe na junção entre páginas e na âncora).

**Limiares, escritos antes do "depois"** (este é o primeiro commit da fase; a suíte da base é a do
`8c17a1e`, 4.635 passed):

1. **L-02 no Dvoretsky inteiro pela camada** (`Dvoretsky's Endgame Manual 6ª Edição (2025).pdf`,
   SHA-256 `87dc42e2…f9179a`, 816 páginas): o IR da fachada de produção
   (`scripts/processar_editorial.py`, sem opção) no `8c17a1e` — SHA-256 `b6579773…648ca62c`, fora do
   git — contra o do commit da fase: o texto de toda página e de todo bloco igual, e o JSON diferindo
   **só** em `style.junctions` (o diff estrutural da M-18: carregar os dois, apagar essa chave,
   normalizar `metadata.source_path` e os carimbos de hora). As junções do IR são tantas quanto os
   parágrafos que `juntar_entre_paginas` juntou.
2. **L-02 na rodada do corpus** (`rodada_do_corpus.py --gravar-predicoes`): as predições das quatro
   páginas iguais às do `8c17a1e` (as quatro são páginas soltas: a junção não as toca por construção).
3. **p95 da M-82** ≤ 200 ms nas três ações do editor (a base é 9 / 9 / 12 ms, da ME-04a).
4. **AbbyChessCraft**: o mesmo conjunto de 6 falhas (o `Paragrafo` ganha um último campo com padrão,
   e o `ParagrafoExportado` dele herda dele; o texto `fim + " " + começo` e o
   `seguinte.blocos[0] is primeiro` da junção não mudam).
5. Os testes da M-19 e da M-44 (`tests/test_estrutura_ancora.py`) passam.

**Entregue** (o commit deste registro):

- **A junção entre páginas** (M-19): `juntar_entre_paginas` grava `Paragrafo.juncoes =
  [(deslocamento, página seguinte, len(texto))]` (último campo, com padrão), uma por parágrafo; o IR a
  leva em `style.junctions` só quando há, e a volta (`blocos_de_volta`) a repõe; `junctions` entra em
  `FAIXAS_DO_TEXTO` (o evento que muda o valor a tira, e o desfazer a repõe — o `before_metadata` só a
  guarda quando o bloco a tem: no primeiro "depois", todo evento de texto ia ao diário com
  `"junctions": None` a mais, e dois testes da ponte acusaram); `_bloco_revisado` zera a
  lista numa cópia nova (o `copy.copy` a compartilhava); `DERIVADOS_DO_METADATA = ("estrutura",)` faz
  o `_fundir_metadata` tirar `metadata.estrutura` quando o valor muda; `id_do_bloco` dá o id que o
  adapter usa (e o adapter passa a usá-lo).
- **A âncora** (M-19, M-44): `ItemDeTexto.juncoes`; o lance, o parêntese e o resultado ganham a
  página pela junção (`pagina_do_trecho`, que ignora a junção cujo comprimento não é o do texto) e o
  contexto **local** (`contexto_local`: as margens de 24 contadas no texto normalizado e o trecho à
  parte — normalizada a janela inteira, a que começava um caractere antes, com um espaço na ponta,
  dava o mesmo contexto, achado pelo teste); `relocalizar` acha a âncora no texto novo e devolve
  `None` (a `ancora_desatualizada`) quando o contexto some ou se repete. O id da suspeita não muda
  com uma edição longe do lance.
- **O intervalo** (M-44): `arvore_do_livro(..., intervalo_cortado=(começo, fim))`; a partida que a
  posição nova abre antes do primeiro delimitador de um pedido cortado no começo, e a que segue aberta
  no fim de um pedido cortado no fim, saem `parcial`/`fora_do_intervalo`; os lances sem raiz do começo
  ficam sem posição, sem suspeita.
- `tests/test_estrutura_ancora.py` (os nove da Verificação e o `test_id_do_bloco`).

**Medido** (os limiares acima):

1. **L-02 no Dvoretsky**: o IR do commit da fase contra o do `8c17a1e` (SHA-256 `b6579773…648ca62c`;
   o de depois, 39.151.210 bytes): pelo diff estrutural, **nenhum caminho difere fora de
   `style.junctions`** — nem carimbo de hora —, e os 10.475 blocos de texto são iguais. São **185
   junções**, cada uma com o comprimento igual ao do texto do bloco, um espaço antes do deslocamento
   e a página seguinte igual à do bloco mais um.
2. **L-02 no corpus**: as predições das quatro páginas são **byte a byte as mesmas** (SHA-256
   `730dbcf656b1…` antes e depois; rodadas `2026-12-05-135129` e `-135213`, fora do git).
3. **p95 da M-82**: 10 / 9 / 13 ms (`posicao_apos`, `diagrama_dos_lances`, `legenda_sugerida`; base
   9 / 9 / 12).
4. **AbbyChessCraft**: as mesmas 6 falhas (2.915 passed).
5. Os testes passam; a árvore é a mesma em dois processos com `PYTHONHASHSEED` 0 e 1. Numa das
   rodadas da suíte, o `test_replay_linear` (de tempo: o replay contra 3× um laço de `push_san` no
   mesmo processo) falhou sob carga e passou sozinho cinco vezes; a rodada seguinte, inteira, passou.

### Registro da ME-04c

**Fechada em 2026-12-05** (começou com a ME-04b fechada e a ME-04a ainda `em andamento`, pela mesma
decisão do usuário).

**Limiares, escritos antes do "depois"** (primeiro commit da fase; a suíte da base é a do `7d487be`,
4.646 passed):

1. **L-02 do `desligado`**: o IR do Dvoretsky inteiro pela camada, com a fachada de produção no modo
   padrão, igual byte a byte (depois de normalizar `metadata.source_path`) ao do `7d487be` — o padrão
   continua `desligado`, e ligar o motor é decisão do usuário.
2. **M-18 no `marcar`**: o mesmo IR no `marcar` contra o `desligado`, pelo diff estrutural (carregar os
   dois, apagar `style.chess_role` e `metadata.estrutura`, normalizar `metadata.source_path`,
   `json.dumps(sort_keys=True)`, comparar os bytes): **iguais**; o texto de toda página e de todo
   bloco, idêntico; nenhuma medida de execução no IR; o `PIPELINE_VERSION` não muda.
3. **L-16**: o `estruturar` no Dvoretsky ≤ 10% do tempo do `extrair` (a ME-04a mediu a árvore em 4,1 s
   contra 54,6 s, 7,6%); a `estrutura_do_documento` do IR reaberto medida no mesmo livro.
4. **p95 da M-82** ≤ 200 ms (base 10 / 9 / 13 ms, da ME-04b).
5. **AbbyChessCraft**: o mesmo conjunto de 6 falhas.
6. Um IR gravado com as chaves novas abre no código de antes (teste, para o desfazer); os testes da
   M-18, M-39, M-65 e M-81 (`tests/test_estrutura_modo.py`) passam.

**Entregue** (o commit deste registro):

- **`estruturar(itens, *, idioma, modo, cancelar, progresso)`** (`core/estrutura/motor.py`): a
  `EstruturaDoLivro` com as partidas, as suspeitas, as contagens e a **marca de estrutura** de cada
  item, pela árvore (§4.6c (b), (c)): o título é `titulo`; o parágrafo que cria nó é `principal` (na
  profundidade 0) ou `variante`, e `misto` quando a prosa passa da metade das palavras (contadas no
  próprio percurso da árvore); o que não cria nó é `comentario`. Os modos desta fase são `desligado`
  (o padrão) e `marcar`. `VERSAO_DA_ESTRUTURA = 1`, `MarcaDeEstrutura` e `EstruturaDoLivro` em
  `modelo.py`.
- **O adaptador do leitor** (`core/estrutura/da_pagina.py`): `PaginaExtraida` → itens, com a chave
  `(número, ordem)` de cada um, a junção da ME-04b e sem o parágrafo com `papel` (M-45).
- **A fachada** (`_process_legacy`): com `ProcessOptions.motor_de_estrutura = "marcar"`, chama o
  `estruturar` uma vez, sobre a lista inteira de páginas, e grava em cada bloco
  `metadata["estrutura"]` (com a versão) e a projeção `style["chess_role"]` (`gravar_estrutura`,
  `projecao_da_marca`); o caminho por página fica `desligado`. **O motor nunca derruba a exportação**
  (M-65): o `Cancelled` passa; qualquer outra exceção vira o `desligado` efetivo, com WARNING, e o
  documento sai igual ao do `desligado`; o erro num item deixa a partida dele `parcial`/`erro_interno`
  e as outras seguem; o `cancelar` se chama a cada item e a cada partida, sempre fora da guarda do
  núcleo (o núcleo não importa o `Cancelled`, M-29).
- **As preferências**: a chave `motor_de_estrutura` (`desligado` de padrão; valor desconhecido vira
  `desligado` com WARNING, `modo_do_motor`), que a janela passa à fachada no "Exportar → Documento
  editorial"; o `scripts/processar_editorial.py` ganha `--motor-de-estrutura`.
- **O documento reaberto** (M-81): `estrutura_do_documento(doc)`, dos blocos de volta (o valor
  revisado, sem os rejeitados) aos itens e ao `estruturar`, memoizada pela versão, o modo, o idioma e
  o SHA de cada valor. **Quem a chama no `BackgroundTask` ao abrir a fila e ao exportar** são as fases
  que consomem a estrutura reaberta (a fila do motor, M-42, na ME-08b; o PGN, na ME-09): aqui ela
  não tem consumidor ainda.
- **Os derivados**: `style.chess_role` sai quando o valor muda (`DERIVADOS_DO_ESTILO`), como a
  `metadata.estrutura` da ME-04b; a volta ao `Paragrafo` nunca os leva.
- **O L-16 pediu dois cortes**: a árvore reaproveita os tokens que o inventário de letras já fez
  (iguais aos dela nos 18.789 textos dos três livros, e por teste), e o `_prosa` testa os marcadores
  por conjunto; a marca conta a prosa no percurso, sem tokenizar o item de novo.
- O `tests/test_estrutura_pura.py` aceitava o `core.pagina` no adaptador só na forma `import
  core.pagina`: o `from core.pagina import Paragrafo` dava o nome `core.pagina.Paragrafo`, e a
  comparação era exata. Agora aceita o módulo e o que vem dele, como faz com os permitidos.
- `CONTEXT.md`: as invariantes 22 e 24 e os termos "Estrutura do livro" e "Marca de estrutura".

**Medido** (os limiares acima):

1. **L-02 do `desligado`**: o IR do Dvoretsky inteiro (816 páginas) no modo padrão é **byte a byte o
   do `7d487be`** (normalizada a origem).
2. **M-18 no `marcar`**: sem `style.chess_role` e `metadata.estrutura`, o IR do `marcar` é **byte a
   byte o do `desligado`**; nenhuma medida de execução no IR; o `PIPELINE_VERSION` continua
   `editorial-pipeline/v4`. As marcas: 4.481 `comentario`, 2.396 `principal`, 1.668 `misto`, 1.081
   `variante`, 849 `titulo` (10.475 blocos), e a `chess_role` é a função em todos. As predições das
   quatro páginas do corpus são as do `7d487be` (SHA-256 `730dbcf656b1…`).
3. **L-16**: no Dvoretsky pela camada, o `estruturar` leva **5,16 s contra 56,5 s do `extrair`
   (9,1%; o teto é 10%)**, com 102 MB de pico; antes dos dois cortes, 6,79 s (11,9%) — a árvore tinha
   ficado mais cara com as regras da árvore conferida (a busca do nó do diagrama, a última linha
   jogada) e com o contexto local da ME-04b. A `estrutura_do_documento` do IR reaberto leva 5,98 s, e
   a da memória 0,75 s (o SHA de cada valor, com o PNG do diagrama); **a estrutura reaberta é a que a
   fachada gravou**: as 10.475 marcas iguais.
4. **p95 da M-82**: 12 / 10 / 13 ms (base 10 / 9 / 13).
5. **AbbyChessCraft**: as mesmas 6 falhas (2.915 passed).
6. Os testes passam, inclusive o do IR gravado com as chaves novas, que valida e volta ao leitor
   sem elas.

### Registro da ME-05a

**Fechada em 2026-12-05** (começou com a ME-04c fechada; a ME-04a segue `em andamento` pela decisão do
usuário).

**Limiares, escritos antes do "depois"** (primeiro commit da fase; a suíte da base é a do `caceaa0`,
4.662 passed):

1. **L-02 do `desligado`**: o IR do Dvoretsky inteiro no modo padrão igual byte a byte (com a origem
   normalizada) ao do `caceaa0` — sem `value["candidate"]` em figura nenhuma: a candidata só existe com
   o motor ligado.
2. **L-02 do `marcar`**: contra o IR do `marcar` do `caceaa0`, o texto de todo bloco e o FEN de toda
   figura aceita iguais; o JSON difere **só** em `value["candidate"]` das figuras (a candidata só se
   acrescenta).
3. **A cobertura das top-2**: nos 346 tabuleiros do split `test` da F8.4 (na máquina, fora do git), a
   fração das casas lidas erradas em que a peça certa está entre as duas mais prováveis da candidata —
   medida e registrada; não há limiar de aceite (é a matéria-prima da ME-05b, que a usa).
4. **p95 da M-82** ≤ 200 ms (base 12 / 10 / 13 ms, da ME-04c).
5. **AbbyChessCraft**: o mesmo conjunto de 6 falhas (a `Figura` ganha um último campo com padrão).
6. Os testes da M-57 (`tests/test_estrutura_ligacao.py`) passam.

**Entregue** (o commit deste registro):

- **`LeituraCandidata`** (`core/pagina.py`, frozen): o FEN lido antes do porteiro, as `alternativas`
  — 64 entradas de a8 a h1 nas coordenadas do tabuleiro (a orientação do livro já desfeita), cada
  uma `(classe, probabilidade, classe, probabilidade)` em `uint8`, com a classe em
  `CLASSES_DA_CANDIDATA` (as doze peças e a vazia) ou `CLASSE_DESCONHECIDA` —, as casas que o
  árbitro trocou e o motivo do porteiro; `para_dict`/`de_dict` e `top2(casa)`.
  `Figura.leitura_candidata` (último campo, `None` de padrão) e `ORIGENS_DO_LADO` (legenda,
  convenção, legalidade, lance, usuário — os valores que o código já grava).
- **`diagrama.ler(..., candidatas=True)`** guarda em `Leitura.alternativas` as duas classes mais
  prováveis de cada casa, **da mesma passada**: a rede de peças roda, no mesmo lote das casas
  ocupadas, também sobre as lidas vazias com a ocupação abaixo do piso do porteiro; a probabilidade
  de cada peça é a de haver peça vezes a da rede de peças, a da vazia é a de não haver peça; na casa
  vazia firme a segunda leitura fica desconhecida. A leitura em si (as casas, o árbitro, o FEN) não
  muda. `diagrama.candidata(leitura, motivo)` monta a `LeituraCandidata`.
- **O leitor**: `livro.extrair(..., leitura_candidata=True)` e `pdf_nativo.extrair(...)` (o
  tabuleiro em imagem da camada) põem a candidata na figura desenhada **e na que o porteiro mandou
  para o recorte**; no recorte que o usuário escolheu, o tabuleiro se lê só para ela. O
  `ExtratorDeLivro` da fachada pede a candidata quando o motor de estrutura não está `desligado`;
  desligado, nada se calcula e nada muda.
- **O IR**: `value["candidate"]` só quando a figura a tem, e `_figura_do_valor` a devolve à `Figura`
  (o documento reaberto não a perde).
- `tests/test_estrutura_ligacao.py` (os quatro da M-57), com as duas redes trocadas por dublês: o
  teste diz qual casa é duvidosa e o que a rede de peças diria.

**Medido** (os limiares acima):

1. **L-02 do `desligado`**: o IR do Dvoretsky inteiro é byte a byte o do `caceaa0`, sem candidata
   nenhuma.
2. **L-02 do `marcar`**: no Dvoretsky, o IR do `marcar` é byte a byte o do `caceaa0` — e **sem
   candidata**: os diagramas dele saem da fonte da camada, sem rede, e a candidata só existe onde a
   rede lê. Por isso a conferência no livro real foi também no **Yusupov CE1 pelo OCR** (páginas
   30–34, `--sem-cache`): os 17 diagramas saem com a candidata de 64 casas, todos desenhados, com a
   posição da candidata igual à do FEN aceito (o lado da candidata é o da convenção; o da legenda
   está no FEN da figura), e o IR do `marcar`, sem a candidata, `chess_role` e `estrutura`, é byte a
   byte o do `desligado`.
3. **A cobertura das top-2** nos 346 tabuleiros do split `test` da F8.4: 24 tabuleiros lidos errados
   (30 barrados pelo porteiro), **117 casas erradas**, das quais **27 (23,1%) têm a peça certa entre
   as duas da candidata** (8 já na primeira); 115 das 117 estão nos tabuleiros que o porteiro barra
   (26 cobertas), e 2 nos aceitos (1 coberta); 28 das 117 ficam abaixo do piso de 0,98. A cobertura
   é baixa porque as casas erradas se concentram em poucos tabuleiros que erram por inteiro (o
   tabuleiro deslocado, a orientação), onde a segunda leitura da casa não ajuda: é o dado que a
   ME-05b (o resgate pelo replay, M-58) tem de levar em conta.
4. **p95 da M-82**: 11 / 11 / 14 ms (base 12 / 10 / 13).
5. **AbbyChessCraft**: as mesmas 6 falhas (2.915 passed).
6. Os testes passam.

### Registro da ME-05b

**Fechada em 2026-12-08**, pela L-16, a última que faltava (abaixo, "A L-16 medida"). Começou em
2026-12-05, com a ME-05a fechada; a ME-04a segue `em andamento` pela decisão do usuário.

**Antes: a contagem da M-58 no Yusupov.** Dos 9 diagramas que o porteiro barrou no Yusupov CE1
inteiro (pelo OCR, as páginas da base), lidos do recorte com a candidata da ME-05a, **nenhum** tem o
`board_fen` igual a alguma das 2.159 posições da árvore do motor no livro — um teto mais largo que a
condição da M-58, que ainda pede a raiz aprovada e todos os lances `jogado_lido`. Com ≤ 1, a **M-58
fecha `transferida`** sem implementar (PD-29 no `ROADMAP_PENDENCIAS.md`); a injeção ♗↔♘, que mede a
M-58, sai junto. Sete dos 9 são diagramas de exercício sem lance depois (o Yusupov é livro de
exercícios: na base, nenhuma das 531 figuras com FEN conferia com o replay).

**Limiares, escritos antes do "depois"** (primeiro commit da fase; a suíte da base é a do `b9034df`,
4.666 passed):

1. **L-05 no Dvoretsky pela camada**, com o oráculo independente da spec: nas **387** figuras que
   continuam o número de antes, **`confere` ≥ 368** (95%; a base dá 84); `difere` **do motor** ≤ 2, o do
   livro listado à parte; os não-`confere` repartidos por motivo; nenhuma das 84 que a base dá
   `confere` vira `difere`.
2. **M-23 nos 1.273 FEN do Dvoretsky girados 180°**: **zero sugestões falsas** (no FEN sem giro,
   qualquer sugestão; no girado, a hipótese errada), registradas com o teto da regra de três (3/N, N
   as figuras com 2 meios-lances); o recall da sugestão, descritivo.
3. **Paridade de lado (M-24)** com os conjuntos versionados: `lados_dvoretsky.json` (1.235 legendas,
   1.112 com lance numerado depois, 1.085 concordam, 27 discordam) e `lados_yusupov.json` (33 / 9 / 7
   / 2); o motor não escreve na `Figura`.
4. **L-16** com a ligação ligada: o `estruturar` no Dvoretsky ≤ 10% do `extrair` (base 9,1%).
5. **p95 da M-82** ≤ 200 ms (base 11 / 11 / 14 ms).
6. **L-02**: o IR do Dvoretsky, `desligado` e `marcar`, igual ao do `b9034df` (a ligação vive na
   `EstruturaDoLivro`; o IR não a leva nesta fase).
7. **A amostra de 20 `difere` do Yusupov**, classificada (leitura do diagrama / do texto / posição
   fora da partida / erro do livro) — descritiva.
8. **AbbyChessCraft**: o mesmo conjunto de 6 falhas.

**Progresso** (o segundo commit da fase; ela segue `em andamento`):

- **`core/estrutura/ligacao.py`** (`ligar`): os seis vereditos da M-22 sobre a janela que a árvore
  grava em cada figura (o ponto, o último lance do texto e até 4 meios-lances antes de cada um, as
  variantes abertas, os `(D)` da partida), mais o nó que a regra "o diagrama decide o nó" achou e a
  igualdade exata das 64 casas com qualquer nó da partida corrente; o `diagrama_difere` só com a peça
  do replay entre as duas leituras da candidata (ME-05a); as 4 hipóteses da M-23 e a precedência do
  lado da M-24, com a legalidade filtrando, o `usuario` fora da disputa e os sinais impressos de
  outros idiomas ("Weiß am Zug") só sugerindo. A `EstruturaDoLivro.ligacoes` e as três suspeitas
  (`diagrama_difere`, `orientacao_sugerida`, `lado_sugerido`); nada escreve na `Figura`.
- **A árvore**, pelo que a L-05 mostrou: o empate (o número que casa na alternativa e na principal)
  se desempata **pelos lances seguintes da mesma linha**, achados pela posição no parágrafo, antes das
  exceções do item ("In the game, he played 1.♖e1?" e depois "1...♖e7!"; a refutação no meio do
  parágrafo e a volta à principal); o número sem lugar na partida corrente **volta à partida anterior**
  aberta depois do mesmo delimitador, quando ele e o lance seguinte jogam lá ("And now, for the
  solution. 1.♘a1!!"). Para o L-16: a posição de cada nó calculada uma vez, a máscara das casas
  ocupadas antes do `board_fen`, os tokens da árvore reaproveitados pela ligação, o movimento guardado
  durante o lance; depois da L-05, com a saída idêntica (as cinco partes da `EstruturaDoLivro` do
  Dvoretsky comparadas com as do `HEAD`): o alcance e a linha jogados num tabuleiro só, o SAN do nó pelo
  `san_and_push`, o lance resolvido guardado pela posição e pelo texto durante a árvore (32% das
  perguntas se repetem: o alcance de um empate refaz 7 dos 8 meios-lances do anterior) e a máscara das
  casas ocupadas lida do texto do FEN — de 6,2 s para 5,7 s no melhor de três. Medidos e recusados: a
  recusa antecipada do lance de peça que não alcança a casa (o custo nos lances legais passa o ganho) e o
  prefixo dos primeiros caracteres no padrão do tokenizador (as letras de coluna estão em toda parte).
  O que sobra é do `python-chess` (o `parse_san`, o SAN e o `push`, ~50 µs por lance, 2,3 s nos 46 mil
  lances) e do padrão do tokenizador (0,5 s).

**Medido até aqui** (Dvoretsky pela camada; o `HEAD` `b9034df` é a base):

| | antes | agora | limiar |
|---|---|---|---|
| L-05: `confere` nas 387 que continuam o número | 84 (base) | **368** (95,1%) | ≥ 368 — passa |
| L-05: `difere` do motor; as 84 da base que viram `difere` | — | 0; 0 | ≤ 2; 0 |
| L-05: os não-`confere` | — | 14 `posicao_nova`, 5 `sem_lance` | — |
| M-23: sugestões falsas nos 695 com 2 meios-lances (sem giro / girados) | — | **0 / 0** (teto 3/695 = 0,43%) | 0 — passa |
| M-23: recall da orientação nos girados | — | 81,0% (563) | descritivo |
| L-16: `estruturar` ÷ `extrair` | 9,1% | 10,7–11,6% (5,8–6,3 s / 54 s; duas rodadas do script); **9,78%** depois dos cortes da L-16 retomada (a mediana de três rodadas) | ≤ 10% — **passa** (2026-12-08) |
| lances jogados; abandonados; `lance_ilegal`; `xeque_nao_confere` | 39.758; 4.220; 838; 21 | 42.794; 1.767; 473; 18 | — |

Os 10 exemplos abertos do gabarito continuam exatos. Os não-`confere` da L-05 foram casos de árvore,
um de cada jeito (o texto que volta à principal depois de uma refutação, a linha abandonada antes do
diagrama, o exercício que retoma o de antes); cada regra nova pegou de 1 a 11, e a L-05 chegou ao piso
nos commits `fa6d144`, `49f1aa5` e no seguinte: a série de ramos rotulados, o número que avança depois
do lema, o lance ruim que fecha o item, a volta à partida anterior quando a linha só anda nela, o lado
da legenda contra o do plano, o `)` com pontuação que fecha o parêntese do item anterior, a hipótese
que jogou fechada no parágrafo que fechou a frase, a negação presa ao parêntese e os planos (`...b7-b6`
sem número, o lance depois do Δ) fora da linha. Dos 19 que restam, uma parte é posição hipotética que o
livro só descreve ("let's move the black king to d3"), e outra tem a árvore perdida desde a raiz de um
exercício. Medida e recusada: o empate a favor do desvio `!` contra o `?` da principal (L-05 344).

**O Yusupov CE1 inteiro** pela fachada com o motor ligado (`processar_editorial.py --motor-de-estrutura
marcar`, 264 páginas): a contagem da M-58 pelo script do repositório (`scripts/medidas/contar_resgate.py`)
dá o mesmo — **9 barrados, nenhum casando** com as 2.634 posições da árvore de agora. A ligação: 15
`confere` (a base dava 0), 14 `posicao_nova`, 6 `indeciso`, 496 `sem_lance`, e **nenhum `difere`** —
a amostra de 20 `difere` da M-22 não tem de onde sair: pelas regras da M-22 (os 2 meios-lances
seguintes jogando nos dois tabuleiros, a peça do replay entre as duas leituras), o livro não tem
nenhum; a base, que chamava de `difere` todo diagrama diferente do replay, dava 51. Três
`lado_sugerido`. **AbbyChessCraft**: as mesmas 6 falhas.

**Os outros limiares** (no `4044d75`, com o código desta fase):

- **Paridade de lado (M-24)**, pelo `scripts/medidas/paridade_de_lado.py` (o livro lido pelo mesmo
  caminho do conjunto, o `estruturar` em `marcar`, figura por figura pela página e pela ordem na
  página): **Dvoretsky** (camada, o livro inteiro, SHA-256 `87dc42e2…f9179a`) — 1.235 de 1.235
  ligadas com o lado da legenda, as 27 que o conjunto dá como "discordam" (o primeiro lance é de uma
  hipótese do outro lado) também com o da legenda, nenhum `lado_sugerido` contra ela, nenhuma `Figura`
  mudada pelo motor; **Yusupov CE1** (OCR, p. 30–45, `086ac316…e73b`) — 33 de 33, as 2 discordantes
  com o da legenda, nenhum `lado_sugerido`, nenhuma figura mudada. **Paridade exata: passa.**
- **L-02** contra os IR do `b9034df` (os da ME-05a, `scripts/processar_editorial.py`): o
  **`desligado`** igual, fora o `metadata.source_path` (a pasta de saída); o **`marcar`** com o texto
  dos 10.475 blocos e o FEN de toda figura iguais, e o JSON diferente só nos campos derivados da
  marca — `metadata.estrutura` (`partida` em 1.838 blocos, `funcao` em 1.756, `confianca` em 1.608,
  `profundidade` em 1.017) e `style.chess_role` (1.756) —, que são as regras da árvore desta fase (as
  da L-05) mudando a função de parágrafos; a ligação não entra no IR. **Passa** no texto e no FEN; as
  marcas mudam de propósito, como na ME-04c.
- **p95 da M-82**: 10 / 11 / 18 ms (`posicao_apos`, `diagrama_dos_lances`, `legenda_sugerida`, no
  maior capítulo do Dvoretsky; base 11 / 11 / 14). **Passa.**
- **O termo "Ligação de diagrama"** no `CONTEXT.md`.

**Falta**: só o L-16 (0,5 a 0,9 s; acima). O que sobra no `estruturar` é o custo de cada lance
(resolver o texto, o SAN, o `push`) e a tokenização do livro; cortar trabalho por lance foi medido e
não rende sem mudar a saída: só ~500 dos 42.794 lances caem num nó que já existe, o empate jogado em
passo poupa 20% dos passos dele (~0,1 s), e o empate com 4 ou 3 meios-lances em vez de 8 derruba a L-05
para 367.

**A L-16 retomada** (2026-12-08; escrito antes de mexer no código). O instrumento passa a ser um script
do repositório, `scripts/medidas/medir_orcamento_do_motor.py`, e não mais os scripts de sessão:

- ele faz o `extrair` do Dvoretsky uma vez;
- roda o `estruturar` em `marcar` três vezes sobre os itens dele, e vale o melhor;
- mede o pico do `tracemalloc` numa passada à parte;
- e tira o SHA-256 de uma forma canônica da `EstruturaDoLivro` inteira (os dicionários e os conjuntos
  ordenados).

A máquina é a do usuário, com o trabalho dele aberto (o AbbyChessCraft e a suíte de outro projeto), e
uma rodada sob carga deu 14,4%. Por isso a decisão é pela **mediana de três rodadas**, cada uma num
processo.

- **Base**, no `HEAD` `d2f5ed9`:
  - as três rodadas deram 11,14%, 14,44% e 11,55% (6,11 s / 54,8 s; 9,12 s / 63,2 s; 6,11 s / 52,9 s);
    a **mediana é 11,55%**;
  - pico de 143,1 MB;
  - SHA `fc40a7d7…24895e04c`, com 826 partidas, 553 suspeitas e 42.794 lances jogados.
- **Limiar**: o da spec, sem mudança. A mediana tem de ficar ≤ 10,0% e o pico ≤ 150 MB.
- **L-02**: o SHA tem de ser igual ao da base. Um corte que muda a saída é recusado, por menor que seja
  a mudança.
- **O que se corta**: primeiro, o trabalho que cresce com o quadrado do parágrafo:
  - a lista dos lances seguintes, refeita a cada lance, que só serve à proposta do lance ilegal;
  - o começo da frase, procurado desde o início do texto a cada `?` colado a um lance;
  - o prefixo do texto, copiado a cada lance na ancoragem sem os planos.

  Depois, o que mais o perfil apontar, sem mudar regra nenhuma.
- Se a mediana não passar com a saída idêntica, a ME-05b segue `em andamento` pela L-16, com o número
  novo.

**A L-16 medida** (2026-12-08, com o código deste registro). Os cortes, todos sem mudar a saída:

- **O coletor de ciclos fica desligado enquanto o motor roda** (`motor.sem_coletor_de_ciclos`, que o
  devolve como o achou, também no cancelamento e no erro):
  - a árvore guarda dezenas de milhares de nós, tabuleiros e lances vivos até o fim, e cada coleta
    completa percorria todos eles e os itens do livro;
  - eram 4 coletas e 0,55–0,63 s por `estruturar`, sem nada para recolher;
  - o pico do `tracemalloc` é o mesmo com o coletor e sem ele, 139,0 MB.
- **O `parse_san` sem a mensagem de erro** (`replay._parse_san`):
  - o do `python-chess` monta o FEN inteiro a cada recusa, e eram 5.929 recusas (0,2 s);
  - o caminho comum se refaz como o dele;
  - o roque, a casa de origem inteira e o que não tem a forma do SAN continuam indo a ele.
- **O SAN do lance jogado** (`replay.san_e_push`): os lances legais da desambiguação só se geram quando
  outra peça do mesmo tipo ataca a casa. O custo por lance cai de 17,6 µs para 14,0 µs.
- **O empate em passo** (`_quem_alcanca_mais`): os dois alcances andam juntos e param no primeiro
  meio-lance que decide.
- **O tokenizador** escolhe o ramo pelo último grupo que casou e acha os fins de frase do `?` uma vez
  por texto. As duas passadas do banco de prova pelos 9.625 textos do livro (a do inventário e a do
  mapa em português) caem de 1,36 s para 1,25 s, com os mesmos 194.052 tokens.
- **Os três cortes quadráticos do pré-registro**, mais o `Lance` reaproveitado na saída quando nada muda
  nele, deram juntos só 0,1 s: o perfil por amostragem inflava esse peso.

Dois testes comparam as réplicas com o `python-chess`:

- o `parse_san`, em 49.947 pares de posição e lance (18.449 recusas e 75 ambíguos);
- o SAN e o tabuleiro depois do lance, em 4.749 lances, com o mate e o xeque descoberto.

Os dois pegam os erros plantados: a coluna da captura de peão, o ambíguo, a promoção, a fileira da
desambiguação, o mate e a cor do filtro. Só a exceção do rei na desambiguação escapa: ela só vale com
dois reis da mesma cor, que o jogo legal não tem, e fica por defesa. Uma troca do `python-chess` em
`constraints.txt` que mude a regra quebra nos dois.

| rodada | `extrair` | `estruturar` (melhor de 3) | fração |
|---|---|---|---|
| 1 | 54,06 s | 5,19 s | 9,60% |
| 2 | 53,87 s | 5,53 s | 10,27% |
| 3 | 53,41 s | 5,22 s | 9,78% |

- **L-16: a mediana é 9,78%, dentro do teto de 10,0%. Passa.**
- O pico ficou em 137,3 MB (a base tinha 143,1; o teto é 150).
- **L-02**: o SHA saiu `fc40a7d7…24895e04c` nas três rodadas, igual ao da base. São as mesmas 826
  partidas, 553 suspeitas e 42.794 lances jogados.
- **A folga é pequena**: uma das três rodadas passou do teto. Na mesma máquina, o `estruturar` foi de
  5,96–5,98 s no `HEAD` para 5,22–5,25 s (12% a menos). As fases que medem a L-16 como descritiva a
  verão de perto.
- **Uma rodada correu antes do commit do pré-registro, por engano**: um `estruturar` só, sobre os itens
  guardados, depois de o pré-registro estar escrito. Deu 5,97 s, com a suíte rodando ao lado, e o SHA
  igual. Nada no pré-registro mudou depois dela.
- **AbbyChessCraft**: as mesmas 6 falhas (2.915 passed).

**A ME-05b fecha**: os limiares 1 a 8 passaram — a L-05, a M-23, a paridade de lado, a L-16, o p95, a
L-02, a amostra do Yusupov (descritiva) e o AbbyChessCraft.

### Registro da ME-06

**Em andamento** (começou em 2026-12-06 com a ME-05b `em andamento` só pela L-16, por decisão do
usuário — "Continua com as implementações" —, como a ME-04b começou com a ME-04a aberta; a ME-04a
segue `em andamento` pela decisão anterior).

**A base** é o `fc9d9b1`, que tem o núcleo do `4044d75` (o diff entre os dois não toca `core`, `ui`
nem `config`): os IR do Dvoretsky inteiro pela camada em `desligado` e em `marcar` gravados na ME-05b
servem de base da L-02. **A função de parágrafo nos 10 exemplos abertos da M-74** (o gabarito do agente,
`benchmarks/estrutura/gabarito_do_agente/`), com o motor da base: 55 de 73 parágrafos com a função do
gabarito, **macro-F1 0,608** sobre as classes do gabarito — `principal` 0,923, `variante` 0,941, `misto`
0,737, `comentario` 0,714, `""` 0,333 (8 das 10 legendas do diagrama, "16-46 W?", saem `comentario`; o
manual, §4.6c (f), não dá função à marca da legenda), `cabecalho_partida` 0 (os 3 — "K.Behting 1906",
"1/12. R.Réti 1929", "11/6. Moiseev-Botvinnik, USSR…" — saem `comentario` ou `misto`).

**Limiares, escritos antes do "depois"** (primeiro commit da fase; a suíte da base é a do `fc9d9b1`,
4.703 passed):

1. **Os testes** nomeados na Verificação da M-14, da M-15, da M-16, da M-17 e da M-45 passam [CI].
2. **M-15**: os limiares de recuo e de corpo se calibram nos **10 exemplos abertos** da M-74 e se
   congelam por SHA num arquivo versionado **antes** de abrir os trancados; a medida nos abertos é a da
   calibração, descritiva (a base, 0,608, está acima), e não conta como ganho.
3. **L-19** nos **10 trancados** da M-74: o macro-F1 das funções da ME-06 **> o da ME-04a − 0,05** (o δ
   da spec), pelo `julgamento.py --medir-trancadas`, que ganha nesta fase o macro-F1 ao lado da árvore
   (só agregados). Os trancados ainda não existem (a ME-01 espera o sal e a chave do usuário): sem eles,
   a L-19 fica **pendente**, e a fase não fecha.
4. **M-73**: a amostra de 50 ramos e 20 partidas, com as âncoras congeladas na ME-04a, julgada às cegas
   pelo usuário — "não piora" (os discordantes com Wilson). Pendente do usuário, como na ME-04a.
5. **M-17 no Yusupov CE1**: precisão e recall dos pares exercício ↔ solução sobre a **população toda**
   (os números de exercício e de solução se enumeram inteiros), conferidos pela solução legal a partir
   do FEN do exercício, com o intervalo de Wilson — descritiva.
6. **M-16 no Dvoretsky inteiro**: **nenhum** campo de cabeçalho sem âncora no texto (invariante 23).
7. **L-02** contra os IR da base: o texto de todo bloco e o FEN de toda figura iguais; no `desligado`, a
   única diferença é o `style["typography"]` novo da M-14; no `marcar`, além dele, só os campos
   derivados da marca (`metadata.estrutura`, `style.chess_role`); a exportação não lê o `typography`
   (o EPUB e o DOCX do Dvoretsky iguais aos da base); a rodada do corpus com as predições iguais.
8. **p95 da M-82** ≤ 200 ms (base 10 / 11 / 18 ms).
9. **AbbyChessCraft**: o mesmo conjunto de 6 falhas, com o `ParagrafoExportado` montando com os campos
   novos do `Paragrafo` (M-14).
10. **A invariante 23** (a parte da âncora) no `CONTEXT.md`.
11. **L-16**, descritiva aqui (o teto é da ME-05b, que fica `em andamento` por ele; base 10,7–11,6%).

**Correção da base** (antes de qualquer "depois"): o 0,608 acima casava o parágrafo do gabarito pelo
índice do bloco, e quatro deles caíam no bloco errado; casado pelo SHA do texto (como o
`julgamento.py` casa), o motor do `fc9d9b1` dá **52 de 73, macro-F1 0,519**. É a medida da
calibração, não um limiar.

**Progresso** (os commits da fase; ela segue `em andamento`):

- **M-14** (`b375ed8`): o `Paragrafo` ganha `corpo` (pontos), `recuo` (corpos, a partir da margem da
  coluna) e `fonte` (sem o prefixo de subconjunto), por último e com padrão; o `_paragrafos` da camada
  os preenche pela primeira linha; a junção conserva os de antes; o IR leva `style["typography"]`
  (`size`, `indent`, `font`) só quando há, e a volta os repõe.
- **M-45**: o teste fixa o que o adaptador já fazia (o parágrafo com `papel` não entra no motor).
- **M-15** (`core/estrutura/funcoes.py`): a legenda do diagrama ("16-46 W?") não tem marca (§4.6c
  (f)); o cabeçalho de partida vence a função da árvore e o título. A tipografia só vale na camada:
  o parágrafo com campos de cabeçalho é `cabecalho_partida` quando abre em negrito ou tem recuo ≥
  `RECUO_DE_DESTAQUE`; no OCR e no editor, só com os dois jogadores e nada mais no parágrafo. **Os
  limiares congelados** em `benchmarks/estrutura/limiares_m15.json` (SHA-256 `7184131b…374462`),
  calibrados nos 10 abertos antes de abrir os trancados: recuo de destaque 2,0 corpos (os parágrafos
  comuns vão de −0,27 a 0,76; o cabeçalho centrado, 4,9); nenhuma regra por corpo (14,56 pt em todo
  parágrafo dos abertos).
- **M-16** (`cabecalho.campos`): a gramática de campos, cada um com a âncora no texto — os jogadores
  com iniciais antes ou depois, o rating, o ECO, o resultado, o evento ou o lugar e o ano, o autor e
  o ano do estudo; nada do meio da prosa nem de dentro de parêntese; um lado só não sai; as aberturas
  com nome de gente ficam fora. O motor dá os campos à partida que começa logo depois do cabeçalho
  (`PartidaDoLivro.cabecalho`, `confirmado` falso), e o cabeçalho em duas linhas ("Spielmann –
  Duras" / "Karlsbad 1907") é um só. "Game 12" delimita (M-20 (d)). A chave do jogador fica no
  editor, pela tabela `core/dados/grafias_de_jogadores.json` (40 jogadores): "Polgar" sem inicial
  não tem chave, "Gukesh" é prenome; o `JOGADORES_CONHECIDOS` de antes sai dela.
- **M-17** (`core/estrutura/exercicios.py`, `Exercicio` no `modelo.py`): `rotulo_impresso` com a
  gramática única (prefixo, número composto, o segundo número do Dvoretsky, a letra ou o triângulo do
  lado, as estrelas, os enfeites do Yusupov); o `pdf_nativo` reexporta os dois padrões de antes, sem
  mudar a leitura. O par exercício ↔ solução pela chave (espaço de nomes, capítulo ou teste, número
  — o número do diagrama e o do exercício são espaços diferentes no mesmo livro) e pela linha da
  solução legal no diagrama do exercício; colisão ou falta de capítulo é `indeciso`; o enunciado só
  sugere o lado; a estipulação se lê e só o `#n` direto se confere (`estipulacao_nao_confere`); a
  solução sem exercício é `solucao_sem_exercicio`. A solução pareada abre a partida no diagrama do
  exercício (M-20 (d)). O `julgamento.py` ganha o macro-F1 das funções nos agregados e o
  `--medir-abertos`.
- **A invariante 23** (a parte da âncora) e os termos "Cabeçalho de partida", "Rótulo impresso" e
  "Par exercício ↔ solução" no `CONTEXT.md`; a spec atualizada (os campos do `Exercicio`, o espaço de
  nomes da M-17, o arquivo dos limiares da M-15).

**As medidas** (com o código desta fase):

1. **Os testes** da Verificação da M-14 à M-17 e da M-45 passam, e cada regra nova falha no
   `b375ed8`. **Passa.**
2. **M-15**, a calibração nos 10 abertos (`julgamento.py --medir-abertos`): **65 de 73, macro-F1
   0,898** (base 0,519) — as 10 legendas e os 3 cabeçalhos certos; sobram 5 `misto` que saem
   `comentario` e 3 da série rotulada "(a)/(b)", que são da árvore. As árvores, 10 de 10 exatas.
   Descritiva, como o limiar diz.
3. **L-19** nos trancados: **pendente** (os trancados não existem; a ME-01 espera o sal e a chave).
4. **M-73**: pendente do usuário.
5. **M-17 no Yusupov CE1** (as 264 páginas lidas pelo OCR em 2026-12-05; a leitura do OCR não mudou
   desde; o PDF é o da ME-05b, `086ac316…e73b`): a população são os 288 exercícios (24 capítulos de
   12); o motor acha 233 rótulos de exercício (os outros o OCR perdeu ou leu torto, "Ex.2-l") e
   **pareia 147: recall 0,51 [0,45; 0,57]** (Wilson); 64 sem solução achada, 22 com a linha da
   solução que não joga no diagrama (no capítulo 7, as soluções contam a partida desde o `1.e4`), 35
   soluções sem exercício. A precisão pela régua da spec é 147 de 147 por construção (o par só sai
   com a linha legal); o **controle** do acaso: a linha de cada par joga no diagrama de outro
   exercício em 8,6% dos casos (2.945 de 34.104), e 107 dos 147 pares jogam só um meio-lance — é a
   chave (capítulo, número) que segura o par. Descritiva.
6. **M-16 no Dvoretsky inteiro** (camada, SHA-256 `87dc42e2…f9179a`): 734 parágrafos
   `cabecalho_partida` (403 títulos com campos, 267 pelo negrito, 64 pelo recuo), 632 partidas com
   cabeçalho, 1.505 campos, **nenhum sem âncora**. **Passa.** Os 650 exercícios do livro ("W?",
   "1-16 1/3 W?") ficam todos `sem_solucao`: o Dvoretsky resolve no próprio texto, sem rótulo de
   solução.
7. **L-02** contra os IR da base: o texto dos 10.475 blocos igual e nenhum FEN mudado; no
   `desligado`, a única diferença é o `style.typography` (8.867 blocos); no `marcar`, além dele, o
   `style.chess_role` (1.901) e o `metadata.estrutura` (1.167 blocos; `funcao` e `sinal` em 734) —
   as funções novas. O EPUB e o DOCX do Dvoretsky saem iguais aos da base, fora a data de gravação
   (`dcterms:modified`, `docProps/core.xml`). A L-05 segue 368, com a mesma lista dos 19, e os 10
   abertos exatos. O documento reaberto do IR desta fase dá as mesmas árvores, os mesmos cabeçalhos
   e os mesmos exercícios que as páginas (só o índice do item anda um: o documento tem um item a
   mais). A rodada do corpus não se refez: a fase não toca o caminho do OCR (o `da_pagina` manda
   `None` na tipografia do OCR, e o leitor do OCR não mudou). **Passa.**
8. **p95 da M-82**: 11 / 10 / 13 ms. **Passa.**
9. **AbbyChessCraft**: as mesmas 6 falhas (2.913 passed; o `test_lote` que caiu no paralelo passa sozinho, 38 de 38).
10. **A invariante 23** no `CONTEXT.md`. **Feito.**
11. **L-16**: 11,4% (5,92 s de 51,9), dentro da faixa da ME-05b (10,7–11,6%): a fase não pesou.

**Falta** para fechar: a L-19 nos trancados (ME-01: o sal e a chave do usuário) e o julgamento da M-73
pelo usuário. A ME-05b segue aberta pela L-16.

### Registro da ME-09

**Em andamento** (começou em 2026-12-06 com a ME-06 `em andamento` só pela L-19 e pela M-73, que
esperam o usuário, por decisão dele — "Sim" a "Sigo para a ME-09?" —, como a ME-06 começou com a
ME-05b aberta).

**O que o usuário vê** (escrito antes, como a seção da fase pede):

- No editor, o item de menu novo **"Exportar PGN do livro…"** ao lado do "Exportar PGN do
  capítulo…"; os dois saem do mesmo escritor, que lê a árvore do motor (não mais o
  `_Escritor._lances` do `pgn_io`), e o do livro roda fora da thread do Tk, pelo `j.task`, com o
  progresso e o Cancelar.
- **Uma partida por partida do livro**: `[SetUp "1"]` e `[FEN]` quando a partida não começa na
  posição inicial, com o lado e o número de lance do livro (M-49); as variantes só nas partidas
  `integra`; o comentário que abre uma variante no começo dela (`starting_comment`), e não no lance
  de antes; o NAG escrito antes do primeiro lance (da partida ou da variante) no comentário inicial,
  e não mais perdido; o rótulo do ramo ("a)") no comentário inicial da variante; o `(D)` como `$220`;
  os NAG de lado pelo replay.
- **A partida parcial avisada no próprio PGN**: até onde ela joga, com um comentário fixo no último
  lance ("PyBoxEditor: a partida para aqui; …") e o texto do livro que segue, `Result "*"` e a tag
  `[PyBoxEstado "parcial: <motivo>"]`; a `descritiva` e a `sem_posicao`, sem lances, com o texto em
  comentário.
- **Uma partida por exercício**: o `[FEN]` do diagrama com o lado do exercício (sem lado, nenhuma
  convenção: sai sem posição, com o aviso), `[Round "capítulo.número"]`, o enunciado e a estipulação
  no comentário inicial, a solução pareada (M-17) como a linha principal (em `1...` quando as negras
  jogam); sem solução, nenhum lance e `{solução não encontrada no livro}`.
- **Os cabeçalhos**: as sete tags sempre, com `?` no que falta; `Event` = o evento lido e
  confirmado, senão o título do livro; `Round` = "capítulo.partida", **único no livro** (hoje
  recomeça a cada capítulo); `[Annotator]` = o autor do livro; `White`/`Black` só da camada ou do
  texto do usuário — o nome lido pelo OCR, ou de um bloco importado do documento editorial sem
  `Origem.leitura` (o campo é da ME-08a), vai só como comentário.
- **Nos comentários**, as figurinas viram as letras inglesas (o peão some) e `½-½` vira `1/2-1/2`; a
  letra de peça na prosa nunca muda. Opção "Latin-1 (ChessBase)" no arquivo.

**A base** é o `60e4c70` (suíte 4.725 passed na exportação limpa). A árvore do motor em `marcar`
(`pgn_base.py` no scratchpad da sessão): **Dvoretsky** pela camada (as 815 páginas da ME-06; A =
46.125 lances achados, `base_dvoretsky.json`) — 825 partidas, 535 `integra` com 22.135 lances e 290
`parcial` com 20.161 (5.096 na linha principal); 632 partidas com cabeçalho; 650 exercícios, todos
`sem_solucao`. **Yusupov CE1** pelo OCR (as 264 páginas de 2026-12-05) — 303 partidas, 224 `integra`
com 3.568 lances e 79 `parcial` com 1.324 (641 na principal); 108 com cabeçalho; 233 exercícios (147
pareados). O PGN de hoje só existe por capítulo, no editor.

**Limiares, escritos antes do "depois"** (primeiro commit da fase):

1. **Os testes** da Verificação da M-41 (`tests/test_estrutura_pgn.py`: `test_reabre_com_a_mesma_arvore`,
   `test_parcial_avisa_e_nao_perde_texto`, `test_exercicio_com_e_sem_solucao`,
   `test_sete_tags_e_round_unico`, `test_nome_do_ocr_so_confirmado`, `test_nag_antes_do_primeiro_lance`,
   `test_latin1`) passam [CI], e o "Exportar PGN do livro…" roda no `j.task` (espião) [CI]. O
   `core/pgn.py` (o PGN da janela principal) fica **sem diff** desde o `60e4c70`, e o
   `test_f61_pgn.py` verde. Os testes de hoje do PGN do capítulo (`test_editor_pgn.py`) só mudam no
   que esta seção anuncia (o `Round`, as tags, o lugar do comentário, a partida parcial), cada
   mudança dita no commit.
2. **Reabertura**: o PGN do Dvoretsky inteiro e o do Yusupov CE1, relidos pelo `chess.pgn`, dão
   **zero erros de leitura**, o mesmo número de partidas, e em **todas** as partidas a árvore relida
   é a escrita: os lances, o `starting_comment` de cada variante, o comentário de cada nó, os NAG
   como conjunto e o FEN com o número inicial.
3. **Contra os exemplos**: a árvore do PGN relido confere com a do gabarito do agente nos 10
   exemplos abertos da M-74 em que a árvore do motor confere (10 de 10 hoje) — a escrita não perde
   nenhum. Os exemplos da M-07 conferidos pelo usuário não existem: **pendente** da ME-01.
4. **Os lances da árvore no PGN**, no Dvoretsky: o número de lances no PGN é **exatamente** o que a
   regra leva da árvore — todos os de cada partida `integra`, e os da linha principal de cada
   `parcial` até onde ela para —, e a fração ÷ A (46.125) se registra (descritiva; o teto é a soma
   da base acima, 27.231 ÷ 46.125 = 59,0%, e a parada da parcial o baixa).
5. **Nenhum nome do OCR sem confirmação**: no PGN do Yusupov (OCR), zero `White`/`Black` com nome
   lido, e cada nome sugerido num comentário; no do Dvoretsky (camada), as 632 partidas com
   cabeçalho levam os nomes nas tags.
6. **A partida parcial não perde texto**: no Dvoretsky e no Yusupov, toda partida `parcial` tem o
   comentário fixo, `Result "*"` e o `[PyBoxEstado]`, e todo o texto dos itens dela depois da parada
   está no comentário (conferido por palavra).
7. **Os exercícios**: uma partida por exercício nos dois livros (650 e 233), cada pareado com a
   linha da solução jogada a partir do `[FEN]` do diagrama.
8. **`Round` único** e as sete tags em toda partida dos dois PGN.
9. **L-02**: o que a fase muda na árvore (o comentário inicial e o NAG inicial da variante, o NAG de
   lado, o `(D)`, a parada da parcial) não muda marca nem ligação — o IR do Dvoretsky em `marcar`
   igual ao da ME-06, a L-05 em 368 com a mesma lista, os 10 abertos exatos; o EPUB e o DOCX do
   Dvoretsky iguais aos da base (fora a data de gravação).
10. **p95 da M-82** ≤ 200 ms (base da ME-06: 11 / 10 / 13 ms); a **L-16**, descritiva (o teto é da
    ME-05b).
11. **M-73**: das partidas `integra` da amostra, quantas têm a árvore do gabarito — **pendente do
    usuário**, que julga a amostra.
12. **AbbyChessCraft**: o mesmo conjunto de 6 falhas.
13. **A invariante 23** (a parte do PGN) no `CONTEXT.md`.

**Progresso** (o commit da implementação; a fase segue `em andamento`):

- **O escritor** (`core/estrutura/pgn_do_livro.py`): `pgn_do_livro(itens, estrutura, opcoes)` escreve a
  árvore do motor como o registro anunciou. O exercício cuja partida abre no diagrama dele, sem outra
  figura entre os dois (o Dvoretsky resolve no próprio texto, sem rótulo de solução), leva essa
  partida como solução, como a pareada: senão o livro sairia com 650 exercícios vazios e as soluções
  à parte. O autor do estudo ("K.Behting 1906") não tem tag no padrão: o parágrafo dele é o comentário
  inicial, e o ano vai à `Date`.
- **A árvore** (`arvore.py`) passa a guardar o que o PGN precisa, sem mudar o que ela joga: a prosa
  e o NAG entre o `(` e o primeiro lance são o começo da variante (`Variante.comentario_inicial` e
  `nags_iniciais`, que existiam vazios); a prosa depois de um delimitador é o comentário inicial da
  partida seguinte, e a depois do resultado comenta o fim da partida (antes ia ao último lance da
  partida anterior, inclusive a introdução de um capítulo); o rótulo do ramo sai do comentário (vai ao
  começo da variante); os NAG de lado pelo replay e o `(D)` como `$220`; a parada da `parcial`
  (`PartidaDoLivro.parada`, `comentario_da_parada`, e o `ultimo_lance_jogado` é a linha até ela). E
  três mudanças que mudam a árvore: **o lance da linha principal que não joga deixa a partida
  `parcial`/`dessincronia`** (antes ela seguia `integra` com a linha abandonada, e o PGN perdia o
  texto calado; é o aviso do exemplo da M-41); **o parêntese antes do primeiro lance da partida**
  ("(1.d4 d5) 1.e4 e5") é desvio, e a linha que o texto retoma é a principal; **a linha da raiz de uma
  solução pareada para no rótulo da solução seguinte** (a primeira solução do fim do capítulo não
  jogava quando a seguinte começava em `1...`: defeito da ME-06).
- **O `$n`** do PGN vira token de NAG (`tokens.py`): o NAG que o usuário marcou no editor com o código
  (`Trecho.nag`) entra no motor como `$n`, e o ambíguo marcado (`=` como `$10`) vale pelo código.
- **A gramática de campos** (M-16) lê "Sobrenome, Prenome" das brancas quando colado ao traço
  ("Kasparov, Garry – Karpov"); do lado das pretas não, porque depois do segundo nome a vírgula é do
  lugar ("Kramnik-Kasparov, London 2000").
- **O editor** (`core/editor/pgn_io.py`): o `_Escritor` saiu; o capítulo e o livro viram os itens do
  motor (`estrutura_do_livro`, todos os blocos) e passam pelo `estruturar` em `marcar` e pelo
  escritor. O nome vale como tag quando o bloco não tem `Origem` (texto do usuário); o importado do
  documento editorial, sem `Origem.leitura` até a ME-08a, vai como comentário. "Exportar PGN do
  livro…" (`ui/editor/conversoes.py`, menu Xadrez) roda no `j.task` sobre uma cópia do livro, com o
  progresso e o Cancelar, e pergunta se grava em Latin-1.
- **O que mudou no PGN do capítulo** (os testes de hoje, cada mudança com o motivo no teste): o
  `Event` de reserva é o título do livro, e não o do capítulo; o `Round` é "capítulo.partida"; o
  exercício sai com o rótulo no comentário inicial; a partida que para num lance ilegal leva o aviso
  e o texto que segue, e o NAG ambíguo vira comentário sem aviso; a figurina do comentário vira letra;
  o "1." sem delimitador antes abre variante, e não partida nova (M-20 (d), a árvore que o "Validar"
  já usa); o diagrama que não é posição não vira a raiz, e o "1.e4 e5" joga da posição inicial. A
  tabela de paridade da ME-03 marca as 21 linhas de cenário que mudam, todas só no `pgn`, com o
  desvio `M-41` (junto do que já tinham, por `+`).

**As medidas** (com o código desta fase; instrumentos `pgn_medir.py`, `pgn_abertos.py`,
`l16_me09.py` no scratchpad da sessão):

1. **Os testes** da M-41 e o do `j.task` passam; o `core/pgn.py` sem diff desde o `60e4c70`.
   **Passa.**
2. **Reabertura**: o PGN do Dvoretsky (1.019 partidas) e o do Yusupov (398), relidos pelo
   `chess.pgn`: **zero erros de leitura**, e em **todas** as partidas a árvore relida é a escrita (os
   lances, o comentário de cada nó, o começo de cada variante, os NAG, o FEN e as tags). **Passa.**
3. **Contra os 10 exemplos abertos da M-74**: pelo PGN, **6 de 10** árvores iguais às do gabarito
   (178 nós de distância); pelo motor, 10 de 10. **Não passa.** Os quatro que perdem são partidas
   `parcial` — três por uma dessincronia de número que a árvore retoma logo depois, uma por um lance
   ilegal fora dos parágrafos do exemplo —, e a regra da M-41 ("variantes só de partida `integra`"; a
   parcial "para aqui") tira delas as variantes e o que vem depois da parada. **Medida à parte, para
   a decisão:** escrever a árvore inteira da parcial (com o aviso, sem parar) dá 10 de 10, e leva ao
   PGN 42.296 lances do Dvoretsky (91,7% de A) e 4.892 do Yusupov (40,5%), contra 21.300 (46,2%) e
   3.072 (25,5%) da regra da spec. A escolha entre as duas é do usuário: ela muda a M-41.
   **Decisão do usuário (2026-12-06): "Mantenha o que diz a spec"** — a M-41 fica como está (a
   parcial para na quebra, variante só de `integra`), e o limiar 3 fica **não passa, aceito**: a
   perda é a da regra, medida e registrada, e não um defeito da escrita (pela árvore inteira, a
   escrita dá 10 de 10).
4. **Os lances da árvore no PGN**, no Dvoretsky: **21.300**, exatamente o que a regra leva (todos os
   das 476 `integra` e os da linha principal das 350 `parcial` até a parada); **÷ A = 46,2%**
   (Yusupov 3.072, 25,5%). Abaixo do teto de 59,0% da base porque o lance ilegal da linha principal
   agora para a partida (59 das 535 `integra` da base viraram `parcial`). **Passa** (a igualdade
   exata).
5. **Nenhum nome do OCR sem confirmação**: no Yusupov, **zero** partidas com nome nas tags, e os 218
   nomes lidos em comentário (109 partidas). No Dvoretsky, 422 partidas com os nomes nas tags (844
   nomes): as 632 com cabeçalho incluem os estudos, que só têm autor e ano. **Passa.**
6. **A parcial não perde texto**: as 350 do Dvoretsky e as 172 do Yusupov com o comentário fixo,
   `Result "*"` e o `[PyBoxEstado]`, e o texto depois da parada inteiro no PGN. **Passa.**
7. **Os exercícios**: 650 no Dvoretsky (457 com a partida que abre no diagrama) e 233 no Yusupov
   (139 com a solução). **Passa.**
8. **`Round` único** e as sete tags em todas as partidas dos dois PGN. **Passa.**
9. **L-02**: o IR do Dvoretsky em `marcar` igual ao da ME-06 nos 10.475 blocos de texto, nos FEN e
   nas funções; **uma** marca muda — o `metadata.estrutura.partida` do cabeçalho "Yudasin – Osnos,
   Leningrad 1987", que agora aponta a partida que ele abre: o primeiro lance dela não joga na
   posição inicial, e a partida, que antes sumia sem lance, sai `parcial` com o aviso. A L-05 segue
   368, com a mesma lista; os 10 abertos exatos pelo motor. O EPUB e o DOCX iguais aos da ME-06, fora
   a data de gravação. **Passa**, com essa marca registrada.
10. **p95 da M-82**: 16 / 15 / 20 ms (base 11 / 10 / 13). **Passa.** **L-16**: 11,0% (6,1 s de 55,9;
    pico 143 MB), dentro da faixa da ME-05b.
11. **M-73**: pendente do usuário.
12. **AbbyChessCraft**: as mesmas 6 falhas (2.914 passed). **Passa.**
13. **A invariante 23** inteira no `CONTEXT.md`, e o termo "PGN do livro". **Feito.**

**Falta** para fechar: a amostra da M-73 (usuário). Os exemplos conferidos da M-07 ficam
"pendente de" ME-01; a regra da parcial está decidida (limiar 3 aceito pelo usuário).

### Registro da ME-08a

**Fechada** (começou em 2026-12-07, a pedido do usuário — "Push e ME-08a" —, com a ME-09 `em
andamento` só pela amostra da M-73). **O trabalho do usuário** que a seção da fase pedia para conferir
(22 linhas sem commit em `core/editor/importar_ir.py` no worktree `dazzling-fermat`): o usuário mandou
commitar antes ("Commita o do dazzling-fermat antes"), e ele entrou no master em `1876e78` (o nome
seguro do recurso, PKG-010), com a suíte e a CI verdes (run 47869832627).

**O que muda** (escrito antes, como a seção da fase pede), e nada mais:

- O livro aberto do documento editorial no editor: o parágrafo com marca de estrutura (M-40) ganha o
  estilo pela função — `principal`, `variante`, `misto` → `notacao`; `solucao` → `notacao` com classe
  `solucao`; `comentario` de partida → `comentario`; `comentario` sem partida → `corpo`; `enunciado` →
  `corpo` com classe `enunciado`; `regra` → `corpo` com classe `regra`; `cabecalho_partida` →
  `cabecalho-diagrama`; `titulo` → `Titulo` do nível lido, sem dividir capítulo; `""` → `corpo`. A
  marca de outra versão das regras é ignorada. No EPUB do editor, muda só a classe desses parágrafos.
- `Origem.leitura` (`camada` ou `ocr`), que o `importar_ir` preenche da página do IR; com ele, o nome
  lido pela camada vai às tags do PGN (ME-09), e o do OCR segue em comentário.
- O "Abrir PDF" do editor e o `scripts/pdf_para_editor.py` passam o modo do motor (M-64), lido das
  preferências no disco na hora do pedido; o "Reler o trecho" passa sempre `desligado`.
- No editor, o livro inteiro sai da thread do Tk (M-67): o "Validar notação do livro" e o PGN do
  livro vão ao `j.task`, sobre uma foto só dos blocos dos capítulos; a volta é descartada se o projeto
  mudou ou a janela fechou; uma tarefa por vez.

**A base** é o `1876e78` (suíte 4.735 passed na exportação limpa): o IR do Dvoretsky inteiro em
`marcar` gravado na ME-09 (`ir_marcar_me09.json`), importado pelo `importar_ir` de hoje
(`me08a_base.py` no scratchpad da sessão): 9.626 parágrafos, **todos `corpo`**; o "Validar" do livro dá
**zero problemas** (não há parágrafo de notação: é o defeito do "sem Marcar lances"); o PGN do livro
(o motor sobre todos os parágrafos) dá 1.027 partidas, 21.362 lances, e os **800 nomes em comentário**
(o bloco importado tem `Origem` sem a leitura); introdução e índice (capítulos 0–3 e 25–27) com zero
problemas e zero partidas. O EPUB do editor desse livro gravado para o diff (`editor_base.epub`).

**Limiares, escritos antes do "depois"** (primeiro commit da fase):

1. **Os testes** da Verificação da M-40, da M-64 e da M-67 (`tests/test_estrutura_entrega.py`) passam,
   e o `test_editor_diagrama.py::test_ac3_ac4_diagrama_dos_lances_e_validar_notacao_na_janela` passa a
   esperar a tarefa; `tests/test_aceitacao_formatos.py` verde [CI].
2. **Função → estilo**: no Dvoretsky importado, o estilo e a classe de **todo** parágrafo marcado são os
   da tabela da M-40 para a marca dele no IR (comparação exata, parágrafo a parágrafo).
3. **A árvore do editor sem "Marcar lances"**: no livro recém-importado, o "Validar" do livro (a árvore
   do editor, só sobre os parágrafos de notação) joga **≥ 95%** dos lances que o motor joga no mesmo IR
   (a árvore do motor sobre todos os parágrafos).
4. **Prosa sem partida**: introdução e índice do Dvoretsky (capítulos 0–3 e 25–27 do livro importado)
   com **zero problemas** no "Validar" e **zero partidas** no PGN do capítulo.
5. **O diff do EPUB do editor** contra o da base: só o atributo `class` dos parágrafos que a tabela da
   M-40 muda (e os `data-origem-leitura` da `Origem`), nenhum estilo novo na folha, o texto igual.
6. **L-02 da janela principal**: o HTML, o TXT e o PDF pesquisável do `core/exportar.py` não passam
   pelo editor — a fase não toca o caminho deles (sem diff em `core/exportar.py`, `core/editorial_*`,
   `ui/exportacao.py`).
7. **Os nomes**: no PGN do livro importado do IR da camada, **zero** nomes em comentário e os nomes nas
   tags (os 800 da base).
8. **p95 da M-67** ≤ 200 ms no maior capítulo do Dvoretsky (o p95 da M-82; base da ME-09: 16 / 15 / 20
   ms), e o livro inteiro fora da thread do Tk (espião).
9. **AbbyChessCraft**: o mesmo conjunto de 6 falhas.

**Progresso** (o commit da implementação):

- **M-40** (`core/editor/importar_ir.py`): a `ESTILO_DA_FUNCAO` dá o estilo e a classe a cada parágrafo
  marcado; a marca de outra versão se ignora; o título que o motor reconheceu num parágrafo vira
  `Titulo` sem dividir o capítulo. **O título do IR fica título** mesmo com campos de cabeçalho (o
  Dvoretsky tem 403): virar `cabecalho-diagrama` o tiraria do sumário e da navegação do EPUB, que a
  fase não muda; o `cabecalho_proximo` do editor já lê o título. A `Origem.leitura` (`camada` ou `ocr`)
  vem da página do IR (`observations.legacy_page.leitura`), vai e volta no XHTML como
  `data-origem-leitura`, e o PGN do livro (ME-09) a usa: o nome lido pela camada vale como tag.
- **A árvore do editor lê todos os parágrafos** (`xadrez._itens_dos_blocos`), como o motor: só com os
  de notação, o "Validar" do Dvoretsky importado jogava **72,6%** do que o motor joga no mesmo livro
  (com os cabeçalhos e as legendas a mais, 73,5%): a prosa diz onde a partida começa e o que é
  hipótese. Mas o **"Validar" só acusa o parágrafo de notação** — o que o livro ou o usuário disse ser
  lance: com a prosa acusada também, a tabela de paridade do Kasparov (o EPUB do OCR que o usuário
  marcou à mão) mudava em 191 dos 322 capítulos, com lances de parágrafos que o usuário não marcou;
  com o filtro, ela fica **igual** (322 de 322), e o Dvoretsky cai de 891 problemas (a árvore sem a
  prosa) para 359.
- **M-64**: o `Pedido` ganha `motor_de_estrutura`, que o `comando` passa como `--motor-de-estrutura`
  (só quando não é `desligado`: a linha de hoje não muda) ao `scripts/pdf_para_editor.py`, que o
  entrega ao `ProcessOptions`. O "Abrir PDF" o lê das preferências **no disco, na hora**
  (`LeituraDePdf._modo_do_motor`); o "Reler a página" e o "Reler o trecho" pedem `desligado`.
- **M-67**: `problemas_do_livro(foto, notacao=)` em `core/editor/xadrez.py`, pura; o "Validar notação
  do livro" a roda no `j.task` sobre a foto dos blocos dos capítulos (depois do `_sincronizar_tudo`),
  e a volta confere `winfo_exists` e a `geracao_do_projeto` da janela (que muda a cada projeto aberto
  ou fechado); com outra tarefa em curso, "Aguarde". O "Exportar PGN do livro…" (ME-09) passa a tirar
  a foto só dos metadados e dos capítulos (o `deepcopy` do livro copiava os PNG) e confere a geração
  também. A memória da árvore ganha uma trava (a tarefa e a thread do Tk a usam). O teste da janela
  (`test_ac3_ac4_…`) espera a tarefa.

**As medidas** (com o código desta fase; `me08a_base.py`, `me08a_arvore.py`, `epub_diff_me08a.py` no
scratchpad da sessão):

1. **Os testes** da M-40, da M-64 e da M-67 (`tests/test_estrutura_entrega.py`, 10) e o da janela que
   espera a tarefa passam; `test_aceitacao_formatos.py` na suíte. **Passa.** Na ida e volta, o DOCX
   guarda o estilo e não a classe livre (§10.7 da spec do editor: ele não tem onde guardá-la).
2. **Função → estilo**: 8.459 parágrafos marcados no Dvoretsky importado, **nenhum** fora da tabela.
   **Passa.**
3. **A árvore do editor sem "Marcar lances"**: 42.588 lances jogados contra 42.794 do motor no mesmo
   IR, **99,5%** (a base: zero; só com os parágrafos de notação, 72,6%). **Passa.**
4. **Prosa sem partida**: introdução e índice (capítulos 0–3 e 25–27) com **zero problemas** e **zero
   partidas**. **Passa.**
5. **O diff do EPUB do editor**: fora os ids aleatórios dos títulos, o UUID do livro e a data de
   gravação (que mudam a cada gravação), só o `class` de 4.835 parágrafos (`notacao`) e de 331
   (`cabecalho-diagrama`) e o `data-origem-leitura` (11.750); a folha de estilo e o texto iguais.
   **Passa.**
6. **L-02 da janela principal**: nenhum diff em `core/exportar.py`, `core/editorial_*` nem
   `ui/exportacao.py`. **Passa.**
7. **Os nomes**: no PGN do livro importado, **zero** nomes em comentário e os **800** nas tags.
   **Passa.**
8. **p95 da M-67**: 14 / 14 / 16 ms no maior capítulo do Dvoretsky (a primeira chamada, com a memória
   fria, 2,6 s, como antes); o livro inteiro no `j.task` (espião). **Passa.**
9. **AbbyChessCraft**: as mesmas 6 falhas (2.914 passed). **Passa.**

**Fechada em 2026-12-07**: os nove limiares passam. A ME-09, de que ela depende, segue `em andamento` só
pela amostra da M-73 (decisão do usuário de seguir, como a ME-04b fechou com a ME-04a aberta).

### Registro da ME-08b

**Fechada** (começou em 2026-12-07, a pedido do usuário — "Push e ME-08b" —, logo depois da
ME-08a fechada; a ME-09 segue `em andamento` só pela amostra da M-73).

**As entradas novas da fila e do relatório** (escritas antes, como a seção da fase pede):

- **O modo `propor`** (§4.4): `marcar` mais as suspeitas do motor na fila. O padrão continua
  `desligado`; a D-4, no fecho, decide se a janela sai em `propor`, código a código.
- **Na fila** (M-42), um item **próprio** por suspeita das classes `aponta_erro` e `pede_decisao`
  (as `informa` só no relatório), com o id estável da suspeita, a frase do código (`MOTIVOS`; cada
  motivo de `partida_parcial` com a sua), o peso pré-registrado (`PESOS`: `lance_ilegal` 0,60,
  `diagrama_difere` 0,80, os outros na tabela que o commit da implementação escreve antes de medir) e a
  evidência de xadrez (`fen_antes`, `lado`, `numero`, `lido`, `alternativas`, `caminho`), desenhada
  pelo `render_diagrama` — o tabuleiro antes do lance, e no `diagrama_difere` os dois tabuleiros com as
  casas diferentes realçadas. Os códigos do motor ficam fora da assinatura do agrupamento e fora do
  gate de release; a fila filtra os ids dispensados no diário; nenhum log por suspeita (um INFO por
  código e por livro, `uma_vez` com o SHA do livro), no máximo 200 por código e por capítulo, com
  "e mais k". **Na janela da fila**: a coluna de código, o botão e a tecla "Dispensar" (conferida no
  X11) e os dois tabuleiros. **M-71**: a minúscula "figurine" colada a um lance sem mapa vira
  `glifo_de_figurina_sem_mapa`.
- **No relatório** (M-43), no topo, frases para o usuário — as partidas lidas inteiras e as que
  param (a primeira, com página e lance), os diagramas que conferem e os que não, os itens na fila, os
  lances perdidos por truncamento, "N partidas estruturadas; para vê-las, Abrir no editor" —, os
  números da §5 numa seção recolhida, nenhuma métrica que precise de referência, "motor falhou"
  quando falhou e o tempo.
- **"Exportar → Livro"** (M-48) chama o motor no `trabalho`, depois do `exportar.exportar` e do
  índice da coleta, com "Conferindo a estrutura…"; o Cancelar nessa fase vira "motor cancelado".
- **`scripts/fila_de_suspeitas.py --motor`** (M-83): o veredito por suspeita.

**A base** é o `4269186` (suíte 4.745 passed na exportação limpa). **As 4 páginas** pela fila de hoje
(`fila_de_suspeitas.py --saida`, as referências de `preview_ocr/referencia/`; `fila_metricas.py` no
scratchpad da sessão): p30 4 itens, p34 5, p47 6, p237 2 — em todas, o **primeiro erro real na
posição 1**, e a **precisão@20 17 de 17**; a régua por linha: 21 linhas com erro real, 2 falsos
positivos (p237), 7 linhas erradas fora da fila. **O Dvoretsky** (o IR em `marcar` da ME-09): a fila
de hoje tem 1 item (na camada a fila nasce do zero); as suspeitas do motor: `lance_ilegal` 473,
`numero_fora_de_ordem` 46, `xeque_nao_confere` 18, `lado_sugerido` 10 (todas `aponta_erro`: **547,
0,67 por página**), `partida_parcial` 6 (`informa`).

**Limiares, escritos antes do "depois"** (primeiro commit da fase):

1. **Os testes** da Verificação da M-42, M-43, M-48, M-71 e M-83 passam [CI].
2. **EPUB e DOCX** do "Exportar → Livro" idênticos byte a byte em `desligado`, `marcar` e `propor`
   (com o `instante` fixo) [CI], e o do Dvoretsky inteiro igual ao da base, fora a data de gravação.
3. **A ordem de hoje**: os itens que a fila de hoje tem saem na mesma ordem relativa com o motor em
   `propor` (τ = 1), nas 4 páginas e no Dvoretsky.
4. **Sem piora na frente da fila**, nas 4 páginas com o motor em `propor`: o primeiro erro real na
   posição 1 em todas, e a precisão@20 agregada **≥ 17/17** da base (um item do motor conta como real
   quando o trecho lido não está na referência).
5. **Os códigos do motor fora do gate de release** e fora da assinatura do agrupamento [CI].
6. **Sem inundação**: no máximo 200 itens por código e por capítulo, e um INFO por código e por livro
   [CI].
7. **L-18, por caminho e por código** (a recomendação da D-4): (a) **precisão** — o limite inferior
   de Wilson a 95% ≥ 0,80, com ≥ 30 suspeitas `aponta_erro` por código julgadas às cegas pelo
   protocolo da M-75 (duas anotações de agente, κ registrado, as divergências ao usuário), sorteadas
   por semente da população dos livros inteiros pelo OCR (Yusupov CE1, Nunn) e da camada (Dvoretsky); o
   código com menos de 30 sai "não medido"; (b) **recall incremental** contra o teto recontado na
   ME-00a — descritivo se o teto fica abaixo de 3; (c) **custo** — ≤ +1 item por página na média e p95
   ≤ 3 pelo OCR, ≤ 0,2 por página na camada (a base do Dvoretsky, 0,67, já passa dele: o custo se mede
   por código), e zero itens novos no Xadrez Básico; (d) **execução** — L-16 e zero "motor falhou" no
   Dvoretsky, no Yusupov e na Nunn.
8. **No fecho, a D-4 vai ao usuário** com o L-18 código a código: os códigos que passam podem sair
   ligados em `propor`; os que não passam ficam só no relatório. Sem resposta, `desligado` e uma PD.
9. **p95 da M-82** ≤ 200 ms (base da ME-08a: 14 / 14 / 16 ms).
10. **AbbyChessCraft**: o mesmo conjunto de 6 falhas.

**Progresso** (o commit da implementação; a fase segue `em andamento` até a D-4):

- **O modo `propor`** (`MODOS` do motor, das preferências, das opções do pipeline e dos scripts): o
  pipeline grava `metadata["motor_de_estrutura"] = "propor"` no documento (só nele: em `marcar` o IR
  fica o de antes), e a fila **recalcula** as suspeitas do texto do IR (invariante 24), pela
  `estrutura_e_alvos` nova do `editorial_adapters` (a mesma memória da `estrutura_do_documento`, com o
  bloco de cada item).
- **M-42, o núcleo**: `SuspeitaDeEstrutura.evidencia` (fora do `id`): no lance, `fen_antes`, `lado`,
  `numero`, `lido`, `alternativas`, `caminho` e `onde` ("linha principal" ou "variante de 14...Bd6");
  no `diagrama_difere`, os dois FEN e as casas. `PESOS_DO_MOTOR` e `MOTIVOS_DO_MOTOR` no
  `editorial_suspeitas` (pré-registrados aqui, antes de medir: `lance_ilegal` 0,60, `diagrama_difere`
  0,80, `glifo_de_figurina_sem_mapa` 0,60, `numero_fora_de_ordem`, `orientacao_sugerida` e
  `lado_sugerido` 0,55, `lance_ambiguo`, `letra_em_livro_de_figurina` e `resultado_contradiz_posicao`
  0,50, `xeque_nao_confere` 0,45, `partida_parcial` e `diagrama_confirmado` 0,40, os de decisão 0,30 e
  0,20, os de `informa` 0); uma frase por código e por motivo da `partida_parcial`. Na fila
  (`itens_do_motor`): um item por suspeita, no bloco dela; fora da assinatura e do lote; o teto de 200
  por código e capítulo com "e mais k"; um INFO por código e por livro. `ReviewSession.dispensar`
  grava o id em `metadata["estrutura_dispensadas"]` do bloco pelo diário, sem mudar valor, status
  nem motivos. O gate de release não lê suspeita do motor (ela nunca entra nos motivos do bloco).
- **M-71**: num livro de figurinas (o inventário), a minúscula colada a um lance ("♘f3f") é
  `glifo_de_figurina_sem_mapa` — o tokenizador perdia o lance inteiro, calado.
- **M-43**: `core/estrutura/relatorio.py` (`frases_do_motor`, `numeros_do_motor`): as frases no topo
  do relatório do "Exportar → Livro", do documento editorial (da estrutura que o pipeline já montou:
  `ultima_estrutura`, sem rodar o motor de novo) e do `RelatorioDeConversao` do editor (o PGN). **Os
  "lances perdidos por truncamento"** são os da árvore de uma partida parcial que o PGN deixa de fora
  depois da parada (M-41) — a spec não os define; esta é a leitura registrada.
- **M-48**: `conferir_estrutura` no `trabalho` do "Exportar → Livro", depois do `exportar.exportar` e do
  `gravar_indice`; o Cancelar ali é "motor cancelado"; a falha, "motor falhou"; o livro não muda.
- **A janela da fila**: a coluna "Código" (a última, para não mudar a ordem das de hoje), o "Dispensar"
  (botão e tecla `X`, letra solta: a mesma no X11), os tabuleiros pelo `render_diagrama` (a posição
  antes do lance; no `diagrama_difere`, o diagrama e a posição dos lances lado a lado, com as casas
  marcadas) e a linha de cada suspeita com id próprio (várias no mesmo bloco).
- **M-83**: `fila_de_suspeitas.py --motor` lê em `propor` e dá a cada suspeita o veredito dela
  (`veredito_por_suspeita`, pelo `alinhar_tokens` da página inteira contra a referência; o
  `diagrama_difere`, por IoU com o gabarito da página, `--gabarito`).

**As medidas** (com o código desta fase; `me08b_populacao.py`, `fila_metricas.py`, `l18_pacotes.py`,
`l18_lado.py`, `l18_resultado.py` no scratchpad da sessão):

1. **Os testes** da M-42, M-43, M-48, M-71 e M-83 passam (`tests/test_estrutura_entrega.py`, 29, e
   `tests/test_fila_de_suspeitas.py::test_veredito_por_suspeita`). **Passa.**
2. **EPUB e DOCX**: idênticos byte a byte em `desligado`, `marcar` e `propor` no teste; o do Dvoretsky
   inteiro em `propor` igual ao da ME-09, fora a data de gravação. **Passa.**
3. **A ordem de hoje** com o motor em `propor`: igual nas 4 páginas (τ = 1). **Passa.**
4. **A frente da fila** nas 4 páginas em `propor`, com todos os códigos: o primeiro erro real na
   posição 1 em todas, mas a **precisão@20 cai de 17/17 para 17/26**: as 9 suspeitas da p34 (a página
   de soluções do Yusupov, lida sozinha) são todas falsas pelo veredito da M-83 — 3 `lance_ilegal` de
   soluções cujos exercícios (e diagramas) estão em páginas que não se leram, e 6
   `solucao_sem_exercicio` pelo mesmo motivo. **Não passa**, com todos os códigos ligados. O corte do
   intervalo (M-44) não está ligado ao `estruturar` nem ao pipeline, e mesmo ligado não as tiraria: a
   solução abre a partida depois de um delimitador.
5. **Os códigos do motor fora do gate** e da assinatura [CI]. **Passa.**
6. **Sem inundação** [CI]. **Passa.**
7. **L-18, por caminho e por código** — a população inteira em `propor` (Dvoretsky pela camada, 815
   páginas; Yusupov, 264, e Nunn, 354, pelo OCR):
   - **(c) custo**: o livro inteiro passa do teto nos três (camada 0,67 por página, teto 0,2; OCR 1,89 e
     5,72 por página, p95 7 e 18, teto 1 e 3), e quem passa é o `lance_ilegal` (camada 0,58 por página;
     OCR 3,59, p95 14): **ele não passa o custo** nos dois caminhos. Todos os outros códigos passam.
   - **(a) precisão**, julgamento cego pelo protocolo da M-75 (duas anotações de agente por grupo, 30
     suspeitas sorteadas com a semente 20261207, o recorte da página impressa; no OCR, acerto é o lido
     diferente do impresso, como na M-83; na camada, o próprio livro com o erro que a suspeita diz):
     `numero_fora_de_ordem` na camada **0/30** (κ 1,0; todas são o motor lendo mal a estrutura — "with
     the idea 2.g5", a referência a um lance de antes); `numero_fora_de_ordem` no OCR **1/30** (κ 1,0);
     `xeque_nao_confere` no OCR **6/30** (κ 1,0; o "+" quase sempre está impresso, e o replay é que
     está noutra posição); `lado_sugerido` no OCR **11 de 13 concordes**, com **17 divergências** (κ
     0,19: um dos juízes não achou o lado em 17) — mesmo se as 17 forem todas acertos, 28/30 dá o
     limite de Wilson 0,787, abaixo de 0,80. **Nenhum código passa** o (a). Os outros (`xeque` e
     `lado_sugerido` na camada, 18 e 10; os de OCR com menos de 30) saem "não medidos".
   - **(b) recall incremental**: o teto recontado na ME-00a é no máximo 1 (o `♕c1` da p30), abaixo de 3:
     descritivo. O motor não o apontou.
   - **(d) execução**: zero "motor falhou" nos três; a L-16 no Dvoretsky segue 11,0% (o teto de 10% é da
     ME-05b, aberta por ele); no OCR, o motor é menos de 0,1% da leitura.
8. **A D-4** vai ao usuário com este L-18: a recomendação é **nenhum código ligado em `propor`** por
   padrão (o (a) não passa em nenhum, e o `lance_ilegal` não passa nem o custo); o modo `propor` fica
   disponível nas preferências, e os códigos ficam no relatório. As 17 divergências do `lado_sugerido`
   estão em `l18/resultado.json` (do scratchpad); elas não mudam a recomendação.
9. **p95 da M-82**: 16 / 15 / 29 ms. **Passa.**
10. **AbbyChessCraft**: as mesmas 6 falhas (2.914 passed). **Passa.**

**A D-4 do usuário (2026-12-07)**: "Ligar algum" e, perguntado qual, "Só o lado_sugerido pelo OCR".
Fica assim: a janela sai em **`propor` por padrão** (`config.settings.PADRAO_DO_MOTOR`; sem a chave nas
preferências, `propor`; o valor desconhecido segue `desligado`), e a fila recebe **só o
`lado_sugerido` das páginas lidas pelo OCR** (`core.editorial_review.CODIGOS_NA_FILA`); todos os
outros códigos, nos dois caminhos, ficam só no relatório. **O `lado_sugerido` não passou o L-18** (11
de 13 concordes, 17 divergências; o limite de Wilson fica abaixo de 0,80 mesmo com todas a favor): é
decisão do usuário contra a medida, registrada como a da regra da parcial na ME-09. O custo dele é 0,095
item por página pelo OCR (59 nas 618 páginas do Yusupov e da Nunn). O livro exportado não muda (o EPUB e
o DOCX saem iguais aos do `desligado`); o IR ganha as marcas, e cada leitura da janela paga o motor (na
camada, os 11% do Dvoretsky da L-16; no OCR, menos de 0,1%).

**O limiar 4 refeito com a D-4**: nas 4 páginas, nenhum item do motor entra (nenhuma delas tem
`lado_sugerido`), e a frente da fila volta a **17/17** com o primeiro erro real na posição 1. **Passa**
na configuração que sai.

**Fechada em 2026-12-07**, com a D-4 decidida.

### Registro da ME-15

**Em andamento** (começou em 2026-12-07, a pedido do usuário — "Push e ME-15" —, depois da ME-08b
fechada e no origin; é a primeira fase da Onda 4, um **conserto**: veto, nunca arbitragem nova).

**O que muda** (M-37): o árbitro do diagrama ganha a legalidade como **veto** — a posição vale se o
`status()` do python-chess a aceita para **algum** lado, ou para o lado lido quando a legenda o diz; o
xeque impossível (`STATUS_IMPOSSIBLE_CHECK`, o xeque duplo que não existe, o xeque ao lado que não
joga) só veta; o árbitro só troca uma casa **dentro das duas leituras mais prováveis dela**; e a
**contagem de capturas dos peões** (o mínimo de capturas que o deslocamento dos peões de um lado exige,
com cada peão casado a uma coluna de origem distinta, ≤ as peças do outro lado que faltam) faz a
posição que a viola virar **ilustrativa**, como a da M-70. Pela D-7 (b), o `diagrama.ler` ganha o
parâmetro `arbitro` com o padrão de hoje (`"hoje"`), e só o leitor (`livro`, `pdf_nativo`) passa o novo
(`"legal"`): o golden do AbbyChessCraft não muda por construção; se mudar, a D-7 vai ao usuário.

**A base** é o `ce1416c` (suíte 4.766 passed na exportação limpa). **Os 346 do split `test` da F8.4**
(`Diagramas-outro-projeto`, na máquina; `me15_346.py` no scratchpad da sessão): **322 certos** (as 64
casas), o porteiro deixa passar 316, **escapam 2** errados, **perde 8 certos**; 9 tabuleiros com casa
arbitrada, nenhum implausível. **Os 1.273 FEN do Dvoretsky** pela camada (`me15_fens.py`): o veto de
hoje (`_plausivel`) recusa 1 — o ilustrativo sem os dois reis (`8/8/p1P5/P7/8/8/8/8`), que é o que a
M-70 quer. **A injeção de 1 casa errada** em cada FEN do Dvoretsky, um tipo de troca por vez, com a
semente 20261207 (pega / n, o veto de hoje): P↔B 19/1.256 (1,5%), K↔Q 1.272/1.272 (o rei some),
cor trocada 6/1.272 (0,5%), peça sumida 0/1.272, peão fantasma 4/1.272 (0,3%), Q↔R 0/729, B↔N 0/549.

**Limiares, escritos antes do "depois"** (primeiro commit da fase):

1. **Os testes** da M-37 (`tests/test_arbitro_legal.py`: `test_lado_desconhecido`,
   `test_arbitra_so_no_top2`, `test_capturas_dos_peoes`, `test_xeque_impossivel`) passam [CI].
2. **Zero falso positivo**: o veto novo não recusa nenhum dos 1.272 FEN do Dvoretsky com os dois reis
   (o ilustrativo sem reis segue ilustrativo, como hoje), e não recusa nenhum dos 322 certos dos 346.
3. **Nenhum certo perdido além dos 8 de hoje** nos 346 (o porteiro com o árbitro novo), e os errados
   que escapam não sobem de 2.
4. **A injeção**, por tipo de troca, registrada (descritiva), com o veto novo pegando **pelo menos** o
   que o de hoje pega em cada tipo.
5. **L-01 (conserto)** na rodada do corpus, nas duas configurações: nenhuma página com mais de 1 erro a
   mais, e o total no máximo 2 a mais; a L-02 fora do que a fase toca (o texto das páginas igual).
6. **AbbyChessCraft**, com `ABBY_PORTAO=1 -m livro_real` além da suíte de sempre: o mesmo conjunto de
   falhas; se o golden dele mudar, a D-7 vai ao usuário antes do fecho.

**O que entrou** (M-37): `diagrama_modelo.capturas_minimas` (o mínimo de capturas que o deslocamento dos
peões de um lado exige, cada peão casado a uma coluna de origem distinta, custo |coluna − origem|),
`capturas_cabem` (por lado, as capturas ≤ 16 − as peças do adversário) e `veto_legal` (o `status()` do
python-chess com os defeitos de xeque — `OPPOSITE_CHECK`, `TOO_MANY_CHECKERS`, `IMPOSSIBLE_CHECK` —
para o lado da legenda, ou para os dois quando ela não diz; sem os dois reis não veta, que é da M-70);
no `diagrama.ler`, o parâmetro `arbitro` (`"hoje"`, o padrão; `"legal"`), o `_arbitrar` com
`so_top2` (a alternativa e o rei promovido só entre as duas leituras mais prováveis da casa) e o
`_veto_legal` depois do `_ilustrativo` (`AVISO_CAPTURAS`, ilustrativo; `AVISO_XEQUE_IMPOSSIVEL`); o
`confiavel` recusa os dois. O `livro` (as três chamadas) e o `pdf_nativo.extrair` passam
`arbitro="legal"`; a janela principal e o AbbyChessCraft, que chamam o `diagrama.ler` direto, ficam no
de hoje.

**O depois** (a árvore com a M-37; os mesmos instrumentos da base):

- **Os 346** (`me15_346.py`, o porteiro com `arbitro="legal"`): **322 certos** (igual), o porteiro deixa
  passar **315** (era 316), **escapam 2** (igual), **perde 9 certos** (era 8). A diferença é um
  tabuleiro só, `board_20260301_172810_256350.png`, cujo rótulo é
  `rnbqkbnr/p2ppppp/1p2P3/2p5/8/2P2N2/PPP2PPP/R1BQKB1R`: a leitura acerta as 64 casas, mas a posição
  **impressa é impossível** — os peões brancos em c2 e c3 exigem uma captura, e as pretas têm as 16
  peças —, e a contagem de capturas a faz ilustrativa, como a M-37 manda. Os 9 tabuleiros com casa
  arbitrada eram todos errados e já recusados; com o árbitro legal, 8 deles deixam de ganhar um rei
  fora das duas leituras mais prováveis e ficam ilustrativos (sem os dois reis), e 1 segue arbitrado
  (outra casa); nenhum passa, antes ou depois.
- **Os 1.273 FEN do Dvoretsky**: o veto novo (o de hoje + capturas + xeque) recusa o mesmo 1 de hoje (o
  ilustrativo sem reis); **0 falso positivo nos 1.272 com os dois reis**.
- **A injeção de 1 casa errada** (pega / n, hoje → legal), no Dvoretsky: P↔B 19 → 74/1.256 (1,5% →
  5,9%), K↔Q 1.272 → 1.272/1.272, cor trocada 6 → 66/1.272 (0,5% → 5,2%), peça sumida 0 → 10/1.272
  (0,8%), peão fantasma 4 → 30/1.272 (0,3% → 2,4%), Q↔R 0 → 35/729 (4,8%), B↔N 0 → 55/549 (10,0%).
  **Sem a regra das capturas** (só o xeque e o top-2) os números do Dvoretsky são **os mesmos**: nos
  finais o adversário já perdeu peças, e a contagem nunca aperta. Nos rótulos dos 346 (posições de
  abertura e meio-jogo, `me15_fens_346.py`), com e sem a regra: peão fantasma 5 → 26 e 5 → 6/346, cor
  trocada 7 → 12 e 7 → 10/346, P↔B 14 → 15 e 14 → 14/344, B↔N 2 → 3 e 2 → 2/237, Q↔R 6 → 6/253 nos
  dois; o tabuleiro impossível conta como "pego" em cada tipo em que foi sorteado. O ganho da regra
  das capturas está no peão fantasma em posições com os exércitos inteiros (~20 de 346), e **nenhum
  erro real** dos 346 nem do Dvoretsky é pego só por ela.
- **L-01 (conserto)**, nas duas configurações (`rodada_do_corpus.py`, rodadas `2026-12-07-154441` e
  `-154524` na base, `-154833` e `-154921` com a M-37): as predições são **idênticas** às da base
  (sha256 `730dbcf656b1`), CER 0,91% nas quatro; a L-02 fora do que a fase toca segue (o texto igual).
- **AbbyChessCraft**: a suíte de sempre contra a exportação limpa (commit 91a4576 dele) dá as **mesmas 6 falhas** da linha de base. O `ABBY_PORTAO=1 -m livro_real` dá **5 falhas, as mesmas na base (`9edd243`) e com a M-37**: o tempo do índice com o servidor, um `IndexError` no "Enter ensina" e três por ambiente (a exportação não tem o `custom_model.pth` nem a base de treino). Com os pesos copiados, a ordem das colunas do Yusupov e o `test_diagramas` (o que passa por `diagrama.ler`/`confiavel` numa página real) passam nas duas pontas. A catraca das 7 páginas, que precisa da base de treino, rodou pela árvore principal com a M-37: a chave dela mudou só pelo commit do core (a referência é do `70e6a86`), e a medida (`catraca.py --medir-para`) **não viola a referência** — 0 casas erradas e 7 diagramas casados (iguais), 320 erros de texto (eram 331), 0 linhas perdidas (era 1). O golden dele não muda: o `diagrama.ler` que ele chama segue no árbitro de hoje. **Passa**; a D-7 não é chamada.

**Os limiares:**

1. **Os testes** — `tests/test_arbitro_legal.py` ganhou a seção da M-37 (`test_lado_desconhecido`,
   `test_xeque_impossivel`, `test_capturas_dos_peoes`, `test_arbitra_so_no_top2`,
   `test_o_padrao_e_o_arbitro_de_hoje`); os 15 passam [CI].
2. **Zero falso positivo** — no Dvoretsky **passa** (0 dos 1.272); **nos 346, falha por um**: a regra
   das capturas recusa 1 dos 322 certos, a posição impossível que o livro imprimiu.
3. **Nenhum certo perdido além dos 8** — **falha por um** (9), o mesmo tabuleiro; os errados que
   escapam não sobem (2). Sem a regra das capturas daria 316, 8 e 2: o único `AVISO_CAPTURAS` dos 346
   é esse tabuleiro, e o veto de xeque não o recusa.
4. **A injeção** — registrada; o veto novo pega pelo menos o que o de hoje pega em todos os tipos.
   **Passa.**
5. **L-01 (conserto)** — predições idênticas nas duas configurações. **Passa.**
6. **AbbyChessCraft** — o mesmo conjunto de falhas nas duas pontas, a catraca sem violação. **Passa.**

O que falha é a regra das capturas, e só ela; o xeque e o top-2 passam todos os limiares. Pelo que a
fase é — veto que não recusa posição certa —, a decisão vai ao usuário: manter a regra como a M-37 a
escreve (e o desvio do limiar 2/3 declarado), ou tirar a contagem de capturas do veto (a M-37 fecha
parcial, com estes números). Suíte da exportação limpa com a M-37: 4.771 passed.

**A decisão** (2026-12-07): o usuário escolheu **"Tirar a regra"**. A contagem de capturas dos peões sai
do veto, e a M-37 fecha **parcial**: o xeque impossível e a troca só entre as duas leituras mais
prováveis ficam; a contagem, não. Saem `capturas_minimas`, `capturas_cabem` e o `AVISO_CAPTURAS`
(ficam no `f0f3f38`, se um dia voltarem medidos de novo). O `test_capturas_dos_peoes` passa a dizer a
decisão: o diagrama do livro impossível pelas capturas sai com o FEN impresso nos dois árbitros, e o
porteiro diz o mesmo dos dois; o xeque impossível segue vetado. Controle: o teste novo **falha** sobre o
código do `f0f3f38` (o aviso de ilustrativo aparece com o árbitro legal) e passa sem a regra.

**A remedida** (o código do fecho; os mesmos instrumentos, `me15_346.py final legal`,
`me15_fens_final.py`, `me15_fens_346_final.py`):

- **Os 346**: 322 certos, o porteiro deixa passar **316**, escapam **2**, perde **8** — os números da
  base. Nenhum tabuleiro muda de "passa" ou de "certo" em relação à base; mudam as casas lidas de 9,
  os 9 que o árbitro de hoje arbitrava, todos errados e recusados antes e depois (8 ficam ilustrativos,
  sem o rei inventado fora das duas leituras mais prováveis; 1 é arbitrado noutra casa).
- **O Dvoretsky**: 0 falso positivo nos 1.272 FEN com os dois reis; a injeção igual à do `f0f3f38`
  (P↔B 5,9%, cor trocada 5,2%, peça sumida 0,8%, peão fantasma 2,4%, Q↔R 4,8%, B↔N 10,0%, K↔Q 100%).
- **Os rótulos dos 346**: 0 falso positivo; a injeção, hoje → fecho: cor trocada 7 → 10/346, peão
  fantasma 5 → 6/346, os outros tipos iguais (Q↔R 6/253, P↔B 14/344, B↔N 2/237, K↔Q 346/346, peça
  sumida 0/346).
- **L-01**: as rodadas `2026-12-07-162604` (sem léxico) e `-162640` (com léxico) têm as predições **idênticas** às da base (sha256 `730dbcf656b1`), CER 0,91%. Passa.
- **AbbyChessCraft**: contra a exportação limpa do fecho, as **mesmas 6 falhas** da suíte de sempre; com os pesos copiados, a ordem das colunas do Yusupov e o `test_diagramas` do `livro_real` passam (3 de 3); a catraca das 7 páginas, pela árvore principal com o código do fecho, **sem violação** da referência (0 casas erradas, 7 diagramas casados, 320 erros de texto). Passa.

**Os limiares, no fecho:** 1 (os testes) passa [CI]; **2 passa** (0 falso positivo no Dvoretsky e nos
346); **3 passa** (316 passam, 8 perdidos, 2 escapam); 4 passa (o veto do fecho pega pelo menos o de
hoje em todo tipo, nos dois conjuntos); 5 passa; 6 passa.

**Fechada em 2026-12-07**, com a M-37 parcial pela decisão do usuário. Suíte da exportação limpa do
fecho: 4.771 passed.

**Nota** (2026-12-07, no começo da ME-16): a tabela das dependências pede a **ME-02b (M-60) fechada**
antes da ME-15, e ela começou e fechou sem ela — não foi visto na hora. Nenhum limiar da ME-15 usa o
M-60 (os 346, os FEN do Dvoretsky, a injeção, a L-01 e o AbbyChessCraft); o registro fica como está.

### Registro da ME-16

**Em andamento** (começou em 2026-12-07, a pedido do usuário — "Push e ME-16" e, depois, "M-59 e giro
real" —, com a ME-15 fechada e no origin). **Começa sem a ME-02b**, que a tabela das dependências pede
(duro: o `teste` do M-60 é onde a métrica primária da M-38 se decide). Pela decisão do usuário, a fase
faz primeiro o que não precisa dele: a **M-59** (identidade no caminho do livro, pela paridade) e o
**giro real dos livros**, que decide se a M-38 se implementa. Com o p95 do giro abaixo de 3°, a M-38
fecha `transferida` sem implementar e a ME-16 fecha sem o M-60; com 3° ou mais, a fase para ali e
espera a ME-02b.

**O que muda** (M-59): `core/figura_do_tabuleiro.py`, com `decidir(cinza, tab, *, orientacao, legenda,
cabecalho, …) -> DecisaoDaFigura` — a leitura (`diagrama.ler` com o árbitro legal), o porteiro, a
leitura estável da borda, o lado da legenda e o lado pela legalidade —, extraída de
`livro._figura_do_diagrama`; importa `diagrama`, `lado_a_jogar` e `render_diagrama`, nunca `livro` nem
`pdf_nativo`. O desenho fica em cada caminho. O `livro` passa a decidir por ela (paridade); o
`pdf_nativo._figura_da_imagem` também, e ganha o que não tinha (T-9): a leitura estável e o lado pela
legalidade, com `lado_origem="legalidade"`. Os rótulos e a legenda da imagem, que o `pdf_nativo` não
junta, entram vazios: a orientação segue "branca", com o aviso de hoje.

**A base** (`13f5150`; `me16_figuras.py` e `me16_giro.py` no scratchpad da sessão):

- **O caminho do livro**: 73 páginas de seis livros digitalizados (Yusupov, Chess Evolution 1, p. 30–45 e 47; Nunn p. 230–240; Aagaard, Calculation, p. 28–40; Razuvaev p. 50–60; Seirawan p. 30–40; Darcy Lima p. 40–50), com as opções da régua e o diagrama desenhado: **131 figuras** — 93 desenhadas (o lado: 59 pela convenção, 33 pela legenda, 1 pelo lance), 13 recortadas pelo porteiro e 25 faixas. Com a leitura candidata ligada, as mesmas 131, iguais campo a campo fora a candidata.
- **O Khenkin pelo `pdf_nativo`** (a camada forçada, 457 páginas): **1.399 figuras** — 93 desenhadas, todas com o lado pela convenção; 1.173 tabuleiros recortados pelo porteiro (a peça mais fraca entre 49% e 57% na maioria: a hachura do livro); 133 imagens que não são tabuleiro.
- **A rodada do corpus**: as predições do `13f5150` (sha `730dbcf656b1`, CER 0,91%).

**Limiares, escritos antes do "depois"** (primeiro commit da fase):

1. **Os testes** da M-59 passam [CI]: `tests/test_homografia.py::test_mesma_figura_pelos_dois_caminhos`
   (a mesma imagem de tabuleiro, decidida pelo caminho do livro e pelo do `pdf_nativo`, dá o mesmo FEN, o
   mesmo lado e a mesma procedência) e a varredura que recusa `livro` e `pdf_nativo` entre os imports de
   `core/figura_do_tabuleiro.py` (o ciclo desfeito na PD-22 não volta).
2. **A paridade no caminho do livro** (L-02): as figuras das 73 páginas iguais campo a campo (origem,
   FEN, lado, procedência, aviso, orientação, coordenadas, caixa, o SHA do PNG e a candidata) nas duas
   configurações, sem e com a leitura candidata; e a rodada do corpus com as predições idênticas (sha
   `730dbcf656b1`).
3. **O Khenkin** (descritivo, pelo `pdf_nativo`): as figuras da imagem antes e depois, campo a campo —
   quantas ganham o lado pela legalidade e quantas passam a desenhar pela leitura estável. Nenhuma que
   desenhava deixa de desenhar, e nenhuma muda a colocação das peças (o FEN até o lado).
4. **O giro real** (a condição da M-38): o p95 do |giro| dos tabuleiros que o detector acha (o
   `deteccao_de_tabuleiro.detectar` com o piso de produção) em até 120 páginas espaçadas de cada um dos
   oito livros do `PDF/` lidos pelo OCR (todos menos o Dvoretsky, nascido digital) e nas páginas de
   `Box/`, a 300 dpi, sem endireitar, como o `livro` lê. O instrumento foi calibrado antes: a página 21
   do Aagaard (Calculation) girada de 0,5° a 10° é lida com o giro pedido mais o dela (0,21°), com erro
   ≤ 0,25°. **p95 < 3° → a M-38 fecha `transferida`**, sem implementar; **≥ 3° → a fase para** e espera
   a ME-02b. O p95 de cada livro vai junto, e os 346 da F8.4 (recortes) à parte; se algum livro passar
   de 3° com o conjunto abaixo, a decisão vai ao usuário.
5. **AbbyChessCraft**: o mesmo conjunto de falhas na suíte de sempre e no `ABBY_PORTAO=1 -m livro_real`
   (as 5 da exportação limpa), e a catraca das 7 páginas sem violação. O `pdf_nativo.extrair` que ele
   chama passa a dar o lado pela legalidade: se o golden dele mudar, a D-7 vai ao usuário.

**O giro real, medido** (o instrumento antes: a página 21 do Aagaard, Calculation, girada de 0,5° a 10°,
é lida com o giro pedido mais o dela, 0,21°, com erro ≤ 0,25°). O `detectar` não devolve os cantos
sempre na mesma ordem; o giro de cada tabuleiro é a média das quatro bordas, cada uma reduzida a
(−45°, 45°]. Nos oito livros e no `Box/`, **1.340 tabuleiros, p95 do |giro| 0,45°**, p99 0,75°, máximo
1,35°, **nenhum com 3° ou mais**:

| Livro | Tabuleiros | p95 | Máximo |
|---|---|---|---|
| Aagaard, Calculation | 126 | 0,40° | 0,87° |
| Aagaard, Attacking Manual | 269 | 0,35° | 0,42° |
| Darcy Lima | 68 | 0,77° | 1,35° |
| Nunn, Rook Endings | 206 | 0,39° | 0,72° |
| Razuvaev | 50 | 0,53° | 0,76° |
| Seirawan | 102 | 0,66° | 0,74° |
| Yusupov, Chess Evolution 1 | 256 | 0,35° | 0,85° |
| Yusupov, Complete | 255 | 0,32° | 0,50° |
| `Box/` | 8 | 0,46° | 0,46° |

Os 346 da F8.4, à parte: o detector acha 213 tabuleiros nos 346 recortes, p95 0,27°. O máximo, 43°, é
um falso tabuleiro de 2×2 casas dentro de um recorte que já é o tabuleiro inteiro (pontuação 0,16), não
um giro. Com o p95 abaixo de 3° no conjunto e em cada livro, **a M-38 fecha `transferida`** sem
implementar (PD-30 no `ROADMAP_PENDENCIAS.md`), e a ME-16 fecha sem o M-60.

**A M-59, medida** (o código da fase; os mesmos instrumentos):

- **O caminho do livro**: as 131 figuras das 73 páginas são **idênticas byte a byte** às da base, nas
  duas configurações (sem e com a leitura candidata): a origem, o FEN, o lado, a procedência, o aviso, a
  orientação, as coordenadas, a caixa, o SHA do PNG e a candidata.
- **A rodada do corpus**: as rodadas `2026-12-07-171501` (sem léxico) e `-171612` (com léxico) têm as
  predições **idênticas** às da base (sha256 `730dbcf656b1`), CER 0,91%.
- **O Khenkin pelo `pdf_nativo`**: as mesmas 1.399 figuras, e **111 tabuleiros passam a desenhar** pela
  leitura estável da borda (93 → 204 desenhados). Os 111 eram recortes que o porteiro barrava pela peça
  mais fraca entre 85% e 98%; as duas expansões da borda repetem a mesma posição legal, e o tabuleiro
  sai desenhado, com o aviso de hoje da orientação não confirmada. **Um ganha o lado pela legalidade**
  (p. 93, `kq6/nb6/1N6/…`: com as brancas a jogar, o rei preto estaria em xeque), com
  `lado_origem="legalidade"`. **Nenhum** que desenhava deixa de desenhar, e **nenhum** muda a colocação
  das peças. Conferidos a olho, 24 dos 111 (sorteados, semente 16; o recorte da página ao lado do FEN
  desenhado): **os 24 certos casa a casa**.
- **Os testes**: `tests/test_homografia.py` com quatro — a mesma figura pelos dois caminhos (FEN, lado
  e procedência), a legenda que manda no lado, o porteiro que reprova pelos dois e a varredura dos
  imports de `core/figura_do_tabuleiro.py`. Controle: sobre o código da base (com o módulo novo ao
  lado, sem uso), **falham** a mesma figura (o `pdf_nativo` dava `w` pela convenção onde o livro dá `b`
  pela legalidade) e o porteiro (o `pdf_nativo` desenhava o que o livro recorta); passam com a M-59. Dos três testes que a spec dá
  como chamando os nomes privados, só o `test_f26_livro` chamava (`_ajustar_lado_por_legalidade`, agora
  `figura_do_tabuleiro.ajustar_lado_por_legalidade`); o `test_f97_moldura_e_corpo` e o
  `test_lado_a_jogar` passam sem mudança.
- **AbbyChessCraft** (commit `91a4576` dele): contra a exportação limpa, as **mesmas 6 falhas** da suíte
  de sempre. O `ABBY_PORTAO=1 -m livro_real`, com os pesos copiados, dá **2 falhas e 25 passed, o mesmo
  na base (`13f5150`) e com a M-59**: o tempo do índice com o servidor e a catraca, que falha pela chave
  (a referência é do `70e6a86`). A catraca das 7 páginas, medida pela árvore principal
  (`catraca.py --medir-para`), **não viola a referência**: 0 casas erradas, 7 diagramas casados, 319
  erros de texto (eram 331), 0 linhas perdidas. Os 319 são os mesmos com o código da base na mesma
  árvore, medidos logo depois: o caractere a menos que na medida da ME-15 (320) vem da base de treino
  (o cache do k-NN foi regravado entre as duas), não da M-59. Nenhum teste dele muda de resultado, e a
  D-7 não é chamada.

**Os limiares, no fecho:** 1 (os testes) passa [CI]; **2 passa** (as 131 figuras idênticas nas duas
configurações, a rodada com as predições idênticas); **3 passa** (111 passam a desenhar, 1 ganha o lado
pela legalidade, nenhum perdido nem mudado); **4: o p95 do giro é 0,45°**, e a M-38 fecha `transferida`
(PD-30); 5 passa.

**Fechada em 2026-12-07**, com a M-59 feita e a M-38 transferida pela condição da fase, sem a ME-02b.
Suíte da exportação limpa: 4.775 passed.

### Registro da ME-02a

**Fechada: "o por construção não decide"**, depois de parar na L-09 e de o usuário mudar a spec — a v2.1, no fim deste registro (começou em 2026-12-07, a pedido do usuário — "Push e ME-02a" —, com a
ME-16 fechada e no origin). Corre em paralelo ao núcleo (ME-00e fechada); a ME-02b, que as próximas do núcleo (ME-11a,
ME-12) pedem, vem depois dela.

**O que muda:**

- `config.paths.deposito_de_predicoes()` (`PYBOXEDITOR_DEPOSITO_DIR`, reapontada pelo `conftest`).
- `core/por_construcao.py`: os níveis da M-03 (N0 a N3, e o N4 nos dois pontos, 150 e 134 dpi, medidos
  à parte e juntos), em Pillow e `numpy.random.Generator(PCG64)` com a semente de
  `sha256(semente, página, nível)`, e a mesma afim levada às caixas da verdade; a verdade da camada (as
  linhas da `rawdict` pelo `EQUIVALENTES` antes do NFKC e da ligadura; a página com glifo fora do mapa
  sai, contada); o casamento húngaro por IoU ≥ 0,5, com o 1:n; o depósito de predições (a chave da
  M-69, e a medida para quando o SHA de uma imagem diverge do manifesto); a recusa fora das versões do
  `constraints.txt`.
- Um gancho em `livro.extrair_pagina`, do tipo do `podar`, que devolve as linhas (topo, esquerda,
  altura, coluna, texto) antes das passadas. Sem o gancho, a leitura é a de hoje (L-02).
- `core/coleta.py`: o `Coletor` ganha `origem_sha256`, que vai ao nome do arquivo e atravessa o
  `promover`, e recusa as páginas dos PDFs dos dois corpora e das réguas externas pelo SHA-256 (M-26).
- `scripts/medidas/medir_por_construcao.py` (as três medidas da M-09, separadas) e
  `scripts/medidas/medir_simbolos.py` (M-03 e M-04: recall e precisão por classe dada a segmentação
  certa, a confusão por par, AUROC e ECE por família); a saída em `benchmarks/por_construcao/`, só
  números, prefixos, SHA e caixas.

**A base** (`1aefa9b`):

- **Nenhum corpus por construção** existe; a única régua de leitura é o real: as 4 páginas do corpus,
  CER 0,91% (47 erros de caractere; rodadas `2026-12-07-171501` e `-171612`, predições `730dbcf656b1`).
- **O livro**: o Dvoretsky (`87dc42e279f7cd91…`, 816 páginas, aceito inteiro pela camada, a figurina no
  mapa). Os 15 capítulos começam nas páginas 17, 156, 175, 194, 219, 256, 284, 327, 350, 556, 580, 613,
  642, 674 e 709 (o título "Chapter N" fora do sumário); o 1 (139 páginas) e o 9 (206) são os grandes.
- **Os pesos do L-10**: `6b613d072843194d…` (produção) e `1a5300573d2b3c34…` (o retreino de 11-09,
  recusado pela notação no real: 0,97% → 1,99% na medida de 11-12).
- **As 13 páginas rotuladas**: as de `calibracao_de_pagina.paginas_rotuladas()` (14 nesta máquina)
  menos a `Box/XADREZ_BÁSICO…pg003`, que é régua externa (L-12). Duas delas (`A Matter of Endgame
  Technique… pg100` e `Grandmaster versus Amateur pg012`) estão só na árvore do usuário, fora do git.

**O conjunto, fixado antes de medir:** 150 páginas do Dvoretsky sorteadas pela semente pública **2**
entre as elegíveis (da página 17 em diante, com texto na camada; a que tem glifo fora do mapa sai e é
contada, e o sorteio repõe); dividido **por capítulo**: os capítulos em ordem de
HMAC-SHA256(sal, capítulo) vão ao `teste` até ele ter ≥ 50 das 150 páginas, e o resto é o `dev`. O sal é
gerado uma vez (`secrets`), mora em `gabarito_trancado_dir()` e não se imprime; o git leva só as páginas
do `dev`, a contagem do `teste` e o SHA-256 da lista dele. O contador `consultas_ao_teste` começa em 0
com m = 6; o `--teste` grava no registro só o bit, a estimativa pontual e o SHA-256 do JSON completo,
que fica em `pasta_das_rodadas()/selado/`. A ME-02a **não consulta** o `teste`.

**Limiares, escritos antes do "depois"** (primeiro commit da fase):

1. **Os testes [CI]**, em `tests/test_por_construcao.py`: `test_rotulo_vem_do_mapa` e
   `test_niveis_reproduziveis` (M-03, PDF sintético em `tmp_path` com a `SkakNew-Figurine` e a
   `NotoSansSymbols2` do repositório), `test_funcao_da_camada_recusada`, `test_casamento_hungaro` e
   `test_glifo_fora_do_mapa_sai` (M-09), `test_deposito_reaproveita` e `test_sha_divergente_para`
   (M-69), `test_coletor_recusa_corpus` e `test_promover_preserva_a_origem` (M-26). Cada um falha
   sobre o código da base (o controle).
2. **L-02 do gancho**: com o gancho desligado, a rodada do corpus nas duas configurações dá as
   predições `730dbcf656b1`; com ele ligado, também (o gancho só observa).
3. **L-11, a verdade da camada**: 20 páginas do `dev` sorteadas (semente 11), a verdade de cada uma
   conferida contra a página renderizada por um agente pelo protocolo da M-75, e os 20 FEN à vista;
   **≤ 1 discrepância a cada 1.000 caracteres**. Se passa disso, corrige-se o extrator antes de medir
   qualquer outra coisa.
4. **A fumaça do L-10** (M-69): 15 páginas do `dev` (semente 69), nos seis pontos (N0 a N3, N4 a 150 e
   a 134 dpi), nos três braços — produção, recusado e o A/A (produção com outra semente de degradação,
   **7**). Passa quando o recusado sai **pior na notação** que a produção na estimativa pontual e o
   intervalo do A/A inclui o zero; senão a fase **fecha cedo**, "o por construção não decide", e as
   melhorias da Onda 4 fecham "recusada: a régua não decide".
5. **L-10, no `dev` inteiro**: (a) o intervalo de 95% da notação (bootstrap pareado, a página como
   cluster com os níveis dentro dela, B = 10.000, semente 10, sobre a razão de somas de erros por
   caractere de notação nas linhas casadas da medida (a) da M-09, o reconhecimento) **exclui o zero no
   sentido da piora**; (b) o do A/A **inclui o zero**. Os dois,
   ou a fase fecha "o por construção não decide".
6. **L-09**: os níveis ficam os da M-03 (a tabela é fechada); a calibração nas 13 rotuladas diz, por
   página, o nível que casa com ela pela taxa de acerto dada a segmentação certa (`medir_simbolos`), e
   se alguma cai fora de [N0, N4] a fase para e vai ao usuário (mudar a M-03 é mudar a spec). A
   conferência, **só nas 4 do corpus**: o CER do nível mais leve ≤ o CER real ≤ o do mais pesado, em
   prosa e em notação, **e** os 10 pares de confusão mais frequentes no real entre os 20 primeiros do
   nível que casa com ele.
7. **O registro leva**: as três medidas da M-09 separadas (reconhecimento, ordem por τ de Kendall, fim
   a fim) por nível; o **pareto por causa** dos erros do real e do `dev`; a tabela do `6b613d…` por
   nível e por "fonte vista no treino" — que sem a M-26 nos recortes da base e sem a M-51 (ME-02b) sai
   **`desconhecida`** para as fontes do Dvoretsky, e diz isso; o tempo de parede de cada braço; e, se a
   execução em paralelo entrar, a L-02 dela contra a serial.
8. **AbbyChessCraft**: o mesmo conjunto de falhas na suíte de sempre (ele não importa `core.coleta`, só
   `LearningService(data_dir=…)`, que não muda).

**Os testes** (limiar 1): os dez de `tests/test_por_construcao.py` passam (os nove do limiar e
`test_manifesto_cobre_os_corpora`, que confere que o manifesto da M-26 tem os SHA dos PDFs dos dois
corpora e da régua externa). Controle: sobre o código da base (a exportação de `4930160`, com o achador
do pacote editável tirado do `sys.meta_path`, que senão resolve o módulo novo da árvore de trabalho), o
arquivo **falha na coleta**, e os dez com ele. Mais fino, a base com o `core/por_construcao.py` e o
`config/paths.py` da fase ao lado: **falham seis** — os três da verdade (`_glifos` sem o `flags` que
preserva a ligadura) e os três da M-26 (sem `origem_sha256`, `sha256_do_arquivo` nem
`livros_recusados`) — e passam os quatro que só exercem o módulo novo (os níveis, o casamento, o
depósito duas vezes).

**L-02 do gancho** (limiar 2): as quatro rodadas do corpus com o código da fase, `2026-12-07-191625`
(sem léxico) e `-191723` (com léxico) com o gancho desligado, `-191818` e `-191917` com ele ligado em
toda página (o `observar_linhas` recebe as 174 linhas das 4 páginas): as **predições `730dbcf656b1`**
nas quatro, as mesmas da base, CER 0,91% (47 erros de caractere), o disjuntor não dispara. **Passa.**

**A fumaça do L-10** (limiar 4; as 15 páginas da semente 69, nos seis pontos, nos três braços; os
JSON em `benchmarks/por_construcao/fumaca_*.json`). O CER por nível da produção (`6b613d…`, semente 2),
no reconhecimento (as linhas casadas):

| nível | prosa | notação | total | fim a fim | sem linha | linha espúria | τ médio |
|---|---|---|---|---|---|---|---|
| N0 | 0,41% | 0,88% | 0,54% | 1,18% | 30 | 1 | 1,00 |
| N1 | 0,33% | 1,40% | 0,61% | 1,83% | 41 | 5 | 1,00 |
| N2 | 52,3% | 42,4% | 49,7% | 53,1% | 59 | 40 | 1,00 |
| N3 | 17,3% | 31,6% | 21,1% | 30,8% | 72 | 38 | 0,92 |
| N4 (150) | 0,39% | 2,17% | 0,86% | 2,58% | 41 | 15 | 1,00 |
| N4 (134) | 0,52% | 3,45% | 1,30% | 3,36% | 51 | 12 | 1,00 |

- **O recusado contra a produção, na notação**: 13,43% → 13,46%, Δ = **+0,04 pp** (intervalo de 95%
  [−0,19; +0,24] pp). Pior na estimativa pontual, como o limiar pede — mas pelo N3 (31,6% → 32,2%, 33 erros
  a mais; o N2 dá 3); no N0 (0,88% → 0,74%) e no N1 (1,40% → 1,05%) o recusado sai **melhor**, e no N4
  igual ou melhor. Na prosa e no
  total, o recusado sai melhor (Δ −0,29 pp e −0,20 pp, intervalos com o zero).
- **O A/A** (a produção com a semente de degradação 7): Δ −2,14 pp na notação, intervalo
  [−5,49; +0,82] pp — **inclui o zero**, mas largo: 6,3 pp de ponta a ponta, contra os +0,04 pp do recusado. O A/A só
  difere no N2 e no N3: os outros níveis não sorteiam nada, e as imagens das duas sementes saem byte a
  byte iguais (o depósito as reaproveita).
- **O N2 é bimodal**: o sorteio da tinta (o filtro 3×3 de mínimo ou de máximo depois do Otsu) dá, na
  perda, 60% a 98% de CER por página, e no ganho cerca de 1%. Com a semente 2, 52,3% na prosa; com a
  7, 37,3%. É o N2 que alarga o A/A.
- **Passa, por pouco**: o recusado sai pior na notação na estimativa pontual, e o A/A inclui o zero. A
  fase segue para o `dev` inteiro.

**O conjunto, sorteado e selado** (`medir_por_construcao.py conjunto`, antes de qualquer leitura): das
páginas 17 a 816, nenhuma tem glifo fora do mapa nem fica sem texto na camada; as 150 da semente 2 vão
**70 ao `teste`** (6 capítulos, pela ordem do HMAC com o sal) e **80 ao `dev`** (9 capítulos: 3, 4, 7,
8, 9, 11, 12, 13 e 14). O `benchmarks/por_construcao/conjunto.json` leva o `dev`, a contagem e o
SHA-256 da lista do `teste` (`6e224a602874…`), a fumaça (semente 69) e a auditoria (semente 11);
`consultas_ao_teste` = 0.

**L-11, a verdade da camada** (`scripts/medidas/auditar_camada.py`, pelo protocolo da M-75): nas 20
páginas da auditoria, **25.490 caracteres** da verdade em 879 linhas. A leitura independente é o
Tesseract instalado (`eng` do `tessdata_fast`: o `best` que a M-75 nomeia não está na máquina, e baixá-lo
pede o usuário) linha a linha na página limpa (`--psm 7`); em **513 linhas** (14.630 caracteres) os dois
dizem o mesmo depois da tipografia normalizada, e as **366** em que discordam — quase todas por figurina,
que o Tesseract não lê — foram a 37 folhas: o recorte impresso de cada linha e, embaixo, a verdade
desenhada numa fonte comum, com o texto exato no índice. Os 20 FEN, sorteados (semente 11) entre os 28
diagramas das páginas, foram a folhas com o impresso ao lado do desenho do FEN. **Duas anotações
independentes** (cada uma em duas metades, por subagentes que não viram a outra): **0 discrepância** nas
366 linhas e **20 de 20 FEN iguais**, nas duas. O κ fica indefinido (nenhuma variação: as duas sempre
"sem discrepância"); o acordo é de 366/366 e 20/20. **Sensibilidade**, porque um zero de anotador rápido
pode ser carimbo: uma folha-canário de 12 linhas da auditoria, 4 com um erro plantado na verdade (três
figurinas trocadas e um `?` por `!`), a um terceiro anotador cego a isso: **pegou os 4, e nenhum falso**. **0 a cada
1.000 caracteres: passa.** As folhas são texto de livro e ficam fora do repositório.

**L-10 no `dev` inteiro** (limiar 5; as 80 páginas nos seis pontos, 480 imagens por braço; os JSON em
`benchmarks/por_construcao/dev_*.json`; `medir_por_construcao.py comparar dev_producao dev_<braço>`):

- **(a) O recusado contra a produção, na notação**: 11,78% → 11,53%, Δ = **−0,25 pp**, intervalo de 95%
  **[−0,42; −0,09] pp**. O intervalo exclui o zero — **no sentido da melhora**. O por construção diz,
  com confiança, o contrário do real: o peso que o corpus real recusou por piorar a notação (0,97% →
  1,99% na medida de 11-12) sai **melhor** aqui. Por nível, a notação do recusado é melhor no N0 (256 →
  241 erros), no N1 (408 → 325), no N2 (8.133 → 7.763) e no N4 a 134 dpi (983 → 964), e pior no N3
  (7.125 → 7.180) e no N4 a 150 (608 → 671). Na prosa (Δ −0,46 pp, [−0,71; −0,23]) e no total (Δ −0,39
  pp, [−0,58; −0,22]), também melhor. A fumaça já apontava isso nos níveis leves; o +0,04 pp dela vinha
  todo do N3, que nas 80 páginas não pesa o bastante.
- **(b) O A/A** (a semente de degradação 7): na notação, 11,78% → 11,21%, Δ −0,57 pp, intervalo
  [−2,34; +1,19] pp — **inclui o zero**. Na prosa, Δ +0,12 pp [−2,39; +2,67]; no total, Δ −0,11 pp
  [−2,25; +2,09].

**L-10: não passa** — (b) passa, (a) não: o intervalo exclui o zero, mas do lado errado.

**L-09, a calibração** (limiar 6; `scripts/medidas/medir_simbolos.py --paginas dev`, a rede de produção
sobre as caixas do OpenCV casadas com as certas, a mesma régua do `calibracao_de_pagina.coletar`; em
`benchmarks/por_construcao/simbolos_dev.json`, 729 s). Das 13 rotuladas, 12 entram (a `boxes`, com 28
caracteres rotulados, fica abaixo do `MIN_ROTULADOS` = 50, como na calibração da F27). A taxa de acerto
dos níveis, nas 80 páginas do `dev`, e as das rotuladas:

| nível | acerto | letra | algarismo | figurina | pontuação | símbolo |
|---|---|---|---|---|---|---|
| N0 | 93,6% | 94,4% | 98,4% | **67,6%** | 95,1% | 95,9% |
| N1 | 90,8% | 90,8% | 98,1% | 67,6% | 94,4% | 81,8% |
| N2 | 65,4% | 60,3% | 74,8% | 66,6% | 85,1% | 81,6% |
| N3 | 79,0% | 77,8% | 79,6% | 80,6% | 83,7% | 86,4% |
| N4 (150) | 93,1% | 93,3% | 95,3% | 85,6% | 93,3% | 90,5% |
| N4 (134) | 90,4% | 90,6% | 92,6% | 86,5% | 87,7% | 95,6% |
| as 12 rotuladas | 91,0% a 97,9% | 96,1% | 98,1% | 99,6% | 94,4% | 91,4% |

**Onze das doze caem fora** — todas **acima** do nível mais leve (o N0, 93,6%); só a página 22 do
Kasparov (90,96%) cai dentro, no N1. **Pelo limiar, a fase para aqui e vai ao usuário.** A causa, pela
confusão: não é a degradação, é a fonte. O rei da figurina do Dvoretsky sai `⩲` 1.291 vezes no N0 (a
figurina acerta 67,6% contra 99,6% nas rotuladas), e as letras trocam a caixa e a forma (`m→I` 865,
`v→V` 541, `W→w` 235, `s→S` 206): a fonte do Dvoretsky se comporta como uma que a rede não viu, e a página
limpa dela erra mais que as páginas digitalizadas das rotuladas. Sem a figurina, o N0 acerta 95,0% e as
rotuladas 96,2% — ainda fora. O acerto por símbolo mede a fonte junto com a degradação, e a tabela da
M-03 só gradua a segunda. (Se os recortes das rotuladas estão na base de treino não se sabe: a base não
guardava a origem antes da M-26.)

**L-09, a conferência** (só nas 4 do corpus, contra o `dev` da produção; `medir_por_construcao.py real
benchmarks/rodadas/2026-12-07-191625.json --medida dev_producao`, em `benchmarks/por_construcao/real.json`):

- **Prosa, dentro**: 0,66% (N0) ≤ **0,91%** (real) ≤ 41,1% (N2).
- **Notação, fora**: o real (**0,91%**) é **mais limpo que o nível mais leve** (N0, 1,02%). Na fumaça
  (15 páginas) o N0 dava 0,88% e o real cabia; nas 80 não cabe.
- **Os pares, fora**: o real tem 47 erros de caractere em 29 pares, quase todos únicos (só `e→c` aparece
  duas vezes), e o nível que casa com ele pelo CER total é o N1 (1,03%). Dos 10 primeiros pares do real,
  **nenhum** está entre os 20 do N1. Como a ordem dos empates do real é arbitrária, o que decide é que, dos
  29 pares do real, **no máximo um** (`e→c`) aparece entre os 20 primeiros de qualquer nível: nenhuma
  ordem dos empates chega a 10.

**L-09: não passa**, nas duas metades — a calibração (onze das doze fora, todas mais limpas que o N0) e
a conferência (a notação fora; os pares, fora).

**O pareto por causa** (limiar 7), contado em pares de confusão (um par pode ter mais de um caractere):

- **O real** (as 4 do corpus, 29 pares): sobra pontuação 5, segmentação (junta) 4, sobra espaço 4,
  falta espaço 3, letra 3, algarismo → pontuação 2, letra → pontuação 2, e seis causas com 1. Metade
  (14 de 29) é espaço e pontuação.
- **O `dev`, nos níveis leves**: no N0 (370 pares), algarismo → letra 28% (`0→O` à frente), falta
  pontuação 19%, caixa da letra 11%, símbolo → letra 10% (`⨀→O`, `Δ→A`), letra → símbolo 9%; no N1
  (556), símbolo → pontuação 26% (`=→:`), algarismo → letra 21%, falta pontuação 18%; no N4 a 150 dpi
  (604), algarismo → letra 47% (`1→l`); a 134 (1.051), algarismo → letra 34%, pontuação 15%, letra 15%.
- **O `dev`, nos pesados**: no N2 (9.169), segmentação (parte) 46%; no N3 (5.164), algarismo → letra
  16%, segmentação (junta) 11%, segmentação (parte) 10%.
- **Os dois não se parecem**: o real erra espaço e pontuação; o por construção, nos níveis em que o
  CER se parece com o do real, erra algarismo por letra e os símbolos da fonte do Dvoretsky que a rede
  não viu. Na ordem das variantes da Onda 4, o pareto do real é o que vale; o do `dev` não o
  reproduz.

**A tabela do `6b613d…` por nível e por "fonte vista no treino"** (`dev_producao.json`; 80 páginas, a
semente 2; CER do reconhecimento, nas linhas casadas, e do fim a fim, com as passadas dos parágrafos dos
dois lados). A fonte do Dvoretsky sai **`desconhecida`** em toda a tabela: a base de treino não diz de
que livro veio cada recorte (a M-26 só começa a gravar a origem com esta fase, e os recortes de antes
não a têm), e a classificação por medida (M-51) é da ME-02b.

| nível | fonte vista | prosa | notação | total | fim a fim | sem linha | espúria | τ médio |
|---|---|---|---|---|---|---|---|---|
| N0 | desconhecida | 0,66% | 1,02% | 0,78% | 1,47% | 164 | 1 | 1,000 |
| N1 | desconhecida | 0,74% | 1,63% | 1,03% | 2,69% | 207 | 35 | 0,996 |
| N2 | desconhecida | 41,1% | 33,2% | 38,5% | 42,1% | 342 | 182 | 0,995 |
| N3 | desconhecida | 15,6% | 29,4% | 20,2% | 29,3% | 450 | 262 | 0,924 |
| N4 (150) | desconhecida | 0,55% | 2,44% | 1,16% | 3,33% | 240 | 61 | 0,997 |
| N4 (134) | desconhecida | 0,80% | 3,94% | 1,83% | 4,01% | 286 | 49 | 0,998 |
| todos | desconhecida | 9,75% | 11,8% | 10,4% | 13,8% | 1.689 | 590 | 0,985 |

As três medidas da M-09 saem separadas: o reconhecimento (as linhas casadas, mais as linhas sem par de
cada lado), a ordem (o τ de Kendall da ordem de leitura das linhas casadas: ≥ 0,995 em todos os níveis menos o N3,
o de 2° de giro, com 0,92) e o fim a fim (a verdade e a leitura pelas mesmas passadas dos parágrafos), que
dobra ou triplica o CER do reconhecimento nos níveis leves.

**O tempo de parede** (a leitura em série, uma página por vez, nesta máquina, com o aplicativo do
usuário e a suíte de outro projeto rodando ao lado em parte do tempo; a execução em paralelo da M-69 não
entrou, e não há L-02 dela a medir):

| braço | leituras novas | reaproveitadas do depósito | segundos (fumaça + resto do `dev`) | por leitura |
|---|---|---|---|---|
| produção | 480 | 0 | 566 + 2.259 = 2.825 | 5,9 s |
| A/A | 160 | 320 | 349 + 897 = 1.245 | 7,8 s |
| recusado | 480 | 0 | 598 + 1.747 = 2.345 | 4,9 s |

O A/A lê só o N2 e o N3: nos outros níveis a imagem é a mesma da produção, e o depósito a reaproveita
pela chave (o SHA da imagem, as versões e o código da leitura). A medida das três M-09 sobre o depósito
leva 50 s por braço; a dos símbolos, 729 s.

**Desvios, ditos**: (1) a leitura independente da L-11 é o Tesseract `fast` (o `best` que a M-75 nomeia
não está na máquina, e baixá-lo pede o usuário); como o anotador julga o recorte impresso e não o
Tesseract, o desvio só muda quais linhas vão às folhas, e as 366 foram todas. (2) A primeira medida dos
símbolos somava a figurina às letras (a família saía do rótulo depois da equivalência `♔ → K`);
consertado antes do registro, e medida de novo: a acurácia por nível e a calibração saem iguais, só as
famílias e as confusões mudam. (3) Das 13 rotuladas, 12 entram (a `boxes` tem 28 caracteres).

**AbbyChessCraft** (limiar 8; o commit `91a4576` dele): contra a exportação com o código da fase, as
**mesmas 6 falhas** da base (`4930160`), nome por nome — as de espaço e tema da janela, de ambiente —, e
2.914 passed nas duas. Ele não importa `core.coleta`, e a leitura sai idêntica (L-02); o portão do
`livro_real` e a catraca, que o limiar não pede, não rodaram. **Passa.**

**Os limiares, no fecho:** 1 (os testes) passa [CI]; **2 passa** (as quatro rodadas com as predições
`730dbcf656b1`); **3 passa** (0 discrepância em 25.490 caracteres, 20 de 20 FEN); **4 passa**, por
pouco (+0,04 pp, do N3); **5 não passa** (o recusado sai melhor, com o intervalo fora do zero); **6
não passa** (a calibração põe onze das doze rotuladas acima do N0; na conferência, a notação do real cai
fora e os pares não casam); 7: o registro leva as três medidas, os dois paretos, a tabela por nível e o
tempo de cada braço; **8 passa**. O `teste` não foi consultado (`consultas_ao_teste` = 0).

**Parada na L-09, com o usuário.** O limiar 6 manda: com uma rotulada fora dos níveis, a fase para e vai
ao usuário, porque mudar a M-03 é mudar a spec. Sem mudança na spec, os limiares 5 e 6 fecham a fase
**"o por construção não decide"**, e pela §7 da spec (item 2, e "Duas classes de mudança de leitura") a
série volta a só "sem piora": as melhorias da Onda 4 fecham "recusada: a régua não decide" e vão à
`ROADMAP_PENDENCIAS.md`, menos a ME-10 e a ME-13; os consertos não mudam. O que as medidas dizem para a
decisão: **a falha não é de nível, é de fonte.** A página limpa do Dvoretsky erra mais por símbolo que as
digitalizações rotuladas (a figurina dele acerta 67,6%), e nenhuma degradação da tabela torna uma coisa
parecida com a outra. O L-10 invertido é coerente com isso: na fonte do Dvoretsky o peso de 11-09 lê
melhor, e no corpus real lê pior. Mudar a M-03 (mais
níveis, outra calibração) não toca nisso; o que tocaria é a fonte do corpus por construção — uma que a
rede viu, o que a M-51 da ME-02b classifica.

O que fica, decida-se o que for (os nomes da §4.7 que "ficam se recusada"): o `origem_sha256` do
`Coletor` e a recusa dos livros de régua (M-26); o `deposito_de_predicoes` e a `PYBOXEDITOR_DEPOSITO_DIR`
do `config/paths.py`; o `scripts/medidas/medir_por_construcao.py`, o `scripts/medidas/medir_simbolos.py` e
o `benchmarks/por_construcao/`, com as medidas desta fase; e o gancho de leitura (L-02 idêntica), os
níveis e a verdade da camada, que são o que a ME-02b usaria.

**Depois da parada, para a decisão do usuário** (2026-12-07; o usuário respondeu "Mudar a spec"; medidas
exploratórias, fora dos limiares, com os instrumentos no scratchpad da sessão):

- **Nenhum outro livro serve de verdade.** Dos PDFs da pasta `PDF/`, só o Dvoretsky passa pela camada
  (38 de 39 na amostra do `pdf_nativo.amostrar`). O *Attacking Manual I* e o *Yusupov Complete* são
  digitalizações com texto do ClearScan (fontes `Fd…`, a figurina sem Unicode), 0 de 38 e 0 de 40; o
  Rubinstein é ABBYY, 0 de 38. Não há livro nascido digital de fonte vista na máquina.
- **As rotuladas estão na base de treino.** O pHash (32×32, DCT 8×8, a regra da M-51) de cada recorte
  casado com o rótulo, contra os 646.984 recortes da base na mesma classe: em 8 das 12 rotuladas, de
  **74% a 96%** dos recortes têm um gêmeo exato (Hamming 0) na base; nas outras 4 (as duas da
  *Practical Chess Defence* e as p108 e p128 do Kasparov), de 36% a 45%. No controle, 5 páginas do
  Dvoretsky no N0: de 22% a 27% (a mesma letra da Times colide no pHash). A calibração da L-09 compara o
  corpus com páginas que a rede viu no treino: nenhuma página de fora fica tão limpa quanto elas, e a
  metade "calibração" da L-09 não passa com corpus nenhum. É defeito da L-09, não do Dvoretsky.
- **A inversão do L-10 não vem da figurina.** No OCR de produção, a figurina do Dvoretsky sai com **zero**
  erros no N0 e no N1, nos dois pesos (os 67,6% da tabela da calibração são da rede sozinha, sem o
  resto da leitura). Os erros de notação a menos do recusado vêm de um punhado de glifos do livro: o
  zugzwang `⨀` lido `O` (33 vezes na produção, 0 no recusado, no N0 e no N1), o `=` lido `:` (146 → 130
  no N1), o `0` lido `O` (114 → 51 no N1; no N0, ao contrário, 102 → 114); no N4 a 150 dpi o recusado
  piora pelo `x` lido `X` (0 → 63). Uma régua de um livro só é dominada pelos poucos glifos próprios
  dele, e o peso que acerta esses glifos ganha, diga o real o que disser. O "a falha é de fonte" acima
  vale para a calibração; para o L-10, o que decide são esses glifos, não a figurina.
- **Os pares da conferência não têm como passar** com o corpus real de hoje: 47 erros em 29 pares, quase
  todos únicos.
- **Onde há páginas fora do treino** (para a v2.1; a impressão do coletor — `coleta._impressao`, os 32×32
  que a rede recebe — de cada recorte da página a 300 dpi, contra as 204.344 impressões distintas da
  base): as rotuladas, com os boxes do `.box`, saem de 95% a 99% iguais (uma em 1%: rotulada e não
  promovida), e com os boxes do OpenCV de 29% a 93%; o Dvoretsky em N0 e em N4_150, 0%. Nos livros:
  o *Calculation* do Aagaard (4 páginas), o *Attacking Manual I* (2), o Rubinstein (2) e o Seirawan
  (2), **0%**; o *Yusupov Complete*, 0% na p835 e 66% na p2089; a Nunn, de 46% a 79% das p70 às p240
  e 0,1% na p283; o *Chess Evolution 1*, de 20% a 45% nas cinco; o Darcy Lima, de 4% a 10%. O pHash
  d0, mais frouxo, mistura "a página está no treino" com "a fonte do livro está no treino" (o
  *Attacking Manual*, 0% na impressão, sai de 14% a 25% no d0) e não serve para a elegibilidade.
- **Três das quatro páginas do corpus real têm recortes no treino.** A 300 dpi, como a leitura de
  produção rasteriza, a Nunn p237 tem 48% dos recortes com a impressão igual à de um recorte da base,
  a Yusupov p34 45% e a p47 20%; a Aagaard p30, 0%. A rodada do corpus lê o PDF de cada página a
  300 dpi (`--dpi`, padrão 300), e a L-01 vê os mesmos recortes que estão na base — as imagens
  materializadas a 150 dpi do `corpus_v2`, em que nenhuma impressão coincide, não são o que ela lê: o
  zero erro da Nunn p237 e o "sem piora" da L-01 se leem com isso (spec §8b, risco 10).

**Fecho, pela decisão do usuário** (2026-12-07). O usuário respondeu "Mudar a spec" e, entre os
caminhos, "Ampliar o real". A v2.1 da spec (rodada 22) fecha esta fase na saída escrita no "Pronto
quando" — **"o por construção não decide"** — e troca a consequência: em vez de as melhorias da Onda 4
fecharem "recusada: a régua não decide", a régua do ganho passa ao **real ampliado** da ME-02c (M-86,
M-87, L-22, L-23), com páginas dos livros fora do treino pela impressão do coletor (acima). O corpus
por construção fica descritivo: a ME-10 segue nele na L-06 e na L-14, a ME-02b no renderizado e nos
diagramas, e o portão da L-07 só recusa. Os nomes da §4.7 desta fase existem e ficam. Estado:
`fechada`.

### Registro da ME-02b

**Fechada em 2026-12-08** (começou no mesmo dia, a pedido do usuário — "Continua com as
implementações" —, depois de a ME-02c parar; os limiares em `d5f7415`). A ME-02b depende só da ME-02a,
fechada. A ME-11a, a ME-12, a ME-14 e a ME-10
pedem também a ME-02c, e esperam a decisão do usuário sobre ela.

**O que muda:**

- `core/portao_por_classe.py` (M-34, L-07): a lista fechada das classes, o McNemar exato unilateral, o
  Holm, o n mínimo e o efeito mínimo detectável; o conjunto de recortes do portão, gravado uma vez no
  depósito (`deposito_de_predicoes()`), fora do git, e lido pelos dois pesos.
- `core/portao_do_modelo.py`: a `TOLERANCIA` de 0,1 ponto de CER sai; o corpus decide pelo L-01 da linha
  de melhoria e, com o conjunto do portão na máquina, o L-07 decide junto.
- A medida da fonte vista (M-51), a mesma para os glifos e para os diagramas; o renderizado
  (`scripts/medidas/medir_simbolos.py --renderizado`); os diagramas por construção
  (`scripts/medidas/medir_por_construcao.py --diagramas`); a chave `fora_do_treino` de cada fonte em
  `core/dados/fontes_de_diagrama.json`.

**A base** (`96d0b1c`):

- **O portão de hoje** (`portao_do_modelo.avaliar`): recusa o peso novo quando alguma página do corpus de
  4 páginas, ou o total, piora mais de 0,1 ponto de CER. O par de 11-09 (`6b613d…`, produção; `1a5300…`,
  recusado) saiu recusado assim na medida de 11-12 (a notação de 0,97% a 1,99%).
- **O real por classe**: o `dev` do conjunto da ME-02a (80 páginas do Dvoretsky, semente 2) nos seis
  níveis, lido pelo `6b613d…` (`benchmarks/por_construcao/simbolos_dev.json`). Das 49 classes da lista
  abaixo, 33 têm recorte — de 1 por nível (o `⩲` e o `∞`) a 6.572 (o `e`) —, e 16 não têm nenhum: `♙`,
  `⩱ ± ∓ +- -+`, `!! ?? !? ?!`, `□`, `⯹ ⇄ ⌓` e `△ ▼`.
- **Nenhum gabarito renderizado nem diagrama por construção**; `_PISO_DO_REI_PROMOVIDO = 0`, a regra de
  antes da M-70.
- **As bases de treino**: a dos glifos (`pasta_de_treino()`, 646.984 recortes na contagem da ME-02a); a
  dos diagramas, 2.271 resíduos de casa de livros digitalizados (`training_data_diagrama`) e 42.447 de
  tabuleiros (`training_data_diagrama_corpus`).

**Limiares, escritos antes do "depois"** (este commit; nada medido com o código desta fase):

1. **O portão por classe (L-07, M-34).**
   - **A lista** (`CLASSES_DO_PORTAO`, 49, fechada): as seis figurinas `♔ ♕ ♖ ♗ ♘ ♙`; os 23 NAGs da barra
     rápida (`core.nags.NAGS`); `x` e `+` (o `#` e o `=` já são da barra); `a`–`h` e `1`–`8`; e as duas
     que o peso de 11-09 quebrou fora delas, o `0` (lido `O`) e o `.` (as reticências do lance das
     pretas).
   - **A régua de cada classe**: **real** quando a classe tem recorte no real — o `dev` do conjunto da
     ME-02a nos seis níveis, dada a segmentação certa como em `medir_simbolos` (as caixas do OpenCV
     casadas com a camada pelo mapa); **renderizada** (item 3) quando não tem, só das fontes `nao_vista`
     e só se a L-13 passa; senão, "sem régua", listada. No máximo **200 recortes por classe e por
     nível**, sorteados pela semente 2; guardam-se os 32×32 que a rede recebe. O `teste` e a `fumaca`
     não entram.
   - **O teste**: por classe, b = os recortes certos no peso anterior e errados no novo, c = o contrário
     ("certo" como em `medir_simbolos`: a leitura entre as classes aceitáveis do rótulo); p = P(Bin(b + c,
     ½) ≥ b), o McNemar exato unilateral; Holm sobre os p das classes com régua. **Recusa** quando alguma
     classe com n ≥ n mínimo tem p ajustado < 0,05. A classe abaixo do mínimo sai com o efeito mínimo
     detectável e não recusa; se tiver p ajustado < 0,05, sai marcada.
   - **O n mínimo**: o menor n, de 10 em 10, com poder ≥ 0,80 contra +5 pontos de erro, com α = 0,05/49
     no McNemar exato, pelo modelo de pareamento em que o peso novo conserta metade dos erros do anterior
     e erra em outros recortes até somar +5 pontos (por recorte, P(b) = 0,05 + e/2 e P(c) = e/2, com e o
     erro do peso anterior na classe). É o modelo que reproduz os números da L-07, que conta ~30 classes:
     com α = 0,05/30, 390 recortes com e = 2% e 580 com 5% (com os erros independentes, seriam 500 e
     820); com as 49 desta lista, 420 e 630. O **efeito mínimo detectável**:
     o menor aumento, de 0,5 em 0,5 ponto, com poder ≥ 0,80 no n da classe. O n mínimo de cada classe,
     com o `6b613d…` como anterior, vai a este registro.
   - **O corpus**: sai a `TOLERANCIA`; o corpus de 4 páginas decide pelo L-01 da linha de melhoria
     (`rodada.pioras_em_contagem`: nenhuma página ganha mais de 1 erro de caractere, e o total não sobe).
     O `dev` do real ampliado, que a M-34 pede "com o real ampliado pronto", não existe: a ME-02c parou.
   - **Sem o conjunto do portão** na máquina (sem o PDF do Dvoretsky, ou com outro SHA), o L-07 sai "sem
     medida" no veredito, e só o L-01 decide.
   - **A prova**: `tests/test_portao_por_classe.py::test_par_sintetico_que_so_cai_numa_classe` (dois pesos
     falsos que só diferem numa classe: recusado pelo L-07, com a classe nomeada, e passando no L-01); e o
     par de 11-09 continua recusado (local: os dois pesos no conjunto do portão e no corpus, com a régua
     que recusa registrada).
2. **A fonte vista** (M-51; a mesma regra para as fontes de diagrama da M-60).
   - Para cada fonte e cada classe da lista que ela desenha (na Times, também as `a`–`z` da calibração),
     24 variantes — 4 corpos (8, 9, 10 e 11 pt, a 300 dpi) × os 6 níveis da M-03 —, recortadas pela caixa
     da tinta do glifo e reduzidas aos 32×32 da rede; o pHash de
     cada uma (a DCT 8×8 da imagem de 32×32, 64 bits) contra o de todo recorte da mesma classe na base de
     treino (`pasta_de_treino()`) e nas quarentenas `revisao_*`. **f** = a fração das variantes com algum
     gêmeo a Hamming ≤ 4. A fonte **desenha** a classe quando todo código dela está no `cmap` Unicode da
     face (3,1 ou 3,10) e há tinta em ≥ 12 das 24 variantes (o glifo vazio não conta); f se toma sobre
     as variantes com tinta.
   - **`nao_vista`** quando f = 0; **`vista`** quando f ≥ 0,5; **`desconhecida`** entre os dois. Só o par
     `nao_vista` entra.
   - **A calibração na Times** (vista: é a primeira das faces semeadas, a `FACES` do
     `importar_letras.py`): a regra só vale se a Times
     New Roman sai `vista` em ≥ 90% das classes `a`–`z`; senão todo par sai `desconhecida`. Na CI, o
     `tests/test_por_construcao.py::test_fonte_vista_por_medida`, com uma base sintética.
   - **As candidatas**: todo arquivo de fonte de `C:\Windows\Fonts`, de `assets/fonts/` e de `fonts/`
     rastreado pelo git cujo `cmap` desenha alguma das 16 classes sem real ou alguma das que validam a
     L-13 — fora a `SimbolosDeXadrez.ttf`, proibida pela M-51, e as de `cmap` só de símbolo (3,0: a
     Wingdings, a Symbol), que põem desenho qualquer no lugar do `+` e do `!` —, com o SHA-256 no
     registro; cada face de um `.ttc` conta como uma fonte.
   - **Nos diagramas** (M-60): cada uma das 24 casas (12 peças × 2 cores) de cada fonte do
     `fontes_de_diagrama.json` vira o resíduo que a base guarda (`treino_diagrama`), em 4 lados de casa
     (32, 40, 48 e 56 px) × 6 níveis; o pHash contra as amostras da mesma peça e cor das duas bases de
     diagrama. A fonte é **`fora_do_treino: true`** só com as 24 casas `nao_vista`; `false` com alguma
     `vista`; senão `"desconhecida"`.
3. **O renderizado (M-51) e a validade dele (L-13).**
   - **As fontes do renderizado**: das que têm algum par `nao_vista` entre as 16 classes sem real, as
     **quatro** com mais desses pares (o empate pelo nome do arquivo e pela face) — quase toda fonte do
     Windows desenha o `±` e o `∞`, e o renderizado de todas não caberia. Por fonte e por classe `nao_vista`
     dela: **100 linhas por nível** (600 casos), compostas pela semente 2 no molde `12.♘f3 ⩲` e
     `23.♖xe4 +–` — o número, a peça, a casa e o símbolo —, a classe na fonte, e o resto também quando ela
     desenha letra e algarismo, senão na Times; a peça é a figurina quando a fonte a desenha, senão a
     letra. A 300 dpi, pelos níveis da M-03. A verdade é o texto composto, com a caixa de cada caractere;
     a medida, a de `medir_simbolos` (a segmentação certa).
   - **A L-13**, classe a classe, só nas classes que têm real com recall ≥ 0,90 ou n ≥ 800 (no
     `6b613d…`): a diferença de recall (renderizado − real) com o intervalo de 95% de Newcombe inteiro
     dentro de ±5 pontos, ou a razão das taxas de erro com o intervalo de Katz dentro de [0,5; 2]. O
     renderizado de uma fonte entra no portão só se passa em **todas** as classes validáveis que ela
     desenha. Que a validade se transfira às classes sem real (`± ⩲ □`…) é **suposição**, e fica escrita.
4. **Os diagramas por construção (M-60, L-20) e o τ da M-70.**
   - Só com fonte `fora_do_treino: true`. Sem nenhuma, a M-60 não gera diagrama, a L-20 sai "sem fonte",
     o `_PISO_DO_REI_PROMOVIDO` fica 0 e a pendência da ME-00e continua.
   - **As posições**: os estratos de ≤ 8 e de 9 a 16 peças, dos 1.273 FEN do Dvoretsky (a camada; só os
     com os dois reis); os de 17 a 24 e de 25 a 32, do replay das partidas do Kasparov (EPUB) nos
     meios-lances 20 a 60. Por estrato, posições sorteadas pela semente 2 até toda cela (12 peças × 2
     cores de casa) ter ≥ 50, com teto de 2.000.
   - **O desenho**: a 352 px (o da `ida_e_volta` do `medir_fonte_diagrama`), na fonte, com a hachura
     dela, girado e degradado pelos seis níveis da M-03; lido pelo leitor de produção.
   - **A L-20**: por estrato, o FEN exato (o `board_fen` igual) dentro do intervalo de 95%
     (Clopper-Pearson) do FEN exato dos 346 tabuleiros da F8.4 (`Diagramas-outro-projeto`), se na
     máquina; senão descritivo.
   - **O τ**: as mesmas posições sem um rei (o branco em metade, o preto na outra, pela semente 2), em que
     toda promoção a rei é falsa; τ = o menor piso, de 0,01 em 0,01, com zero promoções nelas e zero
     promoções em casa errada nas posições inteiras, por estrato. O do estrato ≤ 8 (o do Dvoretsky, o
     livro da série) vai à produção como conserto, com o L-01 no corpus e o L-02 fora dos diagramas que
     ele mexe; o dos outros estratos, descritivo.

**O depois** (medido em 2026-12-08 com o código desta fase; o anterior é sempre o `6b613d…`):

1. **O portão por classe (L-07).**
   - **O conjunto** (`medir_simbolos.py --portao --paginas dev`, 924 s): 33.516 recortes de 32×32 das 80
     páginas do `dev` nos seis níveis, até 200 por classe e nível (`benchmarks/por_construcao/portao_dev.json`;
     os recortes, no depósito). Das 49 classes, 33 têm régua real e 16 ficam sem régua (as mesmas 16 sem
     real da base).
   - **O n mínimo de cada classe** (n do conjunto / n mínimo, com o erro do `6b613d…`). **Decidem 21**, com
     n ≥ mínimo: `♕` 1.200/770 (7,2%); `♖` 1.200/630 (5,0%); `♗` 1.001/730 (6,6%); `♘` 1.152/470 (2,6%);
     `!` 1.200/420 (2,0%); `?` 1.200/1.090 (12,3%); `+` 1.200/500 (3,1%); `a` 1.200/1.090 (12,2%); `b`
     1.200/860 (8,7%); `c` 1.200/710 (6,2%); `d` 1.200/930 (9,8%); `e` 1.200/1.060 (11,8%); `g` 1.200/720
     (6,4%); `2` 1.200/610 (4,8%); `3` 1.200/510 (3,3%); `4` 1.200/390 (1,5%); `5` 1.200/400 (1,7%); `6`
     1.200/750 (6,9%); `7` 1.200/400 (1,7%); `8` 1.200/690 (6,0%); `.` 1.200/480 (2,8%). **Ficam abaixo,
     com o efeito mínimo detectável, 10**: `♔` 1.200/2.990 (42,8%; 8,5 pontos); `=` 873/2.810 (40,0%; 9,5);
     `x` 1.200/1.450 (18,1%; 6,0); `f` 1.200/1.220 (14,4%; 5,5); `h` 1.200/1.370 (16,8%; 5,5); `1`
     1.200/2.450 (34,2%; 7,5); `0` 1.200/2.780 (39,6%; 8,0); `#` 24/250 (0%; 48,5); `⩲` e `∞` 6/250 (0%;
     nenhum efeito até 100 pontos se detecta com 6). **E 2 não podem piorar**: o `Δ` (240) e o `⨀` (214), que o
     `6b613d…` erra em 100% — o n mínimo não existe, e elas não decidem. O teto de 200 por nível é o que
     segura as classes de erro alto abaixo do mínimo: o `dev` tem 11.531 recortes de `♔` e 1.267 de `0`.
   - **O par de 11-09 no conjunto** (`--par`, `benchmarks/por_construcao/par_11_09.json`): **recusado pelo
     L-07, pela classe `c`** — 6,25% → 9,50% de erro, b = 51 e c = 12, p ajustado 1,2·10⁻⁵, n 1.200 ≥ 710. O
     `f` (14,4% → 18,8%, p ajustado 8,8·10⁻⁹) e o `x` (18,1% → 21,4%, p ajustado 3,7·10⁻⁴) saem
     **marcados**: pioram com p < 0,05, mas abaixo do n mínimo, e não recusam. O `0` e o `.`, que o peso de
     11-09 quebrou no corpus de 4 páginas, não pioram no Dvoretsky (o `0` vai de 39,6% a 35,9%; o `.`, de
     2,8% a 2,5%); o `⨀` sai de 100% a 44,4% de erro, e o `h` lido `b` da PD-16 não aparece aqui (16,8% →
     17,0%).
   - **O par de 11-09 no corpus** (o L-01 da linha de melhoria; a régua antiga ao lado): **recusado pelo
     L-01**: três páginas ganham mais de 1 erro de caractere — a Aagaard p30 16 → 21, a Yusupov p34 9 → 14
     e a p47 22 → 28 (a Nunn p237 fica em 0) —, e o total vai de 47 a 63 (CER
     0,91% → 1,22%; a notação, 0,91% → 1,93%). A régua antiga, 0,1 ponto de CER, recusa as mesmas três
     páginas; a medida de 11-12 (1,24% → 1,47%) era a do código de então
     (`benchmarks/por_construcao/par_11_09_corpus.json`).

2. **A fonte vista (M-51).**
   - `medir_simbolos.py --fontes` (39 min; `benchmarks/por_construcao/fontes_m51.json`): 581 faces
     candidatas (o Windows, `assets/fonts/` e as `fonts/` do git, fora a `SimbolosDeXadrez.ttf` e as de `cmap`
     só de símbolo), 18.683 pares (face, classe) com tinta em ≥ 12 variantes, contra o pHash de 649.824
     recortes da base e das quarentenas (o índice e a medida completa, no depósito; no git, o f de cada par
     e o SHA de cada face).
   - **A calibração não passa**: a Times New Roman sai `vista` em 2 das 26 letras (o `f` e o `m`, f = 0,50 e
     0,54); nas outras, f vai de 0 (`j`, `z`) a 0,42. Com a degradação dos seis níveis e uma base de recortes
     de livros digitalizados, o gêmeo a Hamming ≤ 4 quase nunca aparece, nem o da fonte que se sabe vista.
     Pela regra, **todo par sai `desconhecida`**, e nenhuma fonte vai ao renderizado. Dos 4.475 pares das 16
     classes sem real, 3.866 têm f = 0 — os que esta régua diria `nao_vista`, se a calibração passasse — e
     5 têm f ≥ 0,5.
   - Nos diagramas o veredito não muda: a calibração protege contra o `nao_vista` que a régua dá por não
     saber achar o gêmeo; o `vista` é achado — o gêmeo a Hamming ≤ 4 está nas bases —, e a régua estrita o
     torna mais forte, não mais fraco.

3. **O renderizado (M-51) e a L-13.** Sem par `nao_vista`, **nada renderizado entra**: o `--renderizado`
   não se escreve, a L-13 não se confere, e as 16 classes sem real ficam "sem régua" no portão (o veredito
   as lista). A outra régua que a M-51 admite — o cosseno da penúltima camada, com o limiar calibrado na
   Times — vai com o renderizado para a **PD-32**.

4. **Os diagramas por construção (M-60, L-20) e o τ.**
   - **A fonte** (`medir_por_construcao.py diagramas --fontes`, 42 s): as duas fontes do mapa, rastreadas e
     com o SHA conferido, saem **`fora_do_treino: false`** — o cavalo na casa clara é `vista` nas duas
     (f = 0,67 e 0,67 na Merida, 0,71 e 0,67 na SkakNew, o branco e o preto), 9 casas ficam `desconhecida`
     (o cavalo na escura, f 0,38 a 0,46; peões, bispos, o rei preto e, na SkakNew, a dama preta, com f até 0,17) e 13 `nao_vista`. As bases
     de diagrama têm 44.718 resíduos (de 1.310 da dama preta a 11.784 do peão preto). A chave
     `fora_do_treino: false` vai às duas no `core/dados/fontes_de_diagrama.json`. A primeira rodada usou o
     `_fen_de_cobertura` do `medir_fonte_diagrama`, que deixa os peões de fora (20 casas); a que vale cobre
     as 24 com um FEN próprio (`fen_que_cobre`), e o veredito não mudou.
   - **Sem fonte, nenhum diagrama**: o `por_construcao.diagrama_por_construcao` recusa a fonte que não é
     `fora_do_treino: true` (`FonteVistaNoTreino`), a L-20 sai **"sem fonte"**, o τ da M-70 também, o
     `_PISO_DO_REI_PROMOVIDO` fica 0, e a pendência da ME-00e vai com o desenho para a **PD-31**.
   - **As posições, que não dependem da fonte** (`diagramas --posicoes`, 115 s;
     `benchmarks/por_construcao/diagramas_estratos.json`, com as contagens e o SHA-256 de cada lista; as
     listas no depósito). Pelo `sortear_por_estrato`, semente 2, cota 50 por cela, teto 2.000:
     - **até 8 peças**: 760 posições (todas as candidatas do Dvoretsky com os dois reis), **cota curta**
       em sete celas de dama e de cavalo (de 15, a dama preta na casa escura, a 44);
     - **9 a 16**: 493 (todas), **cota curta** nas oito celas de dama e de cavalo (de 19 a 41);
     - **17 a 24**: 275 das 988 candidatas do Kasparov, **cota cumprida**;
     - **25 a 32**: 628 (todas), **cota curta** só no rei preto na casa escura (31).
     O meio-lance do Kasparov é o da partida (`board.ply()`, o número que o replay casa com a linha); a
     primeira rodada contou só a linha que nasce da posição inicial e achou 133 posições (6 e 127 nos dois
     estratos altos), porque o livro recomeça as linhas nos 532 diagramas e, da posição inicial, o replay
     quase nunca passa do meio-lance 30. Que o Dvoretsky sozinho não feche a cota das damas e dos cavalos
     nos dois estratos baixos é o que a M-60 previa ("1.123 sem dama"); o PGN da D-6 é a outra fonte.
   - Os testes: `test_diagrama_redesenhado_tem_o_fen` (o leitor de produção relê o FEN no N0, com a
     recusa conferida antes e a fonte liberada por `monkeypatch` só no teste) e `test_cota_por_estrato`.

**Os limiares, no fecho:** 1 passa — o `test_par_sintetico_que_so_cai_numa_classe` [CI], o n mínimo por
classe neste registro e o par de 11-09 recusado pelo L-07 (e pelo L-01 no corpus, 47 → 63 erros); 2 passa como medida — cada par classificado, e todos `desconhecida`, porque a calibração na Times não passa (2 de 26); 3
sem fonte: nada renderizado entra, e a L-13 não se confere (PD-32); 4: a M-60 sem fonte — as posições por estrato prontas, o desenho, a L-20 e o τ
transferidos (PD-31). O AbbyChessCraft fica em 6 → 6, o mesmo conjunto: ele não chama o portão nem o
`por_construcao`.

**Fechada em 2026-12-08**, com o portão por classe e a medida da fonte vista feitos, o renderizado sem fonte (PD-32) e
o desenho da M-60 transferido (PD-31). Suíte da exportação limpa: 4.819 passed.

### Registro da ME-02c

**Em andamento** (começou em 2026-12-07, com a v2.1 aprovada pelo usuário — "Aprovo, piloto" —, depois
de `9c3d1fe`). Corre em paralelo ao núcleo e fecha antes da ME-11a; não toca o AbbyChessCraft.

**O piloto (passo 1), escrito antes de transcrever:**

- **As páginas**, pelo `random.Random(22)` (o número da rodada que escreveu o protocolo), uma de cada
  verdade: (a) uma página do `dev` do por construção (`benchmarks/por_construcao/conjunto.json`) no
  N4_150, com a verdade da camada (`por_construcao.verdade_da_pagina`); (b) uma rotulada **promovida** —
  a impressão do coletor de ≥ 90% dos recortes do `.box` na base de treino, medida em 2026-12-07: as
  Kasparov p13, p14, p22, p33, p57 (`ilovepdf_pages-to-jpg/`) e p108 e as duas *Practical Chess
  Defence* (`Box/`); fora a Kasparov p20 (1,0%) e a p128 (0,1%), não promovidas, o `boxes.box` e as três
  rotuladas que o usuário ainda não commitou —, reamostrada a 150 dpi e binarizada (o estado das
  páginas do real ampliado), com a verdade do `.box`, comparada sem espaço. A página com menos de 15
  linhas de texto se resorteia, contada.
- **O protocolo** é o da M-87 e da §4.6d, sem o leitor independente: nas páginas de verdade conhecida a
  camada e o `.box` são a verdade e não podem ser leitor. A sessão **A** lê, em ordem, ladrilhos de
  até meia linha a 4× o pixel de 150 dpi; a sessão **B** lê, embaralhados, ladrilhos de até ¼ de linha
  a 8×, sem contexto de partida; **A relê** a 8× as linhas em que uma das duas leu figurina ou sinal; a
  sessão **C** adjudica cada ladrilho de B em que as duas discordam, vendo só o ladrilho e as duas
  leituras, em ordem sorteada e sem a autoria. As três são subagentes novos que só leem as folhas do
  `--faixas` — nem o repositório, nem saída de OCR. As linhas e os ladrilhos saem da projeção da
  própria página (`real_ampliado.py`, sem a segmentação do OCR); a faixa de diagrama (mais de 2,5× a
  altura mediana da linha) e a faixa de coordenadas colada nela saem dos dois lados, com os caracteres
  da verdade que caem nelas contados à parte.
- **A conta** (`--validar`): a transcrição adjudicada contra a verdade, na ordem das linhas da
  projeção, com a tipografia normalizada (`ocr_ab.normalizar_tipografia`) e o espaço reduzido a um; a
  distância de edição em caracteres ÷ os caracteres da verdade; **toda marca de dúvida** (`⟦?⟧` ou as
  leituras admitidas) **conta como discordância**; por família (letra, algarismo, figurina, sinal,
  pontuação, caixa, espaço). Registram-se também a discordância bruta (A contra B, por caractere), a
  de A e a de B sozinhas contra a verdade, e o custo: o tempo de cada sessão, as sessões e os tokens.
- **O limiar** (L-22): acima de **5 a cada 1.000** no total das duas páginas, a ME-02c **para** sem a
  validação cheia, e a decisão vai ao usuário; até 5, segue para a validação (passo 2).

**O piloto, medido** (2026-12-07, depois de `4e4e34c`):

- **As páginas**: a Dvoretsky p312 no N4_150 (39 linhas de texto, 1.149 caracteres da camada nelas; 30
  fora — o quadro "Balashov – Smyslov / Tilburg 1977", que a projeção toma por figura) e a Kasparov
  p13 (66 linhas, 1.589 caracteres do `.box`, nenhum fora). Nenhum resorteio.
- **A geometria** (`real_ampliado.py --faixas`), acertada nas duas páginas antes de transcrever: a
  medianiz parte as colunas; a linha de coordenadas é a faixa logo abaixo da figura e dentro da largura
  dela (o título acima de um quadro não é); a folga do ladrilho é papel branco (a da página trazia o
  pedaço da palavra vizinha); o ladrilho só se corta em vão de ≥ 0,3 da altura da linha (na p312, o
  maior vão dentro de palavra é 0,25, o do ponto à figurina, e o menor entre palavras, 0,18) e, na
  linha apertada, no vão mais largo, colado sem espaço abaixo de 0,2. Conferidas contra as palavras da
  camada, as 46 junções de A e as 116 de B da p312 estão certas; na Kasparov, nenhum corte parte uma
  caixa do `.box`. Ladrilhos: 85 de A e 155 de B na p312; 153 e 266 na Kasparov.
- **As sessões**: cinco subagentes novos, que só leram as folhas — A e B de cada página, em paralelo;
  A releu a 8× as linhas com figurina ou sinal (19 na p312, a do `Δ` numa segunda mensagem: o `Δ` é
  letra grega para o Python, e a primeira lista não o via — consertado em `familia`; 36 na Kasparov);
  C adjudicou as 2 disputas da Kasparov (a p312 não teve nenhuma).
- **A conta** (`--validar`), com a marca contando como discordância, a cada 1.000:

  | | p312 (camada) | Kasparov p13 (`.box`) | total |
  |---|---|---|---|
  | **adjudicada** | 0 / 1.149 | 8 / 1.589 (5,04) | **8 / 2.738 = 2,92** |
  | A sozinha, com a releitura | 0 | 7 (4,41) | 2,56 |
  | A sem a releitura | 0 | 7 (4,41) | 2,56 |
  | B sozinha | 0 | 9 (5,66) | 3,29 |
  | acordo bruto, A × B | 0 / 1.111 | 3 / 1.881 (1,59) | 1,00 |

  Por família, na adjudicada: letra 4, pontuação 3, algarismo 1; figurina (128 na verdade), sinal,
  caixa e espaço, 0.
- **As 8 discordâncias, conferidas à vista na imagem original de 300 dpi** (depois da conta, que não
  muda): **6 são do `.box`**, e a leitura está certa — as ligaduras `ffi` de "difficult" e `ti` de
  "harvesting" rotuladas sem o `i` e sem o `ti`, o `’t` de "Gambit’ the" e o `2` de "♖xf2–+", que
  faltam no `.box`; **1 é a marca** `⟦‘|’⟧` na aspa de "‘typical", cujas duas leituras a tipografia
  junta numa só; e **1 é erro de leitura**: o ponto de "promised.", que a 150 dpi binarizada ganha um
  pixel de cauda, lido vírgula por B e pela adjudicação (A o leu ponto). Sem os erros do `.box`, a conta
  seria 2 / 2.738 (0,73 a cada 1.000).
- **Uma junção errada**: na Kasparov, a linha apertada "protect the isolated pawns…" se cortou no vão
  mais largo, que era entre palavras e tinha menos de 0,2 da altura — B a juntou "isolatedpawns". Sem
  efeito na conta (o `.box` se compara sem espaço), mas no real ampliado o espaço conta: a junção
  colada é o ponto a acertar antes das transcrições do `dev`.
- **O custo**: 5 sessões e 654.776 tokens de subagente (A 136.041 e B 152.006 na p312; A 141.933, B
  155.835 e C 68.961 na Kasparov), uns 330 mil por página; por sessão, leitura e releitura somadas, A
  89 s e B 112 s na p312, A 150 s, B 150 s e C 11 s na Kasparov; as duas páginas em paralelo, em uns 7
  minutos de relógio com o trabalho entre as sessões. **Projeção**: a validação (passo 2) tem 22
  leituras de página (as 10 do Dvoretsky e as 6 rotuladas duas vezes), uns 7 milhões de tokens, mais os
  pares de confusão; o `dev` do real ampliado (≥ 20 páginas), outro tanto.
- **O veredito**: 2,92 ≤ 5 a cada 1.000 — **o piloto passa**, e a ME-02c segue para a validação (passo
  2). **Antes dela, uma decisão do usuário**: a L-22 cheia pede ≤ 1 a cada 1.000, e só os erros do
  `.box` da Kasparov dão 3,8 — a verdade conhecida das rotuladas não está à altura da régua sem uma
  auditoria dela.

**A validação (passo 2), escrita antes de transcrever** (2026-12-08, depois de `ae869b5`). O usuário
respondeu "Auditoria cega" e, sobre o custo, "Até 600/1.200 dpi" — a v2.2 da spec, sem rodada de
crítico. O passo tem três partes: (2a) as páginas de verdade conhecida, (2b) os pares de confusão e
(2c) o viés do par de 11-09; as ferramentas de (2b) e (2c) chegam num commit antes de medi-las.

- **As páginas** (`real_ampliado.py --validacao`, `random.Random(22)`, fora as duas do piloto, em que a
  geometria se acertou): **16 do Dvoretsky**, sorteadas no `dev` do por construção e repartidas em
  ciclo, pela ordem do sorteio, entre N0, N1, N4_150 e N4_134 (N0: p320, p355, p396, p347; N1: p402,
  p304, p412, p532; N4_150: p192, p465, p210, p653; N4_134: p553, p298, p440, p189) — as 10 da spec e 6 a mais, de 2 em 2 pela mesma ordem, porque a família **sinal** tinha 241
  caracteres nas 22 leituras e a L-22 pede n ≥ 300 (a regra: até cada família chegar a 300, com teto de
  20 páginas); e **6 rotuladas promovidas**, sorteadas entre as 7 que sobram — as Kasparov p14, p22,
  p33 e p57 e as duas *Practical Chess Defence* (fica fora a Kasparov p108) —, cada uma **duas vezes**, por
  sessões diferentes: reamostrada a 150 dpi e binarizada, e nítida, como foi digitalizada. **28
  leituras**, nenhuma resorteada (todas com ≥ 15 linhas de texto). Os caracteres da verdade nelas, por
  família: letra 18.756, algarismo 3.749, figurina 995, sinal 306, pontuação 2.565,
  caixa 18.764 e espaço 3.219 (o espaço só no Dvoretsky).
- **Duas convenções da verdade, decididas pela própria verdade antes de ler**: (a) o `.box` de cinco
  das seis rotuladas da validação (as Kasparov p14, p22 e p33 e as duas *Practical Chess Defence*) não
  tem figurina nenhuma — na p14, a impressão tem a notação em figurina e o `.box`, em `K Q R B N` —:
  convenção do rótulo, e não erro de leitura; na rotulada cujo `.box` não tem figurina nenhuma, a conta
  junta a figurina e a letra da peça nos dois lados (`figurina_como_letra`), e a peça trocada continua
  erro; (b) as duas *Practical Chess Defence*
  (1160×1696) não trazem dpi no arquivo, e a reamostragem as tomava por 300: pelo passo da linha do
  corpo na pg11 (33 px) contra o da Kasparov, da mesma editora (52 px a 300 dpi), são de **190 dpi**
  (`DPI_SEM_METADADO`); a 150 delas sai de 190.
- **A ampliação** (v2.2): 4× o pixel original até 600 dpi em A, e 8× até 1.200 em B e na releitura —
  a página de 300 dpi (o N0, o N1, a rotulada nítida) vai a 600 e a 1.200, como a de 150; o N4_134
  fica nos 4× (536 dpi). Folhas: 356 de A, 1.320 de B e 1.733 de releitura possível; a 4× e 8× do pixel
  de 300 eram 748, 2.955 e 3.299 (uma folha de B levava um ladrilho só), uns 14 milhões de tokens contra
  uns 6,5.
- **O protocolo**: o do piloto (A, B, a releitura de A a 8× nas linhas com figurina ou sinal, C nas
  disputas), com sessões novas para cada leitura de página — a que leu a rotulada nítida não lê a de
  150, e vice-versa; a sessão grava a leitura num arquivo da pasta da página em vez de devolvê-la.
  **Uma sessão lê no máximo 45 folhas** (a B do piloto leu 59 em 152 mil tokens, e a maior B da
  validação tem 83): a B de página com mais folhas se reparte entre duas sessões novas, cada uma com
  uma metade das folhas já embaralhadas, e a releitura vai à sessão A em remessas de até 30 folhas,
  cada remessa gravada à parte. **A
  junção colada** (o conserto do piloto, antes de transcrever): onde o ladrilho de B se corta à força num
  vão estreito, B não viu o vão, e o espaço é o da linha de A (`_separadores`); essas junções contam
  como acordo no acordo bruto. Nas duas páginas do piloto, o conserto não muda nenhuma conta e separa
  o "isolatedpawns".
- **A auditoria cega da verdade** (`--auditoria`): cada ladrilho de B em que a transcrição adjudicada
  difere da verdade depois da normalização da conta, e sem marca de dúvida nele (a marca conta sempre),
  é um **caso**; vai a uma sessão nova, **D**, que vê só a imagem nítida do ladrilho — a página no maior
  pixel que há (a rotulada como digitalizada; o Dvoretsky limpo, o N0, a 300 dpi), a 4× até 1.200 dpi —
  e as duas leituras normalizadas, em ordem sorteada e sem a autoria (na rotulada, as duas sem espaço).
  Misturados aos casos, na mesma forma, os **canários**: ladrilhos em que a transcrição e a verdade
  concordam, com uma das leituras trocada por uma confusão de `CONFUSOES_PLANTADAS` (os pares da L-22, a
  ligadura perdida, o ponto lido vírgula, letras e algarismos parecidos), no mínimo 10 por página e
  tantos quanto os casos reais. D responde, para cada um, qual leitura é o impresso, ou nenhuma. **O
  portão**: a sessão D que erra um canário (escolhe o plantado, ou nenhuma) não tira nada da verdade, e
  as páginas dela contam contra a verdade crua. Com todos certos, o caso em que D escolhe a leitura da
  transcrição é **atribuído à verdade**: a verdade daquele ladrilho vira a leitura da transcrição, e a
  atribuição se lista à parte (casos, famílias e pares); escolhida a verdade, ou nenhuma, a
  discordância fica.
- **A conta e o limiar** (L-22): a discordância da transcrição adjudicada, com a marca contando como
  discordância, no total das 28 leituras, contra a **verdade auditada**: **≤ 1 a cada 1.000**; acima, a
  ME-02c **para**, e a decisão vai ao usuário. Registram-se ao lado a conta contra a verdade crua, a de
  A e a de B sozinhas, a discordância bruta (A contra B), as marcas por família, o que a auditoria
  atribuiu à verdade e o custo (sessões, tempo, tokens). Por família: n, os erros e o limite superior de
  Clopper-Pearson a 95%; a regra dela (≤ 1/10 da taxa de erro do braço de produção nessa família no
  `dev`) se confere quando o `dev` estiver lido.
- **(2b) Os pares de confusão** (`±/⩲`, `∓/⩱`, `♔/♕`, `♗/♘`, `⨀/O`): 36 casos de cada lado (≥ 30), em
  linhas de notação sorteadas pela semente 22, compostas nas fontes candidatas da M-51 que estão na
  máquina — Segoe UI Symbol e Cambria Math nos sinais e no `⨀`, Segoe UI Symbol e SkakNew-Figurine nas
  figurinas, o texto em volta em Times New Roman e Cambria, metade dos casos em cada —, a 300 dpi e
  reduzidas a 150 em 1 bit como as rotuladas, e lidas pelo protocolo (A, B, releitura, C; sem auditoria:
  a verdade é a composta). Por lado: n, erros e o limite de Clopper-Pearson; o par passa com o limite de
  cada lado dentro do da família (a regra acima, conferida com o `dev`); até lá, o par com algum erro
  fica marcado; o que não passa se junta numa classe só na métrica, e o NAG-F1 dele fica "não medido".
  Validam o leitor; nunca viram régua de ganho. (A M-51 classifica as fontes na ME-02b, que não correu;
  aqui elas só compõem o que o agente lê.)
- **(2c) O viés do par de 11-09**: os pesos `6b613d…` (produção) e `1a5300…` (recusado) leem as 28
  leituras de página pela leitura de produção da imagem (o `Leitor` de `medir_por_construcao`, sem
  camada), as linhas lidas postas nas linhas da projeção pelo centro da caixa; os erros de cada braço
  se contam contra a verdade auditada (a **conhecida**) e contra a transcrição adjudicada (a **do
  agente**), com a normalização da L-22. Δ = erros(recusado) − erros(produção) no total; **|Δ do agente −
  Δ da conhecida| ≤ 2 erros**, e as **coincidências** — os erros da transcrição contra a verdade
  auditada que repetem a mesma operação de algum braço, na mesma posição da verdade e com o mesmo
  caractere — **≤ 0,2 a cada 1.000** caracteres da verdade. O viés que não passa **para a fase**.

**O resultado da validação (passo 2a): a L-22 não passa, e a ME-02c para** (2026-12-08, depois de
`43b05a4`). As leituras correram pela ordem dos apelidos neutros (p01…p28) em ondas de seis páginas; ao
fechar a décima, a conta já não tinha volta, e nenhuma sessão nova se abriu depois dela (as A e as B de
mais oito leituras já estavam lidas e ficaram, sem adjudicar, na pasta da sessão, fora do git e da
pasta de dados).

| Leitura | Caracteres | Discordâncias | A / B / adjudicada (verdade crua) | Auditoria (casos; canários certos) |
|---|---|---|---|---|
| Dvoretsky p298 N4_134 | 1.162 | 6 (`e→c` 6) | 12 / 15 / 6 | 4; 10/10 — a verdade nos 4 |
| Kasparov p33, a 150 | 1.405 | 6 | 154 / 158 / 154 | 72; 72/72 — 72 à verdade |
| Dvoretsky p347 N0 | 689 | 0 | 0 / 0 / 0 | — |
| Dvoretsky p189 N4_134 | 1.216 | 13 (`e→c` 12, espaço 1) | 12 / 13 / 13 | 9; 10/10 — a verdade nos 9 |
| Kasparov p33, nítida | 1.405 | 6 | 154 / 155 / 154 | 73; 73/73 — 73 à verdade |
| Dvoretsky p553 N4_134 | 1.462 | 1 (`e→c`) | 11 / 14 / 1 | 1; 10/10 — a verdade |
| Dvoretsky p192 N4_150 | 1.034 | 0 | 0 / 0 / 0 | — |
| Dvoretsky p320 N0 | 1.236 | 0 | 0 / 0 / 0 | — |
| Kasparov p22, nítida | 541 | 0 | 53 / 53 / 53 | 20; 20/20 — 20 à verdade |
| Dvoretsky p210 N4_150 | 942 | 10 (6 marcas, 4 espaços) | 2 / 11 / 10 | — (as marcas contam sempre) |
| **total** | **11.092** | **42 (3,79 a cada 1.000)** | verdade crua: 391 em 10.770 | 179; **195/195** |

- **Por que a conta não tem volta**: a verdade das 28 leituras tem 29.590 caracteres (o sorteio, antes da
  auditoria; a auditoria da Kasparov p33 a fez crescer 11%, e mesmo crescendo assim em todas as
  rotuladas o total fica perto de 31 mil). O limite de 1 a cada 1.000 admite uns 30 erros no total, e
  as 10 leituras já têm 42.
- **Onde estão os erros**: 19 dos 42 são o `e` lido `c` nas três páginas do **N4_134**. A degradação de
  134 dpi apaga a barra do `e`, e o glifo na imagem que as sessões leem é um `c` ("whcn Whitc",
  "squarcs", "♔c6"): A e B concordam, e a D, que vê a página limpa, escolheu a verdade nos 14 casos.
  O erro está na imagem, e nenhum leitor dela o evita (a marca de dúvida também conta). Outros 10
  estão na p210 (N4_150): 6 marcas de dúvida em ladrilhos de sujeira ou de cabeçalho, onde a verdade
  não tem nada, e 4 espaços. Os 12 restantes são os 6 de cada leitura da Kasparov p33, depois da
  auditoria. O N0, a p192 (N4_150) e a Kasparov p22 nítida não têm erro nenhum.
- **A auditoria cega funcionou**: o `.box` das Kasparov p22 e p33 está incompleto — letra sem caixa
  ("Dmic" por "Dynamic"), `1` por `i`, `?` no lugar de letra —, e a verdade crua dava 391 discordâncias
  nas 10 leituras. A D acertou os 195 canários das seis páginas com caso, o portão abriu em todas,
  165 casos se atribuíram à verdade (20 da p22, 145 da p33), e a D escolheu a verdade nos 14 do
  N4_134. Onde não houve caso real (as quatro páginas sem discordância e a p210, cujas discordâncias
  são todas marcas), a D não correu: não teria o que mudar.
- **Na execução**: com o teto de 45 folhas, nenhuma sessão passou de 159 mil tokens de contexto (a
  A da Dvoretsky p553, com as duas remessas da releitura). Foram 59 sessões e 21 remessas de
  releitura, 109 minutos somados e uns 6,6 milhões de tokens de contexto.
- **O que fica** (os nomes da §4.7 que "ficam se recusada"): existem e ficam o
  `scripts/medidas/real_ampliado.py`, com as opções `--faixas`, `--releitura`, `--disputas`,
  `--auditoria`, `--validar` e `--validacao`, o `CONFUSOES_PLANTADAS`, o `EQUIVALENCIAS` e o
  `construir_parser`; o `tests/test_real_ampliado.py`; e a `pasta_do_real_ampliado` com a
  `PYBOXEDITOR_REAL_AMPLIADO_DIR` do `config/paths.py`. Não chegaram a existir, porque são do passo 3
  (o sorteio dos livros e a régua do ganho), que a validação não abriu: `--sortear`, `--rodada`,
  `--teste` e `--trancar`, o `benchmarks/real_ampliado/`, a `pasta_dos_livros` e a
  `PYBOXEDITOR_LIVROS_DIR`.
- **A decisão é do usuário**: a régua do ganho não está validada, e as melhorias esperam. Um caminho
  novo precisa de uma v2.3 escrita antes de medir, com páginas novas por outra semente: as 10 lidas aqui
  já mostraram a conta. Por exemplo, tirar da validação o nível em que a imagem perde o glifo (N4_134),
  ou auditar contra a imagem lida, e não contra a página limpa. Os pares de confusão (2b) e o viés (2c)
  não correram.

**O diagnóstico das 42 discordâncias** (2026-12-23, depois do pedido do usuário "Refazer a validação").
Nenhuma sessão nova se abriu; as 10 leituras de 2026-12-08 se recontaram, sem gravar nada na pasta delas.

- **12 eram da conta, e não da leitura** (as duas leituras da Kasparov p33). O `.box` não tem o segundo
  `0-0` da linha 9, e o pedaço que falta inteiro na verdade começa onde começa o seguinte;
  `aplicar_auditoria` ordenava só pelo começo e montava a verdade corrigida com os dois trocados.
  Consertado: a p33 dá 0 nas duas leituras, e as 10 leituras, **30 em 11.092 (2,70 a cada 1.000)**.
- **10 eram do recorte** (a Dvoretsky p210). O registro acima as chamou de "sujeira ou cabeçalho"; são a
  moldura arredondada em volta do nome da partida. O fio entrava na faixa da linha, tapava os vãos entre
  as palavras, o ladrilho de B se cortava no meio do `D` ("M. ⟦I|D⟧"), e os cantos soltos viravam linhas.
  Consertado: `sem_moldura` tira da página os fios e as molduras de até duas linhas antes da geometria.
  Conferido em 48 páginas do `dev` (12 por nível, com a p210 e a p312): 17 tinham fio, nenhum dos 1.944
  pedaços da camada perdeu tinta no miolo, e os cortes à força de B caíram de 159 para 122. A p210 só se
  reconta relendo-a, porque os ladrilhos mudaram.
- **20 são do nível N4_134** (3.840 caracteres, 5,2 a cada 1.000): o `e` sem a barra (19) e um espaço. O
  defeito é desta degradação, e não da letra pequena: medido na própria imagem, o N4_134 deixa sem a
  contraforma fechada 14%, 12% e 90% dos `e` da p298, da p189 e da p553, com o `e` a 13 px nativos; as
  Kasparov a 150 dpi, com o `e` a 10 px, 0 a 3%. (A primeira redação comparava com o 0,00% de CER da
  produção na Nunn p237; a comparação não vale, porque 48% dos recortes daquela página estão no treino.)
- **O que isto muda**: fora do N4_134, as leituras feitas têm 7.252 caracteres e só as 10 discordâncias
  do recorte; erro de leitura das sessões, nenhum. Isto é diagnóstico em páginas já vistas, e **não**
  valida a régua: a L-22 continua não passada e a fase, `parada`.
- **O que falta decidir, com o usuário, antes da v2.3**: se o N4_134 fica na validação (e aí a L-22
  dificilmente passa: só ele traria uns 27 dos 30 erros que o total admite) ou sai dela, com o limite de resolução que isso
  impõe aos livros do real ampliado. Decidido, a v2.3 se escreve antes de ler, com páginas novas por outra
  semente. O custo projetado pelo de 2026-12-08 é de uns 18 milhões de tokens em 28 leituras.

**A segunda validação (v2.3), escrita antes de transcrever** (2026-12-23). O usuário respondeu "Sim, sem o
N4_134", com o custo dito (uns 18 milhões de tokens). Vale o passo 2 de `43b05a4` — as sessões A, B, a
releitura, C e D, os canários e o portão, a ampliação, as 45 folhas por sessão, as remessas, a convenção
da figurina, a conta e o limiar —, com estas mudanças e nenhuma outra:

- **As ferramentas**: a conta e o recorte consertados em `4076e92`. A `sem_moldura` se conferiu só pela
  tinta, em 48 páginas do `dev`, e nenhuma transcrição delas se fez.
- **As páginas** (`--validacao`, `random.Random(23)`): fora as do piloto e as da primeira validação (as 16 do
  Dvoretsky, lidas ou não, e as Kasparov p22 e p33, cuja conta já se viu). **14 do Dvoretsky** — N0: p675,
  p372, p284, p393, p468; N1: p631, p669, p184, p434, p404; N4_150: p698, p656, p499, p415 (10, e mais 2+2
  até a família sinal passar de 300) — e **as 5 rotuladas promovidas que sobram**, cada uma a 150 dpi em 1
  bit e nítida: as Kasparov p14, p57 e p108 e as duas *Practical Chess Defence*. **24 leituras**, nenhuma
  resorteada. As sessões A e B de 2026-12-08 leram a p14 e a p57, sem adjudicação nem conta; aquelas
  leituras se descartam, e as sessões são novas. Caracteres da verdade: letra 16.423, algarismo 3.740,
  figurina 1.034, sinal 311, pontuação 2.319, caixa 16.430 e espaço 2.865; no total (sem a caixa, que
  repete a letra), **26.692**.
- **A cobertura do pior caso real**: a *Practical Chess Defence* p11 a 150 dpi tem o `e` a 9 px e já perde a
  contraforma em 6 dos 126. É o tamanho da letra dos dois Aagaard e do Razuvaev, os menores dos livros do
  real ampliado (a moda da altura das letras miúdas, 9 a 10 px em 6 páginas de cada); no *Calculation* (1 bit, 150 dpi) o traço fino também se perde. Fica na validação.
- **O limiar**: ≤ 1 a cada 1.000 no total das 24, contra a verdade auditada — com 26.692 caracteres, até 26
  erros. **A parada antes do fim**: as leituras correm na ordem dos apelidos neutros sorteados (q01…q24), em
  ondas; se os erros passam de 30 (o limite com a verdade 12% maior, mais do que a auditoria a fez crescer
  em 2026-12-08), nenhuma sessão nova se abre e a fase fica `parada`. Não há parada por sucesso: a L-22 só passa com as 24 contadas.
- **Depois**: passando o total, os pares de confusão (2b) e o viés (2c) de `43b05a4`, sem mudança.
- **O piso da letra na M-86** substitui o corte por dpi que a pergunta ao usuário sugeria: o dpi do PDF depende
  do tamanho declarado da página, e o corte em 150 tiraria o Razuvaev (96 dpi, 9 px, em cinza), com letra
  igual à dos Aagaard. Pelo piso de 9 px, nenhum dos livros de hoje sai.

**O resultado da segunda validação (passo 2a): o total passa** (2026-12-23, depois de `29e9e19`). As 24
leituras correram na ordem q01…q24, em quatro ondas de seis, e a parada antes do fim nunca esteve perto.
**13 discordâncias em 26.969 caracteres da verdade auditada, 0,48 a cada 1.000** (limite 1; o limite
superior de Clopper-Pearson, unilateral a 95%, é 0,77). Seis das 13 são marcas de dúvida.

| Leitura | Caracteres | Discordâncias | Auditoria (casos; canários certos) |
|---|---|---|---|
| Dvoretsky N0: p393, p675, p468, p372, p284 | 6.337 | 0 | — |
| Dvoretsky N1: p404, p669, p184, p434, p631 | 5.930 | 2 (p669: `(` a mais e um espaço) | 1; 10/10 — nenhuma das duas leituras |
| Dvoretsky N4_150: p698, p415, p656, p499 | 4.303 | 1 (p656: um espaço) | — |
| Kasparov p14, a 150 e nítida | 2.172 | 0 | 87; 87/87 — 87 à verdade |
| Kasparov p57, a 150 e nítida | 2.444 | 0 | 28; 28/28 — 28 à verdade |
| Kasparov p108, a 150 | 1.428 | 2 (marcas) | 26; 26/26 — 26 à verdade |
| Kasparov p108, nítida | 1.427 | 1 (`2` a mais) | 27; 27/27 — 26 à verdade, 1 nenhuma |
| *Practical Chess Defence*, a 150 | 299 | 2 (1 marca) | 3; 10/10 — 3 à verdade |
| *Practical Chess Defence*, nítida | 301 | 0 | 4; 10/10 — 4 à verdade |
| *Practical Chess Defence* p11, a 150 | 1.164 | 3 (2 marcas) | 21; 21/21 — 21 à verdade |
| *Practical Chess Defence* p11, nítida | 1.164 | 2 (1 marca) | 22; 22/22 — 22 à verdade |
| **total** | **26.969** | **13 (0,48 a cada 1.000)** | 219; **241/241** |

- **Por família** (n; erros; limite superior a cada 1.000): letra 16.640; 4; 0,55 — algarismo 3.765; 1; 1,26 —
  figurina 1.034; 0; 2,89 — sinal 321; 3; 23,98 — pontuação 2.344; 3; 3,30 — caixa 16.647; 0; 0,18 —
  espaço 2.865; 2; 2,20. A regra por família (≤ 1/10 da taxa de erro do braço de produção) espera o `dev`.
- **A verdade crua**: 350 discordâncias em 26.692 caracteres (13,1 a cada 1.000), quase todas do `.box`. São
  caracteres sem caixa nas rotuladas: na Kasparov p14, "ghting" por "fighting", "gbit" por "gambit",
  "efence" por "Defence", 93 numa página só. A sessão D escolheu a transcrição em 217 dos 219 casos, a
  verdade em nenhum e nenhuma das duas em 2, com todos os canários certos. Sem a auditoria cega a L-22 não
  passaria, e nas 14 do Dvoretsky, cuja verdade é a camada, são 3 discordâncias em 16.570.
- **A discordância bruta** (A contra B, antes da adjudicação): 46 em 28.120, 1,64 a cada 1.000; 6 ladrilhos
  em disputa, em 5 leituras.
- **O pior caso real passou de perto**: as quatro leituras da *Practical Chess Defence*, a letra dos livros
  menores, têm 7 das 13 discordâncias em 2.928 caracteres (2,4 a cada 1.000); as duas a 150 dpi, 5 em 1.463
  (3,4). O limiar é do total, escrito antes, e o total passa; mas nos livros de letra de 9 px a régua é
  umas cinco vezes mais ruidosa do que o total diz, e a regra por família os vai cobrar no `dev`.
- **O custo**: 80 sessões (24 A, 40 B, 5 C e 11 D; a D sem caso real não correu), 9,0 milhões de tokens pelo
  fim de cada sessão, dez minutos de relógio. A estimativa dita ao usuário era de 18 milhões.

**As conferências (2b) e (2c), as ferramentas antes de medir** (2026-12-23). Valem as regras de `43b05a4`; o
que elas deixavam por dizer fica escrito aqui, antes de qualquer sessão as ler:

- **(2b)** `pares_de_confusao.py` compõe os 360 casos em 72 linhas de 5, em duas páginas (`composta:1` e
  `composta:2`), uma fonte de texto por linha, 9 casos por combinação de fontes, no corpo 10 (o `x` da Times
  com 9 px a 150 dpi, a letra dos livros menores). O caso do sinal vem depois de um lance com a peça em
  letra; o da figurina é o lance dela; o do `O` é o roque curto. O caso **erra** se a transcrição
  adjudicada não tem o mesmo sinal na posição dele: trocado, perdido ou marcado. O par com algum erro
  fica marcado; a fase não para por ele.
- **(2c)** `vies_da_transcricao.py`: os dois pesos leem as 24 leituras na imagem que as sessões leram, antes
  de tirar a moldura, no dpi dela; a linha lida entra na linha da projeção pelo centro da caixa, e a que
  cai fora se conta à parte. A coincidência é a operação de edição de mesmo tipo, mesma posição na verdade
  auditada e mesmo caractere. **|Δ do agente − Δ da conhecida| ≤ 2 erros** e **≤ 0,2 coincidência a cada
  1.000** (até 5); o que não passa para a fase.

**O resultado de (2b) e (2c): as duas passam, e a validação da L-22 fecha** (2026-12-23, depois de
`bab8af8`).

- **(2b) Os pares de confusão**: nenhum erro nos 360 casos, 36 de cada lado de `±/⩲`, `∓/⩱`, `♔/♕`, `♗/♘` e
  `⨀/O`. O limite superior de Clopper-Pearson é 8,0% por lado (0 em 36); nenhum par fica marcado, e a regra
  por família se confere com o `dev`. No resto das duas páginas, 2 espaços a mais em 3.145 caracteres. Foram 4
  sessões e duas releituras, 0,56 milhão de tokens.
- **(2c) O viés**: a diferença entre os dois pesos é a mesma pelas duas verdades.

| Contra | Produção | Recusado | Δ |
|---|---|---|---|
| a verdade auditada | 1.101 | 1.100 | −1 |
| a transcrição do agente | 1.107 | 1.106 | −1 |

  **|Δ − Δ| = 0** (limite 2), e é 0 em cada uma das 24 leituras, mesmo onde os pesos se afastam (22 erros na
  Kasparov p57 a 150, 8 na p108 a 150). As **coincidências** são 3 das 13 discordâncias, **0,11 a cada 1.000**
  (limite 0,2).
- **O que o (2c) não vê bem**: as linhas do braço entram na projeção pelo centro da caixa, a regra escrita
  antes. No sumário da *Practical Chess Defence* o leitor devolve a linha do título ao número da página, a
  projeção a parte em duas colunas, e 250 dos seus uns 300 caracteres caem fora ou no lugar errado, nas duas
  leituras e nos dois pesos; na Kasparov p57 a 150, 134 e 171. No total ficam fora 817 e 855 caracteres. Os
  1.101 erros são por isso mais do que a leitura errou, e não servem de CER. O Δ não depende disso: nas
  duas leituras do sumário ele é 0 pelas duas verdades.
- **O passo 2 fecha.** A ME-02c segue `em andamento`, no passo 3: a recusa das obras, a elegibilidade, o miolo e
  o sorteio do real ampliado; depois dele, as transcrições do `dev`.

**Passo 3, a elegibilidade: dois dos quatro livros contados estão no treino, e a lista vai ao usuário antes
do sorteio** (2026-12-30). A v2.1 contava com quatro livros sem página no treino (spec §8b, risco 9): o
*Calculation*, o *Attacking Manual I*, o Rubinstein e o Seirawan. A medida de 2026-12-07 olhou de 2 a 4 páginas de
cada, só a 300 dpi. Agora `scripts/medidas/elegibilidade_do_real.py` segue a L-23 (a) como está escrita — a máxima
entre 150, 200 e 300 dpi e os deslocamentos de ±1 pixel —, contra as 208.981 impressões distintas da base e
das quarentenas, lidas dos 651.852 PNG do disco.

- **Os controles separam**: as seis rotuladas promovidas dão 41%, 43%, 48%, 63%, 92% e 96% (mediana 56%, pede
  mais de 20%), e as seis do Dvoretsky em N4_150, 0% (pede menos de 1%). A Kasparov p20, relatada ao lado, 1,07%.
- **A impressão só coincide no dpi em que o recorte nasceu**: as mesmas rotuladas dão zero nas outras
  resoluções. Foi o que escondeu o *Attacking Manual*: coletado a 200 dpi, dava 0% a 300.

| Obra | Páginas medidas | Vistas (> 1%) | Situação |
|---|---|---|---|
| *Calculation* (Quality Chess) | as 475 | 0 | fora do treino |
| Rubinstein, de Razuvaev e Murakhveri | as 604 | 0 | fora do treino |
| Seirawan, *Xadrez Vitorioso* | as 230 | 3 (p4, 8 e 17: 91% a 99,5%; as rotuladas) | **parcialmente visto** |
| *Attacking Manual I* (Quality Chess) | as 263 | 237, mediana 47% | **no treino** |
| Yusupov, *Build Up Your Chess* 2 (p270–555 do *Complete*) | 36 | 0 | fora do treino |
| Yusupov, *Build Up Your Chess* 3 (p556–861) | 38 | 0 | fora do treino |
| Yusupov, *Boost Your Chess* 1 (p862–1127) | 33 | 0 | fora do treino |
| Yusupov, *Boost Your Chess* 2 (p1128–1414) | 36 | 0 | fora do treino |
| Yusupov, *Boost Your Chess* 3 (p1415–1720) | 38 | 0 | fora do treino |
| Yusupov, *Build Up Your Chess* 1 (p4–269) | 33 | 10 | parcialmente visto |
| Yusupov, *Chess Evolution* 1, 2 e 3 (p1721–2612) | 112 | 108 | no treino |

- A varredura da tabela é sem o deslocamento. Com ele, na ferramenta: 15 páginas do *Calculation*, 14 do
  Rubinstein e de 11 a 12 de cada um dos cinco volumes do Yusupov, nenhuma acima de 1%. O **recorte liso não
  conta**: a caixa de um ponto de 2×2, deslocada, só pega papel, e a base tem um recorte todo branco; antes de
  tirá-lo, a p830 dava 2,4%, toda dele. Os controles, refeitos, não mudaram.
- **O que sobra pela letra da M-86**: com o *Complete* contado como uma obra, parcialmente vista, são dois livros
  de duas famílias, e a fase pararia (pede 4 de 2). Com cada volume contado como a obra que é — livro próprio,
  com ISBN e ano próprios —, são **sete livros de duas famílias**: seis da Quality Chess e o Rubinstein. O
  Seirawan, único em português, fica no estrato à parte, só descritivo.
- **O que isso custa**: a família da Quality Chess é a mais presente no treino (os três *Chess Evolution*, o
  *Attacking Manual*), e a rede conhece a letra dela, embora não estas páginas; metade da régua é um livro só, o
  Rubinstein, de fotografia e notação longa; e a recusa do *Complete* no coletor vale para o arquivo inteiro.
- **Nada foi sorteado nem recusado.** A lista das obras é a decisão que falta; decidida, ela entra na spec
  (v2.4) com o miolo, as obras vão a `proveniencia_recusada.json` e o sorteio corre.
- **Já ligado**: o `promover` recusa o recorte cujo nome traz o SHA de livro de régua (a quarentena pode ser
  mais velha que a recusa), e a janela diz quantos ficaram de fora; `config.paths.pasta_dos_livros()`. O
  "Aprender" da janela sobre uma página aberta não consulta a recusa: a L-23 (a) se reconfere a cada consulta.

**Passo 3, as regras do sorteio, escritas antes dele** (2026-12-30, a v2.4). À pergunta "Conto cada volume do
Yusupov Complete como um livro no sorteio?" o usuário respondeu "Sim, usa os volumes", com o custo dito: seis das
sete obras são da Quality Chess, e metade da régua é um livro só.

- **As obras** (`benchmarks/real_ampliado/manifesto.json`, com os SHA, o idioma, a página de símbolos e a
  elegibilidade): na régua, a família da Quality Chess — o *Calculation* (miolo p8–457, menos a p30, do corpus
  real) e os volumes 2 a 6 do Yusupov (p278–542, 564–847, 870–1117, 1136–1404 e 1423–1711) — e a da Verendel, com
  o Rubinstein (p15–513). O miolo vai do primeiro capítulo ao fim das soluções, sem os índices. À parte, o
  Seirawan (p9–212, menos a p17; as p4 e 8 já ficam antes do miolo), parcialmente visto.
- **A elegibilidade, agora em todas as páginas do miolo** das sete, com os nove deslocamentos (`elegibilidade_do_real.py`):
  2.304 páginas, nenhuma acima de 1% (a maior, 0,08%, um recorte numa página do Rubinstein).
- **A recusa**: os sete arquivos das obras estão em `proveniencia_recusada.json`, inteiros — cinco entram agora: os
  dois do *Complete*, o Rubinstein e os dois recortes do *Calculation* em `Convertidos/`.
- **O texto corrido**: a página serve com 12 linhas ou mais cuja tinta soma 5 alturas de linha. A regra das 15
  linhas, da validação, deixava passar a quase vazia: numa amostra de 96 páginas (12 de cada volume e livro),
  a sombra da borda conta como linha, e a p1311, de cinco linhas de texto, dava 17. Pela tinta, as quase vazias,
  as de exercícios e a de meia dúzia de linhas dão até 10, e as outras, 12 ou mais.
- **O sorteio** (`scripts/medidas/sorteio_do_real.py`): por família, 5 páginas de cada lado, em rodízio pelas obras, das
  quais 3 em uso; o `dev` pela semente 24; o `teste` pela ordem do HMAC-SHA256 do sal sobre (obra, página), a 20
  páginas ou mais de todo o `dev`, com a reserva; 2 páginas do Seirawan no `dev`, à parte. A lista do `teste`
  inteira, com a reserva, fica comprometida por um HMAC só: não há segundo sorteio.
- **O sal** fica em `gabarito_trancado_dir()`, gerado pela sessão que roda o `--sortear-teste`, e não por quem
  implementa; a cegueira é de procedimento (§8b, risco 2).

**Passo 3, o sorteio** (2026-12-30, sobre `6e91d09`, que traz as regras). O `dev`, por `--sortear`, sem nenhuma página
resorteada; a conferência à vista das oito em uso não achou página vazia nem só de diagramas:

| Família | Em uso | Em reserva |
|---|---|---|
| Quality Chess | *Calculation* p321, Yusupov p670 (volume 3) e p436 (volume 2) | Yusupov p1401 (volume 5) e p875 (volume 4) |
| Verendel | Rubinstein p119, 284 e 262 | Rubinstein p46 e 285 |
| Artmed (parcialmente visto, só descreve) | Seirawan p153 e 68 | — |

- **O `teste`**, por `--sortear-teste`, numa sessão de agente que não implementa: gerou o sal e gravou no manifesto a
  contagem (5 por família, 3 em uso) e o HMAC da lista, `f877c9cc…`; a segunda rodada conferiu a mesma lista. Quem
  implementa não viu as páginas.
- **Falta o passo 4**: as transcrições do `dev`, 8 páginas. Pelo custo da segunda validação (9,0 milhões de tokens em
  24 leituras de página, uns 375 mil cada), uns 3 milhões; o `teste`, 6 páginas, uns 2,3 milhões.

**Passo 4, as transcrições do `dev`** (2026-12-30; o usuário: "Sim, transcreve"). As oito páginas em uso foram lidas por
sessões novas e cegas, pelas mesmas instruções da validação, com o português do Brasil nas duas do Seirawan:

| Página | Caracteres | Discordância bruta (a cada 1.000) | Disputas | Contestados pela camada | Marcas |
|---|---|---|---|---|---|
| *Calculation* p321 | 885 | 0 | 0 | sem camada | 0 |
| Yusupov p670 (volume 3) | 1.348 | 1,49 | 2 | 24 | 0 |
| Yusupov p436 (volume 2) | 1.355 | 9,59 | 2 | sem camada | 0 |
| Rubinstein p119 | 666 | 4,52 | 1 | sem camada | 0 |
| Rubinstein p284 | 959 | 0 | 0 | sem camada | 0 |
| Rubinstein p262 | 682 | 18,79 | 5 | sem camada | 0 |
| Seirawan p153 (só descreve) | 1.604 | 0 | 0 | sem camada | 0 |
| Seirawan p68 (só descreve) | 1.459 | 2,74 | 1 | sem camada | 1 |

- **Na régua**, 5.895 caracteres (3.588 da Quality Chess, 2.307 da Verendel) e 31 discordâncias brutas em 5.892, 5,3 a
  cada 1.000. Nenhuma é letra, algarismo ou figurina trocada por outra: 13 são o espaço dentro da reticência, 13 o
  nome em branco sobre a faixa preta, que o corte partiu no meio de uma letra, 2 a chamada de nota em sobrescrito, 2
  o triângulo do lado a jogar, que sai, e 1 o espaço de uma junção. A única marca é um cisco na margem do
  Seirawan.
- **O leitor independente** só existe numa das oito: a p670, a única com camada de texto. Dos 24 ladrilhos em que ela
  contesta o que A e B leram igual, a adjudicação deu 24 às sessões. Nas outras sete, um erro que as duas cometam
  juntas passa sem aviso; o que há contra ele é a validação da L-22 (0,48 a cada 1.000).
- **O que a página do livro pediu, e a validação não** (`scripts/medidas/pagina_do_livro.py`): a página no pixel da
  própria digitalização (96 a 250 dpi; a 300 onde o PDF também desenha letras); o texto dentro da faixa de figura (o
  número do capítulo, a legenda ao lado do tabuleiro) e o título alto partido em dois, vistos na conferência das
  folhas, antes das leituras; e os parágrafos.
- **A junção dos ladrilhos inventava espaço**: `FOOTST EPS`, que A tinha lido inteiro, e `191 1`, que as duas cortaram
  no mesmo vão, 2 de 643 junções. Achadas à vista na referência composta, e não por disputa: a comparação por ladrilho não
  vê o espaço entre eles. Agora a junção suspeita (A leu colado; vão estreito entre algarismos; corte que deixou
  dúvida numa letra) vai a uma sessão com o recorte inteiro: 12 no `dev`, das quais 3 mudaram o texto.
- **Os hífens**: o léxico decidiu todos menos 3 (`sharp-er`, `set-up`, `diri-gia`), que foram a uma sessão. Só o `set-up`,
  que ficou com o hífen, tem margem: `setup` também é corrente.
- **A reticência** passa a ter uma grafia só no manual (§4.6d (b)), sem espaço entre os pontos: na p284 as duas sessões a
  escreveram espaçada, na p119, colada, e na p262, uma de cada jeito.
- **Quem compôs viu as referências**: o `dev` é à vista de quem implementa; o `teste` não pode ser. A conferência à vista
  que achou as duas junções não existe lá, e por isso as três regras acima são do script.
- **O custo**: 25 sessões, 2,6 milhões de tokens (a estimativa era 3), 17 minutos somados de sessão, quase todas em
  paralelo.
- **O que ficou guardado**: as referências em claro em `pasta_do_real_ampliado()/referencias/`, fora do git; no manifesto,
  o SHA-256 de cada uma.
- **Falta**: o passo 5 (`--rodada dev`, a regra por família da L-22 e o tamanho da L-23 (b)), o 6 (as cinco aberturas de lição)
  e o 7 (o `teste`).

**Passo 5, as regras da conta, escritas antes de o programa ler as páginas** (2026-12-30; o usuário: "Sim, medir").
O que a L-22 e a L-23 (b) deixavam por dizer:

- **A leitura** (`real_ampliado.py --rodada dev`, em `scripts/medidas/rodada_do_real.py`): `medir_paginas` da régua do
  corpus, 300 dpi, sem camada, com o dicionário do idioma do livro (o português no Seirawan, PD-42). Página com
  falha ou com o disjuntor do Tesseract disparado para a medida.
- **As páginas da régua** são as seis da Quality Chess e da Verendel. O Seirawan sai à parte e não entra em conta
  nenhuma.
- **A normalização** é a da L-22 nos dois lados, com as equivalências da §4.6d (c). Ela já junta a chamada de nota em
  sobrescrito com a comum (`¹⁹` e `19`), e por isso a transcrição não muda.
- **A regra por família**: passa a família em que o limite superior de Clopper-Pearson da validação (13 em 26.969) é
  ≤ 1/10 da taxa de erro do programa nela. Para passar, o programa precisa errar, a cada 1.000: letra 5,5,
  algarismo 12,6, figurina 28,9, sinal 239,8, pontuação 33,0, caixa 1,8 e espaço 22,0.
- **Os domínios** da §7b: NAG (ME-11a e ME-11b), os falsos mais os perdidos do NAG-F1; lances (ME-12), os lances
  ancorados e de figurina da referência que a leitura não tem iguais, com o sufixo; prosa (ME-14), os erros de
  caractere nos livros em inglês. A ME-10 conta as trocas que propõe, e não tem domínio antes de existir.
- **O tamanho**: o `teste` tem as mesmas páginas por família do `dev`, e se projeta com os mesmos erros. Cresce até 5 de
  cada lado por família. **O efeito de desenho** é o χ² de Pearson dos erros por página, repartidos pelas
  oportunidades, sobre os graus de liberdade, nunca menor que 1. O efeito mínimo detectável é 3,5·√(D·d).
- **O par de 11-09**: o peso recusado lê as mesmas páginas, só descritivo. A PD pré-registrada (L-03, item 2) se abre
  se ele erra menos na **notação** com p < 0,05 na troca de sinal; com seis páginas, só se for melhor em todas.
- **A referência não muda por causa do que o programa leu**: uma dúvida achada na comparação se anota, e não se corrige
  aqui, porque a correção puxaria a régua para o lado dele.

**Passo 5, o resultado: a transcrição serve, e o tamanho não** (2026-12-30, depois de `af69612`). O programa leu as oito
páginas com o peso de produção; nenhuma falha, e o disjuntor não disparou (`benchmarks/real_ampliado/dev_producao.json`).

| Página | Caracteres | Erros | Lances inexatos | NAG errados (dos impressos) |
|---|---|---|---|---|
| *Calculation* p321 | 894 | 27 | 1 de 22 | 3 (6) |
| Yusupov 2 p436 | 1.383 | 131 | 12 de 95 | 7 (21) |
| Yusupov 3 p670 | 1.386 | 102 | 1 de 18 | 2 (4) |
| Rubinstein p119 | 692 | 56 | 25 de 43 | 4 (7) |
| Rubinstein p262 | 703 | 42 | 14 de 25 | 1 (2) |
| Rubinstein p284 | 976 | 42 | 14 de 42 | 1 (3) |
| *Seirawan p153 e p68, à parte* | 3.089 | 40 | 10 de 75 | 0 (8) |

- **O CER da régua é 7,7%** (389 erros em 5.044 caracteres sem espaço): prosa 5,9%, notação 12,5%. No corpus de quatro
  páginas é 0,9%, com três delas em parte no treino. As duas páginas do Seirawan dão 2,1%.
- **Conferido à vista**: cada diferença contra a referência, e duas das páginas, a p119 e a p436, contra a imagem.
  Nelas a referência está certa e o erro é da leitura.
- **Uma correção da conta, feita depois de ver o resultado**: a referência escreve a reticência sem espaço (§4.6d (b)) e
  a leitura trazia o vão do livro, um erro por ponto. A regra passa a valer nos dois lados. O total desce de 446 para 389, a
  prosa de 263 para 215 e o espaço de 76 para 53; lances, NAG e os vereditos não mudam.

**A regra por família** (L-22): cinco das sete passam, com folga.

| Família | n | Erros | A cada 1.000 | O mínimo que a regra pede | Passa |
|---|---|---|---|---|---|
| letra | 3.679 | 176 | 47,8 | 5,5 | sim |
| algarismo | 612 | 78 | 127,5 | 12,6 | sim |
| figurina | 185 | 0 | 0 | 28,9 | não |
| sinal | 47 | 16 | 340,4 | 239,8 | sim |
| pontuação | 521 | 76 | 145,9 | 33,0 | sim |
| caixa | 3.679 | 1 | 0,3 | 1,8 | não |
| espaço | 990 | 53 | 53,5 | 22,0 | sim |

As duas que não passam são as que o programa quase não erra: nenhuma figurina da referência trocada ou perdida em 185, e
uma caixa em 3.679. Saem da métrica primária, e isso tira um lance dos 67 da ME-12, o `♕xg7` lido `♕Xg7`.

**O tamanho** (L-23 (b), 150 erros no domínio), com três páginas por família e com as cinco do teto da M-86:

| Domínio | Fase | Erros no `dev` | Com 5 por família | Basta | Efeito de desenho | Mínimo detectável, com 5 |
|---|---|---|---|---|---|---|
| NAG | ME-11a e ME-11b | 18 | 30 | **não** | 1,0 | 64% dos erros |
| lances inexatos | ME-12 | 67 | 112 | **não** | 7,6 | 91% |
| prosa em inglês | ME-14 | 215 | 358 | sim | 10,3 | 59% |

- **Os lotes não resolvem**: para 150 erros, a ME-12 pediria 7 páginas por família de cada lado, e a ME-11, 25. O teto é 5.
- **A ME-14 passa na contagem e quase não decide**: com as três de hoje, o mínimo detectável é 76% dos erros de prosa; com
  as cinco, 59%. O L-03 pede ganho de 10%.
- **O efeito de desenho junta as duas famílias**, e parte dele é a diferença entre elas, não entre páginas. Só como
  descrição: dentro de cada família, o dos lances é 1,6 (Verendel) e 1,0 (Quality Chess), e o mínimo detectável da
  ME-12, no teto, cairia para uns 40%. A conclusão não muda.
- **O que fica por decidir, com o usuário**: transcrever o `teste` agora (uns 2 milhões de tokens) só serviria à ME-14, e só
  para um ganho enorme. Pela 5c, a ME-11a, a ME-11b e a ME-12 fecham "sem poder no real ampliado", ou o que elas
  consertam entra como conserto, sem o `teste`. Nada disso está decidido.

**De onde vêm os erros**, o pareto por causa (164 pares): falta pontuação 20%, falta letra 10%, letra 10%, segmentação que
parte 9%, segmentação que junta 8%, falta algarismo 7%, falta espaço 7%, sobra letra 7%. Olhando os trechos:

- **A notação longa do Rubinstein** é o maior defeito: saem inexatos 53 dos 110 lances, contra 14 dos 135 da Quality Chess. O
  traço some (`f7–f5` sai `f7f5`) e o que está em volta dele vira outra coisa (`♖f8–e8` sai `♖Wh8`, `♗d2–c3` sai `♗d`).
- **O texto fora de lugar** soma uns 147 dos 400 erros com espaço, todos nas duas páginas do Yusupov menos 6: a legenda do
  diagrama, a caixa "Contents" ao lado do texto e as coordenadas do tabuleiro (`abcdefgih`).
- **O `1` do número de lance** lido `]` ou `l`: seis na *Calculation* p321 e dois na p436.
- **O número da página** some em cinco das seis: a leitura o tira de propósito, e a referência o tem.

**O par de 11-09**: o peso recusado erra 166 na notação contra 174 (p = 0,59), 62 lances contra 67 (p = 0,69) e 9 NAG
contra 18 (p = 0,13); no total, 369 contra 389 (p = 0,25). A PD pré-registrada **não se abre**. O sinal é o do por
construção, a favor do recusado, e não o do corpus de quatro páginas, e seis páginas não dizem se é acaso.

- **Falta**: a decisão sobre o `teste` e, com ela, os lotes; o passo 6 (as cinco aberturas de lição).

**O `dev` depois do conserto da notação longa** (02/01/2027, PD-49, `5a39ddb`). O conserto foi pedido pelo usuário e entrou como conserto, com
prova de defeito, controles e L-01, sem consultar o `teste`. A régua foi lida de novo no commit limpo, e os dois JSON de
`benchmarks/real_ampliado/` são os de agora; os do registro acima estão em `f73c065`.

- **A base andou antes dele**: com o PR #18, trazido do GitHub no mesmo dia, o total passou de 389 a 391 (dois erros na p436 do
  Yusupov 2), e o resto não mudou. É contra 391 que o conserto se mede.
- **O total vai a 315** erros em 5.044 (6,2%); a prosa a 193 de 3.655, a notação a 122 de 1.389, os NAG a 13 de 43 e os lances
  inexatos a **29** de 245. No Rubinstein, 16 dos 110 lances, contra 53.
- **Os vereditos são os mesmos.** Por família, as mesmas cinco passam; a figurina tem agora um erro em 185. No tamanho, só a
  prosa chega aos 150 erros, e mais longe de decidir: o mínimo detectável da ME-14 é 95% dos erros com três páginas por
  família e 73% com cinco. Os lances caem a 48 no teto, e os NAG, a 22.
- **O peso de 11-09**, lido com o mesmo conserto: 287 erros contra 315 (p = 0,13), notação 113 contra 122 (p = 0,16), lances 27
  contra 29 (p = 0,81), NAG 3 contra 13 (p = 0,13). Não se separa, e a PD continua fechada.
- **Uma correção do registro acima.** Os 0,9% do corpus de quatro páginas eram a medida de 08/12, e não a do código de então. Medido
  agora, commit a commit: 0,91% em 08/12, 0,99% em `46f1b70` (17/12), 1,06% em `b27094b` (22/12), e o mesmo 1,06% em `f73c065` e
  depois do PR #18; com este conserto, 1,03%. De 47 erros foi a 55: 5 a mais
  na p047 do Yusupov, 2 na p030 do *Calculation*, que este conserto recupera, e 1 na p034. Os outros 6 não foram consertados aqui.
- **Outro defeito achado pela suíte**: desde o PR #18 o localizador acha dois dos três tabuleiros da p20 do Khenkin
  (`tests/test_pdf_do_calibre.py`). A CI não vê, porque o PDF não está no repositório.

**O `dev` com a PD-48 junta** (02/01/2027, `1d3b2d4`). O texto fora de lugar do Yusupov era a fusão por palavra, e não a ordem de
leitura: a PD-48 reparte o registro do Tesseract que atravessa duas colunas. Os dois JSON são os desta junção; os do adendo acima
estão em `6782e18`.

- **O total vai de 315 a 251** erros em 5.044 (5,0%); a prosa a 150 de 3.655, a notação a 101 de 1.389. Os NAG (13 de 43) e os
  lances inexatos (29 de 245) não mudam. Só as duas páginas do Yusupov andam: a p670 de 81 a 35, a p436 de 118 a 100.
- **Os vereditos são os mesmos**: as mesmas cinco famílias passam, e no tamanho só a prosa chega aos 150 erros, agora no limite
  exato. A próxima melhora na prosa a tira de lá com as páginas de hoje.
- **O peso de 11-09**: 217 erros contra 251 (p = 0,13). Não se separa, e a PD continua fechada.
- **O corpus de quatro páginas** fica em 1,03% (53 em 5.170), igual com e sem a PD-48.

### Registro da ME-11a

**Em andamento** (começou em 2026-12-08, com a ME-05b fechada e a ME-02c `parada`). A ME-02c é
dependência dura da ME-11a, pela régua do ganho. A fase começa sem ela pela decisão do usuário,
"Continua com as implementações", como a ME-06 começou com a ME-05b aberta. Aqui só corre o que não
depende da régua do ganho. A spec diz, nas duas classes de mudança de leitura, que os consertos não
dependem da ME-02c.

**O que esta parte faz**:

- **A M-79, conserto.** A classe 104 do modelo tem uma TAB no rótulo, `č\t`:
  - ela chega ao texto da página pelo `normalizar_saida`, parte a palavra no `\S+` que decide o que o
    Tesseract substitui, e vai ao PDF pesquisável e ao diagrama;
  - o conserto tira a TAB da classe inteira, e o livro recebe `č`;
  - o coletor continua recebendo a classe como o modelo a emitiu: a base de treino não muda.
- **A primeira metade da M-52**: o classificador de domínio do `ocr_ab` fica congelado na régua, antes
  de qualquer troca de gramática, para o CER de notação não mudar de régua junto. Hoje ele pergunta ao
  `notacao.e_token_de_notacao`, e é essa função que a gramática nova vai trocar.
  - A conta de prosa da rodada (`rodada.py:199`) também é régua, e congela junto.
  - O reparo pelo léxico (`livro.py:2251`) usa o domínio do `ocr_ab`, e é produção. Com o congelamento,
    ele fica na gramática de hoje até a troca; a troca da M-52 decide se ele segue a régua ou o `livro`.

**O que espera a ME-02c**:

- a gramática nova (a variante `VariantesDeLeitura.gramatica`);
- a NAG-F1 no `teste` do real ampliado (L-03), com a triagem 5c no `dev`;
- a troca dos cinco outros consumidores de `e_token_de_notacao`.

Se a ME-02c fechar sem passar a L-22, a M-52 fecha "recusada: a régua não decide", como a spec manda.
Depois desta parte, a ME-11a segue `em andamento` só por isso.

**A base** (o `8f3bcb9`, numa exportação limpa com os três pesos da árvore):

- **A rodada do corpus** `2026-12-08-173803`, com `--gravar-predicoes`:
  - 47 erros de caractere em 5.170, CER 0,91% (prosa 31 em 3.412, notação 16 em 1.758);
  - as predições com SHA `730dbcf656b1…`, o mesmo das rodadas de 2026-12-07.
- **A classe 104 no corpus**: nenhuma das 4 páginas tem `č` nas predições. A L-02 do corpus se prova
  pela identidade das predições.
- **A classe 104 na base de treino**:
  - 99 recortes na pasta `ligature_hex_010d0009`, que é a classe `č\t`;
  - 59 na `sym_269`, a classe `č`;
  - nas 12 primeiras amostras de cada pasta, o desenho é o mesmo, o `c` com o caron. A TAB é sujeira do
    rótulo.
- **A suíte**: 4825 passed (a do fecho da ME-05b, no mesmo código).
- **AbbyChessCraft**: as 6 falhas conhecidas.

**Limiares, escritos antes do "depois"**:

1. **M-79**: `tests/test_crivo_gramatica.py::test_classe_com_tab` falha no `8f3bcb9` e passa depois.
   - A classe `č\t` sai `č` no texto da linha (`livro._texto_da_linha`), sem TAB e sem partir a
     palavra.
   - O coletor recebe `č\t`, como o modelo emitiu.
2. **O controle negativo**: das 314 classes do `model_meta.json`, só a 104 muda na saída do
   `normalizar_saida`; as outras 313 saem byte a byte como antes.
3. **L-01, linha de conserto**, no corpus de 4 páginas: o total de erros não sobe (base 47).
4. **L-02**: as predições da rodada com o SHA da base. A classe 104 não sai em nenhuma das 4 páginas, e
   o domínio congelado é o de hoje.
5. **A M-52, primeira metade**: `tests/test_medir_estrutura.py::test_dominio_da_regua_congelado`.
   - O domínio que o `ocr_ab` dá a um token não muda quando `notacao.e_token_de_notacao` muda: um
     espião troca a função, e o domínio fica.
   - Nos tokens da G-9, que a gramática nova vai aceitar (`Rxe4+–`, `+–`, `–+`, `Nf3□`, `Nf3N`, `⇄`,
     `Δ`), o domínio é o de hoje.
   - Nos tokens das quatro referências do corpus, o domínio congelado é igual ao de hoje, token a token
     [local].
6. **AbbyChessCraft**: o mesmo conjunto de 6 falhas. Se um golden dele mudar, vale a D-7.

**O que mudou** (o commit seguinte ao `660aefb`):

- `notacao.normalizar_saida` tira a TAB da classe inteira, depois do sinônimo.
- `ocr_ab` tem a gramática de hoje copiada (`_e_notacao_da_regua`), e o `_dominio_do_token` pergunta a
  ela, e não mais ao `notacao.e_token_de_notacao`. O `ocr_ab` deixou de importar o `notacao`.
- `rodada._fracao_da_cadeia` conta a prosa pelo domínio da régua.
- Os testes: `tests/test_crivo_gramatica.py` (`test_classe_com_tab` e
  `test_classe_sem_tab_sai_como_antes`) e `tests/test_medir_estrutura.py::test_dominio_da_regua_congelado`.
  Com o código do `8f3bcb9`, o `test_classe_com_tab` e o `test_dominio_da_regua_congelado` falham: a TAB
  passa ao texto, e o domínio segue a gramática que o espião trocou. O controle negativo,
  `test_classe_sem_tab_sai_como_antes`, passa lá também.

**Medido** (exportações limpas do `8f3bcb9` e do código novo, com os três pesos da árvore):

| limiar | base | depois | |
|---|---|---|---|
| 1. M-79 | o teste falha | passa | passa |
| 2. controle negativo: classes que mudam na saída, das 314 | — | só a 104 (`č\t` → `č`) | passa |
| 3. L-01 (conserto): erros de caractere no corpus | 47 | 47 | passa |
| 4. L-02: SHA das predições da rodada | `730dbcf656b1…` | `730dbcf656b1…` (rodada `2026-12-08-174325`) | passa |
| 5. o domínio congelado igual ao de hoje, token a token | — | 1.087 tokens das 4 referências (309 de notação) e 162.038 dos textos do Dvoretsky (46.837 de notação) | passa |
| 6. AbbyChessCraft | 6 falhas | as mesmas 6 falhas | passa |

- O A/B das quatro páginas usa o mesmo leitor que a rodada: as predições idênticas o cobrem.
- **O AbbyChessCraft passa pelo nome tocado**:
  - o `normalizar_saida` está no `texto.normalizador` e no `_o_que_as_palavras_leem` dele, que os
    testes de ligaduras, do documento e da exportação percorrem;
  - nenhum mapa nem teste dele tem o `č`, e o golden não mudou.
- **Suíte**: 4831 passed na exportação limpa. Os três pesos estavam copiados nela, então correram 3
  testes que pulam sem eles: os 4825 da base, mais os 3 novos e esses 3.

**A ME-11a segue `em andamento`**, só pela M-52: a gramática nova, a NAG-F1 dela no `teste` do real
ampliado e a troca dos consumidores esperam a ME-02c. O congelamento do domínio, que a troca pede
antes, já está feito.
