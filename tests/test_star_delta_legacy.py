"""Arranque estrella-triángulo: pruebas del archivo .cade y motor gráfico.

No se modifica el simulador heredado. Se verifica la conmutación real,
el enclavamiento KMY/KMD, el temporizador, las protecciones y el dibujo.
"""
import json
import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PyQt6.QtWidgets import QApplication
from PyQt6.QtGui import QImage, QPainter, QColor

from canvas.sheet import SchematicScene
from components.library import (
    AuxThermalNC, Breaker1P, Breaker3P, ContactorCoil,
    Motor3P_YD, PushButtonNC, ThermalRelay3P, TimerCoilTON,
)
from engine.simulator import CircuitSimulator
from engine.storage import restore_scene_from_dict


EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "arranque_estrella_triangulo_temporizado.cade"


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def new_scene():
    data = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    sc = SchematicScene()
    restore_scene_from_dict(sc, data)
    return sc, data


def part(sc, cls, label):
    matches = [
        c for c in sc.items() if isinstance(c, cls) and c.label == label
    ]
    assert len(matches) == 1, (cls, label, len(matches))
    return matches[0]


def energized(sc, label):
    return part(sc, ContactorCoil, label).energized


def steps(sim, count):
    for _ in range(count):
        sim.step(0.1)


def test_star_delta_schema_and_layout(app):
    sc, data = new_scene()
    assert len(data["components"]) == 21
    assert len(data["wires"]) == 85
    force_types = {"PowerSupply3P", "Breaker3P", "Contactor3P",
                   "ThermalRelay3P", "Motor3P_YD"}
    assert max(x["x"] for x in data["components"] if x["type"] in force_types) < min(
        x["x"] for x in data["components"] if x["type"] not in force_types
    )
    byref = {(c["type"], c["label"]): c for c in data["components"]}
    assert byref["Breaker3P", "QF1"]["y"] < byref["Contactor3P", "KM1"]["y"]
    assert byref["Breaker1P", "QF2"]["y"] < byref["AuxThermalNC", "F1"]["y"]
    assert byref["AuxThermalNC", "F1"]["y"] < byref["PushButtonNC", "S0"]["y"]
    assert byref["TimerCoilTON", "KT1"]["delay_sec"] == 3.0
    assert len([c for c in data["components"] if c["type"] == "Contactor3P"]) == 3
    assert len([c for c in data["components"] if c["type"] == "Motor3P_YD"]) == 1

    keys = set()
    for w in data["wires"]:
        a, b = (w["x1"], w["y1"]), (w["x2"], w["y2"])
        assert a != b
        assert a[0] == b[0] or a[1] == b[1]
        key = tuple(sorted((a, b)))
        assert key not in keys
        keys.add(key)


def test_star_then_delta_with_break_before_make(app):
    sc, data = new_scene()
    sim = CircuitSimulator(sc)
    sim.reset()
    motor = part(sc, Motor3P_YD, "M1")
    kt = part(sc, TimerCoilTON, "KT1")
    breaker_p = part(sc, Breaker3P, "QF1")
    breaker_c = part(sc, Breaker1P, "QF2")
    start = part(sc, __import__("components.library", fromlist=["PushButtonNO"]).PushButtonNO, "S1")
    assert motor.connection_mode() == "PARADO"

    breaker_p.active_state = True
    breaker_c.active_state = True
    steps(sim, 3)
    assert motor.connection_mode() == "PARADO"

    start.active_state = True
    steps(sim, 5)
    assert energized(sc, "KM1")
    assert energized(sc, "KMY")
    assert not energized(sc, "KMD")
    assert kt.energized
    assert motor.connection_mode() == "ESTRELLA"

    start.active_state = False
    states = []
    for _ in range(45):
        sim.step(0.1)
        states.append((
            energized(sc, "KMY"), energized(sc, "KMD"),
            motor.connection_mode(),
        ))
    assert not any(a and b for a, b, _ in states), "Jamás permitir Y y Δ simultáneos"
    assert any(mode == "ESTRELLA" for _, _, mode in states)
    assert any(mode == "TRIANGULO" for _, _, mode in states)
    assert states[-1] == (False, True, "TRIANGULO")
    # Cambio de contactor debe pasar por una pausa de transición.
    delta_pos = next(i for i, (_, d, _) in enumerate(states) if d)
    assert any(not y and not d for y, d, _ in states[:delta_pos])


def test_stop_trip_and_breakers(app):
    sc, data = new_scene()
    sim = CircuitSimulator(sc)
    sim.reset()
    motor = part(sc, Motor3P_YD, "M1")
    for cls, label in ((Breaker3P, "QF1"), (Breaker1P, "QF2")):
        part(sc, cls, label).active_state = True
    start = next(c for c in sc.items() if c.__class__.__name__ == "PushButtonNO")
    stop = part(sc, PushButtonNC, "S0")
    thermal = part(sc, ThermalRelay3P, "F1")
    pwr = part(sc, Breaker3P, "QF1")
    ctrl = part(sc, Breaker1P, "QF2")

    start.active_state = True
    steps(sim, 5)
    assert motor.connection_mode() == "ESTRELLA"
    start.active_state = False
    pwr.active_state = False
    steps(sim, 4)
    assert motor.connection_mode() == "PARADO"
    assert energized(sc, "KM1"), "Abrir QF1 no debe cortar el mando"
    pwr.active_state = True
    steps(sim, 4)
    assert motor.connection_mode() == "ESTRELLA"

    ctrl.active_state = False
    steps(sim, 5)
    assert not energized(sc, "KM1")
    assert motor.connection_mode() == "PARADO"
    ctrl.active_state = True
    steps(sim, 4)
    assert motor.connection_mode() == "PARADO"
    start.active_state = True
    steps(sim, 5)
    assert motor.connection_mode() == "ESTRELLA"
    start.active_state = False
    thermal.active_state = True
    steps(sim, 5)
    assert not energized(sc, "KM1")
    assert motor.connection_mode() == "PARADO"
    thermal.active_state = False
    steps(sim, 4)
    assert motor.connection_mode() == "PARADO"
    start.active_state = True
    steps(sim, 5)
    start.active_state = False
    stop.active_state = True
    steps(sim, 5)
    assert motor.connection_mode() == "PARADO"


def test_motor_graphic_labels_for_y_delta_off(app):
    sc, _ = new_scene()
    motor = part(sc, Motor3P_YD, "M1")
    motor.is_simulating = True
    top = ("L1", "L2", "L3")
    for terminals, expected, color in [
        ((None,)*6, "PARADO", "#64748B"),
        (top + ("Y", "Y", "Y"), "ESTRELLA", "#15734C"),
        (top + top, "TRIANGULO", "#B45309"),
    ]:
        for t, pot in zip(motor.terminals, terminals):
            t.potential = pot
        assert motor.connection_mode() == expected
        img = QImage(220, 180, QImage.Format.Format_ARGB32_Premultiplied)
        img.fill(QColor("white"))
        painter = QPainter(img)
        painter.translate(105, 70)
        motor.paint(painter, None)
        painter.end()
        target = QColor(color)
        colored = sum(
            1 for y in range(103, 134) for x in range(75, 156)
            if all(abs(a-b) <= 23 for a,b in zip(
                img.pixelColor(x,y).getRgb()[:3],target.getRgb()[:3]
            ))
        )
        assert colored > 4, (expected, colored)
