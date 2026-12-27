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
class Motor3P_YD:
    """Motor de 6 bornes: el solver no une internamente sus devanados."""
    id: str
    u1: str
    v1: str
    w1: str
    w2: str
    u2: str
    v2: str


@dataclass(frozen=True)
class Contact:
    id: str
    a: str
    b: str
    control: str
    control_kind: str = "input"  # "input", "coil" o "timer"
    normally_closed: bool = False


@dataclass(frozen=True)
class Coil:
    id: str
    a1: str
    a2: str
    nominal_voltage: float = 230.0


@dataclass(frozen=True)
class TimerTON:
    """Temporizador a la conexión; avance temporal entre llamadas step()."""
    id: str
    a1: str
    a2: str
    delay_sec: float = 3.0
    nominal_voltage: float = 230.0


@dataclass(frozen=True)
class Circuit:
    wires: tuple[Wire, ...] = ()
    sources: tuple[VoltageSource, ...] = ()
    contacts: tuple[Contact, ...] = ()
    coils: tuple[Coil, ...] = ()
    three_phase_sources: tuple[VoltageSource3P, ...] = ()
    motors: tuple[Motor3P, ...] = ()
    yd_motors: tuple[Motor3P_YD, ...] = ()
    timers: tuple[TimerTON, ...] = ()
    # Pares de contactores con transición de seguridad: no se energiza
    # el segundo en el mismo step() que se desenergiza el primero.
    break_before_make: tuple[tuple[str, str], ...] = ()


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
    motor_modes: Mapping[str, str] = field(default_factory=dict)
    timer_elapsed: Mapping[str, float] = field(default_factory=dict)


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
        timer_ids = [timer.id for timer in circuit.timers]
        if len(set(timer_ids)) != len(timer_ids):
            raise ValueError("Identificadores de temporizador duplicados")
        if set(ids) & set(timer_ids):
            raise ValueError("Identificador compartido entre bobina y temporizador")
        if any(timer.delay_sec <= 0 for timer in circuit.timers):
            raise ValueError("Los retardos TON deben ser positivos")
        for a, b in circuit.break_before_make:
            if a == b or a not in ids or b not in ids:
                raise ValueError(f"Enclavamiento inválido entre {a} y {b}")
        if len(set(ids)) != len(ids):
            raise ValueError("Identificadores de bobina duplicados")
        mids = [motor.id for motor in circuit.motors + circuit.yd_motors]
        if len(set(mids)) != len(mids):
            raise ValueError("Identificadores de motor duplicados")
        cids = [contact.id for contact in circuit.contacts]
        if len(set(cids)) != len(cids):
            raise ValueError("Identificadores de contacto duplicados")
        for contact in circuit.contacts:
            if contact.control_kind not in ("input", "coil", "timer"):
                raise ValueError(f"Tipo de control desconocido: {contact.control_kind}")
            if contact.control_kind == "coil" and contact.control not in ids:
                raise ValueError(f"Bobina inexistente para contacto {contact.id}")
            if contact.control_kind == "timer" and contact.control not in timer_ids:
                raise ValueError(f"TON inexistente para contacto {contact.id}")
        self._coils: dict[str, bool] = {}
        self._timer_elapsed: dict[str, float] = {}
        self._timer_on: dict[str, bool] = {}
        self.reset()

    def reset(self):
        self._coils = {coil.id: False for coil in self.circuit.coils}
        self._timer_elapsed = {timer.id: 0.0 for timer in self.circuit.timers}
        self._timer_on = {timer.id: False for timer in self.circuit.timers}

    def _contact_closed(
        self,
        contact: Contact,
        inputs: Mapping[str, bool],
        states: Mapping[str, bool],
        timed: Mapping[str, bool],
    ) -> bool:
        if contact.control_kind == "input":
            value = bool(inputs.get(contact.control, False))
        elif contact.control_kind == "timer":
            value = bool(timed.get(contact.control, False))
        else:
            value = bool(states.get(contact.control, False))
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
        for timer in self.circuit.timers:
            nodes.update((timer.a1, timer.a2))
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
        for motor in self.circuit.yd_motors:
            nodes.update((motor.u1, motor.v1, motor.w1, motor.w2, motor.u2, motor.v2))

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
        roots = {node: find(node) for node in nodes}
        return potentials, conflicts, roots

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
        self,
        potentials: Mapping[str, frozenset[tuple[str, str]]],
        roots: Mapping[str, str],
    ) -> tuple[set[str], list[Diagnostic], dict[str, str], dict[str, str]]:
        running: set[str] = set()
        directions: dict[str, str] = {}
        modes: dict[str, str] = {}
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
        for motor in self.circuit.yd_motors:
            top_nodes = (motor.u1, motor.v1, motor.w1)
            bottom_nodes = (motor.w2, motor.u2, motor.v2)
            top_sets = [potentials.get(node, frozenset()) for node in top_nodes]
            bottom_sets = [potentials.get(node, frozenset()) for node in bottom_nodes]
            modes[motor.id] = "PARADO"
            if not any(top_sets) and not any(bottom_sets):
                continue
            if not all(len(phase) == 1 for phase in top_sets):
                diagnostics.append(Diagnostic(
                    "PHASE_LOSS", f"{motor.id}: falta alguna fase en U1/V1/W1"
                ))
                continue
            top = tuple(next(iter(phase)) for phase in top_sets)
            if (len({token[0] for token in top}) != 1
                    or {token[1] for token in top} != {"L1", "L2", "L3"}):
                diagnostics.append(Diagnostic(
                    "INVALID_MOTOR_PHASES", f"{motor.id}: fases incorrectas"
                ))
                continue
            # Estrella: W2/U2/V2 conectados eléctricamente entre sí,
            # pero no alimentados por una fase en el punto común.
            star = (
                len({roots.get(node) for node in bottom_nodes}) == 1
                and all(not phase for phase in bottom_sets)
            )
            # Triángulo: W2 con U1, U2 con V1, V2 con W1.
            delta = all(
                len(phase) == 1 and next(iter(phase)) == top[i]
                for i, phase in enumerate(bottom_sets)
            )
            if star:
                modes[motor.id] = "ESTRELLA"
                running.add(motor.id)
            elif delta:
                modes[motor.id] = "TRIANGULO"
                running.add(motor.id)
            elif any(bottom_sets):
                diagnostics.append(Diagnostic(
                    "INVALID_YD_CONNECTION",
                    f"{motor.id}: conexiones W2/U2/V2 incompatibles con Y o Δ",
                ))
        return running, diagnostics, directions, modes

    def step(
        self, inputs: Mapping[str, bool] | None = None, dt_sec: float = 0.1
    ) -> Snapshot:
        """Resuelve los cambios de contactos/bobinas hasta converger.

        Las entradas manuales se mantienen solo durante esta llamada. La
        memoria de autoenclavamiento procede del estado anterior de bobinas.
        """
        if dt_sec < 0:
            raise ValueError("dt_sec no puede ser negativo")
        inputs = inputs or {}
        current = dict(self._coils)
        timed = dict(self._timer_on)
        time_accounted = False
        elapsed_next = dict(self._timer_elapsed)
        seen: set[tuple] = set()
        potentials: Mapping[str, frozenset[tuple[str, str]]] = {}

        for iteration in range(1, self.max_iterations + 1):
            signature = (tuple(sorted(current.items())), tuple(sorted(timed.items())))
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
                if self._contact_closed(c, inputs, current, timed)
            )
            potentials, conflicts, roots = self._nets(closed)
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

            # Mantener un ciclo completo de apertura antes de cerrar
            # el contactor del otro modo (tiempo mínimo = dt_sec).
            # La condición se evalúa contra el estado del paso anterior,
            # no contra el estado provisional dentro de la convergencia.
            for a, b in self.circuit.break_before_make:
                if self._coils[a] and not updated[a] and updated[b]:
                    updated[b] = False
                if self._coils[b] and not updated[b] and updated[a]:
                    updated[a] = False

            if updated == current:
                if not time_accounted:
                    for timer in self.circuit.timers:
                        voltage = self._coil_voltage(
                            Coil(timer.id, timer.a1, timer.a2, timer.nominal_voltage),
                            potentials,
                        )
                        powered = (
                            voltage is not None
                            and abs(voltage - timer.nominal_voltage) <= timer.nominal_voltage * 0.1
                        )
                        elapsed_next[timer.id] = (
                            self._timer_elapsed[timer.id] + dt_sec if powered else 0.0
                        )
                    next_timed = {
                        timer.id: elapsed_next[timer.id] + 1e-9 >= timer.delay_sec
                        for timer in self.circuit.timers
                    }
                    time_accounted = True
                    if next_timed != timed:
                        timed = next_timed
                        continue  # Reevaluar contactos temporizados sin avanzar tiempo otra vez.
                self._coils = updated
                self._timer_elapsed = elapsed_next
                self._timer_on = timed
                motors_running, motor_errors, motor_directions, motor_modes = self._motor_status(
                    potentials, roots
                )
                return Snapshot(
                    energized_coils=frozenset(k for k, v in updated.items() if v),
                    closed_contacts=closed,
                    diagnostics=tuple(errors + motor_errors),
                    iterations=iteration,
                    stable=True,
                    potentials=potentials,
                    running_motors=frozenset(motors_running),
                    motor_directions=motor_directions,
                    motor_modes=motor_modes,
                    timer_elapsed=dict(self._timer_elapsed),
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
