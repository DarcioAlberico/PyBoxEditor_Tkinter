# Contexto de domínio — OCR editorial de livros de xadrez

Este arquivo registra somente o vocabulário e as invariantes do produto. Detalhes
de implementação pertencem às specs e aos ADRs.

## Glossário canônico

- **Documento-fonte**: PDF ou imagem original recebido pelo usuário. É a evidência
  imutável que não pode ser substituída por uma versão corrigida.
- **Página**: unidade física do documento-fonte, com imagem, dimensões, número
  físico e, quando existir, camada de texto original.
- **Camada tipográfica**: camada de texto que é o texto composto do livro — o
  PDF nascido digital, com fonte de texto, fonte de figurina e diagrama em fonte
  de xadrez —, e não o OCR de fábrica (texto invisível sobre a imagem, fonte
  sintetizada pelo ClearScan). Só ela é lida como texto; a página que não a tem
  vai ao OCR, e a régua que decide é por página.
- **Região**: área semântica da página, como prosa, título, cabeçalho, rodapé,
  legenda, notação, tabela ou diagrama.
- **Glifo**: símbolo visual individual reconhecido na página. Pode ser letra,
  pontuação, peça figurativa, marcador ou símbolo de avaliação.
- **Linha**: sequência visual de glifos alinhados na página.
- **Palavra**: grupo de glifos separado por espaço visual ou regra editorial.
- **Parágrafo**: unidade de leitura formada por uma ou mais linhas relacionadas.
- **Notação**: texto que representa lances, variantes, comentários e símbolos de
  uma partida; pode usar SAN, LAN, figurinas ou convenções do livro.
- **Diagrama**: representação visual de uma posição de xadrez, incluindo casas,
  peças, coordenadas, setas, destaques e legenda associada.
- **Evidência**: observação preservada do documento-fonte, incluindo recorte,
  coordenadas, camada de texto, hipótese de engine e confiança.
- **Hipótese**: uma leitura possível para uma região, linha, palavra, glifo ou
  posição, sempre identificada por sua origem.
- **Alinhamento**: correspondência auditável entre duas leituras, explicitando
  inserções, remoções, substituições e expansão de ligaduras.
- **Fusão**: decisão que compara hipóteses de fontes diferentes usando domínio,
  confiança, consenso e evidência textual/visual, sem eliminar as alternativas.
- **Sequência de notação**: conjunto estruturado de tokens de xadrez, variantes,
  comentários e anotações, mantendo a grafia original e a forma normalizada.
- **Orientação do diagrama**: informação sobre qual lado do tabuleiro está embaixo,
  confirmada por coordenadas ou explicitamente marcada; ausência de evidência é
  incerteza, não uma orientação padrão silenciosa.
- **Posição candidata**: conjunto de hipóteses top-k para as 64 casas de um
  diagrama, antes da decisão editorial do FEN.
- **Estado de revisão**: situação que informa se um diagrama foi aceito
  automaticamente, precisa de conferência, foi revisado ou permanece sem solução.
- **Anotação visual**: seta, destaque, coordenada ou legenda associada ao
  diagrama, preservada como metadado e não confundida com peça.
- **Decisão**: hipótese escolhida pelo pipeline ou pelo revisor, sem apagar as
  alternativas e a evidência anterior.
- **Suspeita**: decisão que precisa de revisão humana por baixa confiança,
  conflito, geometria anormal ou regra de domínio violada.
- **Correção editorial**: alteração explicitamente confirmada pelo revisor,
  vinculada à evidência e ao motivo da mudança.
- **Fila de revisão**: conjunto ordenado de suspeitas e decisões pendentes,
  navegável por página, região, tipo de erro e severidade.
- **Documento editorial**: representação estruturada do livro já reconstruído,
  independente do formato final de exportação.
- **Exportação**: transformação do documento editorial em PDF pesquisável, DOCX,
  EPUB ou HTML, preservando texto, layout, diagramas e proveniência quando o
  formato permitir.

## Termos adicionais da Fase 5 e 6

- **Evento de revisão**: registro append-only de uma decisão humana, com valor anterior, novo valor, motivo, usuário, data e origem.
- **Projeção editorial**: estado atual reconstruído aplicando eventos sobre o documento intermediário; o diário histórico permanece.
- **Modo de exportação**: `faithful`, `clean` ou `hybrid`, definindo a relação entre fidelidade visual, leitura e auditoria.
- **Correção de treino**: decisão editorial confirmada que pode ser reutilizada
  como dado supervisionado, mantendo sua origem, domínio e autor.
- **Amostra ativa**: caso escolhido para revisão ou treino pelo valor combinado
  de incerteza do modelo e impacto editorial, não por ordem de página.
- **Holdout real**: conjunto de documentos-fonte nunca usado para ajuste, separado
  de dados sintéticos e protegido contra vazamento por livro, editor, fonte ou layout.
- **Calibração por domínio**: ajuste da confiança para que sua escala tenha o
  mesmo significado em prosa, notação, diagramas e demais domínios.
- **Manifesto de pesos**: identidade verificável de um peso, incluindo checksum,
  schema, pipeline, configuração e domínios compatíveis.
- **Contrato de cache**: identidade de um resultado que inclui entrada, código,
  schema, modelo e configuração; mudar qualquer um invalida o resultado anterior.
- **Orçamento de recursos**: limite efetivo de memória e workers por engine, usado
  para evitar concorrência que exceda a máquina disponível.
- **Pacote de modelo**: conjunto distribuível de pesos e manifesto verificável,
  instalável sem depender de caminhos do ambiente de desenvolvimento.
- **Protocolo de benchmark**: conjunto imutável de corpus, idioma, resolução,
  pré-processamento e política de revisão que todos os engines devem compartilhar.

## Termos da revisão geral 2

- **Escrita atômica**: gravação por arquivo temporário na mesma pasta e troca no fim, de
  modo que o destino tem sempre o conteúdo antigo inteiro ou o novo inteiro
  (`core.escrita_atomica`, RG-03).
- **Identidade do diário**: os doze primeiros dígitos do `source_sha256` do livro de
  origem, no nome do diário de revisão (`<saida>.<sha12>.review.jsonl`); a versão do
  pipeline não muda a identidade.
- **Sessão de revisão**: a `ReviewSession` aberta sobre um documento editorial e o diário
  dele (não confundir com a `DocumentSession` da janela principal).
- **Rascunho**: o autosave da sessão de documento ou do editor.
- **Ilha**: a parte do XHTML que o dialeto do editor não modela e guarda como veio (no
  código, `IlhaBruta` no bloco e `Trecho.ilha` inline).
- **Capítulo em modo código**: capítulo guardado inteiro como XHTML (`Capitulo.texto_cru`,
  `blocos=[]`), porque não coube no dialeto ou foi editado no código.
- **Dialeto**: o subconjunto de XHTML que o modelo do editor representa por blocos e
  trechos.
- **Passada de livro**: transformação que olha mais de uma página (juntar parágrafo
  partido entre páginas, lado a jogar pelo lance seguinte).
- **Medidas da linha**: os vetores paralelos ao texto de uma linha (`pesos`, `lacunas`,
  `caixas`, `inicios`), um valor por caractere (não confundir com "medida", a medição de
  uma fase).

## Termos do motor de estrutura

- **Estrutura do livro**: as partidas como árvores de lances, com variantes, comentários, NAGs e
  resultado; a ligação de cada diagrama; a função de cada parágrafo; os pares exercício ↔ solução; e
  as suspeitas (`EstruturaDoLivro`, `core/estrutura/`). É derivada do texto e recalculada, nunca
  gravada como verdade.
- **Marca de estrutura**: a função de xadrez de um parágrafo (`principal`, `variante`, `misto`,
  `comentario`, `titulo`…), com sinal e confiança (`MarcaDeEstrutura`, no IR em
  `metadata["estrutura"]` e projetada em `style["chess_role"]`); distinta do `papel` do IR
  (cabeçalho, rodapé, legenda), que tem precedência; nunca muda o texto.
- **Ligação de diagrama**: o veredito de uma figura de tabuleiro contra a árvore — `confere` (a
  posição é a de um nó, com o caminho até ele em SAN), `difere` (até duas casas diferentes da posição
  do texto, com a peça do replay entre as duas leituras da casa), `difere_por_marca`, `posicao_nova`,
  `indeciso`, `sem_lance` — e a orientação e o lado que o replay escolhe (`LigacaoDeDiagrama`,
  `core/estrutura/ligacao.py`). Só sugere: a figura nunca muda por ela; o lado da legenda vence o do
  lance, e o conflito vira `lado_sugerido` (M-24).
- **Cabeçalho de partida**: os campos que o livro imprime antes de uma partida ou de um estudo — os
  jogadores (ou o autor do estudo), o rating, o ECO, o evento ou o lugar, o ano e o resultado —, cada
  um com a âncora no texto (`cabecalho.campos`, `PartidaDoLivro.cabecalho`); é a função
  `cabecalho_partida` do parágrafo, nunca `titulo`. É sugestão (`confirmado` falso) até o usuário
  confirmar; a chave de índice do jogador é do editor, pela tabela de grafias.
- **Rótulo impresso**: o número de um diagrama ou exercício como o livro o imprimiu ("16-46 W?",
  "Ex. 1-5", "Test 3, position 5", "★★"), lido por uma gramática só (`exercicios.rotulo_impresso`):
  o número composto dá o capítulo; o lado e a dificuldade vão a campos próprios, nunca ao número.
- **Par exercício ↔ solução**: o exercício (rótulo, enunciado, diagrama) e a solução de mesmo
  número, pela chave (espaço de nomes, capítulo ou teste, número) e pela linha da solução legal no
  diagrama do exercício (`Exercicio`); colisão ou falta de capítulo é `indeciso`, nunca o número nu
  no livro inteiro. O enunciado só sugere o lado.
- **PGN do livro**: o PGN que o escritor do motor (`core/estrutura/pgn_do_livro.py`) tira da árvore —
  uma partida por partida e uma por exercício, as sete tags, `Round` "capítulo.partida" único no
  livro; a partida `parcial` sai até a parada, com o aviso e o texto do livro dali em diante. O
  "Exportar PGN do capítulo…" e o "Exportar PGN do livro…" do editor saem dele; o PGN da janela
  principal (`core/pgn.py`, o da página) é outro e não muda.
- **Real ampliado**: páginas digitalizadas dos livros do usuário, fora do treino, transcritas por
  duas sessões de agente cegas ao OCR e validadas em páginas de verdade conhecida; a régua que
  decide se uma melhoria da leitura entra (motor de estrutura, M-86). Divide-se em `dev`, público, e
  `teste`, de que o repositório só guarda a contagem e o HMAC da lista. Distinto do corpus real de 4
  páginas, que segura o "sem piora".

## Invariantes do domínio

1. A imagem e o texto original do documento-fonte nunca são destruídos.
2. Uma correção manual tem precedência até que o usuário peça reprocessamento.
3. Notação e diagramas são domínios de xadrez; não devem ser tratados como prosa
   genérica sem deixar a decisão explícita.
4. Toda saída editorial deve conseguir apontar de volta para página e região de
   origem.
5. Confiança é evidência para priorização, não autorização para corrigir
   silenciosamente.
6. A mesma decisão editorial deve alimentar todos os formatos de exportação.
7. Um classificador visual não pode criar uma peça ausente apenas para satisfazer
   a legalidade; legalidade filtra candidatos observados.
8. Todo diagrama materializado tem estado de revisão e referência à imagem de
   origem, mesmo quando aceito automaticamente.
9. Eventos de revisão não apagam decisões anteriores; desfazer também é evento.
10. Todos os formatos percorrem a mesma sequência ordenada de blocos editoriais, e as
    páginas na ordem do `page_index`, que o documento fixa ao ser construído (RG-17).
11. Uma saída limpa pode ocultar a auditoria visualmente, mas nunca a destrói no
    documento editorial ou no diário de revisão.
12. Dados sintéticos não substituem holdout real nem podem contaminar sua medição.
13. Um split não separa amostras que compartilham livro, editor, fonte ou layout. Exceção
    escrita: o **real ampliado** se divide por página dentro do livro — o `dev` ajusta regra,
    não peso, nenhuma lista ou léxico sai dele, e a decisão vale só para aqueles livros.
14. Peso sem checksum e compatibilidade declarados não pode ser promovido a produção.
15. Comparações entre engines usam a mesma entrada, resolução, idioma e política de saída.
16. Um release só é promovido depois de passar o smoke test e os gates de qualidade.
17. Gravação interrompida deixa o arquivo anterior do usuário intacto; no diário de
    revisão, que só acrescenta, legível até o último evento completo (revisão geral 2,
    RG-03).
18. Nenhum caminho vindo de pacote ou de HTML importado sai da raiz dele: a raiz do
    pacote, ou a pasta que o usuário escolheu (revisão geral 2, RG-04).
19. O diário de revisão é de um documento só: a identidade vai no nome
    (`<saida>.<sha12>.review.jsonl`), o diário de outro documento nunca recebe escrita, e
    uma correção que tem sucessora nunca se aplica sozinha (revisão geral 2, RG-07).
20. Abrir e salvar um livro sem editá-lo não perde, calado, o que o editor leu: o atributo
    que o dialeto conhece volta como veio, o que ele não conhece leva o elemento a ilha, e
    a perda que sobra é avisada no relatório (revisão geral 2, RG-10).
21. Um lance é `jogado_lido` só se o texto lido, sem troca, é legal na posição do nó pai. Um
    `proposto` vem de uma candidata observada ou de uma troca de um caractere da tabela da M-21,
    entra na árvore só em `aplicar`, com a leitura anterior guardada como alternativa. Nada se
    insere sem um box lido; a legalidade nunca cria lance, peça nem casa — amplia a 7 (motor de
    estrutura, ME-04a).
22. Marca de estrutura não muda o texto: o modo `marcar` sai, byte a byte, igual ao `desligado`
    (motor de estrutura, ME-04c).
23. Campo de cabeçalho de partida tem âncora no texto do livro (o valor é o trecho impresso, com a
    página e o item); sem evidência, fica vazio (motor de estrutura, ME-06). O lido pelo OCR só vai às
    tags do PGN (`White`, `Black`, `Event`, `Site`, `Date`) depois de confirmado; antes, vai como
    comentário — e, até a ME-08a dar ao editor a `Origem.leitura`, o bloco importado do documento
    editorial conta como lido pelo OCR (ME-09).
24. A estrutura é derivada: recalcula-se do livro; o que persiste é a decisão humana sobre ela
    (motor de estrutura, ME-04c).
