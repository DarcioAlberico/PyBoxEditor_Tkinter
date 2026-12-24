"""O corpus por construção do Dvoretsky (ME-02a do motor de estrutura: M-09, M-69 e a régua do ganho).

    python scripts/medidas/medir_por_construcao.py conjunto
    python scripts/medidas/medir_por_construcao.py ler --braco producao --paginas fumaca
    python scripts/medidas/medir_por_construcao.py medir --braco producao --paginas fumaca --rotulo fumaca_producao
    python scripts/medidas/medir_por_construcao.py comparar fumaca_producao fumaca_recusado --dominio notation
    python scripts/medidas/medir_por_construcao.py diagramas --fontes --rotulo diagramas_fontes
    python scripts/medidas/medir_por_construcao.py diagramas --posicoes --rotulo diagramas_estratos

**Por que existe.** O corpus real (4 páginas) decide se uma mudança piora, não se melhora. O Dvoretsky
tem a verdade de cada caractere na camada (`core.por_construcao.verdade_da_pagina`); rasterizado e
degradado nos níveis da M-03, lido pelo OCR de produção, vira um corpus com gabarito. Quatro passos:

- **`conjunto`**: sorteia as 150 páginas pela semente pública (as que têm glifo fora do mapa saem,
  contadas, e o sorteio repõe) e divide **por capítulo** em `dev` e `teste` pela ordem do
  HMAC-SHA256 com um sal que mora fora do repositório (`gabarito_trancado_dir()`) e não se imprime.
  O git leva as páginas do `dev`, a contagem e o SHA-256 da lista do `teste`, e as listas derivadas da
  fumaça (15) e da auditoria da L-11 (20).
- **`ler`**: lê cada página de um conjunto, em cada nível, por um **braço** (o peso e a semente da
  degradação), e guarda no depósito (`deposito_de_predicoes()`) as linhas antes das passadas (o
  gancho `observar_linhas` do `livro`) e o texto da página. O que o depósito já tem não se lê de novo;
  a imagem regerada que não tem o SHA do manifesto para a medida.
- **`medir`**: casa as linhas lidas com as da verdade (húngaro por IoU) e conta, por página e nível,
  os erros e os caracteres de prosa e de notação (a medida (a) da M-09, o reconhecimento), as linhas
  sem par e as espúrias, e o τ de Kendall da ordem (b). Grava só números em
  `benchmarks/por_construcao/<rótulo>.json`.
- **`comparar`**: o bootstrap pareado de dois braços (a página como cluster, com os níveis dentro
  dela, B = 10.000), sobre a razão de somas do domínio pedido.

A ME-02a não consulta o `teste`: o `ler` e o `medir` recusam a lista dele.

**`diagramas`** (ME-02b, M-60): `--fontes` diz, pela regra da M-51, se cada fonte de diagrama do
`core/dados/fontes_de_diagrama.json` (rastreada pelo git e com o SHA do mapa) ficou fora do treino do
leitor de diagramas: as 24 casas (12 peças × 2 cores de casa), em 4 lados de casa × os 6 níveis, viram o
resíduo que a base guarda (`diagrama._residuos`), e o pHash de cada uma vai contra as amostras da mesma
peça nas bases de diagrama (`treino_diagrama.bases_de_pecas()`). `--posicoes` sorteia as posições de
cada estrato de peças (`por_construcao.sortear_por_estrato`): os dois baixos dos FEN do Dvoretsky (a
camada), os dois altos do replay das partidas do Kasparov (o EPUB, meios-lances 20 a 60); no git vão as
contagens e o SHA-256 da lista, e a lista vai ao depósito. Desenha e lê só com fonte `fora_do_treino:
true`; sem nenhuma, a L-20 e o τ da M-70 saem "sem fonte".
"""

from __future__ import annotations

import argparse
import glob
import hashlib
import hmac
import json
import random
import re
import secrets
import sys
import tempfile
import time
from pathlib import Path
from typing import Dict, List, Optional

RAIZ = Path(__file__).resolve().parents[2]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from core import por_construcao as pc  # noqa: E402
from core.log import logger  # noqa: E402

log = logger(__name__)

#: O sorteio do conjunto, escrito no registro da ME-02a antes de medir.
SEMENTE_DO_CONJUNTO = 2
N_PAGINAS = 150
MINIMO_DO_TESTE = 50
PRIMEIRA_PAGINA = 17
SEMENTE_DA_FUMACA, N_FUMACA = 69, 15
SEMENTE_DA_AUDITORIA, N_AUDITORIA = 11, 20
#: O número de consultas ao `teste` que a série tem (L-03 1b).
M_CONSULTAS = 6

#: Os braços: o peso (pelo nome do arquivo na raiz do projeto, com o prefixo do SHA conferido) e a
#: semente da degradação. O A/A é a produção com outra semente (L-10 (b)).
BRACOS = {
    "producao": ("custom_model.pth", "model_meta.json", "6b613d07", 2),
    "recusado": ("custom_model_2026-11-09_recusado.pth", "model_meta_2026-11-09_recusado.json",
                 "1a530057", 2),
    "aa": ("custom_model.pth", "model_meta.json", "6b613d07", 7),
}

PASTA_DE_SAIDA = RAIZ / "benchmarks" / "por_construcao"
CONJUNTO = PASTA_DE_SAIDA / "conjunto.json"
MANIFESTO = PASTA_DE_SAIDA / "manifesto.json"

_RE_CAPITULO = re.compile(r"^Chapter (\d+)\b")


def pdf_do_dvoretsky(caminho: Optional[str] = None) -> Path:
    if caminho:
        return Path(caminho)
    achados = sorted(glob.glob(str(RAIZ / "PDF" / "Dvoretsky*" / "*.pdf")))
    if not achados:
        raise SystemExit("o PDF do Dvoretsky não está em PDF/Dvoretsky*/ (use --pdf)")
    return Path(achados[0])


def sha256_do_arquivo(caminho: Path) -> str:
    h = hashlib.sha256()
    with open(caminho, "rb") as f:
        for bloco in iter(lambda: f.read(1 << 20), b""):
            h.update(bloco)
    return h.hexdigest()


def inicios_dos_capitulos(doc) -> List[int]:
    """A página (a partir de 1) do título "Chapter N" de cada capítulo, fora do sumário."""
    achado: Dict[int, int] = {}
    for i in range(doc.page_count):
        for linha in doc[i].get_text().splitlines():
            m = _RE_CAPITULO.match(linha.strip())
            if m and i + 1 >= PRIMEIRA_PAGINA:
                achado.setdefault(int(m.group(1)), i + 1)
    return [achado[k] for k in sorted(achado)]


def capitulo_de(pagina: int, inicios: List[int]) -> int:
    capitulo = 0
    for k, inicio in enumerate(inicios, start=1):
        if pagina >= inicio:
            capitulo = k
    return capitulo


def sal_do_teste() -> bytes:
    """O sal da divisão `dev`/`teste`: gerado uma vez, fora do repositório, nunca impresso."""
    from config.paths import gabarito_trancado_dir

    arquivo = gabarito_trancado_dir() / "por_construcao.sal"
    if not arquivo.is_file():
        arquivo.parent.mkdir(parents=True, exist_ok=True)
        arquivo.write_text(secrets.token_hex(32), encoding="utf-8")
    return arquivo.read_text(encoding="utf-8").strip().encode("ascii")


def sortear_conjunto(pdf: Path) -> dict:
    import fitz

    doc = fitz.open(pdf)
    inicios = inicios_dos_capitulos(doc)
    candidatas = list(range(PRIMEIRA_PAGINA, doc.page_count + 1))
    random.Random(SEMENTE_DO_CONJUNTO).shuffle(candidatas)
    escolhidas, fora, sem_texto = [], {}, 0
    for pagina in candidatas:
        if len(escolhidas) == N_PAGINAS:
            break
        verdade = pc.verdade_da_pagina(doc[pagina - 1])
        if verdade.fora:
            fora[pagina] = verdade.fora
            continue
        if not verdade.linhas:
            sem_texto += 1
            continue
        escolhidas.append(pagina)
    por_capitulo: Dict[int, List[int]] = {}
    for pagina in escolhidas:
        por_capitulo.setdefault(capitulo_de(pagina, inicios), []).append(pagina)
    sal = sal_do_teste()
    ordem = sorted(por_capitulo, key=lambda c: hmac.new(sal, str(c).encode("ascii"), hashlib.sha256).hexdigest())
    teste: List[int] = []
    capitulos_do_teste = 0
    for capitulo in ordem:
        if len(teste) >= MINIMO_DO_TESTE:
            break
        teste += por_capitulo[capitulo]
        capitulos_do_teste += 1
    dev = sorted(p for p in escolhidas if p not in set(teste))
    lista_do_teste = json.dumps(sorted(teste)).encode("ascii")
    return {
        "esquema": "pyboxeditor.por-construcao/v1",
        "livro": pdf.name, "livro_sha256": sha256_do_arquivo(pdf), "paginas_do_livro": doc.page_count,
        "inicios_dos_capitulos": inicios,
        "semente": SEMENTE_DO_CONJUNTO, "n": N_PAGINAS, "primeira_pagina": PRIMEIRA_PAGINA,
        "fora_do_mapa": {str(k): v for k, v in sorted(fora.items())}, "sem_texto_na_camada": sem_texto,
        "dev": dev, "capitulos_do_dev": sorted({capitulo_de(p, inicios) for p in dev}),
        "teste": {"paginas": len(teste), "capitulos": capitulos_do_teste,
                  "sha256": hashlib.sha256(lista_do_teste).hexdigest()},
        "consultas_ao_teste": 0, "m": M_CONSULTAS,
        "fumaca": sorted(random.Random(SEMENTE_DA_FUMACA).sample(dev, N_FUMACA)),
        "auditoria": sorted(random.Random(SEMENTE_DA_AUDITORIA).sample(dev, N_AUDITORIA)),
        "niveis": list(pc.NIVEIS),
    }


def carregar_conjunto() -> dict:
    if not CONJUNTO.is_file():
        raise SystemExit(f"sem {CONJUNTO.relative_to(RAIZ)}: rode `conjunto` primeiro")
    with open(CONJUNTO, encoding="utf-8") as f:
        return json.load(f)


def paginas_pedidas(conjunto: dict, nome: str) -> List[int]:
    if nome == "teste":
        raise SystemExit("a ME-02a não consulta o teste (L-03 1b)")
    if nome in ("dev", "fumaca", "auditoria"):
        return list(conjunto[nome])
    return [int(x) for x in nome.split(",")]


def gravar_json(caminho: Path, dado: dict) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    with open(caminho, "w", encoding="utf-8", newline="\n") as f:
        json.dump(dado, f, ensure_ascii=False, indent=1, sort_keys=True)
        f.write("\n")


# ----------------------------------------------------------------------
# A leitura dos braços
# ----------------------------------------------------------------------

class Leitor:
    """O leitor de produção de um braço, montado só quando o depósito não tem a predição."""

    def __init__(self, braco: str):
        from core.services.learning_service import LearningService
        from core.services.ocr_service import OCRService

        peso, meta, prefixo, self.semente = BRACOS[braco]
        self.peso, self.meta = RAIZ / peso, RAIZ / meta
        if not sha256_do_arquivo(self.peso).startswith(prefixo):
            raise SystemExit(f"o peso {peso} não é o {prefixo}… que o braço {braco} pede")
        self.service = LearningService(model_path=str(self.peso), meta_path=str(self.meta))
        self.ocr = OCRService()
        self._leitores = None

    def versoes(self) -> dict:
        from core.rodada import _versoes

        return _versoes(self.service, self.ocr, "en")

    def ler(self, img, dpi: int = pc.DPI) -> dict:
        """A página de imagem lida como a produção a lê; o `dpi` é o da imagem, e as caixas saem a `pc.DPI`."""
        from core import livro
        from core.rodada import _leitores_da_regua, _opcoes_da_regua

        if self._leitores is None:
            if not self.service.load_predictor():
                raise SystemExit(self.service.motivo_do_modelo())
            self.opcoes = _opcoes_da_regua("en", self.service)
            self._leitores = _leitores_da_regua(self.service, self.ocr, self.opcoes)
        classificar, ler_pagina, ler_faixa = self._leitores
        observadas: list = []
        inicio = time.time()
        with tempfile.TemporaryDirectory() as pasta:
            caminho = Path(pasta) / "pagina.pdf"
            doc = pc.pagina_de_imagem(img, dpi)
            doc.save(str(caminho))
            doc.close()
            [lida] = livro.extrair(str(caminho), classificar, ler_pagina=ler_pagina, ler_faixa=ler_faixa,
                                   observar_linhas=observadas.extend, **self.opcoes.kwargs())
        return {"linhas": [[ln.texto, [int(v) for v in caixa], ln.dominio, int(ln.coluna)]
                           for ln, caixa in observadas],
                "texto": str(lida.texto), "falha": str(getattr(lida, "falha", "") or ""),
                "motor_indisponivel": str(getattr(lida, "motor_indisponivel", "") or ""),
                "segundos": round(time.time() - inicio, 2)}


def carregar_manifesto() -> dict:
    instaladas = pc.conferir_versoes()
    atual = {"plataforma": sys.platform, "versoes": instaladas, "imagens": {}}
    if MANIFESTO.is_file():
        with open(MANIFESTO, encoding="utf-8") as f:
            gravado = json.load(f)
        if gravado.get("plataforma") == sys.platform and gravado.get("versoes") == instaladas:
            return gravado
        log.warning("o manifesto das imagens é de outra plataforma ou versões; não se confere aqui")
    return atual


def ler_braco(braco: str, paginas: List[int], niveis: List[str], pdf: Path) -> dict:
    import fitz

    pc.conferir_versoes()
    leitor = Leitor(braco)
    versoes = leitor.versoes()
    hash_da_leitura = pc.hash_dos_arquivos_da_leitura(RAIZ) + "|" + str(pc.impressao_da_base_de_treino())
    deposito = pc.Deposito()
    manifesto = carregar_manifesto()
    doc = fitz.open(pdf)
    inicio = time.time()
    lidas_agora = 0
    for pagina in paginas:
        page = doc[pagina - 1]
        limpa = pc.pagina_limpa(page)
        mascara = pc.mascara_da_trama(page, limpa.shape)
        for nivel in niveis:
            img, _afim = pc.degradar(limpa, nivel, leitor.semente, pagina, mascara_da_trama=mascara)
            rotulo = f"{pagina}|{nivel}|{leitor.semente}"
            sha = pc.conferir_sha(manifesto["imagens"].get(rotulo), img, rotulo)
            manifesto["imagens"][rotulo] = sha
            chave = pc.chave_do_deposito(sha, versoes, hash_da_leitura)
            antes = deposito.lidas
            deposito.ler(chave, lambda: leitor.ler(img))
            if deposito.lidas > antes:
                lidas_agora += 1
                print(f"{braco} p{pagina} {nivel}: lida ({time.time() - inicio:.0f} s)", flush=True)
    gravar_json(MANIFESTO, manifesto)
    return {"braco": braco, "paginas": len(paginas), "niveis": niveis, "lidas": deposito.lidas,
            "reaproveitadas": deposito.reaproveitadas, "segundos": round(time.time() - inicio, 1)}


# ----------------------------------------------------------------------
# A medida
# ----------------------------------------------------------------------

def medir_pagina(verdade: "pc.VerdadeDaPagina", predicao: dict) -> dict:
    """As três medidas da M-09 numa página: (a) o reconhecimento nas linhas casadas, (b) o τ da ordem
    e (c) o fim a fim, a página lida contra a verdade passada pelas mesmas passadas; e os pares de
    confusão das linhas casadas (a L-09 e o pareto), contados."""
    from collections import Counter

    from core import ocr_ab

    lidas = predicao["linhas"]
    r = pc.casar([ln.caixa for ln in verdade.linhas], [c for _t, c, _d, _k in lidas])
    contas = {d: {"erros": 0, "caracteres": 0} for d in ("prose", "notation", "total")}
    pares: Counter = Counter()
    causas: Counter = Counter()
    for par in r.pares:
        ref = verdade.linhas[par.verdade].texto
        pred = " ".join(lidas[j][0] for j in par.lidas)
        m = ocr_ab.medir_por_dominio(ref, pred)
        for d in contas:
            contas[d]["erros"] += m[d]["erros_de_caractere"]
            contas[d]["caracteres"] += m[d]["caracteres"]
        for a, b in pc.pares_de_confusao(ref, pred):
            # O par vai ao JSON versionado: trecho longo (uma palavra que faltou) não é par, e texto
            # de livro não entra no git; a causa se conta antes do corte.
            pares[f"{_curto(a)}→{_curto(b)}"] += 1
            causas[pc.causa_do_par(a, b)] += 1
    fim = ocr_ab.medir_por_dominio(pc.texto_pelas_passadas(verdade), predicao["texto"])
    ordem = [p.verdade for p in sorted(r.pares, key=lambda p: min(p.lidas))]
    return {**{d: contas[d] for d in contas},
            "fim_a_fim": {d: {"erros": fim[d]["erros_de_caractere"], "caracteres": fim[d]["caracteres"]}
                          for d in ("prose", "notation", "total")},
            "confusoes": dict(pares), "causas": dict(causas),
            "linhas_da_verdade": len(verdade.linhas), "lidas": len(lidas), "pares": len(r.pares),
            "sem_linha": len(r.sem_linha),
            "caracteres_sem_linha": sum(len(verdade.linhas[i].texto) for i in r.sem_linha),
            "linha_espuria": len(r.linha_espuria), "tau": round(pc.tau_de_kendall(ordem), 4),
            "segundos": predicao.get("segundos"), "falha": bool(predicao.get("falha")),
            "motor_indisponivel": bool(predicao.get("motor_indisponivel"))}


def medir_braco(braco: str, paginas: List[int], niveis: List[str], pdf: Path) -> dict:
    import fitz

    leitor = Leitor(braco)
    versoes = leitor.versoes()
    hash_da_leitura = pc.hash_dos_arquivos_da_leitura(RAIZ) + "|" + str(pc.impressao_da_base_de_treino())
    deposito = pc.Deposito()
    manifesto = carregar_manifesto()
    doc = fitz.open(pdf)
    por_pagina = []
    for pagina in paginas:
        page = doc[pagina - 1]
        verdade = pc.verdade_da_pagina(page)
        forma = pc.pagina_limpa(page).shape  # a mesma forma que a degradação viu
        for nivel in niveis:
            rotulo = f"{pagina}|{nivel}|{leitor.semente}"
            sha = manifesto["imagens"].get(rotulo)
            if sha is None:
                raise SystemExit(f"sem a imagem {rotulo} no manifesto: rode `ler` antes")
            predicao = deposito.obter(pc.chave_do_deposito(sha, versoes, hash_da_leitura))
            if predicao is None:
                raise SystemExit(f"o depósito não tem a leitura de {rotulo} neste código: rode `ler`")
            levada = verdade.levada(pc.afim_do_nivel(nivel, leitor.semente, pagina, forma))
            por_pagina.append({"pagina": pagina, "nivel": nivel, **medir_pagina(levada, predicao)})
    resumo = totais(por_pagina)
    # Por página, só os números: os pares e as causas já estão somados por nível.
    for p in por_pagina:
        del p["confusoes"], p["causas"]
    return {"braco": braco, "peso": BRACOS[braco][2], "semente": leitor.semente, "niveis": niveis,
            "paginas": paginas, "versoes": pc.versoes_da_chave(versoes), "por_pagina": por_pagina,
            "totais": resumo}


def _curto(trecho: str) -> str:
    return trecho if len(trecho) <= 3 else trecho[:2] + "…"


def pareto(causas: Dict[str, int]) -> List[list]:
    """`[causa, n, fração acumulada]`, da causa mais frequente à menos."""
    total = sum(causas.values()) or 1
    saida, acumulado = [], 0
    for causa, n in sorted(causas.items(), key=lambda kv: (-kv[1], kv[0])):
        acumulado += n
        saida.append([causa, n, round(acumulado / total, 4)])
    return saida


def totais(por_pagina: List[dict], niveis: Optional[List[str]] = None) -> dict:
    saida = {}
    for nivel in (niveis or sorted({p["nivel"] for p in por_pagina})) + ["todos"]:
        linhas = [p for p in por_pagina if nivel == "todos" or p["nivel"] == nivel]
        conta = {}
        for d in ("prose", "notation", "total"):
            e = sum(p[d]["erros"] for p in linhas)
            c = sum(p[d]["caracteres"] for p in linhas)
            conta[d] = {"erros": e, "caracteres": c, "cer": round(e / c, 6) if c else None}
            e = sum(p["fim_a_fim"][d]["erros"] for p in linhas)
            c = sum(p["fim_a_fim"][d]["caracteres"] for p in linhas)
            conta.setdefault("fim_a_fim", {})[d] = {"erros": e, "caracteres": c,
                                                    "cer": round(e / c, 6) if c else None}
        pares: Dict[str, int] = {}
        for p in linhas:
            for par, n in p["confusoes"].items():
                pares[par] = pares.get(par, 0) + n
        conta["pares_mais_frequentes"] = sorted(pares.items(), key=lambda kv: (-kv[1], kv[0]))[:20]
        causas: Dict[str, int] = {}
        for p in linhas:
            for causa, n in p["causas"].items():
                causas[causa] = causas.get(causa, 0) + n
        conta["pareto"] = pareto(causas)
        conta["sem_linha"] = sum(p["sem_linha"] for p in linhas)
        conta["linha_espuria"] = sum(p["linha_espuria"] for p in linhas)
        conta["tau_medio"] = round(sum(p["tau"] for p in linhas) / len(linhas), 4) if linhas else None
        segundos = [p["segundos"] for p in linhas if p.get("segundos") is not None]
        conta["segundos"] = round(sum(segundos), 1)
        saida[nivel] = conta
    return saida


# ----------------------------------------------------------------------
# A comparação (L-03, L-10)
# ----------------------------------------------------------------------

def bootstrap_pareado(a: dict, b: dict, dominio: str, *, reamostras: int = 10_000,
                      semente: int = 10) -> dict:
    """Δ = CER(b) − CER(a) no domínio, com o intervalo de 95% do bootstrap pareado: as páginas são
    reamostradas como cluster, com os níveis dentro de cada uma (L-03 3)."""
    import numpy as np

    chave = lambda p: (p["pagina"], p["nivel"])  # noqa: E731
    pb = {chave(p): p for p in b["por_pagina"]}
    paginas = sorted({p["pagina"] for p in a["por_pagina"]})
    por_pagina = {pg: np.zeros(4) for pg in paginas}
    for p in a["por_pagina"]:
        q = pb.get(chave(p))
        if q is None:
            raise SystemExit(f"o braço {b['braco']} não tem {chave(p)}")
        por_pagina[p["pagina"]] += [p[dominio]["erros"], p[dominio]["caracteres"],
                                    q[dominio]["erros"], q[dominio]["caracteres"]]
    matriz = np.array([por_pagina[pg] for pg in paginas])

    def delta(m):
        s = m.sum(axis=0)
        return s[2] / s[3] - s[0] / s[1]

    rng = np.random.Generator(np.random.PCG64(semente))
    indices = rng.integers(0, len(paginas), size=(reamostras, len(paginas)))
    somas = matriz[indices].sum(axis=1)
    deltas = somas[:, 2] / somas[:, 3] - somas[:, 0] / somas[:, 1]
    s = matriz.sum(axis=0)
    return {"dominio": dominio, "a": a["braco"], "b": b["braco"], "paginas": len(paginas),
            "cer_a": round(s[0] / s[1], 6), "cer_b": round(s[2] / s[3], 6),
            "delta": round(float(delta(matriz)), 6),
            "intervalo_95": [round(float(np.percentile(deltas, 2.5)), 6),
                             round(float(np.percentile(deltas, 97.5)), 6)],
            "reducao_relativa": round(float(1 - (s[2] / s[3]) / (s[0] / s[1])), 4) if s[0] else None,
            "reamostras": reamostras, "semente": semente}


# ----------------------------------------------------------------------
# O real, para a L-09 e o pareto
# ----------------------------------------------------------------------

def medir_real(rodada: Path) -> dict:
    """O CER do corpus real por domínio (o da rodada) e os pares de confusão das páginas, das predições
    gravadas pela rodada (`--gravar-predicoes`) contra as referências do manifesto."""
    from collections import Counter

    from config.paths import manifesto_do_corpus
    from core.rodada import paginas_do_manifesto

    dados = json.loads(rodada.read_text(encoding="utf-8"))
    predicoes = {}
    with open(rodada.with_suffix(".predicoes.jsonl"), encoding="utf-8") as f:
        for linha in f:
            item = json.loads(linha)
            predicoes[item["id"]] = item["texto"]
    pares: Counter = Counter()
    causas: Counter = Counter()
    for pagina in paginas_do_manifesto(manifesto_do_corpus()):
        if pagina["id"] not in predicoes:
            continue
        referencia = Path(pagina["referencia"]).read_text(encoding="utf-8")
        for a, b in pc.pares_de_confusao(referencia, predicoes[pagina["id"]]):
            pares[f"{_curto(a)}→{_curto(b)}"] += 1
            causas[pc.causa_do_par(a, b)] += 1
    return {"rodada": rodada.stem, "predicoes": dados.get("predicoes"),
            "cer": {d: dados["totais"][d]["cer"] for d in ("prose", "notation", "total")},
            "pares_mais_frequentes": sorted(pares.items(), key=lambda kv: (-kv[1], kv[0]))[:20],
            "pareto": pareto(dict(causas))}


def conferir_l09(real: dict, medida: dict) -> dict:
    """A conferência da L-09 nas 4 do corpus: o CER do nível mais leve ≤ o real ≤ o do mais pesado (prosa e
    notação), e os 10 pares mais frequentes do real entre os 20 do nível de CER total mais próximo."""
    niveis = [n for n in medida["niveis"] if medida["totais"][n]["total"]["cer"] is not None]
    cer = {n: medida["totais"][n]["total"]["cer"] for n in niveis}
    leve, pesado = min(niveis, key=cer.get), max(niveis, key=cer.get)
    saida = {"mais_leve": leve, "mais_pesado": pesado}
    for d in ("prose", "notation"):
        a, r, b = medida["totais"][leve][d]["cer"], real["cer"][d], medida["totais"][pesado][d]["cer"]
        saida[d] = {"leve": a, "real": r, "pesado": b, "dentro": a <= r <= b}
    casa = min(niveis, key=lambda n: abs(cer[n] - real["cer"]["total"]))
    do_nivel = {par for par, _n in medida["totais"][casa]["pares_mais_frequentes"][:20]}
    do_real = [par for par, _n in real["pares_mais_frequentes"][:10]]
    saida["pares"] = {"nivel": casa, "do_real": do_real, "no_nivel": [p for p in do_real if p in do_nivel],
                      "todos": all(p in do_nivel for p in do_real)}
    saida["passa"] = saida["prose"]["dentro"] and saida["notation"]["dentro"] and saida["pares"]["todos"]
    return saida


LADOS_DE_CASA = (32, 40, 48, 56)


def indice_das_bases_de_diagrama() -> dict:
    """O pHash de cada amostra das bases de diagrama, pelo símbolo da peça (`K`… branca, `k`… preta)."""
    import cv2
    import numpy as np

    from core.treino_diagrama import bases_de_pecas

    saida: Dict[str, list] = {}
    for base in bases_de_pecas():
        for cor in ("branca", "preta"):
            pasta = Path(base) / cor
            if not pasta.is_dir():
                continue
            for sub in sorted(p for p in pasta.iterdir() if p.is_dir()):
                simbolo = sub.name.upper() if cor == "branca" else sub.name.lower()
                for arq in sorted(sub.glob("*.png")):
                    img = cv2.imdecode(np.fromfile(str(arq), dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
                    if img is not None and img.size:
                        saida.setdefault(simbolo, []).append(pc.phash(cv2.resize(img, (32, 32))))
    return {s: np.array(v, dtype=np.uint64) for s, v in saida.items()}


def fen_que_cobre(cor: str) -> str:
    """As 12 peças, uma em cada casa da `cor`, nas filas 2 a 7 (o peão não vai à ponta).

    O `_fen_de_cobertura` do `medir_fonte_diagrama` arruma a posição para o árbitro da `ler` e deixa
    os peões de fora; aqui o resíduo sai direto do `_residuos`, sem árbitro, e a posição só precisa
    cobrir as 24 casas."""
    from core import render_diagrama as rd

    grade = [[None] * 8 for _ in range(8)]
    alvos = [(i, j) for i in range(1, 7) for j in range(8) if rd.cor_da_casa(i, j) == cor]
    for peca, (i, j) in zip("KkQqRrBbNnPp", alvos[::2]):
        grade[i][j] = peca
    filas = []
    for linha in grade:
        fila, vazias = "", 0
        for casa in linha:
            if casa is None:
                vazias += 1
                continue
            fila += (str(vazias) if vazias else "") + casa
            vazias = 0
        filas.append(fila + (str(vazias) if vazias else ""))
    return "/".join(filas) + " w - - 0 1"


def variantes_das_casas(nome: str) -> Dict[tuple, list]:
    """{(peça, cor da casa): [pHash]} — as 24 casas da fonte, em 4 lados × 6 níveis, como resíduo."""
    import io

    import cv2
    import numpy as np
    from PIL import Image

    from core import diagrama as diag
    from core import render_diagrama as rd

    saida: Dict[tuple, list] = {}
    for cor in ("clara", "escura"):
        fen = fen_que_cobre(cor)
        grade = rd._casas_do_fen(fen)
        for lado in LADOS_DE_CASA:
            png, _l, _a = rd.desenhar(fen, fonte=nome, lado_px=8 * lado, moldura=False, coordenadas=False)
            limpa = np.array(Image.open(io.BytesIO(png)).convert("L"))
            for nivel in pc.NIVEIS:
                img, _afim = pc.degradar(limpa, nivel, SEMENTE_DO_CONJUNTO, f"{nome}|{cor}|{lado}")
                residuo = diag._residuos(diag._casas_do_recorte(img))
                for (linha, coluna), quadro in residuo.items():
                    peca = grade[linha][coluna]
                    if peca is None:
                        continue
                    amostra = np.clip(quadro + 128.0, 0, 255).astype(np.uint8)
                    saida.setdefault((peca, rd.cor_da_casa(linha, coluna)), []).append(
                        pc.phash(cv2.resize(amostra, (32, 32))))
    return saida


def fontes_de_diagrama_fora_do_treino() -> dict:
    """A M-60 pela regra da M-51: cada fonte do mapa, casa a casa, e o veredito `fora_do_treino`."""
    import subprocess

    rastreadas = set(subprocess.run(["git", "ls-files", "fonts"], cwd=RAIZ, capture_output=True, text=True,
                                    encoding="utf-8").stdout.split())
    mapa = json.loads((RAIZ / "core" / "dados" / "fontes_de_diagrama.json").read_text(encoding="utf-8"))
    base = indice_das_bases_de_diagrama()
    saida = {"base": {s: int(len(v)) for s, v in sorted(base.items())}, "fontes": {}}
    for nome, dado in mapa["fontes"].items():
        arquivo = RAIZ / dado["arquivo"]
        linha = {"arquivo": dado["arquivo"], "rastreada": dado["arquivo"] in rastreadas,
                 "sha_confere": arquivo.is_file() and sha256_do_arquivo(arquivo) == dado["sha256"]}
        if not (linha["rastreada"] and linha["sha_confere"]):
            linha["fora_do_treino"] = "desconhecida"
            saida["fontes"][nome] = linha
            continue
        casas = {}
        for (peca, cor), hashes in sorted(variantes_das_casas(nome).items()):
            f = pc.fracao_com_gemeo(hashes, base.get(peca))
            casas[f"{peca}|{cor}"] = {"variantes": len(hashes), "f": round(f, 4), "classe": pc.classe_da_fonte(f)}
        classes = {c["classe"] for c in casas.values()}
        linha["casas"] = casas
        linha["fora_do_treino"] = (True if classes == {pc.NAO_VISTA} and len(casas) == 24
                                   else False if pc.VISTA in classes else "desconhecida")
        saida["fontes"][nome] = linha
    return saida


MEIOS_LANCES_DO_KASPAROV = (20, 60)


def fens_do_dvoretsky(pdf: Path) -> List[str]:
    """Os FEN dos diagramas do Dvoretsky pela camada (o `pdf_nativo`)."""
    from core import pdf_nativo
    from scripts.medidas import medir_estrutura as me

    paginas = pdf_nativo.extrair(str(pdf), diagramas="recorte").paginas
    return [b.fen for b in me.blocos_das_paginas(paginas) if b.tipo == "figura" and b.fen]


def kasparov_epub() -> Path:
    return RAIZ / "Kasparov - The Dynamic Benko Gambit (2012).epub"


def fens_do_kasparov(epub: Path, meios_lances=MEIOS_LANCES_DO_KASPAROV) -> List[str]:
    """As posições das partidas do Kasparov pelo replay estrito, entre os meios-lances pedidos da partida.

    O meio-lance é o do número do lance (`board.ply()`): o replay numera a linha que nasce de um
    diagrama pelo primeiro número de lance que casa com ela. Contar só a linha que nasce da posição
    inicial dá 133 posições — o livro recomeça as linhas nos 532 diagramas, e da posição inicial o
    replay quase nunca passa do meio-lance 30."""
    from core.editor import epub as leitor
    from core.editor import modelo
    from scripts.medidas import medir_estrutura as me
    from scripts.medidas.medir_tokens import tokens_do_nucleo

    livro, _relatorio = leitor.ler(str(epub))
    blocos = []
    for capitulo in livro.capitulos:
        blocos.append(me.Bloco(0, "titulo", texto=capitulo.titulo))
        for bloco in capitulo.blocos:
            if isinstance(bloco, modelo.Diagrama):
                blocos.append(me.Bloco(0, "figura", fen=bloco.fen))
            elif isinstance(bloco, modelo.Titulo):
                blocos.append(me.Bloco(0, "titulo", texto=modelo.texto_de(bloco)))
            elif isinstance(bloco, modelo.Paragrafo):
                blocos.append(me.Bloco(0, "texto", texto=modelo.texto_de(bloco)))
    de, ate = meios_lances
    saida: List[str] = []

    def ao_jogar(board) -> None:
        if de <= board.ply() <= ate:
            saida.append(board.fen())

    me.replay_estrito(blocos, tokenizador=tokens_do_nucleo, ao_jogar=ao_jogar)
    return saida


def posicoes_por_estrato(pdf: Path, epub: Path) -> dict:
    """A M-60 sem desenho: as posições de cada estrato, a cota de cada cela e as fontes que desenhariam."""
    from config.paths import deposito_de_predicoes

    baixos = pc.sortear_por_estrato(fens_do_dvoretsky(pdf), ["ate_8", "9_a_16"])
    altos = pc.sortear_por_estrato(fens_do_kasparov(epub), ["17_a_24", "25_a_32"]) if epub.is_file() else {}
    estratos = {**baixos, **altos}
    deposito = deposito_de_predicoes() / "diagramas_por_construcao"
    deposito.mkdir(parents=True, exist_ok=True)
    saida = {"origem": {"dvoretsky_sha256": sha256_do_arquivo(pdf),
                        "kasparov_sha256": sha256_do_arquivo(epub) if epub.is_file() else None,
                        "meios_lances_do_kasparov": list(MEIOS_LANCES_DO_KASPAROV)},
             "cota_por_cela": pc.COTA_POR_CELA, "teto": pc.TETO_DE_POSICOES, "estratos": {}}
    for nome, _minimo, _maximo in pc.ESTRATOS_DE_PECAS:
        if nome not in estratos:
            saida["estratos"][nome] = {"sem_fonte_de_posicoes": True}
            continue
        e = estratos[nome]
        lista = "\n".join(e["fens"]) + "\n"
        sha = hashlib.sha256(lista.encode("utf-8")).hexdigest()
        (deposito / f"{nome}_{sha[:16]}.txt").write_text(lista, encoding="utf-8", newline="\n")
        faltam = {c: n for c, n in e["celas"].items() if n < pc.COTA_POR_CELA}
        saida["estratos"][nome] = {"candidatas": e["candidatas"], "posicoes": len(e["fens"]),
                                   "cota_cumprida": e["cota_cumprida"], "celas_abaixo_da_cota": faltam,
                                   "celas": e["celas"], "fens_sha256": sha}
    fontes = pc.fontes_fora_do_treino()
    saida["fontes_fora_do_treino"] = fontes
    if not fontes:
        saida["l20"] = saida["tau"] = "sem fonte"
    return saida


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="comando", required=True)
    sub.add_parser("conjunto").add_argument("--pdf")
    for nome in ("ler", "medir"):
        p = sub.add_parser(nome)
        p.add_argument("--braco", choices=sorted(BRACOS), required=True)
        p.add_argument("--paginas", default="fumaca")
        p.add_argument("--niveis", default=",".join(pc.NIVEIS))
        p.add_argument("--pdf")
        if nome == "medir":
            p.add_argument("--rotulo", required=True)
    p = sub.add_parser("real")
    p.add_argument("rodada", type=Path, help="o JSON da rodada do corpus gravada com --gravar-predicoes")
    p.add_argument("--medida", help="o rótulo de uma medida do dev, para a conferência da L-09")
    p = sub.add_parser("comparar")
    p.add_argument("a")
    p.add_argument("b")
    p.add_argument("--dominio", default="notation", choices=("prose", "notation", "total"))
    p = sub.add_parser("diagramas")
    qual = p.add_mutually_exclusive_group(required=True)
    qual.add_argument("--fontes", action="store_true", help="as fontes de diagrama fora do treino (M-60 pela M-51)")
    qual.add_argument("--posicoes", action="store_true", help="as posições de cada estrato de peças (M-60)")
    p.add_argument("--pdf")
    p.add_argument("--epub", type=Path, default=None, help="o EPUB do Kasparov (os estratos altos)")
    p.add_argument("--rotulo", required=True)
    args = ap.parse_args(argv)

    if args.comando == "diagramas":
        inicio = time.time()
        if args.fontes:
            saida = fontes_de_diagrama_fora_do_treino()
            resumo = {n: f["fora_do_treino"] for n, f in saida["fontes"].items()}
        else:
            saida = posicoes_por_estrato(pdf_do_dvoretsky(args.pdf), args.epub or kasparov_epub())
            resumo = {n: (e.get("posicoes"), e.get("cota_cumprida")) for n, e in saida["estratos"].items()}
        saida["segundos"] = round(time.time() - inicio, 1)
        gravar_json(PASTA_DE_SAIDA / f"{args.rotulo}.json", saida)
        print(json.dumps(resumo, ensure_ascii=False))
        return 0

    if args.comando == "conjunto":
        if CONJUNTO.is_file():
            raise SystemExit(f"{CONJUNTO.relative_to(RAIZ)} já existe: o conjunto é fixado uma vez")
        conjunto = sortear_conjunto(pdf_do_dvoretsky(args.pdf))
        gravar_json(CONJUNTO, conjunto)
        print(f"dev {len(conjunto['dev'])} páginas ({len(conjunto['capitulos_do_dev'])} capítulos); teste "
              f"{conjunto['teste']['paginas']} páginas ({conjunto['teste']['capitulos']} capítulos); fora do mapa "
              f"{len(conjunto['fora_do_mapa'])}; sem texto {conjunto['sem_texto_na_camada']}")
        return 0
    if args.comando in ("ler", "medir"):
        conjunto = carregar_conjunto()
        paginas = paginas_pedidas(conjunto, args.paginas)
        niveis = [n for n in args.niveis.split(",") if n]
        pdf = pdf_do_dvoretsky(args.pdf)
        if sha256_do_arquivo(pdf) != conjunto["livro_sha256"]:
            raise SystemExit("o PDF não é o do conjunto (SHA-256 diferente)")
        if args.comando == "ler":
            print(json.dumps(ler_braco(args.braco, paginas, niveis, pdf), ensure_ascii=False))
        else:
            medida = medir_braco(args.braco, paginas, niveis, pdf)
            gravar_json(PASTA_DE_SAIDA / f"{args.rotulo}.json", medida)
            print(json.dumps(medida["totais"]["todos"], ensure_ascii=False))
        return 0
    if args.comando == "real":
        real = medir_real(args.rodada)
        if args.medida:
            medida = json.loads((PASTA_DE_SAIDA / f"{args.medida}.json").read_text(encoding="utf-8"))
            real["l09"] = conferir_l09(real, medida)
        gravar_json(PASTA_DE_SAIDA / "real.json", real)
        print(json.dumps(real, ensure_ascii=False))
        return 0
    a = json.loads((PASTA_DE_SAIDA / f"{args.a}.json").read_text(encoding="utf-8"))
    b = json.loads((PASTA_DE_SAIDA / f"{args.b}.json").read_text(encoding="utf-8"))
    print(json.dumps(bootstrap_pareado(a, b, args.dominio), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
