import datetime
import hashlib
import os
import glob
import json
import random
import torch
import torch.nn as nn
import torch.nn.functional as F
import torch.optim as optim
from torch.utils.data import Dataset, DataLoader, Subset, WeightedRandomSampler
import cv2
import numpy as np
from core.neural_model import SimpleCNN, get_device
from core.learner import folder_to_char

from core.log import logger

log = logger(__name__)


#: Versão do `model_meta.json`. Sobe quando o formato ganha campo obrigatório.
#:   1 — label_map, idx_to_char, num_classes (+ temperatura, da F1.9)
#:   2 — schema_version, modelo_sha256, classes_sha256, treinado_em
SCHEMA_META = 2

#: O recado de um modelo que carregou em softmax cru (F26).
#:
#: `temperatura == 1.0` é o que **todo** treino grava, de propósito (ver o
#: comentário em `_gravar_meta`), e é também o que um metadado anterior à F1.9
#: devolve por omissão. Nos dois casos a escala de confiança é a não calibrada,
#: e nada avisava: o modelo de 14/08 rodou um dia inteiro assim, e só apareceu
#: porque a F25 foi medir outra coisa.
AVISO_SEM_CALIBRACAO = (
    "Este modelo está sem calibração — a confiança que ele reporta é softmax "
    "cru.\n\n"
    "Não é defeito do treino: ele grava temperatura neutra de propósito, "
    "porque a calibração é ajustada para um conjunto de pesos e herdar a do "
    "modelo anterior aplicaria correção medida sobre outros. O que faltava "
    "era dizer que ela precisa ser refeita.\n\n"
    "O que muda sem ela: a confiança é o que ordena a fila de revisão e o que "
    "roteia a cadeia de reconhecimento. Medido nas 10 páginas rotuladas, sem "
    "calibração o filtro \"só pendentes\" mostra 11% dos erros da rede; com "
    "ela, 23%.\n\n"
    "Para calibrar:    python scripts/medidas/calibrar_modelo.py --gravar")


def impressao_do_modelo(caminho: str) -> str:
    """
    SHA-256 dos pesos, para o metadado ficar amarrado a **este** arquivo.

    **O `model_meta.json` está no git e o `custom_model.pth` não** (`*.pth` é
    ignorado, são 2,5 MB de binário). Quem clona o repositório recebe, portanto,
    um metadado sem o modelo que ele descreve — e basta aparecer um `.pth` de
    outra rodada, com o mesmo número de classes, para o par ficar trocado.

    O estrago desse par trocado é calado: `idx_to_char` mapeia índice para
    caractere, e índices de outro treino apontam para as letras erradas. Nada
    levanta, nada avisa; o OCR só passa a ler outra coisa. É a mesma família do
    defeito da F1.4, em que 127 amostras treinaram a classe errada por meses.

    Contagem de classes diferente já falhava alto — `SimpleCNN(num_classes)`
    recusa pesos de outro formato. O que faltava era o caso de mesma contagem e
    ordem diferente, que é justamente o que acontece ao acrescentar e remover
    uma pasta na mesma rodada.
    """
    h = hashlib.sha256()
    try:
        with open(caminho, "rb") as f:
            for pedaco in iter(lambda: f.read(1 << 20), b""):
                h.update(pedaco)
    except OSError:
        return ""
    return h.hexdigest()


def impressao_das_classes(idx_to_char) -> str:
    """
    SHA-256 do mapa índice->caractere.

    Serve para dizer se o modelo ainda corresponde à base: mudou a lista de
    classes, este número muda. Não impede nada — um modelo antigo continua
    utilizável, porque leva o próprio `idx_to_char` junto —, mas permite avisar
    que ele foi treinado noutra base.
    """
    itens = sorted((int(k), v) for k, v in idx_to_char.items())
    texto = "\n".join(f"{i}\t{c}" for i, c in itens)
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()
from core.avaliacao import (SEMENTE_PADRAO, avaliar, dividir_estratificado,
                            gravar_relatorio, salvar_amostras_erradas,
                            texto_do_relatorio)


# -------------------------------------------------------
# Data Augmentation Functions
# -------------------------------------------------------

def augment_rotate(img, max_angle=15):
    """Rotaciona a imagem aleatoriamente."""
    angle = random.uniform(-max_angle, max_angle)
    h, w = img.shape[:2]
    M = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    return cv2.warpAffine(img, M, (w, h), borderValue=255)

def augment_shift(img, max_shift=3):
    """Translada (desloca) a imagem em X e Y."""
    dx = random.randint(-max_shift, max_shift)
    dy = random.randint(-max_shift, max_shift)
    M = np.float32([[1, 0, dx], [0, 1, dy]])
    return cv2.warpAffine(img, M, (img.shape[1], img.shape[0]), borderValue=255)

def augment_noise(img, intensity=15):
    """Adiciona ruido gaussiano."""
    noise = np.random.normal(0, intensity, img.shape).astype(np.float32)
    noisy = img.astype(np.float32) + noise
    return np.clip(noisy, 0, 255).astype(np.uint8)

def augment_scale(img, scale_range=(0.8, 1.2)):
    """Redimensiona e recorta/padda de volta para o tamanho original."""
    h, w = img.shape[:2]
    scale = random.uniform(*scale_range)
    new_w, new_h = int(w * scale), int(h * scale)
    if new_w < 1 or new_h < 1:
        return img
    resized = cv2.resize(img, (new_w, new_h))
    
    # Pad ou crop de volta para (w, h)
    canvas = np.full((h, w), 255, dtype=np.uint8)
    
    # Centro
    cx = (w - new_w) // 2
    cy = (h - new_h) // 2
    
    # Calcular regioes de copia
    src_x1 = max(0, -cx)
    src_y1 = max(0, -cy)
    src_x2 = min(new_w, w - cx)
    src_y2 = min(new_h, h - cy)
    
    dst_x1 = max(0, cx)
    dst_y1 = max(0, cy)
    dst_x2 = dst_x1 + (src_x2 - src_x1)
    dst_y2 = dst_y1 + (src_y2 - src_y1)
    
    if dst_x2 > dst_x1 and dst_y2 > dst_y1:
        canvas[dst_y1:dst_y2, dst_x1:dst_x2] = resized[src_y1:src_y2, src_x1:src_x2]
    
    return canvas

def augment_erode_dilate(img):
    """Aplica erosao ou dilatacao aleatoria (engrossa ou afina tracos)."""
    kernel = np.ones((2, 2), np.uint8)
    if random.random() > 0.5:
        return cv2.erode(img, kernel, iterations=1)
    else:
        return cv2.dilate(img, kernel, iterations=1)

def augment_brightness(img, delta_range=(-30, 30)):
    """Altera brilho aleatoriamente."""
    delta = random.randint(*delta_range)
    return np.clip(img.astype(np.int16) + delta, 0, 255).astype(np.uint8)

def apply_random_augmentation(img):
    """Aplica uma combinacao aleatoria de augmentacoes."""
    result = img.copy()
    
    # Cada augmentacao tem uma probabilidade de ser aplicada
    if random.random() > 0.3:
        result = augment_rotate(result)
    if random.random() > 0.4:
        result = augment_shift(result)
    if random.random() > 0.5:
        result = augment_noise(result)
    if random.random() > 0.5:
        result = augment_scale(result)
    if random.random() > 0.6:
        result = augment_erode_dilate(result)
    if random.random() > 0.5:
        result = augment_brightness(result)
    
    return result


# -------------------------------------------------------
# Balanceamento
# -------------------------------------------------------

# Abaixo deste número a classe não é excluída — é apenas reportada. Excluir era
# a proposta original da SPEC §5.3, e conferindo quais classes cairiam ficou
# claro que não servia: nesta base as 33 classes com menos de 10 amostras
# incluem 'K' (6), 'Q' (5) e os símbolos de anotação de xadrez ± ∓ ∞ □ ■ △ ▼.
# São raras porque aparecem pouco no texto, não porque sejam lixo — e são
# justamente vocabulário do domínio.
MIN_AMOSTRAS_POR_CLASSE = 10

# Teto de repetição por amostra num epoch. É uma trava, não o mecanismo
# principal: no modo padrão ("sqrt") a amostra mais repetida da base real chega
# a 63 sorteios e o teto mal encosta nela. Ele existe para o modo "inverso", em
# que a única imagem de 'X' seria sorteada ~1.235 vezes por epoch — o modelo
# decoraria um PNG —, e para bases degeneradas de qualquer modo.
TETO_DE_REPETICAO = 50.0


def contar_por_classe(labels, num_classes: int) -> np.ndarray:
    return np.bincount(np.asarray(labels, dtype=np.int64), minlength=num_classes)


def pesos_de_amostragem(contagens, labels, modo: str = "sqrt",
                        teto: float = TETO_DE_REPETICAO) -> np.ndarray:
    """
    Peso de cada amostra para o `WeightedRandomSampler`.

    `modo`:
      - "inverso": 1/n — todas as classes com a mesma chance por epoch.
      - "sqrt":    1/sqrt(n) — compensa parcialmente. Padrão.
      - "nenhum":  peso igual, equivalente a `shuffle=True`.

    O teto limita quantas vezes, em média, uma amostra pode ser sorteada num
    epoch. É o que impede uma classe de 1 amostra de virar 1/103 do treino.
    """
    contagens = np.asarray(contagens, dtype=np.float64)
    labels = np.asarray(labels, dtype=np.int64)
    n = np.maximum(contagens, 1.0)

    if modo == "nenhum":
        por_classe = np.ones_like(n)
    elif modo == "inverso":
        por_classe = 1.0 / n
    elif modo == "sqrt":
        por_classe = 1.0 / np.sqrt(n)
    else:
        raise ValueError(f"modo de balanceamento desconhecido: {modo!r}")

    pesos = por_classe[labels]

    if teto and teto > 0 and len(pesos):
        # Repetições esperadas de uma amostra num epoch de len(labels) sorteios.
        # Baixar os pesos que estouram o teto reduz a soma, o que empurra todos
        # os outros para cima — inclusive os que acabaram de ser cortados. Por
        # isso o corte é iterado até estabilizar; uma passada só deixa o teto
        # efetivo bem acima do pedido (medido: 72 repetições para um teto de 50).
        for _ in range(50):
            excesso = (pesos / pesos.sum() * len(pesos)) / teto
            if excesso.max() <= 1.0 + 1e-9:
                break
            pesos = np.where(excesso > 1.0, pesos / excesso, pesos)

    return pesos


# -------------------------------------------------------
# Dataset with Augmentation
# -------------------------------------------------------

class CharDataset(Dataset):
    """
    Amostras originais em uint8 32x32; a augmentation é aplicada sob demanda.

    Antes o construtor gerava 8 variantes de cada amostra e guardava tudo em
    float32. Na base real isso são 127.263 originais virando 1.145.367 arrays de
    4 KB: **4,7 GB de RAM** e ~9,5 min por epoch, numa máquina de 16 GB. Só o
    original em uint8 custa 124 MB, e augmentar na hora sai por 53 µs/amostra
    (7 s por epoch de 127 mil).

    A mudança não é só de memória, e é o que faz o balanceamento funcionar: com
    a augmentation congelada no construtor, o `WeightedRandomSampler` sorteia
    sempre as **mesmas 9 imagens** de uma classe rara, centenas de vezes. Sob
    demanda, cada sorteio produz uma variante nova.
    """

    def __init__(self, data_dir=None, augment=True):
        if data_dir is None:
            from config.paths import pasta_de_treino
            data_dir = str(pasta_de_treino())
        # `augment_factor` saiu junto com as cópias congeladas: quantas
        # variantes existem por amostra passou a ser função de quantas vezes o
        # sampler a sorteia, não de um número fixo no construtor.
        self.data = np.zeros((0, 32, 32), dtype=np.uint8)
        self.labels = []
        self.label_map = {}    # nome da pasta -> int
        self.idx_to_char = {}  # int -> caractere
        self.augment = augment
        self.contagens = np.zeros(0, dtype=np.int64)
        self.classes_raras = []    # [(pasta, caractere, n)] — reportadas, não excluídas
        self.classes_vazias = []   # pastas sem nenhuma amostra legível

        self.load_data(data_dir)

    def load_data(self, data_dir):
        if not os.path.exists(data_dir):
            return

        # Pastas com '_' na frente não são classes. A `_quarentena` do
        # dataset_check (F1.4) entrava como classe de índice 0 — antes de todas
        # as outras, na ordenação — e deslocava o mapa inteiro. Como ela só
        # nasce quando um PNG é posto em quarentena, o modelo seguinte sairia
        # errado sem nada aparecer.
        classes = sorted([d for d in os.listdir(data_dir)
                          if os.path.isdir(os.path.join(data_dir, d))
                          and not d.startswith("_")])

        amostras = []
        for char_name in classes:
            folder_path = os.path.join(data_dir, char_name)
            do_grupo = []
            for img_path in glob.glob(os.path.join(folder_path, "*.png")):
                try:
                    # open() + imdecode em vez de cv2.imread: no Windows o
                    # imread falha em caminho não-ASCII e devolve None, o mesmo
                    # que devolveria para um PNG corrompido (ver dataset_check).
                    with open(img_path, "rb") as f:
                        dados = f.read()
                    img = cv2.imdecode(np.frombuffer(dados, dtype=np.uint8),
                                       cv2.IMREAD_GRAYSCALE)
                    if img is None:
                        continue
                    do_grupo.append(cv2.resize(img, (32, 32)))
                except Exception as e:
                    log.warning("amostra %s pulada no treino: %s", img_path, e)

            # Pasta vazia não ganha índice. A `lower_ä` da base real ficou vazia
            # (o cv2.imwrite descartava as amostras em silêncio, F1.4) e mesmo
            # assim ocupava uma saída da rede: um neurônio que nunca podia estar
            # certo, competindo com os outros em toda predição.
            if not do_grupo:
                self.classes_vazias.append(char_name)
                continue

            idx = len(self.label_map)
            real_char = folder_to_char(char_name)
            self.label_map[char_name] = idx
            self.idx_to_char[idx] = real_char

            amostras.extend(do_grupo)
            self.labels.extend([idx] * len(do_grupo))

            if len(do_grupo) < MIN_AMOSTRAS_POR_CLASSE:
                self.classes_raras.append((char_name, real_char, len(do_grupo)))

        if amostras:
            self.data = np.stack(amostras)
        self.contagens = contar_por_classe(self.labels, len(self.label_map))

    def __len__(self):
        return len(self.data)

    # Fração dos sorteios que devolve a amostra intacta. O desenho antigo
    # guardava 1 original para cada 8 cópias aumentadas, então 1/9 do treino era
    # imagem limpa — e é imagem limpa que chega na hora de predizer. Augmentar
    # 100% dos sorteios trocaria um problema por outro: `apply_random_augmentation`
    # deixa passar intacto só 0,9% das vezes (é o produto das seis probabilidades).
    FRACAO_SEM_AUGMENTATION = 1.0 / 9.0

    def __getitem__(self, idx):
        img = self.data[idx]
        if self.augment and random.random() >= self.FRACAO_SEM_AUGMENTATION:
            img = apply_random_augmentation(img)
        tensor = torch.from_numpy(np.ascontiguousarray(img)).float().div_(255.0)
        return tensor.unsqueeze(0), self.labels[idx]


# -------------------------------------------------------
# Trainer with LR Scheduler
# -------------------------------------------------------

class NeuralTrainer:
    def __init__(self, data_dir=None, model_path=None, meta_path=None):
        # Sem caminho, a base e o peso do projeto — nunca nomes soltos resolvidos no cwd
        # (RG-02a, R-43 da revisão geral 2).
        from config.paths import caminhos_modelo_glifos, pasta_de_treino
        modelo, meta = caminhos_modelo_glifos()
        self.data_dir = str(pasta_de_treino()) if data_dir is None else data_dir
        self.model_path = str(modelo) if model_path is None else model_path
        self.meta_path = str(meta) if meta_path is None else meta_path
        self.device = get_device()
        
    def train(self, epochs=20, callback=None, should_stop=None,
              calibrar=True,
              balanceamento="sqrt", paciencia=5, semente=SEMENTE_PADRAO,
              relatorio=True, base_inteira=False):
        """
        should_stop: callable sem argumentos consultado a cada época. Se devolver
        True, o treino para e o melhor modelo até ali fica salvo. Necessário para
        que a UI consiga cancelar (o treino chega a durar minutos).

        balanceamento: "sqrt" (padrão), "inverso" ou "nenhum". Ver
        `pesos_de_amostragem`. A base é 25.075:1 entre a classe mais comum e a
        mais rara. Medido com holdout de 20% por classe (8 epochs, mesma
        semente), o sorteio uniforme deixa o recall macro em 88,7% contra 96,6%
        de acurácia global, com 5 classes zeradas; com "sqrt" os dois números
        sobem, para 96,7% e 98,6%, e sobra uma classe zerada.

        paciencia: epochs sem melhora da perda de validação até parar. O modelo
        gravado é o da melhor epoch, não o da última.

        semente: fixa o split. Dois treinos da mesma base são comparáveis; se
        variasse, cada relatório mediria um conjunto diferente.

        base_inteira: treina em 100% das amostras por exatamente `epochs`
        epochs e grava a última (F1.3, PD-16). O treino com validação acha a
        melhor epoch mas deixa 20% da base fora dos pesos; este a reaproveita.
        Sem validação não há como escolher epoch nem parar cedo — o número vem
        do relatório do treino com validação —, e não sai relatório: os
        números de validação mediriam amostras que o modelo viu. A comparação
        com o modelo anterior é por fora, nas páginas rotuladas e no corpus.
        """
        dataset = CharDataset(self.data_dir, augment=True)
        if len(dataset) == 0:
            if callback:
                callback("Nenhum dado encontrado para treinamento.")
            return False

        num_classes = len(dataset.label_map)
        rotulos = np.asarray(dataset.labels, dtype=np.int64)

        divisao = dividir_estratificado(rotulos, num_classes, semente=semente)
        idx_treino = divisao.treino
        if base_inteira:
            idx_treino = np.arange(len(rotulos))
            relatorio = False
        rotulos_treino = rotulos[idx_treino]
        contagens_treino = contar_por_classe(rotulos_treino, num_classes)
        tem_validacao = len(divisao.validacao) > 0 and not base_inteira

        # A augmentation fica no subconjunto de treino; a validação é avaliada
        # direto sobre os originais, por `avaliacao.avaliar`. Medir sobre imagem
        # aumentada tornaria o número irreprodutível entre execuções.
        treino_ds = Subset(dataset, idx_treino.tolist())

        # Um epoch = uma passada de len(treino) sorteios. Com o sampler as
        # classes raras aparecem muitas vezes e as comuns poucas, mas o total
        # sorteado continua sendo o tamanho do conjunto de treino.
        if balanceamento == "nenhum":
            dataloader = DataLoader(treino_ds, batch_size=64, shuffle=True)
        else:
            # Os pesos vêm das contagens **do treino**, não da base inteira:
            # usar a base contaria amostras que o modelo não vai ver.
            pesos = pesos_de_amostragem(contagens_treino, rotulos_treino,
                                        modo=balanceamento)
            sampler = WeightedRandomSampler(torch.DoubleTensor(pesos),
                                            len(idx_treino), replacement=True)
            # shuffle é incompatível com sampler — o sorteio já é aleatório.
            dataloader = DataLoader(treino_ds, batch_size=64, sampler=sampler)

        model = SimpleCNN(num_classes).to(self.device)

        criterion = nn.CrossEntropyLoss()
        optimizer = optim.Adam(model.parameters(), lr=0.001)

        # Learning Rate Scheduler: reduz o LR ao longo do treinamento
        scheduler = optim.lr_scheduler.StepLR(optimizer, step_size=7, gamma=0.5)

        model.train()

        if callback:
            n = dataset.contagens
            maior, menor = int(n.max()), int(n[n > 0].min())
            callback(f"Treinando: {len(dataset)} amostras, {num_classes} classes "
                     f"(augmentation sob demanda, balanceamento={balanceamento})")
            callback(f"Divisão: {divisao}" if not base_inteira else
                     f"Base inteira: {len(idx_treino)} amostras no treino, "
                     f"{epochs} epochs fixas, grava a última")
            if divisao.sem_validacao and not base_inteira:
                # Dizer isto alto é metade do ponto da F1.3: uma acurácia de
                # validação que ignora um terço das classes em silêncio é o
                # mesmo defeito que esta fase veio corrigir.
                callback(f"{len(divisao.sem_validacao)} classes pequenas demais "
                         "para dividir vão inteiras para o treino — os números "
                         "de validação não dizem nada sobre elas")
            if not tem_validacao and not base_inteira:
                callback("AVISO: base pequena demais para separar validação. O "
                         "melhor modelo volta a ser escolhido pela perda de "
                         "treino, que é o critério ruim que a F1.3 substituiu.")
            callback(f"Desbalanceamento da base: {maior}:{menor}")
            if dataset.classes_vazias:
                callback(f"Ignoradas {len(dataset.classes_vazias)} pasta(s) sem "
                         f"amostra: {', '.join(dataset.classes_vazias[:8])}")
            if dataset.classes_raras:
                # Reportar, não excluir: nesta base as classes minúsculas são
                # 'K', 'Q' e os símbolos de anotação — vocabulário do domínio.
                lista = ", ".join(f"{c!r}({q})" for _, c, q in
                                  sorted(dataset.classes_raras, key=lambda t: t[2])[:12])
                callback(f"{len(dataset.classes_raras)} classes com menos de "
                         f"{MIN_AMOSTRAS_POR_CLASSE} amostras: {lista}"
                         f"{' ...' if len(dataset.classes_raras) > 12 else ''}")
                callback("Elas entram no treino com repetição, mas colete mais "
                         "amostras: uma classe assim generaliza pouco.")

        def gravar_modelo(estado):
            torch.save(estado, self.model_path)
            meta = {
                "schema_version": SCHEMA_META,
                "label_map": dataset.label_map,
                "idx_to_char": dataset.idx_to_char,
                "num_classes": num_classes,
                # Volta a 1,0 de propósito: a temperatura da F1.9 é ajustada
                # para UM modelo. Herdar a do modelo anterior aplicaria uma
                # correção medida sobre outros pesos — pior que não calibrar.
                # `python scripts/medidas/calibrar_modelo.py --gravar` reajusta.
                "temperatura": 1.0,
                # Amarra este metadado a ESTE arquivo de pesos. Ver
                # `impressao_do_modelo` para o defeito que isto fecha.
                "modelo_sha256": impressao_do_modelo(self.model_path),
                "classes_sha256": impressao_das_classes(dataset.idx_to_char),
                "treinado_em": datetime.datetime.now().isoformat(timespec="seconds"),
            }
            # Encoding explícito: sem ele o Python usa o do sistema (cp1252
            # no Windows) e o metadado, que é cheio de símbolos Unicode,
            # quebra na leitura. Funcionava por acaso porque o json.dump
            # padrão escapa tudo em ASCII.
            with open(self.meta_path, "w", encoding="utf-8") as f:
                json.dump(meta, f, ensure_ascii=False)

        melhor_perda = float("inf")
        melhor_epoch = 0
        melhor_estado = None
        sem_melhora = 0
        historico = []
        av_val = None
        cancelado = False

        for epoch in range(epochs):
            if should_stop is not None and should_stop():
                cancelado = True
                break

            running_loss = 0.0
            correct = 0
            total_samples = 0

            for inputs, labels in dataloader:
                inputs, labels = inputs.to(self.device), labels.to(self.device)

                optimizer.zero_grad()
                outputs = model(inputs)
                loss = criterion(outputs, labels)
                loss.backward()
                optimizer.step()

                running_loss += loss.item()

                _, predicted = torch.max(outputs, 1)
                correct += (predicted == labels).sum().item()
                total_samples += labels.size(0)

            scheduler.step()

            perda_treino = running_loss / len(dataloader)
            acc_treino = 100.0 * correct / total_samples
            lr = optimizer.param_groups[0]["lr"]

            if tem_validacao:
                av_val = avaliar(model, dataset.data, rotulos, divisao.validacao,
                                 num_classes, self.device)
                criterio_atual = av_val.perda
                linha = (f"Epoch {epoch+1}/{epochs} - val loss {av_val.perda:.4f} "
                         f"- val acc {av_val.acuracia:.2f}% "
                         f"- macro {av_val.recall_macro:.2f}% "
                         f"- treino loss {perda_treino:.4f}")
            else:
                criterio_atual = perda_treino
                linha = (f"Epoch {epoch+1}/{epochs} - Loss: {perda_treino:.4f} "
                         f"- Acc(treino): {acc_treino:.1f}% - LR: {lr:.6f}")

            historico.append({
                "epoch": epoch + 1,
                "perda_treino": perda_treino,
                "acuracia_treino": acc_treino,
                "perda_val": av_val.perda if av_val else float("nan"),
                "acuracia_val": av_val.acuracia if av_val else float("nan"),
                "macro_val": av_val.recall_macro if av_val else float("nan"),
                "lr": lr,
            })

            # O checkpoint é pela perda de VALIDAÇÃO. Pela perda de treino, o
            # "melhor modelo" era o do momento de maior overfitting — quanto
            # mais o modelo decorava, melhor parecia.
            if base_inteira:
                # A epoch foi escolhida antes, pelo treino com validação; a
                # perda de treino aqui não escolhe nada. Grava a cada epoch
                # para que um cancelamento deixe a última completa.
                melhor_epoch = epoch + 1
                melhor_estado = {k: v.detach().cpu().clone()
                                 for k, v in model.state_dict().items()}
                gravar_modelo(melhor_estado)
            elif criterio_atual < melhor_perda:
                melhor_perda = criterio_atual
                melhor_epoch = epoch + 1
                melhor_estado = {k: v.detach().cpu().clone()
                                 for k, v in model.state_dict().items()}
                gravar_modelo(melhor_estado)
                sem_melhora = 0
            else:
                sem_melhora += 1

            if callback:
                callback(linha)

            if tem_validacao and sem_melhora >= paciencia:
                if callback:
                    callback(f"Early stopping: {paciencia} epochs sem melhora da "
                             f"validação. Vale a epoch {melhor_epoch}.")
                break

        epochs_rodadas = len(historico)
        if melhor_estado is None:
            # Cancelado antes de terminar a primeira epoch: nada foi treinado.
            if callback:
                callback("Treino cancelado antes da primeira epoch; nada foi gravado.")
            return False

        # O relatório descreve o modelo GRAVADO, não o da última epoch.
        model.load_state_dict(melhor_estado)

        if cancelado and callback:
            callback(f"Treino interrompido. Vale a epoch {melhor_epoch}, "
                     "que está gravada.")

        caminho_relatorio = None
        if relatorio and tem_validacao:
            av_val = avaliar(model, dataset.data, rotulos, divisao.validacao,
                             num_classes, self.device)
            av_teste = (avaliar(model, dataset.data, rotulos, divisao.teste,
                                num_classes, self.device)
                        if len(divisao.teste) else None)

            pasta = os.path.dirname(os.path.abspath(self.model_path))
            pasta_erros = os.path.join(pasta, "relatorio_treino_erros")
            gravados = salvar_amostras_erradas(pasta_erros, dataset.data, av_val,
                                               dataset.idx_to_char)
            texto = texto_do_relatorio(av_val, dataset.idx_to_char, divisao,
                                       epochs_rodadas, melhor_epoch, historico,
                                       av_teste,
                                       pasta_erros if gravados else None)
            caminho_relatorio = gravar_relatorio(
                os.path.join(pasta, "relatorio_treino.txt"), texto, av_val,
                dataset.idx_to_char, divisao, historico, av_teste)

            if callback:
                callback(f"Validação: {av_val.acuracia:.2f}% de acurácia, "
                         f"{av_val.recall_macro:.2f}% de recall macro, "
                         f"{av_val.classes_zeradas()} classe(s) zerada(s)")
                if av_teste is not None:
                    callback(f"Teste (nunca usado em decisão): "
                             f"{av_teste.acuracia:.2f}%")
                callback(f"Relatório em {caminho_relatorio}")
        elif callback:
            callback(f"Treinamento concluído na epoch {melhor_epoch}. Modelo salvo.")

        if calibrar:
            self._calibrar(model, callback)
        return True

    def _calibrar(self, model, callback=None):
        """
        Ajusta e grava a temperatura do modelo recém-treinado (F27).

        **Aqui e não num comando à parte.** `gravar_modelo` escreve
        `temperatura: 1.0` de propósito — herdar a do modelo anterior aplicaria
        correção medida sobre outros pesos —, e até a F26 nada dizia que ela
        precisava ser refeita. O modelo de 14/08 rodou um dia em softmax cru,
        com a fila de revisão mostrando 11% dos erros em vez de 23%. O aviso da
        F26 é o remédio para quem já tem um modelo assim; este é o que impede o
        próximo.

        **Custa 20 s** — 8,6 s para colher os logits das páginas rotuladas e
        11,6 s para ajustar a temperatura —, contra os minutos de um treino. Era
        essa medida que faltava para decidir emendá-la aqui.

        **Nunca derruba o treino.** O modelo já está gravado e vale; o que se
        perde numa falha aqui é a calibração, e o aviso da F26 passa a acender.
        Sem página rotulada é o estado normal de quem nunca rotulou uma, e não
        um erro.
        """
        from core import calibracao_de_pagina as cal

        if callback:
            callback("Calibrando a confiança nas páginas rotuladas...")
        try:
            with open(self.meta_path, encoding="utf-8") as f:
                meta = json.load(f)
            # Sem isto o dropout continuaria ligado e os logits sairiam de um
            # modelo que não é o que a aplicação usa.
            model.eval()
            T, paginas, chars = cal.ajustar(model, meta, self.device)
        except cal.SemPaginasRotuladas as e:
            if callback:
                callback(f"Sem calibração: {e}. A confiança fica em softmax "
                         "cru — rotule uma página e rode "
                         "`python scripts/medidas/calibrar_modelo.py --gravar`.")
            return
        except Exception as e:                      # noqa: BLE001
            if callback:
                callback(f"A calibração falhou ({e}). O modelo está gravado e "
                         "vale; rode `python scripts/medidas/calibrar_modelo.py --gravar`.")
            return

        if cal.no_limite(T):
            # Recusar é mais seguro que gravar: T na borda esmaga toda a
            # confiança, e aí **nada** passa pelo `NEURAL_THRESHOLD` — a cadeia
            # inteira mudaria de comportamento sem ninguém ter pedido. Em
            # softmax cru pelo menos o aviso da F26 acende.
            if callback:
                callback(f"Calibração recusada: a temperatura ajustada "
                         f"({T:.4f}) parou na borda do intervalo "
                         f"{cal.LIMITES[0]}–{cal.LIMITES[1]}, o que quer dizer "
                         f"que o modelo e as páginas rotuladas não combinam. A "
                         f"confiança fica em softmax cru; rode "
                         f"`python scripts/medidas/calibrar_modelo.py` para ver as tabelas.")
            return

        cal.gravar_temperatura(self.meta_path, T)
        if callback:
            callback(f"Calibrado: T = {T:.4f}, ajustado em {chars} caracteres "
                     f"de {paginas} página(s) rotulada(s).")

class NeuralPredictor:
    def __init__(self, model_path=None, meta_path=None):
        if model_path is None or meta_path is None:
            from config.paths import caminhos_modelo_glifos
            modelo, meta = caminhos_modelo_glifos()
            model_path = str(modelo) if model_path is None else model_path
            meta_path = str(meta) if meta_path is None else meta_path
        self.model_path = model_path
        self.meta_path = meta_path
        self.model = None
        self.idx_to_char = {}
        # O inverso, construído na primeira `probabilidade_de` (F69). Não sai do
        # `load` porque quem só reconhece nunca precisa dele.
        self._char_to_idx = None
        self.device = get_device()
        self.loaded = False
        # 1.0 = softmax cru. Modelo gravado antes da F1.9 não tem o campo, e
        # neutro é o único padrão seguro: uma temperatura chutada mexeria em
        # todo número que a UI mostra.
        self.temperatura = 1.0
        # Por que a carga recusou, e o que dá para dizer a quem carregou.
        self.erro = ""
        self.aviso = ""
        # O softmax de cada recorte já lido; ver `_probabilidades`.
        self._recortes = {}

    #: Quantos recortes `_probabilidades` guarda antes de esvaziar a memória.
    #: A prova de uma palavra passa por algumas centenas de recortes distintos, e
    #: cada um custa poucos KB aqui (os bytes do recorte e o vetor); esvaziar
    #: inteira, e não um por um, é o que dispensa trava entre a thread da
    #: interface e a da exportação — trocar o dicionário é uma operação só.
    RECORTES_GUARDADOS = 4096

    def load(self):
        self.erro = self.aviso = ""
        self._recortes = {}
        if not os.path.exists(self.model_path) or not os.path.exists(self.meta_path):
            return False

        try:
            with open(self.meta_path, "r", encoding="utf-8") as f:
                meta = json.load(f)

            self.idx_to_char = {int(k): v for k, v in meta["idx_to_char"].items()}
            num_classes = meta["num_classes"]

            esperado = meta.get("modelo_sha256")
            if esperado:
                encontrado = impressao_do_modelo(self.model_path)
                if encontrado != esperado:
                    # Recusar, e não seguir avisando: um par trocado devolve
                    # caracteres errados sem nenhum sintoma, e "continuar com
                    # aviso" na prática é continuar.
                    self.erro = (
                        f"{os.path.basename(self.model_path)} não é o modelo "
                        f"descrito por {os.path.basename(self.meta_path)}.\n\n"
                        "Os dois precisam vir da mesma rodada de treino — o "
                        "metadado traduz índice em caractere, e índices de "
                        "outro treino apontam para as letras erradas, sem "
                        "erro nenhum.\n\n"
                        "Treine de novo (Ferramentas → Treinar Rede Neural) ou "
                        "reponha o par completo.")
                    log.error("o modelo não carregou: %s", self.erro)
                    return False
            else:
                # Modelo anterior à F7.3 não tem a impressão. Segue carregando:
                # ele funcionava antes e recusá-lo agora quebraria quem já tem
                # um treinado.
                self.aviso = (
                    f"{os.path.basename(self.meta_path)} é de um formato "
                    "anterior e não permite conferir se o modelo é o descrito. "
                    "Um novo treino grava a conferência.")

            try:
                t = float(meta.get("temperatura", 1.0))
                self.temperatura = t if t > 0 else 1.0
            except (TypeError, ValueError):
                self.temperatura = 1.0

            if self.temperatura == 1.0:
                # Acumula em vez de substituir: um metadado antigo pode estar
                # sem impressão **e** sem calibração, e as duas ressalvas são
                # independentes.
                self.aviso = ((self.aviso + "\n\n" if self.aviso else "")
                              + AVISO_SEM_CALIBRACAO)

            self.model = SimpleCNN(num_classes).to(self.device)
            # `weights_only=True` como em `core.diagrama`: um `.pth` é um
            # pickle, e sem isso abrir um arquivo de terceiro executa o que
            # estiver dentro. O modelo grava `state_dict` puro, que cabe.
            self.model.load_state_dict(torch.load(self.model_path, map_location=self.device,
                                                  weights_only=True))
            self.model.eval()
            self.loaded = True
            return True
        except Exception as e:
            # O motivo tem de ficar em `self.erro`: é ele que `LearningService
            # .motivo_do_modelo` mostra. Com o `print` sozinho, o app aberto por
            # atalho (sem console) dizia "veja o console para o erro exato" e
            # não havia console nenhum.
            self.erro = (f"Não foi possível carregar "
                         f"{os.path.basename(self.model_path)}: "
                         f"{type(e).__name__}: {e}")
            log.error("o modelo não carregou: %s", self.erro)
            return False
            
    def predict_topk(self, img_np, k=5):
        """
        As `k` classes mais prováveis, `[(char, probabilidade), ...]`.

        Existe para a F19. A rede recebe o recorte normalizado em 32x32, e ali
        `c` e `C` são a mesma imagem — ela **não tem como** escolher, e a
        medição mostra que ela de fato hesita entre as duas. Quem desempata é a
        altura relativa à linha, que não está na entrada dela; para isso ser
        possível é preciso ver as candidatas, e não só a vencedora.
        """
        if not self.loaded:
            return []

        probs = self._probabilidades(img_np)
        if probs is None:
            return []
        k = max(1, min(int(k), probs.shape[0]))
        valores, indices = torch.topk(probs, k)
        # Índice sem caractere sai vazio, e não `"?"`: o `?` é NAG (ME-00b, M-56).
        return [(self.idx_to_char.get(int(i), ""), float(v))
                for v, i in zip(valores, indices)]

    def probabilidade_de(self, img_np, char: str) -> float:
        """
        Quanto a rede dá a **esta** classe, e não à vencedora dela (F69).

        `predict_topk` só serve quem quer as candidatas mais prováveis. A prova
        visual faz a pergunta ao contrário — "o dicionário diz que aqui está um
        `y`; quanto você dá a `y`?" —, e a resposta certa costuma estar longe do
        topo: se estivesse no topo, o caractere não teria saído errado.

        Zero para classe que o modelo não conhece, que é o mesmo que dizer "não
        posso afirmar isto" — e é a resposta segura, porque quem chama usa o
        número para **autorizar** uma troca.
        """
        if not self.loaded:
            return 0.0
        if self._char_to_idx is None:
            self._char_to_idx = {c: i for i, c in self.idx_to_char.items()}
        idx = self._char_to_idx.get(char)
        if idx is None:
            return 0.0
        probs = self._probabilidades(img_np)
        return 0.0 if probs is None else float(probs[idx])

    def margem_de_confianca(self, img_np) -> float:
        """
        `1 - p2/p1` sobre as duas classes mais prováveis — a razão de Lowe da rede.

        É a irmã de `CharacterLearner.margem_de_confianca`, e responde a mesma
        pergunta: **o vencedor estava claramente à frente?** A F44 mediu que essa
        pergunta filtra a revisão muito melhor que "o quanto isto se parece com
        o que eu conheço", e trocou o corte da fila onde havia margem. Só o k-NN
        produzia uma; no caminho neural a rede responde 96,6% dos boxes, e para
        eles a fila continuou na régua velha. Esta função é o que falta para
        fechar isso — ver F47.

        1,0 é certeza (a segunda candidata é desprezível), 0,0 é empate. Vale
        0,0 quando a rede não carregou ou só conhece uma classe, que é o mesmo
        que dizer "não há do que duvidar aqui, mas também não há o que afirmar".
        """
        topo = self.predict_topk(img_np, k=2)
        if len(topo) < 2:
            return 0.0
        p1, p2 = topo[0][1], topo[1][1]
        if p1 <= 0.0:
            return 0.0
        return float(min(1.0, max(0.0, 1.0 - p2 / p1)))

    def _probabilidades(self, img_np):
        """O softmax da rede para um recorte, ou None se ela não carregou.

        **Guardado por recorte** (F119). A prova do reparo pergunta ao mesmo
        pedaço de papel por uma letra de cada vez — uma por candidato do
        dicionário —, e cada pergunta era uma passada da rede para ler uma
        posição só do mesmo vetor: no sumário do Rabinovich, 22.852 candidatos
        sobre sete boxes. O vetor é o mesmo para qualquer letra, e a rede é
        determinística, então nenhum número muda; a temperatura entra na chave
        porque é ela que faz o vetor, e o `load` esvazia a memória porque os
        pesos podem ter mudado.
        """
        if not self.loaded:
            return None

        img_np = np.ascontiguousarray(img_np)
        chave = (self.temperatura, img_np.shape, img_np.dtype.str, img_np.tobytes())
        guardado = self._recortes.get(chave)
        if guardado is not None:
            return guardado

        if len(img_np.shape) == 3:
            img_gray = cv2.cvtColor(img_np, cv2.COLOR_RGB2GRAY)
        else:
            img_gray = img_np

        img = cv2.resize(img_gray, (32, 32)).astype(np.float32) / 255.0
        tensor = torch.tensor(img[None, None, :, :]).to(self.device)
        with torch.no_grad():
            saida = self.model(tensor)
            probs = F.softmax(saida / self.temperatura, dim=1)[0]
        if len(self._recortes) >= self.RECORTES_GUARDADOS:
            self._recortes = {}
        self._recortes[chave] = probs
        return probs

    def predict(self, img_np):
        if not self.loaded:
            # Vazio, e não `"?"` (ME-00b, M-56): o `?` é um NAG de verdade, e o crivo de
            # notação o aceitaria como leitura. É o contrato de `predict_neural`.
            return "", 0.0

        # Preprocess
        if len(img_np.shape) == 3:
            img_gray = cv2.cvtColor(img_np, cv2.COLOR_RGB2GRAY)
        else:
            img_gray = img_np
            
        img = cv2.resize(img_gray, (32, 32))
        img = img.astype(np.float32) / 255.0
        img = np.expand_dims(img, axis=0) # (1, 32, 32)
        img = np.expand_dims(img, axis=0) # (1, 1, 32, 32)
        
        tensor = torch.tensor(img).to(self.device)

        with torch.no_grad():
            outputs = self.model(tensor)
            # Temperatura (F1.9): divide os logits antes do softmax. Não muda
            # qual classe vence — só a confiança —, então nenhuma leitura muda
            # de caractere por causa dela.
            probs = F.softmax(outputs / self.temperatura, dim=1)

            conf, predicted = torch.max(probs, 1)
            
            idx = predicted.item()
            confidence = conf.item()
            
            char = self.idx_to_char.get(idx, "")
            
            return char, confidence
