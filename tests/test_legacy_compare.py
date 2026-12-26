"""Comparación del motor heredado y el núcleo nuevo con el MISMO .cade."""
import json
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PyQt6.QtCore import QPointF
from PyQt6.QtWidgets import QApplication

from canvas.sheet import SchematicScene
from components.base import Wire
from components.library import (
    AuxContactNO, ContactorCoil, PilotLamp,
    PowerSupply1P, PushButtonNC, PushButtonNO,
)
from engine.cade_adapter import adapt_cade
from engine.digital_core import DigitalSimulator
from engine.legacy_compare import compare_cade, compare_file
from engine.storage import serialize_scene_to_dict


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def _wire(scene, a, b, wire_type="PHASE"):
    scene.addItem(Wire(a.scene_pos(), b.scene_pos(), wire_type))


def _self_holding_data():
    scene = SchematicScene()
    source = PowerSupply1P()
    stop = PushButtonNC("S0")
    start = PushButtonNO("S1")
    hold = AuxContactNO("KM1")
    coil = ContactorCoil("KM1")

    for item, x, y in (
        (source, 100, 100), (stop, 100, 200),
        (start, 100, 300), (hold, 300, 300),
        (coil, 100, 450),
    ):
        item.setPos(QPointF(x, y))
        scene.addItem(item)

    _wire(scene, source.t_l, stop.terminals[0])
    _wire(scene, stop.terminals[1], start.terminals[0])
    _wire(scene, stop.terminals[1], hold.terminals[0])
    _wire(scene, start.terminals[1], coil.terminals[0])
    _wire(scene, hold.terminals[1], coil.terminals[0])
    _wire(scene, coil.terminals[1], source.t_n, "NEUTRAL")
    return serialize_scene_to_dict(scene)


def test_marcha_enclavamiento_paro_ambos_motores(app, tmp_path):
    data = _self_holding_data()
    adapted = adapt_cade(data)
    assert adapted.component_count == 5
    assert adapted.original_wire_count == 6
    assert set(adapted.input_ids) == {"S0", "S1"}

    path = tmp_path / "arranque_directo_mando.cade"
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    events = [{}, {"S1": True}, {"S1": False}, {"S0": True}, {"S0": False}]
    results = compare_file(path, events)

    assert len(results) == 5
    assert not [r.differences for r in results if r.differences]
    assert [r.digital_states["KM1"] for r in results] == [
        False, True, True, False, False
    ]
    assert [r.legacy_states["KM1"] for r in results] == [
        False, True, True, False, False
    ]
    # La comparación no debe modificar el archivo que recibe.
    assert json.loads(path.read_text(encoding="utf-8")) == data


def test_piloto_conectado_ambos_motores(app):
    scene = SchematicScene()
    supply, lamp = PowerSupply1P("X1"), PilotLamp("H1")
    supply.setPos(QPointF(200, 150))
    lamp.setPos(QPointF(200, 350))
    scene.addItem(supply)
    scene.addItem(lamp)
    _wire(scene, supply.t_l, lamp.terminals[0])
    _wire(scene, supply.t_n, lamp.terminals[1], "NEUTRAL")
    data = serialize_scene_to_dict(scene)

    results = compare_cade(data, [{}])
    assert len(results) == 1
    assert results[0].differences == ()
    assert results[0].legacy_states["LAMP:H1"] is True
    assert results[0].digital_states["LAMP:H1"] is True
