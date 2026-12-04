"""
A rede de glifos sem palpite não responde `"?"` (ME-00b do motor de estrutura, M-56).

`NeuralPredictor.predict` sem modelo e `predict_topk` com um índice que o mapa não tem
devolviam `"?"` — e o `?` é um NAG de verdade (lance ruim): o crivo de notação o aceitaria
como leitura, e um chamador que testa `if char:` tomaria "sem modelo" por "lido `?`".
Devolvem `""`, como `LearningService.predict_neural` já fazia; o AbbyChessCraft trata o
vazio como sem palpite (`abbychess/leitor.py:191-199`).
"""

from __future__ import annotations

import numpy as np
import pytest

torch = pytest.importorskip("torch")

from core.neural_trainer import NeuralPredictor  # noqa: E402


def test_sem_modelo_nao_e_nag(tmp_path):
    preditor = NeuralPredictor(str(tmp_path / "nao_existe.pth"), str(tmp_path / "nao_existe.json"))
    assert not preditor.loaded
    recorte = np.zeros((32, 32), dtype=np.uint8)
    assert preditor.predict(recorte) == ("", 0.0)
    assert preditor.predict_topk(recorte) == []


def test_indice_desconhecido_nao_e_nag(tmp_path, monkeypatch):
    preditor = NeuralPredictor(str(tmp_path / "m.pth"), str(tmp_path / "m.json"))
    preditor.loaded = True
    preditor.idx_to_char = {0: "a"}
    # O softmax tem uma classe a mais que o mapa: o índice 1 não tem caractere.
    monkeypatch.setattr(preditor, "_probabilidades", lambda _img: torch.tensor([0.2, 0.8]))
    leituras = preditor.predict_topk(np.zeros((32, 32), dtype=np.uint8), k=2)
    assert [c for c, _p in leituras] == ["", "a"]

    class Modelo:
        def __call__(self, tensor):
            return torch.tensor([[0.0, 5.0]])
    preditor.model = Modelo()
    char, confianca = preditor.predict(np.zeros((32, 32), dtype=np.uint8))
    assert char == "" and confianca > 0.5
