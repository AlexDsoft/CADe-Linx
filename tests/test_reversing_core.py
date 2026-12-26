"""Inversión de giro y enclavamientos eléctricos: motor digital puro."""
from engine.digital_core import (
    Circuit, Coil, Contact, DigitalSimulator, Motor3P,
    VoltageSource, VoltageSource3P, Wire,
)


def reversing_circuit(*, interlocked: bool = True) -> Circuit:
    """Dos contactores invierten L1/L3 en M1. Interbloqueo cruzado NC."""
    contacts = [
        Contact("STOP", "S0:11", "S0:12", "S0", normally_closed=True),
        Contact("THERMAL", "F1:95", "F1:96", "F1", normally_closed=True),
        Contact("FWD_START", "S1:13", "S1:14", "S1"),
        Contact("REV_START", "S2:13", "S2:14", "S2"),
        Contact("FWD_HOLD", "KMF:13", "KMF:14", "KMF", control_kind="coil"),
        Contact("REV_HOLD", "KMR:13", "KMR:14", "KMR", control_kind="coil"),
    ]
    wires = [
        Wire("X1:L", "S0:11"),
        Wire("S0:12", "F1:95"),
        Wire("F1:96", "S1:13"),
        Wire("F1:96", "KMF:13"),
        Wire("F1:96", "S2:13"),
        Wire("F1:96", "KMR:13"),
        Wire("S1:14", "KMF:14"),
        Wire("S2:14", "KMR:14"),
        Wire("KMF:A2", "X1:N"),
        Wire("KMR:A2", "X1:N"),
    ]
    if interlocked:
        contacts.extend((
            Contact("LOCK_REV", "KMR:21", "KMR:22", "KMR",
                    control_kind="coil", normally_closed=True),
            Contact("LOCK_FWD", "KMF:21", "KMF:22", "KMF",
                    control_kind="coil", normally_closed=True),
        ))
        wires.extend((
            Wire("S1:14", "KMR:21"), Wire("KMR:22", "KMF:A1"),
            Wire("S2:14", "KMF:21"), Wire("KMF:22", "KMR:A1"),
        ))
    else:
        wires.extend((
            Wire("S1:14", "KMF:A1"), Wire("S2:14", "KMR:A1"),
        ))

    # Los dos contactores reciben L1-L2-L3 en sus bornes de entrada,
    # pero KM inversor conecta L1 a W1 y L3 a U1.
    for contactor, outputs in (
        ("KMF", ("U1", "V1", "W1")),
        ("KMR", ("W1", "V1", "U1")),
    ):
        for index, (phase, a, b, motor_terminal) in enumerate(zip(
            ("L1", "L2", "L3"),
            ("1", "3", "5"), ("2", "4", "6"), outputs,
        )):
            contacts.append(Contact(
                f"{contactor}_POWER_{index}",
                f"{contactor}:{a}", f"{contactor}:{b}", contactor,
                control_kind="coil",
            ))
            wires.extend((
                Wire(f"X3:{phase}", f"{contactor}:{a}"),
                Wire(f"{contactor}:{b}", f"M1:{motor_terminal}"),
            ))

    return Circuit(
        sources=(VoltageSource("X1", "X1:L", "X1:N"),),
        three_phase_sources=(
            VoltageSource3P("X3", "X3:L1", "X3:L2", "X3:L3"),
        ),
        motors=(Motor3P("M1", "M1:U1", "M1:V1", "M1:W1"),),
        coils=(
            Coil("KMF", "KMF:A1", "KMF:A2"),
            Coil("KMR", "KMR:A1", "KMR:A2"),
        ),
        contacts=tuple(contacts),
        wires=tuple(wires),
    )


def test_dos_sentidos_de_giro_con_enclavamiento():
    sim = DigitalSimulator(reversing_circuit())
    off = sim.step()
    assert off.stable and not off.running_motors and not off.motor_directions

    forward = sim.step({"S1": True})
    assert forward.stable and not forward.diagnostics
    assert forward.energized_coils == frozenset({"KMF"})
    assert forward.motor_directions == {"M1": "DIRECTA"}

    released = sim.step()
    assert released.energized_coils == frozenset({"KMF"})
    assert released.motor_directions == {"M1": "DIRECTA"}

    # Orden inversa con marcha directa enclavada: KM inversor bloqueado.
    blocked = sim.step({"S2": True})
    assert blocked.stable and not blocked.diagnostics
    assert blocked.energized_coils == frozenset({"KMF"})
    assert blocked.motor_directions == {"M1": "DIRECTA"}

    stopped = sim.step({"S0": True})
    assert stopped.stable and not stopped.energized_coils
    assert not stopped.running_motors and not stopped.motor_directions

    after_stop = sim.step()
    assert not after_stop.running_motors

    reverse = sim.step({"S2": True})
    assert reverse.stable and not reverse.diagnostics
    assert reverse.energized_coils == frozenset({"KMR"})
    assert reverse.motor_directions == {"M1": "INVERSA"}

    holding = sim.step()
    assert holding.energized_coils == frozenset({"KMR"})
    assert holding.motor_directions == {"M1": "INVERSA"}

    blocked_forward = sim.step({"S1": True})
    assert blocked_forward.energized_coils == frozenset({"KMR"})
    assert blocked_forward.motor_directions == {"M1": "INVERSA"}

    stopped_again = sim.step({"S0": True})
    assert not stopped_again.energized_coils
    assert not stopped_again.motor_directions


def test_disparo_termico_detiene_ambos_sentidos():
    for input_key, name in (("S1", "KMF"), ("S2", "KMR")):
        sim = DigitalSimulator(reversing_circuit())
        assert sim.step({input_key: True}).energized_coils == frozenset({name})
        tripped = sim.step({"F1": True})
        assert tripped.stable and not tripped.running_motors
        assert not tripped.energized_coils
        assert not sim.step().energized_coils


def test_ordenes_simultaneas_desde_reposo_dan_error_y_desenergizan():
    sim = DigitalSimulator(reversing_circuit())
    error = sim.step({"S1": True, "S2": True})
    assert not error.stable
    assert {d.code for d in error.diagnostics} & {
        "SHORT_CIRCUIT", "UNSTABLE_LOOP"
    }
    assert not error.energized_coils and not error.running_motors
    assert not sim.step().energized_coils


def test_sin_enclavamiento_dos_contactores_generan_cortocircuito():
    sim = DigitalSimulator(reversing_circuit(interlocked=False))
    error = sim.step({"S1": True, "S2": True})
    assert not error.stable
    assert "SHORT_CIRCUIT" in {d.code for d in error.diagnostics}
    assert not error.energized_coils and not error.running_motors
    assert not sim.step().energized_coils


def test_secuencia_trifasica_una_permutacion_ciclica_es_directa():
    circuit = Circuit(
        three_phase_sources=(
            VoltageSource3P("X3", "X3:L1", "X3:L2", "X3:L3"),
        ),
        motors=(Motor3P("M1", "M1:U1", "M1:V1", "M1:W1"),),
        wires=(
            Wire("X3:L2", "M1:U1"), Wire("X3:L3", "M1:V1"),
            Wire("X3:L1", "M1:W1"),
        ),
    )
    result = DigitalSimulator(circuit).step()
    assert result.stable
    assert result.motor_directions == {"M1": "DIRECTA"}
