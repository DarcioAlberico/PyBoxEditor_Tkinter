"""
A régua do motor de estrutura (ME-00a, `docs/ROADMAP_MOTOR_DE_ESTRUTURA.md`).

A rodada do corpus e o A/B são o instrumento com que toda fase da série decide se a
leitura piorou. Estes testes prendem o que a ME-00a mudou neles: a rodada lê com os
leitores **da exportação** (M-01), o léxico da régua é o congelado, sem a lista do
usuário (M-01), as predições e as versões se gravam sem sobrescrever e fora do git (M-25),
um PDF sem referência se lê inteiro ou num intervalo (M-78), e a "sem piora" se conta em
erros de caractere, em duas linhas (a L-01).

De mesa: serviço, Tesseract e `livro.extrair` falsos, sem PDF de livro e sem modelo.
"""

from __future__ import annotations

import fnmatch
import json
import os
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "scripts"))

from core import livro, rodada  # noqa: E402
from core.pagina import PaginaExtraida, Paragrafo  # noqa: E402


# ----------------------------------------------------------------------
# Dublês
# ----------------------------------------------------------------------

def _classificar(*_args, **_kwargs):
    return None


class ServicoFalso:
    """O `LearningService` no que a rodada e a exportação pedem a ele."""

    model_path = None

    def load_predictor(self):
        return True

    def motivo_do_modelo(self):
        return ""

    def leitor_de_texto(self, idioma):
        return _classificar

    def candidatas(self, recorte, k=3):
        return []

    def probabilidade_de(self, recorte, char):
        return 1.0


class OCRFalso:
    """O `OCRService` no que os leitores da exportação chamam."""

    def __init__(self):
        self.chamadas = []

    def tesseract_pagina_detalhada_conf(self, imagem, idioma):
        self.chamadas.append(("pagina", idioma))
        return [("linha", 90.0, (0, 0, 10, 10))]

    def tesseract_faixa_detalhada_conf(self, imagem, idioma):
        self.chamadas.append(("faixa", idioma))
        return [("faixa", 80.0, (0, 0, 10, 10))]

    def tesseract_disponivel(self, idioma="en"):
        return False, "dublê"

    @staticmethod
    def _idioma_tesseract(idioma="en"):
        return "eng"


class ImagemFalsa:
    def tobytes(self):
        return b"imagem"


class Espiao:
    """`livro.extrair` falso: guarda os argumentos e devolve uma página por número."""

    def __init__(self, textos=None, falha=""):
        self.chamadas = []
        self.textos = textos or {}
        self.falha = falha

    def __call__(self, caminho, classificar, *, paginas=None, **kwargs):
        self.chamadas.append({"caminho": caminho, "paginas": paginas, **kwargs})
        numeros = paginas if paginas is not None else [0]
        return [PaginaExtraida(numero=n, blocos=[Paragrafo(self.textos.get(n, f"texto {n}"))],
                               falha=self.falha)
                for n in numeros]


@pytest.fixture
def espiao(monkeypatch):
    falso = Espiao()
    monkeypatch.setattr(livro, "extrair", falso)
    return falso


@pytest.fixture
def sem_tesseract(monkeypatch):
    """A sondagem do Tesseract não sai do processo: as versões dele ficam `None`."""
    from core.services import ocr_service

    def sondar(*_a, **_k):
        raise OSError("sem Tesseract no teste")
    monkeypatch.setattr(ocr_service, "_sondar", sondar)


def _pagina_do_manifesto(tmp_path: Path, texto: str = "texto 0") -> dict:
    pdf = tmp_path / "livro.pdf"
    pdf.write_bytes(b"%PDF-1.4 falso")
    referencia = tmp_path / "p001.txt"
    referencia.write_text(texto, encoding="utf-8")
    return {"documento": "doc", "titulo": "", "idioma": "en", "pdf": pdf, "id": "p1",
            "page_index": 1, "page_index_base": 1, "referencia": referencia,
            "dificuldade": "", "declaradas": []}


# ----------------------------------------------------------------------
# M-01: a rodada passa o que a janela passa
# ----------------------------------------------------------------------

def test_rodada_passa_o_que_a_janela_passa(tmp_path, espiao):
    """Os argumentos de `livro.extrair` da rodada são os da exportação, com as mesmas opções."""
    from core.editorial_legacy import ExtratorDeLivro, OpcoesDeLeitura

    servico, ocr = ServicoFalso(), OCRFalso()
    lex = object()
    pagina = _pagina_do_manifesto(tmp_path)
    rodada.medir_paginas([pagina], servico, ocr, camada="auto", lex=lex,
                         probabilidade=servico.probabilidade_de)
    da_rodada = espiao.chamadas[-1]

    exportacao = ExtratorDeLivro(servico, ocr, OpcoesDeLeitura(
        idioma="en", fusao="palavra", diagramas="recorte", candidatas=servico.candidatas,
        lex=lex, probabilidade=servico.probabilidade_de, camada="auto"))
    exportacao(str(pagina["pdf"]), None)
    da_janela = espiao.chamadas[-1]

    leitores = {"ler_pagina", "ler_faixa", "progress_callback"}
    assert {k: v for k, v in da_rodada.items() if k not in leitores | {"paginas"}} == \
        {k: v for k, v in da_janela.items() if k not in leitores | {"paginas"}}
    assert da_rodada["lex"] is lex and da_rodada["camada"] == "auto"
    # Os leitores memorizados chamam o mesmo Tesseract, com o mesmo idioma.
    imagem = ImagemFalsa()
    assert da_rodada["ler_pagina"](imagem) == da_janela["ler_pagina"](imagem)
    assert da_rodada["ler_faixa"](imagem) == da_janela["ler_faixa"](imagem)


def test_rodada_sem_opcao_le_como_antes(tmp_path, espiao):
    """Sem as opções novas, a rodada pede a `livro.extrair` o que sempre pediu."""
    servico = ServicoFalso()
    rodada.medir_paginas([_pagina_do_manifesto(tmp_path)], servico, OCRFalso())
    chamada = espiao.chamadas[-1]
    assert chamada["fusao"] == "palavra" and chamada["diagramas"] == "recorte"
    assert chamada["camada"] == "nunca" and chamada["dpi"] == 300
    assert chamada["lex"] is None and chamada["probabilidade"] is None
    assert chamada["candidatas"] == servico.candidatas
    assert chamada["coordenadas"] is False and chamada["coletor"] is None
    assert chamada["paginas"] == [0]


def test_lexico_da_regua_sem_lista_do_usuario(monkeypatch):
    """O léxico da régua é o congelado: `carregar(caminho_usuario=None)`, com os SHA."""
    from core import lexico

    pedidos = []
    original = lexico.carregar

    def carregar(*args, **kwargs):
        pedidos.append((args, kwargs))
        return original(*args, **kwargs)
    monkeypatch.setattr(lexico, "carregar", carregar)
    lex, identidade = rodada._lexico_da_regua()
    assert pedidos == [((), {"caminho_usuario": None})]
    assert not lex.do_usuario
    assert identidade["sha256_palavras"] == rodada._sha256_de_arquivo(lexico.CAMINHO_PADRAO)
    assert identidade["sha256_nomes"] == rodada._sha256_de_arquivo(lexico.CAMINHO_NOMES)


def test_construir_parser():
    """Os dois scripts dão o parser sem rodar nada, com as opções da ME-00a."""
    import ab_ocr_livro
    import rodada_do_corpus

    args = rodada_do_corpus.construir_parser().parse_args([])
    assert (args.com_lexico, args.camada, args.gravar_predicoes) == (False, "nunca", False)
    assert args.comparar_com is None and args.linha is None and args.livro is None
    assert args.rodadas is None

    args = rodada_do_corpus.construir_parser().parse_args(
        ["--com-lexico", "--camada", "auto", "--gravar-predicoes", "--linha", "conserto",
         "--comparar-com", "a.json", "--comparar-com", "b.json",
         "--livro", "x.pdf", "--paginas", "3", "10-12"])
    assert args.com_lexico and args.camada == "auto" and args.gravar_predicoes
    assert args.linha == "conserto"
    assert args.comparar_com == [Path("a.json"), Path("b.json")]
    assert args.paginas == [[3], [10, 11, 12]]
    with pytest.raises(SystemExit):
        rodada_do_corpus.construir_parser().parse_args(["--linha", "outra"])
    with pytest.raises(SystemExit):
        rodada_do_corpus.construir_parser().parse_args(["--paginas", "5-2"])

    args = ab_ocr_livro.construir_parser().parse_args(
        ["livro.pdf", "--com-lexico", "--camada", "auto", "--gravar-predicoes"])
    assert args.pdf == Path("livro.pdf") and args.com_lexico and args.camada == "auto"
    assert ab_ocr_livro.construir_parser().parse_args(["livro.pdf"]).camada == "nunca"


# ----------------------------------------------------------------------
# M-25: predições e versões, sem sobrescrever, fora do git
# ----------------------------------------------------------------------

@pytest.fixture
def rodada_falsa(tmp_path, monkeypatch, espiao, sem_tesseract):
    """A rodada do corpus com manifesto, serviços e leitor falsos, gravando em `tmp_path`."""
    import rodada_do_corpus

    pagina = _pagina_do_manifesto(tmp_path)
    manifesto = tmp_path / "manifesto.json"
    manifesto.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(rodada_do_corpus, "identidade_do_manifesto",
                        lambda _c: {"corpus_sha256": "abc"})
    monkeypatch.setattr(rodada_do_corpus, "paginas_do_manifesto", lambda _c: [pagina])
    monkeypatch.setattr(rodada_do_corpus, "_servicos", lambda: (ServicoFalso(), OCRFalso()))
    pasta = tmp_path / "rodadas"

    def rodar(*extra, agora="2026-12-04 10:00:00"):
        import datetime
        monkeypatch.setattr(rodada_do_corpus, "_agora",
                            lambda: datetime.datetime.fromisoformat(agora))
        return rodada_do_corpus.main(["--manifesto", str(manifesto),
                                      "--rodadas", str(pasta), *extra])
    rodar.pasta = pasta
    return rodar


def test_predicoes_e_versoes_gravadas(rodada_falsa):
    assert rodada_falsa("--gravar-predicoes") == 0
    destino = rodada_falsa.pasta / "2026-12-04-100000.json"
    gravada = json.loads(destino.read_text(encoding="utf-8"))
    predicoes = rodada_falsa.pasta / "2026-12-04-100000.predicoes.jsonl"
    linhas = [json.loads(linha) for linha in predicoes.read_text(encoding="utf-8").splitlines()]
    assert linhas == [{"id": "p1", "documento": "doc", "page_index": 1, "texto": "texto 0",
                       "falha": "", "leitura": "imagem", "motor_indisponivel": ""}]
    import hashlib
    assert gravada["predicoes"] == {
        "arquivo": predicoes.name,
        "sha256": hashlib.sha256(predicoes.read_bytes()).hexdigest()}
    versoes = gravada["versoes"]
    assert set(versoes) >= {"tesseract", "python", "torch", "pymupdf", "pesos", "commit"}
    # Sem Tesseract, as versões dele saem `None`, e a rodada não cai (M-25).
    assert versoes["tesseract"]["tessdata"] is None
    assert versoes["python"]["executavel"] == sys.executable
    assert gravada["config"]["camada"] == "nunca" and gravada["config"]["lexico"] is None
    assert gravada["paginas"][0]["falha"] == "" and gravada["paginas"][0]["leitura"] == "imagem"
    # O JSON versionado não leva o texto da página.
    assert "texto 0" not in destino.read_text(encoding="utf-8")


def test_nao_sobrescreve(rodada_falsa):
    assert rodada_falsa() == 0
    destino = rodada_falsa.pasta / "2026-12-04-100000.json"
    antes = destino.read_bytes()
    with pytest.raises(FileExistsError):
        rodada_falsa()
    assert destino.read_bytes() == antes
    # Um segundo depois é outra rodada: o nome tem segundos (eram minutos).
    assert rodada_falsa(agora="2026-12-04 10:00:01") == 0
    assert (rodada_falsa.pasta / "2026-12-04-100001.json").exists()


def _ignorado(caminho: str) -> bool:
    """O `.gitignore` do projeto ignora este caminho? (Sem `git`: a suíte roda também
    numa exportação limpa do `HEAD`.) Só os padrões sem barra, que valem em qualquer
    pasta, e os com barra pelo caminho inteiro — os que este teste precisa."""
    for linha in (RAIZ / ".gitignore").read_text(encoding="utf-8").splitlines():
        padrao = linha.strip()
        if not padrao or padrao.startswith(("#", "!")):
            continue
        if "/" not in padrao.rstrip("/"):
            if fnmatch.fnmatch(Path(caminho).name, padrao):
                return True
        elif fnmatch.fnmatch(caminho, padrao.lstrip("/")):
            return True
    return False


def test_predicoes_fora_do_git(rodada_falsa):
    """As predições são texto de livro: o `.gitignore` as tira, e a última rodada não as lê."""
    import rodada_do_corpus

    assert _ignorado("benchmarks/rodadas/2026-12-04-100000.predicoes.jsonl")
    assert _ignorado("benchmarks/rodadas/livros/Dvoretsky-2026-12-04-100000.predicoes.jsonl")
    assert not _ignorado("benchmarks/rodadas/2026-12-04-100000.json")
    assert rodada_falsa("--gravar-predicoes") == 0
    ultima = rodada_do_corpus._ultima_rodada_com_caminho(rodada_falsa.pasta)
    assert ultima[0].name == "2026-12-04-100000.json"


def test_identidade_das_predicoes(rodada_falsa):
    """Duas execuções do mesmo leitor dão os mesmos bytes (o que a L-02 compara)."""
    rodada_falsa("--gravar-predicoes")
    rodada_falsa("--gravar-predicoes", agora="2026-12-04 10:00:05")
    um = (rodada_falsa.pasta / "2026-12-04-100000.predicoes.jsonl").read_bytes()
    dois = (rodada_falsa.pasta / "2026-12-04-100005.predicoes.jsonl").read_bytes()
    assert um == dois and b"\r\n" not in um


# ----------------------------------------------------------------------
# L-01: a "sem piora" em contagem, nas duas linhas
# ----------------------------------------------------------------------

def _medida(id_: str, erros: float) -> dict:
    return {"id": id_, "metricas": {"total": {"erros_de_caractere": erros, "cer": 0.0}}}


def test_l01_conserto_e_melhoria():
    antes = {"a": 10, "b": 5, "c": 3}
    # +1 em duas páginas: o conserto aceita (total +2), a melhoria não.
    agora = [_medida("a", 11), _medida("b", 6), _medida("c", 3)]
    assert rodada.pioras_em_contagem(agora, antes, "conserto") == []
    assert rodada.pioras_em_contagem(agora, antes, "melhoria") == [
        "total: 18 → 20 erros (+2; o teto da linha de melhoria é 0)"]
    # Uma página com +2 reprova nas duas, mesmo com o total caindo.
    agora = [_medida("a", 12), _medida("b", 1), _medida("c", 3)]
    for classe in ("conserto", "melhoria"):
        assert rodada.pioras_em_contagem(agora, antes, classe) == [
            "a: 10 → 12 erros (+2; o teto por página é 1)"]
    # Página nova não piora; página sem métrica não conta.
    assert rodada.pioras_em_contagem(
        [_medida("nova", 99), {"id": "a", "metricas": None}], antes, "melhoria") == []
    with pytest.raises(ValueError):
        rodada.pioras_em_contagem([], antes, "outra")


def test_l01_pela_rodada_contra_duas_bases(rodada_falsa):
    """`--linha` compara em erros contra cada `--comparar-com`, e sai ≠ 0 na piora."""
    pasta = rodada_falsa.pasta
    pasta.mkdir(parents=True)

    def base(nome, erros, **config):
        caminho = pasta.parent / nome
        caminho.write_text(json.dumps({
            "corpus": {"corpus_sha256": "abc"}, "config": {"dpi": 300, **config},
            "paginas": [{"id": "p1", "metricas": {"total": {
                "erros_de_caractere": erros, "cer": 0.0}}}]}), encoding="utf-8")
        return str(caminho)
    # A página falsa sai sem erro nenhum (referência = predição): nada piora.
    assert rodada_falsa("--linha", "melhoria", "--comparar-com", base("a.json", 0),
                        "--comparar-com", base("b.json", 3)) == 0
    gravada = json.loads(next(pasta.glob("*.json")).read_text(encoding="utf-8"))
    assert [b["matched_pages"] for b in gravada["comparison"]["bases"]] == [1, 1]
    assert gravada["comparison"]["linha"] == "melhoria"
    # Base medida com léxico não compara com rodada sem ele.
    with pytest.raises(ValueError, match="outra configuração"):
        rodada_falsa("--linha", "conserto",
                     "--comparar-com", base("c.json", 0, lexico={"sha256_palavras": "x"}),
                     agora="2026-12-04 10:00:09")


def test_l01_reprova_a_piora(rodada_falsa, espiao):
    pasta = rodada_falsa.pasta
    pasta.mkdir(parents=True)
    espiao.textos = {0: "texto errado demais"}
    caminho = pasta.parent / "base.json"
    caminho.write_text(json.dumps({
        "corpus": {"corpus_sha256": "abc"}, "config": {"dpi": 300},
        "paginas": [{"id": "p1", "metricas": {"total": {
            "erros_de_caractere": 0, "cer": 0.0}}}]}), encoding="utf-8")
    assert rodada_falsa("--linha", "conserto", "--comparar-com", str(caminho)) == 1
    gravada = json.loads(next(pasta.glob("*.json")).read_text(encoding="utf-8"))
    assert gravada["quality_gate"]["passed"] is False
    assert any("o teto por página é 1" in f for f in gravada["quality_gate"]["failures"])


# ----------------------------------------------------------------------
# M-78: um PDF sem referência
# ----------------------------------------------------------------------

def test_livro_sem_referencia(tmp_path, monkeypatch, espiao, sem_tesseract):
    import fitz

    import rodada_do_corpus

    pdf = tmp_path / "Livro Sem Referencia.pdf"
    with fitz.open() as doc:
        for _ in range(4):
            doc.new_page()
        doc.save(str(pdf))
    monkeypatch.setattr(rodada_do_corpus, "_servicos", lambda: (ServicoFalso(), OCRFalso()))
    pasta = tmp_path / "rodadas"
    assert rodada_do_corpus.main(["--rodadas", str(pasta), "--livro", str(pdf),
                                  "--camada", "auto", "--gravar-predicoes",
                                  "--paginas", "2-3"]) == 0
    chamada = espiao.chamadas[-1]
    assert chamada["paginas"] == [1, 2] and chamada["camada"] == "auto"
    (destino,) = (pasta / "livros").glob("*.json")
    gravada = json.loads(destino.read_text(encoding="utf-8"))
    assert gravada["livro"]["paginas"] == [2, 3]
    assert [p["pagina"] for p in gravada["paginas"]] == [2, 3]
    # A página em branco não tem camada: o veredito diz por quê.
    assert all(p["camada"]["aceita"] is False and p["camada"]["motivo"]
               for p in gravada["paginas"])
    predicoes = destino.with_name(destino.stem + ".predicoes.jsonl")
    textos = [json.loads(linha)["texto"]
              for linha in predicoes.read_text(encoding="utf-8").splitlines()]
    assert textos == ["texto 1", "texto 2"]
    assert "texto 1" not in destino.read_text(encoding="utf-8")
    # A rodada do corpus não confunde o livro com uma rodada: ele mora numa subpasta.
    assert rodada_do_corpus._ultima_rodada_com_caminho(pasta) is None


def test_livro_com_falha_sai_diferente_de_zero(tmp_path, monkeypatch, espiao, sem_tesseract):
    """Página com `falha` tira a identidade (L-02): a rodada do livro diz e sai ≠ 0."""
    import fitz

    import rodada_do_corpus

    pdf = tmp_path / "livro.pdf"
    with fitz.open() as doc:
        doc.new_page()
        doc.save(str(pdf))
    espiao.falha = "o Tesseract não respondeu"
    monkeypatch.setattr(rodada_do_corpus, "_servicos", lambda: (ServicoFalso(), OCRFalso()))
    assert rodada_do_corpus.main(["--rodadas", str(tmp_path / "r"), "--livro", str(pdf)]) == 1


# ----------------------------------------------------------------------
# config.paths: a pasta das rodadas e o AbbyChessCraft
# ----------------------------------------------------------------------

def test_pasta_das_rodadas_e_do_abby(monkeypatch, tmp_path):
    from config import paths

    # A suíte inteira grava longe do `benchmarks/rodadas/` versionado.
    assert os.environ.get("PYBOXEDITOR_RODADAS_DIR")
    assert paths.pasta_das_rodadas() != paths.projeto_dir() / "benchmarks" / "rodadas"
    monkeypatch.delenv("PYBOXEDITOR_RODADAS_DIR")
    monkeypatch.chdir(tmp_path)
    assert paths.pasta_das_rodadas() == paths.projeto_dir() / "benchmarks" / "rodadas"
    monkeypatch.setenv("PYBOXEDITOR_RODADAS_DIR", str(tmp_path / "r"))
    assert paths.pasta_das_rodadas() == tmp_path / "r"

    monkeypatch.delenv("PYBOXEDITOR_ABBY_DIR", raising=False)
    assert paths.repositorio_do_abbychesscraft() == paths.projeto_dir().parent / "AbbyChessCraft"
    monkeypatch.setenv("PYBOXEDITOR_ABBY_DIR", str(tmp_path / "abby"))
    assert paths.repositorio_do_abbychesscraft() == tmp_path / "abby"


# ----------------------------------------------------------------------
# M-84: as variantes de leitura
# ----------------------------------------------------------------------

def test_variantes_padrao_e_hoje(tmp_path):
    """O padrão de cada variante é a leitura de hoje, e a variante sem fase é recusada."""
    from core.editorial_legacy import (ConfigTesseract, OpcoesDeLeitura, VariantesDeLeitura,
                                       _variantes_de_texto)

    padrao = VariantesDeLeitura()
    assert padrao.padrao and padrao.diferentes() == []
    assert OpcoesDeLeitura().variantes == padrao
    assert OpcoesDeLeitura().kwargs()["variantes"] == padrao
    assert padrao.identidade()["tesseract"] == {"dpi": None, "tessdata": "fast",
                                                "sauvola_na_trama": False, "user_words": None}
    pedida = _variantes_de_texto(["crivo=true", "tesseract.dpi=400", "trama=densidade"])
    assert pedida == VariantesDeLeitura(crivo=True, trama="densidade",
                                        tesseract=ConfigTesseract(dpi=400))
    assert pedida.diferentes() == ["tesseract.dpi=400", "trama='densidade'", "crivo=True"]
    with pytest.raises(ValueError):
        VariantesDeLeitura(trama="outra")
    with pytest.raises(ValueError):
        _variantes_de_texto(["nao_existe=1"])
    # `livro.extrair` recusa a variante que nenhuma fase implementou, antes de ler.
    pdf = tmp_path / "livro.pdf"
    pdf.write_bytes(b"%PDF-1.4")
    with pytest.raises(NotImplementedError, match="crivo=True"):
        livro.extrair(str(pdf), _classificar, variantes=VariantesDeLeitura(crivo=True))


def test_identidade_na_chave_do_cache():
    """A identidade das variantes entra na chave do cache da fachada; a de hoje não muda a
    chave, e o cache que existe continua valendo."""
    from core.editorial_legacy import OpcoesDeLeitura, VariantesDeLeitura, pipeline_de_producao
    from core.editorial_pipeline import PIPELINE_VERSION, ProcessOptions

    hoje, _ = pipeline_de_producao(ServicoFalso(), OCRFalso(), OpcoesDeLeitura())
    assert hoje.pipeline_version == PIPELINE_VERSION
    crivo, _ = pipeline_de_producao(ServicoFalso(), OCRFalso(),
                                    OpcoesDeLeitura(variantes=VariantesDeLeitura(crivo=True)))
    outra, _ = pipeline_de_producao(ServicoFalso(), OCRFalso(), OpcoesDeLeitura(
        variantes=VariantesDeLeitura(crivo=True, homografia=True)))
    opcoes = ProcessOptions(use_cache=False)
    chaves = {p.pipeline_version: opcoes.cache_key(p.pipeline_version)["code_version"]
              for p in (hoje, crivo, outra)}
    assert len(set(chaves.values())) == 3


def test_medida_sem_cache():
    """Todo `ProcessOptions` dos scripts de medida desliga o cache (M-84): o B não pode
    receber o resultado gravado do A. Regra sobre os arquivos inteiros, pelo AST."""
    import ast

    arquivos = sorted((RAIZ / "scripts" / "medidas").glob("*.py"))
    arquivos += [RAIZ / "scripts" / "fila_de_suspeitas.py"]
    sem = []
    for arquivo in arquivos:
        arvore = ast.parse(arquivo.read_text(encoding="utf-8"))
        for no in ast.walk(arvore):
            if (isinstance(no, ast.Call) and getattr(no.func, "id", None) == "ProcessOptions"
                    and not any(k.arg == "use_cache" and isinstance(k.value, ast.Constant)
                                and k.value.value is False for k in no.keywords)):
                sem.append(f"{arquivo.name}:{no.lineno}")
    assert not sem, sem


def test_disjuntor_invalida_o_par(rodada_falsa, monkeypatch):
    """Se o disjuntor do Tesseract disparou, a rodada dependeu do relógio: grava, e sai ≠ 0."""
    def extrair(caminho, classificar, *, paginas=None, **_kwargs):
        return [PaginaExtraida(numero=n, blocos=[Paragrafo("texto 0")],
                               motor_indisponivel="o Tesseract não respondeu em 2 páginas "
                                                  "seguidas; " + livro._DESLIGADO_PELO_DISJUNTOR)
                for n in paginas]
    monkeypatch.setattr(livro, "extrair", extrair)
    assert rodada_falsa() == 1
    gravada = json.loads(next(rodada_falsa.pasta.glob("*.json")).read_text(encoding="utf-8"))
    assert gravada["disjuntor_disparou"] is True
    assert gravada["paginas"][0]["disjuntor"] is True
    assert "o disjuntor do Tesseract disparou: o par não vale" in gravada["quality_gate"]["failures"]
    assert gravada["config"]["variantes"]["crivo"] is False


# ----------------------------------------------------------------------
# M-02, M-05, M-06: a fração da cadeia, o NAG-F1 sem dobra, o FEN por IoU
# ----------------------------------------------------------------------

def test_fracao_da_cadeia():
    """A prosa que ficou com a cadeia, em caracteres e por motivo, e a prosa que caiu em
    linha de notação (essa nunca chega ao Tesseract)."""
    lida = PaginaExtraida(numero=0, roteamento=[
        {"dominio": "prose", "fonte": "fusao", "texto": "White wins easily"},
        {"dominio": "prose", "fonte": "glyph", "texto": "the rook"},
        {"dominio": "notation", "fonte": "glyph", "texto": "1.e4 e5 here"},
    ])
    conta = rodada._fracao_da_cadeia(lida, "White wins easily the rook 1.e4 e5 there")
    # `the rook` (7) pela cadeia sem registro; `here` (4) numa linha de notação, também.
    assert conta["por_motivo"] == {"sem_registro_compativel": 7, "dominio_notation": 4}
    assert conta["da_cadeia"] == 11
    # Pela referência alinhada: `there` caiu na linha que o domínio chamou notação.
    assert conta["prosa_em_linha_de_notacao"] == 5
    assert conta["prosa_da_referencia"] == len("Whitewinseasilytherookthere")
    assert conta["fracao"] == pytest.approx(16 / 27)


def _regua():
    from scripts.medidas import tokens_da_regua
    return tokens_da_regua


def test_nag_f1_sem_dobra():
    """`±` e `⩲` são códigos diferentes (sem a dobra do CER); `+-` e `+–` são a mesma
    grafia; `†` e `+` são xeque, e xeque não é NAG."""
    conta = _regua().nag_f1("1.e4± e5 2.d4+- d5 3.Qh5† Ke7", "1.e4⩲ e5 2.d4+– d5 3.Qh5+ Ke7")
    por = conta["por_codigo"]
    assert por["16"] == {"tp": 0, "fp": 0, "fn": 1, "f1": 0.0}
    assert por["14"] == {"tp": 0, "fp": 1, "fn": 0, "f1": 0.0}
    assert por["18"]["tp"] == 1 and por["18"]["f1"] == 1.0
    assert set(por) == {"14", "16", "18"}
    assert conta["total"]["tp"] == 1 and conta["regua"] == _regua().sha256_da_regua()


def test_nag_colado_contra_separado():
    """`Rxe4+–` na referência e `Rxe4 +–` na leitura são o mesmo NAG no mesmo lance."""
    conta = _regua().nag_f1("18.Rxe4+– and wins", "18.Rxe4 +– and wins")
    assert conta["por_codigo"] == {"18": {"tp": 1, "fp": 0, "fn": 0, "f1": 1.0}}


def test_exclamacao_de_prosa_nao_conta():
    """Os 40 `!` das referências são quase todos pontuação: só conta o NAG preso a lance."""
    conta = _regua().nag_f1("What a move! 12.Nf5! wins.", "What a move 12.Nf5! wins!")
    assert conta["por_codigo"] == {"1": {"tp": 1, "fp": 0, "fn": 0, "f1": 1.0}}


def test_fen_casado_por_iou_fora_de_ordem():
    """Os diagramas se casam pela caixa, e não pela ordem: a leitura com as figuras
    trocadas de lugar acerta as duas, e a figura que não sobrepõe nenhuma não casa."""
    a = "8/8/8/8/8/8/8/K6k w - - 0 1"
    b = "8/8/8/8/8/8/8/k6K b - - 0 1"
    referencia = [{"fen": a, "caixa": [50, 100, 250, 300]},
                  {"fen": b, "caixa": [300, 100, 500, 300]}]
    predicao = [{"fen": b.replace(" b ", " w "), "caixa": [302, 98, 498, 301]},
                {"fen": a, "caixa": [48, 102, 251, 299]},
                {"fen": a, "caixa": [50, 600, 250, 800]}]
    conta = rodada._casar_diagramas(referencia, predicao)
    assert conta["casados"] == 2
    assert conta["posicao_exata"] == 2 and conta["fen_exato"] == 1
    assert [(p["referencia"], p["predicao"]) for p in conta["pares"]] == [(0, 1), (1, 0)]
    # Na medida da página, só quando a referência tem a caixa.
    medida = rodada._medir_referencia({"text": "x", "diagrams": referencia},
                                      {"text": "x", "diagrams": predicao}, "p1")
    assert medida["semantica"]["diagramas_por_iou"]["fen_exato"] == 1


def test_predicao_leva_a_caixa_em_pontos():
    from core.pagina import Figura

    pagina = PaginaExtraida(numero=0, dpi=300, blocos=[
        Figura(b"", 10, 10, fen="8/8/8/8/8/8/8/K6k w - - 0 1", caixa=(300, 600, 900, 1200))])
    (diagrama,) = rodada._predicao_estruturada(pagina)["diagrams"]
    assert diagrama["caixa"] == [72.0, 144.0, 216.0, 288.0]


def test_base_escolhida_e_do_mesmo_corpus(tmp_path):
    """Sem `--comparar-com`, a base é a rodada mais recente do mesmo corpus: a de um
    manifesto anterior não serve, e não derruba a rodada."""
    import rodada_do_corpus

    for nome, corpus in (("2026-12-01-100000", "novo"), ("2026-12-02-100000", "velho")):
        (tmp_path / f"{nome}.json").write_text(
            json.dumps({"corpus": {"corpus_sha256": corpus}}), encoding="utf-8")
    caminho, _rodada = rodada_do_corpus._ultima_rodada_com_caminho(tmp_path, "novo")
    assert caminho.name == "2026-12-01-100000.json"
    assert rodada_do_corpus._ultima_rodada_com_caminho(tmp_path, "outro") is None
    assert rodada_do_corpus._ultima_rodada_com_caminho(tmp_path)[0].name ==         "2026-12-02-100000.json"
