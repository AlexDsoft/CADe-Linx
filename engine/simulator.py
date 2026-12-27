from collections import defaultdict
from components.base import ElectricalComponent, Wire
from components.library import (
    PowerSupply1P, PowerSupply3P, PowerSupply3PN,
    Contactor3P, AuxContactNO, AuxContactNC, AuxContactNONC,
    ThermalRelay3P, AuxThermalNO, AuxThermalNC, AuxThermalNONC,
    ContactorCoil, TimerCoilTON, TimerCoilTOF,
    TimerContactTON_NO, TimerContactTON_NC, TimerContactTON_NONC,
    TimerContactTOF_NO, TimerContactTOF_NC, TimerContactTOF_NONC,
    PilotLamp, Buzzer
)


def pt_key(pt):
    return (round(pt.x() / 5) * 5, round(pt.y() / 5) * 5)


def control_voltage(p1, p2):
    """Tensión teórica entre potenciales del sistema didáctico 230/400 V.

    None significa que NO hay tensión conocida y admisible; no se
    presupone alimentación ni fallo cuando un circuito está abierto.
    No es un cálculo de corriente, cargas o caída de tensión.
    """
    if p1 is None or p2 is None or p1 == p2:
        return None
    terminals = {p1, p2}
    phases = {"L1", "L2", "L3"}
    if "N" in terminals and len(terminals & phases) == 1:
        return 230.0
    if len(terminals) == 2 and terminals <= phases:
        return 400.0
    return None


class CircuitSimulator:
    def __init__(self, scene):
        self.scene = scene

    def reset(self):
        for item in self.scene.items():
            if isinstance(item, ElectricalComponent):
                item.is_simulating = False
                item.energized = False
                if not item.__class__.__name__.startswith("Fuse"):
                    item.active_state = False
                if isinstance(item, TimerCoilTOF):
                    item.remaining_sec = 0.0
                    item._tof_triggered = False
                elif hasattr(item, "delay_sec"):
                    item.remaining_sec = float(item.delay_sec)
                for t in item.terminals:
                    t.potential = None
                item.update()
            elif isinstance(item, Wire):
                item.energized = False
                item.potential = None
                item.update()
            elif hasattr(item, "is_simulating"):
                item.is_simulating = False

    def step(self, dt_sec: float = 0.1):
        comps = [
            it for it in self.scene.items()
            if isinstance(it, ElectricalComponent) and not getattr(it, "_is_ghost", False)
        ]
        wires = [it for it in self.scene.items() if isinstance(it, Wire)]

        for item in self.scene.items():
            if hasattr(item, "is_simulating") and not isinstance(item, ElectricalComponent):
                item.is_simulating = True

        for c in comps:
            c.is_simulating = True
            for t in c.terminals:
                t.potential = None

        for w in wires:
            w.energized = False
            w.potential = None

        # 1. Construir grafo de conectividad
        adj = defaultdict(set)
        coord_to_terms = defaultdict(list)
        coord_to_wires = defaultdict(list)

        for c in comps:
            for t in c.terminals:
                k = pt_key(t.scene_pos())
                coord_to_terms[k].append(t)
            for t1, t2 in c.internal_connections():
                k1, k2 = pt_key(t1.scene_pos()), pt_key(t2.scene_pos())
                adj[k1].add(k2)
                adj[k2].add(k1)

        for w in wires:
            k1, k2 = pt_key(w.p1), pt_key(w.p2)
            adj[k1].add(k2)
            adj[k2].add(k1)
            coord_to_wires[k1].append(w)
            coord_to_wires[k2].append(w)

        # 2. Propagar potenciales desde fuentes
        sources = []
        for c in comps:
            if isinstance(c, PowerSupply1P):
                sources.append((pt_key(c.t_l.scene_pos()), "L1"))
                sources.append((pt_key(c.t_n.scene_pos()), "N"))
            elif isinstance(c, PowerSupply3P):
                sources.append((pt_key(c.t_l1.scene_pos()), "L1"))
                sources.append((pt_key(c.t_l2.scene_pos()), "L2"))
                sources.append((pt_key(c.t_l3.scene_pos()), "L3"))
            elif isinstance(c, PowerSupply3PN):
                sources.append((pt_key(c.t_l1.scene_pos()), "L1"))
                sources.append((pt_key(c.t_l2.scene_pos()), "L2"))
                sources.append((pt_key(c.t_l3.scene_pos()), "L3"))
                sources.append((pt_key(c.t_n.scene_pos()), "N"))
                sources.append((pt_key(c.t_pe.scene_pos()), "PE"))

        node_potentials = defaultdict(set)
        for start_node, pot in sources:
            visited = set()
            queue = [start_node]
            while queue:
                curr = queue.pop(0)
                if curr in visited:
                    continue
                visited.add(curr)
                node_potentials[curr].add(pot)
                for nxt in adj[curr]:
                    if nxt not in visited:
                        queue.append(nxt)

        priority = ("L1", "L2", "L3", "N", "PE")
        for k, pots in node_potentials.items():
            chosen = next((p for p in priority if p in pots), None)
            for t in coord_to_terms.get(k, []):
                t.potential = chosen
            for w in coord_to_wires.get(k, []):
                k1, k2 = pt_key(w.p1), pt_key(w.p2)
                common = node_potentials.get(k1, set()) & node_potentials.get(k2, set())
                if common:
                    w_pot = next((p for p in priority if p in common), None)
                    w.potential = w_pot
                    w.energized = w_pot in ("L1", "L2", "L3", "N")

        # Detectar puente en estrella (W2-U2-V2) en motores Y/Δ
        for c in comps:
            if c.__class__.__name__ == "Motor3P_YD" and len(c.terminals) >= 6:
                k_w2 = pt_key(c.terminals[3].scene_pos())
                k_u2 = pt_key(c.terminals[4].scene_pos())
                k_v2 = pt_key(c.terminals[5].scene_pos())
                vis, q = set(), [k_w2]
                while q:
                    cur = q.pop(0)
                    if cur in vis:
                        continue
                    vis.add(cur)
                    for nx in adj[cur]:
                        if nx not in vis:
                            q.append(nx)
                if k_u2 in vis and k_v2 in vis:
                    for i in (3, 4, 5):
                        if c.terminals[i].potential is None:
                            c.terminals[i].potential = "Y"

        # 3. Evaluar bobinas, temporizadores y pilotos
        active_coils = set()
        active_ton = set()
        active_tof = set()

        for c in comps:
            if isinstance(c, (ContactorCoil, PilotLamp, Buzzer)):
                p1 = c.terminals[0].potential
                p2 = c.terminals[1].potential
                has_diff = (
                    p1 is not None and p2 is not None and p1 != p2
                    and "PE" not in (p1, p2)
                )
                if isinstance(c, ContactorCoil):
                    actual = control_voltage(p1, p2)
                    nominal = float(getattr(c, "nominal_voltage", 230.0))
                    c.energized = (
                        actual is not None
                        and nominal > 0
                        and abs(actual - nominal) <= nominal * 0.1
                    )
                else:
                    c.energized = has_diff

                if isinstance(c, (ContactorCoil, TimerCoilTON, TimerCoilTOF)) and c.energized:
                    active_coils.add(c.label.strip().upper())

                if isinstance(c, TimerCoilTON):
                    if c.energized:
                        c.remaining_sec = max(0.0, c.remaining_sec - dt_sec)
                        if c.remaining_sec <= 0.01:
                            active_ton.add(c.label.strip().upper())
                    else:
                        c.remaining_sec = float(c.delay_sec)
                elif isinstance(c, TimerCoilTOF):
                    if c.energized:
                        c._tof_triggered = True
                        c.remaining_sec = float(c.delay_sec)
                        active_tof.add(c.label.strip().upper())
                    else:
                        if getattr(c, "_tof_triggered", False):
                            if c.remaining_sec > 0.0:
                                c.remaining_sec = max(0.0, c.remaining_sec - dt_sec)
                                if c.remaining_sec > 0.01:
                                    active_tof.add(c.label.strip().upper())
                                else:
                                    c.remaining_sec = 0.0
                                    c._tof_triggered = False
                            else:
                                c._tof_triggered = False
                        else:
                            c.remaining_sec = 0.0

        # 4. Actualizar contactos asociados (incluye dobles NA+NC)
        tripped_thermals = {
            c.label.strip().upper() for c in comps
            if isinstance(c, ThermalRelay3P) and c.active_state
        }

        for c in comps:
            lbl = c.label.strip().upper()
            if isinstance(c, (TimerContactTON_NO, TimerContactTON_NC, TimerContactTON_NONC)):
                c.active_state = (lbl in active_ton)
            elif isinstance(c, (TimerContactTOF_NO, TimerContactTOF_NC, TimerContactTOF_NONC)):
                c.active_state = (lbl in active_tof)
            elif isinstance(c, (AuxThermalNO, AuxThermalNC, AuxThermalNONC)):
                c.active_state = (lbl in tripped_thermals)
            elif isinstance(c, (Contactor3P, AuxContactNO, AuxContactNC, AuxContactNONC)):
                c.active_state = (lbl in active_coils)
            c.update()

        for w in wires:
            w.update()
