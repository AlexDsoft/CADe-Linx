"""Diagnóstico de alimentación de bobinas en el esquema del alumno.

Las bobinas tienen tensión nominal configurable. El simulador no inventa
daños físicos: una tensión incompatible genera aviso y evita energizar
en el modelo didáctico. Un circuito abierto NO es una avería.
"""
import json
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PyQt6.QtCore import QPointF
from PyQt6.QtWidgets import QApplication

from canvas.sheet import SchematicScene
from components.base import Wire
from components.library import (
    ContactorCoil, PowerSupply1P, PowerSupply3PN, TimerCoilTON,
)
from engine.cade_adapter import adapt_cade, CadeAdapterError
from engine.diagnostics import analyze_scene
from engine.simulator import CircuitSimulator
from engine.storage import restore_scene_from_dict, serialize_scene_to_dict
from ui.main_window import MainWindow


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def _scene_with_coil(nominal, *, line_line=False, cls=ContactorCoil):
    scene = SchematicScene()
    source = PowerSupply3PN("X3") if line_line else PowerSupply1P("X1")
    source.setPos(QPointF(250, 130))
    coil = cls("KM1" if cls is ContactorCoil else "KT1")
    coil.nominal_voltage = nominal
    coil.setPos(QPointF(250, 400))
    scene.addItem(source)
    scene.addItem(coil)
    a = source.t_l1 if line_line else source.t_l
    b = source.t_l2 if line_line else source.t_n
    scene.addItem(Wire(a.scene_pos(), coil.terminals[0].scene_pos()))
    scene.addItem(Wire(b.scene_pos(), coil.terminals[1].scene_pos()))
    return scene, coil


def _warnings(scene):
    return [d for d in analyze_scene(scene)
            if d.code == "TENSION_INCORRECTA_BOBINA"]


def test_bobina_24_voltios_con_230_debe_avisar_sin_energizar(app):
    scene, coil = _scene_with_coil(24)
    CircuitSimulator(scene).step()
    assert not coil.energized
    warnings = _warnings(scene)
    assert len(warnings) == 1
    assert warnings[0].severity == "warning"
    assert warnings[0].components == (coil,)
    assert "24 V" in warnings[0].detail
    assert "230 V" in warnings[0].detail
    assert warnings[0].point is not None


def test_bobina_230_entre_fase_y_neutro_funciona(app):
    scene, coil = _scene_with_coil(230)
    CircuitSimulator(scene).step()
    assert coil.energized
    assert not _warnings(scene)


def test_bobina_230_entre_fases_400_tiene_aviso(app):
    scene, coil = _scene_with_coil(230, line_line=True)
    CircuitSimulator(scene).step()
    assert not coil.energized
    assert len(_warnings(scene)) == 1
    assert "400 V" in _warnings(scene)[0].detail


def test_bobina_400_entre_fases_400_funciona(app):
    scene, coil = _scene_with_coil(400, line_line=True)
    CircuitSimulator(scene).step()
    assert coil.energized
    assert not _warnings(scene)


def test_motor_parado_o_bobina_sin_alimentacion_no_se_diagnostica_falso(app):
    scene = SchematicScene()
    source = PowerSupply1P("X1")
    coil = ContactorCoil("KM1")
    scene.addItem(source)
    coil.setPos(QPointF(250, 400))
    scene.addItem(coil)
    CircuitSimulator(scene).step()
    assert not coil.energized
    assert not _warnings(scene)


def test_timer_24_voltios_rechaza_230_sin_avanzar(app):
    scene, timer = _scene_with_coil(24, cls=TimerCoilTON)
    CircuitSimulator(scene).step(0.1)
    assert not timer.energized
    assert timer.remaining_sec == timer.delay_sec
    assert len(_warnings(scene)) == 1


def test_guardar_abrir_y_adaptar_tension_nominal(app):
    scene, coil = _scene_with_coil(24)
    data = serialize_scene_to_dict(scene)
    coil_data = next(c for c in data["components"]
                     if c["type"] == "ContactorCoil")
    assert coil_data["nominal_voltage"] == 24.0
    restored = SchematicScene()
    restore_scene_from_dict(restored, json.loads(json.dumps(data)))
    reloaded = next(x for x in restored.items()
                    if isinstance(x, ContactorCoil))
    assert reloaded.nominal_voltage == 24.0

    adapted = adapt_cade(data)
    assert adapted.circuit.coils[0].nominal_voltage == 24.0
    # Todos los archivos anteriores sin el campo siguen siendo a 230 V.
    coil_data.pop("nominal_voltage")
    old = SchematicScene()
    restore_scene_from_dict(old, data)
    assert next(x for x in old.items()
                if isinstance(x, ContactorCoil)).nominal_voltage == 230.0


def test_valores_invalidos_no_se_aceptan_en_archivos(app):
    scene, coil = _scene_with_coil(24)
    data = serialize_scene_to_dict(scene)
    coil_data = next(c for c in data["components"]
                     if c["type"] == "ContactorCoil")
    for value in (0, -20, 2000, "texto", None):
        coil_data["nominal_voltage"] = value
        with pytest.raises(ValueError, match="Tensión nominal"):
            restore_scene_from_dict(SchematicScene(), data)
        with pytest.raises(CadeAdapterError, match="Tensión nominal"):
            adapt_cade(data)


def test_propiedades_perm_iten_editar_tension(app):
    window = MainWindow()
    coil = ContactorCoil("KM1")
    window.scene.addItem(coil)
    coil.setSelected(True)
    window.refresh_properties_panel()
    assert window.prop_comp_voltage.value() == 230.0
    window.prop_comp_voltage.setValue(24.0)
    window._apply_comp_props()
    assert coil.nominal_voltage == 24.0
    assert window.current_tab().dirty
    # El test no debe abrir un diálogo modal de "guardar cambios".
    window.current_tab().dirty = False
    window.close()
