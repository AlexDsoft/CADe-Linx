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


class DigitalSimulator:
    """Evalúa una netlist hasta estado estable, sin tiempo ni interfaz gráfica."""

    def __init__(self, circuit: Circuit, max_iterations: int = 32):
        if max_iterations < 1:
            raise ValueError("max_iterations debe ser al menos 1")
        self.circuit = circuit
        self.max_iterations = max_iterations
        self._sources = {source.id: source for source in circuit.sources}
        if len(self._sources) != len(circuit.sources):
            raise ValueError("Identificadores de fuente duplicados")
        ids = [coil.id for coil in circuit.coils]
        if len(set(ids)) != len(ids):
            raise ValueError("Identificadores de bobina duplicados")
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
        if pa[0] != pb[0] or {pa[1], pb[1]} != {"L", "N"}:
            return None
        return self._sources[pa[0]].voltage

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
                return Snapshot(
                    energized_coils=frozenset(k for k, v in updated.items() if v),
                    closed_contacts=closed,
                    diagnostics=tuple(errors),
                    iterations=iteration,
                    stable=True,
                    potentials=potentials,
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
