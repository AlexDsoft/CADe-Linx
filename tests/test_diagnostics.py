"""Diagnóstico de errores hechos por el alumno, sin plantilla resuelta."""
import json
import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PyQt6.QtCore import QPointF
from PyQt6.QtWidgets import QApplication

from canvas.sheet import SchematicScene
from components.base import Wire
from components.library import (
    Breaker3P, Motor3P, PowerSupply1P, PowerSupply3P, PowerSupply3PN,
)
from engine.diagnostics import analyze_scene, SHORT_CIRCUIT_CODES
from engine.simulator import CircuitSimulator
from engine.storage import restore_scene_from_dict


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def draw(scene, a, b):
    wire = Wire(a, b)
    scene.addItem(wire)
    return wire


def codes(scene):
    return {d.code for d in analyze_scene(scene)}


def test_cortocircuito_monofasico_indica_ruta_y_no_alimenta_carga(app):
    scene = SchematicScene()
    source = PowerSupply1P("X1")
    source.setPos(QPointF(120, 120))
    scene.addItem(source)
    offending = draw(scene, source.t_l.scene_pos(), source.t_n.scene_pos())
    CircuitSimulator(scene).step()
    issues = analyze_scene(scene)
    short = next(d for d in issues if d.code == "CORTOCIRCUITO_FASE_NEUTRO")
    assert short.severity == "error"
    assert offending in short.wires
    assert source in short.components
    assert "L1" in short.detail and "N" in short.detail
    assert short.point is not None


def test_corto_entre_fases_solo_si_cierra_magnetotermico(app):
    scene = SchematicScene()
    source = PowerSupply3P("X3")
    source.setPos(QPointF(300, 100))
    breaker = Breaker3P("QF1")
    breaker.setPos(QPointF(300, 220))
    scene.addItem(source)
    scene.addItem(breaker)
    for i, t in enumerate((source.t_l1, source.t_l2, source.t_l3)):
        draw(scene, t.scene_pos(), breaker.terminals[2 * i].scene_pos())
    draw(scene, breaker.terminals[1].scene_pos(),
         breaker.terminals[3].scene_pos())
    sim = CircuitSimulator(scene)
    sim.step()
    assert "CORTOCIRCUITO_ENTRE_FASES" not in codes(scene)
    breaker.active_state = True
    sim.step()
    issue = next(
        d for d in analyze_scene(scene)
        if d.code == "CORTOCIRCUITO_ENTRE_FASES"
    )
    assert issue.severity == "error" and issue.wires
    assert breaker in issue.components


def test_motor_parado_no_genera_avisos(app):
    scene = SchematicScene()
    motor = Motor3P("M1")
    scene.addItem(motor)
    CircuitSimulator(scene).step()
    assert analyze_scene(scene) == ()


def test_motor_con_dos_fases_se_simula_sin_avisos(app):
    scene = SchematicScene()
    source = PowerSupply3P("X3")
    source.setPos(QPointF(300, 100))
    motor = Motor3P("M1")
    motor.setPos(QPointF(300, 350))
    scene.addItem(source)
    scene.addItem(motor)
    draw(scene, source.t_l1.scene_pos(), motor.terminals[0].scene_pos())
    draw(scene, source.t_l2.scene_pos(), motor.terminals[1].scene_pos())
    CircuitSimulator(scene).step()
    assert analyze_scene(scene) == ()  # Sin evaluación de conexiones incompletas.


def test_extremo_libre_no_genera_avisos(app):
    scene = SchematicScene()
    wire = draw(scene, QPointF(80, 80), QPointF(80, 180))
    assert analyze_scene(scene) == ()


def test_derivacion_sin_nodo_no_genera_aviso(app):
    scene = SchematicScene()
    draw(scene, QPointF(100, 100), QPointF(100, 300))
    branch = draw(scene, QPointF(100, 200), QPointF(200, 200))
    assert analyze_scene(scene) == ()


def test_cruce_sin_union_no_es_cortocircuito(app):
    scene = SchematicScene()
    source = PowerSupply1P("X1")
    source.setPos(QPointF(200, 50))
    scene.addItem(source)
    draw(scene, source.t_l.scene_pos(), QPointF(190, 300))
    draw(scene, source.t_n.scene_pos(), QPointF(400, 70))
    draw(scene, QPointF(300, 30), QPointF(300, 200))
    CircuitSimulator(scene).step()
    assert not any(
        d.code.startswith("CORTOCIRCUITO")
        for d in analyze_scene(scene)
    )


@pytest.mark.parametrize("filename", [
    "inversion_giro_kmf_kmr.cade",
    "arranque_estrella_triangulo_temporizado.cade",
])
def test_ejemplos_correctos_no_dan_falsos_cortocircuitos(app, filename):
    example = Path(__file__).resolve().parents[1] / "examples" / filename
    data = json.loads(example.read_text(encoding="utf-8"))
    scene = SchematicScene()
    restore_scene_from_dict(scene, data)
    sim = CircuitSimulator(scene)
    sim.step()
    assert not any(d.severity == "error" for d in analyze_scene(scene))


def test_union_neutro_tierra_no_es_cortocircuito_ni_aviso(app):
    scene = SchematicScene()
    source = PowerSupply3PN("X3")
    source.setPos(QPointF(300, 100))
    scene.addItem(source)
    draw(scene, source.t_n.scene_pos(), source.t_pe.scene_pos())
    CircuitSimulator(scene).step()
    assert analyze_scene(scene) == ()


@pytest.mark.parametrize("filename", [
    "inversion_giro_kmf_kmr.cade",
    "arranque_estrella_triangulo_temporizado.cade",
])
def test_maniobras_correctas_no_disparan_diagnosticos_criticos(app, filename):
    """La detección no debe impedir ejercicios válidos en estado activo."""
    data = json.loads((
        Path(__file__).resolve().parents[1] / "examples" / filename
    ).read_text(encoding="utf-8"))
    sc = SchematicScene()
    restore_scene_from_dict(sc, data)
    sim = CircuitSimulator(sc)
    sim.reset()
    breakers = {
        comp.label: comp for comp in sc.items()
        if comp.__class__.__name__ in ("Breaker1P", "Breaker3P")
    }
    for qf in breakers.values():
        qf.active_state = True
    start = next(
        c for c in sc.items()
        if c.__class__.__name__ == "PushButtonNO" and c.label == "S1"
    )
    stop = next(
        c for c in sc.items()
        if c.__class__.__name__ == "PushButtonNC" and c.label == "S0"
    )
    for _ in range(3):
        sim.step(0.1)
        assert not any(d.severity == "error" for d in analyze_scene(sc))
    start.active_state = True
    for _ in range(5):
        sim.step(0.1)
        assert not any(d.severity == "error" for d in analyze_scene(sc))
    start.active_state = False
    for _ in range(36):
        sim.step(0.1)
        assert not any(d.severity == "error" for d in analyze_scene(sc))
    stop.active_state = True
    for _ in range(5):
        sim.step(0.1)
        assert not any(d.severity == "error" for d in analyze_scene(sc))


def test_solo_codigos_de_cortocircuito_en_cualquier_estado(app):
    """Contrato: la capa de avisos nunca evalúa calidad del esquema."""
    sc = SchematicScene()
    source = PowerSupply3PN("X3")
    source.setPos(QPointF(300, 100))
    sc.addItem(source)
    m = Motor3P("M1")
    m.setPos(QPointF(300, 450))
    sc.addItem(m)
    draw(sc, source.t_l1.scene_pos(), m.terminals[0].scene_pos())
    draw(sc, QPointF(500, 300), QPointF(500, 350))  # Extremo libre.
    CircuitSimulator(sc).step()
    assert analyze_scene(sc) == ()

    bridge = draw(sc, source.t_l1.scene_pos(), source.t_l2.scene_pos())
    CircuitSimulator(sc).step()
    diagnostics = analyze_scene(sc)
    assert len(diagnostics) == 1
    assert diagnostics[0].code == "CORTOCIRCUITO_ENTRE_FASES"
    assert all(d.code in SHORT_CIRCUIT_CODES and d.severity == "error"
               for d in diagnostics)
    assert bridge in diagnostics[0].wires


def test_fase_tierra_es_cortocircuito_en_el_modelo(app):
    sc = SchematicScene()
    source = PowerSupply3PN("X3")
    source.setPos(QPointF(300, 100))
    sc.addItem(source)
    wire = draw(sc, source.t_l1.scene_pos(), source.t_pe.scene_pos())
    CircuitSimulator(sc).step()
    issues = analyze_scene(sc)
    assert len(issues) == 1
    assert issues[0].code == "CONTACTO_FASE_TIERRA"
    assert issues[0].severity == "error"
    assert wire in issues[0].wires
