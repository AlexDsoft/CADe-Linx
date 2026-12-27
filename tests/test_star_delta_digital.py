"""Conmutación estrella-triángulo en el núcleo independiente de Qt."""
import json
from pathlib import Path
from dataclasses import replace

from engine.cade_adapter import adapt_cade
from engine.digital_core import (
    Circuit, Contact, DigitalSimulator, Motor3P_YD, TimerTON,
    VoltageSource3P, Wire,
)


EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "arranque_estrella_triangulo_temporizado.cade"


def make():
    data = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    adapted = adapt_cade(data)
    sim = DigitalSimulator(adapted.circuit)
    return data, adapted, sim


def powered(inp):
    return {inp["QF1"]: True, inp["QF2"]: True}


def test_y_delta_adapts_timer_motor_6_and_protections():
    data, adapted, sim = make()
    assert len(data["components"]) == 21
    assert len(adapted.circuit.yd_motors) == 1
    assert len(adapted.circuit.timers) == 1
    assert len(adapted.circuit.coils) == 3
    assert adapted.circuit.timers[0].delay_sec == 3.0
    assert adapted.circuit.break_before_make == (("KMY", "KMD"),)
    assert {"QF1", "QF2", "F1", "S0", "S1"} <= adapted.input_ids.keys()


def test_y_delta_starts_in_star_then_changes_to_delta():
    _, adapted, sim = make()
    inp = adapted.input_ids
    assert sim.step().motor_modes == {"M1": "PARADO"}

    switches = powered(inp)
    for _ in range(3):
        snap = sim.step(switches)
    assert not snap.running_motors

    start = {**switches, inp["S1"]: True}
    for _ in range(5):
        snap = sim.step(start)
    assert snap.stable
    assert snap.motor_modes == {"M1": "ESTRELLA"}
    assert {"KM1", "KMY"} <= snap.energized_coils
    assert "KMD" not in snap.energized_coils
    assert 0 < snap.timer_elapsed["KT1"] < 3.0

    timeline = []
    for _ in range(45):
        snap = sim.step(switches, dt_sec=0.1)
        timeline.append((
            "KMY" in snap.energized_coils,
            "KMD" in snap.energized_coils,
            snap.motor_modes["M1"],
        ))
        assert snap.stable, snap.diagnostics
        assert not snap.diagnostics
    assert not any(y and delta for y, delta, _ in timeline)
    assert any(mode == "ESTRELLA" for _, _, mode in timeline)
    assert any(mode == "TRIANGULO" for _, _, mode in timeline)
    assert timeline[-1] == (False, True, "TRIANGULO")
    first_delta = next(i for i, (_, d, _) in enumerate(timeline) if d)
    assert any(not y and not d for y, d, _ in timeline[:first_delta])


def test_stop_overload_and_control_breaker_clear_timer_and_prevent_restart():
    _, adapted, sim = make()
    inp = adapted.input_ids
    base = powered(inp)
    for _ in range(4):
        sim.step({**base, inp["S1"]: True})
    for _ in range(32):
        snap = sim.step(base)
    assert snap.motor_modes["M1"] == "TRIANGULO"

    for cut in (
        {**base, inp["S0"]: True},
        {**base, inp["F1"]: True},
        {inp["QF1"]: True, inp["QF2"]: False},
    ):
        sim.reset()
        for _ in range(4):
            sim.step({**base, inp["S1"]: True})
        result = sim.step(cut)
        assert not result.energized_coils
        assert result.motor_modes["M1"] == "PARADO"
        assert result.timer_elapsed["KT1"] == 0.0
        assert sim.step(base).motor_modes["M1"] == "PARADO"

    sim.reset()
    for _ in range(5):
        snap = sim.step({inp["QF1"]: False, inp["QF2"]: True, inp["S1"]: True})
    assert "KM1" in snap.energized_coils
    assert snap.motor_modes["M1"] == "PARADO"


def test_invalid_delta_bridge_is_not_classified_as_running():
    circuit = Circuit(
        three_phase_sources=(
            VoltageSource3P("X3", "L1", "L2", "L3"),
        ),
        yd_motors=(
            Motor3P_YD("M1", "U1", "V1", "W1", "W2", "U2", "V2"),
        ),
        wires=(
            Wire("L1", "U1"), Wire("L2", "V1"), Wire("L3", "W1"),
            Wire("L2", "W2"), Wire("L1", "U2"), Wire("L3", "V2"),
        ),
    )
    snap = DigitalSimulator(circuit).step()
    assert snap.stable
    assert snap.motor_modes == {"M1": "PARADO"}
    assert "INVALID_YD_CONNECTION" in {d.code for d in snap.diagnostics}


def test_both_y_and_delta_power_contacts_closing_is_short_circuit():
    _, adapted, _ = make()
    circuit = adapted.circuit
    new_contacts = []
    for c in circuit.contacts:
        if c.control_kind == "coil" and c.control in ("KM1", "KMY", "KMD"):
            new_contacts.append(
                replace(c, control_kind="input", control=f"FORCE_{c.control}")
            )
        else:
            new_contacts.append(c)
    hacked = replace(circuit, contacts=tuple(new_contacts))
    sim = DigitalSimulator(hacked)
    inp = adapted.input_ids
    result = sim.step({
        inp["QF1"]: True,
        "FORCE_KM1": True,
        "FORCE_KMY": True,
        "FORCE_KMD": True,
    })
    assert not result.stable
    assert not result.running_motors
    assert "SHORT_CIRCUIT" in {d.code for d in result.diagnostics}


def test_missing_timer_contact_is_rejected():
    # Missing TON coil must not silently convert an invalid scheme.
    data, _, _ = make()
    data["components"] = [
        c for c in data["components"] if c["type"] != "TimerCoilTON"
    ]
    from engine.cade_adapter import CadeAdapterError
    import pytest
    with pytest.raises(CadeAdapterError, match="Contacto TON"):
        adapt_cade(data)
