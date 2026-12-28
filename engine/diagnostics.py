"""Detección exclusiva de cortocircuitos en el esquema del alumno.

No diagnostica fallos de maniobra, pérdida de fase, bobinas, extremos
libres, ni propone correcciones. El circuito se simula tal como está.
El análisis identifica únicamente la continuidad directa entre dos
potenciales de alimentación incompatibles a través de cables y
contactos actualmente cerrados. No calcula intensidades ni dispara
físicamente ninguna protección.
"""
from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass
from typing import Any

from components.base import ElectricalComponent, Wire
from components.library import PowerSupply1P, PowerSupply3P, PowerSupply3PN
from engine.simulator import pt_key


SHORT_CIRCUIT_CODES = frozenset({
    "CORTOCIRCUITO_ENTRE_FASES",
    "CORTOCIRCUITO_FASE_NEUTRO",
    "CONTACTO_FASE_TIERRA",
})


@dataclass(frozen=True)
class ConnectionDiagnostic:
    code: str
    severity: str
    title: str
    detail: str
    components: tuple[Any, ...] = ()
    wires: tuple[Any, ...] = ()
    point: tuple[int, int] | None = None


def _short_pair(sources):
    """Seleccionar un par incompatible; nunca clasificar N-PE como corto."""
    by_potential = defaultdict(list)
    for position, potential, component in sources:
        by_potential[potential].append((position, potential, component))

    phases = [p for p in ("L1", "L2", "L3") if p in by_potential]
    if len(phases) >= 2:
        return (
            "CORTOCIRCUITO_ENTRE_FASES",
            "Cortocircuito entre fases",
            by_potential[phases[0]][0], by_potential[phases[1]][0],
        )
    if phases and "N" in by_potential:
        return (
            "CORTOCIRCUITO_FASE_NEUTRO",
            "Cortocircuito entre fase y neutro",
            by_potential[phases[0]][0], by_potential["N"][0],
        )
    if phases and "PE" in by_potential:
        return (
            "CONTACTO_FASE_TIERRA",
            "Cortocircuito fase-tierra (PE)",
            by_potential[phases[0]][0], by_potential["PE"][0],
        )
    return None


def analyze_scene(scene) -> tuple[ConnectionDiagnostic, ...]:
    """Devolver SOLO cortocircuitos; () si no existe ninguno.

    El grafo incluye conexiones internas de contactos cerrados, pero
    no confunde cruces de cables sin nodo con uniones. Un contacto
    abierto impide la propagación entre sus terminales.
    """
    components = [
        item for item in scene.items()
        if isinstance(item, ElectricalComponent)
        and not getattr(item, "_is_ghost", False)
        and not getattr(item, "_is_thumbnail", False)
    ]
    wires = [item for item in scene.items() if isinstance(item, Wire)]
    adjacency = defaultdict(list)
    source_nodes = defaultdict(list)

    for component in components:
        for terminal_a, terminal_b in component.internal_connections():
            a = pt_key(terminal_a.scene_pos())
            b = pt_key(terminal_b.scene_pos())
            adjacency[a].append((b, component))
            adjacency[b].append((a, component))

        if isinstance(component, PowerSupply1P):
            source_terminals = ((component.t_l, "L1"), (component.t_n, "N"))
        elif isinstance(component, PowerSupply3PN):
            source_terminals = (
                (component.t_l1, "L1"), (component.t_l2, "L2"),
                (component.t_l3, "L3"), (component.t_n, "N"),
                (component.t_pe, "PE"),
            )
        elif isinstance(component, PowerSupply3P):
            source_terminals = (
                (component.t_l1, "L1"), (component.t_l2, "L2"),
                (component.t_l3, "L3"),
            )
        else:
            source_terminals = ()

        for terminal, potential in source_terminals:
            source_nodes[pt_key(terminal.scene_pos())].append(
                (potential, component)
            )

    for wire in wires:
        a, b = pt_key(wire.p1), pt_key(wire.p2)
        adjacency[a].append((b, wire))
        adjacency[b].append((a, wire))

    diagnostics = []
    visited = set()

    for start in set(adjacency) | set(source_nodes):
        if start in visited:
            continue
        queue = deque([start])
        visited.add(start)
        sources = []
        while queue:
            node = queue.popleft()
            for potential, component in source_nodes.get(node, ()):
                sources.append((node, potential, component))
            for neighbor, _item in adjacency[node]:
                if neighbor not in visited:
                    visited.add(neighbor)
                    queue.append(neighbor)

        conflict = _short_pair(sources)
        if conflict is None:
            continue

        code, title, first, second = conflict
        origin, goal = first[0], second[0]
        route = {origin: ()}
        pending = deque([origin])
        while pending and goal not in route:
            node = pending.popleft()
            for neighbor, item in adjacency[node]:
                if neighbor not in route:
                    route[neighbor] = route[node] + (item,)
                    pending.append(neighbor)

        path_items = route.get(goal, ())
        highlighted_wires = tuple(dict.fromkeys(
            item for item in path_items if isinstance(item, Wire)
        ))
        highlighted_components = tuple(dict.fromkeys(
            [first[2], second[2]]
            + [item for item in path_items if isinstance(item, ElectricalComponent)]
        ))
        diagnostics.append(ConnectionDiagnostic(
            code=code,
            severity="error",
            title=title,
            detail=(
                f"Un conductor une directamente los potenciales "
                f"{first[1]} y {second[1]}. "
                "Se pausa la simulación y se señala el recorrido detectado. "
                "No se calculan corrientes de defecto ni se simula el "
                "disparo automático de una protección."
            ),
            components=highlighted_components,
            wires=highlighted_wires,
            point=origin,
        ))

    return tuple(sorted(
        diagnostics, key=lambda issue: (issue.code, issue.point or (0, 0))
    ))
