"""A leitura de produção do `dev` do real ampliado, e o que a régua pode decidir com ela (ME-02c, passo 5).

    python scripts/medidas/real_ampliado.py --rodada dev
    python scripts/medidas/real_ampliado.py --rodada dev --braco recusado

**Por que existe.** As páginas transcritas só viram régua depois de duas contas, escritas antes de ler
nada: se a transcrição erra pouco perto do que o programa erra, família por família (L-22), e se as
páginas têm erro bastante para um ganho aparecer (L-23 (b)). As duas pedem a leitura do braço de
produção no `dev`, e é o que este módulo faz:

- **o manifesto derivado** (`manifesto_derivado`): as páginas em uso no esquema `ocr-corpus/v1`, numa
  pasta temporária de `pasta_do_real_ampliado()`, com a referência conferida pelo SHA do manifesto e o
  PDF achado pelo SHA da obra; o PDF que não confere conta como ausente;
- **a leitura** (`ler`): a da régua do corpus (`core.rodada.medir_paginas`), a 300 dpi, sem camada e com o
  dicionário do idioma do livro, como a janela;
- **a conta** (`medir_pagina`): os dois lados na normalização da L-22 (`real_ampliado.normalizar`), por
  família de caractere, por domínio do corpus (prosa e notação), em NAG e em lances inexatos;
- **a regra por família** (`regra_por_familia`), **o tamanho** (`tamanho`) e o **pareto por causa**.

O texto lido fica em `pasta_do_real_ampliado()/leituras/`, fora do git; em `benchmarks/real_ampliado/`, só
números e pares de confusão curtos (`dev_<braço>.json`). O livro parcialmente visto só descreve: entra no
resultado à parte e em conta nenhuma.
"""

from __future__ import annotations

import itertools
import json
import math
import tempfile
from collections import Counter
from pathlib import Path
from typing import Dict, List, Optional, Sequence

from config.paths import pasta_do_real_ampliado, pasta_dos_livros
from scripts.medidas import real_ampliado as ra
from scripts.medidas import sorteio_do_real as so

#: Por família, os caracteres e as discordâncias da transcrição na segunda validação da L-22 (o registro da
#: ME-02c, 2026-12-23): é deles o limite superior que a regra por família compara com o erro da produção.
VALIDACAO_DA_L22: Dict[str, tuple] = {
    "letra": (16640, 4), "algarismo": (3765, 1), "figurina": (1034, 0), "sinal": (321, 3),
    "pontuação": (2344, 3), "caixa": (16647, 0), "espaço": (2865, 2)}
#: A transcrição pode errar no máximo esta fração do que a produção erra na família.
FRACAO_DA_REGUA = 0.1
#: Os erros do braço de produção que o `teste` precisa ter no domínio da fase (L-23 (b)).
ERROS_MINIMOS = 150
#: A soma dos z de α/6 bilateral e de 80% de poder (L-23 (b)).
Z_DO_MDE = 3.5
#: O domínio da métrica primária de cada fase que decide no `teste` (§7b): a chave da conta da página.
DOMINIO_DA_FASE = {"ME-11a": "nag", "ME-11b": "nag", "ME-12": "lances", "ME-14": "prosa_en"}
#: As páginas por família, em cada lado, até onde o real ampliado cresce (M-86: 10 por família nos dois).
MAXIMO_POR_LADO = 5


# ----------------------------------------------------------------------
# O manifesto derivado e a leitura
# ----------------------------------------------------------------------

def pdfs_por_sha(pasta: Optional[Path] = None) -> Dict[str, Path]:
    """Os PDFs de `pasta_dos_livros()` pelo SHA-256."""
    from core.coleta import sha256_do_arquivo

    pasta = pasta or pasta_dos_livros()
    saida: Dict[str, Path] = {}
    for pdf in sorted(pasta.rglob("*.pdf")) if pasta.is_dir() else []:
        saida.setdefault(sha256_do_arquivo(str(pdf)), pdf)
    return saida


def manifesto_derivado(manifesto: dict, pdfs: Dict[str, Path], referencias: Path) -> dict:
    """As páginas em uso do `dev` no esquema `pyboxeditor.ocr-corpus/v1`, um documento por obra.

    Para se a referência falta ou não tem o SHA do manifesto: a régua seria outra.
    """
    from scripts.medidas.pagina_do_livro import sha256

    obras = {o["id"]: o for o in manifesto["obras"]}
    paginas: Dict[str, List[dict]] = {}
    for grupo in manifesto["dev"].values():
        for x in grupo["paginas"][:grupo["em_uso"]]:
            nome = f"{x['obra']}-{x['pagina']}"
            referencia = referencias / f"{nome}.txt"
            if not referencia.is_file():
                raise SystemExit(f"sem a referência de {nome}: rode --registrar")
            if sha256(referencia) != x["referencia_sha256"]:
                raise SystemExit(f"a referência de {nome} não é a do manifesto (SHA)")
            paginas.setdefault(x["obra"], []).append(
                {"id": nome, "page_index": x["pagina"] - 1, "reference": str(referencia)})
    documentos = []
    for obra_id in (o for o in obras if o in paginas):
        obra = obras[obra_id]
        pdf = pdfs.get(obra["arquivos"][0])
        documentos.append({
            "id": obra_id, "title": obra["livro"], "language": obra["idioma"], "source_kind": "pdf_scan",
            "source": str(pdf) if pdf else f"ausente-{obra['arquivos'][0][:12]}.pdf", "split": "holdout",
            "pages": sorted(paginas[obra_id], key=lambda p: p["page_index"]),
            "metadata": {"divisao": "dev", "familia": obra["familia"], "estrato": obra["estrato"]}})
    return {"schema": "pyboxeditor.ocr-corpus/v1", "name": "real-ampliado-dev", "version": "1",
            "documents": documentos, "metadata": {"page_index_base": 0}}


def ler(derivado: dict, braco: str) -> dict:
    """As predições do braço nas páginas do manifesto derivado, com as versões e o léxico de cada idioma."""
    from core import rodada
    from scripts.medidas.medir_por_construcao import Leitor

    leitor = Leitor(braco)
    if not leitor.service.load_predictor():
        raise SystemExit(leitor.service.motivo_do_modelo())
    raiz = pasta_do_real_ampliado()
    raiz.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=raiz) as pasta:
        caminho = Path(pasta) / "manifesto.json"
        caminho.write_text(json.dumps(derivado, ensure_ascii=False), encoding="utf-8", newline="\n")
        paginas = rodada.paginas_do_manifesto(caminho)
        medidas: List[dict] = []
        predicoes: List[dict] = []
        lexicos = {}
        for idioma in sorted({p["idioma"] for p in paginas}):
            lex, lexicos[idioma] = rodada._lexico_da_regua(idioma)
            medidas += rodada.medir_paginas(
                [p for p in paginas if p["idioma"] == idioma], leitor.service, leitor.ocr, dpi=300,
                camada="nunca", lex=lex, probabilidade=leitor.service.probabilidade_de, predicoes=predicoes)
    problemas = [f"{m['id']}: {m.get('erro') or m.get('falha') or 'o disjuntor do Tesseract disparou'}"
                 for m in medidas if m.get("erro") or m.get("falha") or m.get("disjuntor")]
    if problemas:
        raise SystemExit("a leitura não vale: " + "; ".join(problemas))
    return {"braco": braco, "peso": leitor.peso.name, "versoes": leitor.versoes(), "lexicos": lexicos,
            "textos": {p["id"]: p["texto"] for p in predicoes}}


# ----------------------------------------------------------------------
# A conta
# ----------------------------------------------------------------------

def _normalizado(texto: str) -> str:
    """A normalização da L-22 em cada parágrafo (a régua dos lances se ancora nele), e a reticência sem espaço
    entre os pontos: a referência já vem assim (§4.6d (b)), e a leitura traz o vão da composição do livro."""
    from scripts.medidas.pagina_do_livro import RE_VAO_DA_RETICENCIA

    return "\n".join(RE_VAO_DA_RETICENCIA.sub("", ra.normalizar(p, False)) for p in texto.splitlines() if p.strip())


def lances_inexatos(referencia: str, leitura: str) -> dict:
    """Os lances da referência (ancorados e de figurina, com o sufixo) que a leitura não tem iguais na
    posição deles, pelo alinhamento do CER; e os que a leitura tem a mais."""
    from core.ocr_ab import alinhar_tokens
    from scripts.medidas import tokens_da_regua as tr

    def lances(texto: str, so_achados: bool) -> List[str]:
        return [t.texto for p in texto.splitlines() for t in (tr.lances_achados(p) if so_achados else tr.tokens(p))
                if t.tipo == "lance"]

    certos = lances(referencia, True)
    pares = alinhar_tokens(certos, lances(leitura, False))
    return {"n": len(certos), "erros": sum(1 for c, lido in pares if c is not None and c != lido),
            "a_mais": sum(1 for c, _l in pares if c is None)}


def medir_pagina(referencia: str, leitura: str) -> dict:
    """A conta de uma página: por família, por domínio, NAG, lances inexatos e as causas."""
    from core.ocr_ab import medir_por_dominio
    from core.por_construcao import causa_do_par, pares_de_confusao
    from scripts.medidas.tokens_da_regua import nag_f1

    certo, lido = _normalizado(referencia), _normalizado(leitura)
    conta = ra.contar(certo, lido)
    dominios = medir_por_dominio(certo, lido)
    nag = nag_f1(certo, lido)
    pares = pares_de_confusao(certo, lido)
    return {
        "caracteres": conta["caracteres"], "erros": conta["erros"], "marcas": certo.count(ra._NAO_LIDO),
        "por_familia": conta["por_familia"],
        **{chave: {"n": dominios[d]["caracteres"], "erros": dominios[d]["erros_de_caractere"]}
           for chave, d in (("prosa", "prose"), ("notacao", "notation"), ("total", "total"))},
        "nag": {"n": nag["total"]["tp"] + nag["total"]["fn"], "erros": nag["total"]["fp"] + nag["total"]["fn"],
                "por_codigo": {c: {k: v[k] for k in ("tp", "fp", "fn")} for c, v in nag["por_codigo"].items()}},
        "lances": lances_inexatos(certo, lido),
        "pares": dict(Counter(f"{_curto(a)}→{_curto(b)}" for a, b in pares)),
        "causas": dict(Counter(causa_do_par(a, b) for a, b in pares))}


def _curto(trecho: str) -> str:
    return trecho if len(trecho) <= 3 else trecho[:2] + "…"


def _somar(paginas: Sequence[dict], chave: str) -> dict:
    return {k: sum(p[chave][k] for p in paginas) for k in ("n", "erros")}


def regra_por_familia(paginas: Sequence[dict]) -> Dict[str, dict]:
    """A regra da L-22: o limite superior da discordância da transcrição ≤ 1/10 do erro da produção."""
    from scripts.medidas.pares_de_confusao import limite_superior

    saida = {}
    for f in ra.FAMILIAS:
        n = sum(p["por_familia"][f]["caracteres"] for p in paginas)
        erros = sum(p["por_familia"][f]["erros"] for p in paginas)
        limite = limite_superior(VALIDACAO_DA_L22[f][1], VALIDACAO_DA_L22[f][0])
        taxa = erros / n if n else 0.0
        saida[f] = {"n": n, "erros": erros, "por_mil": round(1000 * taxa, 2),
                    "limite_da_transcricao_por_mil": round(1000 * limite, 2),
                    "passa": n > 0 and limite <= FRACAO_DA_REGUA * taxa}
    return saida


def efeito_de_desenho(contas: Sequence[dict]) -> float:
    """Quanto os erros se juntam por página: o χ² de Pearson dividido pelos graus de liberdade, com o erro
    repartido pelas oportunidades de cada página; nunca abaixo de 1."""
    contas = [c for c in contas if c["n"]]
    n, erros = sum(c["n"] for c in contas), sum(c["erros"] for c in contas)
    if len(contas) < 2 or not erros:
        return 1.0
    qui = sum((c["erros"] - erros * c["n"] / n) ** 2 / (erros * c["n"] / n) for c in contas)
    return max(1.0, qui / (len(contas) - 1))


def tamanho(contas: Sequence[dict], por_lado: int) -> dict:
    """A L-23 (b) num domínio: os erros projetados no `teste` (o do mesmo tamanho e o do maior que a M-86
    deixa) e o efeito mínimo detectável, em erros líquidos e como fração dos erros."""
    erros, n = sum(c["erros"] for c in contas), sum(c["n"] for c in contas)
    d = efeito_de_desenho(contas)

    def projetado(fator: float) -> dict:
        e = erros * fator
        mde = Z_DO_MDE * math.sqrt(e * d)
        return {"erros": round(e, 1), "mde": round(mde, 1), "mde_relativo": round(mde / e, 3) if e else None,
                "basta": e >= ERROS_MINIMOS}
    return {"n": n, "erros": erros, "efeito_de_desenho": round(d, 2), "hoje": projetado(1.0),
            "no_maximo": projetado(MAXIMO_POR_LADO / por_lado)}


def troca_de_sinal(diferencas: Sequence[float]) -> float:
    """O p bilateral da troca de sinal por página, com todas as combinações (até 20 páginas)."""
    if len(diferencas) > 20:
        raise ValueError("combinações demais para enumerar")
    observado = abs(sum(diferencas))
    casos = [abs(sum(s * x for s, x in zip(sinais, diferencas)))
             for sinais in itertools.product((1, -1), repeat=len(diferencas))]
    return sum(1 for c in casos if c >= observado - 1e-9) / len(casos)


def resumir(paginas: Dict[str, dict], manifesto: dict) -> dict:
    """As contas da régua (as obras do estrato `regua`) e, à parte, as do livro que só descreve."""
    from scripts.medidas.medir_por_construcao import pareto

    obras = {o["id"]: o for o in manifesto["obras"]}

    def obra(nome: str) -> dict:
        return obras[nome.rsplit("-", 1)[0]]

    grupos = {"regua": [n for n in paginas if obra(n)["estrato"] == "regua"],
              "descritivo": [n for n in paginas if obra(n)["estrato"] != "regua"]}
    saida: dict = {}
    for nome, ids in grupos.items():
        lista = [paginas[i] for i in ids]
        causas: Counter = Counter()
        pares: Counter = Counter()
        for p in lista:
            causas.update(p["causas"])
            pares.update(p["pares"])
        saida[nome] = {
            "paginas": ids, "marcas": sum(p["marcas"] for p in lista),
            **{d: {**(c := _somar(lista, d)), "taxa": round(c["erros"] / c["n"], 5) if c["n"] else None}
               for d in ("total", "prosa", "notacao", "nag", "lances")},
            "pareto": pareto(dict(causas)),
            "pares_mais_frequentes": sorted(pares.items(), key=lambda kv: (-kv[1], kv[0]))[:20]}
    ids = grupos["regua"]
    da_regua = [paginas[i] for i in ids]
    por_lado = min(g["em_uso"] for g in manifesto["dev"].values()
                   if obras[g["paginas"][0]["obra"]]["estrato"] == "regua")
    dominios = {"nag": [p["nag"] for p in da_regua], "lances": [p["lances"] for p in da_regua],
                "prosa_en": [paginas[i]["prosa"] for i in ids if obra(i)["idioma"] == "en"]}
    saida["regra_por_familia"] = regra_por_familia(da_regua)
    saida["tamanho"] = {fase: {"dominio": d, **tamanho(dominios[d], por_lado)}
                        for fase, d in DOMINIO_DA_FASE.items()}
    return saida


def comparar(producao: dict, outro: dict) -> dict:
    """O outro braço contra o de produção, nas páginas da régua: a diferença de erros e o p (descritivo)."""
    saida = {}
    for d in ("total", "prosa", "notacao", "nag", "lances"):
        dif = [outro["por_pagina"][i][d]["erros"] - producao["por_pagina"][i][d]["erros"]
               for i in producao["regua"]["paginas"]]
        saida[d] = {"por_pagina": dif, "soma": sum(dif), "p": round(troca_de_sinal(dif), 4)}
    return saida


def comando(divisao: str, braco: str) -> dict:
    """Lê (ou reaproveita a leitura gravada do braço), conta e grava só os números no repositório."""
    from core.por_construcao import hash_dos_arquivos_da_leitura, impressao_da_base_de_treino
    from scripts.medidas.medir_por_construcao import gravar_json

    if divisao != "dev":
        raise SystemExit("só o `dev` se lê aqui; o `teste` é da consulta selada")
    manifesto = so.carregar()
    referencias = pasta_do_real_ampliado() / "referencias"
    derivado = manifesto_derivado(manifesto, pdfs_por_sha(), referencias)
    codigo = f"{hash_dos_arquivos_da_leitura()}|{impressao_da_base_de_treino()}"
    guardada = pasta_do_real_ampliado() / "leituras" / f"dev_{braco}.json"
    leitura = json.loads(guardada.read_text(encoding="utf-8")) if guardada.is_file() else {}
    if leitura.get("codigo") != codigo:
        leitura = {**ler(derivado, braco), "codigo": codigo}
        gravar_json(guardada, leitura)
    por_pagina = {p["id"]: medir_pagina(Path(p["reference"]).read_text(encoding="utf-8"), leitura["textos"][p["id"]])
                  for doc in derivado["documents"] for p in doc["pages"]}
    resultado = {"braco": braco, "peso": leitura["peso"], "codigo": codigo, "versoes": leitura["versoes"],
                 "lexicos": leitura["lexicos"], **resumir(por_pagina, manifesto)}
    for p in por_pagina.values():
        del p["pares"], p["causas"]
    resultado["por_pagina"] = por_pagina
    producao = so.MANIFESTO.parent / "dev_producao.json"
    if braco != "producao" and producao.is_file():
        resultado["contra_a_producao"] = comparar(json.loads(producao.read_text(encoding="utf-8")), resultado)
    gravar_json(so.MANIFESTO.parent / f"dev_{braco}.json", resultado)
    return resultado
