# Spec — Os motores de leitura revistos, e o motor de estrutura do livro de xadrez

Versão: 2.4 (11 rodadas de um crítico e 11 rodadas de três críticos especialistas; a 22ª reviu a régua do ganho depois da parada da ME-02a; a v2.2 e a v2.3, sem rodada, levam as decisões do usuário na L-22, e a v2.4, a dele na lista das obras da M-86)
Data: 2026-12-30 (a v2.3 é de 2026-12-23; a v2.2 é de 2026-12-08; a v2.1, de 2026-12-07; a v2.0, de 2026-12-04)
Estado: **em execução** (o registro está no roadmap); a v2.1 — a régua do ganho no real ampliado (ME-02c) — aprovada pelo usuário em 2026-12-07 ("Aprovo, piloto"); a v2.2 — a **auditoria cega** da verdade conhecida na L-22 e o **teto da ampliação** em 600 e 1.200 dpi na M-87 —, pelas decisões do usuário de 2026-12-08 ("Auditoria cega", "Até 600/1.200 dpi"); a v2.3 — a validação da L-22 **sem o N4_134** e o piso da altura da letra na M-86 —, pela decisão dele de 2026-12-23 ("Sim, sem o N4_134"); a v2.4 — cada volume do *Yusupov Complete* conta como uma obra, e as regras do sorteio —, pela de 2026-12-30 ("Sim, usa os volumes")
Base: `master` em `1869944` (as citações de código da v2.0); a v2.1 revista sobre `89c4bd2`; a v2.2 sobre `ae869b5`; a v2.3 sobre `4076e92`; a v2.4 sobre `b01a804`
Roadmap: [ROADMAP_MOTOR_DE_ESTRUTURA.md](ROADMAP_MOTOR_DE_ESTRUTURA.md) (fases `ME-nn`)
Antecessoras: [SPEC_REVISAO_GERAL_2.md](SPEC_REVISAO_GERAL_2.md),
[SPEC_IMPLEMENTACAO_OCR.md](SPEC_IMPLEMENTACAO_OCR.md), [ROADMAP_PENDENCIAS.md](ROADMAP_PENDENCIAS.md) (PD-nn)

**Prefixos reservados neste documento:** achados `A` (prosa), `G` (glifos e avaliações), `T`
(tabuleiro/diagrama), `E` (estrutura), `Q` (régua); requisitos `M`; limiares `L`; decisões do
usuário `D`; invariantes numeradas como no `CONTEXT.md` (21., 22., …); fases `ME`. O `R-nn` de
uma citação é sempre o da revisão geral 2.

## 1. O pedido e o que não é

O usuário pediu: uma análise profunda, em busca de melhorias, de todos os motores de leitura —
o texto corrido, os glifos de xadrez (figurinas) e os símbolos de avaliação de lance —; um
motor novo, altamente especializado em reconhecer a **estrutura** dos PDFs de xadrez; um
crítico exigente julgando as melhorias; e uma spec e um roadmap checáveis.

**O que esta spec é:** a lista do que tem de ser verdade quando a série fechar. **Só é
requisito o que tem `M-nn`**; o resto é explicação. Cada requisito tem fase, verificação com
nome (teste ou script), limiar (`L-nn`, ou o rótulo **descritiva**, que registra sem decidir) e,
quando há, o julgamento humano com dono e critério. Os achados da análise (§3) são o porquê,
com `arquivo:linha`. A própria spec se confere por um teste (M-47).

**Regra de verificação.** Verificação marcada **[CI]** é teste da suíte que roda sem dado fora do
git. Verificação marcada **[local]** depende de PDF ou peso fora do git: é **medida** — o JSON
vai ao registro da fase com o SHA-256 do livro —, e **teste pulado não fecha requisito**.

**O que não é:**

- não troca a cadeia de produção da página digitalizada (`core/livro.py`) nem a da camada
  (`core/pdf_nativo.py`): o motor de estrutura lê o que elas produzem e **anota**; só muda
  texto a fase que medir que muda para melhor (§7);
- não roda dentro de `livro.extrair`, `pdf_nativo.extrair` nem `passadas_de_livro` — os três
  estão no contrato do AbbyChessCraft —; roda em quem já tem o livro inteiro na mão (§4.3);
- não liga produto novo em `core/biblioteca/` (o `_tipo_regiao` de `ocr_layout.py:180` pode
  inspirar, não ser dependência);
- não cria terceiro escritor de EPUB/DOCX (ED-12) nem segundo escritor de PGN: o PGN com
  variantes é o `core/editor/pgn_io.py`, que passa a ler a árvore do motor;
- não muda a assinatura de nenhum nome público que o AbbyChessCraft usa; campo novo entra
  **por último e com padrão**;
- não repropõe o que já foi medido e recusado (§10);
- não lê notação descritiva com replay (`P4R`, `C3BR`): o motor a **reconhece** e a deixa
  fora do replay (M-12) — o conserto de fila do usuário (`ffc3ec3`) continua sendo o que se
  faz nela;
- não inventa: nenhum campo (jogador, ano, lance, peça, lado) nasce sem evidência lida; a
  legalidade escolhe entre leituras observadas (invariante 7 do `CONTEXT.md`).

**O que a série melhora, sem disfarce** (o veredito da rodada 21): todo motor tem um ganho com chance
real, mas, fora o léxico em português (M-30), o ganho é de **conserto e de detecção**, não de
reconhecimento — os consertos tiram defeitos que hoje saem calados (o corretor de prosa, a SkakNew, o
rei inventado, o `č\t`, a linha de cisco, o gatilho da trama a 150 dpi); a legalidade e a ligação
**apontam** o lance e o diagrama errados na fila em vez de deixá-los passar; e as melhorias de leitura
propriamente ditas (crivo, retreino, Tesseract, homografia, correção automática) têm teto baixo no
corpus de hoje e podem terminar recusadas — o que a série mede e registra, em vez de prometer.

**O que o motor é, sem disfarce:** boa parte dele já existe, espalhada e só no editor —
`core/editor/xadrez.py` tem a árvore (`Linha`, `:234`), a segmentação em partidas
(`segmentos`, `:176`), a conferência diagrama ↔ linha (`:176-231`), a validação com
sugestão (`validar`, `:419`; `melhor_lance_legal`, `:388`), a forma canônica de NAG
(`_codigo_do_simbolo`/`marcar_nags`, `:587-618`) e o cabeçalho (`_RE_CABECALHO`, `:79`;
`sugerir_jogadores_e_aberturas`, `:645`); `core/editor/pgn_io.py` já escreve PGN com
variantes, comentários, NAGs e `[SetUp]/[FEN]`. O motor é **a migração disso para um núcleo
puro e neutro, que o leitor também use**, mais o que nenhum dos dois tem: a régua de
estrutura, a âncora estável, a ligação diagrama ↔ lance na leitura, as funções pela
tipografia da camada, os exercícios, e a legalidade como sinal de erro do OCR.

## 2. Linha de base (lida nos documentos e no código em 2026-12-04)

Os números abaixo **não foram remedidos nesta sessão**: vêm dos registros citados. A ME-00a e a ME-00c os
remedem no `HEAD` antes de qualquer mudança, e só o número dela vale como base.

| Medida | Valor | Fonte |
|---|---|---|
| Corpus de referência | 4 páginas, 3 livros (Aagaard p30, Nunn p237, Yusupov p34 e p47), todas em inglês, `.txt` transcritos; a rodada **renderiza o PDF de origem a 300 dpi** (`rodada.medir_paginas`; os PNG de 150 dpi de `corpus_v2/images` não são o que ela lê); a resolução nativa é 150 dpi no Aagaard (971 px em 6,47 pol) e 300 no Nunn e no Yusupov | `benchmarks/corpus_v2.json` |
| CER total / prosa / notação | 0,909% (47 de 5.170) / 0,909% (31 de 3.412) / 0,910% (16 de 1.758); WER total 2,76% | `benchmarks/rodadas/2026-11-25-1815.json` |
| Pior página | Yusupov p47 (trama): 22 dos 31 erros de prosa; Nunn p237 tem zero | idem |
| O que a rodada não passa | `lex`, `probabilidade`, `camada`, CRNN — a rodada não mede o caminho que a janela usa; e não grava o texto lido, só contagens | `core/rodada.py:285-290`, `scripts/ab_ocr_livro.py:63-68`, `scripts/rodada_do_corpus.py:302-336` |
| Rede de glifos de produção | 314 classes, peso `6b613d…`, T = 1,825; teste em recorte 99,75% (F102); em página rotulada **95,82%** (13 páginas, 13.939 caracteres) | `model_meta.json`, `docs/ROADMAP_PENDENCIAS.md:411` (o 95,86% da mesma linha é do peso recusado de 11-09) |
| Medida por classe | **não há para o peso de produção**: o `relatorio_treino.txt` (fora do git) é do treino recusado, de 317 classes, e lista 67 sem validação | `relatorio_treino.txt:5` |
| Tesseract desta máquina | `v5.5.0.20241111`, `eng` e `por` **tessdata_fast** (só LSTM, sem modelo legado; SHA `7d4322bd…` e `c4932b93…`); o `tessdata_best` não está instalado; a CI usa o do apt do Ubuntu | conferido na rodada 7 |
| Proveniência do treino | `training_data/` (644.964 recortes) não grava o livro de origem; a PD-16 diz "dos mesmos livros" | nomes UUID / `pNNNN_cNNN` |
| Símbolos de avaliação nas referências | só `+-` (13×) e `±` (2×) | busca nas 4 referências |
| Diagramas, F8.4 | 346 tabuleiros de teste: identidade 99,62%; tabuleiro inteiro 92,49% no registro histórico, 93,06% sem porteiro no docstring — **duas fontes que discordam**; o porteiro a 0,98 pega 22 dos 24 errados, perde 8 certos e deixa 2 erros confiantes | `docs/historico/ROADMAP_F0-F18.md:3299-3301`, `core/diagrama.py:1564-1588` |
| Dvoretsky pela camada | 1.273 FEN (orientação pelas coordenadas em todos), lado lido em 1.235; "315 de 315 letras W/B concordam com o primeiro lance" (F110 — a contagem da rodada 6 não reproduziu esse número; a ME-00c reconta, M-24) | `docs/historico/ROADMAP_F94-F125.md:2310-2321` |
| Yusupov inteiro pelo OCR | "531 de 540 FEN" (`ROADMAP_OCR.md:1358`; a revisão geral 2 diz 541) — **é contagem de figuras com FEN, não exatidão** (`medir_passadas_de_livro.py:72` só conta) | idem |
| Estrutura | **nenhum gabarito**; a rodada tem o contrato (`medir_diagramas`, `medir_layout`, `medir_notacao`) e o dado vazio (`"semantica"` sai vazio, `core/rodada.py:107-111`, `:314`) | `core/ocr_benchmark.py:293-381` |
| Árvore de partida | só no editor (`Linha`, `segmentos`, `pgn_io`); o leitor não monta nenhuma; `core/pgn.py` monta só a principal e descarta variantes de propósito | `core/pgn.py:10-24`, `:133` |
| Notação no IR | o tipo `chess_sequence` existe (`core/editorial_model.py:26`) e a produção nunca o emite; o livro importado chega ao editor todo `estilo="corpo"`, e a árvore do editor só funciona depois de "Marcar lances" | `core/editorial_adapters.py:309-313`, `core/editor/importar_ir.py:62` |

## 3. Achados da análise, por motor

### 3.1 Prosa (`core/livro.py`, `core/services/ocr_service.py`, `core/lexico.py`)

- **A-1. A régua não mede a produção.** `rodada.py:285-290` e `ab_ocr_livro.py:63-68`
  chamam `livro.extrair` sem `lex`, `probabilidade` e `camada`; tudo o que depende do
  dicionário está fora dos 0,91%. → M-01, M-25.
- **A-2. O léxico de produção é só inglês.** `ui/reconhecimento.py:1283` chama
  `lexico.carregar` sem idioma, e `lexico.py:229-253` lê sempre `en.txt.gz`; o Hunspell
  português só entra no editor (`core/editor/ortografia.py:247-259`), e guarda as raízes em
  `palavras` e as flexões em `flexoes` (`:249-256`) — os candidatos do reparo saem de
  `palavras | do_usuario` (`lexico.py:713-727`), então ligá-lo como está proporia raiz no
  lugar de forma flexionada. → M-30.
- **A-3. A configuração do Tesseract nunca variou além do `--psm`.** Idioma único,
  `preserve_interword_spaces=1` (`ocr_service.py:367-395`), imagem PIL sem dpi (`:391`), sem
  `--user-words`, sem registro de `tessdata_fast`/`best`. A prosa de produção **é** o
  Tesseract (a cadeia sozinha dá 21,5% de CER de prosa na p30, `ROADMAP_F94-F125.md:2805`).
  → M-31.
- **A-4. A fusão não arbitra.** A palavra do Tesseract com confiança ≥ 0,5 sempre vence
  (`livro.py:1731`, `:1806-1810`), mesmo quando só a leitura da cadeia está no léxico. → M-32.
- **A-5. A fração de linhas de prosa que cai na cadeia é desconhecida** (o campo existe,
  `roteamento[*].fonte`, gravado em `livro.py:4048`). → M-02.
- **A-6. O corretor de prosa estraga texto certo, em produção.** Tem vocabulário próprio
  (wordfreq top-100k, `livro.py:2500`), não recebe `lex`, e roda **depois** da fusão
  (`livro.py:4039`). Sobre a camada do Dvoretsky (70.030 linhas, 132.679 palavras certas) fez **21
  trocas, todas erradas** (rodada 7): destruiu capturas com `+–` colado (`5.bxc7+–` → `5.bc7+–`,
  `cxd4–+` → `cd4–+`: o `+–` faz `_e_token_de_notacao` falhar) e trocou palavra por palavra do
  dicionário (`misjudging` → `judging`, `antiopposition` → `opposition`, `tragicomedy` →
  `tragedy`, `problemist` → `problems`); as trocas diretas não olham a caixa (`Zhu Chen` → `Zhu
  Then`, `Che` → `The`, `IC` → `IT`, `arc` → `are`, `payers` → `players`). A PD-20 passou com
  zero trocas em 228 mil palavras; este corretor não passaria no mesmo controle. → M-61.
- **A-7. A segunda passada sobre a trama depende do dpi e da paginação de um livro.** O gatilho é
  `n > 20000` componentes e o recorte é fixo (`ocr_service.py:505-514`): com Otsu, a p47 tem
  129.970 componentes a 300 dpi e 4.246 a 150; as aberturas p9, 19, 29, 37 e 57 têm 110–137 mil a
  300 e 1,9–4,9 mil a 150; as páginas sem trama, 1,6–2,4 mil. Um livro escaneado a 150 dpi nunca
  dispara. E os 22 erros da p47 são uns cinco defeitos diferentes (o ✓ de `Two methods`, o `5` de
  `CHAPTER 5`, um ponto, a legenda `Diagram 5-1`, o cabeçalho em negativo `A.Yusupov – A.Reuss`,
  `ROADMAP_OCR.md:1381-1384`), com n = 1. → M-62, M-87.
- **A-8. "Estar no léxico" não diz quase nada para palavra curta.** O léxico de produção tem
  310.465 formas (os 237 mil nomes em minúsculas) e reconhece 88,9% das combinações de 2 letras,
  21,7% das de 3 e 3,0% das de 4, inclusive `rn`, `cl`, `tl`, `ii`, `lhe`; e a fusão casa tokens
  n:m (`livro.py:1764-1810`). → M-32.

### 3.2 Glifos e símbolos de avaliação (`core/neural_*`, `core/nags.py`, `core/notacao.py`, `core/mapa_glifos.py`)

- **G-1. Nenhuma medida por símbolo do peso de produção, e nenhuma proveniência** (§2).
  → M-03, M-04, M-26.
- **G-2. O portão do peso novo não vê regressão de símbolo raro**
  (`core/portao_do_modelo.py:41,138-148` compara CER por página e total). → M-34.
- **G-3. A legalidade já roda na produção, mas só para o lado a jogar** —
  `lado_a_jogar._lance_legal` (`:290-325`, RG-14) e `livro._ajustar_lado_por_legalidade`
  (`:3785-3812`), com as origens `"lance"` e `"legalidade"` — e **não sobre o texto da
  notação**: `notacao.analisar` (`notacao.py:526`), que acha o lance lido errado, só roda no
  menu "Validar notação" (`ui/reconhecimento.py:1688-1740`), em `pgn.py:228` e no editor.
  → M-21, M-33.
- **G-4. Não há crivo de gramática SAN+NAG.** A cadeia tem os crivos de proporção (F106) e de
  alfabeto (F117); `predict_topk` existe (`neural_trainer.py:823`). → M-35.
- **G-5. Um símbolo tem muitas grafias.** `+-` é ligadura, `+` e `-`, `+–`, `+−`; o `–` de
  `+–` sai com confiança 0,40–0,44 e é preenchido pelo Tesseract (`livro.py:1488-1493`);
  `RE_SINAL_DE_AVALIACAO` (`notacao.py:379`) e `RE_LANCE_ESTRITO` (`:368`) não cobrem todas;
  a métrica dobra `†→+` e `– — −→-` (`core/ocr_ab.py:117-125`) e por isso não vê esses erros.
  → M-10, M-05.
- **G-6. Ligaduras de figurina escapam do mapa.** Classes `♔e ♕f ♕x ♗a ♗x .♗`
  (`model_meta.json`) contra `FIGURINAS` de uma letra (`notacao.py:49-52`, aplicado por box
  em `:214`); há um rótulo sujo `č\t` (índice 104). → M-11.
- **G-7. A tabela de fontes de figurina é fechada** (`pdf_nativo.py:229-236`, `:431`, `:439`),
  e o reparo do ToUnicode ausente só aceita ♔♕♖♗♘ (`mapa_glifos.py:56`) — de propósito: a
  trava de `mapa_glifos.py:47-56` impede reescrever traço ou aspa que caíram em U+FFFD. → §9
  (candidata).
- **G-8. A referência se contradiz sobre `±`/`⩲` na Aagaard p30**
  (`docs/ROADMAP_OCR.md:546` contra `docs/REVISAO_MODOS_OCR.md:488`). → D-1; até lá, a página
  não serve de prova para esse par.
- **G-9. Há duas gramáticas de notação.** `e_token_de_notacao`, `RE_LANCE_ESTRITO` e
  `RE_SINAL_DE_AVALIACAO` (`notacao.py:368-381`) recusam `Rxe4+–`, `+–`, `–+`, `Nf3□`, `Nf3N`,
  `e8♕`, `⇄`, `Δ`, `⯹`, `⌓`, `⨀`: o `⇄` ou o `Δ` solto vira prosa e a palavra do Tesseract o
  substitui (`livro.py:1759`, `:1790-1800`); o `–` de `+–` nunca se preenche (`:1531`). A mesma
  função decide o domínio da régua (`ocr_ab.py:14,140`), as suspeitas e a ortografia do editor.
  → M-52.
- **G-10. Erro silencioso na camada.** A entrada genérica `("figurine", FIGURINAS_SIMPLES)`
  (`pdf_nativo.py:225,236`) casa a `SkakNew-Figurine` do LaTeX skak, em que `⩲ ⩱ ∓ ∞ ± ↑ → ⇄ ⨀`
  moram em `f g e k c C A V D` (lido na `cmap`): a fonte tem mapa, não entra em `sem_mapa`
  (`:715`), e sai `12.♘f3 f`. A fonte desconhecida abaixo de 16 glifos por página (`:439`,
  `:775`) não deixa rastro. → M-53, M-54.
- **G-11. Os pares confundidos e quem os resolve.** A confiança da família `-`/`–`/`—` se divide
  (esticados em 32×32 são a mesma imagem; o `–` de `+–` sai a 0,40–0,44, `livro.py:1488`), e o
  mesmo vale para `+`/`✝`. Par a par:

  | Par | Quem resolve |
  |---|---|
  | `!`/`l`/`I`/`1`, `?`/`2`, `∞`/`oo`, N de novidade / N de cavalo | a gramática, depois de um SAN completo (M-10, M-35) |
  | `□`/`O`/`0` | a proporção, no molde da F106 (que já usa a altura de referência para `.`/`■`; F19/F41 recusaram a altura para caixa alta, não para símbolo), e a gramática do roque |
  | `♗`/`♘`, `♔`/`♕` | a tabela de confusões da M-21, com a legalidade |
  | `-`/`–`/`—`, `+`/`✝` | a confiança somada por família de mesma saída canônica (M-55) |
  | `±`/`⩲`, `⩱`/`∓` | **nada**: as duas vias são legais e a forma é quase a mesma; só a matriz de confusão por par (M-04), e a G-8 aberta |
  | `⇆`/`⇄` | só a canonização (M-10) |

  → M-04, M-10, M-21, M-35, M-55. Calibrar T por família **não** entra: muda só a escala (AUROC entre 0,87 e 0,90 para T de 0,5 a
  8, `calibracao.py:17-26`) e vira tabela de limiares, parente da F123 recusada.

### 3.3 Tabuleiro e diagrama (`core/diagrama.py`, `core/deteccao_de_tabuleiro.py`, `core/lado_a_jogar.py`)

- **T-1. Na leitura, ninguém confere o FEN do diagrama contra a posição da partida.** Só o
  editor (`xadrez.segmentos`) avisa "diagrama n não bate com a linha"; o leitor (`pelo_lance`,
  `lado_a_jogar.py:331-379`) olha a casa de chegada do último lance e se o próximo é jogável.
  → M-22.
- **T-2. O árbitro só conta reis e peões na ponta** (`diagrama.py:1381-1459`); os tetos de 8
  peões e 16 peças já existem, mas como veto do porteiro (`_plausivel`,
  `diagrama_modelo.py:176-186`), que nunca disparou nos 346 da F8.4; não há `status()` nem conta
  exata de promoção. E o árbitro **promove a rei a casa mais barata**, seja qual for o lugar da
  classe K no ranking dela (`diagrama.py:1446-1455`): no diagrama sem rei da p35 do Dvoretsky
  (`8/8/p1P5/P7/8/8/8/8`), isso cria peça — fere a invariante 7. → M-37.
- **T-3. A orientação sem rótulo é suposição** (`diagrama.py:826-849`, `:1696`;
  `livro.py:3857`), e nenhum diagrama invertido real foi medido. → M-23.
- **T-4. A homografia do detector é jogada fora** (`deteccao_de_tabuleiro.py:388-398`;
  `diagrama.py:1487`, `:1068`): 62/64 casas a 4°, 23/64 a 10°
  (`deteccao_de_tabuleiro.py:46-59`). → M-38.
- **T-5. O diagrama em imagem dentro do PDF sai com orientação e lado fixos**
  (`pdf_nativo.py:2373-2377`). → M-38.
- **T-7. A ligação não alcança os diagramas que precisam dela.** A `Figura` (`pagina.py:119-198`)
  não guarda nada por casa; o recorte sai sem FEN (`livro.py:3914-3919`,
  `pdf_nativo.py:2380-2385`); `pontuacoes_de_casas` só é usada pela biblioteca, e as chaves dela
  estão na orientação impressa, sem a `virada` (`diagrama.py:1199-1231`). Com o porteiro a 0,98,
  só tem FEN o diagrama de 64 casas firmes. → M-57, M-58.
- **T-8. No Dvoretsky o diagrama vem quase sempre antes da solução.** Das 1.250 figuras com lance
  numerado depois (contadas pelo crítico na camada), 806 recomeçam em `1.`, 212 começam acima de 1
  sem continuar, e só 232 continuam o número de antes do diagrama. O veredito em massa é
  `posicao_nova`, e `confere` tem teto de ~18% lá. → L-05.
- **T-9. Dois caminhos decidem a figura.** `_figura_da_imagem` (`pdf_nativo.py:2337-2390`) não
  tem rótulos, lado da legenda, `_ajustar_lado_por_legalidade` nem `_leitura_estavel`: é uma
  cópia pobre de `livro._figura_do_diagrama`. → M-59.
- **T-10. O corpus real tem dois diagramas**: Nunn p237 ("399a") e Yusupov p47 ("Diagram 5-1",
  num painel com trama). A Aagaard p30 e a Yusupov p34 não têm nenhum, embora o `corpus_v2.json`
  diga `diagram`/`diagramas` (linhas 22 e 87); as referências são `.txt`, sem FEN. A régua de
  diagrama por construção é só Merida (o Dvoretsky). → M-06, M-60.
- **T-6. A rodada não lê FEN**: `scripts/rodada_do_corpus.py:335` fixa `"diagramas":
  "recorte"` (e `rodada.py:288`), a figura sai com `fen=None` (`livro.py:3914-3919`), e
  `medir_diagramas` casa por ordem (`ocr_benchmark.py:328-337`). → M-06.

### 3.4 Estrutura (`core/pdf_nativo.py`, `core/pagina.py`, `core/editorial_*`)

- **E-1. O intermediário só tem três tipos de bloco** (`Paragrafo`, `Figura`, `Tabela`,
  `core/pagina.py:226`); partida, variante, comentário, exercício e capítulo moram em booleanos
  e regex soltos. `Paragrafo.papel` já existe e é outra coisa: `header`, `footer` ou `caption`,
  vindos do IR (`pagina.py:99-102`; `editorial_adapters.py:311-313`, `:651`). → M-13, M-45, §4.5.
- **E-2. Os dois caminhos divergem na estrutura:** capítulo e seção só na camada
  (`pdf_nativo.py:1545`, `:1721`, `:1788`; no OCR `DETECTAR_CAPITULOS = False`,
  `livro.py:3198`, de propósito — F111); tabela só no OCR; itálico só na camada; as duas
  passadas de cabeçalho com réguas diferentes. → §4.6, M-15.
- **E-3. Linha principal × variante:** na camada há negrito (`_abre_paragrafo`,
  `pdf_nativo.py:1670`) e recuo; no OCR só o número que retrocede, e a tipografia foi **medida e
  refutada** no OCR (AUROC 0,55–0,67, PD-19). → M-13, M-15.
- **E-4. O cabeçalho de partida não vira campos na leitura.** Só o editor o lê;
  `pgn.py:232-250` grava `Event` e `Date` e recusa nomes de propósito ("um White errado é pior
  que ausente", `:235-240`), e recusa pôr variante no ramo errado (`:20-24`). → M-16, M-41.
- **E-5. Exercício ↔ solução e remissões não existem**; o número do diagrama só como regex de
  legenda (`pdf_nativo.py:1976`, `:1993`); `MARCAS_DO_LADO` só em inglês (`:1995-2002`). → M-17.
- **E-6. O IR não recebe o que o leitor sabe** (§2, "Notação no IR"). Emitir `chess_sequence`
  não é de graça: o gate lê o bloco como PGN **a partir da posição inicial**
  (`editorial_quality_gate.py:61-71`, e todo parágrafo do meio de uma partida sairia
  "sequência ilegal"); muda a marcação do HTML (`editorial_export.py:420`), a prioridade da fila
  (`editorial_review.py:51`) e o peso da amostra ativa (`ocr_phase7.py:128`); e a volta
  (`_bloco_de_volta`, `editorial_adapters.py:638-652`) não leva nada disso ao `exportar.py`.
  → M-40 (pelo `style`, sem mudar o `kind`), D-5.
- **E-7. Os sinais tipográficos morrem cedo:** corpo da letra, x, recuo e nome da fonte ficam
  em `_Linha` dentro de `extrair_pagina` (`pdf_nativo.py:2397`). → M-14.
- **E-8. A junção entre páginas apaga a página de origem.** `juntar_entre_paginas` cola o
  texto da página n+1 no parágrafo da página n, desloca `negrito`/`italico`/`inicios` e põe
  `-1` nos `registros` que vieram de lá (`pdf_nativo.py:2828-2848`). → M-19.

### 3.5 Régua (`scripts/`, `core/rodada.py`, `benchmarks/`)

- **Q-1. Quatro páginas, um idioma, 47 erros.** Três referências sem conferência contra o
  impresso (`ROADMAP_OCR.md:1380-1388`); um erro vale 0,03 ponto de CER de prosa; a Nunn p237
  não tem erro nenhum. Esse corpus segura o "sem piora", **não** sustenta um "melhorou". → M-09
  (corpus por construção, sem trocar o real pelo sintético — invariante 12; descritivo desde a ME-02a),
  M-86 e M-87 (o real ampliado, a régua do ganho desde a v2.1), L-01, L-03.
- **Q-2. Nada de estrutura é medido.** → M-06, M-07, M-08, M-28.

## 4. O motor de estrutura

### 4.1 O que ele é

Um núcleo **puro** — só a biblioteca padrão, `python-chess`, `core.nags` e `core.log` (e `core.pagina`
só no adaptador `da_pagina`); nunca `core.notacao`, `core.editorial_*`, `core.editor`, Tk, cv2,
numpy, PIL, fitz ou torch (M-29) — que recebe a sequência de itens de um livro (texto, diagrama, título) e
devolve a **estrutura de xadrez do livro**: as partidas como árvores de lances com variantes,
comentários e NAGs; a ligação de cada diagrama ao lance em que a posição dele acontece; a função
de cada parágrafo; os cabeçalhos de partida como sugestões com procedência; os pares exercício
↔ solução; e as suspeitas que nascem de tudo isso.

Ele é especializado porque usa o que nenhum OCR genérico tem: **o jogo de xadrez como modelo de
linguagem**. Um lance só existe se for legal na posição; a posição do diagrama tem de ser a da
partida no ponto em que ele aparece; o número do lance diz de quem é a vez e quando uma
variante volta. Cada uma dessas regras é, ao mesmo tempo, um reconhecedor de estrutura e um
detector de erro de leitura.

**A estrutura é derivada** (invariante 24). Ela nunca é fonte de verdade nem se grava como
estado próprio: recalcula-se do livro, é determinística e idempotente (M-19), e o que persiste
é só a decisão humana sobre uma suspeita dela, como evento no diário. Por isso a releitura de
um trecho no editor (ED-30) não deixa estrutura velha: a próxima chamada recalcula.

### 4.2 Onde ela mora

```
core/estrutura/
    __init__.py        vazio (ou `__getattr__` tardio): `import core.notacao` não carrega o motor
    motor.py           estruturar(itens, *, idioma, modo, cancelar=None, progresso=None) -> EstruturaDoLivro
    itens.py           a entrada neutra: ItemDeTexto, ItemDeDiagrama, ItemDeTitulo, Sinais, Ancora, Casa2
    da_pagina.py       PaginaExtraida[] -> itens   (o adaptador do leitor)
    modelo.py          Lance, Variante, PartidaDoLivro, LigacaoDeDiagrama,
                       MarcaDeEstrutura, Exercicio, SuspeitaDeEstrutura, EstruturaDoLivro
    tokens.py          tokens, forma canônica de NAG, ligaduras, idiomas, descritiva
    replay.py          LinhaDeJogo (a Linha do editor), o número que retrocede, segmentação, validação
    ligacao.py         diagrama <-> lance, orientação e lado pelo replay
    funcoes.py         a função de cada parágrafo, com o sinal declarado por caminho
    cabecalho.py       cabeçalho de partida como sugestão com procedência
    exercicios.py      número de exercício, solução, remissão
core/editor/estrutura_do_livro.py   Livro do editor -> itens   (o adaptador do editor)
```

**A função única** (M-46), em dois tempos. **Na ME-03** saem de `core/editor/xadrez.py` para
`core/estrutura/` — com o editor reexportando os nomes de hoje — só as **primitivas de texto**:
`tokens` (`:108`), `Linha` (`:234`, que lá se chama `LinhaDeJogo`, porque há `Linha` em
`core/livro.py:3030`, `core/geometria_da_linha.py:211` e `core/editor/relatorios.py:56`),
`custo_da_troca` (`:373`), `melhor_lance_legal` (`:388`), `_codigo_do_simbolo` (`:587`) e
`_RE_CABECALHO` (`:79`). `segmentos` (`:176`), `posicao_apos` (`:318`), `validar` (`:419`) e
`sugerir_jogadores_e_aberturas` (`:645`) **ficam no editor** chamando essas primitivas, porque
dependem do que só o modelo dele tem (`bloco.numero`, `bloco.id`, os trechos `papel=="lance"` e
`papel=="jogador"`, `:158-173`, `:201-208`, `:652-657`). **Na ME-04a**, com o modelo do motor
pronto, as quatro passam a ser o adaptador do editor sobre o núcleo, e a regra do número que
retrocede (`notacao._posicoes_possiveis`, `:663`) sai de `core/notacao.py` já reescrita em
dicionário (M-66) — uma tabela de paridade só para ela. Testes de paridade fixam o comportamento
**antes** de cada tempo.

**O módulo de cada nome** (com os ajudantes que vão junto): `tokens.py` — **um só** `FIGURINAS` (o do
`notacao`, na mesma ordem, porque `_PECAS` vem dele; hoje o editor tem um segundo dicionário igual,
`xadrez.py:54`), `FIGURINA_DA_LETRA`, `GLIFOS_DE_XADREZ`, `NAGS_AMBIGUOS` (`:91`), `Token`,
`_RE_TOKEN`, `_lance`, `_PECAS`, `tokens(texto, *, mapa=MAPA_EN)` (o padrão mantém o comportamento
de hoje; o voto da M-12 passa o mapa), `lance_em_san`, `codigo_nag` (não `codigo_do_simbolo`, que já é nome público de `ui/editor/paleta.py:66`); `replay.py` —
`LinhaDeJogo` com `_novo_board`, `_jogar`, `_posicao_do_fen` (`:272-295`), `custo_da_troca` com os
`CUSTO_*` (`:369`), e `melhor_lance_legal(board, lido, confiancas, *, desempate_por_prefixo)` **sem
valor padrão**: as duas cópias de hoje já são funções diferentes — a do editor desempata pelo
prefixo e devolve um empatado só (`xadrez.py:401-415`), a do `notacao` não desempata
(`notacao.py:505-519`) e o `analisar` decide por `len(empatados) == 1` (`:623-627`) —, então o
`notacao` passa `False` e o editor `True` (senão o OCR corrigiria lances que hoje ficam ambíguos, e a
L-02 quebraria); no `custo_da_troca`, se divergirem, vence a do `notacao`, que é a de produção;
`cabecalho.py` — `RE_CABECALHO`. Um teste confere a identidade de cada nome reexportado
(`xadrez.FIGURINAS is notacao.FIGURINAS is tokens.FIGURINAS`), e `monkeypatch` de uma primitiva só se
faz no módulo do núcleo (hoje ninguém faz `monkeypatch` desses nomes, nem aqui nem no AbbyChessCraft,
que só lê `notacao.FIGURINAS`). O `core/estrutura/__init__.py` fica vazio, ou com `__getattr__`
tardio: `import core.notacao` não pode carregar o motor inteiro.

**A tabela de paridade** é `tests/dados/estrutura/paridade.jsonl`, uma linha `{id, funcao, entrada,
saida}`, gravada por `scripts/medidas/gravar_paridade.py` no `HEAD` de antes da ME-03 (com o SHA no
cabeçalho; recusa sobrescrever). Cobre o `tokens`, a `Linha`, o `validar` e também o que eles
alimentam: `marcar_lances` (`:572`), `para_letras`, `para_figurinas`, `_para_en` (`:465-517`),
`figurina_ao_digitar` (`:520`), `nags_usados`, `legenda_sugerida` (`:892`), o PGN (`pgn_io.py:89`,
`:163`, `:206`) e a paleta (`ui/editor/paleta.py:70`). A linha de desvio ganha `desvio: "M-nn"`,
`saida_desvio` e `teste` (o nodeid). O teste falha quando a linha sem marca difere de `saida`; quando a
marcada difere de `saida_desvio` (a marca não é passe livre); quando o `M-nn` não está na lista fechada
da fase; quando o nodeid não existe; e quando a marca está morta (a saída voltou à antiga). A tabela do
Kasparov fica fora do git (`config.paths`), só com o SHA de cada bloco e a saída, marcada `slow`, e pula
por `pytest.skip` sem o livro.

**Paridade não é preservar defeito.** O código herdado tem defeitos de xadrez provados na
rodada 4 do crítico (§11): letra de peça fora de `KQRBN` vira lance de peão sem aviso (`Cf3` →
`f3`, `Dxd4` → `d4`, `xadrez.py:61`); todo FEN de diagrama vira "brancas a jogar, sem roque,
lance 1" (`xadrez.py:278`, `pgn_io.py:123`); a `Linha` não confere o número do lance e, depois de
uma falha, joga o lance seguinte pelo lado errado; `validar` joga a sugestão e segue sem conferir
o que vem depois (`xadrez.py:449-453`), e a cópia de `notacao.py:604-607` já diverge dela; `(D)` e
os rótulos de ramo (`a)`, `A1)`) viram parênteses; `gxh6` lido `g16` vira o lance `g1` (o
`_RE_TOKEN` não tem fronteira à direita, `xadrez.py:72`), e `57..` vira `57.` (o lance passa ao outro
lado). A ME-03 grava a paridade **com** esses
defeitos (a tabela é o retrato de hoje); a ME-03b e a ME-04a os corrigem, cada um pela sua linha da **lista
fechada de desvios** (M-20, M-21, M-49, M-50, M-12, M-13, M-10), cada desvio com o teste que o
prova e a linha da tabela de paridade marcada `desvio: M-nn`. Desvio fora da lista é regressão.

**A lista fechada de desvios da ME-03b** (os testes em `tests/test_estrutura_tokens.py`, salvo o 21):

| # | Desvio | Requisito | Teste |
|---|---|---|---|
| 1 | `C D T L S A F P` não viram peão | M-12 | `::test_letra_desconhecida_nao_vira_peao` |
| 2 | `R` rei ou torre pelo voto | M-12 | `::test_R_rei_ou_torre_por_voto` |
| 3 | livro de figurinas não sai indeciso | M-12 | `::test_livro_de_figurinas_nao_e_indeciso` |
| 4 | `:` e `×` são captura | M-12 | `::test_captura_dois_pontos` |
| 5 | algébrica longa com `-`, `–`, `—` e espaços, e `e5xd6` | M-12 | `::test_algebrica_longa` |
| 6 | as formas do número das negras (`n...`, `n…`, `n. ...`, `n. …`, `n ...`, `. . .`) | M-12 | `::test_formas_do_numero_das_negras` |
| 7 | número sem ponto (só no livro em que é a forma dominante) | M-12 | `::test_numero_sem_ponto` |
| 8 | placar e decimal não são número | M-12 | `::test_placar_e_decimal_nao_sao_numero` |
| 9 | promoção `=X`, `X`, `(X)`, `/X` | M-12 | `::test_promocao_quatro_formas` |
| 10 | `+-` colado ao lance | M-10 | `::test_grafia_para_nag` |
| 11 | `Qe1+-+` é xeque mais `$19` | M-10 | `::test_xeque_e_negras_ganham` |
| 12 | `+/=`, `oo`, `=/=` | M-10 | `::test_grafia_para_nag` |
| 13 | `Nf3N` é `$146` | M-10 | `::test_novidade_colada` |
| 14 | `Δ` e `∆` são `$140` | M-10 | `::test_grafia_para_nag` |
| 15 | `†`/`‡` pelo replay | M-10 | `::test_cruz_pelo_replay` |
| 16 | NAG de lado sem replay fica no comentário | M-10 | `::test_nag_de_lado_pelo_replay` |
| 17 | `?` de pergunta | M-10 | `::test_pergunta_nao_e_erro` |
| 18 | `1–0`, `½–½` | M-10 | `::test_resultado_com_travessao` |
| 19 | o token `diagrama` para `(D)` | M-12 | `::test_D_e_diagrama` |
| 20 | ligaduras do modelo expandidas no token | M-11 | `::test_ligaduras_do_modelo` |
| 21 | as exclusões do lance ancorado, uma por linha | M-50 | `tests/test_estrutura_replay.py::test_lance_ancorado` |
| 22 | prefixos de cor por idioma | M-12 | `::test_colocacao_por_idioma` |
| 23 | a descritiva | M-12 | `::test_descritiva` |
| 24 | citação em outra notação | M-12 | `::test_citacao_em_outra_notacao` |
| 25 | fronteira à direita do lance e o `lance_quebrado` | M-12 | `::test_fronteira_do_lance`, `::test_lance_quebrado_so_candidato` |

**A entrada neutra.** O núcleo não conhece nem `PaginaExtraida` nem o modelo do editor:

- `ItemDeTexto(texto, chave, sinais)` — `chave` é opaca ao núcleo: a fachada passa `(numero,
  ordem)` e a converte em id de bloco por um `id_do_bloco` exportado do `editorial_adapters` (o
  `estruturar` roda antes do adapter, quando o id `block-{doc}-p{n}-b{ordem}` ainda não existe,
  `editorial_adapters.py:286`, `:445`), e o editor passa `bloco.id`; `sinais` é o que o caminho sabe (negrito, itálico,
  corpo, recuo, fonte, `leitura` = `camada`/`imagem`/`editor`, `estilo` do editor);
- `ItemDeDiagrama(fen, fen_candidato, rotulo, lado, lado_origem, orientacao, alternativas, ancora)`
  — `rotulo` é o número impresso do diagrama ("Diagram 12", "D23", `1-7`), para a M-17;
  `fen` é o aceito pelo porteiro; `fen_candidato` e `alternativas` (as top-2 das 64 casas, em
  coordenadas do tabuleiro) vêm de `Figura.leitura_candidata` (M-57). **No editor** não há leitura:
  `fen_candidato=None`, `alternativas=()`, e o `lado_origem` é `usuario` quando o `Diagrama` tem
  `lado_indicador`, senão `convencao` (o diagrama reprovado chega ao editor como figura ou parágrafo,
  `importar_ir.py:230-235`, e o `Diagrama` exige FEN válido, `modelo.py:385-388`); o `difere` com
  proposta e o resgate não existem no editor, e a paridade os exclui; o `rotulo` sai de
  `rotulo_impresso` (M-17) aplicado ao parágrafo vizinho, nunca do `Diagrama.numero` (que é um
  `int` de ordem, `modelo.py:372`);
- `ItemDeTitulo(texto, nivel, ancora)`.

### 4.3 Onde ela roda (M-39, M-48)

Em quem já tem o livro inteiro na mão — nunca dentro do leitor:

1. **A fachada editorial** (`EditorialPipeline`, montada por
   `editorial_legacy.pipeline_de_producao`): depois de ler as páginas pedidas e antes do
   adapter, sobre a lista inteira; grava a marca no `style`/`metadata` dos blocos do IR (M-39).
2. **"Exportar → Livro"** (`ui/exportacao.py` → `core/exportar.py`): sobre a lista de páginas
   antes de escrever, quando o modo não é `desligado` (M-48).
3. **"Abrir PDF" e "Reler o trecho" do editor**, que montam a fachada fora da janela, por
   `scripts/pdf_para_editor.py:86-101` (chamado por `core/editor/abrir_pdf.py:27`): opção
   `--motor-de-estrutura`, passada pelo `abrir_pdf` com o valor das preferências (M-64); a
   releitura com `--paginas` sai `parcial`, e o adaptador do editor recalcula.
4. **O documento editorial reaberto** (a fila, a exportação de um IR salvo): só o `_process_legacy`
   da fachada tem `PaginaExtraida` (`editorial_pipeline.py:1066-1072`; o `process` por página,
   `:835-897`, fica `desligado`), e depois de um evento de revisão os derivados saem do IR (M-39):
   `estrutura_do_documento(doc)` vai do IR aos itens por `aplicar_revisao`/`blocos_de_volta`,
   memoizada por `(VERSAO_DA_ESTRUTURA, modo, idioma, tupla de (block.id, sha12 do valor))`, no
   `BackgroundTask`, ao abrir a fila e ao exportar (M-81).
5. **O editor**: sobre o `Livro` do modelo dele, pelo adaptador próprio, no lugar das funções
   que hoje fazem isso cada uma do seu jeito (M-46).

O modo se escolhe numa chave do nível de cima das preferências (`config/settings.py`,
`motor_de_estrutura`, com `desligado` de padrão; valor desconhecido vira `desligado` com WARNING; a
mescla do save, `settings.py:79-87`, aguenta a chave nova) que a janela passa à fachada e ao exportar; quem chama `estruturar`
direto passa o argumento. `livro.extrair`, `pdf_nativo.extrair`, `passadas_de_livro` e
`OpcoesDeLeitura` não mudam, salvo o campo e o parâmetro novos, com o padrão de hoje, da M-84. Quando o pedido é um intervalo de páginas, a partida que atravessa
a borda sai com `estado="parcial"` e o motivo `fora_do_intervalo`, e nenhuma suspeita de ilegal
nasce do corte (M-44).

### 4.4 Os quatro modos

| Modo | O que faz | Muda o texto? |
|---|---|---|
| `desligado` | nada (o padrão até a fase que o liga medir) | não |
| `marcar` | grava as marcas no IR (`metadata["estrutura"]`) | **não** (M-18) |
| `propor` | `marcar` + suspeitas com a alternativa (lance legal, casa do diagrama, orientação) na fila | não |
| `aplicar` | `propor` + troca o que a regra medida autoriza, guardando a leitura anterior como alternativa; as trocas de um item vão da direita para a esquerda, para não deslocar as âncoras que faltam | sim, só pela regra cuja precisão passou o L-06 (M-33) |

**O motor nunca derruba a exportação** (M-65). Quem chama `estruturar` o envolve: `except
Cancelled: raise` **antes** de `except Exception` nos dois `try` (o do chamador e o de cada partida;
o `OCRCancelled` herda de `Cancelled`, que herda de `Exception`, `ocr_runtime.py:25`,
`task_service.py:28`, e sem isso o Cancelar viraria `erro_interno` e a tarefa terminaria como
sucesso; `livro.py:4626-4627` já faz assim); qualquer outra exceção vira modo efetivo `desligado`, WARNING com o traceback, "motor falhou" no relatório, e a saída
idêntica à do `desligado`; erro dentro de uma partida a deixa `parcial`/`erro_interno` e as outras
seguem; o cancelamento (`cancelar`, chamado a cada item e a cada partida; quem chama passa
`token.raise_if_cancelled`) atravessa o motor sem deixar estrutura parcial gravada. O motor cabe
num orçamento (L-16) e tem tetos: profundidade de variante 8, a regra de ruído da M-21, a fila
limitada da M-42.

### 4.5 O modelo

- `Ancora(pagina, item, inicio, fim, contexto)` — `pagina` é o índice da página no PDF
  (`PaginaExtraida.numero`, base 0; `-1` sem origem) onde o trecho está, pela `inicios` e pela junção
  (M-19) — **não** a página impressa, que os dados não têm (o fólio é detectado e descartado,
  `pdf_nativo.py:2703-2716`); `item: int` é a posição na lista de itens (o id do bloco mora na
  `chave` do item); `contexto` é o sha12 de `texto[max(0, inicio−24):fim+24]` com os espaços
  normalizados (as duas margens de 24 contadas no texto normalizado e o trecho à parte,
  `contexto_local`: normalizada a janela inteira, a que começa um caractere antes, com um espaço na
  ponta, dava o mesmo contexto) — uma assinatura **local**: se o texto do item mudou, procura-se esse contexto no texto
  novo; com um achado só, `inicio` e `fim` andam; senão, a suspeita vira `ancora_desatualizada` e não
  se aplica (M-44; o molde da identidade do diário, invariante 19). Trocar uma vírgula longe do
  trecho não invalida nada.
- `Lance(lido, san, numero, lado, ancora, nags, comentario, origem)` — `lido` é o texto como veio;
  `san` é o lance jogado no replay (vazio se não jogou); `numero` e `lado` são os **lidos** (o lance não
  jogado não perde a numeração no PGN, e o `23.Rf8` legal onde se esperava `22...Rf8` vira
  `numero_fora_de_ordem`, não `lance_ilegal`); `nags` é uma tupla na ordem do livro; `origem` é
  `lido` ou `proposto` (invariante 21).
- `Variante(lances, filhas, comentario_inicial, nags_iniciais, rotulo, coordenada)` — **`filhas[i]`
  são as alternativas a `lances[i]`**: partem da posição **antes** dele e são irmãs dele no
  `GameNode` (`1.e4 e5 (1...c5)` põe `c5` como irmão de `e5`; `filhas[0]` são as alternativas ao
  primeiro lance da linha, `1.e4 (1.d4)`); `len(filhas) == len(lances)`; `comentario_inicial` e
  `nags_iniciais` são os de antes do primeiro lance (o `starting_comment`); `rotulo` é o `A)`/`W3a)`;
  `coordenada` marca os ramos rotulados sem retomada (§4.6c (d)).
- `PartidaDoLivro(id, fen_inicial, principal, cabecalho, estado, motivo, ancoras,
  idioma_da_notacao, resultado, ultimo_lance_jogado, comentario_inicial)` — `resultado` (`1-0`, `0-1`,
  `1/2-1/2`, `*`, com âncora) e `ultimo_lance_jogado` (o caminho onde a partida real termina: a análise
  depois do resultado, "1-0. Se 31...Rf8 32.Qxh7#", vai ao comentário do último nó); `id` é o sha12 de
  `pagina|item|contexto` da primeira âncora, e é o mesmo que a marca e a ligação usam — não se chama `Partida` porque há `Partida` em `core/pgn.py:51` e
  `core/editor/pgn_io.py:38`. `estado` é `integra`, `parcial` (dessincronia, ou corte do
  intervalo; `motivo` diz qual), `descritiva` (notação descritiva, fora do replay) ou
  `sem_posicao` (fragmento sem posição conhecida). `fen_inicial` sai de `posicao_de_partida`
  (M-49), nunca de um FEN completado com ` w - - 0 1`.
- `LeituraCandidata(fen, alternativas, mexida, motivo)` — a leitura do diagrama com as top-2 das 64
  casas, em `core/pagina.py` (M-57).
- `LigacaoDeDiagrama(figura, partida, caminho, meio_lance, veredito, casas, orientacao, lado)` —
  `veredito` decidido nesta ordem (M-22): `confere` (igual a alguma posição da janela — os
  últimos 4 meios-lances e os nós das variantes abertas —, com `meio_lance` dizendo qual);
  `sem_lance` (delimitador antes, ou nenhum lance numerado nos 3 parágrafos anteriores);
  `posicao_nova` (o próximo lance numerado joga no diagrama e não no replay, ou o número não
  continua); `difere_por_marca` (a peça a mais do diagrama tem ocupação fraca e a casa está
  vazia no replay: resíduo de `x`, ponto ou seta — não se propõe peça); `difere` (só se os 2
  lances seguintes jogam **nos dois** tabuleiros, o número continua e são ≤ 2 casas, com a
  alternativa top-2); `indeciso` (o resto: não gera suspeita, é contado). A comparação é por
  `board_fen`, com as marcas fora; o lado sai do meio-lance que casou, e repetição na janela deixa
  o lado indeciso. **A janela** são os ancestrais do ponto no caminho da árvore (até 4
  meios-lances) mais os nós com `(D)` — não os últimos lances em ordem de texto (na Nunn p237 o
  `(D)` de "W3) 1 ♔d1" está a ~20 meios-lances da figura, depois de toda a W3a); os `(D)` da página
  (ou do par de páginas) se emparelham com as figuras **primeiro por igualdade de `board_fen`**, e a
  ordem (o n-ésimo `(D)` com a n-ésima figura) só decide o que sobrar; se as contagens diferem e a
  igualdade não resolve, não liga (uma figura sem `(D)` não desloca as seguintes). Só se ressincroniza em `posicao_nova`, e
  a pilha de variantes se preserva.
- `MarcaDeEstrutura(funcao, profundidade, partida, sinal, confianca)` — vai ao IR numa chave só,
  `metadata["estrutura"] = {"versao": VERSAO_DA_ESTRUTURA, "funcao", "profundidade", "partida",
  "sinal", "confianca"}` (a constante mora em `core/estrutura/modelo.py`, e toda fase que muda uma
  regra a incrementa; `partida` é o sha12 da primeira âncora da partida); `style["chess_role"]` é
  só a **projeção** dela para o HTML e o `importar_ir`, gerada pela mesma função, e um teste confere
  que as duas batem. Não há campo no `Paragrafo` (o leitor não precisa dele, e ele cresceria o
  contrato do AbbyChessCraft): quem precisa da marca a recalcula (invariante 24). `funcao`
  ∈ `principal`, `variante`, `comentario`, `misto`, `cabecalho_partida`, `enunciado`,
  `solucao`, `titulo`, `regra` (quadro de princípio, só com o sinal tipográfico da camada), `""`;
  introdução, resumo e índice são `comentario`; o cabeçalho de estudo ou de diagrama ("Grigoriev
  1937", "Botvinnik – Keres"; 334 viram `<h2>` no Dvoretsky) é `cabecalho_partida`, nunca `titulo`. **Não se chama `papel`**: `Paragrafo.papel` é o do IR
  (`header`/`footer`/`caption`) e tem precedência — parágrafo com `papel` não recebe `funcao`
  (M-45). `sinal` diz de onde veio (`parenteses`, `numero_que_volta`, `negrito`, `recuo`,
  `cabecalho`, …).
- `SuspeitaDeEstrutura(id, codigo, ancora, mensagem, alternativas)` — `id` = sha12 de
  `codigo|pagina|contexto|lido|alternativa`, estável entre recálculos e entre edições longe do trecho
  (sem deslocamento absoluto; com a página, o mesmo erro em duas partidas não dá o mesmo id). A conversão em `Motivo`
  (`core/editorial_suspeitas.py:156`) mora no `editorial_adapters`, não no núcleo (senão nasce o
  ciclo estrutura → editorial_suspeitas → notacao → estrutura). **Na fila e no diário** (M-42): cada suspeita do motor
  é um **item próprio** da fila, montado de `estrutura_do_documento` (M-81), fora do filtro
  `_decision_requires_review` (que trabalha por bloco e devolve `False` para `reviewed`,
  `editorial_review.py:84-85`: um `reviewed` tiraria o bloco inteiro da fila, e um bloco já editado
  nunca mostraria suspeita nova); dispensar é um evento com `status` = o de antes (`automatic` e
  `unresolved` são válidos, `editorial_model.py:30`), `reason_codes=("estrutura_dispensada",)` e
  `metadata.estrutura_dispensadas=[id]`, e a fila filtra pelo id — recalculada, a suspeita dispensada
  não volta; o "aceitar semelhantes" exclui os códigos do motor; aceitar é um `edit` com o código; **nunca**
  `rejected` (que tira o bloco da exportação, `editorial_adapters.py:677`); o `aplicar` vira eventos
  do autor `motor`, desfazíveis, sem tocar o valor lido (invariante 2: a releitura do diário não
  pode pular a correção do usuário por "lido de outro jeito", `editorial_review.py:862-864`); os
  códigos do motor ficam fora do gate de release (`editorial_quality_gate.py:21-25,124-135`) até a
  D-4. Os códigos são fechados, em **três classes** (a tabela `CODIGOS` da §4.5b): `aponta_erro` —
  `lance_ilegal`, `numero_fora_de_ordem`, `xeque_nao_confere` (`+`/`#`/`†` lido sem xeque no replay),
  `resultado_contradiz_posicao` (só quando `board.outcome()` existe no nó final: mate ou afogamento
  contra o resultado impresso; abandono não se confere), `diagrama_difere`,
  `glifo_de_figurina_sem_mapa`, `letra_em_livro_de_figurina`, `orientacao_sugerida`, `lado_sugerido`,
  `lance_ambiguo`, e `partida_parcial` com o motivo `parentese_sem_par` (um `)` perdido pelo OCR) — vão
  à fila e entram na precisão do L-18; `pede_decisao` — `cabecalho_sugerido`, `solucao_sem_exercicio`,
  `idioma_local`, `diagrama_confirmado`, `estipulacao_nao_confere` (costuma ser solução dupla ou erro
  do autor), `diagrama_sem_par` (o `(D)` sem figura, ou a figura sem `(D)` num livro que usa `(D)`) —
  vão à fila; `informa` — `partida_parcial` com os outros motivos, `ancora_desatualizada`,
  `idioma_indeciso` (**só o relatório**). São **19** códigos (a M-47 confere a contagem contra a `CODIGOS`). A lista completa: `lance_ilegal`,
  `numero_fora_de_ordem`, `xeque_nao_confere`, `resultado_contradiz_posicao`, `diagrama_sem_par`,
  `diagrama_difere`, `orientacao_sugerida`, `lado_sugerido`, `ancora_desatualizada`,
  `partida_parcial`, `cabecalho_sugerido`, `solucao_sem_exercicio`, `idioma_indeciso`,
  `glifo_de_figurina_sem_mapa`, `diagrama_confirmado`, `letra_em_livro_de_figurina`, `idioma_local`, `estipulacao_nao_confere`, `lance_ambiguo`. O `motivo` de `partida_parcial` é um de
  `dessincronia`, `fora_do_intervalo`, `ruido`, `parentese_sem_par`, `profundidade`, `erro_interno`,
  `lacuna` (M-20 (j)).
  **Ordem total** das suspeitas por (página, item, início, código).
- `estruturar(itens, *, idioma, modo, cancelar=None, progresso=None)` (a assinatura única): `idioma` é o da **prosa** (os marcadores "if", "se",
  "wenn"…, as frases de lado). O idioma da **notação** (as letras de peça) se infere por livro
  (M-12) e vai em `PartidaDoLivro.idioma_da_notacao`.
- `EstruturaDoLivro(partidas, ligacoes, exercicios, suspeitas, contagens)`.
- **No IR** o schema continua `pyboxeditor.editorial-document/v1` (as chaves são opcionais, e a
  validação, `editorial_model.py:415-449`, não olha `style`/`metadata`); só vai `dict`, nunca
  dataclass; `style.junctions` entra em `FAIXAS_DO_TEXTO` (`editorial_model.py:580`), e
  `style.chess_role` e `metadata.estrutura` saem quando o valor do bloco muda (são derivados:
  recalculam-se), para nunca voltarem velhos ao `Paragrafo` pelo `_bloco_de_volta`.

### 4.5b O modelo tipado (para `core/estrutura/itens.py` e `modelo.py`)

Tudo `frozen` (a estrutura é derivada, invariante 24), só tipos que o `json` serializa sem ajuda;
`from __future__ import annotations` (a `EstruturaDoLivro` cita `LigacaoDeDiagrama` e `Exercicio`, que
nascem na ME-05b e na ME-06: até lá as tuplas saem vazias).
`Orientacao`, `Lado` e as origens do lado seguem os vocabulários de `core/pagina.py`.

```python
VERSAO_DA_ESTRUTURA: Final[int] = 1
Funcao = Literal["principal", "variante", "comentario", "misto", "cabecalho_partida",
                 "enunciado", "solucao", "titulo", "regra", ""]
EstadoDaPartida = Literal["integra", "parcial", "descritiva", "sem_posicao"]
MotivoParcial = Literal["dessincronia", "fora_do_intervalo", "ruido", "parentese_sem_par",
                        "profundidade", "erro_interno", "lacuna"]
Veredito = Literal["confere", "sem_lance", "posicao_nova", "difere_por_marca", "difere", "indeciso"]
ClasseDoCodigo = Literal["aponta_erro", "pede_decisao", "informa"]
CODIGOS: Final[dict[str, ClasseDoCodigo]] = {...}   # os 19 da §4.5; partida_parcial pela tabela
                                                   # CLASSE_DO_MOTIVO (parentese_sem_par: aponta_erro)

@dataclass(frozen=True)
class Sinais:            negrito: bool; italico: bool; corpo: float | None; recuo: float | None
                         fonte: str; leitura: Literal["camada", "imagem", "editor"]; estilo: str
@dataclass(frozen=True)
class Ancora:            pagina: int; item: int; inicio: int; fim: int; contexto: str
@dataclass(frozen=True)
class ItemDeTexto:       texto: str; chave: tuple[int, int] | str; sinais: Sinais
                         juncoes: tuple[tuple[int, int, int], ...] = ()   # a do Paragrafo (M-19)
@dataclass(frozen=True)
class Casa2:             casa: str; pecas: tuple[str, str]; confiancas: tuple[float, float]
@dataclass(frozen=True)
class ItemDeDiagrama:    fen: str | None; fen_candidato: str | None; rotulo: str; lado: str
                         lado_origem: str; orientacao: str; alternativas: tuple[Casa2, ...]
                         ancora: Ancora | None
@dataclass(frozen=True)
class ItemDeTitulo:      texto: str; nivel: int; ancora: Ancora | None
@dataclass(frozen=True)
class Lance:             lido: str; san: str; numero: int | None; lado: str; ancora: Ancora
                         nags: tuple[int, ...]; comentario: str; origem: Literal["lido", "proposto"]
@dataclass(frozen=True)
class Variante:          lances: tuple[Lance, ...]; filhas: tuple[tuple["Variante", ...], ...]
                         comentario_inicial: str; nags_iniciais: tuple[int, ...]; rotulo: str
                         coordenada: bool
@dataclass(frozen=True)
class CampoDoCabecalho:  valor: str; ancora: Ancora; confirmado: bool
@dataclass(frozen=True)
class PartidaDoLivro:    id: str; fen_inicial: str; principal: Variante
                         cabecalho: dict[str, CampoDoCabecalho]; estado: EstadoDaPartida
                         motivo: MotivoParcial | None; ancoras: tuple[Ancora, ...]
                         idioma_da_notacao: str; resultado: CampoDoCabecalho | None
                         ultimo_lance_jogado: tuple[str, ...]; comentario_inicial: str
@dataclass(frozen=True)
class LigacaoDeDiagrama: figura: int; partida: str | None; caminho: tuple[str, ...]
                         meio_lance: int | None; veredito: Veredito; casas: tuple[str, ...]
                         orientacao: str; lado: str
@dataclass(frozen=True)
class Exercicio:         rotulo: str; enunciado: Ancora; solucao: Ancora | None; diagrama: int | None
                         chave: tuple; lado: str; estipulacao: str; estado: str
@dataclass(frozen=True)
class MarcaDeEstrutura:  funcao: Funcao; profundidade: int; partida: str; sinal: str; confianca: float
@dataclass(frozen=True)
class SuspeitaDeEstrutura: id: str; codigo: str; motivo: str; ancora: Ancora; mensagem: str
                           alternativas: tuple[str, ...]
@dataclass(frozen=True)
class EstruturaDoLivro:  partidas: tuple[PartidaDoLivro, ...]; ligacoes: tuple[LigacaoDeDiagrama, ...]
                         exercicios: tuple[Exercicio, ...]; suspeitas: tuple[SuspeitaDeEstrutura, ...]
                         marcas: dict[int, MarcaDeEstrutura]; contagens: dict[str, int]

class EstruturaNoIR(TypedDict):          # metadata["estrutura"] de um bloco
    versao: int; funcao: str; profundidade: int; partida: str; sinal: str; confianca: float
```

As chaves de `contagens` são fechadas: os baldes e os estados da §5 (`lances_achados`,
`nao_ancorado`, `sem_posicao`, `tentado`, `jogado_lido`, `jogado_por_proposta`, `abandonado`,
`empates`, e uma por estado e por código). A `LeituraCandidata` (M-57) é a materialização da
**posição candidata** do glossário, não um termo novo. A palavra "âncora" tem dois sentidos na spec:
a `Ancora` (o trecho de texto) e a âncora do diagrama da §4.6c (g), que é um nó da árvore — o código
chama a segunda de `LigacaoDeDiagrama.caminho`; as `alternativas` da `SuspeitaDeEstrutura` são SAN, as
do `ItemDeDiagrama` são `Casa2`.

### 4.6 Os sinais, por caminho

Nenhum sinal se supõe igual nos dois caminhos (E-2). Cada regra declara em que caminho vale, e
o teste dela roda nos três (camada, imagem, editor), com a fixture de formas
`tests/dados/estrutura/formas.json`.

| Sinal | Camada | OCR | Editor |
|---|---|---|---|
| parênteses e colchetes | sim | sim | sim |
| número que retrocede, `n...` | sim | sim | sim |
| legalidade (replay) | sim | sim | sim |
| diagrama ↔ lance | sim (FEN exato) | sim (FEN do porteiro; casa trocada vira proposta) | sim |
| negrito da linha inteira | sim (bandeira da fonte) | **não** (PD-19: AUROC 0,55–0,67) | estilo do parágrafo |
| recuo, corpo da letra, nome da fonte | sim, depois de M-14 | não | não |
| título de capítulo/seção | o que a camada já marca | **não** (F111) | `Titulo` do modelo |
| cabeçalho de partida | sim | sim, como sugestão | sim |

### 4.6b Onde mora cada artefato

Todo artefato novo de medida mora por `config.paths`, com variável de ambiente própria, padrão
dentro de `data_dir()` e reapontado pelo `tests/conftest.py` — nunca relativo ao cwd, nunca dentro
de `pasta_de_treino()` (que, sem a variável, aponta a base de 644.965 recortes do usuário):

| Artefato | Função | Variável | No git? |
|---|---|---|---|
| as rodadas | `pasta_das_rodadas()` | `PYBOXEDITOR_RODADAS_DIR` | o JSON de números sim; as predições não |
| o depósito de predições (M-69) | `deposito_de_predicoes()` | `PYBOXEDITOR_DEPOSITO_DIR` | não (texto de livro) |
| a base de treino aumentada (M-76) | `pasta_de_treino_aumentado()` | `PYBOXEDITOR_TREINO_AUMENTADO_DIR` | não |
| as anotações trancadas (M-75) | `gabarito_trancado_dir()` | `PYBOXEDITOR_TRANCADO_DIR` | não (só os SHA) |
| as referências do real ampliado (M-86) | `pasta_do_real_ampliado()` | `PYBOXEDITOR_REAL_AMPLIADO_DIR` | não (texto de livro; o manifesto guarda os SHA do `dev` e o HMAC da lista do `teste`) |
| os PDFs dos livros (M-86) | `pasta_dos_livros()` | `PYBOXEDITOR_LIVROS_DIR` | não (o padrão é a pasta `PDF/` do projeto, que o `.gitignore` já deixa fora; o manifesto guarda os SHA) |
| `benchmarks/estrutura/`, `benchmarks/por_construcao/`, `benchmarks/real_ampliado/` | — | — | sim: números, prefixos, SHA, caixas; nunca texto inteiro de livro |

**Determinismo das imagens** (M-69): a degradação usa uma biblioteca só (Pillow) e
`numpy.random.Generator(PCG64)` com semente tirada de `sha256(semente, página, nível)`, nunca de
`hash()`; os `medir_*` recusam rodar fora das versões do `constraints.txt` (o Python do app tem
PyMuPDF 1.26.6, Pillow 12.0.0, numpy 2.2.6, cv2 4.10 e torch 2.14; o `.venv`, 1.27.1, 12.1.1, 2.4.2,
4.13 e 2.10: as imagens não sairiam iguais); o SHA do manifesto vale por plataforma e versões, e a
CI nunca compara com um SHA gerado no Windows.

### 4.6c Manual de anotação (normativo para a M-74 e a M-75)

- **(a) Unidade e precedência.** A unidade é o parágrafo da camada. Precedência: `papel` > `titulo`
  > `cabecalho_partida` > `enunciado` > `solucao` > {`principal`, `variante`, `misto`} >
  `comentario`.
- **(b) Principal × variante.** O parágrafo que cria nó na profundidade 0 é `principal`; o que só
  cria nós de profundidade ≥ 1 é `variante`; a profundidade do parágrafo é a menor entre os nós que
  ele cria. Sem parênteses, a principal é a linha que o autor **retoma** depois do desvio (ou a em
  negrito, sinal só da camada, M-15); o lema repetido é retomada, não ramo (M-20 (b)).
- **(c) Misto × comentário.** `misto` se a prosa passa de 50% das palavras **e** o parágrafo cria
  nó; `comentario` se não cria nó (só cita lance já jogado, ameaça `...X` sem número, casa solta,
  M-50).
- **(d) Ramos rotulados sem retomada** (`A)`, `B1)`, `W3a)` da Nunn) se marcam `coordenados: true`,
  e a medida de árvore ignora a ordem entre esses irmãos (escolher o ramo A como principal seria
  arbitrário).
- **(e) Seção de exercícios.** Na seção de soluções, `solucao` vence `principal`.
- **(f) Marcas da legenda** — `(D)`, `W?`, o número do diagrama — não são texto do parágrafo.
- **(g) A âncora do diagrama** é `{partida, caminho: [SAN da raiz ao nó], meio_lance}`: o nó cuja
  posição **depois** do lance é a do diagrama (nunca o lance seguinte); o lado a jogar é o do lance
  seguinte; o `caminho` atravessa variantes. Fora disso a âncora é `null` com `motivo` ∈
  {`abre_partida`, `exercicio`, `hipotetico`, `ilustrativo`} (o `W?`/`B?` do Dvoretsky é
  `exercicio`).
- **(h) Anotação cega.** As duas anotações não veem a saída do motor nem uma à outra.
- **(i) Desempate.** As divergências vão ao usuário com a regra citada.

### 4.6d Manual de transcrição (normativo para a M-87)

- **(a) O que entra, e em que ordem.** Todo texto impresso da página, na ordem de leitura (coluna por
  coluna, de cima para baixo): cabeçalho corrente, número de página, títulos, prosa, notação, legendas
  de diagrama e notas. **Um parágrafo por linha** da transcrição, como nas 4 referências do
  `corpus_v2`; título e legenda, uma linha cada. A **tabela** e a **partida em colunas** (brancas |
  pretas) se leem linha a linha, da esquerda para a direita, uma linha da tabela por linha da
  transcrição. Saem, com o diagrama, o tabuleiro, as figuras, as coordenadas do tabuleiro e a marca de
  lado a jogar; os ornamentos (as linhas de `*` do Darcy Lima) saem marcados `⟦orn⟧`.
- **(b) A grafia do livro.** O que está impresso, não o que devia estar: o erro tipográfico fica, e a
  grafia anterior ao Acordo Ortográfico (`idéia`) também — a sessão não moderniza. A palavra
  hifenizada no fim da linha se transcreve **inteira, sem o hífen** (a leitura com léxico a junta,
  `livro._juntar_no_hifen`, e o hífen solto contaria um erro por linha); o hífen de palavra composta
  fica, e a dúvida vai à adjudicação. Versalete se escreve em maiúscula. A reticência se escreve sem
  espaço entre os pontos (`28....`), mesmo quando o livro a compõe espaçada: o vão é da composição, e as
  sessões o viam numa página e na outra não (o Rubinstein, 2026-12-30).
- **(c) Os sinais, numa tabela fechada.** Cada sinal impresso tem **um** código: as figurinas
  `♔♕♖♗♘♙`, numa cor só; os sinais de avaliação nas grafias de `NAG_POR_GRAFIA` de
  `tokens_da_regua.py` (o `+–` e o `–+` com U+2013; a ideia em `Δ`, U+0394; `□`, `⨀`, `○`, `↑`, `→`,
  `⇄`); o `†` como impresso (U+2020); `½` em U+00BD; a forma ASCII impressa (`+/=`, `+/-`) em ASCII; a
  letra de peça (`K`, `Q`, `N`, `C`, `D`, `T`) como impressa. Um sinal fora da tabela vai à adjudicação
  com o recorte, e a página de símbolos do livro ("Key to symbols", no manifesto) limita o conjunto: o
  sinal que ela não tem é suspeito. **As equivalências são da conta, não da transcrição**: `Δ≡△`,
  `†≡✝`, `0-0≡O-O` (e `0-0-0≡O-O-O`) e as grafias de um mesmo NAG se juntam nos dois lados antes da
  conta, pela `EQUIVALENCIAS` de `real_ampliado.py`; o `_TIPOGRAFIA` do corpus de 4 páginas não muda
  (a L-01 compara com a base dela).
- **(d) Dúvida, sem palpite e sem o jogo.** O caractere que a sessão não lê com certeza se marca
  `⟦?⟧`, ou com as leituras que ela admite (`⟦±|⩲⟧`); nunca um palpite, e **nunca decidido pelo jogo**
  (a legalidade do lance, a peça plausível na posição): o glifo se lê pelo desenho.
- **(e) Cegueira, ampliação e contexto.** A sessão vê só a imagem: nem a saída de OCR nenhum, nem a
  camada de texto do PDF, nem a outra transcrição (§4.6c (h)). A imagem chega com **≥ 4× o pixel da
  página original** (a página de 150 dpi em 1 bit, a ≥ 600 dpi) — **até 600 dpi**, e a segunda sessão e
  a releitura até 1.200 (v2.2: a página de 300 dpi vai a 600 e a 1.200, como a de 150; a 4× do pixel
  de 300, uma folha levava um ladrilho só, e a validação custava o dobro) —, em ladrilhos de meia linha quando a
  faixa não cabe no visor sem reduzir; cada figurina e cada sinal se relê numa segunda passada a 6–8×.
  Das duas sessões, **uma lê sem contexto**: ladrilhos de no máximo ¼ de linha, embaralhados, que o
  script recompõe pela posição; a outra lê as faixas. Toda sessão é nova — a do `dev` também —, nunca a
  que implementa.
- **(f) A adjudicação** vê só o ladrilho da disputa e as leituras em disputa, em ordem sorteada e sem
  a autoria (`--disputas`), e decide pelo impresso. O que ela não decide fica marcado, e **sai só o
  token**, nunca a linha: com as leituras admitidas (`⟦±|⩲⟧`), qualquer uma delas conta como certa no
  CER, e o token fica fora do NAG-F1 e dos lances inexatos; com `⟦?⟧`, o token sai das duas contas. As
  marcas cobrem **≤ 1% dos caracteres da página** (senão a página volta à adjudicação) e se contam por
  família e por livro: acima de 5% num livro, a família fica "não medida" nele.

### 4.7 Nomes novos (a criar)

Um nome por linha, com o tipo (vocabulário fechado), o módulo dono, a fase que o cria e se ele **fica
quando a fase é recusada**. A M-47 confere sem `git` e sem subprocesso, pelo tipo: `pacote`,
`módulo`, `script`, `dado`, `teste` — o caminho existe; `classe`, `função`, `constante` — `ClassDef`,
`FunctionDef`, `Assign` ou `AnnAssign` (a constante anotada, `VERSAO_DA_ESTRUTURA: Final[int] = 1`) no
AST do módulo dono; `campo` — `AnnAssign` na classe do módulo dono
(há `Paragrafo` e `Figura` em `core/pagina.py` e em `core/editor/modelo.py`, e `Pedido` em
`core/editor/abrir_pdf.py` e em `core/editorial_review.py`: vale o módulo dono); `opção` — um
`add_argument` dentro do `construir_parser` do script, pelo AST (sem importar o torch); `parâmetro` —
o nome na assinatura da função, pelo AST; `chave` e `variável` — um `ast.Constant` com o texto no
módulo dono, e, quando o dono é um `.json`, a chave no JSON carregado. Antes da fase que o cria, o nome está ausente (nenhum dos abaixo existe em `1869944`).

| Nome | Tipo | Módulo dono | Fase | Fica se recusada |
|---|---|---|---|---|
| `tests/test_spec_motor_de_estrutura.py` | teste | — | ME-00a | sim |
| `pioras_em_contagem` | função | `core/rodada.py` | ME-00a | sim |
| `pasta_das_rodadas` | função | `config/paths.py` | ME-00a | sim |
| `PYBOXEDITOR_RODADAS_DIR` | variável | `config/paths.py` | ME-00a | sim |
| `repositorio_do_abbychesscraft` | função | `config/paths.py` | ME-00a | sim |
| `PYBOXEDITOR_ABBY_DIR` | variável | `config/paths.py` | ME-00a | sim |
| `--linha` | opção | `scripts/rodada_do_corpus.py` | ME-00a | sim |
| `--paginas` | opção | `scripts/rodada_do_corpus.py` | ME-00a | sim |
| `construir_parser` | função | `scripts/rodada_do_corpus.py` | ME-00a | sim |
| `construir_parser` | função | `scripts/ab_ocr_livro.py` | ME-00a | sim |
| `--com-lexico` | opção | `scripts/rodada_do_corpus.py` | ME-00a | sim |
| `--com-lexico` | opção | `scripts/ab_ocr_livro.py` | ME-00a | sim |
| `--camada` | opção | `scripts/rodada_do_corpus.py` | ME-00a | sim |
| `--camada` | opção | `scripts/ab_ocr_livro.py` | ME-00a | sim |
| `--gravar-predicoes` | opção | `scripts/rodada_do_corpus.py` | ME-00a | sim |
| `--gravar-predicoes` | opção | `scripts/ab_ocr_livro.py` | ME-00a | sim |
| `--livro` | opção | `scripts/rodada_do_corpus.py` | ME-00a | sim |
| `--diagramas` | opção | `scripts/rodada_do_corpus.py` | ME-00c | sim |
| `scripts/medidas/medir_estrutura.py` | script | — | ME-00c | sim |
| `scripts/medidas/tokens_da_regua.py` | script | — | ME-00c | sim |
| `benchmarks/estrutura/` | dado | — | ME-00c | sim |
| `benchmarks/estrutura/lados_yusupov.json` | dado | — | ME-00c | sim |
| `VariantesDeLeitura` | classe | `core/editorial_legacy.py` | ME-00c | sim |
| `ConfigTesseract` | classe | `core/editorial_legacy.py` | ME-00c | sim |
| `variantes` | campo | `core/editorial_legacy.py` (`OpcoesDeLeitura`) | ME-00c | sim |
| `identidade` | função | `core/editorial_legacy.py` (`VariantesDeLeitura`) | ME-00c | sim |
| `variantes` | parâmetro | `core/livro.py` (`extrair`) | ME-00c | sim |
| `AVISO_SEM_REI` | constante | `core/diagrama.py` | ME-00e | sim |
| `AVISO_FORA_DA_CONTA` | constante | `core/diagrama.py` | ME-00e | sim |
| `scripts/validar_gabarito_estrutura.py` | script | — | ME-01 | sim |
| `benchmarks/estrutura/trancadas.json` | dado | — | ME-01 | sim |
| `scripts/medidas/julgamento.py` | script | — | ME-01 | sim |
| `--medir-trancadas` | opção | `scripts/medidas/julgamento.py` | ME-01 | sim |
| `--reabrir` | opção | `scripts/medidas/julgamento.py` | ME-01 | sim |
| `gabarito_trancado_dir` | função | `config/paths.py` | ME-01 | sim |
| `PYBOXEDITOR_TRANCADO_DIR` | variável | `config/paths.py` | ME-01 | sim |
| `scripts/medidas/medir_simbolos.py` | script | — | ME-02a | sim |
| `scripts/medidas/medir_por_construcao.py` | script | — | ME-02a | sim |
| `benchmarks/por_construcao/` | dado | — | ME-02a | sim |
| `deposito_de_predicoes` | função | `config/paths.py` | ME-02a | sim |
| `PYBOXEDITOR_DEPOSITO_DIR` | variável | `config/paths.py` | ME-02a | sim |
| `origem_sha256` | campo | `core/coleta.py` (`Coletor`) | ME-02a | sim |
| `scripts/medidas/real_ampliado.py` | script | — | ME-02c | sim |
| `--sortear` | opção | `scripts/medidas/real_ampliado.py` | ME-02c | sim |
| `--faixas` | opção | `scripts/medidas/real_ampliado.py` | ME-02c | sim |
| `--validar` | opção | `scripts/medidas/real_ampliado.py` | ME-02c | sim |
| `--rodada` | opção | `scripts/medidas/real_ampliado.py` | ME-02c | sim |
| `--teste` | opção | `scripts/medidas/real_ampliado.py` | ME-02c | sim |
| `--disputas` | opção | `scripts/medidas/real_ampliado.py` | ME-02c | sim |
| `--trancar` | opção | `scripts/medidas/real_ampliado.py` | ME-02c | sim |
| `--releitura` | opção | `scripts/medidas/real_ampliado.py` | ME-02c | sim |
| `--auditoria` | opção | `scripts/medidas/real_ampliado.py` | ME-02c | sim |
| `--validacao` | opção | `scripts/medidas/real_ampliado.py` | ME-02c | sim |
| `CONFUSOES_PLANTADAS` | constante | `scripts/medidas/real_ampliado.py` | ME-02c | sim |
| `construir_parser` | função | `scripts/medidas/real_ampliado.py` | ME-02c | sim |
| `EQUIVALENCIAS` | constante | `scripts/medidas/real_ampliado.py` | ME-02c | sim |
| `--sortear-teste` | opção | `scripts/medidas/real_ampliado.py` | ME-02c | sim |
| `scripts/medidas/sorteio_do_real.py` | script | — | ME-02c | sim |
| `scripts/medidas/elegibilidade_do_real.py` | script | — | ME-02c | sim |
| `origem_no_nome` | função | `core/coleta.py` | ME-02c | sim |
| `tests/test_real_ampliado.py` | teste | — | ME-02c | sim |
| `benchmarks/real_ampliado/` | dado | — | ME-02c | sim |
| `pasta_do_real_ampliado` | função | `config/paths.py` | ME-02c | sim |
| `PYBOXEDITOR_REAL_AMPLIADO_DIR` | variável | `config/paths.py` | ME-02c | sim |
| `pasta_dos_livros` | função | `config/paths.py` | ME-02c | sim |
| `PYBOXEDITOR_LIVROS_DIR` | variável | `config/paths.py` | ME-02c | sim |
| `fora_do_treino` | chave | `core/dados/fontes_de_diagrama.json` | ME-02b | sim |
| `core/estrutura/__init__.py` | pacote | — | ME-03 | sim |
| `core/estrutura/itens.py` | módulo | — | ME-03 | sim |
| `core/estrutura/tokens.py` | módulo | — | ME-03 | sim |
| `core/estrutura/replay.py` | módulo | — | ME-03 | sim |
| `core/estrutura/cabecalho.py` | módulo | — | ME-03 | sim |
| `core/editor/estrutura_do_livro.py` | módulo | — | ME-03 | sim |
| `ItemDeTexto` | classe | `core/estrutura/itens.py` | ME-03 | sim |
| `ItemDeDiagrama` | classe | `core/estrutura/itens.py` | ME-03 | sim |
| `ItemDeTitulo` | classe | `core/estrutura/itens.py` | ME-03 | sim |
| `Sinais` | classe | `core/estrutura/itens.py` | ME-03 | sim |
| `Ancora` | classe | `core/estrutura/itens.py` | ME-03 | sim |
| `Casa2` | classe | `core/estrutura/itens.py` | ME-03 | sim |
| `LinhaDeJogo` | classe | `core/estrutura/replay.py` | ME-03 | sim |
| `MAPA_EN` | constante | `core/estrutura/tokens.py` | ME-03 | sim |
| `codigo_nag` | função | `core/estrutura/tokens.py` | ME-03 | sim |
| `mapa` | parâmetro | `core/estrutura/tokens.py` (`tokens`) | ME-03 | sim |
| `desempate_por_prefixo` | parâmetro | `core/estrutura/replay.py` (`melhor_lance_legal`) | ME-03 | sim |
| `scripts/medidas/gravar_paridade.py` | script | — | ME-03 | sim |
| `tests/dados/estrutura/paridade.jsonl` | dado | — | ME-03 | sim |
| `tests/dados/estrutura/formas.json` | dado | — | ME-03b | sim |
| `scripts/medidas/medir_tokens.py` | script | — | ME-03b | sim |
| `scripts/medidas/controle_do_corretor.py` | script | — | ME-00b | sim |
| `core/estrutura/modelo.py` | módulo | — | ME-04a | sim |
| `PartidaDoLivro` | classe | `core/estrutura/modelo.py` | ME-04a | sim |
| `Lance` | classe | `core/estrutura/modelo.py` | ME-04a | sim |
| `Variante` | classe | `core/estrutura/modelo.py` | ME-04a | sim |
| `CampoDoCabecalho` | classe | `core/estrutura/modelo.py` | ME-04a | sim |
| `CODIGOS` | constante | `core/estrutura/modelo.py` | ME-04a | sim |
| `SuspeitaDeEstrutura` | classe | `core/estrutura/modelo.py` | ME-04a | sim |
| `posicao_de_partida` | função | `core/estrutura/replay.py` | ME-04a | sim |
| `scripts/medidas/relatorio_de_estrutura.py` | script | — | ME-04a | sim |
| `scripts/medidas/contar_resgate.py` | script | — | ME-05b | sim |
| `juncoes` | campo | `core/pagina.py` (`Paragrafo`) | ME-04b | sim |
| `junctions` | chave | `core/editorial_adapters.py` | ME-04b | sim |
| `id_do_bloco` | função | `core/editorial_adapters.py` | ME-04b | sim |
| `DERIVADOS_DO_METADATA` | constante | `core/editorial_model.py` | ME-04b | sim |
| `juncoes` | campo | `core/estrutura/itens.py` (`ItemDeTexto`) | ME-04b | sim |
| `contexto_local` | função | `core/estrutura/itens.py` | ME-04b | sim |
| `relocalizar` | função | `core/estrutura/itens.py` | ME-04b | sim |
| `pagina_do_trecho` | função | `core/estrutura/itens.py` | ME-04b | sim |
| `intervalo_cortado` | parâmetro | `core/estrutura/arvore.py` (`arvore_do_livro`) | ME-04b | sim |
| `tests/test_estrutura_ancora.py` | teste | — | ME-04b | sim |
| `core/estrutura/motor.py` | módulo | — | ME-04c | sim |
| `estruturar` | função | `core/estrutura/motor.py` | ME-04c | sim |
| `core/estrutura/da_pagina.py` | módulo | — | ME-04c | sim |
| `MarcaDeEstrutura` | classe | `core/estrutura/modelo.py` | ME-04c | sim |
| `EstruturaDoLivro` | classe | `core/estrutura/modelo.py` | ME-04c | sim |
| `VERSAO_DA_ESTRUTURA` | constante | `core/estrutura/modelo.py` | ME-04c | sim |
| `estrutura_do_documento` | função | `core/editorial_adapters.py` | ME-04c | sim |
| `chess_role` | chave | `core/editorial_adapters.py` | ME-04c | sim |
| `motor_de_estrutura` | chave | `config/settings.py` | ME-04c | sim |
| `DERIVADOS_DO_ESTILO` | constante | `core/editorial_model.py` | ME-04c | sim |
| `gravar_estrutura` | função | `core/editorial_adapters.py` | ME-04c | sim |
| `projecao_da_marca` | função | `core/editorial_adapters.py` | ME-04c | sim |
| `itens_e_chaves` | função | `core/estrutura/da_pagina.py` | ME-04c | sim |
| `itens_dos_blocos` | função | `core/estrutura/da_pagina.py` | ME-04c | sim |
| `MODOS` | constante | `core/estrutura/motor.py` | ME-04c | sim |
| `marca_do_item` | função | `core/estrutura/motor.py` | ME-04c | sim |
| `modo_do_motor` | função | `config/settings.py` | ME-04c | sim |
| `motor_de_estrutura` | campo | `core/editorial_pipeline.py` (`ProcessOptions`) | ME-04c | sim |
| `--motor-de-estrutura` | opção | `scripts/processar_editorial.py` | ME-04c | sim |
| `cancelar` | parâmetro | `core/estrutura/arvore.py` (`arvore_do_livro`) | ME-04c | sim |
| `tests/test_estrutura_modo.py` | teste | — | ME-04c | sim |
| `LeituraCandidata` | classe | `core/pagina.py` | ME-05a | sim |
| `ORIGENS_DO_LADO` | constante | `core/pagina.py` | ME-05a | sim |
| `leitura_candidata` | campo | `core/pagina.py` (`Figura`) | ME-05a | sim |
| `CLASSES_DA_CANDIDATA` | constante | `core/pagina.py` | ME-05a | sim |
| `CLASSE_DESCONHECIDA` | constante | `core/pagina.py` | ME-05a | sim |
| `alternativas` | campo | `core/diagrama_modelo.py` (`Leitura`) | ME-05a | sim |
| `candidata` | função | `core/diagrama.py` | ME-05a | sim |
| `candidatas` | parâmetro | `core/diagrama.py` (`ler`) | ME-05a | sim |
| `leitura_candidata` | parâmetro | `core/livro.py` (`extrair`) | ME-05a | sim |
| `leitura_candidata` | parâmetro | `core/pdf_nativo.py` (`extrair`) | ME-05a | sim |
| `tests/test_estrutura_ligacao.py` | teste | — | ME-05a | sim |
| `core/estrutura/ligacao.py` | módulo | — | ME-05b | sim |
| `LigacaoDeDiagrama` | classe | `core/estrutura/modelo.py` | ME-05b | sim |
| `ligar` | função | `core/estrutura/ligacao.py` | ME-05b | sim |
| `PRECEDENCIA_DO_LADO` | constante | `core/estrutura/ligacao.py` | ME-05b | sim |
| `SINAIS_DO_LADO` | constante | `core/estrutura/ligacao.py` | ME-05b | sim |
| `LANCES_DO_EMPATE` | constante | `core/estrutura/arvore.py` | ME-05b | sim |
| `janelas` | campo | `core/estrutura/arvore.py` (`ReplayDoLivro`) | ME-05b | sim |
| `textos` | campo | `core/estrutura/arvore.py` (`ReplayDoLivro`) | ME-05b | sim |
| `corpo` | campo | `core/pagina.py` (`Paragrafo`) | ME-06 | sim |
| `recuo` | campo | `core/pagina.py` (`Paragrafo`) | ME-06 | sim |
| `fonte` | campo | `core/pagina.py` (`Paragrafo`) | ME-06 | sim |
| `typography` | chave | `core/editorial_adapters.py` | ME-06 | sim |
| `core/estrutura/funcoes.py` | módulo | — | ME-06 | sim |
| `core/estrutura/exercicios.py` | módulo | — | ME-06 | sim |
| `rotulo_impresso` | função | `core/estrutura/exercicios.py` | ME-06 | sim |
| `Exercicio` | classe | `core/estrutura/modelo.py` | ME-06 | sim |
| `core/dados/grafias_de_jogadores.json` | dado | — | ME-06 | sim |
| `core/estrutura/pgn_do_livro.py` | módulo | — | ME-09 | sim |
| `pgn_do_livro` | função | `core/estrutura/pgn_do_livro.py` | ME-09 | sim |
| `OpcoesDoPgn` | classe | `core/estrutura/pgn_do_livro.py` | ME-09 | sim |
| `parada` | campo | `core/estrutura/modelo.py` (`PartidaDoLivro`) | ME-09 | sim |
| `comentario_da_parada` | campo | `core/estrutura/modelo.py` (`PartidaDoLivro`) | ME-09 | sim |
| `texto_do_livro` | função | `core/editor/pgn_io.py` | ME-09 | sim |
| `escrever_livro` | função | `core/editor/pgn_io.py` | ME-09 | sim |
| `tests/test_estrutura_pgn.py` | teste | — | ME-09 | sim |
| `leitura` | campo | `core/editor/modelo.py` (`Origem`) | ME-08a | sim |
| `problemas_do_livro` | função | `core/editor/xadrez.py` | ME-08a | sim |
| `motor_de_estrutura` | campo | `core/editor/abrir_pdf.py` (`Pedido`) | ME-08a | sim |
| `--motor-de-estrutura` | opção | `scripts/pdf_para_editor.py` | ME-08a | sim |
| `estrutura_dispensadas` | chave | `core/editorial_review.py` | ME-08b | sim |
| `--motor` | opção | `scripts/fila_de_suspeitas.py` | ME-08b | sim |
| `arbitro` | parâmetro | `core/diagrama.py` (`ler`) | ME-15 | sim (D-7 (b)) |
| `core/figura_do_tabuleiro.py` | módulo | — | ME-16 | sim (a M-59 fica mesmo com a M-38 recusada) |
| `DecisaoDaFigura` | classe | `core/figura_do_tabuleiro.py` | ME-16 | sim |
| `decidir` | função | `core/figura_do_tabuleiro.py` | ME-16 | sim |
| `scripts/treinar_aumentado.py` | script | — | ME-12 | não |
| `pasta_de_treino_aumentado` | função | `config/paths.py` | ME-12 | não |
| `PYBOXEDITOR_TREINO_AUMENTADO_DIR` | variável | `config/paths.py` | ME-12 | não |
| `densidade_de_trama` | função | `core/trama.py` | ME-14 | sim (conserto) |
| `scripts/medidas/medir_tesseract.py` | script | — | ME-14 | não |
| `--variante` | opção | `scripts/medidas/medir_tesseract.py` | ME-14 | não |
| `candidatas` | campo | `core/pagina.py` (`Paragrafo`) | ME-10 | não |

## 5. Métricas (o que os instrumentos contam)

Definições fixas; mudar uma é mudar de régua e invalida a comparação com rodada anterior.

**O instrumento não usa o motor para se medir.** Os denominadores saem de um tokenizador **do
instrumento** (`scripts/medidas/tokens_da_regua.py`, M-27), congelado pelo SHA-256 do arquivo,
registrado em cada medida, e que `core/` nunca importa. Ele **não depende de "item de notação"**
(que antes do motor não existe): varre todo parágrafo, e cada token cai num **estrato** —
`ancorado` (num trecho aberto por um número de lance, com no máximo 3 palavras entre os lances),
`figurina` (tem glifo de peça), `solto` (casa em prosa) ou `descritiva` (regex própria). As formas
estão na M-27. A **base** não é o leitor de hoje (`notacao.analisar` só cria tabuleiro com `1.` a
partir da posição inicial e não guarda estado entre páginas: dá zero lances lidos na Nunn p237 e na
Aagaard p30, e "corrige" `Qxc4` para `c4` no Yusupov p34, rodada 13): é um **replay estrito do
instrumento** sobre o texto de hoje — os tokens da régua, sem correção nenhuma, com raiz no último
diagrama lido (os dois lados tentados) ou na posição inicial só depois de um delimitador. Base e
motor se medem com ele, na mesma entrada; o `notacao.analisar` fica como medida descritiva.

- **Lances achados** (A) = tokens dos estratos `ancorado` e `figurina` (o `solto` e a `descritiva`
  se reportam à parte, fora de A). Cada um cai em **um** balde: `nao_ancorado` (o motor o deixou fora do replay de propósito, pela M-50:
  casa solta, `/X`, `...X`, colocação de peças), `sem_posicao`, `tentado`, `jogado` (subconjunto de
  `tentado`, dividido em `jogado_lido` e `jogado_por_proposta`), `abandonado` (depois de uma
  dessincronia, M-20 (c)).
- **Rendimento** = jogados **lidos** ÷ (A − `nao_ancorado`): é o que decide a ME-04a (a legalidade
  sozinha sobe por seleção — o motor tira do denominador os trechos difíceis que abandona). A base,
  depois de uma falha, para até o próximo número que casa com uma posição (não segue no mesmo
  tabuleiro jogando pelo lado errado). Os jogados escolhidos num **empate** de candidatas entram no
  **falso jogado** à parte.
- **Falso jogado** = lance jogado na árvore da predição cujo (caminho, SAN) não existe na árvore da
  referência (as 4 páginas) ou da camada (o Dvoretsky); `g1` de `g16`, `Nf3e5`.
- **Cobertura** = tentados ÷ (A − `nao_ancorado`); a fração `nao_ancorado` ÷ A se reporta junto, e os
  **empates** entre posições candidatas (M-20 (b)) se contam à parte. **Legalidade** = jogados **lidos** ÷ tentados (o lance jogado por
  proposta do motor nunca conta como legal). As duas sempre juntas, com os baldes; os jogados
  lidos se separam em "candidata única" e "escolhidos entre posições candidatas" (a escolha pelo
  resultado da M-20 infla a legalidade, e o registro mostra quanto).
- **Controles** (com semente registrada; o embaralhamento entre partidas não discrimina nada — um lance
  de outra partida é legal em 5,3% dos finais e 13,1% do meio-jogo e, depois do abandono, quase nada
  dele chega a `tentado`, rodada 16): **(A) perturbação de OCR** — k% dos tokens com uma troca da
  tabela de confusões da M-21; mede-se a detecção imediata e a detecção em até 2 lances (pela
  dessincronia); um erro de um caractere da tabela **continua legal em ~18%** dos lances (17,5% no
  meio-jogo, 18,1% nos finais): a legalidade deixa passar um em cada cinco; **(B) raiz errada** — o
  mesmo texto jogado a partir do diagrama de outro exercício com o mesmo lado: quantas vezes a regra
  da M-20 (d) aceita a raiz errada.
- **Ligação** = figuras com veredito `confere` ÷ **todas** as figuras de tabuleiro (na base, o
  veredito sai do replay estrito; o `xadrez.segmentos` de hoje só delimita, porque o `Linha.jogar`
  segue em silêncio depois de um lance que não entra e reabre o `1.` de exercício na posição
  inicial — o registro conta quantas figuras tiveram essa raiz indevida); a fração
  com FEN e a fração com lance numerado nos três parágrafos anteriores (pelo tokenizador da
  régua, não pelo `tem_lance`, que não vê `1 ♔d1` sem ponto) se reportam junto. `confere` se calcula sobre
  o FEN **lido**, antes de qualquer sugestão. A mesma função do instrumento julga base e motor;
  `difere` sai com o número de casas. No gabarito, também a precisão da âncora (§4.6c (g)), só sobre as âncoras não nulas, e o `motivo`
  das nulas à parte.
- **Função** = macro-F1 por função contra o gabarito (M-07), por caminho, com a matriz de
  confusão e o baseline trivial (tudo `principal` em item com lance, tudo `""` no resto);
  parágrafo sem par conta como erro; o par é por sobreposição de texto alinhado (o alinhamento
  do `ocr_ab`), não por hash.
- **Árvore** = **exemplos** do gabarito (M-07) cuja árvore (lances e o ponto de cada variante) é
  igual à do motor, ignorando a ordem entre ramos `coordenados`; nos que diferem, a distância em
  lances.
- **NAG-F1** = F1 por código NAG, **sem** as dobras de `ocr_ab.py:117-125`: os tokens brutos
  (`bruto.split()`) se alinham com o mesmo `alinhar_tokens`, o NAG se casa no token alinhado e nas
  inserções vizinhas (`Rxe4+–` contra `Rxe4 +–`), só conta o que está colado a um lance ou logo
  depois dele (os 40 `!` das referências são quase todos pontuação de prosa), e a canonização é a da
  tabela de `tokens_da_regua.py` (a M-10 só existe na ME-03b). No corpus real
  de 4 páginas é só descritivo; decide no `teste` do real ampliado (M-86; na v2.0 decidia no por
  construção, que ficou descritivo na ME-02a).
- **Posição exata** = diagramas com as 64 casas certas; **FEN exato** = posição exata e lado
  certo (o que `medir_diagramas` compara, `ocr_benchmark.py:310-337`); os dois casados por IoU
  da caixa ≥ 0,5, não por ordem.
- **Recall por classe** = no gabarito de símbolos (M-03), da **rede** sobre os recortes da
  verdade, separado da cadeia.
- **CER/WER** = os de `core/ocr_ab.py`, inalterados.
- **Estratificação por proveniência.** Toda medida de leitura sai também partida em "fonte vista
  no treino: sim / não / desconhecida" (G-1, M-26).

## 6. Requisitos

Colunas: **Fase** (exatamente uma); **Verificação** (o nome do teste `tests/…::test_…` ou do
script, todos **a criar** salvo indicação; [CI] ou [local]);

**Gramática da coluna Verificação** (é o que a M-47 lê): a célula se parte por `;`, e cada segmento
leva `[CI]` ou `[local]` — o `;` só separa **fora de parênteses** —; referência reconhecida é `` `tests/x.py::test_y` ``; `` `::test_y` ``,
resolvido pelo último arquivo completo da mesma célula; `` `tests/x.py` `` sozinho, que exige ao
menos um teste no arquivo; e `` `scripts/x.py --opção` ``; uma crase que começa por `tests/`,
`scripts/` ou `::` e não casa nenhuma dessas formas **é erro** (uma exigência não passa sem ser
vista); citar linha (`tests/x.py:175`) só entre parênteses, como molde; "idem" é proibido. Nenhuma barra vertical nem quebra de linha dentro de célula.
 **Limiar** (`L-nn` ou
**descritiva**); **Humano** (quem julga e com que critério, quando há).

### 6.1 Régua (Onda 0)

| Id | Requisito | Fase | Verificação | Limiar | Humano |
|---|---|---|---|---|---|
| M-01 | A rodada e o A/B passam o que a janela passa: a rodada monta os leitores por `ExtratorDeLivro._leitores()` e `OpcoesDeLeitura.kwargs()` (`editorial_legacy.py:77`, `:185`), com `lex`, `probabilidade` e `camada` por opção (`--com-lexico`, `--camada`), padrão de hoje preservado; o léxico da régua é o **congelado** — `lexico.carregar(caminho_usuario=None)`, isto é, `en.txt.gz` e os nomes empacotados (`lexico.py:245-252`), registrado pelo SHA dos dois arquivos —, nunca o de `lexico_da_sessao` (que só a `ui/` chama, `reconhecimento.py:1283`, `exportacao.py:170`, `:483`, `:500`, e soma a lista do usuário); cada script tocado ganha um `construir_parser()` importável (hoje `ab_ocr_livro.main()` não recebe `argv`, `:94`, e a rodada monta o parser dentro do `main`, `:226`) | ME-00a | `tests/test_rodada_motor.py::test_rodada_passa_o_que_a_janela_passa` (espião que compara os argumentos com os da exportação), `::test_lexico_da_regua_sem_lista_do_usuario`, `::test_construir_parser` [CI] | — | — |
| M-02 | A rodada conta, por página, os **caracteres** de prosa cuja fonte é a cadeia, com o motivo (sem registro compatível, `ler_faixa` ausente, domínio `notation`); e, pela referência alinhada, os caracteres de prosa em linhas que `_dominio_da_linha` chamou `notation` (essas nunca chegam ao Tesseract). Rotear pela função do motor só se propõe se essa contagem passar de 1% da prosa (a função sai do texto já lido: seria circular) | ME-00c | `tests/test_rodada_motor.py::test_fracao_da_cadeia` [CI] | descritiva | — |
| M-05 | NAG-F1 por código, sem dobra, no A/B e na rodada, com o alinhamento dos tokens brutos e o casamento por vizinhança da §5 | ME-00c | `tests/test_rodada_motor.py::test_nag_f1_sem_dobra` (pares `±/⩲`, `+-/+–`, `†/+`), `::test_nag_colado_contra_separado`, `::test_exclamacao_de_prosa_nao_conta` [CI] | — | — |
| M-06 | A rodada lê FEN (`--diagramas render`) e casa por IoU; referência `.json` com `diagrams`, com a caixa em **pontos do PDF** (a da `Figura` está em pixels a 300 dpi; a `_predicao_estruturada` passa a levá-la, hoje a descarta, `rodada.py:83`). No corpus real isso só testa a montagem: são 2 diagramas (T-10), e o metadado errado do `corpus_v2.json` se corrige; o `.json` com os 2 FEN espera a D-1; o FEN exato que decide vem do por construção (M-09, M-60) | ME-00c | `tests/test_rodada_motor.py::test_fen_casado_por_iou_fora_de_ordem` [CI] | — | — |
| M-08 | `scripts/medidas/medir_estrutura.py`, parte sem gabarito: os estratos e os baldes, cobertura, legalidade, os controles (A) e (B) da §5, ligação, por livro e por caminho; a base pelo **replay estrito** da §5 (o `notacao.analisar` só descritivo); o delimitador é o título — o `xadrez.segmentos` ficou de fora na ME-00c, porque ele reabre o `1.` na posição inicial, o defeito que a §5 conta | ME-00c | `tests/test_medir_estrutura.py::test_livro_sintetico_de_tres_paginas` [CI]; a base no registro [local] | L-04, L-05 | — |
| M-25 | A rodada e o A/B gravam as predições (`--gravar-predicoes`) e as versões: Tesseract, SHA do tessdata e se é `fast` ou `best`, `sys.executable`, versão do torch, PyMuPDF, SHA do peso, commit, e `PaginaExtraida.falha` de cada página (versão ausente sai `null`, nunca exceção). **Onde**: a pasta das rodadas sai de `config.paths.pasta_das_rodadas()` (hoje `Path("benchmarks/rodadas")`, relativo ao cwd, `rodada_do_corpus.py:51`), reapontável por `PYBOXEDITOR_RODADAS_DIR`; as predições vão a um `<rodada>.predicoes.jsonl` **fora do git** (é texto de livro), com o SHA-256 dele no JSON versionado, e fora do glob `rodadas/*.json`; o nome do arquivo tem segundos (hoje `%H%M`, `:411-412`, e duas execuções no mesmo minuto se sobrescrevem) e a rodada recusa sobrescrever. Não há cache de pipeline neste caminho (o `OCRCache` só existe em `editorial_pipeline.py:396-466`; `_leitor_memorizado` e `_APROXIMACOES` são do processo): "cache desligado" não é preciso | ME-00a | `tests/test_rodada_motor.py::test_predicoes_e_versoes_gravadas` (com `tmp_path` e leitor falso), `::test_nao_sobrescreve`, `::test_predicoes_fora_do_git` [CI]; duas execuções no `HEAD` iguais [local] | L-02 (vale numa máquina e num interpretador) | — |
| M-78 | `--livro PDF --camada auto --gravar-predicoes` na rodada (o A/B já recebe o PDF como argumento posicional), com `--paginas` para o intervalo: lê um PDF **sem referência** (o Dvoretsky, os PDFs da PD-20) inteiro ou num intervalo, grava as predições e o veredito da camada por página (`pdf_nativo.avaliar_pagina`), para a identidade (L-02) por diff byte a byte onde o corpus real não alcança — as 4 páginas dele são recusadas pela camada ("sem camada de texto", "fonte sintetizada" duas vezes, "texto invisível"), então `--camada auto` não muda nada nele | ME-00a | `tests/test_rodada_motor.py::test_livro_sem_referencia` [CI]; Dvoretsky [local] | L-02 | — |
| M-27 | O tokenizador da régua (§5), congelado por SHA, importado só por `scripts/medidas/`: varre todo parágrafo; **número** `(?<![\d.,/])\d{1,3}` seguido de `.`, de `...`/`…` (com ou sem espaço, com ou sem o ponto antes) ou de nada — sem ponto só vale seguido de token com forma de lance (`1 ♖e1!` da Nunn); **lance** `[KQRBN♔-♞DTLSCAFP]?[a-h]?[1-8]?[-x:×]?[a-h][1-8]` com promoção `=X`/`(X)`/`/X`, ou roque com `O`, `0` ou `o`, e a algébrica longa (`e2-e4`) como um token só; os estratos `ancorado`, `figurina`, `solto`, `descritiva` | ME-00c | `tests/test_medir_estrutura.py::test_core_nao_importa_a_regua` (AST), `::test_ano_nao_e_lance` (`Kasparov 1985.`), `::test_placar_nao_e_lance` (`2.5-1.5`), `::test_numero_das_negras_com_espaco` (`12. ... Bd6`), `::test_algebrica_longa_um_token`, `::test_numero_sem_ponto` (`1 e4 e5 2 Nf3`), `::test_descritiva_fora_de_A` (`P-K4`), `::test_casa_em_prosa_e_solta` (`on f3`) [CI] | — | — |
| M-47 | A spec se confere por teste, **sem `git` e sem subprocesso** (a suíte roda também numa exportação limpa do `HEAD`, que não tem `.git`): lê os dois `.md` do disco; ids únicos por prefixo; o conjunto de `M-nn` da §6 igual à união dos "Requisitos" das fases (cabeçalho de fase `^#{2,3} (ME-\d+[a-z]?)\.`; "nenhum novo" é conjunto vazio), cada um em exatamente uma; todo achado da §3 com "→" ou em §9; todo `L-nn` e `D-n` citado por alguma fase; toda dependência dura (os `ME-nn` fora de parênteses na coluna "Depende de"; "todas" é especial) antes na ordem das linhas, e a ordem das linhas igual à das seções; a gramática da coluna Verificação; e, **pelo estado da fase no registro** — sem linha: os nomes da §4.7 ausentes; `em andamento`: não confere; `fechada`: presentes; `fechada: recusada`, `transferida` e `parada`: não confere, e o registro da fase lista os nomes que ficaram (a coluna "Fica se recusada" da §4.7) —, os nomes pela regra do tipo na §4.7; teste nomeado: `def test_x` no nível do módulo ou num `class Test*` do arquivo; o commit da ME-00a que cria este teste escreve a linha `em andamento` dela no registro; a colisão com os campos das subclasses do AbbyChessCraft numa função de teste própria, que pula com `pytest.skip` quando o outro repositório não está na máquina (caminho por `config.paths`, com variável de ambiente) | ME-00a | `tests/test_spec_motor_de_estrutura.py` [CI] | — | — |
| M-53 | A régua conta, por página, os caracteres de fonte de figurina ou de xadrez que passam **sem tradução** — todo caractere dessas fontes que não esteja no mapa dela nem seja já o sinal certo (dígitos, `+`, os traços, os NAG da tabela da régua, as figurinas — na primeira medida, os 1.337 `–` e os `=`, `±`, `∞` que a `SemFigNormal` do Dvoretsky escreve em Unicode eram falso alarme) (fonte sem mapa abaixo de 16 glifos, `pdf_nativo.py:439`, `:775`; minúscula e maiúscula de fonte "figurine") —, só registro, sem mudar leitura | ME-00c | `tests/test_medir_estrutura.py::test_glifo_sem_traducao_contado` [CI]; os livros da base [local] | descritiva | — |
| M-84 | `VariantesDeLeitura`, um dataclass congelado no campo novo `OpcoesDeLeitura.variantes`, com o **padrão = o comportamento de hoje**, para as variantes da Onda 4 coexistirem no A/B (hoje a configuração do Tesseract está fixa, `ocr_service.py:393`, o gatilho e a região da trama são constantes, `:503`, `:511`, e `_leitores` não passa configuração, `editorial_legacy.py:193`): `tesseract=ConfigTesseract(dpi=None, tessdata="fast", sauvola_na_trama=False, user_words=None)`, `trama: str = "hoje"` (ou `"densidade"`), `negativo_na_pagina: bool = False`, `fusao: str = "palavra"` (ou `"palavra_travada"`), `crivo: bool = False`, `confianca: str = "classe"` (ou `"familia"`), `gramatica: str = "hoje"` (ou `"nucleo"`), `arbitro: str = "hoje"` (ou `"legal"`), `homografia: bool = False`, `peso: str ou None = None` (o caminho do `_candidato`), e o caminho do peso (a ME-12 convive por `NeuralPredictor(model_path=…_candidato)`); `_leitores` repassa o `tesseract`; `livro.extrair` recebe `variantes=`; a `identidade()` entra no JSON da M-25, no `--variante` da medida e na chave do cache (`ProcessOptions.cache_key`, `editorial_pipeline.py:426-453`, hoje não a tem, e `processar_editorial.py:133` liga o cache por padrão: o B receberia o resultado do A), e os scripts de medida forçam `use_cache=False`; o JSON grava `disjuntor_disparou` por variante (se disparou, o par não vale); quando uma variante entra, o padrão muda no commit de fecho dela, e o ramo antigo só sai na ME-18 | ME-00c | `tests/test_rodada_motor.py::test_variantes_padrao_e_hoje`, `::test_identidade_na_chave_do_cache`, `::test_medida_sem_cache`, `::test_disjuntor_invalida_o_par` [CI] | L-02 (o padrão não muda nada) | — |
| M-61 | O corretor de prosa (`_corrigir_prosa_contextual`) em duas partes, medidas na rodada 13 (no corpus real, a busca aproximada faz **0 trocas**; o ganho está nas normalizações sem léxico — traço, pontuação, `¥`, figurina com casa —, e tirar o corretor inteiro dá 49 erros em vez de 47, +2 na Nunn p237): a **parte lexical** (busca aproximada e tabela direta) passa o controle negativo — zero trocas na camada limpa dos PDFs da PD-20, com nome e SHA, só nas páginas que `pdf_nativo.avaliar_pagina` aceita (as cópias do Nunn e do Aagaard no corpus são ClearScan: lá uma troca pode estar certa); pula token com dígito ou figurina; a tabela direta só em token todo em minúsculas, sem `arc`, `payers`, `pointe`, `che`, `chen`, `chis`; `lex` entra só por palavra-chave, com padrão `None` (hoje só a chamada de `livro.py:4266` o tem; as de `:4039` e `:4217`, não) e **desce até `_ler_linha`**, que hoje não o recebe (a chamada de `:4039`, a única com a busca aproximada ligada, está lá); o `fuzzy=` de hoje passa a exigir `lex`: **sem `lex` a busca aproximada fica desligada**; o controle negativo roda por `scripts/medidas/controle_do_corretor.py`, sobre a lista dos PDFs da PD-20 (nome e SHA) escrita no registro; as **normalizações** ficam, provadas pela L-01. **Saída medida na ME-00b:** com as regras acima a busca aproximada ainda fez 15 trocas erradas em 165.038 palavras da camada do Dvoretsky (`guideposts` → `deposits`, `rook-versusknight` → `rook-overnight`) e **saiu**, e com ela o `lex` deixou de descer (só existia para a busca); a tabela direta passou com zero trocas e ficou — ver o registro da ME-00b | ME-00b | `tests/test_corretor_de_prosa.py::test_nao_toca_lance`, `::test_caixa`, `::test_palavra_conhecida_fica`, `::test_sem_busca_aproximada` [CI]; o controle negativo [local] | conserto: zero trocas no controle negativo; L-01 | — |
| M-07 | Gabarito de estrutura, por **exemplo** (do diagrama numerado até o próximo delimitador; anota todas as páginas que ele cobre), em JSON em `benchmarks/estrutura/`: funções por parágrafo (§4.6c); diagramas com caixa, FEN, `tipo` ∈ {`posicao`, `ilustrativo`} (`posicao`: `status()` válido para o lado; `ilustrativo`: basta ter as 64 casas, conta para a posição exata, nunca para o FEN exato — no Dvoretsky um diagrama sai sem os dois reis), `lado` (com `"?"` quando nem a legenda nem o primeiro lance o provam: sai do denominador do FEN exato), orientação e a âncora da §4.6c (g); partidas em PGN com `inicio = {fen, numero, lado, pilha}` (a pilha dos ramos abertos, para a partida que começa no meio de uma variante) e `continua_em`; exercícios; `conferido` | ME-01 | `scripts/validar_gabarito_estrutura.py` sai 0 [CI]; `tests/test_gabarito_estrutura.py::test_validador`, `::test_ilustrativo_valido`, `::test_lado_desconhecido_fora_do_fen_exato`, `::test_exemplo_atravessa_a_pagina` [CI] | — | **usuário** (D-1): confere cada exemplo contra o impresso; só `conferido: true` conta |
| M-74 | **Gabarito do agente** nas páginas da camada do Dvoretsky (texto exato): funções, árvore e ligações de **20 exemplos** sorteados por semente entre capítulos, anotados pelo manual da §4.6c, com `"conferido_por": "agente"`, contados **à parte** do gabarito do usuário (D-1), nunca no lugar dele. **Formato que não depende da D-2**: por parágrafo, só o prefixo de até 30 caracteres, o SHA-256 do texto NFKC e a caixa; o texto se rederiva do PDF local na hora de medir. As 10 trancadas caem em capítulos do `teste` (L-03) | ME-01 | `scripts/validar_gabarito_estrutura.py` sai 0 nelas [CI]; `tests/test_gabarito_estrutura.py::test_sem_texto_de_livro` [CI]; L-08 medido nelas, à parte [local] | — | **agente**, pelo protocolo da M-75 |
| M-75 | **Protocolo do julgamento do agente** (`scripts/medidas/julgamento.py`), para todo julgamento "à vista" da série (M-74, L-11, L-15, M-17, M-22, os 20 FEN da M-09): duas anotações independentes, com κ ≥ 0,8 por função e a concordância exata de árvore registradas, e as divergências vão ao usuário; cegamento ao braço na L-15; na L-11, o agente julga só as discordâncias entre a camada e uma leitura independente (o Tesseract `best`), não 30 mil caracteres a olho; o gabarito da M-74 congelado por SHA **antes da ME-03**, com 10 dos 20 exemplos **trancados** por este mecanismo: uma sessão **anotadora**, distinta da implementadora, anota num worktree e não commita; no repositório fica só `benchmarks/estrutura/trancadas.json` — o SHA de cada anotação e o SHA, com sal, da lista de páginas (o sal fica com o usuário: quem implementa não sabe nem quais são); as anotações ficam em `gabarito_trancado_dir()`, fora do repositório e ofuscadas por HMAC-SHA256 em modo contador (biblioteca padrão), com a chave numa variável que o usuário define só na rodada; `julgamento.py --medir-trancadas` confere o SHA e imprime **só agregados** (macro-F1, κ, árvore exata), nunca a diferença por parágrafo; cada abertura vai a `trancadas_abertas.jsonl` com commit e fase, e a segunda abertura na mesma fase exige `--reabrir "motivo"`; o usuário confere ≥ 4 páginas, e menos de 95% de acordo derruba o gabarito do agente | ME-01 | `tests/test_gabarito_estrutura.py::test_protocolo_de_julgamento` (κ contra duas anotações de brinquedo, com o valor calculado à mão, cegamento e SHA), `::test_trancadas_so_agregados`, `::test_segunda_abertura_exige_motivo` [CI]; o κ e o acordo com o usuário no registro [local] | κ ≥ 0,8; acordo com o usuário ≥ 95% | **agente** (duas anotações) e **usuário** (≥ 4 páginas) |
| M-03 | Gabarito de símbolos **por construção**: páginas de PDF nascido digital cuja fonte de figurina está no mapa, rasterizadas a 300 dpi e degradadas em **cinco níveis fechados**, pela ordem fixa giro → desfoque → ruído → trama → binarização → JPEG (o corpus real são imagens de **1 bit**: Aagaard p30 a 150 dpi, Nunn p237 a 134, Yusupov p34 e p47 a 282 e 276): **N0** limpo; **N1** desfoque σ 0,5, binarização Otsu, JPEG 85; **N2** giro 1°, σ 1, ruído gaussiano σ = 6/255 na página inteira, Otsu com ganho ou perda de tinta de 1 px (dilatar ou erodir, por semente), JPEG 70; **N3** giro 2°, σ 1,5, ruído σ = 10/255, trama AM de 133 lpi a 45° com 15% de contraste **só nas tarjas e nas aberturas**, Otsu com ganho ou perda de tinta, JPEG 50; **N4** "nativo" em dois pontos — reduzir a 150 e a 134 dpi, Otsu, reampliar, JPEG 85. Giro bicúbico em volta do centro, fundo branco, e a mesma afim aplicada às caixas da verdade. **Casamento box ↔ rótulo:** o rótulo de um box é a concatenação canônica dos glifos cujo centro cai nele (pela tabela da M-27); se a concatenação não é classe do modelo, o box vai ao balde `segmentacao`, e o glifo sem box ao balde `sem_box`; o recall por classe é medido dado a segmentação certa | ME-02a | `tests/test_por_construcao.py::test_rotulo_vem_do_mapa`, `::test_niveis_reproduziveis` (PDF sintético em `tmp_path`, com a `SkakNew-Figurine` e a `NotoSansSymbols2` do repositório, só `insert_font` e `insert_text`) [CI]; `scripts/medidas/medir_simbolos.py` [local] | — | — |
| M-04 | Recall e precisão por classe no gabarito de M-03 e no de M-51, com as classes sem amostra listadas como "não medidas"; a matriz de confusão por par da G-11; AUROC e ECE por família de saída canônica | ME-02a | `scripts/medidas/medir_simbolos.py` [local] | descritiva | — |
| M-09 | **Corpus por construção** do Dvoretsky: páginas rasterizadas e degradadas, lidas pelo OCR de produção, comparadas à camada. A verdade de texto sai das linhas da `rawdict`, passadas pelo mapa da fonte (`EQUIVALENTES`) **antes** do NFKC e da expansão de ligadura (a página com glifo fora do mapa sai do conjunto, contada), levadas a pixels pela afim da degradação. Três medidas, separadas: **(a) reconhecimento** — um gancho em `ler_pagina`, do tipo do `podar`, devolve as `Linha` (topo, esquerda, altura, coluna, texto) **antes** das passadas, e o casamento com as linhas da verdade é húngaro por IoU ≥ 0,5, aceitando 1:n quando a união passa de 0,5; verdade sem par vai ao balde `sem_linha`, predição sem par ao `linha_espuria`, os dois fora do CER; **(b) ordem de leitura** — τ de Kendall entre as linhas casadas; **(c) fim a fim** — a predição pós-passadas contra a verdade passada pelas **mesmas** passadas, dito no registro (o `Paragrafo` não tem caixa, `core/pagina.py:40`, e `medir_por_dominio` alinha a página inteira, `ocr_ab.py:208`: sem isso, um bloco fora de ordem e um hífen custariam como erro de leitura). NAG, FEN (o da `_grade`, `pdf_nativo.py:1060-1134`) e lado à parte. Verdade **só do que a fonte prova**, nunca de função. Complementa o real (invariante 12) | ME-02a | `tests/test_por_construcao.py::test_funcao_da_camada_recusada`, `::test_casamento_hungaro`, `::test_glifo_fora_do_mapa_sai` [CI]; `scripts/medidas/medir_por_construcao.py` [local] | L-09, L-10, L-11 | **agente**: os 20 FEN à vista e as discordâncias da L-11, pelo protocolo da M-75 |
| M-51 | **Gabarito de símbolos renderizado**, para as classes que a camada não tem (no Dvoretsky inteiro: `±` 3, `⩲` 3, `⩱` 4, `∓` 2, `∞` 2, `⇄` 2, `□` 22; `⯹ ⌓ △ ▼` zero): os símbolos de avaliação renderizados em contexto (`12.♘f3 ⩲`, `Rxe4+–`) nos níveis de M-03, n ≥ 50 por classe e por fonte para descrever e, para recusar no portão, o n da L-07 — as classes raras que não chegam a ele (`± ⩲ ⩱ ∓ □`, 3 `±` no Dvoretsky inteiro) ficam **fora do portão e do treino da ME-12** (risco aceito 5) —, **só com fonte provada fora do treino por medida**, porque a proveniência não prova (a `SimbolosDeXadrez.ttf`, proibida, é feita da `NotoSansSymbols2` e da `SkakNew-Figurine`, `gerar_fonte_de_simbolos.py:37`, `:50`; a Cambria e a Segoe UI estão na `FACES` de `importar_letras.py:85-88`, a semente do treino; 58% da base tem nome UUID sem origem): cada fonte candidata, renderizada a 32×32 por classe, se compara com a base inteira (pHash com Hamming ≤ 4, ou cosseno da penúltima camada com limiar calibrado na Times, que se sabe vista), e cada par (fonte, classe) sai `vista`, `nao_vista` ou `desconhecida`; só `nao_vista` entra. Validade: L-13. Uso (invariante 12): **só recusa** (M-34) **e descreve** (M-04); nunca promove nem conta para o L-03 | ME-02b | `tests/test_por_construcao.py::test_fonte_vista_por_medida` (calibração na Times) [CI]; `scripts/medidas/medir_simbolos.py --renderizado` [local] | L-13 | — |
| M-60 | **Diagramas por construção**, **estratificados por número de peças** (≤ 8, 9–16, 17–24, 25–32) com cota de ≥ 50 de cada classe de peça × cor da casa por estrato (os 1.273 FEN do Dvoretsky têm mediana de 7 peças, 1.123 sem dama, 121 com 13 ou mais: não representam um livro de meio-jogo); os estratos de 17 a 32 se preenchem com posições tiradas do replay das partidas do Kasparov (EPUB) nos meios-lances 20 a 60, ou do PGN da D-6, com a verdade no próprio replay e nenhuma imagem de livro; redesenhadas nas fontes de diagrama de `core/dados/fontes_de_diagrama.json` — só as rastreadas pelo git, pelo SHA, provadas fora do treino como na M-51; nunca as soltas de `fonts/` que o usuário tem fora do git (`AlphaDia.otf`, `SkakNew-DiagramT.otf`) —, com hachura, giro e os níveis da M-03; o FEN exato se publica **por estrato**, e o L-14 e o τ da M-70 se decidem no estrato do livro-alvo | ME-02b | `tests/test_por_construcao.py::test_diagrama_redesenhado_tem_o_fen`, `::test_cota_por_estrato` [CI]; `scripts/medidas/medir_por_construcao.py --diagramas` [local] | L-20 | — |
| M-69 | O corpus por construção cabe no tempo: um **depósito de predições** chaveado por (SHA da imagem degradada, versões da M-25, hash dos arquivos da leitura), reaproveitado como "antes" entre as fases (distinto do cache do pipeline, que segue desligado na identidade); as imagens regeneradas pela semente, com o SHA no manifesto, e a medida para se o SHA diverge; execução em paralelo opcional, com L-02 contra a serial; uma fumaça de 15 páginas antes da rodada cheia; o tempo de parede por braço no registro (150 páginas × 5 níveis × 4,9–7,9 s por página dão 61–99 min por braço); a M-60 por amostra estratificada (n = 200 por fonte, nível e estrato de peças); as imagens determinísticas da §4.6b; o depósito em `deposito_de_predicoes()` | ME-02a | `tests/test_por_construcao.py::test_deposito_reaproveita`, `::test_sha_divergente_para` [CI] | L-02 (paralelo × serial) | — |
| M-26 | Proveniência: o `Coletor` ganha o campo nomeado `origem_sha256: str ou None = None` (hoje só `origem=os.path.basename(...)`, `ui/exportacao.py:166`, `:464`, `ui/treino.py:138`, que vai ao `indice.csv`, `coleta.py:378`, mas não ao nome do arquivo, `:446`, e o `promover`, `:586-650`, não lê o índice: o livro se perde na promoção — nenhum dos 644.965 recortes tem origem); o SHA vai no nome do arquivo e o `promover` o preserva; o coletor recusa as páginas dos PDFs dos dois corpora e das réguas externas (as do Seirawan e a `Box/XADREZ_BÁSICO…pg003`) pelo SHA-256 (invariantes 12 e 13); o manifesto dos livros por construção é versionado em `benchmarks/`. O AbbyChessCraft não importa `core.coleta`, só `LearningService(data_dir=…)`: a assinatura dele fica | ME-02a | `tests/test_por_construcao.py::test_coletor_recusa_corpus` (manifesto falso com o SHA de um PDF sintético), `::test_promover_preserva_a_origem` [CI] | — | — |
| M-86 | **Real ampliado** (a régua do ganho desde a v2.1, L-03): páginas digitalizadas dos livros do usuário, fora do treino, para o L-03 decidir no real. **Livros:** os PDFs digitalizados de `pasta_dos_livros()` (`config/paths.py`, `PYBOXEDITOR_LIVROS_DIR`; padrão, a pasta `PDF/` do projeto), nenhum nascido digital (o Dvoretsky fica no por construção). **Um livro é uma obra**, não um arquivo: o manifesto lista o SHA-256 de todos os arquivos dela (o "mapeamento corrigido", os `_teste-1`, os `Convertidos/`); **o arquivo que reúne vários livros conta cada volume como uma obra** (v2.4: o volume tem ISBN e ano próprios), com o miolo dele e os mesmos SHA — do `Yusupov_Artur_Complete.pdf` entram os volumes 2 a 6 (p270–1720), e ficam fora o 1 e os três *Chess Evolution* (p1721–2612), que o treino viu; de cada obra, o nome, os SHA, o **idioma**, a **família tipográfica** (os livros da Quality Chess são uma), a página de símbolos ("Key to symbols", quando há) e o **miolo** (o intervalo das páginas de texto, escrito antes do sorteio). ≥ 4 livros de ≥ 2 famílias; fora, pela obra, as 4 páginas do corpus real (L-01) e as da régua externa da M-30. **Elegibilidade:** L-23 (a), com ≥ 10 páginas por livro examinadas antes do sorteio; o livro com alguma acima do limiar é **parcialmente visto** — estrato à parte, só descritivo, fora dos ≥ 4 —; a página sem texto corrido (só diagrama, em branco, o fim de capítulo com duas linhas) sai, contada — menos de 12 linhas cuja tinta soma 5 alturas de linha (v2.4: a sombra da borda conta como linha, e a conta de 15 linhas deixava passar a página quase vazia); e o livro de 1 bit com a letra menor que a menor da validação da L-22 (a altura mediana do `e`, em pixels da imagem do PDF: 9) fica fora até ela o cobrir (v2.3). **Sorteio e divisão:** o mesmo número de páginas por família tipográfica (repartido entre os livros dela), dentro do miolo; o `dev` por semente pública; o `teste` e os lotes pelo HMAC-SHA256 do sal sobre (obra, página), fora do `dev` e a ≥ 20 páginas de toda página dele. **As reservas** (v2.4): cada família sorteia de saída as 5 páginas de cada lado, em rodízio pelas obras dela, e usa as 3 primeiras; a distância conta também as do `dev` em reserva — sorteado depois, um lote do `dev` diria onde o `teste` não está. O livro parcialmente visto dá 2 páginas ao `dev`, reportadas à parte, e nenhuma ao `teste`. A divisão por página dentro do livro é **exceção escrita à invariante 13** (§8): o `dev` ajusta regra, não peso; o escopo são estes livros (L-03 item 6); e nenhuma lista, léxico ou regra se tira do texto do `dev`. O sal e a chave ficam com quem não implementa, no molde da ME-01 (`PYBOXEDITOR_CHAVE_TRANCADA`): com o usuário, se ele quiser; senão, a primeira sessão anotadora os gera em `gabarito_trancado_dir()`, e a cegueira de quem implementa é de procedimento (§8b, risco 2). **Tamanho:** L-23 (b) — começa com 6 páginas por família, metade em cada lado, e cresce em lotes de 2 por família, ou com um livro elegível a mais, até 10. **O manifesto**, versionado em `benchmarks/real_ampliado/`, tem esquema próprio, `pyboxeditor.real-ampliado/v1`: as obras, o `dev` (as páginas e o SHA-256 de cada referência), o `teste` só pela contagem e pelo HMAC da lista, e o contador `consultas_ao_teste` da série inteira (o do `benchmarks/por_construcao/conjunto.json` fica congelado em 0). **As referências** (texto de livro) ficam em `pasta_do_real_ampliado()` (`config/paths.py`, `PYBOXEDITOR_REAL_AMPLIADO_DIR`; padrão, `data_dir()/real_ampliado`), fora do git, e as do `teste` cifradas pelo `--trancar`; a imagem não se guarda, rederiva-se do PDF; a suíte reaponta as duas pastas (`tests/conftest.py`). **A leitura medida** é a de produção sobre a página do PDF, pela rodada com `--com-lexico`, `--camada nunca` e 300 dpi (`livro.extrair`, como a janela lê): o `--rodada dev` (e o `--teste`, selado) monta numa pasta temporária de `pasta_do_real_ampliado()` um manifesto derivado, no esquema `pyboxeditor.ocr-corpus/v1` — `page_index_base: 0`, um documento por livro com `split: holdout` e a divisão em `metadata.divisao`, o `source` achado pelo SHA em `pasta_dos_livros()`, a referência em claro —, e o PDF cujo SHA não confere conta como "PDF ausente", nunca como outra edição. **A notação** são os tokens de `tokens_da_regua.py` (M-27) marcados na referência e congelados pelo SHA dela; o classificador do `ocr_ab` fica só no corpus de 4 páginas. **Fora do treino daqui em diante:** antes do sorteio, toda obra do manifesto (todos os SHA) entra inteira em `benchmarks/proveniencia_recusada.json` — o `Coletor` a recusa, e o `promover` passa a recusar o recorte cuja origem no nome (`_o` e o SHA) é de livro recusado; a recusa por página, que entregaria o `teste`, fica para depois do selo aberto (ME-18) | ME-02c | `tests/test_real_ampliado.py::test_sorteio_reproduzivel`, `::test_teste_pelo_hmac_a_20_paginas_do_dev`, `::test_manifesto_derivado_da_rodada`, `::test_pdf_de_outro_sha_e_ausente`, `::test_sem_texto_de_livro_no_repositorio`, `::test_toda_a_obra_recusada`, `::test_promover_recusa_o_livro_de_regua`, `::test_pasta_reapontada_pela_suite`, `::test_teste_grava_so_o_bit`, `::test_setima_consulta_recusada` [CI]; `scripts/medidas/real_ampliado.py --sortear` [local] | L-23 | — |
| M-87 | **Transcrição pelo agente** (o protocolo da M-75 para texto, pelo manual da §4.6d): cada página transcrita por **duas sessões independentes** de agente, cegas à saída de todo OCR (de qualquer braço), à camada de texto do PDF e uma à outra, sobre a imagem ampliada a **≥ 4× o pixel da página original** (até 600 dpi; a sessão sem contexto e a releitura, 8× até 1.200 — v2.2), que `scripts/medidas/real_ampliado.py --faixas` recorta em faixas e ladrilhos fixos, com sobreposição, sem a segmentação do OCR, e grava em `pasta_do_real_ampliado()`; **uma das duas lê sem contexto** — ladrilhos de no máximo ¼ de linha, embaralhados, que o script recompõe pela posição —, a outra lê as faixas, e as duas releem a 6–8× cada figurina e cada sinal. A discordância entre as duas se conta por caractere (o acordo bruto se registra) e **se adjudica** por uma terceira sessão, que vê só o ladrilho e as leituras em disputa, em ordem sorteada e sem a autoria (`--disputas`); o trecho em que as duas concordam e um **leitor independente** discorda — a camada de texto do PDF (ClearScan ou ABBYY), quando há; nunca o OCR do PyBoxEditor, de produção ou variante, nem o Tesseract que ele usa — vai também à adjudicação. Toda sessão é nova, a do `dev` também, e nunca a que implementa; as do `teste` são **anotadoras** (M-75): recebem as páginas do script pelo sal e gravam as referências cifradas (`--trancar`), sem que a sessão que implementa saiba quais são. **Validação antes de usar** (L-22): um piloto de 2 páginas, com o custo por página (tempo e sessões) no registro, e depois as páginas de verdade conhecida, os pares de confusão e o viés entre os braços. O mesmo protocolo transcreve, fora do real ampliado, as 5 aberturas de lição do *Chess Evolution 1* do estrato "trama" da M-62. Se o usuário conferir páginas (≥ 4, quando puder), a conferência dele entra na L-22 como mais uma verdade conhecida; a validade não depende dela | ME-02c | `tests/test_real_ampliado.py::test_acordo_por_caractere`, `::test_ladrilhos_sem_contexto_recompostos`, `::test_faixas_sem_segmentacao_do_ocr`, `::test_adjudicacao_cega_a_autoria`, `::test_leitor_independente_nao_e_o_ocr` (os três últimos por espião: o `monkeypatch` falha se `livro.extrair` ou o `OCRService` forem chamados), `::test_juncao_colada_pela_leitura_de_a`, `::test_ampliacao_ate_600_e_1200_dpi`, `::test_auditoria_cega_com_canarios`, `::test_portao_dos_canarios` (v2.2) [CI]; `scripts/medidas/real_ampliado.py --validar` [local] | L-22 | **agente** (duas transcrições, a releitura dos glifos e a adjudicação); **usuário** (≥ 4 páginas, se puder; o sal e a chave, se quiser) |

### 6.2 Núcleo do motor (Onda 1)

| Id | Requisito | Fase | Verificação | Limiar | Humano |
|---|---|---|---|---|---|
| M-46 | A função única, primeiro tempo (§4.2): as primitivas de texto vão ao núcleo e o editor e `core/notacao.py` as chamam, com os nomes de hoje reexportados; `segmentos`, `posicao_apos`, `validar` e `sugerir` ficam no editor sobre elas; `melhor_lance_legal` com `desempate_por_prefixo` obrigatório (`False` no `notacao`, `True` no editor); o comportamento fixado pela tabela de paridade da §4.2 **antes** | ME-03 | `tests/test_estrutura_paridade.py` (a `paridade.jsonl`, gravada por `scripts/medidas/gravar_paridade.py`), `::test_identidade_dos_reexportados`, `::test_desempate_por_prefixo_obrigatorio` [CI]; a tabela do Kasparov [local] | L-02 | — |
| M-29 | O núcleo é puro e não arrasta o OCR para o editor (DEC-07): import só da lista permitida da §4.1; as constantes de figurina (`FIGURINAS`, `notacao.py:49-52`; `GLIFOS_DE_XADREZ`, `:355`) passam para `core/estrutura/tokens` e o `notacao` as reexporta (o inverso fecharia o ciclo notacao ↔ estrutura); os tipos dos campos novos de `Paragrafo` e `Figura` só sob `TYPE_CHECKING` | ME-03 | `tests/test_estrutura_pura.py::test_lista_permitida` (AST, lê do disco), `::test_editor_sem_ocr` (subprocesso: `import core.estrutura, core.editor.xadrez` sem `numpy`, `cv2`, `fitz`, `PIL`, `core.notacao` nem `core.box_model` em `sys.modules`, o molde de test_editor_diagrama.py, linha 311), `::test_sem_ciclo_novo` (importa `core.notacao` primeiro, num subprocesso limpo, e no sentido inverso), `::test_init_nao_carrega_o_motor`, `::test_sem_chamada_a_sem_glifo` (o `core.nags` carrega `fitz` de forma tardia em `sem_glifo`, `nags.py:359`) [CI] | — | — |
| M-63 | O wheel leva o núcleo: `"core.estrutura"` no `packages` do `pyproject.toml` (`:13-16`, que lista um a um), e `scripts/verificar_empacotamento.py` confere que **todo** `core/**/__init__.py` está no wheel (hoje só confere recursos, `:21-35`) | ME-03 | `scripts/verificar_empacotamento.py --wheel` [CI] | — | — |
| M-10 | Forma canônica de símbolo de avaliação (a de `xadrez._codigo_do_simbolo`, movida e estendida): toda grafia conhecida leva a um código de `nags.POR_CODIGO`; o texto exibido não muda. Colado ao lance, casa-se pela **forma mais longa a partir da direita**: `+-+`, `+−+`, `+–+` são xeque mais `$19` (hoje `35.Qe1+-+` já sai certo e tem de continuar); `+` seguido de `-`, `–` ou `−` sem outro `+` depois é `$18` (`Rxe4+-` não é xeque); `oo` só vale `$13` como token isolado colado a um lance (o `oo` de "good" não); `=/∞`, `∞/=`, `†`, `‡` reconhecidos (o `=/=` não é sinal padrão); **uma tabela única** em `tokens.py` leva cada glifo a NAG **ou** a marca de lado, decidida pela posição — colado a um lance, NAG; colado ao tabuleiro, marca de lado (`△`/`▼` são "brancas/negras jogam" no código de hoje, `lado_a_jogar.py:58`, `nags.py:108`, e "com a ideia" só colados a lance) —, e um teste confere que toda saída da M-54 e todo símbolo da gramática da M-35 têm destino; resultado com `-`, `–`, `—` (`1–0`, `½–½`). A **lista fechada** de grafias mora em `core/estrutura/tokens.py` (vai no wheel; o `formas.json` é só fixture de teste), com as ASCII que o Tesseract e o EasyOCR escrevem (`+/=`, `=/+`, `+/-`, `-/+`, `oo`, `−`, `⇆`, `∆`, `⊙`, `ʘ`); `N` depois de um SAN completo e sem casa a seguir é `$146`, `Δ` é `$140`; `†`/`‡` se decidem **pelo replay** em cada ocorrência (xeque ou mate conforme o replay dá; nota de rodapé no resto), e o livro dá só o valor esperado. **NAG de lado** (`⨀` `$22/$23`, `⟳` `$32/$33`, `→` `$40/$41`, `↑` `$36/$37`, `⯹` `$44/$45` — a compensação, o mais comum em gambito —, `⇄` `$132/$133`, `⨁` `$138/$139`, `○`; `nags.py:158`, `:253`, `:258`): o código sai do replay — `⨀` ao lado a jogar depois do lance, `⇄ ↑ → ○` ao lado que jogou —, e sem replay (`descritiva`, `sem_posicao`, prosa) o símbolo fica no comentário e não vira NAG. **`?`/`!` de pergunta**: colado ao último lance de uma frase interrogativa do idioma da prosa ("What about 23.Rxf7?", "what, why, can, is, que, e se, por que, wie, warum"…) é `nag_ambiguo`: o texto fica, o PGN não recebe NAG. A canonização fica **no token** e **não toca** o `EQUIVALENTES` do `pdf_nativo` (`:244`, de um glifo para um caractere: `+/=` não cabe, e mexer nele mudaria a camada; glifo novo de camada vai à ME-00e ou à ME-06) | ME-03b | `tests/test_estrutura_tokens.py::test_grafia_para_nag` sobre a **saída de `tokens()`**, cada grafia colada e separada, `::test_nag_de_lado_pelo_replay`, `::test_pergunta_nao_e_erro`, `::test_xeque_e_negras_ganham`, `::test_novidade_colada`, `::test_cruz_pelo_replay`, `::test_resultado_com_travessao` [CI] | — | — |
| M-11 | As ligaduras do modelo se expandem **no token** (o texto lido não muda): as de figurina (`♗x` 282 amostras no treino, `.♗` 116, `♕f` 68, …), as de casa (`a2`…`h6`), de captura (`xf3`, `dx`, `cx`), de começo de palavra (`Kh`, `Th`, `Bl`, `Wh`) e de sinal (`+-`, `-+`, `!!`, `?!`, `oo`), um `Simbolo` por caractere antes do `FIGURINAS` por box (`notacao.py:214`; hoje um box `♗x` faz `analisar` perder o `Bxc6`); o inverso: num livro `figurina`, a letra latina antes da casa (`B` lido no lugar de `♗`) entra como `peca_bruta` pelo mapa inglês, vira a suspeita `letra_em_livro_de_figurina`, não vota e nunca vira lance de peão. Muda o PGN e o "Validar notação" da janela principal (`pgn.py:228`, `ui/reconhecimento.py:1703`), não o texto | ME-03b | `tests/test_estrutura_tokens.py::test_ligaduras_do_modelo`, `::test_letra_latina_em_livro_de_figurinas`, `tests/test_notacao.py::test_analisar_com_box_de_ligadura` [CI] | L-02 (texto) | — |
| M-12 | O tokenizador guarda como `peca_bruta` **um caractere só**, maiúsculo ou figurina, **colado à casa**, e nunca descarta letra desconhecida (hoje `Cf3` → `f3`); letra seguida de figurina é **prefixo de cor** de colocação de peças, pela tabela por idioma (en `W`/`B`; es e fr `B`/`N`; pt `B`/`P`; de `W`/`S`; nl `W`/`Z`), e o item que começa com `White:`, `Brancas:`, `Blancas:`, `Weiß:`, `Wit:` seguido de lista com vírgulas é colocação; `x`, `:` e `×` são captura; a **algébrica longa** com `-`, `–`, `—` e espaços (`e2-e4`, `1. e2 – e4`, `Ng1-f3`, `e5xd6`) é um token só, e a casa de origem confere o lance no replay; sem letra de peça, ela exige **geometria de peão** (`a1-h8 diagonal` não é lance); o número das negras em todas as formas (`n...`, `n…`, `n. ...`, `n. …`, `n ...`, `. . .`, `n..`) e o número **não seguido de dígito** (`(?!\d)`: `2.5-1.5` não abre lance); fronteira `(?![0-9a-z])` depois do lance (hoje `g16` vira `g1`); o **`lance_quebrado`** (um caractere da tabela de confusões da M-21, figurina e espaço antes da casa — 17.229 `♘ g8` no Kasparov —, `n .x`) entra só como candidato da M-21, nunca como jogado; o token `diagrama` para `(D)`; o **idioma da notação** por livro, primeiro por **inventário de letras**, sem replay, por **inclusão de conjuntos** — o idioma cujas letras contêm todas as observadas (`{D,T,R,B}` dá pt; `Q`/`N` → en; `A` → es/it; `F` → fr; `S` com `L` → de; `P` com `L` → nl) —, contando só lances com letra; com menos de 20 lances com letra e ≥ 80% com figurina o livro é `figurina`, sem suspeita; o resíduo (`{R, B}`) fica `idioma_indeciso` com o `MAPA_EN` na ME-03b, e o desempate pela legalidade é da M-20 (i), na ME-04a; num item em que o mapa do livro falha 3 vezes ou mais e outro mapa joga tudo, `idioma_local` (citação em outra notação); a **descritiva** (`P4R`, `C3BR`, `RxP`, `P-K4`, `N-KB3`, `T1BD`, colunas `TR CD BR`) se detecta **antes** do inventário, por um detector próprio, e fica fora dele; promoção `=X`/`X`/`(X)`/`/X` com as letras do idioma; `0-0`/`O-O`, `e.p.` | ME-03b | `tests/test_estrutura_tokens.py::test_letra_desconhecida_nao_vira_peao`, `::test_R_rei_ou_torre_por_voto`, `::test_livro_de_figurinas_nao_e_indeciso`, `::test_inventario_sem_replay`, `::test_citacao_em_outra_notacao`, `::test_colocacao_por_idioma`, `::test_captura_dois_pontos`, `::test_algebrica_longa`, `::test_formas_do_numero_das_negras`, `::test_numero_sem_ponto`, `::test_placar_e_decimal_nao_sao_numero`, `::test_promocao_quatro_formas`, `::test_fronteira_do_lance`, `::test_lance_quebrado_so_candidato`, `::test_D_e_diagrama`, `::test_descritiva`, `::test_voto_da_predicao_igual_ao_da_referencia` [CI]; o Xadrez Básico, os três algébricos e o Kasparov [local] | L-12 | **usuário**: anota os tokens descritivos de uma página do Xadrez Básico |
| M-13 | Função `principal`/`variante`/`comentario` por parênteses e número que retrocede, nos três caminhos. `(D)` é o token `diagrama` (M-12; liga a figura ao meio-lance anterior), nunca variante vazia; **rótulo de ramo** é `[A-Z]?\d*[a-z]?\d*\)` com **ao menos uma letra ou dígito** antes do `)` (`a)`, `A1)`, `W3a)`), **e não** uma casa (`[a-h][1-8]\)` — `e4)`, `c5)` — é o fim de uma variante), no começo do item ou depois de `;`, e abre irmãos no número que vem a seguir — nunca `fecha` (um `)` sozinho no começo do parágrafo, o fecho de variante que caiu na linha seguinte, fecha); `n)` cujo lance seguinte não tem candidata na partida corrente é `numero_de_exercicio`, não ramo ("2)" nas soluções); no bloco `a) / a1) / b)`, o parágrafo sem rótulo cujo número continua o ramo aberto mais fundo o continua, e o primeiro que volta ao ponto do ramo é a principal (retomada), com os ramos rotulados como irmãos; colchetes são sub-variante | ME-04a | `tests/test_estrutura_funcoes.py::test_formas` (sobre `formas.json`), `::test_D_e_diagrama`, `::test_rotulo_de_ramo`, `::test_numero_de_exercicio_nao_e_ramo`, `::test_fecha_na_linha_seguinte`, `::test_continuacao_sem_rotulo` [CI] | — | — |
| M-49 | `posicao_de_partida(fen, numero_seguinte, lado_lido)` é a função única que monta o tabuleiro de um diagrama: lado e número do primeiro número depois do diagrama, **pulando** o lance hipotético e o que está entre parênteses (como a M-23); quando o diagrama `confere`, roque, en passant e número saem do **tabuleiro do replay**, que sabe se o rei já andou; senão, o roque se infere do rei e da torre nas casas de origem — só como teto, anulado pelo texto vizinho ("cannot castle", "perdeu o roque", "kann nicht mehr rochieren", "ya no puede enrocar") —, e sai marcado `roque_inferido` no relatório; en passant quando o lance seguinte o exige (o molde de `lado_a_jogar._lance_legal`, `:291-325`). O replay, a ligação e o `[FEN]` do PGN usam a mesma. Devolve `None` — nunca a posição inicial, como `_novo_board` faz hoje em `ValueError` (`xadrez.py:272-280`) — para FEN que não se lê ou com `TOO_MANY_KINGS`, `NO_WHITE_KING`/`NO_BLACK_KING` ou `PAWNS_ON_BACKRANK`; a partida sai `sem_posicao` e a ligação `indeciso` | ME-04a | `tests/test_estrutura_replay.py::test_roque_depois_do_diagrama`, `::test_en_passant_depois_do_diagrama`, `::test_numero_do_livro_no_fen`, `::test_fen_invalido_nao_vira_inicial`, `::test_lado_pula_a_hipotese`, `::test_roque_anulado_pelo_texto` [CI] | — | — |
| M-50 | Só entra no replay o lance **ancorado**: número na sequência (com ou sem ponto — a Nunn escreve `1 ♖e1!`, e o `_LANCE_NUMERADO` de `lado_a_jogar.py:242` exige o ponto —, mas o número sem ponto só no livro em que ele é a forma dominante: "in round 3 e4" não), letra de peça ou `x` **dentro** de uma sequência numerada, roque **só** com número ou dentro de uma sequência ("the score was 0-0" não), ou continuação de uma sequência de ≥ 2 lances. O `...X` entre o lance `n.` e o `n+1.` da mesma linha é `n...X` (alternativa, `(24.Qg4 ...Kf8 25.Qh4)`); só é ameaça depois de "threatening", "ameaçando", "droht" e equivalentes, ou quando o número seguinte não é `n+1`. Ficam fora: a casa solta depois de "the/on/na/casa/square/pawn/peão"; o lance com letra sem número nem sequência numa frase de prosa ("White should play Rd1 here": vai ao comentário); a colocação de peças (M-12); o `/X` (alternativas do lance anterior); número sem lance no mesmo item (`Kasparov 1985.`); o `n. Nome – Nome` (cabeçalho de exercício), mas só se nenhum dos dois lados tem forma de casa (hoje `_RE_CABECALHO` casa `3. Bd3 – Bc2`); as colunas numeradas de uma tabela de teoria | ME-03b | `tests/test_estrutura_replay.py::test_lance_ancorado` sobre as formas reais da Nunn p237 e da Aagaard p30 em `formas.json`, `::test_reticencias_dentro_da_linha`, `::test_roque_solto_nao_ancora`, `::test_cabecalho_nao_casa_lances` [CI] | — | — |
| M-80 | `scripts/medidas/medir_tokens.py`, a régua da ME-03b, antes e depois, sobre as referências das 4 páginas, o Kasparov e o Dvoretsky pela camada: (a) lances jogados pelo replay estrito (não cai em nenhum livro); (b) **falso jogado** — lance jogado que não existe na referência (`g1` de `g16`, `Nf3e5`): zero na referência e não sobe na predição; (c) `lado_trocado`: não sobe; (d) controle negativo — `a1-h8 diagonal`, `h7-g6-f7` não jogam; e a **tokenização**, `tokens(predição)` contra `tokens(referência)` por página (base medida na rodada 15: lances iguais 73/77 na Aagaard p30, 83/86 na Nunn p237, 113/113 e 42/42 no Yusupov), nenhuma página abaixo da base | ME-03b | `tests/test_medir_estrutura.py::test_medir_tokens_sintetico` [CI]; os livros [local] | as quatro regras, com os valores da base escritos no primeiro commit da fase | — |
| M-18 | No modo `marcar`, o texto de toda página e de todo bloco do IR sai idêntico ao do `desligado`; o JSON do IR difere só em `style.chess_role` e `metadata.estrutura` (a `style.junctions` da ME-04b sai em qualquer modo, quando há junção); o diff é **estrutural**: carregar os dois JSON, apagar essas chaves, normalizar `metadata.source_path` (caminho absoluto, muda entre worktree e árvore principal), gravar com `json.dumps(sort_keys=True)` e comparar os bytes; `tempo_s`, `pico_mb` e qualquer medida de execução ficam **proibidos** no IR; o `PIPELINE_VERSION` não muda na ME-04c | ME-04c | `tests/test_estrutura_modo.py::test_marcar_nao_muda_texto`, `::test_diff_estrutural_do_ir`, `::test_ir_sem_medida_de_execucao` [CI]; A/B e Dvoretsky [local] | L-02 | — |
| M-19 | Âncora estável: `juntar_entre_paginas` grava `Paragrafo.juncoes: List[Tuple[int, int, int]]` — `(deslocamento, numero_da_pagina_seguinte, len(texto)_na_hora)`, `default_factory=list`, último campo (o `ParagrafoExportado` do AbbyChessCraft herda dele, `montagem.py:571`) —, com **no máximo uma junção por parágrafo** (a página n+1 de um bloco só fica vazia e o par seguinte sai por `not atual.blocos`, `pdf_nativo.py:2822`); quem lê ignora a junção se o comprimento divergir (cobre quem muda o texto fora do leitor, inclusive no outro repositório); `style.junctions` no IR **só quando não vazia** (como o `italic_spans`, `editorial_adapters.py:319-321`); dentro do leitor ninguém muda o texto depois da junção (a ordem: `ligar_legendas`, `retirar_mobilia`, `retirar_cabecalhos`, `partir_coladas`, `negrito.marcar`, a junção, `lados_pelos_lances`, `livro.py:4641-4653`); fora dele, `_bloco_revisado` (`editorial_legacy.py:575-582`, `copy.copy` compartilha a lista) zera as junções, e uma tupla `DERIVADOS_DO_METADATA` faz o `_fundir_metadata` tirar `metadata.estrutura` quando o valor muda; `estruturar` é determinística e idempotente; o texto `fim + " " + começo` e o `seguinte.blocos[0] is primeiro` não mudam | ME-04b | `tests/test_estrutura_ancora.py::test_juncao`, `::test_uma_juncao_por_paragrafo`, `::test_juncao_ignorada_se_o_texto_mudou`, `::test_bloco_revisado_zera_juncoes`, `::test_idempotente`, `::test_determinismo_entre_processos` (dois subprocessos com `PYTHONHASHSEED` 0 e 1, JSON igual) [CI]; suíte do AbbyChessCraft [local] | — | — |
| M-20 | A árvore pelo replay, através das páginas: (a) lance cujo `(número, lado)` contradiz o tabuleiro não é jogado; (b) dentro de `(`, o primeiro número decide o ponto de ramificação pela regra do número que retrocede ("antes do último lance" só sem número); fora de parêntese, o **lema repetido** — lance que retrocede igual ao filho que já existe — é retomada, não ramo (`12.Nf3! Forte. 12.Nd2? …`: o primeiro `12.Nf3` não vira variante de si mesmo); **empate** entre posições candidatas vai à linha principal, depois ao ancestral mais raso, nunca a uma variante aberta num item anterior; (c) depois de uma falha, a linha fica `abandonada` até um número que case com uma posição conhecida — nunca joga o lance seguinte pelo lado errado; a candidata se busca **só entre os ancestrais do quadro corrente, dentro da mesma `PartidaDoLivro`** (senão a principal abandonada é enxertada numa variante fechada que tem a chave), e quadro abandonado continua abandonado depois do `)`; (d) `1.`/`1...` só abrem partida depois de um delimitador (resultado, título, cabeçalho, diagrama não ligado, número de exercício), e a posição dela se escolhe, nesta ordem, entre o diagrama do exercício de mesmo número (M-17, a partir da ME-06), os diagramas não ligados do capítulo e a posição inicial, pela **primeira linha inteira** (≥ 4 meios-lances) e só se a escolha for única — senão `indeciso` (com 2 meios-lances, 1,0% de acerto falso por candidata errada, rodada 16); (e) o lance igual a um nó que já existe é **referência**, não cria nó, e isso vale antes desta regra ("After 13.Nc4 Black must…", "Instead of 12.Nf3, 12.Nd2 was stronger"); marcadores **condicionais** ("if", "could", "instead of", "se", "em vez de", "si", "wenn", "statt") abrem profundidade +1 sempre; marcadores **temporais** ("after", "após", "depois de", "nach", "tras") só quando o lance ramifica ("After 1.e4 e5 … 9.h3 we reach…" é a partida); a profundidade da hipótese fecha no fim da frase, num adversativo ("but", "mas", "aber", "pero") ou no número que volta ao ponto onde ela abriu, e esse lance volta à profundidade anterior; (f) ressincronia só em `posicao_nova` (M-22; na ME-04a, a `posicao_nova` mínima: diagrama mais o próximo número jogando só nele), preservando a pilha; a `posicao_nova` cujo número não continua a linha **abre partida nova**, com dicionário próprio; (g) só abre ramo o parêntese de item de notação; resultado e `Nome – Nome` só **delimitam em profundidade 0, no começo do item** — dentro de parêntese aberto são `fonte_da_variante` e vão ao comentário do último nó ("(13...Bd6 14.Nf5 Kasparov – Karpov, Moscow 1985, 1-0)"); o resultado no **fim** do item, em profundidade 0, fecha a partida; a pilha zera em delimitador (título, cabeçalho, número de exercício), mas o **título não abre partida nova**, salvo com `1.`; o **título com lance ancorado** ("A) 6...e5", num livro de aberturas) entra no replay como rótulo de ramo mais os lances dele, buscados por (número, lado) no tronco da partida corrente (sem isso, a seção inteira cairia em `lacuna`/`sem_posicao`); parêntese aberto há mais de 3 itens sem lance se fecha por regra, com `partida_parcial`/`parentese_sem_par` (na camada exata do Dvoretsky, um `(` de prosa na p. 733 nunca fecha, e 129 páginas terminam com parêntese aberto); profundidade ≤ 8 (a real é ≤ 3), além disso `parcial`/`profundidade`; os percursos da árvore são iterativos; (h) o item `Tabela` (colunas de teoria tipo ECO/NCO) não entra no replay, nem como `nao_ancorado`; (j) **lances omitidos**: reticências, `…` ou `etc.` entre dois números ("1.e4 e5 … 9.h3", "2.c4 e6 etc. 12.a3"), ou um salto de número para a frente sem elas, são o token `omissao`: a partida fica `parcial`/`lacuna`, sem `lance_ilegal`, e os lances seguintes vão a `sem_posicao` até a próxima `posicao_nova`; (i) o resíduo do inventário de letras da M-12 (`{R, B}`) se desempata aqui, pela legalidade dos primeiros 200 meios-lances com letra, com margem ≥ 2×, e sem margem sai `idioma_indeciso` | ME-04a | `tests/test_estrutura_replay.py::test_formas`, `::test_numero_contradiz_lado`, `::test_ramo_pelo_numero`, `::test_lema_nao_vira_variante`, `::test_volta_a_principal_no_empate`, `::test_abandona_ate_casar`, `::test_um_ponto_so_abre_com_delimitador`, `::test_hipotetico_e_variante`, `::test_fonte_dentro_da_variante_nao_delimita`, `::test_parentese_sem_par`, `::test_profundidade_5000_sem_recursion_error`, `::test_tabela_fora_do_replay`, `::test_desempate_do_idioma_pela_legalidade`, `::test_after_narrativo_e_principal`, `::test_but_fecha_hipotese`, `::test_principal_abandonada_nao_vai_a_variante`, `::test_posicao_nova_abre_partida`, `::test_lacuna_de_lances`, `::test_raiz_pela_linha_inteira`, `::test_titulo_com_lance_no_tronco_najdorf`, `::test_resultado_no_fim_fecha` [CI] | — | — |
| M-21 | Lance que não joga vira `lance_ilegal` com até 3 alternativas legais. A regra de proposta é a de `notacao.py:604-607` (folga ≥ 0,35, posição candidata única, linha `certo`) **mais**: a proposta só passa se até 4 meios-lances seguintes da mesma linha jogam depois dela **e** falham depois da segunda colocada, ou se um deles usa a casa ou a peça proposta (os 2 lances seguintes não separam: a alternativa plausível passa neles em 59,6% de 42.312 casos medidos, rodada 16) — senão fica `lance_ilegal` com as alternativas e a linha é abandonada; em `marcar`/`propor` o replay **não** segue sobre a proposta. O custo ganha uma tabela de confusões de OCR (h↔b, 3↔8, 1↔l/I, 5↔6, e↔c, B↔8, 0↔O, ♗↔♘, ♔↔♕), apagar a letra da peça custa ≥ uma troca, e `ItemDeTexto.sinais` leva, no caminho do OCR, as top-3 `candidatas` por caractere — alternativas **observadas** (invariante 21), preferidas na proposta — pelo campo da M-72, a partir da ME-10 (antes dela, e no editor, a M-21 roda sem candidatas); a confiança não pondera o custo (F1.7 recusou: a mediana do erro é 1,00). **Custo**: a lista de SAN se monta **só no token que falha**, filtrada pela casa de destino e pelas casas confundíveis, e sem o sufixo de xeque (montá-la em toda posição custaria ~27 s no Dvoretsky: `board.san` é 568 µs por posição, rodada 16), e o segundo colocado sai da mesma lista ordenada (hoje `notacao.py:620-621` recalcula `board.san` duas vezes por lance, ~3 ms por lance ilegal); o `marcar` e os controles da §5 nunca chamam `melhor_lance_legal`; as candidatas se enumeram só por troca de um caractere (≤ 16 cadeias por token). **Ruído**: item com mais da metade dos lances ancorados falhando, ou mais de 20 seguidos, recebe uma suspeita só (`partida_parcial`/`ruido`) e nenhuma proposta (uma página de lixo de trama dá hoje 4.733 problemas em 3,4 s no `validar`) | ME-04a | `tests/test_estrutura_replay.py::test_ilegal_com_alternativas`, `::test_marcar_nao_propoe` (espião), `::test_ruido_uma_suspeita`, `::test_h_por_b_nao_vira_peao`, `::test_prosa_no_comentario_nao_joga`, `::test_nao_segue_sobre_proposta` [CI] | descritiva (contagem no relatório); L-16 | — |
| M-39 | O modo (`motor_de_estrutura` nas preferências; argumento de `estruturar`) e a chamada na fachada editorial sobre a lista inteira; `metadata["estrutura"]` com `versao` (§4.5) e `style["chess_role"]` como projeção dela | ME-04c | `tests/test_estrutura_modo.py::test_fachada_chama_no_livro_inteiro` (espião), `::test_ida_e_volta_do_ir` (`save_json`/`from_dict`, schema `v1`), `::test_valor_mudado_apaga_derivados`, `::test_chave_desconhecida_vira_desligado`, `::test_chess_role_e_projecao_da_marca` [CI] | — | — |
| M-44 | Intervalo de páginas: partida que cruza a borda sai `parcial`/`fora_do_intervalo` sem `lance_ilegal`; a âncora se procura pelo `contexto` local (§4.5) e só vira `ancora_desatualizada` se ele some ou se repete | ME-04b | `tests/test_estrutura_ancora.py::test_intervalo`, `::test_assinatura`, `::test_edicao_longe_nao_muda_o_id` [CI] | — | — |
| M-65 | O motor nunca derruba a exportação (§4.4): exceção → `desligado` efetivo com WARNING e a saída idêntica; erro numa partida → `parcial`/`erro_interno`; livro sem lance → métricas `null` (sem divisão por zero); `cancelar` chamado a cada item e a cada partida, e o `Cancelled` atravessa os dois `try` sem virar degradação | ME-04c | `tests/test_estrutura_modo.py::test_excecao_degrada` (monkeypatch), `::test_livro_sem_lance`, `::test_cancelar_no_meio` (o `OCRCancelled` sai do envoltório da fachada e do da partida) [CI] | L-02 (a saída com o motor falhando) | — |
| M-81 | `estrutura_do_documento(doc)`: a estrutura de um documento editorial reaberto (§4.3, item 4), do IR aos itens por `aplicar_revisao`/`blocos_de_volta`, memoizada por `(VERSAO_DA_ESTRUTURA, modo, idioma, tupla de (block.id, sha12 do valor))`, no `BackgroundTask` ao abrir a fila e ao exportar; o `process` por página da fachada fica `desligado` | ME-04c | `tests/test_estrutura_modo.py::test_estrutura_do_documento_reaberto`, `::test_memo_invalida_quando_o_valor_muda`, `::test_process_por_pagina_desligado` [CI]; L-16 nesse caminho [local] | L-16 | — |
| M-66 | O replay é linear: foto de posição sempre com `copy(stack=False)` (com a pilha, 83 µs por cópia em 35 plies e 9,4 MB em 315 cópias de uma linha; sem ela, 1,5 µs e 692 B), e o histórico do número que retrocede é um dicionário `(número, lado) → [posições]`, não a varredura linear de `_posicoes_possiveis` | ME-04a | `tests/test_estrutura_replay.py::test_replay_linear` (20 mil lances em ≤ 3× o tempo de um laço de `push_san` medido no mesmo processo: o absoluto oscilaria no runner Linux) [CI] | L-16 | — |
| M-73 | `scripts/medidas/relatorio_de_estrutura.py livro.pdf`: lê o livro pelo caminho de produção, roda o motor em `marcar` e escreve, por livro: (i) por partida, `estado`/`motivo` e as contagens; (ii) o PGN com `{p. N}` em cada nó, para abrir no ChessBase ou no Lichess (e relido pelo python-chess, ida e volta); (iii) a primeira falha de cada partida, com o texto lido ao lado do SAN, 2 linhas de contexto e as alternativas; (iv) uma seção só com as **decisões arriscadas** — ramos abertos pela M-20 (e), lemas, empates da (b), escolhas da (d), propostas, `roque_inferido`; (v) a partir da ME-05b, em cada diagrama, o FEN do livro e o do replay lado a lado, com o tabuleiro em ASCII e a diferença. **O julgamento vira número**: o relatório sorteia por semente 50 ramos (cada `(` aberto) e 20 partidas, camada e OCR separados, e quem julga marca sim/não em três perguntas — o ponto de ramificação está certo? o lado está certo? a linha está certa até o fim? —, com o intervalo de Wilson no registro (50 ramos com 48 certos dão [0,87; 0,99]); as âncoras de texto da amostra (cada `(` do texto, por SHA) se **congelam na ME-04a** e as duas fases se julgam às cegas, em ordem embaralhada (se a ME-06 muda a árvore, a mesma semente sortearia outros ramos); a M-73 é "**não piora**" (os discordantes com Wilson), não um teste de ganho — com 48/50 certos o McNemar exato precisaria de ≥ 6 discordantes —, e a decisão de função fica com a M-28 e o L-08; cada erro apontado vira caso de teste **e** entra na contagem | ME-04a | `tests/test_medir_estrutura.py::test_relatorio_de_estrutura_sintetico`, `::test_relatorio_pgn_ida_e_volta`, `::test_amostra_por_semente` [CI]; o relatório do Dvoretsky e do Yusupov CE1 no registro [local] | descritiva, com o intervalo | **usuário** (ou a M-75 sem ele): julga a amostra |
| M-82 | **O segundo tempo da função única**: `segmentos`, `posicao_apos`, `validar` e `sugerir_jogadores_e_aberturas` viram o adaptador do editor sobre o núcleo; o `Problema` mantém os mesmos campos, **mutável** (o chamador faz `p_.i_bloco += ia`, `ui/editor/xadrez.py:354-356`), com os deslocamentos no texto de `_texto_de_notacao`; "Validar seleção" valida o capítulo e filtra pelo intervalo (senão uma seleção no meio da partida dá zero problemas pela M-44); `validar(blocos, *, notacao=None)` recebe a notação do livro (o voto da M-12 é por livro, o `validar` é por capítulo); a paridade de `segmentos`, `posicao_apos`, `validar`, `sugerir`, `legenda_sugerida`, `indice._partidas` e o PGN, com os desvios da lista fechada; e, até a M-67 chegar, um **memo por capítulo** e o p95 ≤ 200 ms das três ações síncronas (`posicao_apos`, `diagrama_dos_lances`, `legenda_sugerida`) no maior capítulo do Dvoretsky, medido no fecho desta fase e de cada uma até a ME-08a | ME-04a | `tests/test_estrutura_paridade.py::test_segundo_tempo`, `tests/test_editor_xadrez.py::test_problema_mutavel`, `::test_validar_selecao_no_meio_da_partida` [CI]; o p95 [local] | p95 ≤ 200 ms | — |
| M-72 | `Paragrafo.candidatas: Optional[list] = None` (último, com padrão), preenchido por `livro._texto_da_linha` **só quando o modo é `propor` ou `aplicar`** (em `desligado` e no AbbyChessCraft fica `None`: o `livro.extrair` não muda), com as top-3 por caractere só nos tokens de notação cuja top-1 tem confiança abaixo de 0,9, em formato compacto (`uint8`); **`len(candidatas) == len(texto)` ou `None`**: toda passada que muda o texto sem carregá-las as anula (como os `pesos` e `lacunas` de hoje, `livro.py:921-974`, `:992-1032`, `pdf_nativo.py:2846`); liberado depois de `estruturar`, nunca no `OCRCache` nem no `BoxEntry`; não atravessa o IR | ME-10 | `tests/test_estrutura_replay.py::test_candidatas_so_na_notacao_duvidosa`, `::test_candidatas_anuladas_depois_das_passadas`, `::test_desligado_sem_candidatas` [CI]; L-16 [local] | L-02 (texto), L-16 | — |

### 6.3 Ligação, funções e exercícios (Onda 2)

| Id | Requisito | Fase | Verificação | Limiar | Humano |
|---|---|---|---|---|---|
| M-22 | Cada figura de tabuleiro recebe um veredito de ligação, na ordem da §4.5 (`confere` na janela, `sem_lance`, `posicao_nova`, `difere_por_marca`, `difere`, `indeciso`); só `difere` vira `diagrama_difere`, com a proposta da casa entre as top-2 do leitor; nunca troca peça sem a alternativa observada | ME-05b | `tests/test_estrutura_ligacao.py::test_defasagem_de_um_lance_confere`, `::test_exercicio_no_meio_da_partida`, `::test_D_dentro_da_variante`, `::test_indeciso_nao_gera_suspeita`, `::test_janela_pelos_ancestrais`, `::test_D_da_nunn`, `::test_difere_por_marca`, `::test_figura_sem_D_nao_desloca` [CI]; Dvoretsky e Yusupov [local] | L-05 (camada, com o teto de `difere`); descritiva (OCR) | **agente**: amostra de 20 `difere` do Yusupov classificada (leitura do diagrama / do texto / posição fora da partida) — descritiva, com a classe "erro do livro" |
| M-57 | `Figura.leitura_candidata: Optional[LeituraCandidata] = None` (último, com padrão), com `LeituraCandidata` um `@dataclass(frozen=True)` em `core/pagina.py` (módulo folha) — `fen`, `alternativas` (as top-2 das **64 casas**, em `uint8`, em coordenadas do tabuleiro, **com a `virada`**), `mexida` (as casas que o árbitro trocou) e `motivo` do porteiro —, com `para_dict`/`de_dict`. **Por que as 64**: nos 22 tabuleiros errados que o porteiro barra nos 346 da F8.4 há 115 casas erradas e só 28 delas ficam abaixo de 0,98; os 2 errados aprovados não têm casa fraca nenhuma (medido na rodada 17); com 64 × 2 por diagrama o custo é de bytes. A segunda classe sai **da mesma passada do `ler`**, sem segunda rede; nas casas lidas vazias com ocupação abaixo de 0,98, a rede de peças roda sobre os `residuos` que já existem (hoje `_pontuar` só roda nas ocupadas, `diagrama.py:1531`). Preenchida no modo `render` (também no recorte por reprovação, que reaproveita a leitura que já rodou); no modo `recorte` escolhido pelo usuário só com o motor ligado, e `None` em `desligado` (L-02, AbbyChessCraft) ou sem modelo. No IR: `value["candidate"]` só quando não é `None`, e `_figura_do_valor` (`editorial_adapters.py:545-605`) a devolve à `Figura` — senão o documento reaberto perde a candidata | ME-05a | `tests/test_estrutura_ligacao.py::test_figura_reprovada_leva_a_candidata`, `::test_candidata_ida_e_volta_no_ir`, `::test_desligado_sem_candidata`, `::test_casa_vazia_duvidosa_tem_alternativa` [CI]; a cobertura das top-2 nas casas erradas dos 346 [local]; suíte do AbbyChessCraft [local] | L-02 (texto) | — |
| M-58 | **Resgate pelo replay**: um diagrama reprovado pelo porteiro vira `diagrama_confirmado` (modo `propor`) quando o `board_fen` do candidato é **igual** à posição do replay, a raiz do replay é a posição inicial ou um diagrama aprovado (nunca um resgatado), e **todo** lance entre a raiz e a figura é `jogado_lido` com uma leitura legal única (sem `proposto`, sem escolha entre ♗/♘ legais, sem o resíduo do voto); nenhuma casa abaixo de 0,98 é origem ou destino de um lance cuja alternativa top-2 também era legal (senão a confirmação seria circular). Não cria peça (o FEN é o argmax observado, invariante 7); o redesenho só em `aplicar` (M-33, L-14); a invariante 8 vale. **Condicional**: o teto é de 8 em 346 por construção (os certos barrados; os 22 errados não, porque o argmax deles está errado), e os 346 não têm o texto em volta: antes da fase, conta-se no Yusupov quantos barrados cumprem a condição — com ≤ 1, a M-58 fecha `transferida` sem implementar | ME-05b | transferida na ME-05b (PD-29): a contagem no Yusupov CE1 (`scripts/medidas/contar_resgate.py`), nenhum dos diagramas barrados com a candidata igual a uma posição da árvore (≤ 1) [local] | zero confirmações falsas; L-14 para `aplicar` | — |
| M-23 | Sem rótulo, a orientação e o lado se escolhem **juntos**, entre as 4 hipóteses (orientação × lado), pelos **2** meios-lances seguintes da mesma linha fora de marcador hipotético (M-20 (e)); **girar** é inverter as 64 casas (180°) **sem trocar as cores** (o diagrama visto das pretas tem as peças em pé e só as casas giradas); **sugestão falsa** é qualquer sugestão no FEN sem giro, e, no girado, a hipótese errada (orientação ou lado); o denominador são as figuras com 2 meios-lances (no máximo 1.250), e "zero" se registra com o teto da regra de três (3/N); só há `orientacao_sugerida` se a hipótese for única; o FEN não muda em `marcar`/`propor` | ME-05b | `tests/test_estrutura_ligacao.py::test_girado_180`, `::test_quatro_hipoteses` [CI]; os 1.273 FEN do Dvoretsky girados: recall da sugestão e **zero** sugestões no FEN sem giro [local] | zero sugestões falsas; recall descritivo | — |
| M-24 | O lado a jogar, **sem escrever na `Figura`**: o leitor e `lados_pelos_lances` não mudam (`trocar_lado` reescreve `fen` e `lado_origem`, `pdf_nativo.py:2961`; a passada pula toda figura fora de `convencao`, `:2909`; o AbbyChessCraft a chama direto e grava `lado_origem="lances"`, no plural, e `"usuario"`); o motor nunca escreve `Figura.lado_a_jogar` nem `fen` antes do L-06, só emite `lado_sugerido`; ele recalcula `lado_jogar.pelo_lance` para **toda** figura, inclusive as que têm legenda, para ver o conflito; a **legalidade filtra** as hipóteses; entre as que sobram, `legenda` > `lance` > `replay` > `convencao`, e `usuario` fica fora da disputa; o vocabulário de entrada é fechado — `ORIGENS_DO_LADO` em `core/pagina.py`: `legenda`, `lance` (`lances` → `lance`), `legalidade` (filtro, não fonte), `usuario`, `convencao` — e o docstring de `pagina.py:182` se corrige; os sinais impressos novos (`Weiß am Zug`, `Juegan las blancas`, `Ход белых`, `Ход чёрных`; os símbolos ●○■□▲ **só colados ao tabuleiro**, nunca na prosa — `□` é NAG —, lidos com a hipótese de orientação da M-23; na camada, uma forma fechada pequena de `get_drawings()` a até uma casa da borda, a fonte `marca_grafica`, com a precedência de `legenda`) moram em `core/estrutura/ligacao.py` e **só sugerem**, medidos num livro que tenha a marca antes de ligar. O conjunto de conferência (as letras W/B do Dvoretsky, que a F110 contou 315 e a contagem da rodada 6 não reproduziu, e as legendas do triângulo do Yusupov — os "6 de 6" da análise não se identificaram, e a ME-00c recontou as p. 30–45: 33 legendas, 9 com lance numerado depois) é versionado em `benchmarks/estrutura/` (`lados_dvoretsky.json`, `lados_yusupov.json`) e recontado na ME-00c | ME-05b | `tests/test_estrutura_ligacao.py::test_legalidade_filtra_o_lado`, `::test_conflito_vira_sugestao`, `::test_motor_nao_escreve_na_figura`, `::test_origens_do_lado_fechadas`, `::test_sinais_impressos_so_sugerem` [CI]; o conjunto versionado (`scripts/medidas/paridade_de_lado.py`) [local] | paridade exata com o conjunto versionado; cobertura de lado descritiva | — |
| M-14 | A camada leva ao `Paragrafo` o corpo, o recuo e a fonte da primeira linha, com unidade: `corpo: Optional[float]` em pontos; `recuo: Optional[float]` **em corpos, relativo a `_Metricas.margem[coluna]`** (o recuo absoluto não se compara entre páginas pares e ímpares); `fonte: str = ""` — últimos, com padrão (o `ParagrafoExportado` do AbbyChessCraft monta por palavra-chave, `montagem.py:572`); preenchidos só em `_paragrafos` (`pdf_nativo.py:1957`, a partir de `_Linha`, `:1251-1263`), e a junção conserva a primeira linha de `antes`; a legenda, o cabeçalho e o que `ligar_legendas` cria ficam com o padrão; no IR, `style["typography"]` só quando presente, de volta por `_bloco_de_volta` (senão o documento reaberto perde o sinal da M-15) | ME-06 | `tests/test_estrutura_funcoes.py::test_paragrafo_montado_a_mao`, `::test_recuo_relativo_a_margem`, `::test_tipografia_ida_e_volta_no_ir` [CI]; suíte do AbbyChessCraft [local] | — | — |
| M-15 | Negrito e recuo como sinal de função **só na camada**; no OCR a função por tipografia é proibida até nova medida; os limiares de recuo e de corpo se calibram nos 10 exemplos **não trancados** da M-74 e se congelam por SHA antes de abrir os trancados (`benchmarks/estrutura/limiares_m15.json`) | ME-06 | `tests/test_estrutura_funcoes.py::test_ocr_ignora_tipografia` [CI] | — | — |
| M-16 | Cabeçalho de partida como **sugestão com procedência**: um núcleo puro `cabecalho.campos(texto)` (sem `conhecidos`) devolve os campos, cada um com âncora, por uma gramática de campos — nome com iniciais antes (`G.Kasparov`) ou com `,G` depois (`Kasparov,G`), rating `\(\d{4}\)`, ECO `[\[(][A-E]\d\d[\])]`, resultado `(1-0`, `0-1`, `½-½`, com `( \(\d+\))?`), evento, lugar e ano; o hífen sem espaço só separa jogadores entre palavras com maiúscula, com uma lista de exclusão de aberturas com nome de gente (Caro-Kann, Nimzo-Indian, Richter-Rauzer, Smith-Morra, Schliemann-Jaenisch); hoje `_RE_CABECALHO` perde `G.Kasparov–A.Karpov` e `Kramnik-Kasparov, London 2000`, e em `Kasparov,G (2740) – Karpov,A (2700) [B44]` sobra só um lado; sem evidência, vazio; **nenhum cabeçalho nasce de dentro de parêntese** (M-20 (g)); "Game 12" e "Partida 12" são delimitador da M-20 (d) por padrão próprio (no OCR o título não é detectado, F111). Quem escolhe o candidato é o adaptador (no leitor, o título logo antes da `Figura` ou o parágrafo `cabecalho_partida`; no editor, o filtro de hoje, `xadrez.py:661`), e a `chave` do jogador fica no editor, com uma tabela de grafias em `core/dados/grafias_de_jogadores.json` (Alekhine/Aljechin/Alekhin; a chave só se forma com sobrenome e inicial únicos — `Polgar` são três, `Lasker` dois, e `Gukesh` é prenome); o texto impresso nunca muda | ME-06 | `tests/test_estrutura_cabecalho.py::test_campos_com_ancora`, `::test_formatos_reais`, `::test_abertura_com_nome_nao_e_jogador`, `::test_um_lado_so_nao_sai`, `::test_grafias` [CI]; nenhum campo sem âncora no Dvoretsky inteiro [local] | — | — |
| M-28 | `medir_estrutura.py` com gabarito: função (macro-F1 por caminho) e árvore; e a rodada conta à parte os erros de texto nas linhas de função legenda e cabeçalho (a ajuda mensurável do motor à prosa: na p47, a legenda e o cabeçalho em negativo são parte dos 22) | ME-06b | `scripts/medidas/medir_estrutura.py --gabarito` [local] | L-08 | — |
| M-45 | O `papel` do IR tem precedência: parágrafo com `papel` não recebe `funcao` | ME-06 | `tests/test_estrutura_funcoes.py::test_papel_tem_precedencia` [CI] | — | — |
| M-17 | Número de exercício, solução e remissão, pela função `rotulo_impresso(texto)` em `core/estrutura/exercicios.py` (para onde se movem `_NUMERO_DO_DIAGRAMA` e `_NUMERO_DO_EXERCICIO`; o `pdf_nativo` os reexporta), com uma gramática só — `prefixo? número_composto sufixo_de_lado? dificuldade?`: prefixo Diagram/D/Ex./Exercise/Test n, position/Solution (to)/Solução/Solución/Aufgabe/Lösung; número `\d{1,3}([-–./]\d{1,3})?`; lado `\(([WB])\??\)` pelas marcas do idioma; `[★☆*]{1,4}` vai ao campo `dificuldade`, nunca ao número (hoje `Diagram 5-1`, `D23`, `Exercise 1.2`, `Test 3, position 5`, `★★` não casam, e `3.12` vira número de diagrama); cada adaptador lê o parágrafo vizinho e conta o rótulo que falta. **O par exercício ↔ solução** tem espaço de nomes: a chave é (capítulo ou teste, número) — `3.12`, `3-12`, `3/12` trazem as duas partes; um `12` sozinho pega o capítulo do título mais próximo ("Chapter 3 – Solutions") —; o número do diagrama e o do exercício são espaços diferentes no mesmo livro ("1-3 W?" e "1/3" no Dvoretsky; "Diagram 1-5" e "Ex. 1-5" no Yusupov); colisão ou falta de espaço de nomes dá `indeciso`, nunca o número nu no livro inteiro; com a chave (capítulo, número) **única**, o par exige só a linha inteira da solução legal no diagrama do exercício (≥ 1 meio-lance; no `#n`, 2n − 1 com `is_checkmate`); o piso de 4 meios-lances fica só para escolher entre várias raízes possíveis (M-20 (d)); um número seguido de outro número de lance (`12. 1.Rxe5`) é `numero_de_exercicio`. O **enunciado** dá o lado como sugestão (as marcas de `pt`, `es`, `de` moram aqui e só sugerem: a tabela do leitor, `MARCAS_DO_LADO`, fica em `en`, porque estendê-la mudaria a leitura). A **estipulação** se lê (`[hs]?#\s?(\d)`, "mate em/in … Zügen"): só o `#n` direto se confere, e só quando a linha tem n lances brancos completos (`board.is_checkmate()`; n conta os lances das brancas: mate em 2 são 3 meios-lances); `h#`, `s#` e a solução só com o lance-chave ficam fora; o lado vem da precedência da M-24/M-49 — o enunciado ("Black to play and mate in 2" é comum nos livros de táticas), depois o primeiro lance da solução —, nunca de convenção de problemista; a falha é `estipulacao_nao_confere`, nunca `lance_ilegal`; solução sem exercício vira `solucao_sem_exercicio` | ME-06 | `tests/test_estrutura_exercicios.py::test_par_exercicio_solucao`, `::test_rotulos_reais` (um por formato), `::test_espaco_de_nomes`, `::test_par_exige_quatro_meios_lances`, `::test_enunciado_so_sugere`, `::test_estipulacao`, `::test_solucao_no_fim_usa_o_diagrama_do_exercicio` [CI]; no Yusupov CE1, precisão e recall sobre a **população toda** (lá os números de exercício e de solução se enumeram inteiros), conferidos pela solução legal a partir do FEN do exercício [local] | descritiva (precisão e recall com o intervalo de Wilson) | — |

### 6.4 A entrega (Onda 3)

| Id | Requisito | Fase | Verificação | Limiar | Humano |
|---|---|---|---|---|---|
| M-40 | O adapter grava a marca no IR **sem mudar o `kind`**; `importar_ir` lê `metadata["estrutura"]` e **ignora marca de outra `versao`**; a função vira estilo do editor **só com estilos que já existem** (`modelo.py:62-63`, `dialeto.py:99-117`; criar estilo novo mexeria em modelo, dialeto, CSS e estilo DOCX, `docx_io`, `docx_leitura`, `xhtml`, `ui/editor/estilos.py`, `tags.py`, `texto_rico.py` e na ida e volta), e a distinção mais fina vai em `Bloco.classe` (`modelo.py:211`): `principal`, `variante`, `misto` → `notacao`; `solucao` → `notacao` com classe `solucao` (fica no Validar, no PGN e na figurina ao digitar); `comentario` **com partida** → `comentario`; `comentario` **sem partida** (introdução, resumo, índice) → `corpo` (o estilo `comentario` é itálico, `dialeto.py:131-133`, e está em `ESTILOS_DE_NOTACAO`, `xadrez.py:60`: a prosa viraria lance no Validar, na figurina ao digitar e no PGN); `enunciado` → `corpo` com classe `enunciado`; `regra` → `corpo` com classe `regra`; `cabecalho_partida` → `cabecalho-diagrama` (`dialeto.py:117`, que `cabecalho_proximo` já lê, `pgn_io.py:56`), não `legenda`; `titulo` → `Titulo` do nível lido, sem dividir capítulo (o `montar` só divide em `kind == "heading"`, `importar_ir.py:289-291`); `""` → `corpo`; o `importar_ir` preenche `Origem.leitura` (`camada` ou `ocr`) para a M-41; a árvore do editor funciona no livro recém-importado sem "Marcar lances" | ME-08a | `tests/test_estrutura_entrega.py::test_pdf_ao_editor_sem_marcar_lances`, `::test_versao_diferente_ignorada`, `::test_tabela_funcao_para_estilo`, `::test_prosa_sem_partida_e_corpo` (a introdução e o índice do Dvoretsky dão zero problemas e zero partidas), `::test_classe_ida_e_volta` (EPUB e DOCX) [CI]; `tests/test_aceitacao_formatos.py` verde [CI]; HTML, TXT e PDF pesquisável idênticos, EPUB do editor muda só na classe dos parágrafos de notação [local] | L-02 (no que não deve mudar) | — |
| M-42 | As suspeitas do motor entram na fila como **itens próprios** (§4.5), com os códigos das classes `aponta_erro` e `pede_decisao` (os de `informa` só no relatório), o `id` estável e a **evidência de xadrez**: `{fen_antes, lado, numero, lido, alternativas, caminho}` desenhada pelo `render_diagrama` (o tabuleiro antes do lance, o que foi lido, as alternativas legais mais próximas, onde o lance está na árvore — "variante de 14...Bd6"), e no `diagrama_difere` os dois tabuleiros com as casas diferentes realçadas; cada código e cada motivo de `partida_parcial` com uma **frase** em `MOTIVOS` (hoje `descrever` devolve o código cru, `editorial_suspeitas.py:165-169`) e um **peso** pré-registrado em `PESOS` (sem peso vale 0, `editorial_review.py:286`): `lance_ilegal` 0,60 (o de `malformed_move`), `diagrama_difere` 0,80; os códigos do motor ficam **fora da `assinatura`** do agrupamento (como a `PROCEDENCIA`, `:225-227`); UI: a coluna de código, o botão e a tecla "Dispensar" (conferida no X11) e os dois tabuleiros (hoje o diálogo só abre tabuleiro em item de diagrama, `ui/dialogo_revisao_editorial.py:526-528`); a fila filtra pela união dos ids dispensados no diário; os códigos do motor ficam fora do gate de release até a D-4; **sem inundação**: nenhum log por suspeita, um INFO de resumo por código e por livro, a chave de `uma_vez` inclui o SHA do livro, e no máximo 200 por código e por capítulo, com "e mais k" | ME-08b | `tests/test_estrutura_entrega.py::test_fila_com_codigos`, `::test_item_proprio_por_suspeita`, `::test_dispensar_mantem_o_status`, `::test_dispensada_nao_volta_ao_recalcular`, `::test_nunca_rejected`, `::test_duas_dispensas_no_mesmo_bloco`, `::test_lote_exclui_o_motor`, `::test_frase_e_peso_para_cada_codigo`, `::test_ordem_relativa_de_hoje` (τ = 1), `::test_gate_ignora_o_motor`, `::test_fila_limitada`, `::test_um_log_por_codigo` [CI]; a posição do primeiro erro real e a precisão@20 com e sem o motor, sem piora [local] | L-18 | — |
| M-43 | Os relatórios — o do "Exportar → Livro" (`ui/exportacao.py:526-670`), o do documento editorial (`:214-268`) e o `RelatorioDeConversao` do editor — ganham, **no topo, frases para o usuário**: "N partidas lidas inteiras; M param num lance — a primeira na p. 47, lance 23…", "D diagramas conferem com os lances, E não conferem", "K itens na fila", "lances perdidos por truncamento: L", "N partidas estruturadas; para vê-las, Abrir no editor"; os números da §5 numa seção recolhida ou no JSON; nenhuma métrica que precise de referência; "motor falhou" quando falhou; o `tempo_s` (o `pico_mb` só na medida local: o `tracemalloc` pega o processo inteiro e deixa tudo mais lento) | ME-08b | `tests/test_estrutura_entrega.py::test_relatorio`, `::test_relatorio_sem_metrica_de_referencia` [CI] | L-16 | — |
| M-48 | "Exportar → Livro" chama o motor quando o modo não é `desligado`, **no `trabalho`**, depois de `exportar.exportar` (`ui/exportacao.py:517`) e de `coletor.gravar_indice()` (`:522-523`) — senão um Cancelar durante o motor perderia o índice da coleta e diria "cancelado" com o arquivo já gravado —, com "Conferindo a estrutura…" no progresso; o `trabalho` devolve `(paginas, coletor, resumo_do_motor)`; o Cancelar nessa fase vira "motor cancelado" no relatório (a exceção escrita à M-65: o livro já está gravado); em `marcar`/`propor`, o EPUB e o DOCX saem idênticos byte a byte (com `instante` fixo), e um `livro.pgn` pode sair ao lado pela M-41 (arquivo novo); o `aplicar` só entra nos dois caminhos juntos (invariante 6), e a D-4 decide os dois | ME-08b | `tests/test_estrutura_entrega.py::test_exportar_livro_chama_motor` (espião), `::test_epub_docx_identicos_em_propor`, `::test_cancelar_no_motor_mantem_o_livro_e_o_indice` [CI] | L-02 | — |
| M-64 | `scripts/pdf_para_editor.py` ganha `--motor-de-estrutura`, e o `Pedido` de `core/editor/abrir_pdf.py` ganha o campo `motor_de_estrutura`, que `comando()` transforma na opção (hoje não há, `abrir_pdf.py:36-46`, `:99-107`); o valor se lê das preferências **no disco, na hora do pedido** (o editor aberto pela janela principal cria o próprio `Settings()`, `ui/documento.py:645` → `janela.py:194`, e leria um valor velho), ou a janela principal passa as dela; **"Reler o trecho" passa sempre `desligado`** (ele recorta a página num PDF à parte e lê a página 1 dele, `ui/editor/original.py:817-838`: o motor veria um fragmento), e o editor recalcula sobre o livro dele (M-82) | ME-08a | `tests/test_estrutura_entrega.py::test_abrir_pdf_passa_o_modo`, `::test_modo_lido_do_disco_na_hora`, `::test_reler_trecho_desligado_e_recalcula` [CI] | — | — |
| M-67 | No editor, na thread do Tk só o motor sobre o capítulo do cursor, com p95 ≤ 200 ms no maior capítulo do Dvoretsky; o livro inteiro (`validar_notacao("livro")`, hoje síncrono em `ui/editor/xadrez.py:326-375`; o PGN do livro; o recálculo da M-64) vai ao `self.task` que o editor já tem (um `TaskController` sobre `BackgroundTask`, `ui/editor/janela.py:232`, `:3565-3568`, hoje só do epubcheck, `operacoes.py:783-816`): uma função pura `problemas_do_livro(foto, notacao=)` em `core/editor/xadrez.py`; a foto leva só os blocos dos capítulos (o `deepcopy` do livro copiaria os PNG de `recursos`); o `sincronizar()` dos widgets roda antes, na thread do Tk; a volta confere `winfo_exists` e um contador de geração do projeto; uma tarefa por vez (o `start` devolve `False` e a tela diz "Aguarde", `operacoes.py:813-815`) — o epubcheck, o PGN e o recálculo disputam a vaga, e a ação recusada diz isso | ME-08a | `tests/test_estrutura_entrega.py::test_livro_inteiro_fora_da_thread` (espião sobre `j.task.start`), `::test_volta_descartada_se_o_projeto_mudou` [CI]; `tests/test_editor_diagrama.py::test_ac3_ac4_diagrama_dos_lances_e_validar_notacao_na_janela` (passa a usar `j.task.esperar`) [CI]; o p95 [local] | p95 ≤ 200 ms | — |
| M-41 | **O PGN do livro**, um escritor só para capítulo e livro, que substitui o `_Escritor._lances` do `pgn_io` (`pgn_io.py:135-222`) lendo a árvore do motor, e um item de menu novo "Exportar PGN do livro…" (hoje só há o do capítulo, `ui/editor/menus.py:353`). **Partidas**: uma por partida do livro; variantes **só** de partida `integra`; `[SetUp]/[FEN]` por `posicao_de_partida` (M-49), com o número de lance do livro; o comentário que abre uma variante vai ao `starting_comment` dela; NAG antes do primeiro lance, da partida **ou da variante**, vai ao texto do comentário inicial (hoje some, `pgn_io.py:199`; o python-chess grudaria o `$10` de `({sc} $10 c5 …)` no lance anterior), o `rotulo` do ramo vai ao `starting_comment`, o `(D)` de abertura vai só pelo `[FEN]`; o `Result` sai do `PartidaDoLivro.resultado`; o teste de ida e volta compara os NAGs como conjunto (o python-chess ordena e tira os repetidos); NAG > 139 como `$n` e, por opção, com o símbolo num comentário; NAG de lado só pelo replay (M-10); `(D)` como `$220`/`$221`. **Partida parcial** não some calada: no último nó, um comentário fixo ("PyBoxEditor: a partida para aqui; «Txe5» não é legal depois de 23...Rf8. O texto do livro segue:") com a prosa restante, `Result "*"` e a tag `[PyBoxEstado "parcial: dessincronia"]` (o Lichess descarta tag extra; o comentário carrega o aviso); `descritiva` e `sem_posicao` saem como partida sem lances, com o texto em comentário. **Exercícios**: uma partida por exercício, `[SetUp "1"]` e `[FEN]` do diagrama, com o lado do enunciado (sem ele, nada de convenção: `sem_posicao`), `[Round "cap.núm"]`, o enunciado e a estipulação no comentário inicial, a solução pareada (M-17) como linha principal, começando em `1...` quando as negras jogam; sem solução, nenhum lance e `{solução não encontrada no livro}`. **Cabeçalhos**: as sete tags sempre presentes, com `?`; `Event` = o evento confirmado, senão o título do livro (dado editorial, não lido pelo OCR); `Round` = "capítulo.partida", único no livro (hoje recomeça a cada capítulo, `:116`); `[Annotator]` = o autor; `White`/`Black` só da camada, ou do texto do usuário, ou depois de confirmados — `Origem.leitura` (`camada` ou `ocr`, preenchida pelo `importar_ir` a partir da ME-08a; antes dela, sem esse campo, o nome do OCR só vai como comentário) diz de onde veio; sem `Origem`, o texto é do usuário e vale; confirmar no editor é editar o parágrafo do cabeçalho; no OCR o nome sugerido vai como comentário. **Comentários**: figurina → letra inglesa (♔♕♖♗♘ → KQRBN; o peão some), `½-½` → `1/2-1/2`, e uma opção "Latin-1 (ChessBase)"; nunca converter letra de peça na prosa | ME-09 | `tests/test_estrutura_pgn.py::test_reabre_com_a_mesma_arvore` (lances, `starting_comment`, comentário por nó, NAGs, número inicial), `::test_parcial_avisa_e_nao_perde_texto`, `::test_exercicio_com_e_sem_solucao`, `::test_sete_tags_e_round_unico`, `::test_nome_do_ocr_so_confirmado`, `::test_nag_antes_do_primeiro_lance`, `::test_latin1` [CI]; `core/pgn.py` igual [CI]; a árvore do PGN exportado e relido contra os exemplos da M-07 e da M-74 [local]; no Dvoretsky, os lances da camada presentes no PGN ÷ A [local]; das partidas `integra` da amostra da M-73, quantas têm a árvore do gabarito [local] | — | — |

### 6.5 Os motores existentes, guiados pelo motor (Onda 4)

Cada uma tem uma **métrica primária**, escrita aqui antes de medir (L-03 item 3).

| Id | Requisito | Fase | Verificação | Limiar (métrica primária) | Humano |
|---|---|---|---|---|---|
| M-33 | Modo `aplicar` da correção por legalidade, **por classe de troca**: **A** — não muda o lance (sufixo ou `x` lido num box que existe); **B** — muda a peça (♗↔♘); **C** — muda a casa (3↔8, h↔b; a mais perigosa); cada classe passa pelo L-06 por si; a **canonização não é troca** e sai do denominador (`0-0` → `O-O`, `Ngf3` redundante, `:` → `x`, figurina, `exd5` dito en passant: vão ao PGN, nunca ao texto); **proibido inserir sem box lido** (`Bb5` → `Bb5+`, `Nf3` → `Ngf3`); o lance de fato ambíguo (`Nd2`, `AmbiguousMoveError` no python-chess) vira `lance_ambiguo`; o sufixo de xeque se confere pelo replay (o `parse_san` aceita `exd6+` sem xeque); o `aplicar` **nunca** roda sobre o texto da camada (lá o lance ilegal é erro do livro e vai à fila). Os eventos do motor no diário: `user="motor"`, `status` = o de antes, `reason_codes=("estrutura_aplicada", codigo)`; `event_id` = sha12(id da suspeita, antes, depois), e o evento que já está no diário não se grava de novo; o `CorrectionDataset.from_document` (`ocr_phase7.py:116-137`, chamado em `ui/treino.py:80`), a pilha de desfazer (`editorial_review.py:575-587`) e o gate (`editorial_quality_gate.py:127`) **deixam de fora** os eventos do motor (senão o treino aprenderia com o motor como se fosse o usuário, e o Ctrl+Z do usuário desfaria o lote do motor), e o motor ganha um desfazer próprio. E o redesenho do diagrama confirmado (M-58), só pelo L-14 | ME-10 | `tests/test_correcao_por_legalidade.py::test_classes_de_troca`, `::test_canonizacao_nao_e_troca`, `::test_nao_insere_sem_box`, `::test_nunca_na_camada`, `::test_motor_fora_do_treino`, `::test_ctrl_z_nao_desfaz_o_motor`, `::test_aplicar_idempotente` [CI]; `scripts/medidas/medir_por_construcao.py --correcao` [local] | L-06 (por classe), L-14, L-01 | — |
| M-35 | Crivo de gramática **no livro**, em `livro._texto_da_linha`, **junto com o `podar`** (F112), como um **autômato** que consome a cadeia de cada classe candidata (139 das 314 classes têm mais de um caractere: `xf3`, `♗x`, `.♗`, `e8`, `+-`, `!!`, `Kh`, `Th`) dentro da palavra geométrica (o espaço não é saída da rede: é o `limiar_de_espaco`, `livro.py:2664`), sobre as `CANDIDATAS = 12` do `podar` (`geometria_da_linha.py:162`; o cache de `_probabilidades` já guarda o vetor). **A confiança do crivo é a massa das candidatas que a gramática admite** (o molde da `massa` do `podar`), pré-registrada, e é ela que passa pelo `CONF_MINIMA` (somada pela família da M-55) — com a probabilidade da candidata sozinha o crivo tem **teto zero**: p2 ≤ p1 e p1 + p2 ≤ 1, a candidata 2 nunca passa de 0,5, e o `CONF_MINIMA` (0,5, `livro.py:121`) apagaria toda troca (medido na rodada 19 com T = 1,825 em 941 recortes de símbolo: a classe certa em 2º lugar 115 vezes, mediana 0,241, máxima 0,469). **Onde age**: só no primeiro box depois da última casa de um SAN completo, só quando o top-1 é dígito ou letra fora de `a–h`/`N`/`e`, e só se a palavra lida pelo top-1 não continua como prosa (`'s`, ou `-` seguido de três ou mais letras: `e4-pawn`, `a5-square`, `Nf3's`); a troca de valor é dígito → símbolo (`1`/`l` → `!`, `2`/`7` → `?`, `t` → `+`); depois de `12.` não age (é do `lance_quebrado`, M-21); `0` contra `O` nunca é escolha do crivo; nessa posição de sufixo ele se sobrepõe ao `podar` (os grupos `1Iil`, `0Oo`, `xX` do `podar` coincidem). **A gramática**, na mesma palavra geométrica: depois de `peça? desamb? x? casa` — captura ou rota (`x : × - –` + casa: `Ng1-f3`, `Kf1–e2–d3`), outra casa (`e5xd6`), xeque e mate (`+ ++ # † ‡ ✝`), anotação (`! ? !! ?? !? ?!`, `(!)`, `(?)`), avaliação (`± ∓ ⩲ ⩱ +- -+ = ∞ +/= =/+`), símbolos (`N` de novidade, `□ ⨀ Δ △ ↑ → ⇄ ○ ⌓`), pontuação (`, ; . : ) ] / ' ’ " …`), `e.p.`; depois de peão na 1ª ou 8ª fila, a peça de promoção com `=`, `/`, `(X)` ou nada, com as letras da **união** dos idiomas (`QRBN DTLCSFAP ♕♖♗♘` — o `P` é cavalo em holandês —, nunca `K`: o crivo roda antes do inventário da M-12); depois de `O-O`, `-O`/`-0` e os sufixos. Sem candidata válida fica o top-1; filtra, nunca cria. A cadeia da janela (rede → k-NN → EasyOCR, `ocr_service.py:1035-1077`) fica **fora**, declarada (F117). O preenchimento de lacuna pelo Tesseract se valida pela mesma gramática; o alfabeto do motor de linha no lance (`livro.py:1416`) **não** ganha `± ∞ □` | ME-11b | `tests/test_crivo_gramatica.py::test_filtra_nunca_cria`, `::test_massa_admitida_passa_o_corte`, `::test_crivo_depois_da_poda`, `::test_prosa_colada_nao_e_sufixo`, `::test_numero_de_rodape_colado`, `::test_lacuna_validada` [CI]; `scripts/medidas/medir_cadeia.py`, por construção, A/B na Aagaard p30 [local] | L-03 (NAG-F1), L-01 | — |
| M-52 | Uma gramática só: `notacao.e_token_de_notacao`, `RE_LANCE_ESTRITO` e `RE_SINAL_DE_AVALIACAO` derivam da gramática de `core/estrutura/tokens`; a gramática nova **convive** com a velha: só a chamada do `livro` passa pela variante (`VariantesDeLeitura.gramatica`, M-84), e os outros cinco consumidores trocam depois do aceite, com o diff listado; **antes** da troca, o classificador de domínio do `ocr_ab` (`ocr_ab.py:14,140`) é congelado na régua (M-27), para o CER de notação não mudar de régua junto | ME-11a | `tests/test_crivo_gramatica.py::test_uma_gramatica_so`, `tests/test_medir_estrutura.py::test_dominio_da_regua_congelado` [CI]; e os seis consumidores de `e_token_de_notacao` conferidos: títulos e seções do Dvoretsky pela camada idênticos ou o diff listado (`pdf_nativo.py:1731-1740`), diff de `roteamento[*].fonte` no corpus (`livro.py:834-850`), diff da fila (`editorial_suspeitas.py:222-300`) e das palavras da ortografia no Kasparov (`ortografia.py:43-47`), suíte do AbbyChessCraft (`busca.py:81-85` dele) [local] | L-03 (NAG-F1), L-01 | — |
| M-55 | O `CONF_MINIMA` se aplica à soma da confiança da **família** de mesma saída canônica (`-`/`–`/`—`; `+`/`✝`), não à classe sozinha | ME-11b | `tests/test_crivo_gramatica.py::test_confianca_por_familia` [CI]; `scripts/medidas/medir_cadeia.py` e o por construção [local] | L-03 (NAG-F1, Holm), L-01 | — |
| M-56 | `predict` sem modelo e `predict_topk` com índice desconhecido devolvem `""`, não `"?"` (`neural_trainer.py:841`, `:929`: o `?` é NAG e o crivo o aceitaria), como `predict_neural` já faz | ME-00b | `tests/test_neural_trainer.py::test_sem_modelo_nao_e_nag` (`monkeypatch` sobre `_probabilidades` para o índice desconhecido, e o AbbyChessCraft trata `""` como sem palpite, `abbychess/leitor.py:191-199`) [CI] | conserto | — |
| M-79 | **Conserto** da classe 104 do modelo, `č\t` (uma TAB no rótulo): ela entra no texto da página por `normalizar_saida` (`livro.py:2703`), parte a palavra no `\S+` de `livro.py:1747` — que decide o que o Tesseract substitui — e chega ao PDF pesquisável e ao diagrama (`searchable_pdf.py:341`, `diagrama.py:1060`); o `SINONIMOS_DE_SAIDA` não a pega (troca caractere a caractere, `notacao.py:80`): o conserto é na classe inteira (`replace("\t", "")`) | ME-11a | `tests/test_crivo_gramatica.py::test_classe_com_tab` [CI]; L-01 e L-02 fora das páginas com a classe 104 [local] | conserto | — |
| M-34 | O portão do peso novo recusa pelo L-07, e a `TOLERANCIA` de 0,1 ponto de `portao_do_modelo.py:41` é trocada pelo L-01 (linha de melhoria: no corpus de 4 páginas e, com o real ampliado pronto, também no `dev` dele — troca de sinal, a Aagaard p30 à parte —, porque três das quatro páginas têm recortes no treino, §8b risco 10); o gabarito só recusa, nunca promove (invariante 12) | ME-02b | `tests/test_portao_por_classe.py::test_par_sintetico_que_so_cai_numa_classe` [CI]; o par de 11-09 continua recusado [local] | L-07 | — |
| M-76 | **Retreino aumentado da rede de glifos** (`scripts/treinar_aumentado.py`) como **ajuste fino**, não do zero (o treino de hoje recomeça com `SimpleCNN` nova e Adam 1e-3, `neural_trainer.py:445-448`, e a PD-16 mostrou que "a piora é da rodada de treino": `h→b`, `f7→f3`, `x→E`): parte do `6b613d…`, congela `conv1–3` e `fc1` e treina só a `fc2`; **rehearsal** — no mínimo 75% de cada lote vindo da base de hoje, estratificada por classe; **portão de não desaprender** (L-21), e `a–h` e `1–8` entram na lista do L-07; o T se recalibra (F27); uma semente só, pré-registrada; a base de hoje mais os símbolos de avaliação renderizados com fontes **disjuntas das da M-51, comparadas pelo SHA do arquivo** — **sem** recortes das páginas por construção (os livros delas são os que a M-26 recusa) —, numa pasta própria (`pasta_de_treino_aumentado()`; o treino recebe as duas pastas e as soma na carga, e nunca grava em `pasta_de_treino()`); **reproduzível**: semente em `random`, `numpy` e `torch`, `use_deterministic_algorithms(True)`, `num_workers=0`, threads fixas (hoje o `NeuralTrainer` não fixa semente nenhuma, `neural_trainer.py:100-178`), e o `model_meta.json` grava a semente, o SHA da lista de amostras e o SHA das fontes; o peso novo grava como `_candidato` e só vira o de produção com o veredito `PROMOVIDO` do portão, chamado com `avaliar(..., exigir_medida=True)` (hoje `SEM_MEDIDA` deixa o peso no lugar, `portao_do_modelo.py:21-24`; o padrão continua `False` para a janela); entra pelo L-07, pelo L-01 (linha de peso novo) e pela L-03 nos lances inexatos | ME-12 | `tests/test_treino_aumentado.py::test_fontes_disjuntas`, `::test_livro_do_corpus_fora` (mini-base de 2 classes × 20 PNG por `PYBOXEDITOR_TRAINING_DIR`), `::test_candidato_so_promove_com_medida`, `::test_ajuste_fino_congela_as_convolucoes`, `::test_rehearsal_75` [CI]; `::test_mesma_epoca_mesmo_state_dict` (marca `slow`) [CI]; o portão e a rodada [local] | L-07 (só recusa), L-21, L-01 (no corpus de 4 páginas e no `dev` do real ampliado), L-03 (no `teste` do real ampliado, pelos lances inexatos por 100 lances, com o CER de notação e as classes de símbolo como relato; o renderizado e o por construção nunca entram no L-03) | — |
| M-30 | O léxico de produção segue o idioma do livro (`idioma_do_pdf` ou a pergunta da janela, `ui/reconhecimento.py:1316`; só `en` e `pt`, um por livro): em `pt`, o Hunspell do editor (`assets/lexico/pt.hunspell.gz`, já no wheel) com os candidatos cobrindo as **flexões** (`palavras ∪ flexoes`), **`nomes=True`** (hoje `Lexicos('pt')` carrega sem nomes: `capablanca`, `kasparov` desconhecidos), os termos de xadrez em português (`fianqueto`, `zugzwang`, `en passant`) e a volta do acento entre os candidatos (`peao` → `peão`); o inglês de hoje para `en` | ME-13 | `tests/test_lexico_por_idioma.py::test_pt_com_nomes_e_termos`, `::test_volta_do_acento`, `::test_hifen_move_se` [CI]; régua externa: as 3 páginas rotuladas `manual` do Seirawan (*Xadrez Vitorioso*) e a `Box/XADREZ_BÁSICO…pg003`, n ≈ 500 palavras, com o intervalo [local] | L-17, L-01 | — |
| M-31 | A/B da configuração do Tesseract, numa **consulta só** ao `teste` (dpi, `best` e a M-32, Holm k = 3; o Sauvola na trama e o `--user-words` pequeno vão a uma PD, porque pediriam uma segunda consulta), descritas assim: **dpi declarado** (hoje ele estima 361–419 dpi para imagens de 300); **`tessdata_best`** (com o tempo como co-métrica contra os prazos da F124, 180 s por página e 30 s por faixa); **Sauvola na trama** (`thresholding_method=2`, só na região de trama); **`--user-words` pequeno** (só nomes ancorados, invariante 23, e termos de xadrez — nunca as 310 mil formas, que montam o dawg a cada chamada, nem o vocabulário tirado do próprio OCR, circular). Antes do Holm, triagem no `dev`: a variante que não muda ≥ 20 palavras **de prosa** sai sem gastar α (o `--dpi 300` muda 159 palavras na tabela da p237, 15 de notação na p34 e nenhuma de prosa: medido na rodada 19); o `tessdata_best` não está instalado, e instalá-lo é a **D-8**, com o recuo para o `fast` registrado pelo SHA; o tempo do `fast` é 0,9–1,3 s por página, com folga de mais de 100× para o prazo de 180 s | ME-14 | `scripts/medidas/medir_tesseract.py --variante` (rodada, A/B e por construção com o N4) [local] | L-03 (CER de prosa, Holm), L-15, L-01 | **agente**: 100 discordâncias da L-15 julgadas à vista |
| M-32 | A fusão escolhe a palavra da cadeia só quando **todas** as travas valem: as duas leituras casadas 1:1 com sobreposição ≥ 0,5 nos dois sentidos; ≥ 5 letras, sem figurina nem dígito; a do Tesseract fora do léxico, fora de `TERMOS_XADREZ` e não Capitalizada no meio da frase; distância de edição entre as duas ≤ 2 e ≤ ⅓ do comprimento; a da cadeia com zipf ≥ 3,5 (a régua da PD-20) e nenhum box abaixo de `CONF_MINIMA`. Antes de gastar um lugar no Holm, a **oportunidade** contada no `dev` (Tesseract errado, cadeia certa, travas satisfeitas): com menos de 10 casos, a variante sai sem gastar α | ME-14 | `tests/test_fusao_pelo_lexico.py::test_travas` [CI]; `scripts/medidas/medir_tesseract.py --variante fusao` [local] | L-03 (CER de prosa, Holm), L-15, L-01 | — |
| M-62 | **Conserto** do gatilho da trama: a segunda passada dispara por uma **densidade** de componentes miúdos por megapixel, calibrada nas 6 aberturas de lição do Yusupov contra as 105 páginas de controle do diário, com o lado escalado pelo dpi, numa função nova, `densidade_de_trama`, no módulo `core/trama.py` (que já existe, da F11, e importa só cv2 e numpy), que `livro` e `ocr_service` usam (a passada está no `OCRService`, que não importa `livro`; o `_binaria_da_trama` de `livro.py:1193` usa `BoxService.TRAMA_ALTURA_PX`, em pixels); a segunda passada captura o `TesseractSemResposta` e devolve a primeira, com WARNING `uma_vez` (hoje ela descarta a primeira e conta para o disjuntor, `livro.py:1318-1327`). É conserto, não melhoria: o corpus real a 300 dpi já dispara o gatilho de hoje, e o por construção só tem trama no N3 (sem oportunidade no L-03) — o defeito é o livro escaneado a 150 dpi, que nunca dispara | ME-14 | `tests/test_trama.py::test_gatilho_independe_do_dpi`, `::test_sem_resposta_devolve_a_primeira`, `tests/test_por_construcao.py::test_nivel_trama_dispara`, `tests/test_estrutura_pura.py::test_sem_ciclo_novo` [CI]; o estrato "trama" (as aberturas de lição do Yusupov, transcritas pelo protocolo da M-87, fora do real ampliado) [local] | conserto: zero disparos nas 105 de controle; L-01 no estrato "trama" (n = 6, reportado à parte) | — |
| M-77 | **Conserto**: a **região em negativo** (tarja preta, cabeçalho invertido) invertida antes do Tesseract de página, medida contra o que `core/negativo.py` (F10) já faz na linha, na p47 e nas 5 aberturas de lição (o por construção não tem região em negativo: sem oportunidade no L-03) | ME-14 | `tests/test_negativo_na_pagina.py` [CI]; o estrato "trama" e a p47 [local] | conserto: L-01, L-02 fora das regiões invertidas | — |
| M-85 | **Conserto**: a linha que só tem pontuação, numa região `unknown`, com o Tesseract abaixo de 0,25 e semelhança 0, sai (na p47, os `:` das linhas 67, 71 e 75 — região `unknown`, `faixa`, confiança 0,16–0,20 — são cisco da trama; teto de 3 caracteres, risco zero) | ME-14 | `tests/test_trama.py::test_linha_so_de_pontuacao_sai` [CI]; o corpus [local] | conserto: L-01 | — |
| M-37 | **Conserto** do árbitro do diagrama (veto, nunca arbitragem nova): `status()` aceito se a posição vale para **algum** lado, ou para o lado lido (44 dos 1.273 do Dvoretsky valem para um lado só, e o `w` da convenção acusaria `OPPOSITE_CHECK` em diagrama certo), com o `STATUS_IMPOSSIBLE_CHECK` (xeque duplo impossível) já do python-chess; os defeitos de xeque **só vetam**; arbitrar só dentro das top-2 da casa; e a **contagem de capturas dos peões**: para cada lado, o mínimo de capturas que o deslocamento dos peões exige (cada peão casado a uma coluna de origem distinta) ≤ as peças do adversário que faltam — o que viola vira ilustrativo, como na M-70. Medido na rodada 19 em 3.000 posições sintéticas com um erro numa casa: o `status()` pega 20,8%, com a conta da M-70 33,4%, com as capturas 40,4%, e zero falso positivo em 2.993 legais (é condição necessária: não pega estudo nem problema ortodoxo); o bispo preso atrás de peões rende pouco e fica fora. Sobre os FEN do Dvoretsky a legalidade pega pouco das trocas finas (B↔N 0,2%, Q↔R 0,1%, P↔B 1,8%), 27% das trocas de cor, da peça sumida e do peão fantasma, e 100% das K↔Q: é **veto barato**, não melhoria do FEN exato | ME-15 | `tests/test_arbitro_legal.py::test_lado_desconhecido`, `::test_arbitra_so_no_top2`, `::test_capturas_dos_peoes`, `::test_xeque_impossivel` [CI]; zero violações nos 1.273 FEN do Dvoretsky [local]; a injeção de 1 casa errada, com a detecção por tipo de troca [local]; os 346 da F8.4 se na máquina [local] | conserto: zero falso positivo no Dvoretsky e nos 346; nenhum certo perdido além dos 8 de hoje | — |
| M-70 | **Conserto** do árbitro (T-2, fere a invariante 7): **sem os dois reis**, o diagrama é **ilustrativo** direto; **sem um rei só**, promove a K apenas se p(K) da casa ≥ τ, com τ medido no por construção (M-60, no estrato de peças do livro-alvo; até a ME-02b o medir, `_PISO_DO_REI_PROMOVIDO = 0`, a regra de antes), senão ilustrativo (hoje `_arbitrar` promove a rei a casa mais barata, sem piso, `diagrama.py:1446-1455`, e os 12 rótulos do `_pontuar` não têm classe "vazia"); a conta de promoção **substitui** as duas regras do `_plausivel` (P ≤ 8, ≤ 16 peças, `diagrama_modelo.py:176-186`): por lado, P + Σ_{Q,R,N} max(0, n − inicial) + max(0, bispos claros − 1) + max(0, bispos escuros − 1) ≤ 8 (o Σ **não** inclui o bispo, senão o conta duas vezes: 7 peões com 2 bispos escuros e 1 claro, uma promoção, é válida); violação vira **ilustrativo**, nunca nova arbitragem (o problema das 8 damas e o diagrama de rota do cavalo não se "consertam"). **Ilustrativo**: as 64 casas ficam (o argmax, sem rei inventado); `AVISO_SEM_REI` (ou `AVISO_FORA_DA_CONTA`) em `avisos`; `confiavel` devolve `(False, motivo)`; o `fen=None` vem pelo porteiro de hoje (o AbbyChessCraft trata `len(casas) != 64` como erro, `abbychess/diagramas.py:360`) | ME-00e | `tests/test_arbitro_legal.py::test_sem_rei_e_ilustrativo` (`8/8/p1P5/P7/8/8/8/8` e uma ala), `::test_um_rei_so_com_piso`, `::test_tres_damas_passa`, `::test_nove_damas_ilustrativo`, `::test_dois_bispos_claros_com_oito_peoes`, `::test_64_casas_ficam`, `::test_tres_bispos_um_promovido_passa` [CI]; zero violações da conta no Dvoretsky [local] | conserto (L-01, L-02 fora dos diagramas tocados) | — |
| M-38 | O `ler` usa o quadrilátero, tirado do próprio contorno no `localizar` (o detector só roda com `boxes` vazio, `diagrama.py:1683-1685`); `_leitura_estavel_do_diagrama` redefinida sobre ele. **Antes**, o giro real dos livros medido (`livro.extrair_pagina` não endireita a página): se o p95 do giro for menor que 3°, a M-38 fecha `transferida` sem implementar | ME-16 | `tests/test_homografia.py` [CI]; varredura sintética 0°–10° no por construção de M-60 [local]; giro real dos livros [local] | L-03 (posição exata entre 4° e 10°, no `teste` do M-60) e L-19 (de 0° a 3°) | — |
| M-59 | Uma função única de figura em `core/figura_do_tabuleiro.py` — `decidir(cinza, tab, *, orientacao, legenda, cabecalho) -> DecisaoDaFigura` —, extraída de `livro._figura_do_diagrama` (`livro.py:3815`, com `_quer_coordenadas`, `_ajustar_lado_por_legalidade`, `_leitura_estavel_do_diagrama`), que importa `diagrama`, `lado_a_jogar` e `render_diagrama`, **nunca** `livro` nem `pdf_nativo` (o ciclo desfeito na PD-22 não volta); o desenho fica em cada caminho (`Figura` no `livro`, `_desenhada` no `pdf_nativo`); ~120 linhas, e três testes chamam os nomes privados de hoje (`test_f26_livro`, `test_f97_moldura_e_corpo`, `test_lado_a_jogar`). Efeito no AbbyChessCraft: `pdf_nativo.extrair` passaria a preencher o lado por legalidade (hoje `None`, `pdf_nativo.py:2368`) — grava `lado_origem="legalidade"` com a precedência da M-24, e vai à D-7 | ME-16 | `tests/test_homografia.py::test_mesma_figura_pelos_dois_caminhos` [CI]; Khenkin [local] | paridade no caminho do livro (L-02); Khenkin descritivo | — |
| M-54 | O mapa da `SkakNew-Figurine` (e `-Bold`), **montado pela tabela da própria fonte** (`fonts/SkakNew.pdf`, p. 2, no git) e escrito como literal em `pdf_nativo` (o `core` não importa `scripts/`, onde mora o `EMPRESTADOS`, `scripts/medidas/gerar_fonte_de_simbolos.py:120`), entra **antes** da entrada genérica `figurine`: `KQRBN` → peças, **`p` → ♙** (na fonte o `P` é ‖, e o `P → ♙` da `FIGURINAS_SIMPLES` está errado para ela), **`X` → `x`** (a captura: hoje sai `♗Xc3`), e os símbolos — `f ⩲`, `g ⩱`, `e ∓`, `c ±`, `h +−`, `i −+`, `j =`, `k ∞`, `b ⌓`, `F □`, `E △`, `D ⨀`, `C ↑`, `A →`, `V ⇄`, `n` compensação, `T ⨁` (U+2A01, o de `nags.py:258`, não o `⊕` U+2295), `U ○`, `O »`, `J`/`x` ✕; os sem código em `nags.py` (`a d o q r s t u y P S`) não passam como letra; letra seguida de dígito é casa, nunca NAG (`f3` não vira `⩲3`). **Na ME-00e**: a tabela tem também `G ⇗`, `H ⇔`, `I ⊞`, `L ⊥`, `M «`, `l —`, `m #`, `v ∟`, que esta lista não trazia; os sem código viram o símbolo que a fonte desenha (`P ‖`, `S >`, `y ◯`…), e por isso não entram na contagem da M-53, que conta o que fica sem tradução; o `+–`/`–+` fica com o travessão, como na `SemFig` | ME-00e | `tests/test_mapa_skaknew.py::test_tabela_da_fonte` (sobre a `fonts/SkakNew.pdf`, Regular e Bold), `::test_casa_nao_vira_nag`, `::test_captura_e_x`, `::test_peao_e_p` [CI] | conserto (nenhum PDF da base usa a SkakNew: a prova é a fixture; L-02 no Dvoretsky pela M-78) | — |
| M-71 | A minúscula de fonte "figurine" colada a um lance, que nenhum mapa traduziu, vira `glifo_de_figurina_sem_mapa` na fila | ME-08b | `tests/test_estrutura_entrega.py::test_glifo_sem_mapa_na_fila` [CI] | — | — |
| M-83 | `scripts/fila_de_suspeitas.py --motor`: o veredito **por suspeita** (hoje é por linha, `:87-99`, e a suspeita ganharia crédito pelo erro de outro token): para o lance, o trecho `[inicio:fim]` alinhado ao token da referência pelo `alinhar_tokens` — acerto se o lido ≠ referência, e "útil" se a primeira alternativa = referência; para o `diagrama_difere`, contra o FEN do gabarito (M-06, M-07), casado por IoU; na camada, o erro do livro se separa do erro do motor pelo oráculo do L-05 | ME-08b | `tests/test_fila_de_suspeitas.py::test_veredito_por_suspeita` [CI]; as 4 páginas e o Dvoretsky [local] | L-18 | **agente**, pelo protocolo da M-75, no julgamento cego |

## 7. Limiares pré-registrados

Um limiar se escreve no registro da fase **antes** de rodar a medida "depois", e nunca se
afrouxa para passar.

| Id | Limiar | Valor |
|---|---|---|
| L-01 | Sem piora de texto, no corpus real | **em contagem de erros de caractere** (`metricas.total.erros_de_caractere`), por `pioras_em_contagem(medidas, antes, classe)` em `core/rodada.py` (hoje `pioras` usa CER com tolerância 0,001, e o portão a reusa, `portao_do_modelo.py:41`); contra a rodada da base da fase **e** a da base da série, as duas dadas por `--comparar-com` (com `action="append"`), com a configuração (SHA do léxico, camada, dpi, interpretador) na identidade da base; nas **duas** configurações (sem e com léxico congelado, M-01); a `classe` vem da opção `--linha {conserto,melhoria}`; o script sai ≠ 0: **conserto** — nenhuma página ganha mais de 1 erro e o total no máximo 2; **melhoria** (inclusive o peso novo da ME-12) — nenhuma página ganha mais de 1 erro e o total não sobe |
| L-02 | Identidade | as predições gravadas (M-25) idênticas byte a byte depois de o "antes" rodado duas vezes no `HEAD` sair igual a si mesmo (medido na rodada 13: as quatro páginas saem iguais, 16/0/9/22 erros, com o torch em 6 threads); as versões gravadas iguais; **nenhuma** `PaginaExtraida.falha` (os prazos de 180 s e 30 s e o disjuntor do Tesseract, `livro.py:1297`, fazem a saída depender do relógio) e o **mesmo interpretador** (o app roda no `py -3.13` com torch 2.14, a régua no `.venv` com torch 2.10). Se ainda assim o `HEAD` não sai igual a si mesmo, o registro grava a diferença e a série para até o usuário decidir. A rodada `2026-11-25-1815` só como registro informativo (a rodada 13 reproduziu as contagens dela), nunca como prova |
| L-03 | Ganho declarado | ver "A régua do ganho" abaixo |
| L-04 | Rendimento, falso jogado e controles | a base pelo replay estrito do instrumento, no fecho da ME-00e; a fase do motor (ME-04a em diante) não reduz o **rendimento** (§5), não sobe o **falso jogado**, e o `abandonado` fica abaixo de um teto escrito com a base — **a base da ME-00e: 31,1% de A no Dvoretsky, 75,5% no Yusupov CE1, 61,6% na Nunn** (`benchmarks/estrutura/base_*.json`), e o teto é a base —, com uma amostra de 30 abandonos julgada por semente (M-75); nos controles (A) e (B) da §5, a detecção não fica abaixo da base; a fração `nao_ancorado` ÷ A se registra, com um teto escrito com a base (é o motor que decide esse balde; a base o tem em zero, e o teto escrito na ME-00e é 5% de A); como a medida é um **censo** (o Dvoretsky inteiro), a decisão é por comparação exata, sem intervalo |
| L-05 | Ligação no Dvoretsky pela camada | sobre as figuras cujo número **continua** o de antes do diagrama (232 na contagem da rodada 6; **387 na recontagem da ME-00e**, com 536 que recomeçam, 331 que começam acima e 19 sem número; a base dá `confere` em 84 delas), com um **oráculo independente**: o python-chess joga o SAN exato da camada a partir da mesma raiz — se ele chega ao diagrama e o motor diz `difere`, o erro é do motor; se nem ele chega, é do livro ou do recorte; **`confere` ≥ 95% do conjunto recontado na ME-00e** (387, isto é ≥ 368; a contagem da rodada 6 dava 232) (o piso: um motor que responde `indeciso` sempre não passa), `difere` **do motor** ≤ 2, o do livro listado à parte, e os não-`confere` repartidos por motivo; nenhuma figura que a base dá `confere` vira `difere` |
| L-06 | Correção automática por legalidade | **por classe de troca** (A sufixo, B peça, C casa; M-33), cada uma com o limite inferior de Clopper-Pearson **unilateral** da precisão ≥ 0,95, com o α/m da série repartido por Bonferroni entre as classes (com 3 classes, 115 casos sem erro cada; com as 3 e o redesenho da L-14, 121; com 1 erro, 159), no por construção; ≥ 10 casos reais no gabarito por classe, todos certos; o denominador é **toda** troca proposta da classe, inclusive a que estraga um lance certo, e **não** inclui a canonização; a cobertura (trocas ÷ lances ilegais) junto. A classe que não passa fica em `propor` |
| L-07 | Portão por classe | lista fechada de classes de símbolo (as figurinas, os NAGs da barra rápida, `x + # =`) **e as de lance** (`a–h`, `1–8`, as que quebraram no peso recusado de 11-09), com a régua dita classe a classe — **real** (camada, M-03) quando a camada tem amostra, **renderizada** (M-51) quando não; por classe, **McNemar exato unilateral** sobre os mesmos recortes nos dois pesos (pareado), com Holm sobre os p-valores da lista; recusa quando alguma classe piora com p ajustado < 0,05; n mínimo **calculado com α/K e o erro de base de cada classe** e registrado na ME-02b (com Holm numa lista de ~30 classes, os 80% contra +5 pontos pedem ~400 casos por classe com erro de base de 2% e ~600 com 5%: com n = 200 o poder fica entre 0,05 e 0,31, medido na rodada 20); abaixo disso, a classe se reporta com o "efeito mínimo detectável" dela, e não bloqueia sozinha |
| L-08 | Função por caminho | o baseline é a regra de hoje da camada (`_abre_paragrafo` pelo negrito), não o trivial (que prevê 2 das 9 funções e fica em ≤ 0,22); macro-F1 só sobre as classes com suporte ≥ 5, e as outras reportadas com o suporte; passa quando o limite inferior do Δ pareado por bootstrap sobre exemplos é > 0 |
| L-09 | Calibração dos níveis do por construção | os níveis se **calibram nas 13 páginas rotuladas** (`Box/`) e a L-09 se **confere só nas 4 do corpus** (nunca nas mesmas): CER do nível mais leve ≤ CER do corpus real ≤ CER do mais pesado, em prosa e em notação, **e** os 10 pares de confusão mais frequentes no real estão entre os 20 primeiros do nível que casa com ele. **Medida na ME-02a: não passou** (onze das doze rotuladas acima do nível mais leve; a notação do real abaixo do N0), e as rotuladas estão no treino (de 95% a 99% dos recortes com a impressão do coletor igual à de um recorte da base): a calibração compara o corpus com páginas que a rede decorou. Descritiva desde a v2.1 |
| L-10 | Validade preditiva do por construção | (a) o peso `2026-11-09_recusado` (`1a5300…`) contra o de produção (`6b613d…`): o intervalo de 95% da notação exclui o zero no sentido da piora; (b) controle A/A: `6b613d…` contra ele mesmo com outra semente de degradação, com o intervalo incluindo o zero; (c) um terceiro par só se medido primeiro no real, com o resultado registrado antes. (O peso da "base inteira" da PD-16 não existe em disco — o `b7e9c5e` não o guardou —, retreiná-lo não daria o mesmo peso, e o veredito dele foi empate só no total: na notação piorou). **Medida na ME-02a: não passou** — no `dev`, o recusado sai melhor na notação, Δ −0,25 pp [−0,42; −0,09], e o A/A inclui o zero. Descritiva desde a v2.1; o par se mede de novo no `dev` do real ampliado (L-03, item 2) |
| L-11 | Verdade da camada | ≤ 1 discrepância a cada 1.000 caracteres nas 20 páginas auditadas; senão se corrige o extrator antes de medir qualquer coisa |
| L-14 | Redesenho do diagrama confirmado | limite inferior de Clopper-Pearson unilateral da precisão ≥ 0,95, no **mesmo Bonferroni da L-06** (com as 3 classes de troca e o redesenho, 4 hipóteses: 121 casos sem erro), no por construção (M-60, no estrato de peças do livro-alvo, com a leitura reprovada pelo porteiro como população), **e** ≥ 10 casos reais (os 346 da F8.4 ou o Yusupov), todos certos — como a M-58 tem teto de 8 em 346, o redesenho é **esperado em `propor`** |
| L-15 | Régua secundária real da prosa | a discordância por palavra Tesseract × camada ClearScan no Yusupov "editable" inteiro (a PD-14 mostrou que a palavra da camada é boa onde se alinha), com 100 discordâncias julgadas à vista, e as famílias A e D do `medir_prosa.py` (a E, "fora do dicionário", não: é circular com `--user-words` e com a M-32); a variante não piora as famílias A e D, e a discordância julgada **cai**, com intervalo pareado (julgamento cego ao braço, M-75) |
| L-16 | Orçamento do motor | em `propor`: ≤ 10% do tempo do `pdf_nativo.extrair` no Dvoretsky (≤ 5,3 s, sobre os 53 s de hoje) e ≤ 1% do OCR no Yusupov; pico de memória extra ≤ 150 MB; as `candidatas` ≤ 10 MB por milhão de caracteres; o registro grava a taxa de falha do replay e quantas posições candidatas houve em cada empate (medido na rodada 16: `parse_san` + `push` + `copy(stack=False)` custa 20 µs por lance, ~1 s no Dvoretsky; com o PGN, 1,7 s) |
| L-17 | Ganho por palavra em régua real pequena (ME-13) | McNemar exato pareado por palavra na régua externa em português, com α = 0,05 (régua própria, fora do `teste` e do α/m: pede ≥ 6 palavras consertadas e nenhuma quebrada), e ≥ 10% de redução relativa de palavras erradas; não depende da ME-02a (a regra "a régua não decide" não vale para ela); a lista de termos de xadrez da M-30 é congelada por SHA **antes** de rodar a régua |
| L-18 | A recomendação da D-4 (ligar o motor em `propor`), **por caminho e por código** | (a) **precisão**: o limite inferior de Wilson a 95% ≥ 0,80, com ≥ 30 suspeitas `aponta_erro` julgadas às cegas (M-75), sorteadas da **população dos livros inteiros** (Yusupov, Nunn), e o código com n < 30 sai "não medido", não "falha" — e antes ≥ 0,90 no `dev` do por construção (sem gastar o `teste`); (b) **recall incremental**: os erros **de notação** que a fila de hoje deixa passar se recontam no `HEAD` da ME-00a (os 11 de `REVISAO_MODOS_OCR.md:323-335` são quase todos prosa e cisco, e o motor alcançaria 1 ou 2 deles), o teto do motor se calcula antes, e a regra é relativa a esse teto — o motor aponta ≥ metade do que pode alcançar, com o intervalo; com teto abaixo de 3, o (b) é descritivo; (c) **custo**: ≤ +1 item por página na média e p95 ≤ 3 — na camada, ≤ 0,2 item por página, porque lá a fila nasce do zero (`ui/exportacao.py:240-244`) —, e zero itens novos no Xadrez Básico (L-12); (d) **execução**: L-16 e zero "motor falhou" no Dvoretsky, no Yusupov e na Nunn. Recomenda-se ligar se (a)–(d) passam; o código que falha (a) sai da fila e fica só no relatório — a D-4 vale código a código |
| L-19 | Não inferioridade | com δ declarado antes: na ME-16, o limite inferior do Δ da posição exata de 0° a 3° > −1 ponto; na ME-06, o macro-F1 nos 10 exemplos trancados da M-74 > −0,05 contra o da ME-04a |
| L-20 | Diagramas por construção | o FEN exato da produção nos diagramas por construção (M-60), por estrato de peças, dentro do intervalo de 95% do FEN exato dos 346 reais da F8.4 (se na máquina; senão descritivo) |
| L-21 | Não desaprender (ME-12) | acordo ≥ 99,5% do peso candidato com o de produção nas 13 páginas rotuladas, fora das classes de símbolo |
| L-13 | Validade do renderizado | só para as classes com recall ≥ 0,90 ou n ≥ 800 na camada (com n = 400 e recall 0,80 a meia-largura é 5,5 pontos: a equivalência seria inalcançável), **equivalência**: o intervalo de 95% da diferença de recall (renderizado − real) inteiro dentro de ±5 pontos (pede ~400 por lado), ou a razão das taxas de erro com intervalo dentro de [0,5; 2]; a classe fora disso não usa o renderizado no portão. Que a validade medida em `Δ ⨀ +– ! ?` se transfira a `± ⩲ □` é **suposição**, escrita no registro |
| L-12 | Descritiva reconhecida | **na ME-03b, por token**: ≥ 95% dos tokens descritivos anotados reconhecidos no Xadrez Básico (a página anotada, D-1), e ≤ 1% dos lances achados com o marcador de descritiva no Dvoretsky, no Nunn e no Yusupov; **na ME-04a**, o que depende da partida: nenhuma `lance_ilegal` no Xadrez Básico e ≤ 1% dos lances achados em partida `descritiva` nos três algébricos (o `sem_posicao` não conta: é fragmento, não descritiva) |
| L-22 | A transcrição do agente (M-87) | nas **páginas de verdade conhecida** — 10 do Dvoretsky, sorteadas no `dev` do por construção e repartidas entre N0, N1 e N4_150 (a verdade da camada, que passou a L-11; o N4_134 saiu na v2.3, porque a degradação dele apaga a barra do `e` e a verdade deixa de estar na imagem), e até 6 rotuladas **promovidas** de `Box/`, nenhuma delas de uma validação já contada (a verdade do `.box` do usuário, comparada sem espaço, linha a linha), duas vezes: como estão e reamostradas a 150 dpi e binarizadas (por sessões que não viram a nítida); escolhidas para dar n ≥ 300 por família —, a transcrição adjudicada, com a marca `⟦?⟧` **contada como discordância**, discorda da verdade em **≤ 1 caractere a cada 1.000** no total; **por família** (letra, algarismo, figurina, sinal de avaliação, pontuação, caixa e espaço — o espaço só no Dvoretsky: o `.box` não o tem), o limite superior de Clopper-Pearson a 95% da discordância fica ≤ 1/10 da taxa de erro do braço de produção nessa família no `dev` (a régua decide por 10%), conferido quando o `dev` está lido. **O viés entre os braços**: os dois pesos do par de 11-09 lidos nas páginas de validação, e o Δ entre eles contado duas vezes, com a verdade do agente e com a conhecida — a diferença entre os dois Δ ≤ 2 erros, e os erros da verdade do agente que coincidem com o erro de algum braço ≤ 0,2 a cada 1.000 (as confusões `⨀→O`, `0→O` e `=→:` do Dvoretsky, que inverteram a L-10, são o caso). **Os pares de confusão** (`±/⩲`, `∓/⩱`, `♔/♕`, `♗/♘`, `⨀/O`): ≥ 30 casos de cada lado, compostos nas fontes da M-51 a 150 dpi em 1 bit e lidos pelo protocolo; validam o leitor e nunca viram régua de ganho; o par que não passa (o limite da família) se junta numa classe só na métrica, e o NAG-F1 dele fica "não medido". A família que não passa sai da métrica primária das fases que a contam ("não medida" no registro); o total ou o viés que não passa **para a fase**. Antes, o **piloto** (2 páginas, uma de cada verdade): acima de 5 a cada 1.000, a fase para sem a validação cheia. A discordância bruta (antes da adjudicação) e a adjudicada se registram as duas, com as marcas por família, e a que a adjudicação atribui à verdade (o `.box` errado) se lista à parte. **A auditoria cega da verdade** (v2.2, pela decisão do usuário de 2026-12-08: só os erros do `.box` da Kasparov p13 davam 3,8 a cada 1.000 no piloto): cada ladrilho em que a transcrição adjudicada difere da verdade, sem marca de dúvida, vai a uma sessão nova que vê a imagem nítida (a página no maior pixel que há) e as duas leituras em ordem sorteada, sem a autoria, misturado a **canários** — ladrilhos em que as duas concordam, com uma confusão plantada numa das leituras, no mínimo 10 por página e tantos quanto os casos reais; a sessão que erra um canário não tira nada da verdade, e, com todos certos, o caso em que ela escolhe a leitura da transcrição sai da verdade e se lista à parte (`real_ampliado.py --auditoria`). O ≤ 1 a cada 1.000 se confere contra a verdade auditada, e a conta contra a crua se registra ao lado. A rotulada cujo `.box` escreve a figurina com a letra da peça (convenção do rótulo, decidida pela própria verdade antes de ler) conta a figurina e a letra juntas, nos dois lados |
| L-23 | O real ampliado fora do treino e do tamanho que decide (M-86) | **(a) fora do treino, por página**: ≤ 1% dos recortes da página (os boxes do OpenCV) com a impressão do coletor (`coleta._impressao`, os 32×32 que a rede recebe) igual à de algum recorte da base de treino **ou das quarentenas** (`revisao_*`), tomada a **máxima** entre 150, 200 e 300 dpi e entre a caixa e ela deslocada de ±1 px; ≥ 10 páginas examinadas por livro antes do sorteio (o livro com alguma acima de 1% é parcialmente visto, M-86); a régua só vale se separa os dois controles, medidos antes do sorteio com os mesmos boxes do OpenCV — 6 rotuladas **promovidas** de `Box/` (vistas: mediana > 20%) e 6 páginas do Dvoretsky em N4_150 (não vistas: todas < 1%) —, e a Kasparov p20 (digitalizada, rotulada e não promovida: 1,0–1,06% na medida de 2026-12-07) se relata ao lado; a (a) se reconfere contra a base vigente a cada consulta ao `teste`, e contra a lista de amostras do treino da ME-12; **(b) tamanho**: projetado pelo `dev` (o mesmo tamanho e a mesma estratificação do `teste`), o `teste` tem ≥ 150 erros do braço de produção no domínio da métrica primária de cada fase que decide nele (§7b); senão, lotes de 2 páginas por família, ou um livro elegível a mais, até 10 por família. Cada domínio registra o **efeito mínimo detectável** projetado, MDE ≈ 3,5·√(D·d) erros líquidos — D os erros discordantes entre os braços (no pior caso, os do braço de produção), d o efeito de desenho por página medido no `dev`, e 3,5 a soma dos z de α/6 bilateral e de 80% de poder —, escrito antes de a fase dele medir; a 5c o usa. Só a contagem do braço de produção no `dev` decide o tamanho, nunca um efeito |

**A régua do ganho (L-03).**

1. **O conjunto** (ME-02c, desde a v2.1): o **real ampliado** (M-86) — páginas digitalizadas dos livros
   do usuário, fora do treino (L-23 (a)), sorteadas dentro do miolo de cada livro, o mesmo número por
   família tipográfica, e transcritas pelo protocolo da M-87 (L-22); dividido **por página dentro do
   livro** — a exceção à invariante 13, escrita na M-86 e no item 6 — em `dev` (semente pública, livre)
   e `teste` (pelo HMAC do sal, a ≥ 20 páginas do `dev`; trancado: cada fase o roda uma vez, no fim). Ajuste de regra só no `dev`. O corpus por
   construção da ME-02a (150 páginas do Dvoretsky, cinco níveis, `dev` e `teste` por capítulo) fica
   **descritivo**: L-09 e L-10 não passaram. Ele segue sendo a régua da L-06 e da L-14 (a precisão de
   uma troca contra a verdade da camada, com os casos reais ao lado) e do portão da L-07 (que só
   recusa), e não decide ganho nenhum.
1b. **O teste se gasta.** São m = 6 fases de melhoria a consultá-lo (ME-10, ME-11a, ME-11b, ME-12,
   ME-14 e ME-16; a ME-13 tem régua própria, o L-17, e os consertos não o consultam; a ME-16 fechou
   sem consultá-lo, com a M-38 `transferida`, e a vaga dela fica sem uso — o α/6 não se afrouxa): cada uma usa
   α/m (com todas nulas, α = 0,05 por fase daria ~26% de chance de um falso ganho na série); **m conta
   consultas, não fases**: cada fase faz uma só (a ME-14 mede dpi, `best` e M-32 juntas, Holm k = 3;
   o Sauvola e o user-words, que pediriam uma segunda, vão a uma PD); o M-60 ganharia um `teste` por
   semente para a ME-16, que fechou sem ele; o manifesto do real ampliado tem o contador `consultas_ao_teste`, um só para a
   série (o do `conjunto.json` do por construção fica congelado em 0), e o `--teste` de
   `real_ampliado.py` recusa a consulta m + 1; quem implementa vê só o bit passa/não e a estimativa
   pontual — o intervalo e o detalhe por página ficam selados até o fim da série (o espírito do
   Thresholdout) — o `--teste` grava no registro só o bit, a estimativa pontual e o SHA-256 do JSON
   completo, que fica, com a rodada do `teste`, em `pasta_das_rodadas()/selado/`, fora do git; a
   L-23 (a) se reconfere contra a base vigente a cada consulta; as páginas do `teste` saem do HMAC do
   sal (o molde da ME-01: o sal e a chave com quem não implementa, M-86) e se transcrevem em sessões
   anotadoras, distintas da que implementa (M-87); a ME-18 abre o selo e confere os hashes; variante recusada no `teste`
   não volta a ele; semente nova não faz teste fresco (o texto é o mesmo), nem transcrição nova.
2. **A validade, antes de decidir qualquer coisa** (ME-02c): L-22 (a transcrição) e L-23 (fora do
   treino e o tamanho). O real ampliado não pede validade preditiva: ele é a população da decisão, no
   escopo do item 6, e não um substituto dela — o que a L-09 e a L-10 pediam do por construção, e que
   ele não passou na ME-02a. O par de 11-09 (`1a5300…` contra `6b613d…`) se mede no `dev`, descritivo:
   o corpus de 4 páginas (três delas com recortes no treino) e o por construção deram sinais opostos na
   notação, e o registro diz qual dos dois se repete no real ampliado. Pré-registrado: se o peso
   recusado sair de novo melhor no `dev` (troca de sinal, p < 0,05), abre-se uma PD sobre o portão
   da M-34. Se a L-22 não passa, a ME-02c
   para e vai ao usuário; sem real ampliado, as melhorias fecham "recusada: a régua não decide".
3. **A estatística**: a métrica primária da fase (§7b), escrita antes. **Decide um teste de
   aleatorização pareado por página**: a diferença de erros de cada página entre os dois braços (o
   denominador — as **oportunidades do domínio da métrica primária**: caracteres de prosa, lances,
   tokens de NAG, diagramas, dito na §7b — é o mesmo nos dois, porque a verdade é a mesma), o sinal
   trocado ao acaso por página, 100.000 permutações, bilateral a α/6, semente registrada; ganho quando
   o p fica abaixo de α/6 **e** a redução relativa de erros, na estimativa pontual, é ≥ 10%. O
   bootstrap pareado por página (B = 10.000) dá só o intervalo descritivo: com 3 a 5 páginas por
   estrato ele subestima a variância (na simulação da rodada 22, 8,3% de falso ganho a α/6 com 3
   páginas por livro, contra 0,45–0,7% da troca de sinal).
4. **Várias variantes numa fase** (ME-11b, ME-14): Holm-Bonferroni dentro da fase, com o
   número de variantes e a ordem escritos antes da primeira medida.
5. **E no corpus de 4 páginas**: L-01 (a linha de melhoria: o total não sobe).
5b. **Prosa** (ME-14, M-32, M-77): o domínio conta só os livros em inglês (o Tesseract de produção
   lê com o `eng`; o português se reporta à parte, e o pareto dele se reconta depois da ME-13); o sinal
   do ganho se repete em **≥ 2 livros de família tipográfica diferente** do real ampliado, no `teste`,
   reportados à parte (a direção, sem α próprio).
5c. **Triagem**: toda variante da Onda 4 conta a **oportunidade** no `dev` antes de gastar α (casos
   em que ela pode mudar a saída); com menos de 10, sai sem entrar no Holm; e a variante cuja
   oportunidade projetada no `teste` fica abaixo do **efeito mínimo detectável** do domínio (L-23 (b))
   **não pode passar** no L-03 em princípio: vira conserto, se prova um defeito, ou a fase fecha
   `fechada: recusada`, "sem poder no real ampliado", sem consultar o `teste` (a vaga fica sem uso, e o
   α/6 não se afrouxa). O teto medido na rodada 19 sobre os 47
   erros de hoje: ME-10 ≤ 8 (as trocas de letra nos lances); ME-12 no domínio dela, as classes de
   símbolo, medido na ME-02a (as trocas de letra não são o domínio dela); ME-11a e ME-16, os tetos
   medidos na ME-02a antes de gastar α; ME-11b 0 no real (nenhum erro
   de hoje é sufixo NAG; decide no `teste` do real ampliado); ME-13 0 no corpus (todo em inglês; decide no
   L-17); M-31 (dpi) 0; M-32 0 (nenhum erro de 5 letras ou mais); M-62 0 e M-77 ≤ 2 (consertos). Desde a v2.1, as oportunidades e os tetos se recontam no `dev` do real ampliado, no fecho da ME-02c, e o pareto por causa dele ordena as variantes, no lugar do da ME-02a; o da ME-12 se reconta em lances inexatos por 100 lances.
6. **O escopo dito**: "nos livros do real ampliado, digitalizados como estão, sem notação
   descritiva e sem diagrama" (os livros e as páginas do manifesto, de poucas casas editoriais), nunca
   "em livros". É por isso que a divisão por página dentro do livro, exceção à invariante 13, vale aqui:
   a decisão é sobre estes livros, e o `dev` ajusta regra, não peso.

**§7b. A matriz de decisão** (uma linha por fase que decide alguma coisa; as de identidade decidem
por L-02 e as de conserto por L-01 da linha de conserto, sem consultar o `teste`; desde a v2.1, o
`teste` é o do real ampliado, ME-02c):

| Fase | Classe | Domínio (denominador) | Decide | Corpus | Consultas ao `teste` | α |
|---|---|---|---|---|---|---|
| ME-04a | estrutura | lances achados menos os não ancorados | L-04 (rendimento, falso jogado, controles) | real e camada | 0 | IC 95% |
| ME-05b | estrutura | as 387 figuras que continuam (232 antes da recontagem da ME-00e) | L-05 (com o piso) | camada do Dvoretsky | 0 | — |
| ME-06 | estrutura | exemplos trancados da M-74 | L-19 | gabarito do agente | 0 | bootstrap |
| ME-08b | entrega | suspeitas `aponta_erro` | L-18 | livros inteiros | 0 | Wilson 95% |
| ME-10 | melhoria | trocas propostas, por classe | L-06, L-14 | por construção (L-06, L-14) e os casos reais do `teste` do real ampliado, com a verdade da leitura sem contexto (M-87) | 1 (a consulta única abre o `teste` do por construção e o do real ampliado, e conta uma vez no contador da série) | α/6, Bonferroni entre as classes |
| ME-11a | melhoria | tokens de NAG | L-03 | `teste` do real ampliado | 1 | α/6 |
| ME-11b | melhoria | tokens de NAG | L-03, Holm k = 2 | `teste` do real ampliado | 1 | α/6 |
| ME-12 | melhoria | lances inexatos por 100 lances (os tokens da régua, estratos ancorado e figurina, com o sufixo, depois das equivalências da §4.6d (c); o CER de notação e o NAG-F1 por sinal como relato) | L-03, L-07 (só recusa, no por construção), L-21, e a L-01 também no `dev` do real ampliado (troca de sinal; a Aagaard p30 à parte) | `teste` do real ampliado | 1 | α/6 |
| ME-13 | melhoria, régua própria | palavras da régua externa | L-17 | externo em português | 0 | 0,05 |
| ME-14 | melhoria | caracteres de prosa dos livros em inglês (o português à parte, 5b) | L-03, Holm k = 3, L-15, 5b | `teste` do real ampliado, ≥ 2 livros (5b) | 1 | α/6 |
| ME-16 | melhoria | diagramas de 4° a 10° | L-03, L-19 | `teste` do M-60 | 0 (fechou com a M-38 `transferida`) | — |
| ME-06b | estrutura | gabarito do usuário | L-08 | D-1 | 0 | bootstrap |

Os números de base, com o universo: 47 erros de caractere no corpus real (16 + 0 + 9 + 22, todas as
regiões); 23 de 34 erros de **notação** apontados pela fila de hoje (outro universo); 1.273 FEN do
Dvoretsky pela camada; 232 das 1.250 figuras com lance numerado depois (o "~18%" é esse teto de
`confere`, não os ~18% de lances corrompidos que seguem legais, do controle (A)); os do real ampliado se contam no fecho da ME-02c.

**Duas classes de mudança de leitura.** **Conserto** é a mudança que tira um defeito provado —
viola uma invariante, destrói texto certo, ou sai errado em silêncio: M-54, M-56, M-61, M-70, M-37,
M-62, M-77, M-79, M-85. Entra
por teste, controle negativo (quando há), L-01 e L-02 fora do que ela toca; **não** precisa de
L-03. **Melhoria** é o resto da Onda 4, e entra pelo L-03, no `teste` do real ampliado (ME-02c; na
v2.0 era o por construção, que não passou L-09 e L-10 na ME-02a e ficou descritivo). Se a ME-02c
não passa a L-22, as melhorias fecham "recusada: a régua não decide" e vão à
`ROADMAP_PENDENCIAS.md` — **menos** a ME-10 (decide pela L-06 no por construção e nos casos reais) e
a ME-13 (decide pela L-17, régua própria); os consertos não dependem disso.

**Sem efeito mensurável.** Melhoria que passa L-01 e não alcança L-03 **não entra**; o
registro guarda os números e a edição sai — salvo se for pré-requisito de outra fase, e aí o
registro diz qual.

## 8. Invariantes e termos novos (para o `CONTEXT.md`)

| Texto | Fase que a torna verdade |
|---|---|
| **21.** Um lance é `jogado_lido` só se o texto lido, sem troca, é legal na posição do nó pai. Um `proposto` vem de uma candidata observada ou de uma troca de um caractere da tabela da M-21, entra na árvore só em `aplicar`, com a leitura anterior guardada como alternativa. Nada se insere sem um box lido; a legalidade nunca cria lance, peça nem casa (amplia a 7). | ME-04a |
| **22.** Marca de estrutura não muda o texto: o modo `marcar` sai, byte a byte, igual ao `desligado`. | ME-04c |
| **23.** Campo de cabeçalho de partida tem âncora no texto do livro; sem evidência, fica vazio; o lido pelo OCR só vai ao cabeçalho do PGN depois de confirmado. | ME-06 (âncora), ME-09 (PGN) |
| **24.** A estrutura é derivada: recalcula-se do livro; o que persiste é a decisão humana sobre ela. | ME-04c |
| **25.** A posição de uma partida nunca é inventada: vem da posição inicial depois de um delimitador, de um diagrama lido (`posicao_de_partida`) ou do replay; lado, roque e en passant sem evidência ficam marcados ou indecisos, nunca por convenção; NAG que depende do lado só existe com replay. | ME-04a |
| **26.** Conservação: todo token de um item de notação **ou de um título com lance** vai a exatamente um destino — nó, NAG, comentário, marca, rótulo ou resultado —; a estrutura não apaga texto. | ME-04a |
| Termos **Lances achados**, **Corpus por construção** | ME-00c, ME-02a |
| Termo **Real ampliado** | ME-02c |
| **Exceção à 13** (escrita junto dela): o real ampliado divide `dev` e `teste` por página dentro do livro, a ≥ 20 páginas uma da outra (ou em capítulos distintos), e nenhuma lista, léxico ou regra se tira do texto do `dev`; o escopo da decisão são estes livros (L-03 item 6). | ME-02c |
| Termos **Estrutura do livro**, **Marca de estrutura** (a `funcao`, distinta do `papel`) | ME-04c |
| Termo **Ligação de diagrama** | ME-05b |

**Definições para o glossário do `CONTEXT.md`:**

- **Estrutura do livro**: as partidas como árvores de lances, com variantes, comentários, NAGs e
  resultado; a ligação de cada diagrama; a função de cada parágrafo; os pares exercício ↔ solução; e
  as suspeitas. É derivada do texto e recalculada, nunca gravada como verdade.
- **Ligação de diagrama**: o par entre uma figura e o nó da árvore cuja posição **depois** do lance é a
  do diagrama (partida, caminho, meio-lance), com um veredito; o lado a jogar é o do lance seguinte.
- **Marca de estrutura**: a função de xadrez de um parágrafo, com sinal e confiança; distinta do
  `papel` do IR, que tem precedência; nunca muda o texto.
- **Lances achados**: os tokens de lance dos estratos ancorado e figurina, o denominador do
  rendimento; cada um cai num balde só.
- **Corpus por construção**: páginas compostas e degradadas pelo programa com um texto e um FEN
  conhecidos, para medir o que o real não tem em quantidade; nunca substitui nem contamina o holdout
  real (invariante 12). Descritivo desde a ME-02a: não passou a validade (L-09, L-10).
- **Real ampliado**: páginas digitalizadas dos livros do usuário, fora do treino, transcritas por duas
  sessões de agente cegas ao OCR, uma delas sem contexto de partida, e validadas em páginas de verdade conhecida (L-22); a régua do ganho
  (L-03) desde a v2.1. Distinto do corpus real de 4 páginas, que segura o "sem piora" (L-01).

## 8b. Riscos aceitos

A série os aceita conscientemente; cada um está mitigado onde dá, e o resto fica escrito aqui:

1. O corpus por construção é **um livro só** (o Dvoretsky, fonte Merida) e **não passou** a validade
   (L-09, L-10) na ME-02a: desde a v2.1 ele só descreve, e só a L-06, a L-14 e o portão da L-07 (que só
   recusa) o usam — a precisão de uma troca medida nos erros dele pode não ser a dos erros reais, e os
   casos reais do L-06 ficam ao lado.
2. O `teste` é reusado em série, com a estimativa pontual visível; o erro da série fica em ~0,10
   (α/6 × 6, mais os 0,05 próprios da L-17). No real ampliado, se o sal e a chave ficam na máquina de
   quem implementa (a primeira sessão anotadora os gera, M-86), a cegueira ao `teste` é só de
   procedimento.
3. Falta poder estatístico: "recusada" muitas vezes quererá dizer "não detectado", não "sem efeito".
4. As duas anotações do agente (M-75) são correlacionadas, e o κ pode sair inflado; o usuário confere
   só 4 páginas.
5. O portão por classe (L-07) é cego a regressão nas classes raras (`± ⩲ ⩱ ∓ □`): elas ficam fora do
   portão e do treino da ME-12 até a amostra chegar ao n da L-07.
6. A identidade (L-02) vale numa máquina e num interpretador só.
7. 58% da base de treino tem proveniência desconhecida.
8. A verdade do real ampliado é do agente (M-87): o erro que as duas transcrições cometem juntas e que
   nenhum leitor independente contesta fica na verdade, e favorece o braço que erra do mesmo jeito. A
   L-22 o mede — o Δ do par de 11-09 com a verdade do agente e com a conhecida, e as coincidências entre
   o erro da verdade e o de um braço — em páginas de verdade conhecida que não são as do real ampliado
   (o Dvoretsky renderizado e degradado, as rotuladas também a 150 dpi em 1 bit), e a transferência
   segue suposição. O agente sabe xadrez e tende a pôr a peça plausível: a leitura sem contexto
   (§4.6d (e)) é a mitigação, e só ela dá a verdade do L-06 real.
9. O real ampliado é pequeno e de poucas casas editoriais: das sete obras sem página no treino, seis
   são da Quality Chess — cinco delas volumes do mesmo curso do Yusupov, e a rede treinou na letra da
   editora — e a outra família é um livro só, o Rubinstein; o Seirawan, parcialmente visto, só descreve,
   e o Darcy Lima, único português com figurinas, cai na L-23 (a). (A v2.1 contava o *Attacking Manual I*,
   que está no treino, coletado a 200 dpi: a medida de 2026-12-07 só olhou a 300.) O efeito mínimo detectável é ≈ 3,5·√(D·d) erros líquidos (D os discordantes, d o
   efeito de desenho por página): pela Aagaard p30 (por página, ~11 erros de notação, ~5 de prosa e ~2
   de NAG), 15 a 20 páginas no `teste` dão ~170–220, ~75–100 e ~30–40 erros, e a prosa e o NAG não
   chegam aos 150. Nesses domínios a 5c tende a fechar as fases "sem poder" (a ME-11a e a ME-11b,
   provavelmente); a regra por família da L-22 tende a deixar "não medidas" as famílias raras; e
   "recusada" segue querendo dizer "não detectado" (risco 3). O escopo é o dos livros do manifesto.
10. Três das quatro páginas do corpus real têm recortes na base de treino (a 300 dpi — a resolução em
   que a rodada do corpus lê os PDFs —, a impressão do coletor igual em 48% dos recortes da Nunn p237,
   45% da Yusupov p34 e 20% da p47; 0% na Aagaard p30): a L-01 vê os mesmos recortes que estão na base,
   o "sem piora" favorece o peso que as decorou, e um peso novo (ME-12) que esquece um recorte decorado
   perde nela sem ler pior. Para mudança de regra a L-01 fica como está (os dois braços usam o mesmo
   peso); para peso novo (ME-12, M-34) ela se mede também no `dev` do real ampliado, com a Aagaard p30
   à parte, e o registro da ME-12 reporta a L-01 por página com essa ressalva.

## 9. Decisões que são do usuário

- **D-1.** Conferir contra o livro impresso as referências das 4 páginas (três sem
  conferência) e o par `±`/`⩲` da Aagaard p30; anotar e conferir o gabarito de estrutura
  (M-07); a página do Xadrez Básico anotada
  (M-12); o `.json` com os 2 FEN do corpus real (M-06); e, se puder, conferir ≥ 4 páginas do real
  ampliado (M-87). Espera: ME-00c (só o `.json` da M-06), ME-01 inteira, ME-03b (a página anotada da
  M-12), ME-06 (M-28, L-08). A ME-13 **não** espera: a régua externa dela já existe (rodada 7). Desde
  a v2.1, a ME-10 e a ME-14 também não: os casos reais do L-06 saem do `teste` do real ampliado, e as
  aberturas de lição p9, 19, 29, 37 e 57 do Yusupov (que, com a p47, dão as 6 páginas do estrato
  "trama" da M-62) se transcrevem pelo protocolo da M-87, fora do real ampliado (o *Chess Evolution 1*
  está no treino); a ME-02c usa a conferência se houver, sem esperar por ela.
- **D-2.** Se páginas novas do gabarito podem guardar o texto no repositório (as 4 atuais já
  guardam) ou só funções, FEN e hash. Espera: ME-01. O real ampliado não espera: a referência dele
  fica fora do git, com o SHA no manifesto (M-86).
- **D-3.** Se o modo `aplicar` (correção automática) entra em algum caso, mesmo passando o L-06.
  Espera: ME-10; com "não", a ME-10 fecha "recusada pelo usuário" e o modo fica em `propor`.
- **D-4.** Se o motor sai ligado (`propor`) por padrão na janela, perguntada no fecho da ME-08b com o
  L-18 (código a código). Sem resposta, fica `desligado` e a pergunta vai a uma PD. **Decidida em
  2026-12-07** (fecho da ME-08b): `propor` por padrão, com só o `lado_sugerido` das páginas lidas pelo OCR
  na fila (`CODIGOS_NA_FILA`); os outros códigos ficam no relatório. O `lado_sugerido` não passou o L-18:
  é decisão do usuário contra a medida, registrada no roadmap.
- **D-6.** Se o projeto pode baixar PGN público das partidas que os livros comentam, como gabarito
  da linha principal (só cabeçalho e lances; nada do texto do livro). Sem ela, a árvore só se mede
  no gabarito da D-1. Espera: nenhuma fase; amplia a ME-01.
- **D-7.** O que fazer quando uma fase **muda a leitura de propósito** e altera o golden do
  AbbyChessCraft (que não se regrava daqui; a regra "suíte dele vermelha → sem merge" travaria a
  ME-11a, a ME-15 e a ME-16), por fase: **(a) propaga** — o merge acontece com as falhas novas
  declaradas (nodeid, antes e depois), a base dele passa a ser "base + declaradas", e o usuário
  regrava lá, num commit dele (pelo `--atualizar-golden` dele, `conftest.py:283`); falha declarada
  não conta para a regra de parada; **(b) só no PyBoxEditor** — um parâmetro só por nome, com o
  padrão antigo, na função pública (`diagrama.ler(..., arbitro="hoje")`), e só `livro` e
  `pdf_nativo` passam o valor novo. Espera: ME-11a, ME-12, ME-15, ME-16 (e a M-59).
- **D-8.** Se o `tessdata_best` pode ser instalado na pasta do Tesseract do usuário (modelo de
  terceiros; a CI e o wheel não o terão), com o recuo para o `fast` registrado pelo SHA. Espera:
  ME-14 (só a variante `best`).
- **D-5.** Se o IR passa a emitir `chess_sequence` (E-6): pede o gate validando pela partida
  (`[FEN]` e caminho), a prioridade da fila e o peso da amostra ativa medidos de novo. Fora
  desta série; vai à `ROADMAP_PENDENCIAS.md` na ME-18.

Candidatas sem requisito nesta versão (vão à `ROADMAP_PENDENCIAS.md` na ME-18): as tabelas de
teoria tipo ECO/NCO (colunas com notas de rodapé numeradas; o item `Tabela` fica fora do replay,
M-20 (h)); o mapa de glifos
estendido a ♙ e aos símbolos de avaliação não ASCII (G-7; ferramenta manual de nicho, para ClearScan
e fontes `Fd…`, com o filtro de posição de NAG e o controle negativo que a rodada 5 especificou);
leitor de setas e destaques em scan; tabela na camada; sumário
(a F121, `e28178f`, já lê o título do sumário com reticências de guia; falta a estrutura dele como
função do motor); índice impresso; bibliografia; notas de rodapé.

## 10. Já medido e recusado (não repropor)

Retreino de 2026-11-09 (PD-16: notação 0,97% → 1,99%); base inteira (empate); recorte encaixado
misto (93,36%); altura relativa como desempate (F19/F41); k maior no k-NN (F24); tabela de
limiares por livro (F123); candidatas do k-NN no «Híbrido» (PD-10); ponderação por confiança
(F1.7); **tipografia como sinal de variante no OCR (PD-19)**; T por NLL (ECE pior);
`class_weight` e 1/n; fine-tuning com 36 recortes (OCR-14); motores de linha externos (F114);
camada inteira como prosa (PD-14, 30%); reparo de colagem por comprimento (F66); poda do léxico
por frequência (PD-19); junções `tl→d`, `cl→d`, `ii→u` (PD-20); ensemble (RG-14, 0,91% igual);
`DETECTAR_CAPITULOS` no OCR (F111); nome de jogador lido pelo OCR direto no PGN
(`pgn.py:235-240`); variante no ramo errado (`pgn.py:20-24` — a M-41 só exporta variante de
partida `integra`). Fora da M-31 por motivo escrito (rodada 7): `--oem 1` (nulo: sem modelo legado
instalado); `-l eng+por` (devolve a letra acentuada que a máscara de alfabeto tira do livro em
inglês, e dobra o tempo); `tessedit_char_blacklist` na prosa (transforma o lixo da trama em letras,
que passam por `_lixo_da_trama`); T por família de classe (G-11).

## 11. Revisões do crítico

Cada rodada é um crítico independente, que lê os dois documentos e o código e devolve achados
com severidade e a correção. A tabela diz o que mudou por causa de cada uma. (Nas rodadas 1 e 2,
"D-n" num achado de diagrama é o que hoje se chama T-n.)

### Rodada 1 — geral (v0.1 → v0.2): **não aprovado**, 14 achados (2 bloqueantes, 9 graves, 3 menores)

| # | Achado | O que mudou |
|---|---|---|
| 1 | B: o motor repetia `xadrez.py`/`pgn_io.py` sem dizer | §1 diz o que já existe; §4.2 lista a função única; o PGN é o `pgn_io`; M-10 e M-16 "movidas e estendidas" |
| 2 | B: `chess_sequence` quebra o gate e muda fila, HTML e amostra ativa | M-40 pelo `style`, sem mudar o `kind`; `_bloco_de_volta` restaura; E-6; D-5 |
| 3 | G: a janela não chama `passadas_de_livro`; intervalo e ED-30 cortam partida | §4.3 reescrita: roda na fachada, no "Exportar → Livro" e no editor; `parcial`/`fora_do_intervalo`; invariante 24 |
| 4 | G: âncora instável depois da junção e do `aplicar` | E-8, M-19 (`juncoes`), `Ancora` com página impressa e assinatura; `aplicar` da direita para a esquerda |
| 5 | G: `papel` já existe | `funcao`, com precedência do `papel` |
| 6 | G: M-41/M-16 reabriam o recusado | M-41: variante só de `integra`, nome do OCR só confirmado; invariante 23 |
| 7 | G: métricas maximizáveis | §5: denominadores fora do motor; abandonados à parte; M-12 com teto de `so_tokens` |
| 8 | G: L-03 e L-06 inalcançáveis com 47 erros | M-09 corpus por construção; L-03 por bootstrap; "sem efeito mensurável" não entra |
| 9 | G: M-30 circular e com raiz no lugar da flexão | M-30 com flexões e régua externa |
| 10 | G: M-36 contra a trava do U+FFFD | só ♙ e não ASCII; controle negativo |
| 11 | G: G-3 exagerada; M-24 sobreposta | G-3 reescrita; precedência e paridade na M-24 |
| 12 | M: citações | `semantica` em `rodada.py:107-111`; 95,82%; F8.4 com as duas fontes; 531/540 da `ROADMAP_OCR.md:1358`; `preserve_interword_spaces`; posição exata × FEN exato |
| 13 | M: M-37, M-03, M-34 | M-37 "além dos 8"; trama na M-03; M-34 só recusa |
| 14 | M: a entrada não servia ao editor | §4.2 entrada neutra e dois adaptadores |

### Rodada 2 — validade das medidas (v0.2 → v0.3): **não aprovado**, 12 achados (2 bloqueantes, 9 graves, 1 menor)

| # | Achado | O que mudou |
|---|---|---|
| 1 | B: a taxa legal se media com o tokenizador do motor, e a base com outro instrumento | §5: tokenizador da régua (M-27), quatro baldes, cobertura × legalidade, escolha entre candidatas à parte, controle nulo; L-04 reescrito |
| 2 | B: "rodada idêntica à 1815" não se executa (a rodada não grava texto; data, tempo, cache, versões) | M-25 (`--gravar-predicoes`, versões, cache desligado); L-02 reescrito; a 1815 só informativa |
| 3 | G: bootstrap sem pareamento, sem N, sem efeito mínimo, sem dev/teste | "A régua do ganho": N ≥ 150, 4 níveis, pareado por cluster, B = 10.000, métrica primária, ≥ 10% relativo, dev/teste por capítulo |
| 4 | G: testes múltiplos | Holm dentro da fase, variantes escritas antes |
| 5 | G: sintético não validado; contradiz a invariante 12 | validade preditiva e calibração antes de decidir (hoje L-09, L-10); o real não pode piorar no total |
| 6 | G: vazamento de proveniência | M-26 (coletor recusa, amostra grava o livro, manifesto versionado); estratificação por "fonte vista no treino" |
| 7 | G: a camada não é verdade de texto como está | M-09: spans crus por linha, antes das passadas; FEN pela `_grade`; auditoria de 20 páginas (hoje L-11) |
| 8 | G: L-06 pontual | Clopper-Pearson ≥ 0,95; ≥ 10 casos reais; denominador = toda troca |
| 9 | G: L-07 recusaria todo retreino; teste não isolava | lista fechada, n ≥ 50, max(2, 2σ), Holm; par sintético no teste da M-34 |
| 10 | G: ligação maximizável | denominador = todas as figuras; `confere` sobre o FEN lido; mesma função para base e motor |
| 11 | G: `--com-lexico` não se reproduz; L-01 não é o que o script faz | léxico congelado (M-01); L-01 em contagem, nas duas configurações, no script |
| 12 | M: função, árvore, NAG-F1, M-12, L-08 sem definição operacional | §5; M-12 com página anotada; L-08 fixado |

### Rodada 3 — checabilidade e rastreabilidade (v0.3 → v0.4): **não aprovado**, 12 achados (2 bloqueantes, 8 graves, 2 menores)

| # | Achado | O que mudou |
|---|---|---|
| 1 | B: `D-n` era achado de diagrama e decisão; `R-n` colidia com a revisão geral 2 | achados de diagrama viram `T-n`, de régua `Q-n`; linha de prefixos reservados no topo |
| 2 | B: o roadmap exigia a rodada idêntica à 1815 (contra o L-02); a M-18 reprovava a ME-04 (`junctions`) | ME-00 pelo L-02; a M-18 lista as três chaves; "rodada idêntica" trocado por L-02 nas predições |
| 3 | G: Pronto da ME-00 incompleto; M-08 dividida | M-08 só sem gabarito; M-28 nova (com gabarito, ME-06) |
| 4 | G: texto normativo sem M-nn | "só é requisito o que tem M-nn"; M-29 (pureza), M-39 (modo e fachada), M-44 (intervalo e assinatura), M-45 (precedência do `papel`), M-46 (função única), M-48 ("Exportar → Livro"); a chave `motor_de_estrutura` |
| 5 | G: a Onda 4 sem "Pronto quando" | roadmap: três saídas por fase (entra / recusada / pendente) e coluna "Pendente de" no registro |
| 6 | G: medidas sem limiar | cada verificação com `L-nn` ou **descritiva**; L-04 com IC, L-05 com "nenhum confere vira difere", L-09 calibração, L-10 validade preditiva, L-12 descritiva |
| 7 | G: sem métrica primária | coluna na §6.5 |
| 8 | G: testes sem nome; skip passa por verde | todo requisito com o teste nomeado; [CI]/[local]; "teste pulado não fecha requisito" |
| 9 | G: julgamento humano sem dono | coluna **Humano**, com dono e critério (L-11 para a auditoria) |
| 10 | G: nomes novos colidindo | `PartidaDoLivro`, `LinhaDeJogo`, `core/estrutura/tokens.py`, `Paragrafo.funcao_xadrez`; tabela §4.7 de nomes novos; caminho completo de `medir_cadeia.py` |
| 11 | M: setas e invariantes sem destino | "→" em todos os achados; §8 com a fase e a numeração do `CONTEXT.md` |
| 12 | M: listas abertas | códigos de suspeita fechados (§4.5); `formas.json`; `lados_yusupov.json` |

### Rodada 4 — notação e árvore de partida (v0.4 → v0.5): **não aprovado**, 12 achados (2 bloqueantes, 8 graves, 2 menores)

Testados no `.venv` com `tokens`, `Linha`, `validar`, `melhor_lance_legal` e `pgn_io`.

| # | Achado | O que mudou |
|---|---|---|
| 1 | B: letra fora de `KQRBN` vira lance de peão sem aviso (`Cf3` → `f3`; `validar` dá zero problemas); `R` é torre em EN e rei em PT/ES/FR | M-12: `peca_bruta`, `:` como captura, idioma da notação por voto de legalidade por livro, `idioma_indeciso`; `estruturar(idioma=)` é só o da prosa |
| 2 | B: todo FEN de diagrama vira "brancas, sem roque, lance 1" (`O-O-O`, en passant e `2...Nf6` falham; PGN vazio) | M-49 `posicao_de_partida`, a mesma no replay, na ligação e no PGN |
| 3 | G: a `Linha` ignora o número e, depois de uma falha, joga pelo lado errado | M-20 (a), (b), (c) |
| 4 | G: "conserta e segue"; custo enviesado (`Bh3` → `h3`); as duas cópias já divergem | M-21: a regra do `notacao` + 2 lances seguintes; não segue sobre proposta; tabela de confusões; `jogado_lido` × `jogado_por_proposta` na §5 |
| 5 | G: entra no replay o que não é lance (colocação de peças, `/X`, ameaça, `1985.`, casa em prosa) | M-50 lance ancorado, sobre as formas reais da Nunn p237 e da Aagaard p30 |
| 6 | G: "partida nova em `1.`" quebra em exercício e nota | M-20 (d): só depois de delimitador; posição entre inicial e último diagrama não ligado |
| 7 | G: `diagrama_difere` em massa (defasagem de um lance, `(D)` na variante, ressincronia que apaga a pilha) | §4.5 ordem do veredito com `indeciso`; ressincronia só em `posicao_nova`; L-05 com `difere` ≤ 1% no Dvoretsky |
| 8 | G: `(D)` e os rótulos de ramo viram parênteses | M-13: token `diagrama`, `rotulo_de_ramo`; M-41: `$220`/`$221` |
| 9 | G: lance hipotético vira a principal | M-20 (e): marcador hipotético abre profundidade +1 |
| 10 | M: grafias coladas (`Rxe4+-`, `+–`, `1–0`, `e8(Q)`, `†`) | M-10 sobre a saída de `tokens()`; promoção em quatro formas |
| 11 | M: `so_tokens` misturava descritiva e fragmento | estados `descritiva` e `sem_posicao`; L-12 só sobre `descritiva` |
| 12 | G: o PGN põe o comentário no nó errado e perde NAG | M-41: `starting_comment`, NAG antes do primeiro lance, NAG > 139, teste compara comentários e NAGs |

Consequência de ordem: a paridade da ME-03 grava os defeitos de hoje; a correção deles é uma **lista fechada de desvios** (§4.2), numa fase própria, a ME-03b (M-10, M-11, M-12, M-50), antes da árvore (ME-04).

### Rodada 5 — glifos e símbolos de avaliação (v0.5 → v0.6): **não aprovado**, 12 achados (1 bloqueante, 8 graves, 3 menores)

Medido pelo crítico no `.venv`: a camada do Dvoretsky contada inteira, o `training_data` por classe, a `cmap` da `SkakNew-Figurine`, as regex de `notacao` e `tokens()` com grafias reais.

| # | Achado | O que mudou |
|---|---|---|
| 1 | B: M-03, M-04 e L-07 vazios para metade dos NAGs (Dvoretsky: `±` 3, `⩲` 3, `□` 22…) | M-51 gabarito renderizado com fontes fora do treino (nunca a `SimbolosDeXadrez.ttf`), só recusa e descreve; L-13 validade; L-07 diz a régua classe a classe |
| 2 | G: duas gramáticas (`notacao.py:368-381` recusa `+–`, `⇄`, `Δ`…) | G-9; M-52 uma gramática só, com o domínio da régua congelado antes |
| 3 | G: o crivo estava na cadeia da janela, que o livro não usa | M-35 em `_texto_da_linha`, antes do `CONF_MINIMA`; a janela fora, declarada; o alfabeto do motor de linha não ganha NAG |
| 4 | G: a M-10 sem lista fechada (`+/=`, `+/-`, `oo`, `N`, `Δ`…) | M-10 com `formas.json`, `$146` e `$140` pelo contexto, `†`/`‡` por livro, a mesma canonização no `EQUIVALENTES` |
| 5 | G: a M-11 não pegava a quebra real (`♗x` por box perde o lance) | M-11 na saída, `č\t` → `č`, teste do `analisar` com box de ligadura |
| 6 | G: erro silencioso da `SkakNew-Figurine` na camada | G-10; M-53 contagem na ME-00; M-54 mapa próprio antes do genérico e a suspeita `glifo_de_figurina_sem_mapa` |
| 7 | G: M-36 inócua ou insegura | M-36 com filtro de posição de NAG, escopo de fonte, `✝`/`+-` fora, denominador por (fonte, glifo), controle negativo sem xadrez |
| 8 | G: falta a confiança por família | M-55 na ME-11; M-04 com AUROC/ECE por família; T por família registrado como não (G-11) |
| 9 | G: a M-03 sem casamento box ↔ rótulo | regra de concatenação canônica, baldes `segmentacao` e `sem_box` |
| 10 | G: pares confundidos sem mecanismo | G-11, a tabela par a par; `±`/`⩲` declarado sem solução além da matriz |
| 11 | M: a M-21 levava confianças sem propósito | top-3 `candidatas` observadas, sem ponderar custo |
| 12 | M: `predict` devolve `"?"` (um NAG) sem modelo | M-56 |

### Rodada 6 — diagramas e a ligação (v0.6 → v0.7): **não aprovado**, 12 achados (1 bloqueante, 9 graves, 2 menores)

Medido pelo crítico no `.venv`: os 1.273 FEN do Dvoretsky pela camada, e as 4 imagens do corpus.

| # | Achado | O que mudou |
|---|---|---|
| 1 | B: as top-2 por casa não existem; o porteiro tira o FEN dos duvidosos, e a ligação só alcança os que não precisam | T-7; M-57 `Figura.leitura_candidata`, também no recorte; `fen` × `fen_candidato` no item |
| 2 | G: resgatar pelo replay não fere a invariante 7, mas faltava como, e o erro correlacionado | M-58 com raiz aprovada, ≥ 2 lances lidos, igualdade exata; `diagrama_confirmado`; redesenho só em `aplicar` pelo L-14 |
| 3 | G: no Dvoretsky o diagrama vem antes da solução (806/212/232); `confere` tem teto de ~18% | T-8; L-05 sobre as 232 que continuam: `confere` ≥ 95%, `difere` ≤ 2 |
| 4 | G: M-23 com um lance só e hipotéticos; orientação e lado juntos | M-23: 2 meios-lances fora de hipotético, 4 hipóteses, única; os 1.273 girados, zero falsas |
| 5 | G: `status()` depende do lado; os tetos já existem; o árbitro cria rei | T-2 corrigida; M-37: algum lado, xeque só veta, top-2, ilustrativo, promoção exata |
| 6 | G: a M-38 não tocava a produção e não protegia 0°–3° | M-38: quadrilátero do `localizar`, giro real medido antes, não inferioridade 0°–3° |
| 7 | G: a T-5 é um segundo caminho de decisão | T-9; M-59 função única de figura com paridade |
| 8 | G: M-06 sem dado (2 diagramas; metadado errado); por construção só Merida | T-10; M-06 diz que só testa a montagem; M-60 diagramas por construção em várias fontes |
| 9 | G: janela e âncora do `(D)` indefinidas; `1 ♔d1` sem ponto cega o instrumento | janela pelos ancestrais da árvore e os `(D)`; n-ésimo `(D)` ↔ n-ésima figura; M-50 aceita número sem ponto; a métrica usa a régua |
| 10 | G: a precedência da M-24 contradizia o código (a legalidade já vence o lance) | M-24: a legalidade filtra; conflito vira `lado_sugerido`; o conjunto dos 315 versionado e recontado |
| 11 | M: marcas e setas viram peça no scan | `difere_por_marca`; marcas fora da comparação |
| 12 | M: a comparação do `confere` indefinida; livro tem erro de impressão | por `board_fen`, lado do meio-lance que casou, repetição → indeciso; a classe "erro do livro" na amostra |

### Rodada 7 — prosa, idioma e Tesseract (v0.7 → v0.8): **não aprovado**, 12 achados (1 bloqueante, 7 graves, 4 menores)

Conferido pelo crítico nesta máquina: Tesseract 5.5.0 com `tessdata_fast`; o corretor de prosa sobre a camada do Dvoretsky; os componentes da trama por dpi.

| # | Achado | O que mudou |
|---|---|---|
| 1 | B: o corretor de prosa estraga texto certo em produção (21 trocas, todas erradas, no Dvoretsky) | A-6 reescrito; saiu das candidatas; M-61 com controle negativo, numa fase própria logo depois da régua (ME-00b) |
| 2 | G: "no léxico" não diz nada para palavra curta; a fusão é n:m | A-8; M-32 com as travas e a oportunidade contada antes de gastar α |
| 3 | G: o gatilho da trama depende do dpi e de um livro | A-7; M-62 por densidade, região de `_binaria_da_trama` |
| 4 | G: a p47 são cinco defeitos e n = 1 | D-1 ganha o estrato "trama" (5 aberturas); M-28 conta à parte os erros em legenda e cabeçalho |
| 5 | G: variantes nulas na M-31, faltava Sauvola | M-31 com k = 4 (dpi, best, Sauvola na trama, user-words pequeno), triagem no `dev`; §10 com oem, eng+por, blacklist |
| 6 | G: o §2 errava a resolução | §2: a rodada renderiza a 300; Aagaard nativo 150; nível "nativo 150" na M-03 |
| 7 | G: o L-03 da prosa só no sintético | L-15: discordância Tesseract × ClearScan no Yusupov inteiro, 100 julgadas, famílias A e D |
| 8 | G: o português sem nomes e sem termos | M-30: `nomes=True`, termos em pt, volta do acento, hífen de `move-se` |
| 9 | M: a régua externa da M-30 já existe | Seirawan (3 páginas `manual`) e Xadrez Básico pg003, n ≈ 500, com intervalo; a ME-13 não espera a D-1 |
| 10 | M: a M-02 contava linhas | M-02 em caracteres, com motivo, e a prosa perdida em linha `notation` |
| 11 | M: nomes do cabeçalho no léxico não ganham em inglês | só como `--user-words` pequeno (M-31) |
| 12 | M: a M-25 não dizia qual tessdata | `fast`/`best` pelo SHA; L-02 vale numa máquina só |

### Rodada 8 — integração e compatibilidade (v0.8 → v0.9): **não aprovado**, 11 achados (1 bloqueante, 7 graves, 3 menores)

| # | Achado | O que mudou |
|---|---|---|
| 1 | B: o wheel sairia sem `core/estrutura` (o `pyproject.toml` lista um a um), com a CI verde; a tabela de grafias num arquivo de teste | M-63 (`packages` e a conferência de todo `__init__.py`); a tabela em `core/estrutura/tokens.py` |
| 2 | G: a pureza não protegia o editor sem OCR e abria ciclos | M-29 por lista permitida, constantes de figurina no núcleo com o `notacao` reexportando, teste em subprocesso, `Motivo` no adapter, tipos sob `TYPE_CHECKING` |
| 3 | G: a lista do que o AbbyChessCraft usa estava incompleta; nada dizia o que fazer com a suíte dele vermelha | roadmap item 7 com os nomes e a regra; M-47 confere colisão com `ParagrafoExportado`; `BoxEntry` intocável |
| 4 | G: a M-52 muda seis consumidores e media um | M-52 com os seis conferidos |
| 5 | G: as top-3 candidatas não tinham onde viajar | `Paragrafo.candidatas` (nunca no `BoxEntry`), fora do IR |
| 6 | G: suspeita sem identidade no diário; `rejected` apaga o bloco; o `aplicar` contra a invariante 2; o gate reprovaria | §4.5: `id` estável, dispensar/aceitar/aplicar como eventos, nunca `rejected`, códigos fora do gate até a D-4; M-42 |
| 7 | G: `junctions` e `estrutura` envelhecem depois de uma edição | `style.junctions` em `FAIXAS_DO_TEXTO`; derivados saem quando o valor muda; M-19 |
| 8 | G: a terceira entrada da fachada (`pdf_para_editor.py`) | §4.3 item 3; M-64; a chave do nível de cima, valor desconhecido → `desligado` |
| 9 | M: o "Exportar → Livro" não dizia o que muda | M-48: só relatório, EPUB/DOCX idênticos em `propor`, `aplicar` nos dois caminhos juntos |
| 10 | M: arquivos e worktrees do usuário; a F121 está feita | M-60 pelas fontes rastreadas; [local] nunca `git add`; nota na ME-08; §9 corrigida (`e28178f`) |
| 11 | M: chave nova no IR | schema continua `v1`, só `dict`, ida e volta testada (M-39) |

### Rodada 9 — desempenho, robustez e falhas (v0.9 → v0.10): **não aprovado**, 12 achados (1 bloqueante, 9 graves, 2 menores)

Medido pelo crítico no `.venv` (python-chess com 10 mil lances; a camada do Dvoretsky: 816 páginas, 1,26 M caracteres, ~48,5 mil tokens com forma de lance; o extrator inteiro em 53 s, o OCR em 4,9 s por página).

| # | Achado | O que mudou |
|---|---|---|
| 1 | B: uma exceção no motor derrubava a exportação; A = 0 dividia por zero | §4.4 "o motor nunca derruba"; M-65 |
| 2 | G: sem orçamento de tempo e memória | L-16; M-43 grava `tempo_s` e `pico_mb` |
| 3 | G: a cópia com pilha faz o custo crescer com o quadrado | M-66 `copy(stack=False)` e histórico em dicionário |
| 4 | G: a proposta de lance cara e sem teto (4.733 problemas numa página de trama) | M-21: SAN em cache, `marcar` sem `melhor_lance_legal`, ≤ 16 candidatas, regra de ruído |
| 5 | G: suspeitas inundam fila e log | M-42: INFO de resumo, `uma_vez` com o SHA do livro, 200 por código e capítulo |
| 6 | G: o cancelamento não chegava ao motor | `estruturar(cancelar=, progresso=)`; M-65 |
| 7 | G: o editor rodava o replay do livro na thread do Tk | M-67: só o capítulo do cursor na thread, p95 ≤ 200 ms |
| 8 | G: parêntese sem par carregava o resto do livro; sem teto de profundidade | M-20 (g): só parêntese de notação, zera em delimitador, fecha por regra, teto 8, percursos iterativos |
| 9 | G: FEN inválido virava a posição inicial | M-49 devolve `None`; `sem_posicao`, `indeciso` |
| 10 | G: candidatas por caractere custariam ~420 MB | M-21: só notação com confiança < 0,9, `uint8`, liberadas; M-57 só abaixo do porteiro; L-16 |
| 11 | G: o corpus por construção custa horas, sem cache | M-69 depósito de predições, paralelo com L-02, fumaça, amostra estratificada |
| 12 | M: determinismo só dentro de um processo | M-19 entre processos; ordem total das suspeitas; desempate do voto; bootstrap vetorizado |

### Rodada 10 — ordem, dependências, tamanho e risco (v0.10 → v0.11): **não aprovado**, 10 achados (1 bloqueante, 9 graves)

| # | Achado | O que mudou |
|---|---|---|
| 1 | B: o diagrama contradizia as linhas "Depende de" e faltavam arestas | roadmap: tabela de dependências no lugar do desenho; M-47 confere que toda dependência vem antes |
| 2 | G: "independentes" era falso para a medida; sem paralelismo | roadmap: seção "Paralelismo" com arquivo × fase; só a ME-01 e a ME-02 ao lado do núcleo; a Onda 4 em série |
| 3 | G: fases do tamanho errado | ME-00 → 00a/00c; ME-02 → 02a/02b (com a antiga ME-12 dentro); ME-04 → 04a/04b/04c; ME-08 → 08a/08b; M-72 nova (o campo `candidatas`, na 04c) |
| 4 | G: defeitos vivos presos no fim | roadmap: tabela "Defeitos vivos → fase"; M-56 na ME-00b; ME-00e com M-54 (SkakNew) e M-70 (sem rei, promoção); a suspeita da SkakNew vira M-71 (ME-08b); ME-09 sobe |
| 5 | G: "sem efeito não entra" + "sem L-10 só L-01" recusavam a Onda 4 e os consertos | §7: duas classes — conserto (sem L-03) e melhoria (L-03); fumaça do L-10 cedo na ME-02a |
| 6 | G: fases que mudam a saída do editor sem dizer | roadmap item 3 com a ME-03b e a ME-04a, "o que o usuário vê" escrito antes |
| 7 | G: a dependência do usuário mal contada | D-1 "Espera" corrigida (a ME-13 não espera); D-6 nova (PGN público); roadmap: "Se a D-1 não vier" |
| 8 | G: o desfazer não foi herdado | roadmap: "Desfazer uma fase" |
| 9 | G: sem registro de riscos | roadmap: tabela de riscos; contagem de base do AbbyChessCraft na ME-00a |
| 10 | G: registro e fecho indefinidos | estados `fechada`, `fechada: recusada`, `transferida: PD-nn`; regra de parada; D-4 sem resposta → `desligado`; critério de série fechada |

### Rodada 11 — revisão final adversarial (v0.11 → v1.0): **aprovado com ressalvas**, 12 achados (5 graves, 7 menores) — as ressalvas entraram

O crítico rodou um script de conferência sobre os dois documentos: 71 `M`, 16 `L`, 6 `D`, 39 achados, 26 fases; nenhum id duplicado; cada `M` em exatamente uma fase, a mesma nos dois documentos.

| # | Achado | O que mudou |
|---|---|---|
| 1 | G: a M-47 nasceria vermelha (barra vertical dentro da célula da M-30, G-11 sem "→", `M-20e`) | `∪`; G-11 com "→"; `M-20 (e)`; a M-47 proíbe barra vertical e quebra de linha dentro de célula |
| 2 | G: a §4.7 não se conferia (várias fases por linha; `--camada` já existe; o grep acharia a própria spec) | §4.7 um nome por linha; grep restrito, `dataclasses.fields`, `--help` |
| 3 | G: o L-04 contradizia a M-50 e a M-20 (c) | quinto balde `nao_ancorado`; cobertura sobre os ancorados; L-04 reescrito |
| 4 | G: o ganho da ME-13 sem definição | L-17 (McNemar por palavra), fora da regra "a régua não decide" |
| 5 | G: a estrutura reconhecida chegava tarde e quase sem medida | M-73 relatório de estrutura na ME-04a; M-74 gabarito do agente na camada do Dvoretsky; M-17 com limiar (≥ 18 de 20); a D-4 perguntada no fecho da ME-08b |
| 6 | M: `Paragrafo.funcao_xadrez` sem requisito | na M-39 |
| 7 | M: fases que não batiam (invariante 21, `formas.json`) | invariante 21 na ME-04a; `formas.json` na ME-03b (roadmap) |
| 8 | M: numeração das ondas divergente | o roadmap adota a da spec |
| 9 | M: números e listas que sobraram (315/315, `difere_por_marca`, D-1, "4 níveis") | §2 com a ressalva; M-22; D-1; cinco níveis fechados N0–N4 na M-03 |
| 10 | M: a M-31 sem script nomeado | `scripts/medidas/medir_tesseract.py --variante`; duas etapas (k = 2 + 2) |
| 11 | M: "duro" com fase recusada | roadmap: duro = qualquer estado `fechada*` |
| 12 | M: a L-02 sem saída se o `HEAD` não for igual a si mesmo | threads fixas; senão, tolerância registrada e a série para para o usuário decidir |
| excesso | M-47 com grep vazio; M-69 com implementação; M-36 de nicho; M-38 sem condição | M-47 enxuta; M-69 sem `--processos`/bootstrap como requisito; **M-36 e a ME-17 saem** (candidata na §9); M-38 só se o giro real p95 ≥ 3° |

**Pre-mortem do crítico** (por que a série teria parado em 3 meses): (1) a cerimônia esgota antes do valor — mitigado agora pelo fecho leve (roadmap, item 2 do "Como uma fase fecha": o Dvoretsky inteiro só nas fases que tocam a camada) e pelo relatório da M-73; (2) o usuário não vê estrutura — mitigado pela M-73 e pela D-4 na ME-08b; (3) o por construção não passa L-09/L-10 — mitigado (fumaça; consertos independentes); (4) a migração da ME-03 quebra o editor ou o AbbyChessCraft — parcialmente (paridade antes; regra de parada; o usuário decide o golden de lá); (5) identidade inalcançável — mitigado pela L-02 com threads fixas e saída escrita.

## 12. Rodadas com três críticos especialistas

A partir da rodada 12, cada rodada tem três críticos independentes, que leem os dois documentos e
o código ao mesmo tempo: **xadrez** (enxadrista e editor de livros de xadrez), **OCR e medida**
(reconhecimento e avaliação experimental) e **engenharia** (arquitetura, testes e
compatibilidade).

### Rodada 12 — leitura fresca do v1.0 (v1.0 → v1.1): xadrez **não aprovado** (6 graves, 2 menores); medida **aprovado com ressalvas graves** (6 graves, 2 menores); engenharia **não aprovado** (6 graves, 2 menores)

| # | Crítico | Achado | O que mudou |
|---|---|---|---|
| 1 | xadrez | G: algébrica longa vira dois lances (`e2-e4`) | M-12 |
| 2 | xadrez | G: `12. ... Bd6` dá o lance às brancas | M-12, cinco formas do número das negras |
| 3 | xadrez | G: partida citada dentro da variante zera a pilha | M-20 (g): resultado e `Nome – Nome` só delimitam em profundidade 0; M-16 |
| 4 | xadrez | G: lema repetido vira variante; empate de candidatas | M-20 (b); empates contados à parte (§5) |
| 5 | xadrez | G: NAG de lado sem código único | M-10 pelo replay; M-41 |
| 6 | xadrez | G: solução no fim do livro sem posição | M-20 (d) com o diagrama do exercício primeiro; M-17 com enunciado, `MARCAS_DO_LADO` em pt/es/de e "mate em n" |
| 7 | xadrez | M: mapas de peça agrupados errados; falta o holandês | M-12, um mapa por idioma |
| 8 | xadrez | M: `?` de pergunta vira `$2`; tabelas ECO | M-10 `nag_ambiguo`; M-20 (h) e §9 |
| 9 | medida | G: prosa decidida num livro só; L-09 não diz o tipo do erro; L-15 só "não piora" | L-03 5b (≥ 2 livros), L-09 com os pares de confusão, L-15 "cai" |
| 10 | medida | G: L-07 estatisticamente incoerente (~60% de recusa falsa) | L-07 por McNemar pareado com Holm, n pelo poder |
| 11 | medida | G: L-13 menor que o ruído | L-13 por equivalência; transferência entre classes como suposição |
| 12 | medida | G: o julgamento do agente sem protocolo | M-75 (κ, cegamento, SHA, páginas trancadas, conferência do usuário) |
| 13 | medida | G: nenhum requisito melhora a rede de glifos | M-76, retreino aumentado, numa fase nova (ME-12) |
| 14 | medida | G: a Onda 4 escolhida sem a massa de erro | pareto por causa na ME-02a; triagem 5c para todas as variantes; M-77 (negativo na página) |
| 15 | medida | M: três "sem piora", Clopper-Pearson trocado, L-14 sem caso real | L-01 com duas linhas; L-06/L-14 unilaterais (59 / 124); L-14 com 10 reais; M-34 troca a `TOLERANCIA` |
| 16 | medida | M: o L-17 decide e ajusta na mesma régua | termos congelados por SHA; M-26 recusa as réguas externas |
| 17 | engenharia | G: a entrada neutra não dá a paridade de `segmentos`/`validar`/`sugerir` na ME-03 | §4.2: a função única em dois tempos; `ItemDeDiagrama.rotulo`; `Ancora` na ME-03 |
| 18 | engenharia | G: `_posicoes_possiveis` movido duas vezes; ME-03 toca `FIGURINAS` sem a suíte do AbbyChessCraft | a regra sai na ME-04a, com a M-66; ME-03 na lista do roadmap |
| 19 | engenharia | G: a função guardada em três lugares; `Paragrafo.funcao_xadrez` sem consumidor | o campo sai; uma chave no IR; `chess_role` é projeção, com teste |
| 20 | engenharia | G: `metadata.estrutura` sem schema nem versão | `VERSAO_DA_ESTRUTURA`; `importar_ir` ignora outra versão (M-40) |
| 21 | engenharia | G: `candidatas` sem regra de comprimento; preenchidas em `desligado` | M-72 na ME-10, só em `propor`/`aplicar`, `len == len(texto)` ou `None` |
| 22 | engenharia | G: a segunda dispensa apaga a primeira; id sem página | fila pela união do diário; `id` com `pagina` (M-42, §4.5) |
| 23 | engenharia | M: fecho caro para fases pequenas | roadmap: L-02 por construção quando o diff não toca a leitura; ME-07 fundida na ME-06 |
| 24 | engenharia | M: assinatura de `estruturar` em três formas; M-40 sem tabela de estilos; linha de `GLIFOS_DE_XADREZ` | assinatura única; tabela função → estilo; `:355` |

### Rodada 13 — a Onda 0 como trabalho de amanhã (v1.1 → v1.2): xadrez **não aprovado** (1 bloqueante, 4 graves, 2 menores); medida **aprovado com ressalvas graves** (5 graves, 1 menor, mais 1 de ordem); engenharia **não aprovado** (5 graves, 2 menores)

Medido pelos críticos no `.venv`: duas rodadas no `HEAD` iguais (47 erros, 16/0/9/22); o corretor com e sem cada parte; as quatro páginas pela camada; `notacao.analisar` e `xadrez.tokens` sobre as referências; as fontes de todos os PDFs de `PDF/`; a tabela da `fonts/SkakNew.pdf`.

| # | Crítico | Achado | O que mudou |
|---|---|---|---|
| 1 | xadrez | B: a base de legalidade por `notacao.analisar` não tem sentido (zero lances na Nunn e na Aagaard; "corrige" o Yusupov) | §5: a base é um replay estrito do instrumento; `analisar` só descritivo; M-08 |
| 2 | xadrez | G: "item de notação" não existe antes do motor; o `tokens` erra `1985.`, `2.5-1.5`, `12. ... Bd6`, `e2-e4`, `1 e4`, `P-K4`, `on f3` | M-27 com a especificação mínima e um teste por caso; estratos; A = ancorado + figurina |
| 3 | xadrez | G: a ligação por `segmentos` mede outra coisa | §5: `segmentos` só delimita, o veredito vem do replay estrito; contagem da raiz indevida |
| 4 | xadrez | G: nenhum PDF da base usa a SkakNew; o mapa estava incompleto e errado (`X` captura, `p` peão) | M-54 pela tabela da fonte, com a fixture `fonts/SkakNew.pdf` |
| 5 | xadrez | M: a M-53 só contava minúsculas | M-53 conta todo caractere fora do mapa |
| 6 | xadrez | G: "sem K nas top-2" ainda inventa rei | M-70: sem os dois reis, ilustrativo; sem um, piso τ medido |
| 7 | xadrez | M: a conta de promoção sem os bispos por cor e sem lugar | M-70: a conta com os bispos, no lugar do `_plausivel`; violação vira ilustrativo |
| 8 | medida | G: "zero trocas" forçaria desligar o corretor inteiro (+2 erros na Nunn) | M-61 em duas partes: só a lexical no controle negativo, nos PDFs da PD-20 aceitos pela camada |
| 9 | medida | G: `--camada auto` não muda nada no corpus real | M-78 (`--livro`, predições e veredito da camada por página) |
| 10 | medida | G: o que a L-02 desliga de fato (não há cache; threads não mudam; o relógio e o interpretador sim) | L-02 sem threads, com `falha` e o interpretador; M-25 grava os dois |
| 11 | medida | G: a L-01 em contagem não tinha casa nem base certa | `pioras_em_contagem` em `core/rodada.py`, `--comparar-com` para as duas bases, configuração na identidade |
| 12 | medida | M: a M-01 não dizia como montar os leitores | `ExtratorDeLivro._leitores()`, `OpcoesDeLeitura.kwargs()`, `lexico.carregar(None)` |
| 13 | medida | G: NAG-F1 não casava pelo alinhamento de hoje; M-06 sem caixa | §5 e M-05: alinhamento dos tokens brutos e vizinhança; M-06 com a caixa em pontos |
| 14 | medida | G: a ME-00e muda o que a ME-00c registraria | roadmap: a base de estrutura sai no fecho da ME-00e; a base de texto é o `HEAD` da ME-00a |
| 15 | engenharia | G: a M-47 quebraria na exportação limpa (sem `.git`) e seria recursiva | M-47 por varredura do disco e AST, pelo estado da fase no registro |
| 16 | engenharia | G: a gramática das tabelas não estava fixada; "idem" | §6 com a gramática da Verificação; "idem" removido |
| 17 | engenharia | G: o `--help` não se lia sem subprocesso | `construir_parser()` em cada script tocado (M-01) |
| 18 | engenharia | G: as predições iriam ao git, relativas ao cwd, e se sobrescreveriam | M-25: `config.paths`, fora do git, com SHA, nome com segundos, sem sobrescrever |
| 19 | engenharia | M: M-61 e M-56 testáveis na CI | `lex` por palavra-chave, espião nas três chamadas; `monkeypatch`; linhas corrigidas |
| 20 | engenharia | G: M-54 e M-70 sem desenho; a base do AbbyChessCraft já tinha 6 falhas | M-54 literal no `pdf_nativo`; M-70 com a forma do ilustrativo; roadmap: a base é o conjunto de falhas |
| 21 | engenharia | M: o registro não se preenchia; o commit do limiar sem forma | roadmap: índice mais uma subseção por fase; o limiar no primeiro commit da fase |

### Rodada 14 — gabaritos e corpus por construção (v1.2 → v1.3): xadrez **não aprovado** (6 graves, 1 menor); medida **não executável ainda** (4 graves, 2 médios, 1 menor); engenharia **sem verificação possível em três pontos** (5 altos, 2 médios)

Medido pelos críticos no `.venv`: o material dos 1.273 FEN do Dvoretsky; as páginas 20–80 da Aagaard e do Yusupov "editable" pela camada (zero aceitas); as imagens do corpus (1 bit, 134–282 dpi); os pesos em disco; as versões das bibliotecas nos dois Pythons.

| # | Crítico | Achado | O que mudou |
|---|---|---|---|
| 1 | xadrez | G: o validador recusaria diagrama ilustrativo; lado por convenção | M-07: `tipo` `posicao`/`ilustrativo`; `lado: "?"` fora do FEN exato |
| 2 | xadrez | G: "lance de ancoragem" indefinido | §4.6c (g) a âncora `{partida, caminho, meio_lance}` com `motivo` das nulas; §5 |
| 3 | xadrez | G: partida que atravessa a página não fecha | M-07 por exemplo, com `inicio.pilha` e `continua_em`; árvore por exemplo (§5) |
| 4 | xadrez | G: fronteira principal × variante sem parênteses | §4.6c (b) e (d): a retomada; ramos `coordenados` |
| 5 | xadrez | M: vocabulário | `regra` (só camada); cabeçalho de estudo é `cabecalho_partida` |
| 6 | xadrez | G: a M-74 sem manual (κ ≥ 0,8 improvável) | §4.6c, o manual normativo (a)–(i) |
| 7 | xadrez | G: os FEN do Dvoretsky não representam meio-jogo | M-60 por estratos de peças, com cota, e posições do replay do Kasparov; FEN exato por estrato; L-14 e τ no estrato-alvo |
| 8 | medida | G: níveis irreproduzíveis e sem binarização (o real é 1 bit) | M-03 com a tabela fechada e a ordem fixa |
| 9 | medida | G: a L-10 não é executável (o peso da base inteira não existe; o veredito dele era outro) | L-10: o par recusado, um controle A/A, o terceiro par só medido antes |
| 10 | medida | G: o casamento da M-09 impossível com a saída de hoje | M-09: reconhecimento por gancho e húngaro, ordem por τ, fim a fim pelas mesmas passadas |
| 11 | medida | G: "fora do treino" falso e sem prova por proveniência | M-51 por medida (pHash ou cosseno, calibrado na Times) |
| 12 | medida | M: o teste trancado se gasta | L-03 1b: α/m, contador, intervalo selado, recusada não volta |
| 13 | medida | M: L-09 circular | calibrar nas 13 de `Box/`, conferir nas 4 do corpus |
| 14 | medida | m: figurina sem ToUnicode na verdade | M-09 passa pelo `EQUIVALENTES` antes do NFKC; página fora do mapa sai, contada |
| 15 | engenharia | A: três artefatos sem lugar | §4.6b com as funções de `config.paths` e as variáveis |
| 16 | engenharia | A: a D-2 travava o núcleo | M-74 em formato sem texto (prefixo, SHA, caixa) |
| 17 | engenharia | A: "trancado" sem mecanismo | M-75: sessão anotadora, só SHA no repo, sal com o usuário, HMAC, só agregados, aberturas registradas |
| 18 | engenharia | A: a proveniência não existe no código | M-26: `Coletor.origem_sha256` no nome do arquivo e preservado no `promover`; M-76 sem recortes por construção |
| 19 | engenharia | A: imagens não determinísticas entre os dois Pythons | §4.6b: Pillow e PCG64 por SHA, versões do `constraints.txt`, SHA por plataforma |
| 20 | engenharia | M: a M-76 irreproduzível e o portão deixava passar sem medida | M-76: sementes, `exigir_medida=True`, `_candidato` |
| 21 | engenharia | M: CI sem os PDFs | PDF sintético em `tmp_path` com as fontes do repositório; mini-base; os testes nomeados |

### Rodada 15 — a migração e os tokens (v1.3 → v1.4): xadrez **não aprovado** (5 graves, 2 médios); medida **reclassificar a ME-03b** (2 graves, 4 médios, 1 menor); engenharia **dá para fazer, não como escrito** (3 altos, 3 médios, 1 menor)

Medido pelos críticos no `.venv`: `tokens()` na referência e na predição das 4 páginas; `_RE_CABECALHO` e o voto sobre casos reais; o Kasparov (32.288 "lances", com as formas `. . .`, `♘ g8`, `n .x`); as duas cópias de `melhor_lance_legal`; quem importa e quem faz `monkeypatch` dos nomes, aqui e no AbbyChessCraft.

| # | Crítico | Achado | O que mudou |
|---|---|---|---|
| 1 | xadrez | G: `+-` como `$18` estragaria `Qe1+-+` | M-10: forma mais longa a partir da direita |
| 2 | xadrez | G: placar e decimal viram número; roque solto ancora | M-12 `(?!\d)`; M-50: roque só com número ou em sequência |
| 3 | xadrez | G: prefixo de cor muda com o idioma; `B♔h7` virava peça | M-12: `peca_bruta` de um caractere; tabela de prefixos; colocação por item |
| 4 | xadrez | G: o voto falha em livro de figurinas e antes do replay | M-12 por inventário de letras; `figurina`; `idioma_local`; M-20 (i) só para o resíduo |
| 5 | xadrez | G: a M-50 perde `...Kf8` de variante e a algébrica com travessão, e deixa entrar `Rd1` em prosa, "round 3 e4", `3. Bd3 – Bc2` | M-50 reescrita |
| 6 | xadrez | M: a M-11 só falava de figurina; o `oo`; o inverso | M-11 com todas as ligaduras; `oo` só colado; `letra_em_livro_de_figurina` |
| 7 | xadrez | M: a lista de desvios incompleta; `(D)` no lugar errado | §4.2 a tabela fechada dos 25 desvios; `(D)` na M-12 |
| 8 | medida | G: o tokenizador perde lances do OCR sem avisar (`g16` → `g1`, `57..` → `57.`) | M-12: fronteira e `lance_quebrado`; M-80 com a tokenização e a base medida |
| 9 | medida | G: a M-11 mudava o texto lido (`č\t`) | M-79, conserto na ME-11; a M-11 fica no token, com L-02 no texto |
| 10 | medida | M: a M-10 no `EQUIVALENTES` mudaria a camada | M-10 não o toca |
| 11 | medida | M: o Kasparov não é paridade limpa | as formas dele na M-12; [local]; o Dvoretsky pela camada como segundo livro (M-80) |
| 12 | medida | M: a ME-03b sem medida de ganho | M-80 (`medir_tokens.py`) |
| 13 | medida | M: o "Antes" omitia o PGN e o "Validar" da janela principal | M-11 e o roadmap |
| 14 | medida | m: o voto num livro de figurinas e com OCR | M-12: só lances com letra; voto da predição igual ao da referência |
| 15 | engenharia | A: as duas cópias de `melhor_lance_legal` já diferem | §4.2 e M-46: `desempate_por_prefixo` obrigatório; no `custo_da_troca` vence o `notacao` |
| 16 | engenharia | A: faltava o que vai junto | §4.2 o módulo de cada nome; um só `FIGURINAS`, com teste de identidade |
| 17 | engenharia | M: a ordem dos commits e os privados | roadmap: os cinco passos da ME-03; `monkeypatch` só no núcleo |
| 18 | engenharia | A: a tabela de paridade sem formato | §4.2: `paridade.jsonl`, `gravar_paridade.py`, as cinco condições de falha |
| 19 | engenharia | M-A: a paridade não cobria `marcar_lances`, as conversões, o PGN, a paleta | §4.2 e o "Antes" da ME-03b; `tokens(..., mapa=MAPA_EN)` |
| 20 | engenharia | M: o `__init__` e o `fitz` tardio do `core.nags` | M-29: `__init__` vazio, os testes de ciclo nos dois sentidos, sem `sem_glifo` |
| 21 | engenharia | m: `FIGURINAS` mutável | sem mudança: ninguém o muda; a identidade se mantém |

### Rodada 16 — o replay, a âncora e a fachada (v1.4 → v1.5): xadrez **não aprovado** (5 graves, 2 médios); medida **aprovado com ressalvas graves** (4 graves, 2 médios, 1 menor); engenharia **dá para fazer, não como escrito** (3 altos, 4 graves)

Medido pelos críticos no `.venv`: python-chess em partidas aleatórias e em finais (custo por lance, `board.san`, cópia); 400 partidas com viés de captura para a regra dos 2 lances; a legalidade de lances corrompidos por uma troca de OCR e de lances de outra partida; o determinismo do IR serializado.

| # | Crítico | Achado | O que mudou |
|---|---|---|---|
| 1 | xadrez | G: (e) hipotético × (b) lema, e a (e) sem fim (a partida vira variante de si mesma) | M-20 (e): referência antes, condicionais × temporais, fecho no fim da frase, no adversativo ou no número que volta |
| 2 | xadrez | G: (c) × (b) × o dicionário × (f) enxertam a principal numa variante | M-20 (c) e (f): candidata só entre ancestrais na mesma partida; `posicao_nova` que não continua abre partida |
| 3 | xadrez | G: nenhuma regra para lances omitidos | M-20 (j) o token `omissao`, `parcial`/`lacuna` |
| 4 | xadrez | G: os 2 lances seguintes não separam a proposta certa (59,6% passam) | M-21: 4 meios-lances, e falham na segunda colocada, ou usam a casa/peça |
| 5 | xadrez | G: o `rotulo_de_ramo` aceita `2)` e `)` sozinho | M-13: letra ou dígito, `numero_de_exercicio`, continuação sem rótulo |
| 6 | xadrez | M: a (d) na ME-04a, antes da M-17 | M-20 (d): todos os não ligados do capítulo, pela linha inteira, única |
| 7 | xadrez | M: M-49 (lado e roque) e o conteúdo da M-73 | M-49 pula a hipótese, roque do replay, `roque_inferido`; M-73 com as cinco seções |
| 8 | medida | G: o L-04 premiava abandonar | §5 rendimento e falso jogado; L-04 reescrito; a base para depois da falha |
| 9 | medida | G: nada conferia a árvore da ME-04a | roadmap: os 10 não trancados da M-74, a ligação na árvore do motor, o falso jogado |
| 10 | medida | G: o controle nulo não discrimina; 18% dos lances corrompidos seguem legais | §5 os controles (A) perturbação de OCR e (B) raiz errada |
| 11 | medida | G: o cache de SAN estoura o L-16 (~8 s) | M-21: SAN só no token que falha, filtrada; L-16 grava falha e empates; M-66 relativo |
| 12 | medida | M: o diff do IR por bytes não se executa | M-18: diff estrutural; medidas de execução proibidas no IR |
| 13 | medida | M: o julgamento da M-73 sem número | M-73: amostra de 50 ramos e 20 partidas, três perguntas, Wilson, McNemar na ME-06 |
| 14 | medida | m: o empate no falso jogado | §5 |
| 15 | engenharia | A: a M-65 engolia o Cancelar | §4.4 e M-65: `except Cancelled: raise` nos dois `try` |
| 16 | engenharia | A: âncora e id duravam uma edição | §4.5: `contexto` local; id sem deslocamento; M-44 |
| 17 | engenharia | A: `Ancora.item` com dois ids; a página impressa não existe nos dados | `item: int`, `ItemDeTexto.chave` opaca, `id_do_bloco`; `pagina` (índice do PDF) |
| 18 | engenharia | G: `juncoes` sem tipo; quem muda o texto depois | M-19: o tipo com o comprimento, uma por parágrafo, a ordem das passadas, `_bloco_revisado`, `DERIVADOS_DO_METADATA` |
| 19 | engenharia | G: a M-18 contradizia a ME-04b | M-18: `junctions` só quando não vazia, em qualquer modo |
| 20 | engenharia | G: só o `_process_legacy` tem páginas; ninguém recalculava depois da revisão | §4.3 item 4; M-81 `estrutura_do_documento` memoizada |
| 21 | engenharia | G: o segundo tempo sem requisito; o editor mais lento até a ME-08a | M-82 na ME-04a: `Problema` mutável, seleção por capítulo, `notacao=`, paridade, memo e p95 |

### Rodada 17 — ligação, funções, cabeçalho e exercícios (v1.5 → v1.6): xadrez **não pronto** (1 grave, 2 graves de gramática, 4 médios); medida **a M-58 rebaixada** (3 graves, 4 médios); engenharia **não pronto** (2 altos, 5 médios)

Medido pelos críticos no `.venv`: os 346 da F8.4 (30 barrados: 22 errados e 8 certos; 115 casas erradas, só 28 abaixo de 0,98); `lado_a_jogar.ler` com os sinais de outros idiomas; `_RE_CABECALHO` e os rótulos com os formatos reais.

| # | Crítico | Achado | O que mudou |
|---|---|---|---|
| 1 | xadrez | G: o "mate em n" errado (n de lances brancos; h#, s#; lance-chave; código) | M-17: a estipulação lida, só o `#n` direto conferido, `estipulacao_nao_confere` |
| 2 | xadrez | G: os rótulos reais não casam | M-17: `rotulo_impresso` com a gramática única e `dificuldade` |
| 3 | xadrez | G: o par exercício ↔ solução sem espaço de nomes | M-17: chave (capítulo, número), `indeciso`, ≥ 4 meios-lances, `numero_de_exercicio` |
| 4 | xadrez | M: o resgate com erro correlacionado | M-58: todo lance lido e único; nenhuma casa fraca em lance com alternativa legal; injeção ♗↔♘ |
| 5 | xadrez | M: sinais de lado de outros idiomas e desenhados | M-24: as frases, os símbolos colados ao tabuleiro, a `marca_grafica` — só sugerem |
| 6 | xadrez | M: o cabeçalho falha nos formatos reais; nomes ambíguos | M-16: a gramática de campos, as aberturas com nome, a tabela de grafias, "Game 12" |
| 7 | xadrez | M: o `(D)` por ordem se desloca | §4.5: por igualdade de `board_fen` primeiro; M-22 |
| 8 | medida | G: as top-2 só nas casas fracas erram o alvo | M-57: as 64 casas, em `uint8`, com a `mexida` |
| 9 | medida | G: as top-2 não são de graça (casa vazia, recorte, `virada`) | M-57: a mesma passada, as casas vazias duvidosas, a `virada`; o recorte só com o motor |
| 10 | medida | G: o resgate não se mede nos 346 e tem teto de 8 | M-58 condicional: contada no Yusupov antes; com ≤ 1, `transferida` |
| 11 | medida | M: o L-05 não separava motor de livro | L-05 com o oráculo do python-chess sobre o SAN da camada |
| 12 | medida | M: girar e "sugestão falsa" indefinidos | M-23: 180° sem trocar cores; a falsa definida; 3/N |
| 13 | medida | M: o L-08 com piso baixo e intervalo largo | L-08: baseline da camada, classes com suporte ≥ 5, Δ pareado; M-15 calibrada nos não trancados |
| 14 | medida | M: 18/20 e o McNemar não decidem | M-17 na população toda, com recall; M-73 "não piora" com âncoras congeladas |
| 15 | engenharia | A: o tipo da M-57 e o caminho pelo IR | `LeituraCandidata` em `pagina.py`; `value["candidate"]`; `_figura_do_valor` |
| 16 | engenharia | M: o editor sem alternativas, não dito | §4.2 `ItemDeDiagrama` no editor |
| 17 | engenharia | A: a M-24 não via o conflito; o motor escreveria na `Figura` | M-24: o motor só sugere; `pelo_lance` para toda figura; `ORIGENS_DO_LADO` |
| 18 | engenharia | M: a M-14 sem unidade nem IR | M-14: pontos, recuo em corpos, `style["typography"]` |
| 19 | engenharia | M: a M-16 diferente no leitor e no editor | M-16: `cabecalho.campos` puro; o adaptador escolhe; a chave no editor |
| 20 | engenharia | M: a M-17 sem rótulo e mudando a leitura | M-17: `rotulo_impresso`; as marcas novas só sugerem; `MARCAS_DO_LADO` fica |
| 21 | engenharia | M: fases grandes; a ME-06 não fechava com a M-28 | ME-05 → 05a/05b; a M-14 primeiro na ME-06; a M-28 numa ME-06b que espera a D-1 |

### Rodada 18 — a entrega (v1.6 → v1.7): xadrez **não pronto** (4 graves, 3 médios); medida **o valor não é medido** (4 graves, 3 médios); engenharia **dá para fazer, não como escrito** (3 altos, 3 graves, 1 médio)

| # | Crítico | Achado | O que mudou |
|---|---|---|---|
| 1 | xadrez + engenharia | G/A: a M-40 apontava para estilos que o editor não tem (`enunciado`, `solucao`, `regra`) | M-40 só com estilos existentes e a `Bloco.classe`; `solucao` em `notacao`; `cabecalho-diagrama` |
| 2 | xadrez + engenharia | G/A: `comentario` no editor é itálico e notação: a prosa viraria lance | M-40: `comentario` sem partida → `corpo`; `misto` → `notacao` |
| 3 | xadrez | G: a partida parcial some sem aviso no PGN | M-41: comentário fixo com o texto restante, `Result "*"`, `[PyBoxEstado]` |
| 4 | xadrez | G: os exercícios fora do PGN | M-41: uma partida por exercício, `[FEN]`, `Round`, solução como linha |
| 5 | xadrez | M: cabeçalhos contraditórios e `Round` repetido | M-41: as sete tags, `Event` editorial, `Round` único, `Annotator` |
| 6 | xadrez | M: figurina e Unicode no comentário | M-41: letras inglesas, `1/2-1/2`, opção Latin-1 |
| 7 | xadrez | G: a fila sem tabuleiro e com código cru | M-42: a evidência de xadrez, frase e peso por código |
| 8 | medida | G: o `fila_de_suspeitas.py` não julga suspeita do motor | M-83 `--motor`, por suspeita |
| 9 | medida | G: nem todo código aponta erro | §4.5: três classes; `informa` só no relatório |
| 10 | medida | G: sem métrica da fila nem critério da D-4 | L-18 (precisão, recall incremental, custo, execução), código a código; D-4 na ME-08b |
| 11 | medida | G: prioridade e ordem da fila | M-42: pesos pré-registrados, fora da `assinatura`, τ = 1, primeiro erro e precisão@20 |
| 12 | medida | M: o relatório para engenheiro | M-43: frases para o usuário no topo; números no JSON |
| 13 | medida | M: o PGN só provava consistência | M-41: a árvore do PGN relido contra os exemplos; os lances da camada no PGN; a precisão do `integra` |
| 14 | medida | M: na camada a fila nasce do zero | L-18 (c) ≤ 0,2 por página; o oráculo do L-05 na M-83 |
| 15 | engenharia | A: dispensar com `reviewed` tirava o bloco inteiro da fila | §4.5 e M-42: item próprio, `status` de antes, lote sem o motor, a UI |
| 16 | engenharia | G: a M-67 quebrava o contrato síncrono | M-67: `self.task`, `problemas_do_livro`, a foto, a geração, uma tarefa por vez |
| 17 | engenharia | G: o "Reler o trecho" não usa `--paginas`; preferências velhas | M-64: `Pedido.motor_de_estrutura`, lido do disco na hora; o reler sempre `desligado` |
| 18 | engenharia | G: a M-41 é reescrever o `pgn_io`; o editor não sabe de onde veio o texto | M-41: um escritor, o menu novo, `Origem.leitura` |
| 19 | engenharia | M: onde o motor entra no "Exportar → Livro" | M-48 no `trabalho` depois do índice; "motor cancelado"; M-43 diz quais relatórios; `pico_mb` só local |

### Rodada 19 — as melhorias da Onda 4 (v1.7 → v1.8): xadrez **não pronta** (5 graves, 2 médios); medida **não pronta** (1 bloqueante, 3 graves, 2 médios); engenharia **dá para fazer, não como escrito** (3 altos, 4 graves)

Medido pelos críticos no `.venv`: 941 recortes de símbolo degradados com T = 1,825; os 47 erros de hoje, um a um; 3.000 posições sintéticas com um erro injetado; os 1.270 FEN do Dvoretsky com trocas; o Tesseract `fast` por página; o `--dpi 300` nas 4 páginas.

| # | Crítico | Achado | O que mudou |
|---|---|---|---|
| 1 | medida | B: a M-35 tinha teto zero (a candidata 2 nunca passa do `CONF_MINIMA`) | M-35: a confiança é a massa admitida; k = 12; precedência sobre o `podar` |
| 2 | xadrez | G: o crivo não pode ser por caractere | M-35: autômato sobre as classes, na palavra geométrica, junto com o `podar` |
| 3 | xadrez | G: a gramática não estava escrita; prosa colada | M-35: a gramática inteira; onde age; prosa e rodapé nos testes |
| 4 | xadrez | G: depois de `12.` o crivo não age | M-35: é do `lance_quebrado`; `0`/`O` fora |
| 5 | xadrez | G: o L-06 num número só | M-33 e L-06 por classe de troca (A, B, C), Bonferroni; canonização fora; proibido inserir; `lance_ambiguo`; nunca na camada |
| 6 | xadrez | M: a contagem de capturas dos peões | M-37 com ela (20,8% → 40,4%, zero falso positivo) |
| 7 | xadrez | G: a ME-12 depois do crivo invalidaria a medida | ME-11 → 11a (M-79, M-52) e 11b (M-35, M-55), com a ME-12 no meio |
| 8 | xadrez | M: a ordem pelo valor ao leitor | roadmap: ME-15 → ME-16 → ME-11a → ME-12 → ME-11b → ME-13 → ME-14 → ME-10 |
| 9 | medida | G: o teto de cada fase nos 47 erros | L-03 5c com o critério dos 10% e os tetos; M-62, M-77 e M-37 viram conserto |
| 10 | medida | G: o m = 8 errado | L-03 1b: m = 6; L-17 com α próprio |
| 11 | medida | G: a M-76 repetiria a PD-16 | M-76 como ajuste fino, rehearsal, portão de não desaprender, `a–h`/`1–8` no L-07 |
| 12 | medida | M: o `best` não é tempo, é instalar | D-8; triagem só de prosa |
| 13 | medida | M: a maior massa de prosa sem fase | M-85 (conserto da linha só de pontuação) |
| 14 | engenharia | A: a suíte do AbbyChessCraft não passa pelos caminhos da Onda 4 | roadmap item 7: os testes dele por fase, `ABBY_PORTAO=1 -m livro_real` na ME-15/16, aviso na ME-12/14 |
| 15 | engenharia | A: falta a decisão para a mudança intencional | D-7 (propaga ou só no PyBoxEditor) |
| 16 | engenharia | A: variantes como mudança direta | M-84 `VariantesDeLeitura` com padrão de hoje; a M-52 convive; a M-30 vira fábrica em `core.lexico` |
| 17 | engenharia | G: cache, prazo e disjuntor | M-84 (a identidade no cache, medida sem cache, `disjuntor_disparou`); M-62 (a segunda passada devolve a primeira) |
| 18 | engenharia | G: a M-62 no módulo errado | `core/trama.py` |
| 19 | engenharia | G: onde mora a M-59 e o efeito no AbbyChessCraft | `core/figura_do_tabuleiro.py`; o lado por legalidade e a D-7 |
| 20 | engenharia | G: os eventos do motor entrariam no treino e no Ctrl+Z | M-33: `user="motor"`, idempotente, fora do treino, da pilha e do gate |

### Rodada 20 — o contrato de dados, os limiares e o teste da spec (v1.8 → v1.9): xadrez **contrato não pronto** (4 graves, 3 médios); medida **não coerente** (4 graves, 3 médios); engenharia **a M-47 nasceria vermelha** (protótipo rodado: 10 passam, 3 falham; 5 graves, 1 médio, 1 grave de tipos)

| # | Crítico | Achado | O que mudou |
|---|---|---|---|
| 1 | xadrez | G: `Variante.filhas` ambíguo (filhos × irmãos) | §4.5: `filhas[i]` são as alternativas a `lances[i]`, irmãs no `GameNode` |
| 2 | xadrez | G: faltavam comentário e NAG iniciais e o rótulo de ramo | `Variante(..., comentario_inicial, nags_iniciais, rotulo, coordenada)`; M-41 |
| 3 | xadrez | G: a invariante 21 contradizia `origem=proposto` | 21 reescrita |
| 4 | xadrez | G: a partida sem resultado | `resultado`, `ultimo_lance_jogado`; `resultado_contradiz_posicao` |
| 5 | xadrez | M: o lance sem número e lado lidos | `Lance(..., numero, lado, ...)`; `numero_fora_de_ordem` |
| 6 | xadrez | M: faltavam invariantes | 25 (posição nunca inventada) e 26 (conservação dos tokens) |
| 7 | xadrez | M: classes e códigos | `parentese_sem_par` em `aponta_erro`; `lacuna`; `estipulacao_nao_confere` em `pede_decisao`; `xeque_nao_confere`, `diagrama_sem_par`; o glossário escrito (§8) |
| 8 | medida | G: a conta do α não fechava (m 6 × 8; a ME-14 consultava duas vezes; a L-06 com α/3) | L-03 1b: m conta consultas; ME-14 uma consulta (k = 3); L-06 com α/m (115/121); M-60 com `teste` |
| 9 | medida | G: "melhoria pelo L-03" não valia para metade | L-03 3 por oportunidades do domínio; ME-10 e ME-13 fora de "a régua não decide"; ME-12 no por construção, o renderizado só na L-07 |
| 10 | medida | G: a frase de poder da L-07 falsa com o Holm | L-07 com n por α/K e o erro de base (~400–600); L-13 só com recall ≥ 0,90 ou n ≥ 800 |
| 11 | medida | G: a L-05 sem piso | L-05: `confere` ≥ 221 das 232 |
| 12 | medida | M: L-18 com dois critérios e n pequeno | (b) ≥ 4 de 11 com intervalo; (a) livros inteiros, n < 30 "não medido" |
| 13 | medida | M: fases sem limiar | L-19 (não inferioridade), L-20 (diagramas por construção), L-21 (não desaprender) |
| 14 | medida | M: o selo não se executava | L-03 1b: só bit, estimativa e SHA; JSON em `selado/`; capítulos com sal; a ME-18 abre |
| 15 | medida | — | §7b a matriz de decisão; os números de base com o universo |
| 16 | engenharia | G: 8 células de Verificação fora da gramática; o `;` dentro de parênteses | gramática: `;` fora de parênteses; as 8 células corrigidas |
| 17 | engenharia | G: uma exigência passava sem ser vista (M-67) | o teste pelo nome; crase de `tests/`, `scripts/`, `::` que não casa é erro |
| 18 | engenharia | G: `core/trama.py` e `fontes_de_diagrama.json` já existem | §4.7: `densidade_de_trama` e a chave `fora_do_treino` |
| 19 | engenharia | G: a §4.7 ilegível por máquina; homônimos | §4.7 reescrita: um nome por linha, tipo, módulo dono, fase, "fica se recusada"; regras por tipo, sem `git` nem `--help` |
| 20 | engenharia | G: "`fechada*` presentes" contradizia a recusa | M-47: os estados; a ME-00a escreve `em andamento` |
| 21 | engenharia | M: nomes faltando; `codigo_do_simbolo` colide com a paleta | §4.7 completa (`estruturar` em `motor.py`, `Sinais`, `Exercicio`, as variantes, os parâmetros, as variáveis); `codigo_nag` |
| 22 | engenharia | G: a §4.5 dava nomes, não tipos | §4.5b o modelo tipado, `EstruturaDoLivro.marcas`, o `id` único da partida, o `EstruturaNoIR` |

### Rodada 21 — o veredito final (v1.9 → v2.0): xadrez **aprovado com ressalvas**; medida **aprovado com ressalvas**; engenharia **aprovado com ressalvas** — as 15 ressalvas entraram

O crítico de xadrez testou 5 trechos reais (Nunn p237, Dvoretsky, um livro em português, um de aberturas, um de táticas): os três primeiros saem certos, e os dois que quebravam (o tronco de aberturas e o "mate em 2" curto) estão consertados abaixo. O de engenharia atualizou o protótipo do teste da spec para a §4.7 nova: nenhum nome existe em `1869944`, e as três falhas que restavam (chave de JSON, constante anotada, contagem dos códigos) estão resolvidas abaixo. O de medida conferiu a §7b contra os L-nn e o "Pronto quando".

| # | Crítico | Ressalva | O que mudou |
|---|---|---|---|
| 1 | xadrez | o piso de 4 meios-lances matava o `#n` curto; o lado por convenção de problemista | M-17: com a chave única, a linha inteira basta (2n − 1 no `#n`); o lado pela M-24/M-49 |
| 2 | xadrez | o título com lance do livro de aberturas não entrava no replay | M-20: o título com lance ancorado no tronco; o título não abre partida; invariante 26 |
| 3 | xadrez | um símbolo, dois sentidos (`△▼`), NAG de lado faltando (`⯹ ⟳ ⨁`), `⊕` × `⨁`, `=/∞` | M-10: a tabela única por posição; M-54 com `⨁` |
| 4 | xadrez | a conta de promoção contava o bispo duas vezes | M-70: Σ só sobre Q, R, N; o teste dos três bispos |
| 5 | xadrez | as regras de token por fechar | invariante 26 com rótulo e resultado; M-20 resultado no fim fecha; M-13 exclui `e4)`; M-12 geometria de peão e inclusão de conjuntos, resíduo indeciso na ME-03b; `P` holandês na M-27 e na M-35; L-04 com o teto de `nao_ancorado` |
| 6 | medida | a L-18 (b) inalcançável | recontar a notação no `HEAD`, regra relativa ao teto |
| 7 | medida | a L-01 da ME-12 de dois jeitos | uma linha: melhoria (o peso novo também) |
| 8 | medida | a ME-10 com duas réguas de α; a L-14 inalcançável | L-14 no mesmo Bonferroni (121); o redesenho esperado em `propor` |
| 9 | medida | a L-12 citava a partida antes da ME-04a | L-12 em duas partes, por fase |
| 10 | medida | números soltos | L-05 sobre o recontado; ME-04a por censo; tetos da 5c; M-51 tira as classes raras do portão; M-17 descritiva; §8b os riscos aceitos; §1 a natureza dos ganhos |
| 11 | engenharia | a M-47 não via constante anotada nem chave de JSON | §4.7: `AnnAssign`; chave no JSON carregado |
| 12 | engenharia | a ME-00a com decisões sem dono | `repositorio_do_abbychesscraft`, `PYBOXEDITOR_ABBY_DIR`, `--comparar-com` com `append`, `--linha`, `--paginas`; M-78 sem o "e no A/B" |
| 13 | engenharia | a fase de cada nome; a árvore da §4.2 | `SuspeitaDeEstrutura` na ME-04a; §4.2 com `motor.py` e a `Ancora` em `itens.py`; referência adiantada |
| 14 | engenharia | os códigos: 19, 15 ou 20 | 19, numa lista só, com a contagem conferida pela M-47 |
| 15 | engenharia | resíduos de texto | §4.3 "salvo a M-84"; ME-00c no item 7; M-31 numa consulta; "controles (A) e (B)"; `Origem.leitura` na ME-08a; o `lex` desce a `_ler_linha`; os tipos dos campos da M-84 |

### Rodada 22 — a régua do ganho no real ampliado (v2.0 → v2.1): xadrez **aprovado com ressalvas** (7 graves, 2 médios, 1 menor); medida **não aprovado** (1 bloqueante, 5 graves, 3 médios, 1 menor); engenharia **não aprovado** (2 bloqueantes, 4 graves, 5 médios, 1 menor) — as ressalvas entraram, três delas em parte

A rodada leu o rascunho da v2.1, escrito depois de a ME-02a parar na L-09 e de o usuário responder
"Mudar a spec" e "Ampliar o real", com a medida da contaminação página a página (o registro da
ME-02a). O crítico de medida simulou o L-03 com hipótese nula verdadeira (4 livros, 1.500 a 2.000
repetições): o bootstrap estratificado dava 8,3%, 4,6% e 2,8% de falso ganho a α/6 com 3, 4 e 5
páginas por livro, e a troca de sinal, 0,45–0,7%. O de xadrez rodou o classificador do `ocr_ab` em
amostras e leu o *Calculation* a 2× e a 6×. O de engenharia rodou o teste da spec, conferiu o esquema
`ocr-corpus/v1`, a rodada e o coletor, e achou o erro do registro da ME-02a (a rodada lê o PDF a 300
dpi, não as imagens a 150). Três ressalvas entraram em parte (2, 12 e 19), com a razão na coluna.

| # | Crítico | Ressalva | O que mudou |
|---|---|---|---|
| 1 | medida | bloqueante: o bootstrap estratificado por livro, com 3 a 5 páginas por estrato, é anticonservador | L-03 item 3: decide a troca de sinal pareada por página (100.000 permutações, α/6 bilateral); o bootstrap só descreve; os 10% na estimativa pontual |
| 2 | medida | o `teste` se deduz do sorteio público menos o `dev` | M-86: o `teste` e os lotes pelo HMAC do sal, e no git só a contagem e o HMAC da lista. **Em parte**: o sal fica com o usuário se ele quiser (o molde da ME-01); senão a primeira sessão anotadora o gera, e a cegueira é de procedimento (risco 2) — o usuário está em controle remoto, e a fase não deve esperá-lo |
| 3 | medida | a divisão por página contra a invariante 13 | a exceção escrita (M-86, L-03 itens 1 e 6, §8): a ≥ 20 páginas ou noutro capítulo, nenhuma lista, léxico ou regra do `dev` |
| 4 | medida | a marca de dúvida passa no vazio; a regra por família não é monótona | L-22: `⟦?⟧` conta como discordância; uma regra por família (Clopper-Pearson ≤ 1/10 da taxa de produção no `dev`), n ≥ 300, as famílias espaço e caixa; §4.6d (f): sai só o token, e as marcas ≤ 1% da página |
| 5 | medida | o viés entre os braços se mede | L-22: o par de 11-09 nas páginas de validação, a diferença entre os Δ ≤ 2 erros, as coincidências ≤ 0,2 a cada 1.000; o N2 trocado pelo N1 e pelo N4_134 |
| 6 | medida | a impressão exata enxerga um caminho de coleta só | L-23 (a): a máxima entre 150, 200 e 300 dpi e ±1 px; os controles com os boxes do OpenCV e rotuladas promovidas; ≥ 10 páginas por livro e o estrato "parcialmente visto"; reconferida a cada consulta; a recusa antes do sorteio |
| 7 | medida | o poder: os 150 erros não se alcançam na prosa nem no NAG | L-23 (b) e risco 9: o MDE ≈ 3,5·√(D·d) e a projeção; 5c: a oportunidade abaixo do MDE fecha "sem poder" sem consultar; o lote pode trazer um livro |
| 8 | medida | a L-01 favorece o peso que decorou as páginas | M-34, M-76, §7b e ME-12: a L-01 também no `dev` do real ampliado, a Aagaard p30 à parte; risco 10; a PD pré-registrada no L-03 item 2 |
| 9 | medida | o idioma | M-86: o idioma no manifesto; 5b e §7b: a prosa conta só o inglês, o português à parte, o pareto dele depois da ME-13 |
| 10 | medida | a consulta da ME-10, a D-1, a trama, as sessões do `dev` | §7b: a consulta única da ME-10 abre os dois `teste` e conta uma; a D-1 já estava em "usa se houver", e a ME-02c o diz; a trama fora do real ampliado (M-62, M-87, D-1); §4.6d (e): sessões novas no `dev` |
| 11 | xadrez | o domínio da notação pelo classificador do `ocr_ab` erra nos dois sentidos | M-86: os tokens de `tokens_da_regua.py`, congelados pelo SHA; o `ocr_ab` só no corpus de 4 páginas |
| 12 | xadrez | a tabela de sinais não é fechada (`Δ`/`△`, `†`/`✝`, o roque) | §4.6d (c): um código por sinal; as equivalências na `EQUIVALENCIAS` de `real_ampliado.py`; a página de símbolos no manifesto. **Em parte**: o `_TIPOGRAFIA` do corpus de 4 páginas não muda — mudá-lo mexeria na base da L-01 |
| 13 | xadrez | 300 dpi é só 2× de uma página de 150 dpi | M-87 e §4.6d (e): ≥ 4× o pixel original, em ladrilhos de meia linha; a segunda passada a 6–8× |
| 14 | xadrez | a validação quase não tem os sinais difíceis | L-22: as rotuladas também a 150 dpi em 1 bit; os pares de confusão, ≥ 30 de cada lado; o par que não passa vira uma classe só |
| 15 | xadrez | o agente sabe xadrez: a verdade e a ME-10 circulares | §4.6d (d)(e): nada se decide pelo jogo; uma sessão lê ladrilhos de ¼ de linha embaralhados; a adjudicação vê só o ladrilho; o L-06 real só com essa verdade (§7b, risco 8) |
| 16 | xadrez | tirar a linha com dúvida tira a notação densa | §4.6d (f): só o token, com as leituras admitidas; as marcas por família e livro, e acima de 5% a família fica "não medida" |
| 17 | xadrez | tabela, partida em colunas, coordenadas, ornamentos, versalete, `½`, `†` | §4.6d (a), (b) e (c) |
| 18 | xadrez | na ME-12, a conta por caractere dilui o ganho dos sinais | §7b, M-76 e ME-12: lances inexatos por 100 lances; o CER de notação e o NAG-F1 como relato; a 5c nessa métrica |
| 19 | xadrez | três livros da Quality Chess; o escopo; a grafia antiga | M-86: o mesmo número de páginas por família tipográfica; L-03 item 6: "sem notação descritiva e sem diagrama"; §4.6d (b): `idéia` fica. **Em parte**: a cota é uma por família, e não o teto de ⅓ — com as famílias que sobram fora do treino, dá o mesmo ou menos |
| 20 | xadrez | as aberturas de lição não saem do real ampliado | como a 10 |
| 21 | engenharia | bloqueante: o `ocr-corpus/v1` não aceita o que a M-86 descreve | M-86: o esquema `pyboxeditor.real-ampliado/v1` e o manifesto derivado pelo `--rodada`, com `page_index_base: 0`; `pasta_dos_livros`, `PYBOXEDITOR_LIVROS_DIR` e `--rodada` na §4.7; o SHA que não confere é "PDF ausente" |
| 22 | engenharia | bloqueante: o `teste` à vista (o git, a chave `paginas`, o sal) | M-86: no git só o `dev` e o HMAC; as obras recusadas inteiras durante a série; a chave `paginas` sai da §4.7 (a recusa por página, só depois do selo, na ME-18); o sal como na 2 |
| 23 | engenharia | a consulta selada sem dono; dois contadores | §4.7: `--teste`; o contador da série no manifesto, o do `conjunto.json` congelado em 0; `::test_teste_grava_so_o_bit`, `::test_setima_consulta_recusada` |
| 24 | engenharia | um livro não é um arquivo | M-86: a obra com todos os SHA; o miolo do Complete sem as p1721–1984; as 4 páginas do corpus fora pela obra |
| 25 | engenharia | o `promover` não consulta a proveniência | M-86: o `promover` recusa a origem de livro recusado; L-23 (a) contra as quarentenas e a lista da ME-12; a recusa no passo (3) da ME-02c, antes do sorteio; `::test_promover_recusa_o_livro_de_regua` |
| 26 | engenharia | o manual contra o formato das referências e o hífen | §4.6d (a)(b): um parágrafo por linha; a palavra hifenizada inteira; M-86: a rodada com `--com-lexico`, `--camada nunca` e 300 dpi |
| 27 | engenharia | `pasta_do_real_ampliado()` sem padrão nem conftest | M-86 e §4.6b: `data_dir()/real_ampliado`, reapontada pela suíte (`::test_pasta_reapontada_pela_suite`); o `--faixas` grava lá |
| 28 | engenharia | os testes da M-87 sem código para testar | §4.7: `--disputas`, `--trancar`, `construir_parser`; os testes de cegueira por espião |
| 29 | engenharia | a ordem e as saídas da ME-02c | o passo da trama; a parada pela régua da L-23 (a) ou por menos de 4 livros ou 2 famílias; o termo e a exceção no `CONTEXT.md` |
| 30 | engenharia | o registro da ME-02a diz que a rodada lê a 150 dpi | corrigido: a rodada lê o PDF a 300 dpi, e a L-01 vê os recortes da base (risco 10) |
| 31 | engenharia | a ME-12 com o domínio errado | como a 18 |
| 32 | engenharia | restos de texto | §3 "M-62, M-87"; 5c, a ME-11b no real ampliado; §7b, o α da ME-16 "—"; no roadmap, "Como uma fase fecha" item 4, Riscos, Paralelismo, ME-13 e a coluna "Pendente de" da ME-02a; D-1 |
