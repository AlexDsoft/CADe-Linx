"""Panel de diagnóstico: fallos visibles en la propia interfaz del alumno."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PyQt6.QtCore import QPointF
from PyQt6.QtWidgets import QApplication

from components.base import Wire
from components.library import (
    ContactorCoil, Motor3P, PowerSupply1P, PowerSupply3P,
)
from ui.main_window import MainWindow


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def test_corto_pausa_simulacion_y_resalta_cable(app):
    window = MainWindow()
    source = PowerSupply1P("X1")
    source.setPos(QPointF(200, 150))
    window.scene.addItem(source)
    wire = Wire(source.t_l.scene_pos(), source.t_n.scene_pos())
    window.scene.addItem(wire)

    window.start_simulation()
    assert window._simulation_fault_paused
    assert not window.sim_timer.isActive()
    assert window.diagnostic_panel.isVisible() or not window.isVisible()
    assert window.diagnostics_list.count() > 0
    assert window._diagnostics[0].code == "CORTOCIRCUITO_FASE_NEUTRO"
    assert wire.diagnostic_level == "error"
    assert window.btn_stop.isEnabled()
    assert "Fallo eléctrico" in window.lbl_mode.text()
    assert window.btn_diagnostics.isVisible() or not window.isVisible()
    # Tras ocultar el panel se puede abrir sin reiniciar la simulación.
    window.btn_diagnostics.click()
    assert not window.diagnostic_panel.isVisible()
    window.btn_diagnostics.click()
    assert window.diagnostic_panel.isVisible() or not window.isVisible()
    assert window._diagnostics[0].code == "CORTOCIRCUITO_FASE_NEUTRO"

    window.stop_simulation()
    assert wire.diagnostic_level is None
    assert window.diagnostics_list.count() == 0
    assert not window._simulation_fault_paused
    window.close()


def test_motor_con_fase_ausente_muestra_aviso_sin_parar_simulacion(app):
    window = MainWindow()
    source = PowerSupply3P("X3")
    source.setPos(QPointF(300, 100))
    motor = Motor3P("M1")
    motor.setPos(QPointF(300, 350))
    window.scene.addItem(source)
    window.scene.addItem(motor)
    for i, t in enumerate((source.t_l1, source.t_l2)):
        window.scene.addItem(Wire(
            t.scene_pos(), motor.terminals[i].scene_pos()
        ))

    window.start_simulation()
    assert window.sim_timer.isActive()
    assert not window._simulation_fault_paused
    assert "PERDIDA_FASE" in {d.code for d in window._diagnostics}
    row = next(i for i, d in enumerate(window._diagnostics)
               if d.code == "PERDIDA_FASE")
    window.diagnostics_list.setCurrentRow(row)
    assert motor.diagnostic_level == "warning"
    window.stop_simulation()
    window.close()


def test_motor_sin_alimentacion_no_muestra_averia_falsa(app):
    window = MainWindow()
    window.scene.addItem(Motor3P("M1"))
    window.start_simulation()
    assert not window._simulation_fault_paused
    assert not window._diagnostics
    assert not window.diagnostic_panel.isVisible()
    window.stop_simulation()
    window.close()


def test_propiedades_bloqueadas_si_simulacion_pausada_por_corto(app):
    """Pausar por fallo no debe permitir editar como si estuviera detenido."""
    window = MainWindow()
    source = PowerSupply1P("X1")
    source.setPos(QPointF(200, 150))
    window.scene.addItem(source)
    window.scene.addItem(Wire(
        source.t_l.scene_pos(), source.t_n.scene_pos()
    ))
    window.start_simulation()
    assert window._simulation_fault_paused
    assert not window.sim_timer.isActive()
    source.setSelected(True)
    window.refresh_properties_panel()
    assert not window.grp_prop_comp.isEnabled()

    label_before = source.label
    window.prop_comp_label.setText("MODIFICADO")
    window._apply_comp_props()
    assert source.label == label_before

    window.stop_simulation()
    source.setSelected(True)
    window.refresh_properties_panel()
    assert window.grp_prop_comp.isEnabled()
    window.close()


def test_aviso_tension_bobina_resalta_sin_pausar(app):
    """Una bobina de 24 V conectada a 230 V no cierra el contactor."""
    window = MainWindow()
    source = PowerSupply1P("X1")
    source.setPos(QPointF(300, 120))
    coil = ContactorCoil("KM1")
    coil.nominal_voltage = 24.0
    coil.setPos(QPointF(300, 400))
    window.scene.addItem(source)
    window.scene.addItem(coil)
    window.scene.addItem(Wire(
        source.t_l.scene_pos(), coil.terminals[0].scene_pos()
    ))
    window.scene.addItem(Wire(
        source.t_n.scene_pos(), coil.terminals[1].scene_pos()
    ))
    window.start_simulation()
    assert window.sim_timer.isActive()
    assert not coil.energized
    warnings = [d for d in window._diagnostics
                if d.code == "TENSION_INCORRECTA_BOBINA"]
    assert len(warnings) == 1
    assert "24 V" in warnings[0].detail
    assert "230 V" in warnings[0].detail
    assert warnings[0].severity == "warning"
    row = next(i for i, d in enumerate(window._diagnostics)
               if d.code == "TENSION_INCORRECTA_BOBINA")
    window.diagnostics_list.setCurrentRow(row)
    assert coil.diagnostic_level == "warning"
    window.stop_simulation()
    assert coil.diagnostic_level is None
    window.close()
