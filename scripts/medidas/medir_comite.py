"""O espaço que um comitê de classificadores de glifo teria neste programa (PD-37).

O AbbyChessCraft planejou um OCR por comitê (`docs/SPEC-ocr-comite.md` de lá, 0.2): cinco
classificadores de glifo votando em cada caractere, com a discordância indo à revisão, e o
objetivo de baixar o **erro silencioso** — o token errado que passa sem marca. A pergunta aqui era
se valia trazer o plano, e ela se responde com três medidas, uma por subcomando:

    .venv\\Scripts\\python.exe scripts/medidas/medir_comite.py corpus
    .venv\\Scripts\\python.exe scripts/medidas/medir_comite.py glifo
    .venv\\Scripts\\python.exe scripts/medidas/medir_comite.py inventario

- `corpus`: as páginas do `benchmarks/corpus_v2.json`, lidas pelo caminho da régua
  (`core.rodada`). Os tokens das linhas do roteamento se alinham aos da referência; cada token
  errado diz se a linha dele tinha motivo na fila (`editorial_suspeitas.motivos_da_linha`) e de
  onde veio: a âncora (a rede de glifos), o motor (o Tesseract), os dois, ou nenhum. A ordem das
  linhas do roteamento não é a do texto final (o cabeçalho e a legenda mudam de lugar), e isso
  aparece como um token perdido e o mesmo token inserido: os pares que se anulam saem da conta
  (`anular_trocas_de_ordem`).
- `glifo`: as páginas rotuladas à mão (`calibracao_de_pagina.paginas_rotuladas`), com três pesos
  da rede como votantes sobre a mesma segmentação: a falha dupla, os erros confiantes e unânimes,
  quanto a discordância acha dos erros e quanto marca dos acertos. Três pesos da mesma rede, em
  dados quase iguais, são o pior caso de diversidade: o número é um piso do que arquiteturas
  diferentes dariam, não uma previsão.
- `inventario`: os recortes de `config.paths.pasta_de_treino()`, pelo cabeçalho do PNG (não abre
  a imagem nem grava nada): quantos estão em 32x32, quantos no tamanho cru, e a origem provável
  pelo nome do arquivo.

Nada disto é versionado como saída: os números estão na linha da PD-37 do
`docs/ROADMAP_PENDENCIAS.md`, e o console traz os tokens, que são texto de livro.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import struct
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

#: Os pesos que votam em `glifo`: o de produção e dois guardados na raiz.
MODELOS = {
    "A": ("custom_model.pth", "model_meta.json"),
    "B": ("custom_model_2026-11-09_recusado.pth", "model_meta_2026-11-09_recusado.json"),
    "C": ("custom_model_2026-08-24_antes_das_314_classes.pth",
          "model_meta_2026-08-24_antes_das_314_classes.json"),
}

#: Confiança calibrada a partir da qual um erro é "confiante": o piso que a fila de hoje usa
#: para não pedir revisão.
CONFIANTE = 0.9

_CONFUNDIVEIS = [set("oO0"), set("sS"), set("cC"), set("vV"), set("wW"), set("xX"), set("zZ"),
                 set("uU"), set("pP"), set("kK"), set("l1I|!")]

_RE_UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\.png$")
_RE_COLETA = re.compile(r"^c\d{3}_p\d{4}(_o[0-9a-f]+)?_[0-9a-f]{8}\.png$")
_RE_COLETA_ANTIGA = re.compile(r"^p\d{4}_c\d{3}")


# --------------------------------------------------------------------- partes puras

def origem_do_token(token: str, ancora: list[str], motor: list[str]) -> str:
    """De onde veio um token lido: `glifo`, `motor`, `ambos` ou `nenhum`."""
    na, nm = token in ancora, token in motor
    if na and nm:
        return "ambos"
    if na:
        return "glifo"
    if nm:
        return "motor"
    return "nenhum"


def anular_trocas_de_ordem(itens: list[dict]) -> None:
    """Marca como `ordem` (e não errado) o token perdido que reaparece inserido na mesma página.

    É a linha que o roteamento guarda num lugar e o texto final põe noutro: não é erro de leitura.
    """
    perdidos = Counter(i["ref"] for i in itens if i["tipo"] == "remocao")
    inseridos = Counter(i["lido"] for i in itens if i["tipo"] == "insercao")
    anulaveis = perdidos & inseridos
    resta_perdido, resta_inserido = Counter(anulaveis), Counter(anulaveis)
    for item in itens:
        if item["tipo"] == "remocao" and resta_perdido[item["ref"]] > 0:
            resta_perdido[item["ref"]] -= 1
            item.update(tipo="ordem", errado=False)
        elif item["tipo"] == "insercao" and resta_inserido[item["lido"]] > 0:
            resta_inserido[item["lido"]] -= 1
            item.update(tipo="ordem", errado=False)


def resumir_corpus(paginas: dict[str, list[dict]]) -> dict:
    """Por domínio: tokens da referência, errados, marcados, silenciosos e a origem de cada um."""
    resumo = {}
    for dominio in ("prose", "notation"):
        conta, origem = Counter(), Counter()
        for itens in paginas.values():
            for item in itens:
                if item["dominio"] != dominio:
                    continue
                if item["ref"] is not None:
                    conta["tokens"] += 1
                if not item["errado"]:
                    continue
                conta["errados"] += 1
                situacao = "marcados" if item["marcado"] else "silenciosos"
                conta[situacao] += 1
                origem[f"{situacao}:{item['origem']}"] += 1
        resumo[dominio] = {**conta, "origem": dict(sorted(origem.items()))}
    return resumo


def familia(caractere: str) -> str:
    """A família do caractere certo, para a tabela de `glifo`."""
    if len(caractere) != 1:
        return "ligadura/outro"
    if caractere.islower():
        return "minúscula"
    if caractere.isupper():
        return "maiúscula"
    if caractere.isdigit():
        return "dígito"
    if 0x2654 <= ord(caractere) <= 0x265F:
        return "figurina"
    return "sinal/pontuação"


def tipo_do_erro(certo: str, lido: str) -> str:
    """`caixa` (o mesmo desenho em dois tamanhos), `forma` (grupo confundível) ou `outro`."""
    if certo != lido and certo.lower() == lido.lower():
        return "caixa"
    if any(certo in grupo and lido in grupo for grupo in _CONFUNDIVEIS):
        return "forma"
    return "outro"


def origem_do_recorte(nome: str) -> str:
    """A origem provável de um recorte da base, pelo nome do arquivo.

    UUID: o lote que rotula pela classe prevista (`batch_extract_and_classify`) ou a mescla de
    uma pasta (`merge_into_training`). `c…_p…`: a coleta, com o SHA do livro quando há (M-26).
    `p…_c…`: a coleta de antes da troca de ordem. O resto: o ensino à mão e as sementes.
    """
    if _RE_UUID.match(nome):
        return "uuid"
    achado = _RE_COLETA.match(nome)
    if achado:
        return "coleta_com_livro" if achado.group(1) else "coleta_sem_livro"
    if _RE_COLETA_ANTIGA.match(nome):
        return "coleta_antiga"
    return "outro"


def tamanho_do_png(cabecalho: bytes) -> tuple[int, int]:
    """Largura e altura do IHDR, dos primeiros 24 bytes do PNG; `(0, 0)` se não for PNG."""
    if len(cabecalho) < 24 or cabecalho[:8] != b"\x89PNG\r\n\x1a\n":
        return 0, 0
    return struct.unpack(">II", cabecalho[16:24])


# --------------------------------------------------------------------- corpus

def _norm(texto: str) -> str:
    from core.ocr_ab import normalizar_tipografia
    return " ".join(normalizar_tipografia(texto).split())


def itens_da_pagina(lida, referencia: str) -> list[dict]:
    """Cada token da referência (e cada inserção) com o veredito, a marca e a origem."""
    from core.editorial_suspeitas import motivos_da_linha
    from core.ocr_ab import _dominio_do_token, alinhar_tokens

    lidos, de_onde = [], []
    for registro in lida.roteamento:
        texto = str(registro.get("texto") or "")
        if not texto.strip():
            continue
        motivos = [m.codigo for m in motivos_da_linha(registro)]
        ancora = _norm(str(registro.get("ancora") or "")).split()
        motor = _norm(str(registro.get("linha_ocr") or "")).split()
        for token in _norm(texto).split():
            lidos.append(token)
            de_onde.append((motivos, ancora, motor))
    k, itens = -1, []
    for ref, lido in alinhar_tokens(_norm(referencia).split(), lidos):
        if lido is not None:
            k += 1
        if lido is None:
            itens.append({"ref": ref, "lido": None, "dominio": _dominio_do_token(ref),
                          "tipo": "remocao", "errado": True, "marcado": False,
                          "motivos": [], "origem": "perdido"})
            continue
        motivos, ancora, motor = de_onde[k]
        errado = ref != lido
        tipo = "insercao" if ref is None else ("troca" if errado else "certo")
        itens.append({"ref": ref, "lido": lido, "dominio": _dominio_do_token(ref or lido),
                      "tipo": tipo, "errado": errado, "marcado": bool(motivos),
                      "motivos": motivos,
                      "origem": origem_do_token(lido, ancora, motor) if errado else ""})
    anular_trocas_de_ordem(itens)
    return itens


def medir_corpus(manifesto: Path, ensemble: bool = False) -> int:
    from core import livro
    from core.rodada import (_leitores_da_regua, _ler_referencia, _opcoes_da_regua,
                             paginas_do_manifesto)
    from core.services.learning_service import LearningService
    from core.services.ocr_service import OCRService

    service = LearningService()
    if not service.load_predictor():
        print("a rede de glifos não carregou", file=sys.stderr)
        return 2
    ocr = OCRService()
    paginas = {}
    for pagina in paginas_do_manifesto(manifesto):
        opcoes = _opcoes_da_regua(pagina["idioma"], service, ensemble=ensemble)
        classificar, ler, ler_faixa = _leitores_da_regua(service, ocr, opcoes)
        numero = pagina["page_index"] - pagina["page_index_base"]
        lida = next(iter(livro.extrair(str(pagina["pdf"]), classificar, paginas=[numero],
                                       ler_pagina=ler, ler_faixa=ler_faixa, **opcoes.kwargs())))
        referencia = _ler_referencia(pagina["referencia"])["text"]
        paginas[pagina["id"]] = itens_da_pagina(lida, referencia)
    print(json.dumps(resumir_corpus(paginas), ensure_ascii=False, indent=1))
    marcados = sum(i["marcado"] for itens in paginas.values() for i in itens
                   if i["tipo"] in ("certo", "troca"))
    lidos = sum(1 for itens in paginas.values() for i in itens if i["tipo"] in ("certo", "troca"))
    print(f"tokens lidos em linha com motivo na fila: {marcados} de {lidos}")
    for pid, itens in paginas.items():
        print("==", pid)
        for item in itens:
            if item["errado"]:
                print(f"  {'marcado ' if item['marcado'] else 'silêncio'} {item['dominio'][:4]} "
                      f"{item['origem']:7} {item['tipo']:8} {item['ref']!r} -> {item['lido']!r} "
                      f"{','.join(item['motivos'])}")
    return 0


# --------------------------------------------------------------------- glifo

def _carregar(pesos: str, meta_path: str, device):
    import torch
    from core.neural_model import SimpleCNN

    meta = json.loads((RAIZ / meta_path).read_text(encoding="utf-8"))
    modelo = SimpleCNN(meta["num_classes"])
    modelo.load_state_dict(torch.load(RAIZ / pesos, map_location=device, weights_only=True))
    modelo.to(device).eval()
    idx = {int(k): v for k, v in meta["idx_to_char"].items()}
    return modelo, idx, float(meta.get("temperatura") or 1.0)


def medir_glifo() -> int:
    import numpy as np
    import torch
    from PIL import Image

    from core.avaliacao_pagina import carregar_box, comparar, normalizar
    from core.calibracao_de_pagina import MIN_ROTULADOS, _logits, paginas_rotuladas
    from core.services.box_service import BoxService

    device = torch.device("cpu")
    modelos = {k: _carregar(p, m, device) for k, (p, m) in MODELOS.items()}
    glifos = []
    for imagem, caminho_box in paginas_rotuladas(str(RAIZ)):
        img = Image.open(imagem).convert("L")
        rotulados = carregar_box(caminho_box, img.size[1])
        if len(rotulados) < MIN_ROTULADOS:
            continue
        arr = np.array(img)
        boxes = BoxService.generate_boxes_opencv(img, separar_colados=True)
        if not boxes:
            continue
        recortes = [arr[b.y1:b.y2, b.x1:b.x2] for b in boxes]
        votos = {}
        for k, (modelo, idx, temperatura) in modelos.items():
            prob = torch.softmax(torch.from_numpy(_logits(modelo, device, recortes) / temperatura), 1)
            prob = prob.numpy()
            topo = prob.argmax(1)
            votos[k] = [(normalizar(idx.get(int(t), "?")), float(prob[i, t])) for i, t in enumerate(topo)]
        for i, b in enumerate(boxes):
            b.char = votos["A"][i][0]
        for i, j in comparar(boxes, rotulados).pares:
            glifos.append((os.path.basename(imagem), normalizar(rotulados[j].char),
                           {k: votos[k][i] for k in votos}))

    por_familia = defaultdict(Counter)
    tipos, unanimes = Counter(), Counter()
    for _pagina, certo, voto in glifos:
        conta = por_familia[familia(certo)]
        conta["glifos"] += 1
        lido, prob = voto["A"]
        outros = [voto[k][0] for k in voto if k != "A"]
        for k in voto:
            conta[f"erros_{k}"] += voto[k][0] != certo
        if lido == certo:
            conta["discordancia_no_acerto"] += any(o != lido for o in outros)
            continue
        confiante = prob >= CONFIANTE
        conta["erros_A_confiantes"] += confiante
        conta["falha_dupla_AB"] += voto["B"][0] != certo
        conta["unanimes_no_erro"] += all(o == lido for o in outros)
        conta["confiantes_e_unanimes"] += confiante and all(o == lido for o in outros)
        conta["discordancia_no_erro"] += any(o != lido for o in outros)
        conta["maioria_certa"] += all(o == certo for o in outros)
        tipos[(tipo_do_erro(certo, lido), "confiante" if confiante else "duvidoso")] += 1
        if confiante and all(o == lido for o in outros):
            unanimes[(certo, lido)] += 1
    total = Counter()
    for conta in por_familia.values():
        total.update(conta)
    por_familia["TOTAL"] = total
    chaves = ["glifos", "erros_A", "erros_B", "erros_C", "erros_A_confiantes", "falha_dupla_AB",
              "unanimes_no_erro", "confiantes_e_unanimes", "discordancia_no_erro", "maioria_certa",
              "discordancia_no_acerto"]
    print(f"páginas: {len({g[0] for g in glifos})}  glifos pareados: {len(glifos)}")
    print("família".ljust(16) + "".join(c[:15].rjust(16) for c in chaves))
    for nome in sorted(por_familia, key=lambda f: (f == "TOTAL", -por_familia[f]["glifos"])):
        print(nome.ljust(16) + "".join(str(por_familia[nome][c]).rjust(16) for c in chaves))
    print("\nerros de A por tipo:", dict(tipos))
    print("confiantes e unânimes (certo -> lido):", unanimes.most_common(30))
    return 0


# --------------------------------------------------------------------- inventário

def medir_inventario(pasta: Path) -> int:
    por_origem, esticados, crus_por_classe, total_por_classe = Counter(), Counter(), Counter(), Counter()
    por_dia, tamanhos = Counter(), Counter()
    for classe in os.scandir(pasta):
        if not classe.is_dir() or classe.name.startswith("_"):
            continue
        for arquivo in os.scandir(classe.path):
            if not arquivo.name.lower().endswith(".png"):
                continue
            with open(arquivo.path, "rb") as h:
                largura, altura = tamanho_do_png(h.read(24))
            origem = origem_do_recorte(arquivo.name)
            por_origem[origem] += 1
            total_por_classe[classe.name] += 1
            if (largura, altura) == (32, 32):
                esticados[origem] += 1
            else:
                crus_por_classe[classe.name] += 1
                tamanhos[(largura, altura)] += 1
            dia = datetime.fromtimestamp(arquivo.stat().st_mtime).date().isoformat()
            por_dia[dia] += 1
    total = sum(por_origem.values())
    print(f"recortes: {total}  classes: {len(total_por_classe)}")
    for origem, n in por_origem.most_common():
        print(f"  {origem:18} {n:8} ({100 * n / total:4.1f}%)  em 32x32: {esticados[origem]}")
    print(f"em 32x32: {sum(esticados.values())}  noutro tamanho: {sum(crus_por_classe.values())}"
          f" ({len(tamanhos)} tamanhos distintos)")
    comuns = [c for c, n in total_por_classe.items() if n >= 500]
    sem_crus = sorted(c for c in comuns if crus_por_classe[c] < 200)
    print(f"classes com 500 ou mais: {len(comuns)}; dessas, com menos de 200 crus: {sem_crus}")
    print("dias com mais de 20 mil recortes:", [(d, n) for d, n in sorted(por_dia.items()) if n > 20000])
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="medida", required=True)
    corpus = sub.add_parser("corpus", help="erro silencioso no corpus, por domínio e origem")
    corpus.add_argument("--manifesto", type=Path, default=RAIZ / "benchmarks" / "corpus_v2.json")
    corpus.add_argument("--usar-ensemble", action="store_true",
                        help="as faixas de fallback pelo consenso de Tesseract, EasyOCR e PaddleOCR")
    sub.add_parser("glifo", help="três pesos votando nas páginas rotuladas")
    inventario = sub.add_parser("inventario", help="os recortes da base de treino")
    inventario.add_argument("--pasta", type=Path, default=None)
    args = parser.parse_args(argv)
    if args.medida == "corpus":
        return medir_corpus(args.manifesto, args.usar_ensemble)
    if args.medida == "glifo":
        return medir_glifo()
    from config.paths import pasta_de_treino
    return medir_inventario(args.pasta or pasta_de_treino())


if __name__ == "__main__":
    raise SystemExit(main())
