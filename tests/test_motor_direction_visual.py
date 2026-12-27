"""Indicador docente de giro: lógica y dibujo real del Motor3P (PyQt6)."""
import json
import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PyQt6.QtGui import QColor, QImage, QPainter
from PyQt6.QtWidgets import QApplication

from canvas.sheet import SchematicScene
from components.library import (
    Breaker1P, Breaker3P, Motor3P, PushButtonNO, PushButtonNC,
)
from engine.simulator import CircuitSimulator
from engine.storage import restore_scene_from_dict


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def _set_phases(motor, values):
    for terminal, value in zip(motor.terminals[:3], values):
        terminal.potential = value


def _render_indicator_color(motor, target):
    """Verifica píxeles reales de la flecha/etiqueta, no solo el estado."""
    image = QImage(180, 160, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(QColor("#FFFFFF"))
    painter = QPainter(image)
    painter.translate(90, 60)
    motor.paint(painter, None)
    painter.end()

    expected = QColor(target)
    count = 0
    # Zona inferior donde se dibuja la indicación, fuera del motor circular.
    for y in range(89, 113):
        for x in range(55, 152):
            pixel = image.pixelColor(x, y)
            if (abs(pixel.red() - expected.red()) < 23
                    and abs(pixel.green() - expected.green()) < 23
                    and abs(pixel.blue() - expected.blue()) < 23):
                count += 1
    return count


def test_motor_muestra_flecha_directa_inversa_y_parado(app):
    motor = Motor3P("M1")
    motor.is_simulating = True

    _set_phases(motor, ("L1", "L2", "L3"))
    assert motor.rotation_direction() == "DIRECTA"
    assert _render_indicator_color(motor, "#15734C") > 8

    _set_phases(motor, ("L1", "L3", "L2"))
    assert motor.rotation_direction() == "INVERSA"
    assert _render_indicator_color(motor, "#B45309") > 8

    _set_phases(motor, ("L1", None, "L3"))
    assert motor.rotation_direction() == "PARADO"
    assert _render_indicator_color(motor, "#64748B") > 8


def test_permutaciones_ciclicas_y_perdida_de_fase(app):
    motor = Motor3P("M1")
    for phases in (
        ("L1", "L2", "L3"),
        ("L2", "L3", "L1"),
        ("L3", "L1", "L2"),
    ):
        _set_phases(motor, phases)
        assert motor.rotation_direction() == "DIRECTA"
    for phases in (
        ("L1", "L3", "L2"),
        ("L3", "L2", "L1"),
        ("L2", "L1", "L3"),
    ):
        _set_phases(motor, phases)
        assert motor.rotation_direction() == "INVERSA"
    for phases in ((None, None, None), ("L1", "L1", "L3")):
        _set_phases(motor, phases)
        assert motor.rotation_direction() == "PARADO"


def test_motor_grafico_sigue_al_motor_heredado_en_ejemplo(app):
    example = (Path(__file__).resolve().parents[1]
               / "examples" / "inversion_giro_kmf_kmr.cade")
    scene = SchematicScene()
    restore_scene_from_dict(scene, json.loads(example.read_text(encoding="utf-8")))
    motor = next(x for x in scene.items() if isinstance(x, Motor3P))
    controls = {
        x.label: x for x in scene.items()
        if isinstance(x, (PushButtonNO, PushButtonNC))
    }
    sim = CircuitSimulator(scene)
    sim.reset()
    for item in scene.items():
        if isinstance(item, (Breaker1P, Breaker3P)):
            item.active_state = True

    def move(control=None, pressed=False):
        for button in controls.values():
            button.active_state = (button.label == control and pressed)
        for _ in range(3):
            sim.step(0.1)
        return motor.rotation_direction()

    assert move() == "PARADO"
    assert move("S1", True) == "DIRECTA"
    assert move() == "DIRECTA"
    assert move("S0", True) == "PARADO"
    assert move() == "PARADO"
    assert move("S2", True) == "INVERSA"
    assert move() == "INVERSA"
    assert move("S0", True) == "PARADO"
