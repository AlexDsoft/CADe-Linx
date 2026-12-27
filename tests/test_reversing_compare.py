"""Inversión de giro con geometría .cade: comparación de ambos motores."""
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
    AuxContactNO, AuxContactNC, AuxThermalNC,
    Contactor3P, ContactorCoil, Motor3P,
    PowerSupply1P, PowerSupply3P, PushButtonNC, PushButtonNO,
    ThermalRelay3P,
)
from engine.cade_adapter import adapt_cade
from engine.digital_core import DigitalSimulator
from engine.legacy_compare import compare_file, compare_cade
from engine.storage import serialize_scene_to_dict


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def reversing_cade():
    """Mando x=100..620, fuerza x=980..1470; dos KM con dos fases cruzadas."""
    sc = SchematicScene()
    ctrl = PowerSupply1P("X1")
    stop = PushButtonNC("S0")
    thermal_aux = AuxThermalNC("F1")
    start_f = PushButtonNO("S1")
    start_r = PushButtonNO("S2")
    hold_f = AuxContactNO("KMF")
    hold_r = AuxContactNO("KMR")
    lock_r = AuxContactNC("KMR")
    lock_f = AuxContactNC("KMF")
    coil_f = ContactorCoil("KMF")
    coil_r = ContactorCoil("KMR")
    supply = PowerSupply3P("X3")
    power_f = Contactor3P("KMF")
    power_r = Contactor3P("KMR")
    overload = ThermalRelay3P("F1")
    motor = Motor3P("M1")

    components = (
        (ctrl, 100, 50), (stop, 100, 150), (thermal_aux, 100, 250),
        (start_f, 100, 400), (hold_f, 260, 400),
        (start_r, 480, 400), (hold_r, 620, 400),
        (lock_r, 100, 540), (lock_f, 480, 540),
        (coil_f, 100, 650), (coil_r, 480, 650),
        (supply, 1100, 100), (power_f, 1000, 250),
        (power_r, 1450, 250), (overload, 1200, 400),
        (motor, 1200, 570),
    )
    for comp, x, y in components:
        comp.setPos(QPointF(x, y))
        sc.addItem(comp)

    def wire(a, b, color="PHASE"):
        sc.addItem(Wire(
            a.scene_pos() if hasattr(a, "scene_pos") else QPointF(*a),
            b.scene_pos() if hasattr(b, "scene_pos") else QPointF(*b),
            color,
        ))

    # Parte común del mando: PARO y F1 (95-96) antes de ambos arranques.
    wire(ctrl.t_l, stop.terminals[0])
    wire(stop.terminals[1], thermal_aux.terminals[0])
    wire(thermal_aux.terminals[1], start_f.terminals[0])
    wire(start_f.terminals[0], hold_f.terminals[0])
    wire(hold_f.terminals[0], start_r.terminals[0])
    wire(start_r.terminals[0], hold_r.terminals[0])

    # Marcha directa S1 + KM F auxiliar NA en paralelo; bloqueo KMR NC.
    wire(start_f.terminals[1], hold_f.terminals[1])
    wire(start_f.terminals[1], lock_r.terminals[0])
    wire(hold_f.terminals[1], lock_r.terminals[0])
    wire(lock_r.terminals[1], coil_f.terminals[0])

    # Marcha inversa S2 + KM R auxiliar NA en paralelo; bloqueo KMF NC.
    wire(start_r.terminals[1], hold_r.terminals[1])
    wire(start_r.terminals[1], lock_f.terminals[0])
    wire(hold_r.terminals[1], lock_f.terminals[0])
    wire(lock_f.terminals[1], coil_r.terminals[0])

    # Neutro común en bus inferior alejado de los contactos.
    wire(coil_f.terminals[1], (100, 760), "NEUTRAL")
    wire((100, 760), (480, 760), "NEUTRAL")
    wire(coil_r.terminals[1], (480, 760), "NEUTRAL")
    wire((480, 760), (700, 760), "NEUTRAL")
    wire((700, 760), (700, 70), "NEUTRAL")
    wire((700, 70), ctrl.t_n, "NEUTRAL")

    # Alimentación paralela a ambos contactores; salida inversa L1/L3.
    for index in range(3):
        p = index * 2
        wire(supply.terminals[index], power_f.terminals[p])
        wire(supply.terminals[index], power_r.terminals[p])
        wire(power_f.terminals[p + 1], overload.terminals[p])
        reversed_index = (2, 1, 0)[index]
        wire(power_r.terminals[p + 1], overload.terminals[2 * reversed_index])
        wire(overload.terminals[p + 1], motor.terminals[index])

    return serialize_scene_to_dict(sc)


def test_inversion_cade_motores_coinciden_en_maniobras_validas(app, tmp_path):
    data = reversing_cade()
    assert len(data["components"]) == 16

    adapted = adapt_cade(data)
    assert len(adapted.circuit.motors) == 1
    assert len(adapted.circuit.coils) == 2
    assert len(adapted.circuit.three_phase_sources) == 1
    assert adapted.input_ids.keys() == {"S0", "S1", "S2", "F1"}

    path = tmp_path / "inversion_giro.cade"
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    events = [
        {},
        {"S1": True},
        {"S1": False},
        {"S2": True},  # Pedido inverso bloqueado durante marcha directa
        {"S2": False},
        {"S0": True},  # Parar antes de invertir
        {"S0": False},
        {"S2": True},
        {"S2": False},
        {"S1": True},  # Pedido directo bloqueado durante marcha inversa
        {"S1": False},
        {"F1": True},  # Térmico: paro en inversa
        {"F1": False},
    ]
    snapshots = compare_file(path, events)
    assert all(not row.differences for row in snapshots), [
        (idx, row.differences) for idx, row in enumerate(snapshots)
    ]
    expected = [
        (False, False), (True, False), (True, False),
        (True, False), (True, False), (False, False),
        (False, False), (False, True), (False, True),
        (False, True), (False, True), (False, False),
        (False, False),
    ]
    assert [
        (s.digital_states["KMF"], s.digital_states["KMR"])
        for s in snapshots
    ] == expected
    assert [
        s.digital_states["MOTOR:M1"] for s in snapshots
    ] == [f or r for f, r in expected]
    assert json.loads(path.read_text(encoding="utf-8")) == data


def test_cade_direccion_directa_inversa_y_simultaneidad(app):
    adapted = adapt_cade(reversing_cade())
    sim = DigitalSimulator(adapted.circuit)
    inp = adapted.input_ids

    forward = sim.step({inp["S1"]: True})
    assert forward.stable
    assert forward.motor_directions == {"M1": "DIRECTA"}

    sim.step({inp["S0"]: True})
    reverse = sim.step({inp["S2"]: True})
    assert reverse.stable
    assert reverse.motor_directions == {"M1": "INVERSA"}

    # Ambas órdenes desde reposo: el solver no declara un giro seguro.
    sim.reset()
    simultaneous = sim.step({inp["S1"]: True, inp["S2"]: True})
    assert not simultaneous.stable
    assert not simultaneous.running_motors
    assert not simultaneous.energized_coils
    assert {x.code for x in simultaneous.diagnostics} & {
        "SHORT_CIRCUIT", "UNSTABLE_LOOP"
    }


def test_ejemplo_cade_publicado_en_repositorio(app):
    """El archivo compartido en GitHub debe abrir y reproducir los dos giros."""
    path = (Path(__file__).resolve().parents[1]
            / "examples" / "inversion_giro_kmf_kmr.cade")
    text_original = path.read_text(encoding="utf-8")
    data = json.loads(text_original)
    assert len(data["components"]) == 18
    assert len(data["wires"]) == 64
    assert len(data["texts"]) == 2

    # Disposición docente obligatoria: fuerza izquierda, mando derecha.
    force_types = {
        "PowerSupply3P", "Breaker3P", "Contactor3P",
        "ThermalRelay3P", "Motor3P",
    }
    left = [c["x"] for c in data["components"] if c["type"] in force_types]
    right = [c["x"] for c in data["components"] if c["type"] not in force_types]
    assert max(left) < min(right)
    assert data["metadata"]["system"] == "FUERZA IZQUIERDA / MANDO DERECHA"

    # Protección en fuerza; en mando QF2 -> F1 95-96 -> S0 PARO.
    parts = {(c["type"], c["label"]): c for c in data["components"]}
    assert parts[("PowerSupply3P", "X3")]["y"] < parts[("Breaker3P", "QF1")]["y"]
    assert parts[("Breaker3P", "QF1")]["y"] < parts[("Contactor3P", "KMF")]["y"]
    assert parts[("PowerSupply1P", "X1")]["y"] < parts[("Breaker1P", "QF2")]["y"]
    assert (parts[("Breaker1P", "QF2")]["y"]
            < parts[("AuxThermalNC", "F1")]["y"]
            < parts[("PushButtonNC", "S0")]["y"]
            < parts[("PushButtonNO", "S1")]["y"])

    # No se admiten diagonales, trazos nulos ni conexiones redundantes.
    unique_edges = set()
    for w in data["wires"]:
        a, b = (w["x1"], w["y1"]), (w["x2"], w["y2"])
        assert a != b
        assert a[0] == b[0] or a[1] == b[1]
        key = tuple(sorted((a, b)))
        assert key not in unique_edges
        unique_edges.add(key)

    steps = compare_file(path, [
        {}, {"QF1": True, "QF2": True},
        {"S1": True}, {"S1": False},
        {"S0": True}, {"S0": False},
        {"S2": True}, {"S2": False},
    ])
    assert all(not row.differences for row in steps), [
        (idx, row.differences) for idx, row in enumerate(steps)
    ]
    assert steps[0].digital_states["MOTOR:M1"] is False
    assert steps[2].digital_directions == {"M1": "DIRECTA"}
    assert steps[6].digital_directions == {"M1": "INVERSA"}
    assert not steps[-1].differences
    assert path.read_text(encoding="utf-8") == text_original


def test_magnetotermicos_mando_y_fuerza_ambos_motores(app):
    """QF2 corta el mando; QF1 corta la potencia, sin falsos arranques."""
    path = (Path(__file__).resolve().parents[1]
            / "examples" / "inversion_giro_kmf_kmr.cade")
    # QF2 cerrado y QF1 abierto: bobina activada, pero sin tensión a M1.
    sequence = [
        {},
        {"QF2": True},
        {"S1": True},
        {"QF1": True},
        {"S1": False},
        {"QF2": False},
        {"QF2": True},
        {"S2": True},
        {"S2": False},
        {"F1": True},
        {"F1": False},
    ]
    results = compare_file(path, sequence)
    assert all(not s.differences for s in results), [
        (i, s.differences) for i, s in enumerate(results)
    ]
    assert results[2].digital_states["KMF"] is True
    assert results[2].digital_states["MOTOR:M1"] is False
    assert results[3].digital_states["MOTOR:M1"] is True
    assert results[5].digital_states["KMF"] is False
    assert results[5].digital_states["MOTOR:M1"] is False
    assert results[6].digital_states["MOTOR:M1"] is False
    assert results[7].digital_directions == {"M1": "INVERSA"}
    assert results[9].digital_states["MOTOR:M1"] is False
    assert results[10].digital_states["MOTOR:M1"] is False
