"""O portão do retreino: o peso novo só fica no lugar do anterior se não ler pior (PD-23).

O treino da rede de glifos grava o peso por cima do `custom_model.pth`. Até a
PD-23 era só isso — e o retreino de 2026-11-09 entrou em produção com 99,7% de
validação no split e, no corpus de referência, a notação com o dobro de erro
(CER 0,97% → 1,99%, `h` lido `b`, as reticências do lance das pretas perdidas).
O peso anterior sobreviveu por acaso, numa cópia esquecida num worktree.

Daqui saem as duas coisas que faltavam:

- **o par anterior guardado** (`guardar_anterior`) antes de o treino começar, com
  data no nome, ao lado dos backups que o usuário já faz à mão;
- **a medida dos dois pesos no mesmo código** (`avaliar`), pela rodada do corpus
  (`core/rodada.py`), e a decisão pela L-01 da linha de melhoria (ME-02b do motor de
  estrutura, M-34): uma página que ganha mais de um erro de caractere, ou o total que
  sobe, e o peso novo é recusado — vai para `custom_model_<data>_recusado.pth` e o
  anterior volta ao lugar. Até a ME-02b era a CER com tolerância de 0,1 ponto, que numa
  página de 1.600 caracteres deixava passar dois erros;
- **o portão por classe** (`core/portao_por_classe.py`, L-07): os dois pesos leem os
  mesmos recortes de cada classe de símbolo e de lance, e uma classe que piora recusa o
  peso mesmo com o corpus igual. Ele só recusa: sem o corpus medido, o peso novo fica
  "sem medida" mesmo que as classes passem (invariante 12).

Medir contra a rodada gravada, e não rodar o anterior de novo, mediria o código
junto com o peso: o leitor muda entre um treino e outro. Rodar os dois custa uns
dois minutos, contra as horas do treino.

Sem corpus — o manifesto sem os PDFs, que não são versionados, ou alguma página
que não se mediu — o peso novo fica, como sempre ficou, e o veredito diz que não
houve medida. Não há régua para recusar, e recusar sem régua tiraria o treino de
quem não tem os livros.
"""

from __future__ import annotations

import datetime
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

from core.log import logger

log = logger(__name__)

PROMOVIDO = "promovido"
RECUSADO = "recusado"
SEM_MEDIDA = "sem_medida"


@dataclass
class Veredito:
    """O que o portão decidiu, e com que números."""

    situacao: str
    motivo: str = ""
    anterior: Optional[Path] = None      # o par anterior guardado (o `.pth`)
    recusado: Optional[Path] = None      # onde o peso recusado ficou (o `.pth`)
    cer_anterior: Optional[dict] = None  # totais da rodada: prose/notation/total
    cer_novo: Optional[dict] = None
    pioras: list[str] = field(default_factory=list)
    por_classe: Optional[object] = None  # o `VereditoPorClasse` do L-07

    def mensagem(self) -> str:
        """Em frase, para o log do treino e para a janela."""
        linhas = []
        if self.situacao == RECUSADO:
            linhas.append("O modelo novo foi RECUSADO: ele lê pior que o anterior (no corpus "
                          "de referência ou numa classe de símbolo), que voltou a ser o de "
                          "produção.")
        elif self.situacao == PROMOVIDO:
            linhas.append("O modelo novo passou no corpus de referência e é o de produção.")
        else:
            linhas.append("O modelo novo é o de produção, mas não foi medido no "
                          f"corpus de referência: {self.motivo}")
        if self.cer_anterior and self.cer_novo:
            for chave, nome in (("total", "total"), ("prose", "prosa"),
                                ("notation", "notação")):
                a = self.cer_anterior[chave]["cer"] * 100
                n = self.cer_novo[chave]["cer"] * 100
                linhas.append(f"  CER {nome}: {a:.2f}% → {n:.2f}%")
        linhas.extend(f"  piorou: {p}" for p in self.pioras)
        if self.por_classe is not None:
            from core import portao_por_classe as ppc

            if self.por_classe.situacao == ppc.SEM_MEDIDA:
                linhas.append(f"  O portão por classe não mediu: {self.por_classe.motivo}")
            elif self.por_classe.situacao == ppc.PASSA:
                linhas.append(f"  O portão por classe passou ({len(self.por_classe.classes)} classes).")
            linhas.extend(f"  piorou, abaixo do n mínimo (não recusa): {p}"
                          for p in self.por_classe.marcadas())
        if self.recusado:
            linhas.append(f"O modelo recusado ficou em {self.recusado.name}.")
        if self.anterior:
            linhas.append(f"O modelo anterior está guardado em {self.anterior.name}.")
        return "\n".join(linhas)


def _par(model_path: Path, meta_path: Path, sufixo: str) -> tuple[Path, Path]:
    """`custom_model_<sufixo>.pth` e `model_meta_<sufixo>.json`, sem pisar em nenhum."""
    pasta = model_path.parent
    for n in range(1, 1000):
        rotulo = sufixo if n == 1 else f"{sufixo}_{n}"
        pth = pasta / f"{model_path.stem}_{rotulo}{model_path.suffix}"
        meta = meta_path.parent / f"{meta_path.stem}_{rotulo}{meta_path.suffix}"
        if not pth.exists() and not meta.exists():
            return pth, meta
    raise FileExistsError(f"mil pares {sufixo} em {pasta}")


def _hoje(quando: Optional[datetime.date]) -> str:
    return (quando or datetime.date.today()).isoformat()


def guardar_anterior(model_path, meta_path,
                     quando: Optional[datetime.date] = None) -> Optional[tuple[Path, Path]]:
    """Copia o par de produção antes do treino; `None` se ainda não há um.

    Copia, e não move: se o treino falhar antes de gravar, a produção segue
    intacta, sem depender de alguém desfazer nada.
    """
    model_path, meta_path = Path(model_path), Path(meta_path)
    if not model_path.is_file() or not meta_path.is_file():
        return None
    pth, meta = _par(model_path, meta_path, f"{_hoje(quando)}_antes_do_retreino")
    shutil.copy2(model_path, pth)
    shutil.copy2(meta_path, meta)
    log.info("par anterior guardado em %s", pth.name)
    return pth, meta


def medir_par(model_path, meta_path, manifesto: Path, ocr_service=None) -> list[dict]:
    """A medida do corpus com este par de pesos, no código de agora."""
    from core import rodada
    from core.services.learning_service import LearningService

    servico = LearningService(model_path=str(model_path), meta_path=str(meta_path))
    if not servico.load_predictor():
        raise RuntimeError(servico.motivo_do_modelo() or f"{model_path} não carregou")
    if ocr_service is None:
        from core.services.ocr_service import OCRService
        ocr_service = OCRService()
    return rodada.medir_paginas(rodada.paginas_do_manifesto(manifesto),
                                servico, ocr_service)


def _nao_medidas(medidas: list[dict]) -> list[str]:
    return [f"{m['id']}: {m.get('erro') or 'sem medida'}"
            for m in medidas if not m.get("metricas")]


def comparar(antes: list[dict], depois: list[dict]) -> list[str]:
    """O que piorou do par anterior para o novo, em frase; vazio se nada piorou.

    A L-01 da linha de melhoria (`rodada.pioras_em_contagem`): nenhuma página ganha
    mais de um erro de caractere, e o total não sobe.
    """
    from core import rodada

    return rodada.pioras_em_contagem(depois, rodada._erros_por_pagina({"paginas": antes}),
                                     "melhoria")


def _por_classe_padrao(anterior: tuple[Path, Path], novo: tuple[Path, Path]):
    from core import portao_por_classe

    return portao_por_classe.avaliar(anterior, novo)


def avaliar(model_path, meta_path, anterior: Optional[tuple[Path, Path]],
            manifesto: Optional[Path] = None,
            callback: Optional[Callable[[str], None]] = None,
            medir: Callable = medir_par,
            quando: Optional[datetime.date] = None,
            por_classe: Callable = _por_classe_padrao) -> Veredito:
    """Mede o par novo (no lugar de produção) contra o anterior guardado, e decide.

    Duas réguas: a L-01 no corpus (`medir`) e o L-07 por classe (`por_classe`). Recusa
    se alguma recusa; promove só se o corpus mediu, porque o L-07 só recusa. Recusado,
    o par novo vai para `_recusado` e o anterior é copiado de volta para o lugar de
    produção — o guardado fica onde está, como registro.
    """
    from core import portao_por_classe as ppc

    model_path, meta_path = Path(model_path), Path(meta_path)
    avisar = callback or (lambda _texto: None)
    if anterior is None:
        return Veredito(SEM_MEDIDA, "não havia modelo anterior com que comparar.")
    anterior = (Path(anterior[0]), Path(anterior[1]))

    veredito = Veredito(SEM_MEDIDA, anterior=anterior[0])
    veredito.motivo, antes, depois = _medir_corpus(model_path, meta_path, anterior,
                                                   manifesto, medir, avisar)
    try:
        avisar("Medindo os dois modelos por classe de símbolo...")
        veredito.por_classe = por_classe(anterior, (model_path, meta_path))
    except Exception as erro:
        log.warning("o portão por classe não mediu; o L-07 fica sem medida: %s", erro,
                    exc_info=True)
        veredito.por_classe = ppc.VereditoPorClasse(ppc.SEM_MEDIDA, f"a medida falhou ({erro})")

    if antes is not None:
        from core import rodada
        veredito.situacao = PROMOVIDO
        veredito.cer_anterior = rodada._totais(antes)
        veredito.cer_novo = rodada._totais(depois)
        veredito.pioras = comparar(antes, depois)
    veredito.pioras.extend(f"classe {p}" for p in veredito.por_classe.pioras())
    if veredito.pioras:
        veredito.situacao = RECUSADO
        pth, meta = _par(model_path, meta_path, f"{_hoje(quando)}_recusado")
        shutil.move(str(model_path), pth)
        shutil.move(str(meta_path), meta)
        shutil.copy2(anterior[0], model_path)
        shutil.copy2(anterior[1], meta_path)
        veredito.recusado = pth
        log.warning("o modelo novo foi recusado (%s) e ficou em %s",
                    "; ".join(veredito.pioras), pth.name)
    return veredito


def _medir_corpus(model_path: Path, meta_path: Path, anterior: tuple[Path, Path],
                  manifesto: Optional[Path], medir: Callable,
                  avisar: Callable[[str], None]) -> tuple[str, Optional[list], Optional[list]]:
    """(motivo, antes, depois): as duas medidas do corpus, ou o motivo de não haver."""
    if manifesto is None:
        from config.paths import manifesto_do_corpus
        manifesto = manifesto_do_corpus()
    manifesto = Path(manifesto)
    if not manifesto.is_file():
        return f"o manifesto {manifesto.name} não existe.", None, None
    try:
        avisar("Medindo o modelo anterior no corpus de referência...")
        antes = medir(anterior[0], anterior[1], manifesto)
        avisar("Medindo o modelo novo no corpus de referência...")
        depois = medir(model_path, meta_path, manifesto)
    except Exception as erro:
        log.warning("o portão do retreino não mediu o corpus; o modelo novo fica "
                    "sem medida no corpus: %s", erro, exc_info=True)
        return f"a medida falhou ({erro}).", None, None
    faltam = _nao_medidas(antes) + _nao_medidas(depois)
    if faltam or not antes:
        motivo = ("o manifesto não tem página com referência." if not antes
                  else f"{len(faltam)} página(s) sem medida, como {faltam[0]}.")
        log.info("portão do retreino sem medida no corpus: %s", motivo)
        return motivo, None, None
    return "", antes, depois
