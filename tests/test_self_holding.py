"""Regresión de mando: arranque, autoenclavamiento y paro.

Se prueba la conducta actualmente implementada en CADe-Linx antes de
extraer el motor de QGraphicsScene. Cada step representa un ciclo existente
del motor, que todavía no resuelve hasta estado estable en una sola pasada.
"""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PyQt6.QtCore import QPointF
from PyQt6.QtWidgets import QApplication

from canvas.sheet import SchematicScene
from components.base import Wire
from components.library import (
    AuxContactNO,
    ContactorCoil,
    PowerSupply1P,
    PushButtonNC,
    PushButtonNO,
)
from engine.simulator import CircuitSimulator


@pytest.fixture(scope="module")
def app():
    existing = QApplication.instance()
    app = existing or QApplication([])
    yield app


def test_marcha_enclavamiento_paro(app):
    scene = SchematicScene()
    source = PowerSupply1P()
    stop = PushButtonNC("S0")
    start = PushButtonNO("S1")
    holding = AuxContactNO("KM1")
    coil = ContactorCoil("KM1")

    elements = (
        (source, 100, 100),
        (stop, 100, 200),
        (start, 100, 300),
        (holding, 300, 300),
        (coil, 100, 450),
    )
    for element, x, y in elements:
        element.setPos(QPointF(x, y))
        scene.addItem(element)

    def wire(t1, t2, wire_type="PHASE"):
        scene.addItem(Wire(t1.scene_pos(), t2.scene_pos(), wire_type))

    wire(source.t_l, stop.terminals[0])
    wire(stop.terminals[1], start.terminals[0])
    wire(stop.terminals[1], holding.terminals[0])
    wire(start.terminals[1], coil.terminals[0])
    wire(holding.terminals[1], coil.terminals[0])
    wire(coil.terminals[1], source.t_n, "NEUTRAL")

    sim = CircuitSimulator(scene)
    sim.step()
    assert not coil.energized
    assert not holding.active_state

    start.active_state = True
    sim.step()
    assert coil.energized
    assert holding.active_state

    start.active_state = False
    sim.step()
    assert coil.energized, "KM1 debe seguir energizado por su auxiliar 13-14"
    assert holding.active_state

    stop.active_state = True
    sim.step()
    assert not coil.energized
    assert not holding.active_state

    stop.active_state = False
    sim.step()
    assert not coil.energized, "Tras PARO, KM1 no debe rearmarse solo"
