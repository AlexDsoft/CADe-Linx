"""Diagnósticos de conexión sobre la escena que dibuja el alumno.

No compara con plantillas resueltas: inspecciona el grafo conductor
real del proyecto en el estado actual de sus contactos.

Alcance: cortocircuitos entre potenciales de fuente, pérdida/duplicación
de fase en motor, y extremos de cable libres. No calcula intensidades ni
supone que una bobina desenergizada sea una avería.
"""
from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass
from typing import Any

from components.base import ElectricalComponent, Wire
from components.library import (
    ContactorCoil, Motor3P, Motor3P_YD,
    PowerSupply1P, PowerSupply3P, PowerSupply3PN,
)
from engine.simulator import pt_key, control_voltage


@dataclass(frozen=True)
class ConnectionDiagnostic:
    code: str
    severity: str  # "error", "warning", "info"
    title: str
    detail: str
    components: tuple[Any, ...] = ()
    wires: tuple[Any, ...] = ()
    point: tuple[int, int] | None = None


def _on_segment(p, a, b):
    px, py = p
    ax, ay = a
    bx, by = b
    return ((px - ax) * (by - ay) == (py - ay) * (bx - ax)
            and min(ax, bx) <= px <= max(ax, bx)
            and min(ay, by) <= py <= max(ay, by))


def _short_code(pots):
    phases = set(pots) & {"L1", "L2", "L3"}
    if len(phases) > 1:
        return "CORTOCIRCUITO_ENTRE_FASES", "Cortocircuito entre fases"
    if phases and "N" in pots:
        return "CORTOCIRCUITO_FASE_NEUTRO", "Cortocircuito entre fase y neutro"
    if phases and "PE" in pots:
        return "CONTACTO_FASE_TIERRA", "Fase conectada directamente a PE"
    if "N" in pots and "PE" in pots:
        return "UNION_NEUTRO_TIERRA", "Revisar unión entre N y PE"
    return "POTENCIALES_INCOMPATIBLES", "Potenciales incompatibles"


def analyze_scene(scene) -> tuple[ConnectionDiagnostic, ...]:
    """Analiza conectividad y fallos observables de cualquier esquema del editor.

    La detección de cortocircuitos usa los cierres de contacto existentes.
    Los cruces interiores de cables NO son uniones eléctricas. El punto
    terminal de una derivación se considera unión si el otro cable fue
    dividido en ese lugar, como hace la herramienta de cableado.
    """
    comps = [
        item for item in scene.items()
        if isinstance(item, ElectricalComponent)
        and not getattr(item, "_is_ghost", False)
        and not getattr(item, "_is_thumbnail", False)
    ]
    wires = [item for item in scene.items() if isinstance(item, Wire)]
    adj = defaultdict(list)
    terminal_pts = set()
    source_nodes = defaultdict(list)
    # Nodo -> (potencial, fuente) solo cuando ambas informaciones
    # son inequívocas. Nunca se deducen voltajes entre fuentes distintas.
    powered_nodes = {}
    for comp in comps:
        for terminal in comp.terminals:
            terminal_pts.add(pt_key(terminal.scene_pos()))
        for a, b in comp.internal_connections():
            x, y = pt_key(a.scene_pos()), pt_key(b.scene_pos())
            adj[x].append((y, comp))
            adj[y].append((x, comp))
        source_terminals = ()
        if isinstance(comp, PowerSupply1P):
            source_terminals = ((comp.t_l, "L1"), (comp.t_n, "N"))
        elif isinstance(comp, PowerSupply3PN):
            source_terminals = (
                (comp.t_l1, "L1"), (comp.t_l2, "L2"),
                (comp.t_l3, "L3"), (comp.t_n, "N"), (comp.t_pe, "PE"),
            )
        elif isinstance(comp, PowerSupply3P):
            source_terminals = (
                (comp.t_l1, "L1"), (comp.t_l2, "L2"), (comp.t_l3, "L3"),
            )
        for terminal, potential in source_terminals:
            source_nodes[pt_key(terminal.scene_pos())].append((potential, comp))

    wire_endpoints = defaultdict(list)
    for wire in wires:
        a, b = pt_key(wire.p1), pt_key(wire.p2)
        adj[a].append((b, wire))
        adj[b].append((a, wire))
        wire_endpoints[a].append(wire)
        wire_endpoints[b].append(wire)

    diagnostics = []
    visited = set()
    nodes = set(adj) | set(source_nodes)
    for initial in nodes:
        if initial in visited:
            continue
        queue = deque([initial])
        visited.add(initial)
        net_nodes = []
        sources = []
        while queue:
            node = queue.popleft()
            net_nodes.append(node)
            for potential, comp in source_nodes.get(node, ()):
                sources.append((node, potential, comp))
            for neighbor, _item in adj[node]:
                if neighbor not in visited:
                    visited.add(neighbor)
                    queue.append(neighbor)

        pots = {pot for _, pot, _ in sources}
        unique_tags = {(id(comp), pot) for _node, pot, comp in sources}
        if len(unique_tags) == 1:
            _node, pot, source_comp = sources[0]
            for node in net_nodes:
                powered_nodes[node] = (pot, source_comp)
        if len(pots) <= 1:
            continue
        code, title = _short_code(pots)
        first = sources[0]
        other = next(
            ((p, pot, comp) for p, pot, comp in sources if pot != first[1]),
            None,
        )
        if other is None:
            continue

        # Ruta más corta entre ambos potenciales incompatibles. Es una
        # localización orientativa, no un cálculo de corriente de falta.
        start, goal = first[0], other[0]
        paths = {start: ()}
        pending = deque([start])
        while pending and goal not in paths:
            node = pending.popleft()
            for neighbor, item in adj[node]:
                if neighbor not in paths:
                    paths[neighbor] = paths[node] + (item,)
                    pending.append(neighbor)
        route = paths.get(goal, ())
        issue_wires = tuple(dict.fromkeys(
            it for it in route if isinstance(it, Wire)
        ))
        issue_comps = tuple(dict.fromkeys(
            [first[2], other[2]]
            + [it for it in route if isinstance(it, ElectricalComponent)]
        ))
        is_neutral_earth = code == "UNION_NEUTRO_TIERRA"
        detail = (
            "La unión directa entre N y PE debe revisarse según el "
            "esquema de puesta a tierra y el lugar de conexión. "
            "No necesariamente representa un cortocircuito."
            if is_neutral_earth else
            f"Un mismo conductor une los potenciales "
            f"{', '.join(sorted(pots))}. Comprueba los cables y "
            "contactos resaltados. No se calcula la corriente de fallo "
            "ni se presupone el disparo de una protección."
        )
        diagnostics.append(ConnectionDiagnostic(
            code=code,
            severity="warning" if is_neutral_earth else "error",
            title=title, detail=detail,
            components=issue_comps, wires=issue_wires,
            point=start,
        ))

    has_short = any(d.severity == "error" for d in diagnostics)
    if not has_short:
        # Revisar tensión nominal SOLO si ambos bornes reciben una
        # alimentación identificable de la misma fuente. Una bobina
        # apagada porque el contacto está abierto NO es una avería.
        for comp in comps:
            if not isinstance(comp, ContactorCoil):
                continue
            terminal_a, terminal_b = comp.terminals[:2]
            potential_a = powered_nodes.get(pt_key(terminal_a.scene_pos()))
            potential_b = powered_nodes.get(pt_key(terminal_b.scene_pos()))
            if (
                potential_a is None
                or potential_b is None
                or potential_a[1] is not potential_b[1]
            ):
                continue
            actual = control_voltage(potential_a[0], potential_b[0])
            nominal = float(getattr(comp, "nominal_voltage", 230.0))
            if actual is None or nominal <= 0:
                continue
            if abs(actual - nominal) > nominal * 0.1:
                diagnostics.append(ConnectionDiagnostic(
                    code="TENSION_INCORRECTA_BOBINA",
                    severity="warning",
                    title=f"{comp.label}: tensión de bobina incorrecta",
                    detail=(
                        f"{comp.label} está configurada para {nominal:g} V y "
                        f"recibe {actual:g} V entre A1 y A2. En este modelo "
                        "no se energiza. Verifica la alimentación y la "
                        "tensión nominal del componente; no se simulan "
                        "daños, calentamiento ni vibraciones."
                    ),
                    components=(comp,),
                    point=pt_key(terminal_a.scene_pos()),
                ))

        for comp in comps:
            if not isinstance(comp, (Motor3P, Motor3P_YD)):
                continue
            terminals = comp.terminals[:3]
            phases = [t.potential for t in terminals]
            present = [v for v in phases if v in ("L1", "L2", "L3")]
            if not present:
                continue  # Motor apagado: no es un error.
            if len(present) < 3:
                missing = [
                    t.name for t, v in zip(terminals, phases)
                    if v not in ("L1", "L2", "L3")
                ]
                diagnostics.append(ConnectionDiagnostic(
                    code="PERDIDA_FASE", severity="warning",
                    title=f"{comp.label}: falta una fase",
                    detail=(
                        f"El motor recibe tensión en {len(present)} de 3 bornes. "
                        f"Sin fase en {', '.join(missing)}. Revisa las "
                        "conexiones y los contactos de potencia; "
                        "no se estima el daño térmico."
                    ),
                    components=(comp,),
                    point=pt_key(terminals[0].scene_pos()),
                ))
            elif len(set(present)) < 3:
                diagnostics.append(ConnectionDiagnostic(
                    code="FASES_REPETIDAS", severity="warning",
                    title=f"{comp.label}: fases repetidas",
                    detail=(
                        "U1, V1 y W1 no reciben tres fases distintas. "
                        "Comprueba el cableado de potencia."
                    ),
                    components=(comp,),
                    point=pt_key(terminals[0].scene_pos()),
                ))

    # Avisar de extremos de cable libres sin exigir que el circuito
    # esté completo: no todos los bornes de un componente deben cablearse.
    reported = set()
    for wire in wires:
        for pt in (pt_key(wire.p1), pt_key(wire.p2)):
            if pt in terminal_pts or len(wire_endpoints[pt]) != 1:
                continue
            # Si el extremo cae en el interior de otro segmento, la
            # unión debe hacerse con la herramienta de derivación.
            mid_wire = next(
                (candidate for candidate in wires if candidate is not wire
                 and _on_segment(
                     pt, pt_key(candidate.p1), pt_key(candidate.p2)
                 )
                 and pt not in (pt_key(candidate.p1), pt_key(candidate.p2))),
                None,
            )
            if mid_wire is not None:
                code = "DERIVACION_SIN_NODO"
                title = "Derivación sin punto de unión"
                detail = (
                    f"Un cable termina en ({pt[0]}, {pt[1]}) sobre "
                    "otro segmento no dividido. Confirma la unión "
                    "eléctrica con la herramienta de cableado."
                )
                involved = (wire, mid_wire)
                severity = "warning"
            else:
                code = "EXTREMO_LIBRE"
                title = "Extremo de cable sin conectar"
                detail = (
                    f"El cable termina en ({pt[0]}, {pt[1]}) sin otro cable "
                    "ni borne. Puede ser un trabajo sin terminar."
                )
                involved = (wire,)
                severity = "info"
            key = (code, pt)
            if key in reported:
                continue
            reported.add(key)
            diagnostics.append(ConnectionDiagnostic(
                code=code, severity=severity, title=title, detail=detail,
                wires=involved, point=pt,
            ))

    order = {"error": 0, "warning": 1, "info": 2}
    return tuple(sorted(diagnostics, key=lambda d: (order[d.severity], d.code, d.point or (0, 0))))
