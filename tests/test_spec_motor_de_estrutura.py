"""
A spec e o roadmap do motor de estrutura se conferem (M-47, ME-00a).

`docs/SPEC_MOTOR_DE_ESTRUTURA.md` e `docs/ROADMAP_MOTOR_DE_ESTRUTURA.md` são o contrato
de uma série de 28 fases, e um contrato que ninguém confere apodrece: um requisito que
nenhuma fase lista, um limiar que nenhuma fase mede, um nome prometido que a fase fechada
não criou. Este teste lê os dois `.md` do disco e o código pelo AST — **sem `git` e sem
subprocesso**, porque a suíte roda também numa exportação limpa do `HEAD`, que não tem
`.git` — e confere: ids únicos; os `M-nn` da §6 iguais à união dos "Requisitos" das
fases, cada um em uma; todo achado com destino; todo `L-nn` e `D-n` citado por fase; a
ordem e as dependências; a gramática da coluna Verificação; os 19 códigos de suspeita; e,
pelo estado de cada fase no registro do roadmap, os nomes da §4.7 (ausentes antes da
fase, presentes depois dela) e os testes que os requisitos dela nomeiam.

Nasceu como protótipo do crítico na rodada 20 da revisão da spec, e entrou pela ME-00a.
"""
from __future__ import annotations

import ast
import json
import os
import re
from functools import lru_cache
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
SPEC = RAIZ / "docs" / "SPEC_MOTOR_DE_ESTRUTURA.md"
ROADMAP = RAIZ / "docs" / "ROADMAP_MOTOR_DE_ESTRUTURA.md"

CABECALHO_DE_FASE = re.compile(r"^#{2,3} (ME-\d+[a-z]?)\.", re.M)


# ---------------------------------------------------------------- leitura dos documentos

@lru_cache(None)
def texto(caminho: Path) -> str:
    return caminho.read_text(encoding="utf-8")


def secao(doc: str, cabecalho: str) -> str:
    """Do cabeçalho (regex sobre a linha) até o próximo cabeçalho de nível igual ou maior."""
    linhas = doc.split("\n")
    for i, linha in enumerate(linhas):
        m = re.match(r"^(#+) ", linha)
        if m and re.match(cabecalho, linha):
            nivel = len(m.group(1))
            fim = len(linhas)
            for j in range(i + 1, len(linhas)):
                m2 = re.match(r"^(#+) ", linhas[j])
                if m2 and len(m2.group(1)) <= nivel:
                    fim = j
                    break
            return "\n".join(linhas[i:fim])
    raise AssertionError(f"seção não achada: {cabecalho}")


def celulas(linha: str) -> list[str]:
    partes = linha.strip().split("|")
    assert partes[0] == "" and partes[-1] == "", linha[:80]
    return [p.strip() for p in partes[1:-1]]


def linhas_de_tabela(trecho: str, primeira: str) -> list[list[str]]:
    return [celulas(lin) for lin in trecho.split("\n") if re.match(primeira, lin)]


@lru_cache(None)
def requisitos_da_spec() -> dict[str, list[str]]:
    sec = secao(texto(SPEC), r"## 6\. ")
    linhas = [lin for lin in sec.split("\n") if re.match(r"^\| M-\d+ \|", lin)]
    return {celulas(lin)[0]: celulas(lin) for lin in linhas}


@lru_cache(None)
def fases() -> dict[str, str]:
    """ME-nn -> texto da seção da fase (do cabeçalho ao próximo cabeçalho de fase ou ##)."""
    doc = texto(ROADMAP)
    marcas = [(m.start(), m.group(1)) for m in CABECALHO_DE_FASE.finditer(doc)]
    saida: dict[str, str] = {}
    for k, (ini, nome) in enumerate(marcas):
        fim = marcas[k + 1][0] if k + 1 < len(marcas) else len(doc)
        corpo = doc[ini:fim]
        m = re.search(r"^## (?!ME-)", corpo[1:], re.M)  # corta em ## seguinte que não é fase
        if m:
            corpo = corpo[: m.start() + 1]
        assert nome not in saida, f"fase repetida {nome}"
        saida[nome] = corpo
    return saida


def requisitos_da_fase(corpo: str) -> set[str]:
    m = re.search(r"^\*\*Requisitos:\*\*(.*)$", corpo, re.M)
    assert m, f"fase sem linha Requisitos: {corpo[:40]}"
    if "nenhum novo" in m.group(1):
        return set()
    return set(re.findall(r"M-\d+", m.group(1)))


@lru_cache(None)
def tabela_de_dependencias() -> list[list[str]]:
    sec = secao(texto(ROADMAP), r"## As dependências")
    return linhas_de_tabela(sec, r"^\| ME-")


@lru_cache(None)
def registro() -> dict[str, str]:
    sec = secao(texto(ROADMAP), r"## Registro de execução")
    return {c[0]: c[1] for c in linhas_de_tabela(sec, r"^\| ME-")}


def sem_parenteses(s: str) -> str:
    anterior = None
    while anterior != s:
        anterior, s = s, re.sub(r"\([^()]*\)", "", s)
    return s


# ---------------------------------------------------------------- 1. ids únicos por prefixo

def definicoes() -> dict[str, list[str]]:
    spec = texto(SPEC)
    defs: dict[str, list[str]] = {}
    defs["M"] = [c[0] for c in linhas_de_tabela(secao(spec, r"## 6\. "), r"^\| M-\d+ \|")]
    defs["L"] = [c[0] for c in linhas_de_tabela(secao(spec, r"## 7\. "), r"^\| L-\d+ \|")]
    defs["D"] = re.findall(r"^- \*\*(D-\d+)\.\*\*", secao(spec, r"## 9\. "), re.M)
    achados = re.findall(r"^- \*\*([A-Z]-\d+)\.", secao(spec, r"## 3\. "), re.M)
    for a in achados:
        defs.setdefault(a.split("-")[0], []).append(a)
    defs["ME"] = [m.group(1) for m in CABECALHO_DE_FASE.finditer(texto(ROADMAP))]
    return defs


def test_ids_unicos_por_prefixo():
    repetidos = {p: sorted({i for i in ids if ids.count(i) > 1}) for p, ids in definicoes().items()}
    repetidos = {p: r for p, r in repetidos.items() if r}
    assert not repetidos, repetidos


def test_toda_referencia_a_id_tem_definicao():
    """Os M/L/D citados nos dois .md existem (fora o registro das revisões, §11 e §12)."""
    defs = definicoes()
    conhecidos = {i for ids in defs.values() for i in ids}
    citados = set()
    for doc in (texto(SPEC), texto(ROADMAP)):
        # só a parte normativa: o registro do crítico (§11, §12) cita ids removidos de propósito
        doc = doc.split("## 11. Revisões do crítico")[0]
        citados |= set(re.findall(r"\b([MLD]-\d+)\b", doc))
    soltos = sorted(citados - conhecidos, key=lambda s: (s[0], int(s.split("-")[1])))
    assert not soltos, soltos


# ---------------------------------------------------------------- 2. M-nn = união dos Requisitos

def test_requisitos_da_spec_iguais_a_uniao_das_fases_cada_um_em_uma():
    por_fase = {f: requisitos_da_fase(c) for f, c in fases().items()}
    contagem: dict[str, list[str]] = {}
    for f, rs in por_fase.items():
        for r in rs:
            contagem.setdefault(r, []).append(f)
    em_varias = {r: fs for r, fs in contagem.items() if len(fs) > 1}
    spec = set(requisitos_da_spec())
    uniao = set(contagem)
    assert not em_varias, f"em mais de uma fase: {em_varias}"
    assert spec == uniao, f"só na spec: {sorted(spec - uniao)}; só no roadmap: {sorted(uniao - spec)}"


def test_coluna_fase_da_spec_igual_a_fase_que_lista():
    """A coluna Fase da §6 (exatamente uma) é a fase cuja linha Requisitos cita o M-nn."""
    por_fase = {f: requisitos_da_fase(c) for f, c in fases().items()}
    dono = {r: f for f, rs in por_fase.items() for r in rs}
    erros = []
    for rid, cel in requisitos_da_spec().items():
        fase = cel[2]
        if not re.fullmatch(r"ME-\d+[a-z]?", fase):
            erros.append((rid, f"coluna Fase não é uma fase só: {fase!r}"))
        elif dono.get(rid) != fase:
            erros.append((rid, f"spec diz {fase}, roadmap diz {dono.get(rid)}"))
    assert not erros, erros


# ---------------------------------------------------------------- 3. achados com → ou em §9

def test_todo_achado_tem_destino():
    sec3 = secao(texto(SPEC), r"## 3\. ")
    sec9 = secao(texto(SPEC), r"## 9\. ")
    blocos = re.split(r"\n(?=- \*\*[A-Z]-\d+\.)", sec3)
    sem = []
    for b in blocos:
        m = re.match(r"- \*\*([A-Z]-\d+)\.", b)
        if not m:
            continue
        b = re.split(r"\n#", b)[0]
        if "→" not in b and not re.search(rf"\b{re.escape(m.group(1))}\b", sec9):
            sem.append(m.group(1))
    assert not sem, sem


# ---------------------------------------------------------------- 4. L e D citados por fase

def _citados_pelas_fases() -> tuple[set[str], set[str]]:
    texto_das_fases = "\n".join(fases().values())
    dep = "\n".join(" ".join(c) for c in tabela_de_dependencias())
    return (set(re.findall(r"\bL-\d+\b", texto_das_fases + dep)),
            set(re.findall(r"\bD-\d+\b", texto_das_fases + dep)))


def test_todo_limiar_e_decisao_citado_por_fase_no_texto_da_fase():
    """Leitura estrita: o L-nn/D-n aparece no texto de alguma seção de fase ou na tabela de dependências."""
    defs = definicoes()
    ls, ds = _citados_pelas_fases()
    faltam = sorted(set(defs["L"]) - ls) + sorted(set(defs["D"]) - ds)
    assert not faltam, faltam


def test_todo_limiar_citado_por_fase_via_coluna_limiar():
    """Leitura folgada: conta também o L-nn da coluna Limiar dos requisitos da fase."""
    defs = definicoes()
    ls, _ = _citados_pelas_fases()
    for cel in requisitos_da_spec().values():
        ls |= set(re.findall(r"\bL-\d+\b", cel[4]))
    faltam = sorted(set(defs["L"]) - ls)
    assert not faltam, faltam


# ---------------------------------------------------------------- 5. dependências e ordem

def test_dependencia_dura_antes_e_ordem_das_linhas_igual_a_das_secoes():
    linhas = tabela_de_dependencias()
    ordem = [c[0] for c in linhas]
    assert ordem == list(fases()), f"linhas {ordem}\nseções {list(fases())}"
    erros = []
    for i, c in enumerate(linhas):
        dura = c[1]
        if dura.strip() == "todas":
            if i != len(linhas) - 1:
                erros.append((c[0], "'todas' fora da última linha"))
            continue
        for d in re.findall(r"ME-\d+[a-z]?", sem_parenteses(dura)):
            if d not in ordem:
                erros.append((c[0], f"{d} não é fase"))
            elif ordem.index(d) >= i:
                erros.append((c[0], f"{d} não vem antes"))
    assert not erros, erros


def test_ordem_topologica_declarada_igual_a_das_linhas():
    """A "Ordem topológica" em prosa é a terceira cópia da ordem: confere com as linhas."""
    m = re.search(r"\*\*Ordem topológica:\*\*(.*?);", texto(ROADMAP), re.S)
    declarada = re.findall(r"ME-\d+[a-z]?", m.group(1))
    serie = [f for f in fases() if f not in ("ME-01", "ME-02a", "ME-02b", "ME-02c")]
    assert declarada == serie, f"\ndeclarada {declarada}\nlinhas    {serie}"


# ---------------------------------------------------------------- 6. gramática da Verificação

REF_COMPLETA = re.compile(r"^tests/[\w/]+\.py::test_\w+$")
REF_CURTA = re.compile(r"^::test_\w+$")
REF_ARQUIVO = re.compile(r"^tests/[\w/]+\.py$")
REF_SCRIPT = re.compile(r"^scripts/[\w/]+\.py( --[\w-]+.*)?$")


def analisar_verificacao(celula: str) -> tuple[list[str], list[tuple[str, str]]]:
    """Devolve (erros, referências resolvidas [(tipo, alvo)])."""
    erros: list[str] = []
    refs: list[tuple[str, str]] = []
    if re.search(r"\bidem\b", celula, re.I):
        erros.append("idem")
    ultimo_arquivo = None
    for seg in celula.split(";"):
        if "[CI]" not in seg and "[local]" not in seg:
            erros.append(f"segmento sem [CI]/[local]: {seg.strip()[:70]!r}")
        for ref in re.findall(r"`([^`]+)`", seg):
            if REF_COMPLETA.match(ref):
                ultimo_arquivo = ref.split("::")[0]
                refs.append(("teste", ref))
            elif REF_CURTA.match(ref):
                if ultimo_arquivo is None:
                    erros.append(f"{ref} sem arquivo antes na célula")
                else:
                    refs.append(("teste", ultimo_arquivo + ref))
            elif REF_ARQUIVO.match(ref):
                ultimo_arquivo = ref
                refs.append(("arquivo", ref))
            elif REF_SCRIPT.match(ref):
                refs.append(("script", ref))
            elif ref.startswith(("tests/", "scripts/", "::")):
                erros.append(f"parece referência e não casa a gramática (seria ignorada): {ref!r}")
    return erros, refs


def test_gramatica_da_coluna_verificacao():
    erros = {}
    for rid, cel in requisitos_da_spec().items():
        if len(cel) != 6:
            erros[rid] = [f"{len(cel)} colunas (barra vertical dentro de célula?)"]
            continue
        e, _ = analisar_verificacao(cel[3])
        if e:
            erros[rid] = e
    assert not erros, "\n" + "\n".join(f"{k}: {v}" for k, v in erros.items())


def test_toda_celula_de_verificacao_tem_referencia_reconhecida():
    vazias = [rid for rid, cel in requisitos_da_spec().items() if not analisar_verificacao(cel[3])[1]]
    assert not vazias, vazias




# ---------------------------------------------------------------- 7. nomes da §4.7, pela regra do tipo

TIPOS_DE_CAMINHO = {"pacote", "módulo", "script", "dado", "teste"}
TIPOS_NO_AST = {"classe", "função", "constante", "campo", "opção", "parâmetro", "chave", "variável"}


def nomes_da_4_7() -> list[dict]:
    """Uma linha = um nome: {nome, tipo, dono, ctx, fase, fica}."""
    sec = secao(texto(SPEC), r"### 4\.7 ")
    saida = []
    for c in linhas_de_tabela(sec, r"^\| `"):
        assert len(c) == 5, f"{len(c)} colunas: {c}"
        nome_cel, tipo, dono_cel, fase, fica = c
        nomes = re.findall(r"`([^`]+)`", nome_cel)
        dono = re.findall(r"`([^`]+)`", dono_cel)
        saida.append({
            "nome": nomes[0] if nomes else nome_cel, "n_nomes": len(nomes), "tipo": tipo,
            "dono": dono[0] if dono else None, "ctx": dono[1] if len(dono) > 1 else None,
            "dono_cel": dono_cel, "fase": fase, "fica": fica})
    return saida


@lru_cache(None)
def arvore(rel: str) -> ast.Module | None:
    p = RAIZ / rel
    if not p.is_file() or p.suffix != ".py":
        return None
    return ast.parse(p.read_text(encoding="utf-8"))


def _escopo(arv: ast.Module, ctx: str | None) -> list[ast.AST]:
    """Os nós do módulo inteiro, ou só os de dentro da classe/função `ctx`."""
    if ctx is None:
        return [arv]
    return [n for n in ast.walk(arv)
            if isinstance(n, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == ctx]


def existe(l: dict) -> bool | None:
    """Pela regra do tipo da §4.7; None quando a regra não cobre o caso."""
    nome, tipo, dono, ctx = l["nome"], l["tipo"], l["dono"], l["ctx"]
    if tipo in TIPOS_DE_CAMINHO:
        return (RAIZ / nome).exists()
    if dono is None:
        return None
    if dono.endswith(".json"):
        # A chave se procura no JSON carregado, em qualquer nível.
        arq = RAIZ / dono
        if not arq.exists():
            return False

        def chaves(o):
            if isinstance(o, dict):
                for k, v in o.items():
                    yield k
                    yield from chaves(v)
            elif isinstance(o, list):
                for v in o:
                    yield from chaves(v)
        return nome in set(chaves(json.loads(arq.read_text(encoding="utf-8"))))
    arv = arvore(dono)
    if arv is None:
        return False
    escopos = _escopo(arv, ctx)
    if ctx is not None and not escopos:
        return False
    nos = [n for e in escopos for n in ast.walk(e)]
    if tipo == "classe":
        return any(isinstance(n, ast.ClassDef) and n.name == nome for n in nos)
    if tipo == "função":
        return any(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == nome for n in nos)
    if tipo == "constante":
        alvos = [t for n in nos if isinstance(n, ast.Assign) for t in n.targets]
        alvos += [n.target for n in nos if isinstance(n, ast.AnnAssign)]
        return any(isinstance(t, ast.Name) and t.id == nome for t in alvos)
    if tipo == "campo":
        if ctx is None:
            return None
        return any(isinstance(s, ast.AnnAssign) and isinstance(s.target, ast.Name) and s.target.id == nome
                   for e in escopos for s in getattr(e, "body", []))
    if tipo == "parâmetro":
        if ctx is None:
            return None
        for e in escopos:
            if isinstance(e, (ast.FunctionDef, ast.AsyncFunctionDef)):
                a = e.args
                if nome in {x.arg for x in a.posonlyargs + a.args + a.kwonlyargs}:
                    return True
        return False
    if tipo == "opção":
        parser = [n for n in ast.walk(arv) if isinstance(n, ast.FunctionDef) and n.name == "construir_parser"]
        for f in parser:
            for n in ast.walk(f):
                if (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                        and n.func.attr == "add_argument"
                        and any(isinstance(a, ast.Constant) and a.value == nome for a in n.args)):
                    return True
        return False
    if tipo in ("chave", "variável"):
        return any(isinstance(n, ast.Constant) and n.value == nome for n in nos)
    return None


def test_4_7_bem_formada():
    erros = []
    nomes_de_fase = set(fases())
    for l in nomes_da_4_7():
        rot = f"{l['nome']} ({l['tipo']}, {l['dono_cel']})"
        if l["n_nomes"] != 1:
            erros.append(f"{rot}: {l['n_nomes']} nomes na célula")
        if l["tipo"] not in TIPOS_DE_CAMINHO | TIPOS_NO_AST:
            erros.append(f"{rot}: tipo fora do vocabulário")
        if l["fase"] not in nomes_de_fase:
            erros.append(f"{rot}: fase {l['fase']!r} não é seção do roadmap")
        if not re.match(r"^(sim|não)\b", l["fica"]):
            erros.append(f"{rot}: 'Fica se recusada' = {l['fica']!r}")
        if l["tipo"] in TIPOS_DE_CAMINHO and l["dono"] is not None:
            erros.append(f"{rot}: tipo de caminho com módulo dono")
        if l["tipo"] in TIPOS_NO_AST and l["dono"] is None:
            erros.append(f"{rot}: sem módulo dono")
        if l["tipo"] in ("campo", "parâmetro") and l["ctx"] is None:
            erros.append(f"{rot}: {l['tipo']} sem a classe/função entre parênteses")
    chaves = [(l["nome"], l["tipo"], l["dono"], l["ctx"]) for l in nomes_da_4_7()]
    rep = sorted({c for c in chaves if chaves.count(c) > 1})
    if rep:
        erros.append(f"linhas repetidas: {rep}")
    assert not erros, "\n" + "\n".join(erros)


def test_nomes_da_4_7_pelo_estado_da_fase():
    estados = registro()
    erros, sem_regra = [], []
    for l in nomes_da_4_7():
        estado = estados.get(l["fase"])
        if estado not in (None, "fechada"):
            continue  # em andamento, recusada, transferida, parada: não confere aqui
        achou = existe(l)
        rot = f"{l['nome']} [{l['tipo']}, {l['dono_cel']}, {l['fase']}, estado={estado}]"
        if achou is None:
            sem_regra.append(rot)
            continue
        quer = estado == "fechada"
        if achou != quer:
            erros.append(f"{rot}: {'existe' if achou else 'falta'}")
    assert not erros, "\n" + "\n".join(erros)
    if sem_regra:
        pytest.fail("nomes que a regra por tipo não sabe conferir:\n" + "\n".join(sem_regra))


def test_nomes_dos_codigos_batem():
    """Os códigos de suspeita: os das três classes, a "lista completa", o comentário da
    §4.5b e o número declarado são o mesmo conjunto (19)."""
    sec = secao(texto(SPEC), r"### 4\.5 ")
    m = re.search(r"\*\*três classes\*\*(.*?)A lista completa:(.*?)O `motivo` de", sec, re.S)
    classes, lista = m.group(1), m.group(2)
    das_classes = set(re.findall(r"`([a-z_]+)`", classes)) - {
        "aponta_erro", "pede_decisao", "informa", "board.outcome", "CODIGOS", "parentese_sem_par"}
    da_lista = set(re.findall(r"`([a-z_]+)`", lista))
    n_tipado = int(re.search(r"# os (\d+) da §4\.5", texto(SPEC)).group(1))
    n_declarado = int(re.search(r"São \*\*(\d+)\*\* códigos", sec).group(1))
    assert das_classes == da_lista and len(da_lista) == n_tipado == n_declarado, (
        f"classes: {len(das_classes)}; lista completa: {len(da_lista)}; §4.5b diz {n_tipado}; "
        f"só nas classes: {sorted(das_classes - da_lista)}; só na lista: {sorted(da_lista - das_classes)}")


ESTADOS = re.compile(r"^(em andamento|fechada|fechada: recusada|transferida: PD-\d+|parada: .+)$")


def test_estados_do_registro_no_vocabulario():
    erros = {f: e for f, e in registro().items() if not ESTADOS.match(e)}
    assert not erros, erros
    soltos = sorted(set(registro()) - set(fases()))
    assert not soltos, f"linhas do registro que não são fase: {soltos}"


def _registro_da_fase(fase: str) -> str:
    try:
        return secao(texto(ROADMAP), rf"### Registro da {re.escape(fase)}\b")
    except AssertionError:
        return ""


def test_fase_parada_ou_recusada_diz_os_nomes_que_ficaram():
    """`fechada: recusada`, `transferida` e `parada`: o registro da fase lista os nomes que
    ficam (a coluna "Fica se recusada" da §4.7), porque a M-47 deixa de conferi-los."""
    erros = []
    for fase, estado in registro().items():
        if estado in ("em andamento", "fechada"):
            continue
        corpo = _registro_da_fase(fase)
        for l in nomes_da_4_7():
            if l["fase"] == fase and l["fica"].startswith("sim") and f"`{l['nome']}`" not in corpo:
                erros.append(f"{fase} ({estado}): o registro não diz se `{l['nome']}` ficou")
    assert not erros, "\n" + "\n".join(erros)


def _testes_do_arquivo(rel: str) -> set[str] | None:
    """Os `def test_x` do módulo e dos `class Test*` dele; `None` se o arquivo não existe."""
    arv = arvore(rel)
    if arv is None:
        return None
    nomes = {n.name for n in arv.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    for classe in arv.body:
        if isinstance(classe, ast.ClassDef) and classe.name.startswith("Test"):
            nomes |= {n.name for n in classe.body
                      if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    return {n for n in nomes if n.startswith("test_")}


def test_testes_nomeados_das_fases_fechadas_existem():
    """Requisito de fase `fechada`: cada teste e arquivo dos segmentos [CI] da Verificação existe."""
    estados = registro()
    erros = []
    for rid, cel in requisitos_da_spec().items():
        if estados.get(cel[2]) != "fechada":
            continue
        for segmento in cel[3].split(";"):
            if "[CI]" not in segmento:
                continue
            _erros, refs = analisar_verificacao(segmento)
            for tipo, alvo in refs:
                arquivo = alvo.split("::")[0].split()[0]
                if tipo in ("arquivo", "script") and not (RAIZ / arquivo).is_file():
                    erros.append(f"{rid}: {arquivo} não existe")
                elif tipo == "teste":
                    testes = _testes_do_arquivo(arquivo)
                    nome = alvo.split("::")[1]
                    if testes is None:
                        erros.append(f"{rid}: {arquivo} não existe")
                    elif nome not in testes:
                        erros.append(f"{rid}: {alvo} não existe")
    assert not erros, "\n" + "\n".join(erros)


def _campos_das_subclasses(raiz: Path, classe: str) -> dict[str, list[str]]:
    """Os campos anotados das classes do outro repositório que herdam de `classe`."""
    saida: dict[str, list[str]] = {}
    for pasta, subpastas, arquivos in os.walk(raiz):
        # Poda antes de descer: o `.venv` dele tem dezenas de milhares de arquivos.
        subpastas[:] = [d for d in subpastas if not d.startswith(".")
                        and d not in ("venv", "site-packages", "build", "dist", "__pycache__")]
        for nome in arquivos:
            if not nome.endswith(".py"):
                continue
            caminho = Path(pasta) / nome
            try:
                fonte = caminho.read_text(encoding="utf-8")
                arv = ast.parse(fonte) if classe in fonte else None
            except (OSError, SyntaxError, UnicodeDecodeError):
                arv = None
            if arv is not None:
                _campos_de(arv, classe, caminho.relative_to(raiz).as_posix(), saida)
    return saida


def _campos_de(arv: ast.Module, classe: str, rotulo: str, saida: dict[str, list[str]]) -> None:
    """Acrescenta a `saida` os campos anotados das classes de `arv` que herdam de `classe`."""
    for no in ast.walk(arv):
        if not isinstance(no, ast.ClassDef):
            continue
        bases = {b.id if isinstance(b, ast.Name) else getattr(b, "attr", None) for b in no.bases}
        if classe not in bases:
            continue
        for item in no.body:
            if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name):
                saida.setdefault(item.target.id, []).append(f"{rotulo}:{no.name}")


def test_campos_novos_nao_colidem_com_o_abbychesscraft():
    """Um campo novo da §4.7 numa classe que o AbbyChessCraft herda não pode ter o nome de um
    campo da subclasse dele: o dataclass dele passaria a sombrear o nosso, calado."""
    from config.paths import repositorio_do_abbychesscraft

    raiz = repositorio_do_abbychesscraft()
    if not raiz.is_dir():
        pytest.skip(f"o AbbyChessCraft não está nesta máquina ({raiz})")
    erros = []
    por_classe: dict[str, list[str]] = {}
    for l in nomes_da_4_7():
        if l["tipo"] == "campo" and l["ctx"]:
            por_classe.setdefault(l["ctx"], []).append(l["nome"])
    for classe, nomes in por_classe.items():
        campos = _campos_das_subclasses(raiz, classe)
        for nome in nomes:
            if nome in campos:
                erros.append(f"{classe}.{nome} colide com {campos[nome]}")
    assert not erros, "\n" + "\n".join(erros)
