"""Cobertura del motor trifásico independiente: no depende de Qt."""
from engine.digital_core import (
    Circuit, Coil, Contact, DigitalSimulator, Motor3P,
    VoltageSource, VoltageSource3P, Wire,
)


def arranque_directo():
    """Mando monofásico y fuerza trifásica con F1 (95-96) y KM1."""
    connections = [
        Wire("X1:L", "S0:11"), Wire("S0:12", "F1:95"),
        Wire("F1:96", "S1:13"), Wire("F1:96", "KM1:13"),
        Wire("S1:14", "KM1:A1"), Wire("KM1:14", "KM1:A1"),
        Wire("KM1:A2", "X1:N"),
    ]
    contacts = [
        Contact("STOP", "S0:11", "S0:12", "S0", normally_closed=True),
        Contact("THERMAL_AUX", "F1:95", "F1:96", "F1", normally_closed=True),
        Contact("START", "S1:13", "S1:14", "S1"),
        Contact("HOLD", "KM1:13", "KM1:14", "KM1", control_kind="coil"),
    ]
    for idx, (a, b, u, v, phase) in enumerate((
        ("1", "2", "1", "2", "L1"),
        ("3", "4", "3", "4", "L2"),
        ("5", "6", "5", "6", "L3"),
    )):
        contacts.append(Contact(
            "KM1_POWER_" + str(idx),
            "KM1:" + a, "KM1:" + b, "KM1", control_kind="coil"
        ))
        connections.extend((
            Wire(f"X3:{phase}", f"KM1:{a}"),
            Wire(f"KM1:{b}", f"F1:{u}"),
            Wire(f"F1:{v}", f"M1:{('U1', 'V1', 'W1')[idx]}"),
            Wire(f"F1:{u}", f"F1:{v}"),
        ))
    return Circuit(
        sources=(VoltageSource("X1", "X1:L", "X1:N"),),
        three_phase_sources=(VoltageSource3P(
            "X3", "X3:L1", "X3:L2", "X3:L3"
        ),),
        motors=(Motor3P("M1", "M1:U1", "M1:V1", "M1:W1"),),
        coils=(Coil("KM1", "KM1:A1", "KM1:A2"),),
        contacts=tuple(contacts), wires=tuple(connections),
    )


def test_trifasico_marcha_autoenclavamiento_paro():
    sim = DigitalSimulator(arranque_directo())
    first = sim.step()
    assert first.stable and not first.running_motors
    assert "KM1" not in first.energized_coils

    started = sim.step({"S1": True})
    assert started.stable
    assert started.running_motors == frozenset({"M1"})
    assert "KM1" in started.energized_coils
    assert started.iterations >= 2
    assert not started.diagnostics

    released = sim.step({"S1": False})
    assert released.stable and released.running_motors == frozenset({"M1"})

    stopped = sim.step({"S0": True})
    assert stopped.stable and not stopped.running_motors
    assert "KM1" not in stopped.energized_coils
    assert not sim.step().running_motors


def test_disparo_termico_abre_95_96_y_para_motor():
    sim = DigitalSimulator(arranque_directo())
    assert sim.step({"S1": True}).running_motors == frozenset({"M1"})
    trip = sim.step({"F1": True})
    assert trip.stable
    assert not trip.running_motors
    assert "KM1" not in trip.energized_coils
    assert "THERMAL_AUX" not in trip.closed_contacts
    # El térmico vuelve al estado normal pero S1 ya está liberado.
    assert not sim.step().running_motors


def test_falta_una_fase_no_debe_indicar_motor_funcionando():
    base = arranque_directo()
    wires = tuple(
        w for w in base.wires
        if not (w.a == "X3:L2" and w.b == "KM1:3")
    )
    sim = DigitalSimulator(Circuit(
        sources=base.sources,
        three_phase_sources=base.three_phase_sources,
        motors=base.motors,
        coils=base.coils,
        contacts=base.contacts,
        wires=wires,
    ))
    result = sim.step({"S1": True})
    assert result.stable
    assert result.running_motors == frozenset()
    assert "PHASE_LOSS" in {d.code for d in result.diagnostics}


def test_dos_fases_iguales_no_son_trifasico_correcto():
    circuit = Circuit(
        three_phase_sources=(VoltageSource3P(
            "X3", "X3:L1", "X3:L2", "X3:L3",
        ),),
        motors=(Motor3P("M1", "M1:U1", "M1:V1", "M1:W1"),),
        wires=(
            Wire("X3:L1", "M1:U1"),
            Wire("X3:L1", "M1:V1"),
            Wire("X3:L3", "M1:W1"),
        ),
    )
    result = DigitalSimulator(circuit).step()
    assert result.stable and not result.running_motors
    assert "INVALID_MOTOR_PHASES" in {d.code for d in result.diagnostics}


def test_cortocircuito_entre_fases_3p():
    circuit = Circuit(
        three_phase_sources=(VoltageSource3P(
            "X3", "X3:L1", "X3:L2", "X3:L3",
        ),),
        wires=(Wire("X3:L1", "X3:L2"),),
    )
    result = DigitalSimulator(circuit).step()
    assert not result.stable
    assert "SHORT_CIRCUIT" in {d.code for d in result.diagnostics}


def test_trifasica_con_neutro_alimenta_bobina_230v_y_400v():
    source = VoltageSource3P(
        "X3", "X3:L1", "X3:L2", "X3:L3", n="X3:N",
    )
    circuit = Circuit(
        three_phase_sources=(source,),
        coils=(
            Coil("K230", "K230:A1", "K230:A2", nominal_voltage=230.0),
            Coil("K400", "K400:A1", "K400:A2", nominal_voltage=400.0),
        ),
        wires=(
            Wire("X3:L1", "K230:A1"), Wire("X3:N", "K230:A2"),
            Wire("X3:L1", "K400:A1"), Wire("X3:L2", "K400:A2"),
        ),
    )
    result = DigitalSimulator(circuit).step()
    assert result.stable and not result.diagnostics
    assert result.energized_coils == frozenset({"K230", "K400"})
