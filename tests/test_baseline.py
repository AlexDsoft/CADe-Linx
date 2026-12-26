"""Pruebas de regresión iniciales para CADe-Linx.
Estas pruebas documentan comportamientos existentes antes de refactorizar
el motor. No sustituyen a las pruebas de seguridad eléctrica futuras.
"""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import QPointF

from canvas.sheet import SchematicScene
from components.base import Wire, ElectricalComponent
from components.library import PowerSupply1P, PilotLamp
from engine.simulator import CircuitSimulator
from engine.storage import serialize_scene_to_dict, restore_scene_from_dict


@pytest.fixture(scope="session")
def qapp():
    app = QApplication.instance() or QApplication([])
    yield app


def make_pilot_circuit():
    scene = SchematicScene()
    source = PowerSupply1P()
    source.setPos(QPointF(200, 150))
    pilot = PilotLamp()
    pilot.setPos(QPointF(200, 350))
    scene.addItem(source)
    scene.addItem(pilot)

    scene.addItem(Wire(source.t_l.scene_pos(), pilot.terminals[0].scene_pos(), "PHASE"))
    scene.addItem(Wire(source.t_n.scene_pos(), pilot.terminals[1].scene_pos(), "NEUTRAL"))
    return scene, pilot


def test_pilot_energizes_and_resets(qapp):
    scene, pilot = make_pilot_circuit()
    simulator = CircuitSimulator(scene)
    simulator.step(0.1)
    assert pilot.energized is True
    simulator.reset()
    assert pilot.energized is False


def test_scene_roundtrip_preserves_components_and_wires(qapp):
    scene, _ = make_pilot_circuit()
    scene.meta_project = "PRUEBA REGRESION"
    data = serialize_scene_to_dict(scene)
    assert len(data["components"]) == 2
    assert len(data["wires"]) == 2

    restored = SchematicScene()
    restore_scene_from_dict(restored, data)
    assert restored.meta_project == "PRUEBA REGRESION"
    assert sum(isinstance(item, ElectricalComponent) for item in restored.items()) == 2
    assert sum(isinstance(item, Wire) for item in restored.items()) == 2

    restored_sim = CircuitSimulator(restored)
    restored_sim.step(0.1)
    lamps = [item for item in restored.items() if isinstance(item, PilotLamp)]
    assert len(lamps) == 1
    assert lamps[0].energized is True
