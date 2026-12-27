"""Los extremos de cable deben seguir a sus bornes cuando se mueve un símbolo.

Regresión para propiedades/acciones que llaman setPos directamente, sin
usar la selección múltiple del SchematicView. No conecta terminales
libres; solo conserva relaciones ya presentes.
"""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PyQt6.QtCore import QPointF
from PyQt6.QtWidgets import QApplication

from canvas.sheet import SchematicScene
from components.base import Wire
from components.library import PowerSupply1P, PushButtonNC, ContactorCoil


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def test_move_component_preserves_both_wire_connections_without_explicit_binding(app):
    scene = SchematicScene()
    power = PowerSupply1P("X1")
    stop = PushButtonNC("S0")
    coil = ContactorCoil("KM1")
    for item, x, y in ((power, 200, 150), (stop, 200, 360), (coil, 200, 600)):
        item.setPos(QPointF(x, y))
        scene.addItem(item)

    first = Wire(power.t_l.scene_pos(), stop.terminals[0].scene_pos())
    second = Wire(stop.terminals[1].scene_pos(), coil.terminals[0].scene_pos())
    for wire in (first, second):
        scene.addItem(wire)

    assert not stop._attached_wires_p1 and not stop._attached_wires_p2
    stop.setPos(QPointF(300, 390))
    assert first.p2 == stop.terminals[0].scene_pos()
    assert second.p1 == stop.terminals[1].scene_pos()
    assert first.p1 == power.t_l.scene_pos()
    assert second.p2 == coil.terminals[0].scene_pos()

    power.setPos(QPointF(250, 150))
    coil.setPos(QPointF(250, 620))
    assert first.p1 == power.t_l.scene_pos()
    assert first.p2 == stop.terminals[0].scene_pos()
    assert second.p1 == stop.terminals[1].scene_pos()
    assert second.p2 == coil.terminals[0].scene_pos()


def test_group_move_suppresses_automatic_wire_stretch(app):
    scene = SchematicScene()
    power = PowerSupply1P("X1")
    stop = PushButtonNC("S0")
    power.setPos(QPointF(200, 150))
    stop.setPos(QPointF(200, 350))
    scene.addItem(power)
    scene.addItem(stop)
    wire = Wire(power.t_l.scene_pos(), stop.terminals[0].scene_pos())
    scene.addItem(wire)
    original_p1, original_p2 = QPointF(wire.p1), QPointF(wire.p2)

    scene._suppress_elastic = True
    try:
        stop.setPos(QPointF(300, 450))
        assert wire.p1 == original_p1 and wire.p2 == original_p2
    finally:
        scene._suppress_elastic = False


def test_unconnected_borne_does_not_create_new_wires(app):
    scene = SchematicScene()
    source = PowerSupply1P("X1")
    source.setPos(QPointF(200, 150))
    scene.addItem(source)
    source.setPos(QPointF(280, 210))
    assert not [item for item in scene.items() if isinstance(item, Wire)]
