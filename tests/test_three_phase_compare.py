"""Contraste end-to-end del arranque directo completo usando .cade real."""
import json
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PyQt6.QtCore import QPointF
from PyQt6.QtWidgets import QApplication

from canvas.sheet import SchematicScene
from components.base import Wire
from components.library import (
    AuxContactNO, AuxThermalNC, Contactor3P, ContactorCoil,
    Motor3P, PowerSupply1P, PowerSupply3P,
    PushButtonNC, PushButtonNO, ThermalRelay3P,
)
from engine.cade_adapter import adapt_cade
from engine.digital_core import DigitalSimulator
from engine.legacy_compare import compare_cade, compare_file
from engine.storage import serialize_scene_to_dict


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def _connect(scene, a, b, color="PHASE"):
    scene.addItem(Wire(a.scene_pos(), b.scene_pos(), color))


def make_direct_start(missing_phase=False):
    """Fuerza a la derecha (x=800) y mando a la izquierda (x<=300)."""
    scene = SchematicScene()
    ctrl_power = PowerSupply1P("X1")
    stop = PushButtonNC("S0")
    thermal_aux = AuxThermalNC("F1")
    start = PushButtonNO("S1")
    hold = AuxContactNO("KM1")
    coil = ContactorCoil("KM1")

    pwr = PowerSupply3P("X3")
    km = Contactor3P("KM1")
    overload = ThermalRelay3P("F1")
    motor = Motor3P("M1")

    for item, x, y in (
        (ctrl_power, 100, 80),
        (stop, 100, 180),
        (thermal_aux, 100, 280),
        (start, 100, 380),
        (hold, 300, 380),
        (coil, 100, 500),
        (pwr, 800, 80),
        (km, 800, 210),
        (overload, 800, 330),
        (motor, 800, 450),
    ):
        item.setPos(QPointF(x, y))
        scene.addItem(item)

    _connect(scene, ctrl_power.t_l, stop.terminals[0])
    _connect(scene, stop.terminals[1], thermal_aux.terminals[0])
    _connect(scene, thermal_aux.terminals[1], start.terminals[0])
    _connect(scene, thermal_aux.terminals[1], hold.terminals[0])
    _connect(scene, start.terminals[1], coil.terminals[0])
    _connect(scene, hold.terminals[1], coil.terminals[0])
    _connect(scene, coil.terminals[1], ctrl_power.t_n, "NEUTRAL")

    for phase in range(3):
        i = phase * 2
        if not (missing_phase and phase == 1):
            _connect(scene, pwr.terminals[phase], km.terminals[i])
        _connect(scene, km.terminals[i + 1], overload.terminals[i])
        _connect(scene, overload.terminals[i + 1], motor.terminals[phase])

    return serialize_scene_to_dict(scene)


def test_comparacion_arranque_directo_fuerza_y_mando(app, tmp_path):
    data = make_direct_start()
    assert len(data["components"]) == 10
    assert len(data["wires"]) == 16

    adapted = adapt_cade(data)
    assert len(adapted.circuit.motors) == 1
    assert len(adapted.circuit.three_phase_sources) == 1
    assert len(adapted.circuit.sources) == 1

    path = tmp_path / "arranque_directo_completo.cade"
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    events = [
        {},
        {"S1": True},
        {"S1": False},
        {"F1": True},
        {"F1": False},
        {"S1": True},
        {"S1": False},
        {"S0": True},
        {"S0": False},
    ]
    snapshots = compare_file(path, events)
    assert all(not step.differences for step in snapshots), [
        (idx, step.differences) for idx, step in enumerate(snapshots)
    ]
    expected = [False, True, True, False, False, True, True, False, False]
    assert [step.digital_states["KM1"] for step in snapshots] == expected
    assert [step.digital_states["MOTOR:M1"] for step in snapshots] == expected
    assert [step.legacy_states["MOTOR:M1"] for step in snapshots] == expected
    assert json.loads(path.read_text(encoding="utf-8")) == data


def test_perdida_fase_mando_funciona_pero_motor_no_arranca(app):
    data = make_direct_start(missing_phase=True)
    adapted = adapt_cade(data)
    digital = DigitalSimulator(adapted.circuit)
    result = digital.step({adapted.input_ids["S1"]: True})
    assert result.stable
    assert "KM1" in result.energized_coils
    assert not result.running_motors
    assert "PHASE_LOSS" in {d.code for d in result.diagnostics}

    snapshots = compare_cade(data, [{}, {"S1": True}, {"S1": False}])
    assert [step.digital_states["MOTOR:M1"] for step in snapshots] == [
        False, False, False,
    ]
    assert [step.legacy_states["MOTOR:M1"] for step in snapshots] == [
        False, False, False,
    ]
    assert all(not step.differences for step in snapshots)
