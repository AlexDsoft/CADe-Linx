"""Pruebas del nuevo núcleo puro: no se importa PyQt6 en este archivo."""
from engine.digital_core import (
    Circuit, Coil, Contact, DigitalSimulator, VoltageSource, Wire,
)


def direct_start_circuit():
    return Circuit(
        sources=(VoltageSource("X1", "X1:L", "X1:N", 230.0),),
        contacts=(
            Contact("S0:11-12", "S0:11", "S0:12", "S0", normally_closed=True),
            Contact("S1:13-14", "S1:13", "S1:14", "S1"),
            Contact(
                "KM1:13-14", "KM1:13", "KM1:14", "KM1",
                control_kind="coil",
            ),
        ),
        coils=(Coil("KM1", "KM1:A1", "KM1:A2", 230.0),),
        wires=(
            Wire("X1:L", "S0:11"),
            Wire("S0:12", "S1:13"),
            Wire("S0:12", "KM1:13"),
            Wire("S1:14", "KM1:A1"),
            Wire("KM1:14", "KM1:A1"),
            Wire("KM1:A2", "X1:N"),
        ),
    )


def test_arranque_y_autoenclavamiento_en_una_evaluacion():
    sim = DigitalSimulator(direct_start_circuit())
    initial = sim.step()
    assert initial.stable
    assert "KM1" not in initial.energized_coils

    started = sim.step({"S1": True})
    assert started.stable
    assert "KM1" in started.energized_coils
    assert "KM1:13-14" in started.closed_contacts
    assert started.iterations >= 2
    assert not started.diagnostics

    released = sim.step({"S1": False})
    assert released.stable
    assert "KM1" in released.energized_coils

    stopped = sim.step({"S0": True})
    assert stopped.stable
    assert "KM1" not in stopped.energized_coils
    assert "KM1:13-14" not in stopped.closed_contacts

    restarted_without_marcha = sim.step({"S0": False})
    assert "KM1" not in restarted_without_marcha.energized_coils


def test_cortocircuito_l_n_detectado():
    circuit = Circuit(
        sources=(VoltageSource("X1", "X1:L", "X1:N"),),
        wires=(Wire("X1:L", "X1:N"),),
    )
    result = DigitalSimulator(circuit).step()
    assert not result.stable
    assert "SHORT_CIRCUIT" in {d.code for d in result.diagnostics}


def test_bobina_con_tension_nominal_incorrecta():
    circuit = Circuit(
        sources=(VoltageSource("X1", "X1:L", "X1:N", 24.0),),
        coils=(Coil("KM1", "KM1:A1", "KM1:A2", 230.0),),
        wires=(Wire("X1:L", "KM1:A1"), Wire("X1:N", "KM1:A2")),
    )
    result = DigitalSimulator(circuit).step()
    assert result.stable
    assert "KM1" not in result.energized_coils
    assert "WRONG_VOLTAGE" in {d.code for d in result.diagnostics}


def test_lazo_con_contacto_nc_propio_es_inestable():
    circuit = Circuit(
        sources=(VoltageSource("X1", "X1:L", "X1:N"),),
        contacts=(
            Contact(
                "KM1:21-22", "KM1:21", "KM1:22", "KM1",
                control_kind="coil", normally_closed=True,
            ),
        ),
        coils=(Coil("KM1", "KM1:A1", "KM1:A2"),),
        wires=(
            Wire("X1:L", "KM1:21"),
            Wire("KM1:22", "KM1:A1"),
            Wire("X1:N", "KM1:A2"),
        ),
    )
    result = DigitalSimulator(circuit).step()
    assert not result.stable
    assert "UNSTABLE_LOOP" in {d.code for d in result.diagnostics}


def test_reset_elimina_enclavamiento():
    sim = DigitalSimulator(direct_start_circuit())
    assert "KM1" in sim.step({"S1": True}).energized_coils
    sim.reset()
    assert "KM1" not in sim.step().energized_coils


def test_cortocircuito_desactiva_enclavamiento_previo():
    base = direct_start_circuit()
    circuit = Circuit(
        wires=base.wires,
        sources=base.sources,
        contacts=base.contacts + (
            Contact("FAULT", "X1:L", "X1:N", "FAULT"),
        ),
        coils=base.coils,
    )
    sim = DigitalSimulator(circuit)
    assert "KM1" in sim.step({"S1": True}).energized_coils

    faulty = sim.step({"FAULT": True})
    assert "SHORT_CIRCUIT" in {d.code for d in faulty.diagnostics}
    assert not faulty.energized_coils

    # Tras retirar el fallo, no debe reaparecer el enclavamiento sin MARCHA.
    recovered = sim.step()
    assert recovered.stable
    assert "KM1" not in recovered.energized_coils
