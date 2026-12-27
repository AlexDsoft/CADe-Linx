"""Regresión: simular una avería no puede mover el esquema del alumno.

Las capturas de la incidencia mostraban todos los símbolos desplazados
juntos tras detener: se comprueba por separado la geometría persistida
y el encuadre del QGraphicsView.
"""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PyQt6.QtCore import QPointF, QPoint, Qt
from PyQt6.QtWidgets import QApplication, QGraphicsItem
from PyQt6.QtTest import QTest

from components.base import Wire, FreeTextItem
from components.library import (
    AuxContactNO, ContactorCoil, PowerSupply1P,
    PushButtonNC, PushButtonNO,
)
from engine.storage import serialize_scene_to_dict
from ui.main_window import MainWindow


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def center_of_view(view):
    return view.mapToScene(view.viewport().rect().center())


def assert_same_camera(view, expected, tolerance=3):
    now = center_of_view(view)
    assert abs(now.x() - expected.x()) <= tolerance, (now, expected)
    assert abs(now.y() - expected.y()) <= tolerance, (now, expected)


def prepare_faulty_sheet(window):
    """Caso de alumno con componentes conectados y otros sueltos."""
    scene = window.scene
    supply = PowerSupply1P("X1")
    stop = PushButtonNC("S0")
    start = PushButtonNO("S1")
    auxiliary = AuxContactNO("KM1")
    coil = ContactorCoil("KM1")
    for item, x, y in (
        (supply, 800, 170),
        (stop, 800, 360),
        (start, 570, 360),
        (auxiliary, 990, 510),
        (coil, 800, 690),
    ):
        item.setPos(QPointF(x, y))
        scene.addItem(item)
    cables = [
        Wire(supply.t_l.scene_pos(), supply.t_n.scene_pos()),
        Wire(stop.terminals[1].scene_pos(), auxiliary.terminals[0].scene_pos()),
        Wire(auxiliary.terminals[1].scene_pos(), coil.terminals[0].scene_pos()),
    ]
    for wire in cables:
        scene.addItem(wire)
    return supply, start, cables


def test_cortocircuito_no_mueve_componentes_cables_ni_camara(app):
    window = MainWindow()
    window.resize(1250, 850)
    window.show()
    app.processEvents()
    view = window.view
    supply, start, wires = prepare_faulty_sheet(window)
    view.centerOn(QPointF(950, 620))
    app.processEvents()

    original_camera = center_of_view(view)
    original_zoom = view.transform().m11()
    original_scene_rect = window.scene.sceneRect()
    original_geometry = serialize_scene_to_dict(window.scene)
    original_undo = list(view.undo_stack)
    original_dirty = window.current_tab().dirty

    for cycle in range(2):
        window.start_simulation()
        app.processEvents()
        assert window._simulation_fault_paused
        assert window.diagnostic_panel.isVisible()
        assert window._diagnostics[0].code == "CORTOCIRCUITO_FASE_NEUTRO"

        # La primera selección automática NO debe saltar a otra zona.
        assert_same_camera(view, original_camera)
        assert serialize_scene_to_dict(window.scene) == original_geometry

        window.stop_simulation()
        app.processEvents()
        assert serialize_scene_to_dict(window.scene) == original_geometry
        assert window.scene.sceneRect() == original_scene_rect
        assert view.transform().m11() == original_zoom
        assert_same_camera(view, original_camera)
        assert list(view.undo_stack) == original_undo
        assert window.current_tab().dirty == original_dirty
        assert supply.pos() == QPointF(800, 170)
        assert start.pos() == QPointF(570, 360)
        assert wires[0].p1 == supply.t_l.scene_pos()
        assert wires[0].p2 == supply.t_n.scene_pos()
        assert all(w.diagnostic_level is None for w in wires)
    window.close()


def test_localizacion_manual_de_error_y_restauracion_del_encuadre(app):
    window = MainWindow()
    window.resize(1180, 780)
    window.show()
    app.processEvents()
    prepare_faulty_sheet(window)
    view = window.view
    view.centerOn(QPointF(1160, 790))
    app.processEvents()
    initial = center_of_view(view)

    window.start_simulation()
    app.processEvents()
    assert_same_camera(view, initial)
    assert window.diagnostics_list.count() > 0

    # Solo una acción explícita del alumno debe navegar al fallo.
    window._navigate_diagnostic(window.diagnostics_list.item(0))
    app.processEvents()
    navigated = center_of_view(view)
    assert abs(navigated.x() - initial.x()) > 20 or abs(navigated.y() - initial.y()) > 20

    window.stop_simulation()
    app.processEvents()
    assert_same_camera(view, initial)
    window.close()


def test_stop_restores_positions_if_some_runtime_code_moves_items(app):
    """También proteger ante cambios accidentales reales, no solo el encuadre."""
    window = MainWindow()
    window.resize(1150, 800)
    window.show()
    app.processEvents()
    supply, start, wires = prepare_faulty_sheet(window)
    label = FreeTextItem("PRUEBA DEL ALUMNO")
    label.setPos(QPointF(480, 850))
    window.scene.addItem(label)
    view = window.view
    before = serialize_scene_to_dict(window.scene)
    before_rect = window.scene.sceneRect()
    before_dirty = window.current_tab().dirty
    window.start_simulation()
    assert window._simulation_fault_paused

    # Simular una regresión futura: una rutina desplaza accidentalmente
    # objetos y rompe los extremos de cable con geometría independiente.
    window.scene._suppress_elastic = True
    try:
        supply.setPos(supply.pos() + QPointF(80, 120))
        start.setPos(start.pos() + QPointF(-40, 30))
        label.setPos(label.pos() + QPointF(100, 40))
        wires[1].prepareGeometryChange()
        wires[1].p1 += QPointF(50, 0)
        wires[1].p2 += QPointF(0, 80)
        wires[1].update()
        window.scene.setSceneRect(0, 0, 2300, 1700)
    finally:
        window.scene._suppress_elastic = False

    assert serialize_scene_to_dict(window.scene) != before
    window.stop_simulation()
    app.processEvents()
    assert serialize_scene_to_dict(window.scene) == before
    assert window.scene.sceneRect() == before_rect
    assert window.current_tab().dirty == before_dirty
    assert window._simulation_geometry_repairs >= 4
    assert not window.sim_timer.isActive()
    window.close()


def test_stop_does_not_create_connections_that_student_did_not_draw(app):
    """No se reconectan automáticamente bornes abiertos durante el reset."""
    window = MainWindow()
    window.show()
    app.processEvents()
    source = PowerSupply1P("X1")
    source.setPos(QPointF(240, 160))
    stop = PushButtonNC("S0")
    stop.setPos(QPointF(240, 440))
    window.scene.addItem(source)
    window.scene.addItem(stop)
    before = serialize_scene_to_dict(window.scene)
    assert before["wires"] == []
    window.start_simulation()
    window.stop_simulation()
    app.processEvents()
    assert serialize_scene_to_dict(window.scene) == before
    assert len([w for w in window.scene.items() if isinstance(w, Wire)]) == 0
    window.close()


def test_simulation_disables_drag_and_restores_editor_movability(app):
    """Pulsar un componente no debe poder arrastrarlo en simulación."""
    window = MainWindow()
    window.resize(1150, 800)
    window.show()
    app.processEvents()
    source, start, wires = prepare_faulty_sheet(window)
    view = window.view
    before = serialize_scene_to_dict(window.scene)
    flag = QGraphicsItem.GraphicsItemFlag.ItemIsMovable
    assert bool(source.flags() & flag)
    assert bool(start.flags() & flag)

    window.start_simulation()
    assert window._simulation_fault_paused
    assert not bool(source.flags() & flag)
    assert not bool(start.flags() & flag)
    p = view.mapFromScene(source.scenePos())
    QTest.mousePress(view.viewport(), Qt.MouseButton.LeftButton, pos=p)
    QTest.mouseMove(view.viewport(), p + QPoint(40, 50))
    QTest.mouseRelease(
        view.viewport(), Qt.MouseButton.LeftButton, pos=p + QPoint(40, 50)
    )
    app.processEvents()
    assert serialize_scene_to_dict(window.scene) == before

    window.stop_simulation()
    assert bool(source.flags() & flag)
    assert bool(start.flags() & flag)
    assert serialize_scene_to_dict(window.scene) == before
    window.close()
