"""Adaptador estricto del JSON .cade a la netlist digital, independiente de Qt.

Alcance: mando monofásico y arranque directo de fuerza trifásica con
fuentes, magnetotérmicos 1P/3P, contactores 3P, relé térmico,
motor 3P y auxiliares NC/NA.
No incluye modelos de corriente, protecciones reales o temporizadores.

Las coordenadas se ajustan a la malla de 5 px utilizada por el motor
heredado. Un extremo en mitad de otro segmento forma una derivación T;
dos segmentos que se cruzan interiormente NO se unen automáticamente.
El adaptador no altera los archivos .cade ni modifica la aplicación.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from typing import Mapping

from engine.digital_core import (
    Circuit, Coil, Contact, Motor3P, Motor3P_YD, TimerTON,
    VoltageSource, VoltageSource3P, Wire,
)


class CadeAdapterError(ValueError):
    """Archivo ilegible, conexión geométrica inválida o referencias ambiguas."""


class UnsupportedComponentError(CadeAdapterError):
    """El circuito contiene una familia todavía no admitida en el motor nuevo."""


@dataclass(frozen=True)
class AdaptedCircuit:
    circuit: Circuit
    input_ids: Mapping[str, str]  # Etiqueta S1 -> control interno I<n>
    load_ids: Mapping[str, str]   # Etiqueta H1 -> carga LOAD<n>
    component_count: int
    original_wire_count: int


_TERMINALS = {
    "PowerSupply1P": {"L": (-10, 20), "N": (10, 20)},
    "PowerSupply3P": {"L1": (-20, 20), "L2": (0, 20), "L3": (20, 20)},
    "PowerSupply3PN": {"L1": (-30, 20), "L2": (-10, 20),
                       "L3": (10, 20), "N": (30, 20), "PE": (50, 20)},
    "Breaker1P": {"1": (0, -30), "2": (0, 30)},
    "Breaker3P": {"1": (-20, -30), "2": (-20, 30),
                  "3": (0, -30), "4": (0, 30),
                  "5": (20, -30), "6": (20, 30)},
    "PushButtonNO": {"13": (0, -30), "14": (0, 30)},
    "PushButtonNC": {"11": (0, -30), "12": (0, 30)},
    "SwitchNO": {"13": (0, -30), "14": (0, 30)},
    "SwitchNC": {"11": (0, -30), "12": (0, 30)},
    "AuxContactNO": {"13": (0, -30), "14": (0, 30)},
    "AuxContactNC": {"21": (0, -30), "22": (0, 30)},
    "AuxThermalNC": {"95": (0, -30), "96": (0, 30)},
    "AuxThermalNO": {"97": (0, -30), "98": (0, 30)},
    "Contactor3P": {"1": (-20, -30), "2": (-20, 30),
                    "3": (0, -30), "4": (0, 30),
                    "5": (20, -30), "6": (20, 30)},
    "ThermalRelay3P": {"1": (-20, -30), "2": (-20, 30),
                       "3": (0, -30), "4": (0, 30),
                       "5": (20, -30), "6": (20, 30)},
    "Motor3P": {"U1": (-20, -30), "V1": (0, -30),
                "W1": (20, -30), "PE": (30, 5)},
    "Motor3P_YD": {"U1": (-20, -30), "V1": (0, -30), "W1": (20, -30),
                   "W2": (-20, 30), "U2": (0, 30), "V2": (20, 30)},
    "TimerCoilTON": {"A1": (0, -30), "A2": (0, 30)},
    "TimerContactTON_NC": {"55": (0, -30), "56": (0, 30)},
    "TimerContactTON_NO": {"67": (0, -30), "68": (0, 30)},
    "ContactorCoil": {"A1": (0, -30), "A2": (0, 30)},
    "PilotLamp": {"X1": (0, -30), "X2": (0, 30)},
    "Fuse1P": {"1": (0, -30), "2": (0, 30)},
}


def _coord(x: object, y: object) -> tuple[int, int]:
    try:
        xx, yy = float(x), float(y)
    except (ValueError, TypeError) as exc:
        raise CadeAdapterError("Coordenadas no numéricas en el esquema") from exc
    if not isfinite(xx) or not isfinite(yy):
        raise CadeAdapterError("Coordenadas infinitas o NaN en el esquema")
    return (round(xx / 5) * 5, round(yy / 5) * 5)


def _node(point: tuple[int, int]) -> str:
    return f"XY:{point[0]}:{point[1]}"


def _on_segment(point: tuple[int, int],
                a: tuple[int, int],
                b: tuple[int, int]) -> bool:
    px, py = point
    ax, ay = a
    bx, by = b
    cross = (px - ax) * (by - ay) - (py - ay) * (bx - ax)
    if cross != 0:
        return False
    return (min(ax, bx) <= px <= max(ax, bx)
            and min(ay, by) <= py <= max(ay, by))


def adapt_cade(data: Mapping[str, object]) -> AdaptedCircuit:
    """Convierte una hoja .cade en netlist; falla ante elementos no soportados.

    Importante: se usa un control interno por pulsador. Dos pulsadores con
    la misma etiqueta se rechazan para evitar una maniobra ambigua.
    """
    if not isinstance(data, dict):
        raise CadeAdapterError("El contenido .cade debe ser un objeto JSON")
    comps = data.get("components")
    segments = data.get("wires")
    if not isinstance(comps, list) or not isinstance(segments, list):
        raise CadeAdapterError("El .cade necesita listas 'components' y 'wires'")

    unsupported = sorted({
        str(item.get("type", "?"))
        for item in comps
        if not isinstance(item, dict) or item.get("type") not in _TERMINALS
    })
    if unsupported:
        raise UnsupportedComponentError(
            "Componentes todavía no compatibles con la netlist experimental: "
            + ", ".join(unsupported)
        )

    wires: list[Wire] = []
    sources: list[VoltageSource] = []
    three_phase_sources: list[VoltageSource3P] = []
    contacts: list[Contact] = []
    coils: list[Coil] = []
    motors: list[Motor3P] = []
    yd_motors: list[Motor3P_YD] = []
    timers: list[TimerTON] = []
    used_timers: set[str] = set()
    referenced_timers: set[str] = set()
    inputs: dict[str, str] = {}
    loads: dict[str, str] = {}
    used_coils: set[str] = set()
    used_motors: set[str] = set()
    used_thermals: set[str] = set()
    referenced_thermals: set[str] = set()
    known_terminals: set[tuple[int, int]] = set()
    geom_segments: list[tuple[tuple[int, int], tuple[int, int]]] = []

    for index, item in enumerate(comps):
        kind = str(item["type"])
        label = str(item.get("label") or "").strip().upper()
        if not label:
            raise CadeAdapterError(f"Componente {index} sin referencia")
        pos = _coord(item.get("x"), item.get("y"))
        tids: dict[str, str] = {}
        for terminal, (dx, dy) in _TERMINALS[kind].items():
            position = (pos[0] + dx, pos[1] + dy)
            known_terminals.add(position)
            tid = f"T{index}:{terminal}"
            tids[terminal] = tid
            wires.append(Wire(tid, _node(position)))

        if kind == "PowerSupply1P":
            sources.append(VoltageSource(
                f"SUPPLY{index}", tids["L"], tids["N"], 230.0
            ))
        elif kind in ("PowerSupply3P", "PowerSupply3PN"):
            three_phase_sources.append(VoltageSource3P(
                f"SUPPLY{index}", tids["L1"], tids["L2"], tids["L3"],
                tids.get("N"), tids.get("PE"),
            ))
        elif kind in ("Breaker1P", "Breaker3P"):
            # active_state=True -> polos cerrados, como en el motor heredado.
            # Un único mando QF controla los tres polos de Breaker3P.
            if label in inputs:
                raise CadeAdapterError(f"Magnetotérmico repetido: {label}")
            ctrl = f"INPUT{index}"
            inputs[label] = ctrl
            poles = (("1", "2"),) if kind == "Breaker1P" else (
                ("1", "2"), ("3", "4"), ("5", "6")
            )
            for a, b in poles:
                contacts.append(Contact(
                    f"BREAKER{index}:{a}-{b}", tids[a], tids[b], ctrl,
                ))
        elif kind in ("PushButtonNO", "PushButtonNC", "SwitchNO", "SwitchNC"):
            if label in inputs:
                raise CadeAdapterError(f"Entrada duplicada: {label}")
            ctrl = f"INPUT{index}"
            inputs[label] = ctrl
            nc = kind.endswith("NC")
            a, b = ("11", "12") if nc else ("13", "14")
            contacts.append(Contact(
                f"CONTACT{index}", tids[a], tids[b], ctrl,
                normally_closed=nc,
            ))
        elif kind in ("AuxContactNO", "AuxContactNC"):
            nc = kind.endswith("NC")
            a, b = ("21", "22") if nc else ("13", "14")
            contacts.append(Contact(
                f"CONTACT{index}", tids[a], tids[b], label,
                control_kind="coil", normally_closed=nc,
            ))
        elif kind in ("AuxThermalNC", "AuxThermalNO"):
            nc = kind.endswith("NC")
            referenced_thermals.add(label)
            a, b = ("95", "96") if nc else ("97", "98")
            contacts.append(Contact(
                f"CONTACT{index}", tids[a], tids[b], label,
                normally_closed=nc,
            ))
        elif kind == "Contactor3P":
            for a, b in (("1", "2"), ("3", "4"), ("5", "6")):
                contacts.append(Contact(
                    f"CONTACT{index}:{a}-{b}", tids[a], tids[b], label,
                    control_kind="coil",
                ))
        elif kind == "ThermalRelay3P":
            if label in used_thermals or label in inputs:
                raise CadeAdapterError(f"Relé térmico repetido: {label}")
            used_thermals.add(label)
            inputs[label] = label  # F1 representa el disparo manual del térmico.
            # En CADe-Linx los polos del térmico siguen conductores incluso
            # cuando dispara. El auxiliar 95-96 abre el circuito de mando.
            for a, b in (("1", "2"), ("3", "4"), ("5", "6")):
                wires.append(Wire(tids[a], tids[b]))
        elif kind == "Motor3P":
            if label in used_motors:
                raise CadeAdapterError(f"Motor repetido: {label}")
            used_motors.add(label)
            motors.append(Motor3P(label, tids["U1"], tids["V1"], tids["W1"]))
        elif kind == "Motor3P_YD":
            if label in used_motors:
                raise CadeAdapterError(f"Motor repetido: {label}")
            used_motors.add(label)
            yd_motors.append(Motor3P_YD(
                label, tids["U1"], tids["V1"], tids["W1"],
                tids["W2"], tids["U2"], tids["V2"],
            ))
        elif kind == "TimerCoilTON":
            if label in used_timers or label in used_coils:
                raise CadeAdapterError(f"Temporizador repetido: {label}")
            try:
                delay = float(item.get("delay_sec", 3.0))
                nominal = float(item.get("nominal_voltage", 230.0))
            except (TypeError, ValueError) as exc:
                raise CadeAdapterError(
                    f"Retardo o tensión TON no válido: {label}"
                ) from exc
            if not (0 < delay <= 3600 and 1 <= nominal <= 1000):
                raise CadeAdapterError(
                    f"Retardo o tensión TON fuera de rango: {label}"
                )
            used_timers.add(label)
            timers.append(TimerTON(
                label, tids["A1"], tids["A2"], delay, nominal
            ))
        elif kind in ("TimerContactTON_NC", "TimerContactTON_NO"):
            referenced_timers.add(label)
            is_nc = kind.endswith("_NC")
            a, b = ("55", "56") if is_nc else ("67", "68")
            contacts.append(Contact(
                f"CONTACT{index}", tids[a], tids[b], label,
                control_kind="timer", normally_closed=is_nc,
            ))
        elif kind == "ContactorCoil":
            if label in used_coils or label in used_timers:
                raise CadeAdapterError(f"Bobina repetida: {label}")
            try:
                nominal = float(item.get("nominal_voltage", 230.0))
            except (TypeError, ValueError) as exc:
                raise CadeAdapterError(
                    f"Tensión nominal no válida en bobina: {label}"
                ) from exc
            if not 1 <= nominal <= 1000:
                raise CadeAdapterError(
                    f"Tensión nominal fuera de rango en bobina: {label}"
                )
            used_coils.add(label)
            coils.append(Coil(
                label, tids["A1"], tids["A2"], nominal
            ))
        elif kind == "PilotLamp":
            if label in loads:
                raise CadeAdapterError(f"Piloto repetido: {label}")
            load_id = f"LOAD{index}"
            loads[label] = load_id
            coils.append(Coil(load_id, tids["X1"], tids["X2"], 230.0))
        elif kind == "Fuse1P":
            wires.append(Wire(tids["1"], tids["2"]))

    if referenced_thermals - used_thermals:
        raise CadeAdapterError(
            "Auxiliar térmico sin relé asociado: "
            + ", ".join(sorted(referenced_thermals - used_thermals))
        )
    if referenced_timers - used_timers:
        raise CadeAdapterError(
            "Contacto TON sin temporizador asociado: "
            + ", ".join(sorted(referenced_timers - used_timers))
        )

    # Metadatos de transición segura declarados en la hoja experimental.
    meta = data.get("metadata", {})
    if not isinstance(meta, dict):
        raise CadeAdapterError("metadata debe ser un objeto JSON")
    pairs_raw = meta.get("break_before_make", [])
    if not isinstance(pairs_raw, list):
        raise CadeAdapterError("break_before_make debe ser una lista")
    interlocks = []
    for pair in pairs_raw:
        if not isinstance(pair, list) or len(pair) != 2:
            raise CadeAdapterError("Cada enclavamiento debe tener dos bobinas")
        a, b = (str(value).strip().upper() for value in pair)
        if a == b or a not in used_coils or b not in used_coils:
            raise CadeAdapterError(f"Enclavamiento inválido: {a} / {b}")
        interlocks.append((a, b))

    for index, item in enumerate(segments):
        if not isinstance(item, dict):
            raise CadeAdapterError(f"Cable {index} inválido")
        a = _coord(item.get("x1"), item.get("y1"))
        b = _coord(item.get("x2"), item.get("y2"))
        if a == b:
            raise CadeAdapterError(f"Cable {index} de longitud cero")
        geom_segments.append((a, b))

    # Extremos de todos los cables y bornes que caen SOBRE un segmento.
    # No se introducen automáticamente los puntos donde dos segmentos se
    # cruzan en el interior: un cruce sin unión debe permanecer aislado.
    points = set(known_terminals)
    for a, b in geom_segments:
        points.update((a, b))
    for a, b in geom_segments:
        hits = [p for p in points if _on_segment(p, a, b)]
        hits.sort(key=lambda p: (p[0] - a[0]) ** 2 + (p[1] - a[1]) ** 2)
        for left, right in zip(hits, hits[1:]):
            wires.append(Wire(_node(left), _node(right)))

    return AdaptedCircuit(
        circuit=Circuit(
            wires=tuple(wires), sources=tuple(sources),
            contacts=tuple(contacts), coils=tuple(coils),
            three_phase_sources=tuple(three_phase_sources),
            motors=tuple(motors),
            yd_motors=tuple(yd_motors),
            timers=tuple(timers),
            break_before_make=tuple(interlocks),
        ),
        input_ids=inputs,
        load_ids=loads,
        component_count=len(comps),
        original_wire_count=len(segments),
    )
