"""Núcleo lógico de automatismos sin dependencias de Qt.

Primera implementación paralela al motor heredado. No modifica la escena ni
el formato .cade. Dominios: fuentes L/N, cables, contactos y bobinas.
Futuros adaptadores convertirán los esquemas gráficos a esta netlist.

No es un simulador analógico ni un sustituto de protecciones eléctricas reales.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Mapping


@dataclass(frozen=True)
class Wire:
    a: str
    b: str


@dataclass(frozen=True)
class VoltageSource:
    id: str
    l: str
    n: str
    voltage: float = 230.0


@dataclass(frozen=True)
class VoltageSource3P:
    """Fuente trifásica ideal: L1/L2/L3 y neutro opcional."""
    id: str
    l1: str
    l2: str
    l3: str
    n: str | None = None
    pe: str | None = None
    phase_voltage: float = 230.0
    line_voltage: float = 400.0


@dataclass(frozen=True)
class Motor3P:
    """Carga trifásica observada: no une entre sí las fases."""
    id: str
    u1: str
    v1: str
    w1: str


@dataclass(frozen=True)
class Contact:
    id: str
    a: str
    b: str
    control: str
    control_kind: str = "input"  # "input" o "coil"
    normally_closed: bool = False


@dataclass(frozen=True)
class Coil:
    id: str
    a1: str
    a2: str
    nominal_voltage: float = 230.0


@dataclass(frozen=True)
class Circuit:
    wires: tuple[Wire, ...] = ()
    sources: tuple[VoltageSource, ...] = ()
    contacts: tuple[Contact, ...] = ()
    coils: tuple[Coil, ...] = ()
    three_phase_sources: tuple[VoltageSource3P, ...] = ()
    motors: tuple[Motor3P, ...] = ()


@dataclass(frozen=True)
class Diagnostic:
    code: str
    message: str


@dataclass(frozen=True)
class Snapshot:
    energized_coils: frozenset[str]
    closed_contacts: frozenset[str]
    diagnostics: tuple[Diagnostic, ...]
    iterations: int
    stable: bool
    potentials: Mapping[str, frozenset[tuple[str, str]]] = field(
        default_factory=dict
    )
    running_motors: frozenset[str] = field(default_factory=frozenset)
    motor_directions: Mapping[str, str] = field(default_factory=dict)


class DigitalSimulator:
    """Evalúa una netlist hasta estado estable, sin tiempo ni interfaz gráfica."""

    def __init__(self, circuit: Circuit, max_iterations: int = 32):
        if max_iterations < 1:
            raise ValueError("max_iterations debe ser al menos 1")
        self.circuit = circuit
        self.max_iterations = max_iterations
        all_sources = circuit.sources + circuit.three_phase_sources
        self._sources = {source.id: source for source in all_sources}
        if len(self._sources) != len(all_sources):
            raise ValueError("Identificadores de fuente duplicados")
        ids = [coil.id for coil in circuit.coils]
        if len(set(ids)) != len(ids):
            raise ValueError("Identificadores de bobina duplicados")
        mids = [motor.id for motor in circuit.motors]
        if len(set(mids)) != len(mids):
            raise ValueError("Identificadores de motor duplicados")
        cids = [contact.id for contact in circuit.contacts]
        if len(set(cids)) != len(cids):
            raise ValueError("Identificadores de contacto duplicados")
        for contact in circuit.contacts:
            if contact.control_kind not in ("input", "coil"):
                raise ValueError(f"Tipo de control desconocido: {contact.control_kind}")
            if contact.control_kind == "coil" and contact.control not in ids:
                raise ValueError(f"Bobina inexistente para contacto {contact.id}")
        self._coils: dict[str, bool] = {}
        self.reset()

    def reset(self):
        self._coils = {coil.id: False for coil in self.circuit.coils}

    def _contact_closed(
        self, contact: Contact, inputs: Mapping[str, bool], states: Mapping[str, bool]
    ) -> bool:
        value = bool(
            inputs.get(contact.control, False)
            if contact.control_kind == "input"
            else states.get(contact.control, False)
        )
        return not value if contact.normally_closed else value

    def _nets(self, closed: frozenset[str]):
        """Agrupa terminales conductores; las bobinas NO son un cortocircuito."""
        nodes: set[str] = set()
        for wire in self.circuit.wires:
            nodes.update((wire.a, wire.b))
        for contact in self.circuit.contacts:
            nodes.update((contact.a, contact.b))
        for coil in self.circuit.coils:
            nodes.update((coil.a1, coil.a2))
        for source in self.circuit.sources:
            nodes.update((source.l, source.n))
        for source in self.circuit.three_phase_sources:
            nodes.update((source.l1, source.l2, source.l3))
            if source.n is not None:
                nodes.add(source.n)
            if source.pe is not None:
                nodes.add(source.pe)
        for motor in self.circuit.motors:
            nodes.update((motor.u1, motor.v1, motor.w1))

        parent = {node: node for node in nodes}

        def find(node: str) -> str:
            while parent[node] != node:
                parent[node] = parent[parent[node]]
                node = parent[node]
            return node

        def join(a: str, b: str):
            ra, rb = find(a), find(b)
            if ra != rb:
                parent[rb] = ra

        for wire in self.circuit.wires:
            join(wire.a, wire.b)
        for contact in self.circuit.contacts:
            if contact.id in closed:
                join(contact.a, contact.b)

        potential_by_root: dict[str, set[tuple[str, str]]] = {}
        for source in self.circuit.sources:
            potential_by_root.setdefault(find(source.l), set()).add((source.id, "L"))
            potential_by_root.setdefault(find(source.n), set()).add((source.id, "N"))
        for source in self.circuit.three_phase_sources:
            for node, phase in (
                (source.l1, "L1"), (source.l2, "L2"), (source.l3, "L3"),
                (source.n, "N"), (source.pe, "PE"),
            ):
                if node is not None:
                    potential_by_root.setdefault(find(node), set()).add((source.id, phase))

        potentials = {
            node: frozenset(potential_by_root.get(find(node), set()))
            for node in nodes
        }
        conflicts = [root for root, values in potential_by_root.items() if len(values) > 1]
        return potentials, conflicts

    def _coil_voltage(
        self, coil: Coil, potentials: Mapping[str, frozenset[tuple[str, str]]]
    ) -> float | None:
        a = potentials.get(coil.a1, frozenset())
        b = potentials.get(coil.a2, frozenset())
        if len(a) != 1 or len(b) != 1:
            return None
        pa, pb = next(iter(a)), next(iter(b))
        if pa[0] != pb[0]:
            return None
        source = self._sources[pa[0]]
        phases = {pa[1], pb[1]}
        if isinstance(source, VoltageSource):
            return source.voltage if phases == {"L", "N"} else None
        if "N" in phases and len(phases & {"L1", "L2", "L3"}) == 1:
            return source.phase_voltage
        if len(phases & {"L1", "L2", "L3"}) == 2:
            return source.line_voltage
        return None

    def _motor_status(
        self, potentials: Mapping[str, frozenset[tuple[str, str]]]
    ) -> tuple[set[str], list[Diagnostic], dict[str, str]]:
        running: set[str] = set()
        directions: dict[str, str] = {}
        diagnostics: list[Diagnostic] = []
        for motor in self.circuit.motors:
            connected = [
                potentials.get(node, frozenset())
                for node in (motor.u1, motor.v1, motor.w1)
            ]
            if not any(connected):
                continue  # Motor completamente desconectado.
            if not all(len(phase) == 1 for phase in connected):
                diagnostics.append(Diagnostic(
                    "PHASE_LOSS", f"{motor.id}: falta alguna fase de alimentación"
                ))
                continue
            phases = [next(iter(phase)) for phase in connected]
            if (
                len({token[0] for token in phases}) == 1
                and {token[1] for token in phases} == {"L1", "L2", "L3"}
            ):
                running.add(motor.id)
                order = tuple(token[1] for token in phases)
                # Secuencia directa: permutaciones cíclicas de L1,L2,L3.
                # Intercambiar dos fases invierte el sentido de giro.
                directions[motor.id] = (
                    "DIRECTA" if order in (
                        ("L1", "L2", "L3"),
                        ("L2", "L3", "L1"),
                        ("L3", "L1", "L2"),
                    ) else "INVERSA"
                )
            else:
                diagnostics.append(Diagnostic(
                    "INVALID_MOTOR_PHASES",
                    f"{motor.id}: las tres fases deben ser distintas y de una misma fuente",
                ))
        return running, diagnostics, directions

    def step(self, inputs: Mapping[str, bool] | None = None) -> Snapshot:
        """Resuelve los cambios de contactos/bobinas hasta converger.

        Las entradas manuales se mantienen solo durante esta llamada. La
        memoria de autoenclavamiento procede del estado anterior de bobinas.
        """
        inputs = inputs or {}
        current = dict(self._coils)
        seen: set[tuple[tuple[str, bool], ...]] = set()
        potentials: Mapping[str, frozenset[tuple[str, str]]] = {}

        for iteration in range(1, self.max_iterations + 1):
            signature = tuple(sorted(current.items()))
            if signature in seen:
                # Estado seguro ante oscilación: ninguna bobina queda enclavada.
                self.reset()
                return Snapshot(
                    energized_coils=frozenset(),
                    closed_contacts=frozenset(),
                    diagnostics=(Diagnostic(
                        "UNSTABLE_LOOP",
                        "El circuito alterna entre estados y no alcanza estabilidad",
                    ),),
                    iterations=iteration,
                    stable=False,
                    potentials=potentials,
                )
            seen.add(signature)

            closed = frozenset(
                c.id for c in self.circuit.contacts
                if self._contact_closed(c, inputs, current)
            )
            potentials, conflicts = self._nets(closed)
            if conflicts:
                # La persistencia anterior nunca debe mantener bobinas tras un fallo.
                self.reset()
                return Snapshot(
                    energized_coils=frozenset(),
                    closed_contacts=closed,
                    diagnostics=(Diagnostic(
                        "SHORT_CIRCUIT",
                        "Existen potenciales distintos unidos directamente por conductores",
                    ),),
                    iterations=iteration,
                    stable=False,
                    potentials=potentials,
                )

            updated: dict[str, bool] = {}
            errors: list[Diagnostic] = []
            for coil in self.circuit.coils:
                actual = self._coil_voltage(coil, potentials)
                if actual is None:
                    updated[coil.id] = False
                elif abs(actual - coil.nominal_voltage) > coil.nominal_voltage * 0.1:
                    updated[coil.id] = False
                    errors.append(Diagnostic(
                        "WRONG_VOLTAGE",
                        f"{coil.id} requiere {coil.nominal_voltage:g} V y recibe {actual:g} V",
                    ))
                else:
                    updated[coil.id] = True

            if updated == current:
                self._coils = updated
                motors_running, motor_errors, motor_directions = self._motor_status(potentials)
                return Snapshot(
                    energized_coils=frozenset(k for k, v in updated.items() if v),
                    closed_contacts=closed,
                    diagnostics=tuple(errors + motor_errors),
                    iterations=iteration,
                    stable=True,
                    potentials=potentials,
                    running_motors=frozenset(motors_running),
                    motor_directions=motor_directions,
                )
            current = updated

        self.reset()
        return Snapshot(
            energized_coils=frozenset(),
            closed_contacts=frozenset(),
            diagnostics=(Diagnostic(
                "MAX_ITERATIONS", "Se ha superado el número máximo de iteraciones"
            ),),
            iterations=self.max_iterations,
            stable=False,
            potentials=potentials,
        )
