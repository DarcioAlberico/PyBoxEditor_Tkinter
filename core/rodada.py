"""A medida do corpus de referência, sem o script em volta (PD-23).

O que está aqui é o miolo de `scripts/rodada_do_corpus.py`: ler o manifesto,
rodar o leitor de produção — `livro.extrair` com fusão por palavra, o mesmo de
"Exportar Livro" — em cada página com referência humana, e medir CER e WER de
prosa e notação. O script continua sendo quem grava a rodada, compara com a
anterior e aplica o portão de qualidade; ele importa daqui.

**Por que saiu do script.** O treino da rede de glifos precisa desta medida para
decidir se o peso que acabou de gravar pode ficar no lugar do anterior
(`core/portao_do_modelo.py`), e o núcleo não importa script. O retreino de
2026-11-09 mostrou o custo de não medir: validação de 99,7% no split e, no
corpus, a notação com o dobro de erro (0,97% → 1,99%), em produção sem ninguém
saber.

`medir_paginas` recebe o serviço de glifos pronto, e não o carrega: é assim que
o portão mede dois pesos diferentes no mesmo processo.

**A régua do motor de estrutura (ME-00a, `docs/ROADMAP_MOTOR_DE_ESTRUTURA.md`).** Desde
ela, a rodada lê com os leitores **da exportação** (`ExtratorDeLivro._leitores` e
`OpcoesDeLeitura.kwargs`), e não com uma cópia montada aqui; o léxico e a camada do PDF
entram por opção (`lex`, `probabilidade`, `camada`), com o padrão de antes; o léxico da
régua é o **congelado** (`_lexico_da_regua`), nunca o da sessão da janela; as predições e
as versões de tudo que decide a leitura podem ser gravadas (`predicoes`, `_versoes`); a
"sem piora" se conta em erros de caractere (`pioras_em_contagem`, a L-01 da spec); e um
PDF sem referência se lê inteiro ou num intervalo (`_ler_livro`, a M-78), para a
identidade byte a byte onde o corpus não alcança.
"""

from __future__ import annotations

import hashlib
import importlib.metadata
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable, Mapping, Optional, Sequence

from core import familias_de_pagina
from core.ocr_ab import medir_por_dominio
from core.ocr_benchmark import medir_pagina
from core.log import logger
from core.ocr_corpus import carregar_manifesto

log = logger(__name__)


def _leitor_memorizado(leitor):
    """O Tesseract roda uma vez por imagem, e não uma vez por medição."""
    memoria: dict = {}

    def ler(imagem):
        chave = hashlib.sha1(imagem.tobytes()).hexdigest()
        if chave not in memoria:
            memoria[chave] = leitor(imagem)
        return memoria[chave]
    return ler


def _ler_referencia(caminho: Path) -> dict[str, Any]:
    """Lê referência textual legada ou referência estruturada JSON.

    O formato `.txt` continua sendo o contrato do corpus atual. Uma referência
    `.json` pode acrescentar `notation`, `diagrams` e `regions` sem obrigar
    corpus antigos a inventar metadados que ainda não foram anotados.
    """
    conteudo = caminho.read_text(encoding="utf-8")
    if caminho.suffix.casefold() != ".json":
        return {"text": conteudo}
    valor = json.loads(conteudo)
    if not isinstance(valor, Mapping):
        raise ValueError(f"referência estruturada deve ser objeto: {caminho}")
    return dict(valor)


def _predicao_estruturada(pagina: Any) -> dict[str, Any]:
    """Projeta `PaginaExtraida` para os domínios semânticos do benchmark."""
    from core import livro

    predicao: dict[str, Any] = {"text": str(pagina.texto)}
    notacao = [str(registro.get("texto", ""))
               for registro in getattr(pagina, "roteamento", ())
               if str(registro.get("dominio", "")) == "notation"
               and str(registro.get("texto", ""))]
    if notacao:
        predicao["notation"] = notacao

    figuras = [bloco for bloco in getattr(pagina, "blocos", ())
               if isinstance(bloco, livro.Figura)]
    if figuras:
        # Figura sem FEN é uma hipótese de diagrama ainda não resolvida; ela
        # permanece na contagem e falha legalidade, em vez de desaparecer.
        # A caixa vai em pontos do PDF (M-06): é a unidade da referência, e a da
        # `Figura` é o pixel da página lida, que depende do dpi.
        dpi = int(getattr(pagina, "dpi", 0) or 0)
        predicao["diagrams"] = [
            {"fen": str(figura.fen or ""),
             **({"caixa": [round(v * 72.0 / dpi, 2) for v in figura.caixa]}
                if getattr(figura, "caixa", None) and dpi else {})}
            for figura in figuras]

    tipos = []
    for bloco in getattr(pagina, "blocos", ()):
        if isinstance(bloco, livro.Figura):
            tipo = "diagram"
        elif isinstance(bloco, livro.Tabela):
            tipo = "table"
        elif isinstance(bloco, livro.Paragrafo):
            tipo = "paragraph"
        else:
            tipo = "unknown"
        tipos.append({"type": tipo})
    if tipos:
        predicao["regions"] = tipos
    return predicao


def _medir_referencia(referencia: Mapping[str, Any],
                      predicao: Mapping[str, Any], page_id: str) -> dict[str, Any]:
    """Calcula CER/WER legado e métricas semânticas na mesma página."""
    referencia_texto = str(referencia.get("text", ""))
    predicao_texto = str(predicao.get("text", ""))
    metricas = medir_por_dominio(referencia_texto, predicao_texto)
    estruturadas = medir_pagina(page_id, referencia, predicao).to_dict()
    semantica = {nome: estruturadas[nome]
                 for nome in ("diagrams", "notation", "layout")
                 if nome in estruturadas}
    diagramas_da_referencia = referencia.get("diagrams") or []
    if any(isinstance(d, Mapping) and d.get("caixa") for d in diagramas_da_referencia):
        semantica["diagramas_por_iou"] = _casar_diagramas(
            diagramas_da_referencia, predicao.get("diagrams") or [])
    return {"text": referencia_texto, "metricas": metricas,
            "semantica": semantica}


#: A sobreposição mínima entre a caixa da referência e a da predição para as duas serem
#: o mesmo diagrama (M-06).
_IOU_MINIMO_DO_DIAGRAMA = 0.5


def _iou(a: Sequence[float], b: Sequence[float]) -> float:
    """A interseção sobre a união de duas caixas `(x0, y0, x1, y1)`."""
    x0, y0 = max(a[0], b[0]), max(a[1], b[1])
    x1, y1 = min(a[2], b[2]), min(a[3], b[3])
    inter = max(0.0, x1 - x0) * max(0.0, y1 - y0)
    uniao = ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter)
    return inter / uniao if uniao > 0 else 0.0


def _casar_diagramas(referencia: Sequence[Mapping], predicao: Sequence[Mapping]) -> dict:
    """A posição exata e o FEN exato, com os diagramas casados por IoU, e não por ordem.

    `medir_diagramas` casa o primeiro da referência com o primeiro da predição; uma
    figura a mais ou fora de ordem desalinha todas as seguintes. Aqui cada par sai da
    maior sobreposição de caixa (pontos do PDF), um a um, com `_IOU_MINIMO_DO_DIAGRAMA`.
    **Posição exata** são as 64 casas iguais; **FEN exato**, a posição e o lado.
    """
    candidatos = sorted(
        ((_iou(r["caixa"], p["caixa"]), i, j)
         for i, r in enumerate(referencia) if r.get("caixa")
         for j, p in enumerate(predicao) if p.get("caixa")),
        reverse=True)
    usados_r: set = set()
    usados_p: set = set()
    pares = []
    for iou, i, j in candidatos:
        if iou < _IOU_MINIMO_DO_DIAGRAMA or i in usados_r or j in usados_p:
            continue
        usados_r.add(i)
        usados_p.add(j)
        pares.append((i, j, iou))
    posicao = fen = 0
    for i, j, _iou_do_par in pares:
        lido = str(predicao[j].get("fen") or "").split()
        certo = str(referencia[i].get("fen") or "").split()
        if lido and certo and lido[0] == certo[0]:
            posicao += 1
            if len(lido) > 1 and len(certo) > 1 and lido[1] == certo[1]:
                fen += 1
    return {"referencia": len(referencia), "predicao": len(predicao), "casados": len(pares),
            "posicao_exata": posicao, "fen_exato": fen,
            "pares": [{"referencia": i, "predicao": j, "iou": round(v, 3)}
                      for i, j, v in sorted(pares)]}


def _fracao_da_cadeia(lida: Any, referencia_texto: str) -> dict[str, Any]:
    """Quanto da prosa da página ficou com a cadeia própria, e por quê (M-02).

    Duas contas, em **caracteres** (sem espaço): (1) a prosa das linhas que saíram da
    cadeia (`fonte == "glyph"`), pelo motivo — `dominio_notation` (a linha só de lances
    nem chama o motor), `sem_registro_compativel` (o motor leu e a linha não casou, ou não
    leu); (2) pela referência alinhada, a prosa que caiu em linha que `_dominio_da_linha`
    chamou `notation` — essa nunca chega ao Tesseract. Rotear pela função do motor só se
    propõe se (1) + (2) passar de 1% da prosa da referência: a função sai do texto já
    lido, e rotear por ela seria circular.

    O que é prosa sai do domínio da régua (`ocr_ab._dominio_do_token`, congelado na ME-11a),
    e não da gramática da leitura: a conta é régua, e não muda quando a M-52 trocar a gramática.
    """
    from core.ocr_ab import _dominio_do_token, alinhar_tokens

    def e_token_de_notacao(token: str) -> bool:
        return _dominio_do_token(token) == "notation"

    def prosa(texto: str) -> int:
        return sum(len(t) for t in str(texto).split() if not e_token_de_notacao(t))

    por_motivo: dict[str, int] = {}
    tokens_previstos: list[tuple[str, str]] = []
    for registro in getattr(lida, "roteamento", ()) or ():
        texto = str(registro.get("texto", "") or "")
        dominio = str(registro.get("dominio", ""))
        tokens_previstos.extend((t, dominio) for t in texto.split())
        if registro.get("fonte") != "glyph" or not texto:
            continue
        motivo = ("dominio_notation" if dominio == "notation"
                  else "sem_registro_compativel")
        chars = prosa(texto)
        if chars:
            por_motivo[motivo] = por_motivo.get(motivo, 0) + chars
    referencia = str(referencia_texto or "").split()
    em_linha_de_notacao = 0
    pares = alinhar_tokens(referencia, [t for t, _d in tokens_previstos])
    j = 0
    for certo, lido in pares:
        if lido is not None:
            dominio = tokens_previstos[j][1]
            j += 1
            if (certo is not None and dominio == "notation"
                    and not e_token_de_notacao(certo)):
                em_linha_de_notacao += len(certo)
    total = prosa(referencia_texto)
    cadeia = sum(por_motivo.values())
    return {"prosa_da_referencia": total, "da_cadeia": cadeia, "por_motivo": por_motivo,
            "prosa_em_linha_de_notacao": em_linha_de_notacao,
            "fracao": (cadeia + em_linha_de_notacao) / total if total else 0.0}


def paginas_do_manifesto(caminho: Path) -> list[dict]:
    """As páginas com referência, já resolvidas em caminhos absolutos.

    Os caminhos do manifesto são relativos a ele (`../PDF/...`), que é o que o
    torna movível junto com a pasta `benchmarks/`.
    """
    dados = json.loads(caminho.read_text(encoding="utf-8"))
    base = caminho.parent
    metadata_manifesto = dados.get("metadata") or {}
    try:
        page_index_base = int(metadata_manifesto.get("page_index_base", 1))
    except (TypeError, ValueError) as erro:
        raise ValueError("metadata.page_index_base deve ser 0 ou 1") from erro
    if page_index_base not in (0, 1):
        raise ValueError("metadata.page_index_base deve ser 0 ou 1")
    saida: list[dict] = []
    for documento in dados.get("documents", []):
        pdf = (base / str(documento.get("source") or "")).resolve()
        for pagina in documento.get("pages", []):
            referencia = pagina.get("reference")
            if not referencia:
                continue
            metadata = pagina.get("metadata") or {}
            dificuldade = str(metadata.get("difficulty", ""))
            declaradas = metadata.get("familias") or ()
            if isinstance(declaradas, str):
                declaradas = (declaradas,)
            declaradas = {str(familia) for familia in declaradas
                          if str(familia) in familias_de_pagina.FAMILIAS}
            familia_da_dificuldade = familias_de_pagina.FAMILIA_DA_DIFICULDADE.get(
                dificuldade)
            if familia_da_dificuldade:
                declaradas.add(familia_da_dificuldade)
            saida.append({
                "documento": str(documento.get("id") or "?"),
                "titulo": str(documento.get("title") or ""),
                "idioma": str(documento.get("language") or "en"),
                "pdf": pdf,
                "id": str(pagina.get("id") or "?"),
                "page_index": int(pagina.get("page_index") or 0),
                "page_index_base": page_index_base,
                "referencia": (base / str(referencia)).resolve(),
                "dificuldade": dificuldade,
                "declaradas": [familia for familia in familias_de_pagina.FAMILIAS
                               if familia in declaradas],
            })
    return saida


def identidade_do_manifesto(caminho: Path) -> dict[str, object]:
    """Valida e descreve o corpus que uma rodada está autorizada a medir.

    A rodada de produção não deve aceitar um manifesto cujo hash ficou
    obsoleto depois da anotação ou materialização de uma página. O resultado
    também carrega essa identidade para que comparações e releases sejam
    auditáveis fora do processo que os gerou.
    """
    manifesto = carregar_manifesto(caminho, validate_paths=True, require_files=True)
    return {
        "schema": manifesto.schema,
        "version": manifesto.version,
        "corpus_sha256": manifesto.corpus_sha256 or manifesto.digest(caminho.parent),
        "page_index_base": int((manifesto.metadata or {}).get("page_index_base", 1)),
        "documents": [document.id for document in manifesto.documents],
    }


def _cer_por_pagina(rodada: dict | None) -> dict[str, float]:
    if not rodada:
        return {}
    return {pagina["id"]: float(pagina["metricas"]["total"]["cer"])
            for pagina in rodada.get("paginas", [])
            if pagina.get("metricas")}


def _totais(paginas: list[dict]) -> dict[str, dict[str, float]]:
    """CER e WER do corpus inteiro, ponderados pelo tamanho de cada página.

    Ponderado, e não média das páginas: a média de páginas faria uma página de
    doze tokens pesar o mesmo que uma de trezentos, e o número que se cita é o
    do livro, não o da página.
    """
    contas = {dominio: {"caracteres": 0.0, "erros_de_caractere": 0.0,
                        "tokens": 0.0, "erros": 0.0}
              for dominio in ("prose", "notation", "total")}
    for pagina in paginas:
        for dominio, valores in (pagina.get("metricas") or {}).items():
            if dominio not in contas:
                continue
            for chave in contas[dominio]:
                contas[dominio][chave] += float(valores.get(chave, 0) or 0)
    for valores in contas.values():
        valores["cer"] = (valores["erros_de_caractere"] / valores["caracteres"]
                          if valores["caracteres"] else 0.0)
        valores["wer"] = (valores["erros"] / valores["tokens"]
                          if valores["tokens"] else 0.0)
    return contas


def pioras(medidas: list[dict], antes: dict[str, float],
           tolerancia: float) -> list[str]:
    """As páginas que pioraram além da tolerância, em frase.

    É o portão desta rodada: mudança em `core/livro.py` se mede aqui antes de
    ser commitada, e uma página que piora derruba a rodada. Página nova — sem
    número anterior — não pode piorar, e por isso não entra.
    """
    saida: list[str] = []
    for medida in medidas:
        contas = medida.get("metricas")
        if not contas:
            continue
        anterior = antes.get(medida["id"])
        atual = float(contas["total"]["cer"])
        if anterior is not None and atual > anterior + tolerancia:
            saida.append(f"{medida['id']}: {anterior * 100:.2f}% → {atual * 100:.2f}%")
    return saida


#: Quanto o total de erros de caractere do corpus pode subir em cada linha da L-01: o
#: conserto tira um defeito e pode custar um pouco de texto; a melhoria, nada.
_TETO_DO_TOTAL = {"conserto": 2, "melhoria": 0}

#: Quantos erros uma página pode ganhar, nas duas linhas.
_TETO_POR_PAGINA = 1


def _erros_por_pagina(rodada: dict | None) -> dict[str, float]:
    """Os erros de caractere de cada página medida da rodada, pelo id."""
    if not rodada:
        return {}
    return {pagina["id"]: float(pagina["metricas"]["total"]["erros_de_caractere"])
            for pagina in rodada.get("paginas", [])
            if pagina.get("metricas")
            and "erros_de_caractere" in (pagina["metricas"].get("total") or {})}


def pioras_em_contagem(medidas: list[dict], antes: Mapping[str, float],
                       classe: str) -> list[str]:
    """A L-01 da spec do motor de estrutura: as pioras de texto, em frase, em **erros**.

    `antes` é o número de erros de caractere de cada página na base
    (`_erros_por_pagina`). Em contagem, e não em CER com tolerância como `pioras`: no
    corpus de quatro páginas, 0,1 ponto de CER numa página de 1.600 caracteres são dois
    erros, e a régua do motor precisa ver um. Nas duas linhas nenhuma página ganha mais
    de `_TETO_POR_PAGINA` erro; o total sobe no máximo `_TETO_DO_TOTAL[classe]` —
    `conserto` (tira um defeito) 2, `melhoria` (inclusive um peso novo) nada. Página sem
    número na base não pode piorar e não entra em conta nenhuma.
    """
    if classe not in _TETO_DO_TOTAL:
        raise ValueError(f"linha da L-01 desconhecida: {classe!r} "
                         f"(use {' ou '.join(_TETO_DO_TOTAL)})")
    falhas: list[str] = []
    total_antes = total_agora = 0.0
    for medida in medidas:
        contas = medida.get("metricas")
        anterior = antes.get(medida.get("id"))
        if not contas or anterior is None:
            continue
        atual = float(contas["total"]["erros_de_caractere"])
        total_antes += anterior
        total_agora += atual
        if atual - anterior > _TETO_POR_PAGINA:
            falhas.append(f"{medida['id']}: {anterior:g} → {atual:g} erros "
                          f"(+{atual - anterior:g}; o teto por página é {_TETO_POR_PAGINA})")
    teto = _TETO_DO_TOTAL[classe]
    if total_agora - total_antes > teto:
        falhas.append(f"total: {total_antes:g} → {total_agora:g} erros "
                      f"(+{total_agora - total_antes:g}; o teto da linha de {classe} é {teto})")
    return falhas


# ----------------------------------------------------------------------
# O léxico da régua e as versões de tudo que decide a leitura (M-01, M-25)
# ----------------------------------------------------------------------

def _sha256_de_arquivo(caminho: Any) -> Optional[str]:
    """O SHA-256 do arquivo, ou `None` se ele não existe ou não abre."""
    try:
        digest = hashlib.sha256()
        with open(caminho, "rb") as arquivo:
            for bloco in iter(lambda: arquivo.read(1 << 20), b""):
                digest.update(bloco)
        return digest.hexdigest()
    except (OSError, TypeError):
        return None


def _lexico_da_regua(idioma: str = "en"):
    """`(léxico, identidade)`: o léxico **congelado** da régua, e os SHA dos dois arquivos.

    É o do idioma do livro (PD-42) sem a lista do usuário — em inglês, o `en.txt.gz` e os nomes
    empacotados; em português, o `pt.hunspell.gz` e os mesmos nomes —, e
    nunca o `lexico_da_sessao` da janela, que soma a lista que o usuário digitou para o
    livro aberto: a régua mediria outra coisa a cada palavra acrescentada.
    """
    from core import lexico

    lex = lexico.carregar_do_idioma(idioma, caminho_usuario=None)
    palavras = lexico.CAMINHO_PT if lex.idioma == "pt" else lexico.CAMINHO_PADRAO
    return lex, {"sha256_palavras": _sha256_de_arquivo(palavras),
                 "sha256_nomes": _sha256_de_arquivo(lexico.CAMINHO_NOMES)}


def _versao_de(pacote: str) -> Optional[str]:
    try:
        return importlib.metadata.version(pacote)
    except importlib.metadata.PackageNotFoundError:
        return None


def _tipo_do_tessdata(tamanho: Optional[int]) -> Optional[str]:
    """`fast`, `best` ou `padrao`, pelo tamanho do `.traineddata` do inglês.

    Os três pacotes oficiais se separam pelo tamanho: o `eng` do `tessdata_fast` tem
    4,1 MB (inteiro, só LSTM), o do `tessdata_best` 15 MB (LSTM em ponto flutuante) e o
    do `tessdata` 23 MB (LSTM inteiro e o motor legado). É estimativa: o registro grava o
    SHA ao lado, e é o SHA que decide se duas medidas usaram o mesmo pacote.
    """
    if tamanho is None:
        return None
    mega = tamanho / 1_000_000
    if mega < 8:
        return "fast"
    if mega < 20:
        return "best"
    return "padrao"


def _versao_do_tesseract(ocr_service: Any, idioma: str) -> dict[str, Any]:
    """A versão do Tesseract, a pasta e o SHA do pacote do idioma, e se é `fast` ou `best`.

    Nada aqui levanta: versão que não se descobre sai `None` (M-25).
    """
    saida: dict[str, Any] = {"versao": None, "tessdata": None, "pacote": None,
                             "sha256": None, "tipo": None}
    try:
        import pytesseract

        from core.services import ocr_service as modulo

        disponivel, versao = ocr_service.tesseract_disponivel(idioma)
        saida["versao"] = versao if disponivel else None
        executavel = pytesseract.pytesseract.tesseract_cmd
        _codigo, lista = modulo._sondar([executavel, "--list-langs"])
        achada = re.search(r'"([^"]+)"', lista)
        if achada:
            pasta = Path(achada.group(1))
            pacote = ocr_service._idioma_tesseract(idioma)
            arquivo = pasta / f"{pacote}.traineddata"
            saida["tessdata"] = str(pasta)
            saida["pacote"] = pacote
            saida["sha256"] = _sha256_de_arquivo(arquivo)
            if arquivo.is_file():
                saida["tipo"] = _tipo_do_tessdata(arquivo.stat().st_size)
    except Exception as erro:  # noqa: BLE001 — versão ausente sai None, nunca exceção
        log.info("rodada: a versão do Tesseract ficou incompleta (%s)", erro)
    return saida


def _commit() -> dict[str, Any]:
    """O commit da árvore medida e se ela tinha mudança sem commit; `None` sem `.git`.

    A exportação limpa do `HEAD` não tem `.git`: lá os dois saem `None`, e a rodada
    segue.
    """
    raiz = Path(__file__).resolve().parents[1]
    saida: dict[str, Any] = {"commit": None, "mudancas_sem_commit": None}
    try:
        feito = subprocess.run(["git", "rev-parse", "HEAD"], cwd=raiz, capture_output=True,
                               text=True, timeout=30)
        if feito.returncode == 0:
            saida["commit"] = feito.stdout.strip() or None
            estado = subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"],
                                    cwd=raiz, capture_output=True, text=True, timeout=60)
            if estado.returncode == 0:
                saida["mudancas_sem_commit"] = bool(estado.stdout.strip())
    except (OSError, subprocess.SubprocessError) as erro:
        log.info("rodada: sem o commit da árvore (%s)", erro)
    return saida


def _versoes(service: Any, ocr_service: Any, idioma: str = "en") -> dict[str, Any]:
    """Tudo que decide a leitura e não está no código: o que a identidade (L-02) compara.

    O Tesseract e o pacote do idioma, o interpretador, o torch, o PyMuPDF, os SHA dos três
    pesos e o commit. Versão ausente sai `None`, nunca exceção (M-25).
    """
    from config.paths import caminhos_dos_pesos

    pesos = caminhos_dos_pesos()
    glifos = getattr(service, "model_path", None) or pesos["glifos"]
    try:
        import torch
        torch_versao: Optional[str] = str(torch.__version__)
        threads: Optional[int] = int(torch.get_num_threads())
    except Exception:  # noqa: BLE001 — sem torch, a versão sai None
        torch_versao, threads = None, None
    return {
        "tesseract": _versao_do_tesseract(ocr_service, idioma),
        "python": {"executavel": sys.executable, "versao": sys.version.split()[0]},
        "torch": torch_versao,
        "torch_threads": threads,
        "pymupdf": _versao_de("PyMuPDF"),
        "pesos": {"glifos": _sha256_de_arquivo(glifos),
                  "diagrama": _sha256_de_arquivo(pesos["diagrama"]),
                  "ocupacao": _sha256_de_arquivo(pesos["ocupacao"])},
        **_commit(),
    }


def _disjuntor_disparou(lida: Any) -> bool:
    """A página saiu sem o Tesseract porque o disjuntor o desligou para o livro (F124)?

    Se disparou, a leitura dependeu do relógio, e a comparação com outra rodada não vale
    (M-84): o disjuntor de uma variante e não o da outra mede o prazo, não a variante.
    """
    from core import livro
    return livro._DESLIGADO_PELO_DISJUNTOR in str(getattr(lida, "motor_indisponivel", "") or "")


def _predicao_gravavel(lida: Any, **chave: Any) -> dict[str, Any]:
    """Uma linha do `.predicoes.jsonl`: a chave da página, o texto e como ele saiu."""
    return {**chave, "texto": str(lida.texto), "falha": str(getattr(lida, "falha", "") or ""),
            "leitura": str(getattr(lida, "leitura", "imagem") or "imagem"),
            "motor_indisponivel": str(getattr(lida, "motor_indisponivel", "") or "")}


def _gravar_predicoes(destino: Path, predicoes: list[dict]) -> str:
    """Grava as predições em JSON Lines, uma página por linha, e devolve o SHA-256.

    Bytes determinísticos — chaves ordenadas, `\\n`, UTF-8 —, porque a identidade (L-02)
    é o diff byte a byte de duas execuções. Recusa sobrescrever (`"x"`).
    """
    corpo = "".join(json.dumps(p, ensure_ascii=False, sort_keys=True) + "\n"
                    for p in predicoes).encode("utf-8")
    with open(destino, "xb") as arquivo:
        arquivo.write(corpo)
    return hashlib.sha256(corpo).hexdigest()


def _opcoes_da_regua(idioma: str, service: Any, *, dpi: int = 300, ensemble: bool = False,
                     geometria: bool = True, camada: str = "nunca", lex: Any = None,
                     probabilidade: Optional[Callable] = None, variantes: Any = None,
                     diagramas: str = "recorte"):
    """As `OpcoesDeLeitura` da régua: as da exportação, com o que a rodada sempre fixou.

    Fusão por palavra e diagrama por recorte, como desde a primeira rodada; o resto tem o
    padrão de `livro.extrair`, e `lex`, `probabilidade`, `camada` e `diagramas` só mudam por
    opção (`diagramas="render"` lê o FEN, M-06).
    """
    from core.editorial_legacy import OpcoesDeLeitura, VariantesDeLeitura

    return OpcoesDeLeitura(
        idioma=idioma, fusao="palavra", diagramas=diagramas,
        candidatas=service.candidatas if geometria else None,
        usar_ensemble=ensemble, dpi=dpi, camada=camada, lex=lex,
        probabilidade=probabilidade, variantes=variantes or VariantesDeLeitura())


def _leitores_da_regua(service: Any, ocr_service: Any, opcoes: Any):
    """`(classificar, ler_pagina, ler_faixa)` da exportação, com o Tesseract memorizado."""
    from core.editorial_legacy import ExtratorDeLivro

    classificar, ler_pagina, ler_faixa = ExtratorDeLivro(
        service, ocr_service, opcoes)._leitores()
    return classificar, _leitor_memorizado(ler_pagina), _leitor_memorizado(ler_faixa)


def _ler_livro(pdf: Path, service: Any, ocr_service: Any, *,
               paginas: Optional[list[int]] = None, idioma: str = "en", dpi: int = 300,
               camada: str = "nunca", lex: Any = None,
               probabilidade: Optional[Callable] = None, geometria: bool = True,
               ensemble: bool = False, variantes: Any = None,
               diagramas: str = "recorte") -> tuple[list[dict], list[dict]]:
    """Um PDF **sem referência**, inteiro ou nas páginas pedidas (base 0) — a M-78.

    Devolve `(medidas, predicoes)`: por página, o veredito da camada
    (`pdf_nativo.avaliar`), por onde ela saiu, a falha e o tamanho e o SHA do texto (o
    JSON versionado não leva texto de livro); e o texto, para o `.predicoes.jsonl`.
    """
    from core import livro, pdf_nativo

    opcoes = _opcoes_da_regua(idioma, service, dpi=dpi, ensemble=ensemble,
                              geometria=geometria, camada=camada, lex=lex,
                              probabilidade=probabilidade, variantes=variantes,
                              diagramas=diagramas)
    classificar, ler_pagina, ler_faixa = _leitores_da_regua(service, ocr_service, opcoes)
    vereditos = pdf_nativo.avaliar(str(pdf), paginas)
    lidas = list(livro.extrair(str(pdf), classificar, paginas=paginas,
                               ler_pagina=ler_pagina, ler_faixa=ler_faixa,
                               **opcoes.kwargs()))
    if len(lidas) != len(vereditos):
        raise RuntimeError(f"o leitor devolveu {len(lidas)} página(s), "
                           f"esperado {len(vereditos)}")
    medidas, predicoes = [], []
    for veredito, lida in zip(vereditos, lidas):
        texto = str(lida.texto)
        medidas.append({
            "pagina": veredito.numero + 1,
            "camada": {"aceita": bool(veredito.aceita), "motivo": str(veredito.motivo)},
            "leitura": str(getattr(lida, "leitura", "imagem") or "imagem"),
            "falha": str(getattr(lida, "falha", "") or ""),
            "disjuntor": _disjuntor_disparou(lida),
            "caracteres": len(texto),
            "sha256_do_texto": hashlib.sha256(texto.encode("utf-8")).hexdigest(),
        })
        predicoes.append(_predicao_gravavel(lida, pagina=veredito.numero + 1))
    return medidas, predicoes


def _sem_pdf(pagina: dict) -> dict:
    return {"id": pagina["id"], "documento": pagina["documento"],
            "page_index": pagina["page_index"],
            "dificuldade": pagina["dificuldade"],
            "familias": list(pagina["declaradas"]),
            "principal": (pagina["declaradas"] or ["prosa"])[0], "metricas": None}


def _medidas_sem_saida(paginas: list[dict], erro: str) -> list[dict]:
    """Mantém a cardinalidade do manifesto quando o leitor falha parcialmente."""
    return [{**_sem_pdf(pagina), "erro": erro}
            for pagina in paginas]


def medir_paginas(paginas: list[dict], service: Any, ocr_service: Any, *,
                  dpi: int = 300, ensemble: bool = False, geometria: bool = True,
                  avisar: Callable[[str], None] | None = None,
                  camada: str = "nunca", lex: Any = None,
                  probabilidade: Optional[Callable] = None,
                  predicoes: Optional[list] = None, variantes: Any = None,
                  diagramas: str = "recorte") -> list[dict]:
    """A medida de cada página do manifesto, na ordem dele.

    `service` é o `LearningService` com o peso a medir já carregado; `ocr_service`,
    o do Tesseract. Página sem PDF ou sem referência volta com `metricas` vazia e
    o motivo em `erro`, e não some: quem compara rodadas precisa saber que ela
    não foi medida, e não que ela não existe.

    Os leitores são os da exportação (`_leitores_da_regua`, M-01); `camada`, `lex` e
    `probabilidade` têm o padrão de `livro.extrair` e só mudam por pedido. Com
    `predicoes`, cada página lida acrescenta ali o texto e como ele saiu (M-25); a
    medida leva a `falha` e a `leitura` de cada página, que não são texto de livro.
    """
    from core import livro

    avisar = avisar or log.info
    medidas: list[dict] = []
    por_pdf: dict[Path, list[dict]] = {}
    for pagina in paginas:
        por_pdf.setdefault(pagina["pdf"], []).append(pagina)

    for pdf, do_pdf in por_pdf.items():
        if not pdf.exists():
            for pagina in do_pdf:
                medidas.append({**_sem_pdf(pagina), "erro": f"PDF ausente: {pdf}"})
            avisar(f"{pdf}: ausente — {len(do_pdf)} página(s) puladas")
            continue
        idioma = do_pdf[0]["idioma"]
        opcoes = _opcoes_da_regua(idioma, service, dpi=dpi, ensemble=ensemble,
                                  geometria=geometria, camada=camada, lex=lex,
                                  probabilidade=probabilidade, variantes=variantes,
                                  diagramas=diagramas)
        classificar, ler, ler_faixa = _leitores_da_regua(service, ocr_service, opcoes)
        numeros = [pagina["page_index"] - pagina["page_index_base"]
                   for pagina in do_pdf]
        lidas = list(livro.extrair(
            str(pdf), classificar, paginas=numeros,
            ler_pagina=ler, ler_faixa=ler_faixa, **opcoes.kwargs()))
        if len(lidas) != len(do_pdf):
            esperado = len(do_pdf)
            medidas.extend(_medidas_sem_saida(
                do_pdf,
                f"leitor retornou {len(lidas)} página(s), esperado {esperado}"))
            continue
        for pagina, lida in zip(do_pdf, lidas):
            if not pagina["referencia"].exists():
                medidas.append({**_sem_pdf(pagina),
                                "erro": f"referência ausente: {pagina['referencia']}"})
                continue
            referencia = _ler_referencia(pagina["referencia"])
            medicao = _medir_referencia(
                referencia, _predicao_estruturada(lida), pagina["id"])
            if predicoes is not None:
                predicoes.append(_predicao_gravavel(
                    lida, id=pagina["id"], documento=pagina["documento"],
                    page_index=pagina["page_index"]))
            medidas.append({
                "id": pagina["id"], "documento": pagina["documento"],
                "page_index": pagina["page_index"],
                "dificuldade": pagina["dificuldade"],
                "familias": sorted(familias_de_pagina.familias(
                    lida, declaradas=pagina["declaradas"])),
                "principal": familias_de_pagina.principal(
                    lida, declaradas=pagina["declaradas"]),
                "metricas": medicao["metricas"],
                "semantica": medicao["semantica"],
                "leitura": str(getattr(lida, "leitura", "imagem") or "imagem"),
                "falha": str(getattr(lida, "falha", "") or ""),
                "disjuntor": _disjuntor_disparou(lida),
                "cadeia": _fracao_da_cadeia(lida, medicao["text"]),
            })
    return medidas
