"""Adaptador estricto del JSON .cade a la netlist digital, independiente de Qt.

Alcance inicial: mando monofásico (fuente L/N, pulsadores, selectores
simples, auxiliares, bobinas, pilotos y fusibles monopolares).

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
    Circuit, Coil, Contact, VoltageSource, Wire,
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
    "PushButtonNO": {"13": (0, -30), "14": (0, 30)},
    "PushButtonNC": {"11": (0, -30), "12": (0, 30)},
    "SwitchNO": {"13": (0, -30), "14": (0, 30)},
    "SwitchNC": {"11": (0, -30), "12": (0, 30)},
    "AuxContactNO": {"13": (0, -30), "14": (0, 30)},
    "AuxContactNC": {"21": (0, -30), "22": (0, 30)},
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
            "Componentes todavía no compatibles con la netlist monofásica: "
            + ", ".join(unsupported)
        )

    wires: list[Wire] = []
    sources: list[VoltageSource] = []
    contacts: list[Contact] = []
    coils: list[Coil] = []
    inputs: dict[str, str] = {}
    loads: dict[str, str] = {}
    used_coils: set[str] = set()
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
        elif kind == "ContactorCoil":
            if label in used_coils:
                raise CadeAdapterError(f"Bobina repetida: {label}")
            used_coils.add(label)
            coils.append(Coil(label, tids["A1"], tids["A2"], 230.0))
        elif kind == "PilotLamp":
            if label in loads:
                raise CadeAdapterError(f"Piloto repetido: {label}")
            load_id = f"LOAD{index}"
            loads[label] = load_id
            coils.append(Coil(load_id, tids["X1"], tids["X2"], 230.0))
        elif kind == "Fuse1P":
            wires.append(Wire(tids["1"], tids["2"]))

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
        ),
        input_ids=inputs,
        load_ids=loads,
        component_count=len(comps),
        original_wire_count=len(segments),
    )
