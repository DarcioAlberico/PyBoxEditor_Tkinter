import os
import cv2
import numpy as np
import uuid
import glob
from concurrent.futures import ThreadPoolExecutor
from typing import Dict, Tuple, List, Optional

from core.log import logger

log = logger(__name__)


#: Não alfanuméricos que ainda cabem num nome de pasta legível.
#:
#: São os que este material cola no caractere seguinte: o hífen da notação longa
#: (`Rf1-g1`) e o par de avaliação `+-` / `-+`. Sem eles a base guardava
#: `ligature_hex_002d0067` no lugar de `ligature_-g` — e quem revisa a base a
#: olho lê o nome da pasta, não este arquivo.
#:
#: **A lista é fechada de propósito**, e é curta porque um candidato novo tem de
#: passar por três filtros:
#:
#: - **legal no Windows**: `\ / : * ? " < > |` não são nome de pasta, e ponto ou
#:   espaço no fim somem sem aviso;
#: - **inerte no `glob`**: o `_pngs` do `dataset_check` monta o padrão com o
#:   caminho inteiro, então `*`, `?`, `[` e `]` no nome da pasta virariam
#:   curinga e a classe apareceria vazia;
#: - **nunca `_`**: é o que garante que um nome legível não comece por `hex_` e
#:   seja lido de volta como hexadecimal.
EXTRAS_LEGIVEIS = "+-"


def _nome_de_amostra(nome: str = "") -> str:
    """
    Como o PNG da amostra se chama: o nome de origem, ou um UUID.

    **Só-ASCII e sem separador de caminho**, e as duas exigências têm cicatriz.
    O `cv2.imwrite` devolve `False` em vez de levantar quando o caminho não é
    ASCII no Windows, e foi assim que a pasta `lower_ä` da base ficou vazia —
    as amostras eram descartadas em silêncio. E um nome vindo de fora que
    trouxesse `..` ou uma barra escreveria fora da pasta da classe.

    Nome que não sobrevive à limpeza vira UUID, que é o que sempre foi.
    """
    limpo = "".join(c for c in os.path.basename(nome or "")
                    if c.isascii() and (c.isalnum() or c in "-_."))
    limpo = limpo.strip(".")
    if limpo.lower().endswith(".png"):
        limpo = limpo[:-4]
    return f"{limpo[:80]}.png" if limpo else f"{uuid.uuid4()}.png"


def char_to_folder(char: str) -> str:
    """
    Converte um caractere em um nome de pasta seguro para Windows,
    diferenciando maiusculas de minusculas.
    Mantem apenas alfanumericos ASCII puros como legiveis.
    Todo o resto vira 'sym_{ord}'.
    Ligaduras (len > 1) viram 'ligature_{char}'.
    """
    if not char:
        return "unknown"

    # Ligaduras (ex: 'fi', 'ffi', 'f7', '-g')
    if len(char) > 1:
        # Cabe no nome da pasta e fica legível. O teste já foi `isalpha()`, que
        # jogava 'f7' — casa de xadrez, comum como box único nestes livros — no
        # ramo hexadecimal; depois `isalnum()`, que fazia o mesmo com '-g'.
        if char.isascii() and all(c.isalnum() or c in EXTRAS_LEGIVEIS
                                  for c in char):
            return f"ligature_{char}"
        # Hex de largura fixa: com largura variável a volta é ambígua
        # ('ab' + 'c' e 'a' + 'bc' geram a mesma cadeia).
        hex_str = "".join(f"{ord(c):04x}" for c in char)
        return f"ligature_hex_{hex_str}"

    # Apenas A-Z, a-z e 0-9 sao mantidos "legíveis"
    if 'A' <= char <= 'Z':
        return f"upper_{char}"
    elif 'a' <= char <= 'z':
        return f"lower_{char}"
    elif '0' <= char <= '9':
        return f"digit_{char}"
    else:
        # Qualquer outro (acentos, simbolos, pontuacao, espaco) vira codigo ASCII
        return f"sym_{ord(char)}"


class NomeDePastaInvalido(ValueError):
    """O nome da pasta não corresponde a nenhum caractere conhecido."""


# Pastas de formatos antigos cujo caractere real foi confirmado olhando as
# amostras. 'sym_f7' guardava 127 imagens da casa de xadrez "f7"; como
# chr(int("f7")) levanta ValueError, elas viravam "?" e colidiam com sym_63,
# que é o "?" de verdade — duas classes distintas ensinando o mesmo símbolo.
LEGADO = {
    "sym_f7": "f7",
}


def folder_to_char(folder_name: str, strict: bool = False) -> str:
    """
    Converte um nome de pasta de volta para o caractere original.
    Ex: 'upper_A' -> 'A', 'lower_a' -> 'a', 'digit_1' -> '1', 'sym_46' -> '.'

    Com strict=True, levanta NomeDePastaInvalido em vez de devolver "?".
    Devolver "?" em silêncio é o que permitiu 127 amostras treinarem a classe
    errada sem ninguém notar; a validação do dataset usa o modo estrito.
    """
    def falhar():
        if strict:
            raise NomeDePastaInvalido(folder_name)
        return "?"

    if folder_name in LEGADO:
        return LEGADO[folder_name]

    if folder_name.startswith("ligature_hex_"):
        hex_str = folder_name[13:]
        if len(hex_str) % 4 != 0:
            return falhar()
        try:
            return "".join(chr(int(hex_str[i:i + 4], 16))
                           for i in range(0, len(hex_str), 4))
        except ValueError:
            return falhar()

    if folder_name.startswith("ligature_"):
        return folder_name[9:]

    if folder_name.startswith(("upper_", "lower_", "digit_")):
        return folder_name[6:]

    if folder_name.startswith("sym_"):
        try:
            return chr(int(folder_name[4:]))
        except ValueError:
            return falhar()

    if folder_name.startswith("ASCII_"):
        # Compatibilidade com formato antigo
        try:
            return chr(int(folder_name[6:]))
        except ValueError:
            return falhar()

    # Formato antigo (pasta = caractere diretamente)
    return folder_name


#: Lado do recorte normalizado. Não mexer sem refazer o cache: ele guarda a
#: matriz já nesse tamanho.
LADO = 32

#: Onde a matriz de referências fica guardada, dentro da própria base.
NOME_DO_CACHE = ".learner_cache.npz"

#: O formato do cache. **O que não traz este número é refeito do disco, uma vez** (PD-47).
#:
#: Até a RG-05b (2026-11-21), `salvar_cache` gravava a contagem do disco junto de uma
#: matriz que podia não ter visto tudo. O conserto parou de criar caches assim, mas não
#: tinha como reconhecer os que já existiam: a contagem deles bate com a do disco, e cada
#: "Aprender" os regravava em dia. Medido em 2026-12-30 na base real: 28.028 dos 206.144
#: desenhos distintos fora do cache (promoções de 20 e 24 de agosto), e 126 no cache que
#: já não estavam no disco. Suba o número quando um cache gravado deixar de merecer
#: confiança por um motivo que a contagem não mostra.
FORMATO_DO_CACHE = 2

#: A distância acima da qual o vizinho mais próximo não conta como resposta, e
#: o divisor da confiança de `predict`.
#:
#: Veio junto com a primeira versão do k-NN e passou a série inteira sem tabela;
#: a F35 mediu, e **o valor está certo**.
#:
#: **Ele não é um parâmetro independente do `learner_threshold`.** A confiança é
#: `1 - d/D` e o roteamento é `conf > t`, ou seja `d < D(1-t)`: os dois números
#: têm um grau de liberdade só, e quem decide é o **corte em distância**. O que
#: `D` controla sozinho é o teto — com `t` em [0, 1), o corte nunca passa de `D`,
#: e é por isso que a varredura da F23 não podia enxergar esta região.
#:
#: Onde o k-NN deixa de ganhar do EasyOCR, medido em 10.484 boxes (F35):
#:
#:     distância        boxes    k-NN   EasyOCR
#:       0 – 1.000     10.130   97-99%    55-80%
#:   1.000 – 1.200        133    86,5%     51,9%
#:   1.200 – 1.400         85    74,1%     45,9%
#:   1.400 – 1.700         33    63,6%     48,5%
#:   1.700 – 2.000         34    29,4%     52,9%     <- a travessia
#:   2.000 – ∞             99     4-26%    25-38%
#:
#: E a cadeia inteira, com `t = 0,30` fixo:
#:
#:     D        acerto   corte efetivo
#:       800    93,52%             560
#:     1400     97,18%             980
#:     2000     97,65%           1.400     <- o pico
#:     3000     97,62%           2.100
#:     5000     97,43%           3.500
#:    20000     97,43%          14.000
#:
#: **O teto de 2.000 cai depois da travessia**, então ele não corta nada que o
#: k-NN ainda ganhasse; e o corte efetivo de produção (1.400) fica dentro da
#: região em que o k-NN ganha. Subir `D` só entrega ao k-NN os boxes das faixas
#: em que ele perde.
#:
#: **Se um dia mudar, mexe em duas coisas e não numa.** Além do roteamento, `D` é
#: a escala da fila de revisão: `conf >= 0,90` é `d <= 0,10·D`, comparado contra
#: um limiar da UI que é fixo e compartilhado com as outras fontes. A F25 mediu
#: que desencontrar as réguas entre fontes piora a fila.
DISTANCIA_MAXIMA = 2000.0

#: Quantos vizinhos votam em `CharacterLearner.voto` (F24), que **não** é o
#: caminho de produção.
#:
#: **É 1, e isso é resultado de medição.** A hipótese era que o 1-NN deixa uma
#: amostra ruim decidir sozinha e que a maioria entre os k corrigiria isso.
#: Medido em 3.564 caracteres das três páginas rotuladas menos contaminadas
#: pela própria base:
#:
#:     k    acerto do k-NN sozinho
#:     1    96,10%
#:     3    95,90%
#:     5    95,90%
#:     7    95,79%
#:
#: Cai monotonicamente. A explicação provável está na composição da base: são
#: 70.755 referências em 211 classes, sobreviventes de uma dedup byte a byte que
#: tirou 86% de repetição — o vizinho mais próximo costuma ser quase o mesmo
#: PNG, e exigir maioria entre cinco arrasta amostra de classe vizinha para
#: dentro da decisão. Classe rara (ligadura, figurina) é quem mais perde: ela
#: não tem cinco amostras para votar.
#:
#: A constante fica, com a tabela, porque numa base mais equilibrada a resposta
#: pode ser outra e `medir_cadeia.py --knn --k N` a reproduz em segundos.
K_VIZINHOS = 1


#: Quantos PNGs são lidos ao mesmo tempo na releitura da base: o `cv2` solta o GIL
#: enquanto lê, e a espera é quase toda de disco (PD-47, a medida está no roadmap).
LEITORES_DO_DISCO = 8


def _amostra_do_disco(arquivo: str) -> Optional[np.ndarray]:
    """O PNG em cinza, no tamanho da matriz, ou `None` se ele não abre."""
    img = cv2.imread(arquivo, cv2.IMREAD_GRAYSCALE)
    if img is not None and img.shape != (LADO, LADO):
        img = cv2.resize(img, (LADO, LADO))
    return img


class CharacterLearner:
    """
    Vizinho mais próximo sobre os recortes já rotulados.

    É o elo do meio da cadeia da `ocr_service` (rede -> k-NN -> EasyOCR) e ele
    **se paga**: medido nas 9 páginas rotuladas, a rede fica abaixo de 0,8 em
    3,5% dos caracteres, e nesses 366 casos difíceis a cadeia com o k-NN acerta
    88,5% contra 72,4% da rede sozinha — 59 caracteres a mais.

    O que custava caro era a implementação, não a ideia. Medido antes:

    | | antes | agora |
    |---|---:|---:|
    | carregar as referências | 141 s (a frio) | **0,2 s** |
    | uma predição | 415 ms | **3,7 ms** |
    | memória | 155 MB | 89 MB |

    Três mudanças, e nenhuma altera a resposta:

    - **86% das referências eram duplicata byte a byte** — 151.114 imagens,
      21.823 distintas. Texto impresso na mesma fonte e no mesmo corpo cai no
      mesmo PNG de 32x32 depois do redimensionamento; é o mesmo achado do
      rascunho da F3.8 e da `training_data_2`. Tirar a repetição não muda o
      vizinho mais próximo, só para de compará-lo sete vezes.
    - **A busca virou uma conta de matriz**, com `||a-b||² = ||a||² + ||b||² -
      2a·b` e as normas das referências pré-calculadas. O laço com `cv2.norm`
      por referência era o grosso dos 415 ms.
    - **A matriz fica em cache** ao lado da base. Reconstruí-la é ler 151 mil
      PNGs, que é de onde vinham os 141 s.

    **O ROADMAP sugeria FAISS ou KD-tree, e não é preciso.** Medido, um índice
    aproximado (PCA para 32 dimensões) desce de 3,7 ms para 0,1 ms — mas muda a
    resposta em 4 de 200 consultas. A 3,7 ms uma página de 2.000 caracteres
    gasta 0,25 s de k-NN; não há o que comprar com uma dependência nova e uma
    aproximação.
    """

    def __init__(self, data_dir=None, usar_cache=True):
        if data_dir is None:
            # A base do projeto, não um nome solto resolvido no cwd (RG-02a, R-43).
            from config.paths import pasta_de_treino
            data_dir = str(pasta_de_treino())
        self.data_dir = data_dir
        self.usar_cache = usar_cache
        self._X = np.zeros((0, LADO * LADO), dtype=np.float32)
        self._chars: List[str] = []
        self._normas = np.zeros((0,), dtype=np.float32)
        self._cache_sujo = False
        #: Quantos PNGs cada pasta de classe deve ter para a matriz estar em dia: a
        #: impressão digital da carga mais o que este learner gravou (RG-05b, R-53).
        self._esperado: Dict[str, int] = {}
        self.ensure_dir()
        self.load_references()

    def ensure_dir(self):
        if not os.path.exists(self.data_dir):
            os.makedirs(self.data_dir)

    @property
    def total(self) -> int:
        return len(self._chars)

    # ------------------------------------------------------------------
    # Carga
    # ------------------------------------------------------------------

    @property
    def caminho_do_cache(self) -> str:
        return os.path.join(self.data_dir, NOME_DO_CACHE)

    def _impressao_digital(self) -> np.ndarray:
        """
        Quantos PNGs há em cada pasta de classe.

        É o que diz se o cache envelheceu. Contar custa 0,2 s nas 151 mil
        amostras; olhar a data de cada arquivo custaria 5,2 s, e a única coisa
        a mais que pegaria é um arquivo **substituído** sem mudar a contagem —
        que nada neste projeto faz (`learn` só acrescenta, com nome novo).
        """
        linhas = []
        if os.path.isdir(self.data_dir):
            for pasta in sorted(os.listdir(self.data_dir)):
                caminho = os.path.join(self.data_dir, pasta)
                if os.path.isdir(caminho):
                    n = sum(1 for f in os.listdir(caminho) if f.endswith(".png"))
                    linhas.append(f"{pasta}={n}")
        return np.array(linhas)

    def load_references(self):
        """Carrega a matriz de referências, do cache quando ele serve."""
        digital = self._impressao_digital()
        self._lembrar_digital(digital)

        if self.usar_cache and os.path.isfile(self.caminho_do_cache):
            try:
                z = np.load(self.caminho_do_cache, allow_pickle=False)
                formato = int(z["formato"]) if "formato" in z.files else 1
                if formato != FORMATO_DO_CACHE:
                    log.info("o cache do k-NN é do formato %d, que podia não ter todas as amostras; "
                             "a base é relida do disco, uma vez", formato)
                elif np.array_equal(z["digital"], digital):
                    self._instalar([str(c) for c in z["chars"]],
                                   z["X"].astype(np.float32))
                    log.info("%d amostras de referência carregadas do cache", self.total)
                    return
            except (OSError, ValueError, KeyError) as erro:
                # Cache ilegível é motivo para refazer, não para parar.
                log.info("o cache do k-NN não foi lido (%s); a base é relida do disco", erro)

        chars, X = self._ler_do_disco()
        self._instalar(chars, X)
        log.info("%d amostras de referência carregadas do disco", self.total)
        if self.usar_cache:
            self.salvar_cache(digital)

    def _ler_do_disco(self):
        """(rótulos, matriz) a partir dos PNGs, sem duplicata byte a byte."""
        vistos, chars, linhas = set(), [], []
        if not os.path.exists(self.data_dir):
            return chars, np.zeros((0, LADO * LADO), dtype=np.float32)

        for pasta in sorted(os.listdir(self.data_dir)):
            caminho = os.path.join(self.data_dir, pasta)
            if not os.path.isdir(caminho):
                continue
            char = folder_to_char(pasta)
            arquivos = sorted(glob.glob(os.path.join(caminho, "*.png")))
            # O `map` devolve na ordem dos arquivos: a matriz sai a mesma da leitura
            # em série, inclusive qual das repetidas fica.
            with ThreadPoolExecutor(LEITORES_DO_DISCO) as leitores:
                for img in leitores.map(_amostra_do_disco, arquivos):
                    if img is None:
                        continue
                    chave = img.tobytes()
                    if chave in vistos:
                        continue
                    vistos.add(chave)
                    chars.append(char)
                    linhas.append(img.reshape(-1))

        X = (np.stack(linhas).astype(np.float32) if linhas
             else np.zeros((0, LADO * LADO), dtype=np.float32))
        return chars, X

    def _instalar(self, chars, X):
        self._chars = list(chars)
        self._X = np.ascontiguousarray(X, dtype=np.float32)
        self._normas = (self._X * self._X).sum(axis=1)
        self._reindexar()

    def _reindexar(self):
        """
        O rótulo de cada referência como inteiro, para a margem ser vetorizada.

        A margem (F24) precisa da menor distância **de outra classe**, e isso é
        uma máscara sobre as 70 mil referências. Comparar string a string em
        laço Python custaria mais que a busca inteira; com `_ids` vira
        `d2[self._ids != vencedora].min()`.
        """
        self._classes = []
        self._indice_de_classe = {}
        ids = []
        for char in self._chars:
            i = self._indice_de_classe.get(char)
            if i is None:
                i = self._indice_de_classe[char] = len(self._classes)
                self._classes.append(char)
            ids.append(i)
        self._ids = np.array(ids, dtype=np.int32)

    def _lembrar_digital(self, digital) -> None:
        self._esperado = {}
        for linha in digital:
            pasta, _, n = str(linha).rpartition("=")
            self._esperado[pasta] = int(n)

    def _digital_esperada(self) -> np.ndarray:
        return np.array([f"{pasta}={n}" for pasta, n in sorted(self._esperado.items())])

    def salvar_cache(self, digital=None):
        """Grava a matriz. Instantâneo — são 23 MB de uint8.

        **O cache diz estar em dia só com o que esta matriz viu** (RG-05b, R-53). A
        impressão digital gravada era a do disco no momento de gravar: amostras que
        outro learner pôs na base depois da carga (a promoção de recortes tinha o
        seu) entravam na impressão sem entrar na matriz, e a sessão seguinte
        carregava o cache sem elas. Agora a gravada é a da carga mais as amostras que
        este learner gravou; e, se a do disco diverge dela, o cache não é gravado — a
        sessão seguinte relê a base, uma vez, e grava o cache certo. Gravar "a da
        carga" pura não serviria: depois de qualquer "Aprender", ela nunca bate com o
        disco, e toda sessão releria a base inteira (os 141 s que o cache evita).
        """
        if not self.usar_cache:
            return
        if digital is None:
            digital = self._digital_esperada()
            if not np.array_equal(digital, self._impressao_digital()):
                log.info("a base de %s mudou por fora deste programa desde a carga: o cache do "
                         "k-NN não é gravado, e a próxima abertura relê a base", self.data_dir)
                return
        else:
            self._lembrar_digital(digital)
        try:
            np.savez(self.caminho_do_cache,
                     X=self._X.astype(np.uint8),
                     chars=np.array(self._chars), digital=digital,
                     formato=np.array(FORMATO_DO_CACHE))
            self._cache_sujo = False
        except OSError as erro:
            # Sem cache o programa só fica lento, não quebra.
            log.warning("o cache do k-NN não foi gravado em %s: %s", self.caminho_do_cache, erro)

    def learn(self, crop_np: np.ndarray, char: str, nome: str = ""):
        """
        Grava uma amostra nova e a torna consultável na hora.

        **Ligadura passou a ser aceita.** A guarda era `len(char) != 1`, então
        um box marcado como `fi` era descartado em silêncio — apesar de o
        `char_to_folder` ter um ramo `ligature_*` justamente para isso. É a
        mesma classe de perda calada que a F5.2 corrigiu no `.box`.

        `nome` é o nome de origem do arquivo, quando quem chama tem um. Sem
        ele, UUID como sempre — ver `_nome_de_amostra`.
        """
        if not char:
            return

        # Usar codificacao segura para o nome da pasta
        safe_folder = char_to_folder(char)

        save_dir = os.path.join(self.data_dir, safe_folder)
        if not os.path.exists(save_dir):
            os.makedirs(save_dir)

        # Grayscale
        if len(crop_np.shape) == 3:
             img_gray = cv2.cvtColor(crop_np, cv2.COLOR_RGB2GRAY)
        else:
             img_gray = crop_np

        # **O disco fica com o recorte como ele é; a matriz, com os 32x32**
        # (F107). O `resize` pertence à leitura, e ela já o faz — em
        # `_ler_do_disco`, em `_quadrados_ate`, no `neural_trainer` e no
        # `dataset_check`. Feito aqui, na gravação, ele era o único ponto do
        # projeto em que a proporção e o tamanho do glifo se **perdiam**: a
        # quarentena da coleta guarda no tamanho recortado de propósito (ver
        # `coleta._gravar`) e esta linha desfazia isso no último passo.
        #
        # O que se perdia é o que separa `s` de `S`, `o` de `O` e de `0`, `c`
        # de `C`: o mesmo desenho em dois tamanhos. Medido na F107, essa
        # família é 84% dos erros de leitura de um livro real, e a rede erra
        # **confiante** — 0,898 de mediana no `s` —, então nem o piso de
        # confiança nem a fila de revisão a pegam.
        #
        # Isto não conserta nada sozinho, e é de propósito: as amostras que já
        # estão em 32x32 não voltam. O que muda é que a base para de crescer
        # inaproveitável enquanto a entrada nova não existe. Quantas são foi
        # contado na PD-37, pelo cabeçalho de cada PNG (2026-12-16): de 649.012
        # amostras, 356.211 em 32x32 e 292.801 no tamanho em que foram
        # recortadas — quase toda a coleta antiga (`pNNNN_cNNN_*`) já guardava o
        # recorte cru. A conta de 608 mil esticadas, que estava aqui, era o
        # tamanho da base inteira na F107, e não o das esticadas.
        # `scripts/medidas/medir_comite.py inventario` refaz a conta.
        img_resized = cv2.resize(img_gray, (LADO, LADO))

        # **O nome de origem passa quando há um**, e é a mesma lição que o
        # `dataset_check._nome_livre` já aprendeu: "o nome do arquivo é dado, não
        # enfeite". Ali a mesclagem trocava tudo por UUID "porque os arquivos são
        # UUID", e das 30 amostras de `ç` da base real nenhuma era.
        #
        # Aqui o que se perderia é a **procedência**: a F94 semeia classe nova
        # com glifo desenhado de fonte do sistema, e depois de promovida uma
        # amostra dessas fica indistinguível de uma que veio do livro. Não é
        # detalhe — semente e amostra real ensinam coisas diferentes, e a hora
        # de trocar uma pela outra é quando um livro com a letra aparecer. Sem o
        # nome, não há como achar quais trocar.
        filename = _nome_de_amostra(nome)
        path = os.path.join(save_dir, filename)
        if os.path.exists(path):
            # Colisão: quem chega depois troca de nome, e não sobrescreve.
            # Perder amostra em silêncio é o erro que não se pode cometer aqui.
            filename = f"{uuid.uuid4()}.png"
            path = os.path.join(save_dir, filename)

        # cv2.imwrite devolve False em vez de levantar quando não consegue
        # gravar — notoriamente em caminhos não-ASCII no Windows. Foi assim que
        # a pasta 'lower_ä' da base ficou vazia: as amostras eram descartadas em
        # silêncio. Os nomes gerados por char_to_folder são só-ASCII justamente
        # por isso, mas conferir aqui evita perder amostra sem ninguém saber.
        # Contíguo porque o recorte é uma **fatia** da página (`recorte_de_pe`
        # devolve `img[y1:y2, x1:x2]`), e o `cv2.imwrite` recusa layout que não
        # seja contíguo. Enquanto o que se gravava era o `resize`, isso não
        # aparecia: o `resize` já devolve array novo.
        if not cv2.imwrite(path, np.ascontiguousarray(img_gray)):
            raise IOError(f"Não foi possível gravar a amostra em {path}")
        # Um PNG a mais na pasta que esta matriz conhece (RG-05b, R-53): é o que
        # `salvar_cache` confere contra o disco.
        self._esperado[safe_folder] = self._esperado.get(safe_folder, 0) + 1

        linha = img_resized.reshape(1, -1).astype(np.float32)
        if self.total and (linha == self._X).all(axis=1).any():
            return          # já existe igual; entra no disco, não na matriz

        self._chars.append(char)
        self._X = np.ascontiguousarray(np.vstack([self._X, linha]))
        self._normas = np.append(self._normas, float((linha * linha).sum()))

        # O índice de classe cresce junto, e sem refazer os 70 mil: só a
        # amostra nova entra, com classe nova se for a primeira do caractere.
        i = self._indice_de_classe.get(char)
        if i is None:
            i = self._indice_de_classe[char] = len(self._classes)
            self._classes.append(char)
        self._ids = np.append(self._ids, np.int32(i))
        self._cache_sujo = True

    def _quadrados_ate(self, crop_np: np.ndarray) -> np.ndarray:
        """
        A distância² de `crop_np` a cada referência.

        `||a-b||² = ||a||² + ||b||² - 2a·b`, com `||b||²` pré-calculado — é a
        conta de matriz da F7.2, e a resposta é idêntica à do laço ingênuo.
        """
        if len(crop_np.shape) == 3:
            img_gray = cv2.cvtColor(crop_np, cv2.COLOR_RGB2GRAY)
        else:
            img_gray = crop_np

        alvo = cv2.resize(img_gray, (LADO, LADO)).reshape(-1).astype(np.float32)
        return self._normas - 2.0 * (self._X @ alvo) + float(alvo @ alvo)

    def vizinhos(self, crop_np: np.ndarray,
                 k: Optional[int] = None) -> List[Tuple[str, float]]:
        """
        Os `k` mais próximos, `[(char, distância)]`, do mais perto ao mais longe.

        É o `predict_topk` deste elo, e existe pelo mesmo motivo do da rede: sem
        ver as candidatas não há como desempatar nada — nem por voto aqui dentro,
        nem por um canal lateral fora (F19).

        `k` é lido na chamada — ver `predict` e a F38.
        """
        if self.total == 0:
            return []
        d2 = self._quadrados_ate(crop_np)
        k = max(1, min(K_VIZINHOS if k is None else k, self.total))
        idx = np.argpartition(d2, k - 1)[:k]
        idx = idx[np.argsort(d2[idx])]
        return [(self._chars[i], float(np.sqrt(max(float(d2[i]), 0.0))))
                for i in idx]

    def candidatas(self, crop_np: np.ndarray,
                   n: int = 5) -> List[Tuple[str, float]]:
        """
        As `n` **classes** mais próximas, `[(char, confiança)]`, da melhor à pior.

        Não é `vizinhos` com outro nome. Aquele devolve as k amostras mais
        próximas, e nesta base elas são quase sempre a **mesma** classe: 211
        classes em 84 mil referências sobreviventes de uma dedup byte a byte, com
        o vizinho mais próximo quase sempre um PNG quase igual. Foi essa a razão
        de o voto da F24 medir pior. Quem quer desempatar precisa da segunda
        *classe*, não da segunda amostra — a mesma distinção que
        `margem_de_confianca` já fazia, ali para duas classes e aqui para `n`.

        A confiança é a de `predict`, `1 - d/DISTANCIA_MAXIMA`, e não uma escala
        nova: quem consumir isto compara com os limiares de produção sem
        converter nada. Ordem por confiança é ordem por distância invertida, e
        `candidatas(crop, 1)[0][0]` é o que `predict` responde.

        **Nada em produção chama isto** — entrou na F37, para apontar o canal
        geométrico da F19 ao k-NN.
        """
        if self.total == 0:
            return []
        d2 = self._quadrados_ate(crop_np)
        # A melhor amostra de cada classe: ordenado por distância, a primeira
        # ocorrência de cada `id` é a mais próxima daquela classe.
        ordem = np.argsort(d2, kind="stable")
        _classes, primeiro = np.unique(self._ids[ordem], return_index=True)
        melhores = ordem[np.sort(primeiro)[:max(1, n)]]
        saida = []
        for i in melhores:
            d = float(np.sqrt(max(float(d2[i]), 0.0)))
            saida.append((self._chars[i],
                          max(0.0, 1.0 - d / DISTANCIA_MAXIMA)))
        return saida

    def predict(self, crop_np: np.ndarray,
                threshold: Optional[float] = None) -> Tuple[str, float]:
        """
        O vizinho mais próximo, e o quanto ele está perto.

        A distância é a L2 de sempre, pela conta de matriz da F7.2, e a resposta
        é idêntica à do laço ingênuo — ver `test_a_busca_e_a_mesma_do_laco`.

        `threshold` **é lido na chamada**, e não ligado em tempo de `def`. Era
        `threshold=DISTANCIA_MAXIMA` na assinatura, e aí trocar o global do
        módulo em execução não tinha efeito nenhum: o valor já estava capturado.
        A F35 tropeçou nisso e precisou de um envelope no instrumento para poder
        varrer o que a constante controla; o `None` é o que dispensa o envelope.
        Todas as outras constantes ajustáveis do projeto são lidas assim
        (`BoxService.MARGEM_ARBITRO` é o modelo). Ver F38.

        **A confiança é distância absoluta, e a F24 mediu que tem de ser.** A
        alternativa natural é a margem (`margem_de_confianca`, aqui ao lado):
        invariante de escala, sem constante mágica, e mede o que a palavra
        promete. Mediu pior nos dois usos — 0,30 ponto no roteamento da cadeia e
        37 alarmes falsos contra 0 no topo da fila de revisão.

        O motivo é que **os dois números respondem perguntas diferentes**, e a
        que a cadeia faz é a desta. Distância absoluta pergunta "isto se parece
        com alguma coisa que eu já vi?" — é detector de novidade, e recorte-lixo
        cai no fundo dela. Margem pergunta "o vencedor está claramente à
        frente?" — e um recorte-lixo pode estar muito mais perto de `A` do que
        de `B`, e tirar margem alta. Quem roteia quer a primeira pergunta: o
        elo seguinte da cadeia existe para o box que esta base nunca viu.
        """
        if self.total == 0:
            return "?", 0.0

        if threshold is None:
            threshold = DISTANCIA_MAXIMA

        d2 = self._quadrados_ate(crop_np)
        i = int(np.argmin(d2))
        distancia = float(np.sqrt(max(float(d2[i]), 0.0)))

        confianca = 0.0
        if distancia < threshold:
            confianca = max(0.0, 1.0 - distancia / threshold)
        return self._chars[i], confianca

    # ------------------------------------------------------------------
    # As duas alternativas que a F24 mediu, e que não entraram
    # ------------------------------------------------------------------
    #
    # Ficam pelo mesmo motivo que `core/altura_relativa.py` ficou depois da F19:
    # são o instrumento de uma pergunta que foi feita e respondida, e sem elas
    # `medir_cadeia.py` não reproduz a tabela que decidiu. **Nada em produção as
    # chama**, e é de propósito.

    def voto(self, crop_np: np.ndarray, k: Optional[int] = None) -> str:
        """
        O caractere que os `k` mais próximos votam, empate pelo mais perto.

        A hipótese era que o 1-NN deixa uma amostra ruim decidir sozinha. Mede
        pior, e monotonicamente — ver a tabela em `K_VIZINHOS`.
        """
        perto = self.vizinhos(crop_np, k=k)
        if not perto:
            return "?"
        votos = {}
        for posicao, (char, _d) in enumerate(perto):
            if char not in votos:
                votos[char] = [0, posicao]      # (votos, melhor colocação)
            votos[char][0] += 1
        return min(votos, key=lambda c: (-votos[c][0], votos[c][1]))

    def margem_de_confianca(self, crop_np: np.ndarray) -> float:
        """
        `1 - (distância à classe vencedora) / (distância à classe mais próxima
        que não seja ela)` — a razão de Lowe.

        **Invariante de escala**: multiplique todas as distâncias por qualquer
        constante e o número não se move. É o que a confiança de produção não é,
        e foi essa a razão de medir — a L2 absoluta rebaixa o glifo de traço
        grosso por engordar, não por estar em dúvida.

        Casos de borda: cópia exata da base dá 1,0; duas classes à mesma
        distância dão 0,0; classe única na base dá 1,0, porque não há do que
        duvidar.
        """
        if self.total == 0:
            return 0.0
        return self._margem(self._quadrados_ate(crop_np))

    def _margem(self, d2) -> float:
        """A margem a partir das distâncias já calculadas — ver `predict_e_margem`."""
        vencedora = self._ids == self._ids[int(np.argmin(d2))]
        if vencedora.all():
            return 1.0                          # não há outra classe na base
        d_dentro = float(np.sqrt(max(float(d2[vencedora].min()), 0.0)))
        d_fora = float(np.sqrt(max(float(d2[~vencedora].min()), 0.0)))
        if d_fora <= 0.0:
            # Divisão por zero: outra classe é cópia exata do alvo. Raro — a
            # dedup por bytes da F7.2 é global às pastas, então duas classes
            # nunca guardam a mesma imagem.
            return 0.0
        return float(np.clip(1.0 - d_dentro / d_fora, 0.0, 1.0))

    def predict_e_margem(self, crop_np: np.ndarray,
                         threshold: Optional[float] = None
                         ) -> Tuple[str, float, float]:
        """
        `(char, confiança, margem)` — as duas escalas, **numa consulta só**.

        Existe pelo custo, e o custo é o assunto da F7.2: a busca é uma
        multiplicação de matriz contra 86 mil referências, e chamar `predict` e
        `margem_de_confianca` em seguida a faz **duas vezes**. No caminho híbrido
        o k-NN responde 98% dos boxes, então seria dobrar o preço da ação.

        As duas saídas são idênticas às das funções separadas — é a mesma conta
        sobre o mesmo `d2`, e `test_predict_e_margem_e_o_mesmo_das_duas` guarda
        isso. A razão de existirem as duas escalas está em `predict` e na F43: a
        absoluta detecta **novidade** e é ela que roteia; a margem detecta
        **ambiguidade** e é ela que serve à revisão, porque quando o box chega à
        fila a pergunta da novidade já foi gasta no roteamento.
        """
        if self.total == 0:
            return "?", 0.0, 0.0
        if threshold is None:
            threshold = DISTANCIA_MAXIMA

        d2 = self._quadrados_ate(crop_np)
        i = int(np.argmin(d2))
        distancia = float(np.sqrt(max(float(d2[i]), 0.0)))
        conf = (max(0.0, 1.0 - distancia / threshold)
                if distancia < threshold else 0.0)
        return self._chars[i], conf, self._margem(d2)
