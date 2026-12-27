"""Contraste de estados estables Y/Δ sobre el MISMO esquema .cade.

No se exigen tiempos de conmutación idénticos al ciclo: el simulador
heredado actualiza contactos al final de step y el nuevo hasta estabilidad.
Se comprueba que las etapas estables coinciden y que no existe solape.
"""
import json
import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PyQt6.QtWidgets import QApplication

from engine.legacy_compare import compare_file


EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "arranque_estrella_triangulo_temporizado.cade"


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def test_comparacion_motor_6_bornes_y_ton(app):
    events = [
        {},
        {"QF1": True, "QF2": True},
        {"S1": True},
        {"S1": False},
    ] + [{}] * 16 + [
        {"S0": True},
        {"S0": False},
    ]
    snapshots = compare_file(EXAMPLE, events, legacy_cycles=3)
    assert len(snapshots) == len(events)
    assert snapshots[0].legacy_modes == {"M1": "PARADO"}
    assert snapshots[0].digital_modes == {"M1": "PARADO"}
    assert snapshots[3].legacy_modes == {"M1": "ESTRELLA"}
    assert snapshots[3].digital_modes == {"M1": "ESTRELLA"}
    assert snapshots[19].legacy_modes == {"M1": "TRIANGULO"}
    assert snapshots[19].digital_modes == {"M1": "TRIANGULO"}
    assert snapshots[20].legacy_modes == {"M1": "PARADO"}
    assert snapshots[20].digital_modes == {"M1": "PARADO"}
    assert snapshots[21].legacy_modes == {"M1": "PARADO"}
    assert snapshots[21].digital_modes == {"M1": "PARADO"}
    for index in (0, 1, 2, 3, 10, 15, 19, 20, 21):
        assert not snapshots[index].differences, (
            index, snapshots[index].differences
        )

    for snap in snapshots:
        assert not (snap.legacy_states["KMY"] and snap.legacy_states["KMD"])
        assert not (snap.digital_states["KMY"] and snap.digital_states["KMD"])


def test_stop_overload_and_qf2_match_after_stabilizing(app):
    for changes in ({"S0": True}, {"F1": True}, {"QF2": False}):
        events = [
            {}, {"QF1": True, "QF2": True},
            {"S1": True}, {"S1": False},
        ] + [{}] * 15 + [changes, {}]
        if "F1" in changes:
            # F1 queda disparado mientras no se rearme.
            pass
        result = compare_file(EXAMPLE, events, legacy_cycles=3)
        idx = len(result) - 2
        assert result[idx].legacy_modes == {"M1": "PARADO"}
        assert result[idx].digital_modes == {"M1": "PARADO"}
        assert not result[idx].legacy_states["KM1"]
        assert not result[idx].digital_states["KM1"]
        assert not result[idx].differences
