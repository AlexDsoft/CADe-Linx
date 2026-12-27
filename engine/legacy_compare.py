"""Comparación diagnóstica no invasiva de ambos motores sobre el mismo .cade.

No sustituye el motor actual ni modifica el esquema. La comparación
se limita a los componentes admitidos por engine.cade_adapter.
El motor heredado recibe tres ciclos por maniobra: hoy actualiza
los contactos al final de step(), a diferencia del solver iterativo.
"""
from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping, Sequence

from PyQt6.QtWidgets import QApplication

from canvas.sheet import SchematicScene
from components.base import ElectricalComponent
from components.library import (
    Breaker1P, Breaker3P, ContactorCoil, Motor3P, Motor3P_YD,
    PilotLamp, PushButtonNO, PushButtonNC, SwitchNO, SwitchNC,
    ThermalRelay3P, TimerCoilTON,
)
from engine.cade_adapter import CadeAdapterError, adapt_cade
from engine.digital_core import DigitalSimulator
from engine.simulator import CircuitSimulator
from engine.storage import restore_scene_from_dict


_INPUT_TYPES = (
    PushButtonNO, PushButtonNC, SwitchNO, SwitchNC,
    ThermalRelay3P, Breaker1P, Breaker3P,
)


@dataclass(frozen=True)
class ComparisonStep:
    inputs: Mapping[str, bool]
    legacy_states: Mapping[str, bool]
    digital_states: Mapping[str, bool]
    differences: tuple[str, ...]
    diagnostics: tuple[str, ...]
    digital_directions: Mapping[str, str]
    legacy_modes: Mapping[str, str] | None = None
    digital_modes: Mapping[str, str] | None = None


def compare_cade(
    data: dict,
    events: Sequence[Mapping[str, bool]],
    *,
    legacy_cycles: int = 3,
) -> tuple[ComparisonStep, ...]:
    """Compara maniobras de mando en una escena restaurada, sin alterar UI."""
    if legacy_cycles < 1:
        raise ValueError("legacy_cycles debe ser positivo")
    adapted = adapt_cade(data)
    digital = DigitalSimulator(adapted.circuit)

    # QGraphicsScene requiere una QApplication en el proceso de pruebas.
    app = QApplication.instance() or QApplication([])
    scene = SchematicScene()
    restore_scene_from_dict(scene, data)

    legacy = CircuitSimulator(scene)
    legacy.reset()
    controls = {}
    coils = {}
    lamps = {}
    motors = {}
    yd_motors = {}
    for item in scene.items():
        if isinstance(item, _INPUT_TYPES):
            label = item.label.strip().upper()
            if label in controls:
                raise CadeAdapterError(f"Entrada duplicada al restaurar: {label}")
            controls[label] = item
        elif isinstance(item, TimerCoilTON):
            pass  # El TON se compara mediante la secuencia, no como una bobina KM.
        elif isinstance(item, ContactorCoil):
            coils[item.label.strip().upper()] = item
        elif isinstance(item, PilotLamp):
            lamps[item.label.strip().upper()] = item
        elif isinstance(item, Motor3P):
            motors[item.label.strip().upper()] = item
        elif isinstance(item, Motor3P_YD):
            yd_motors[item.label.strip().upper()] = item

    values = {label: False for label in adapted.input_ids}
    out = []
    for changes in events:
        for label, pressed in changes.items():
            label = str(label).strip().upper()
            if label not in values:
                raise CadeAdapterError(f"Entrada inexistente: {label}")
            values[label] = bool(pressed)
        for label, item in controls.items():
            item.active_state = values[label]

        for _ in range(legacy_cycles):
            legacy.step(0.1)
            snap = digital.step({
                adapted.input_ids[label]: pressed
                for label, pressed in values.items()
            }, dt_sec=0.1)
        old = {name: bool(comp.energized) for name, comp in coils.items()}
        old.update({
            f"LAMP:{name}": bool(lamp.energized)
            for name, lamp in lamps.items()
        })
        old.update({
            f"MOTOR:{name}": len({
                term.potential for term in motor.terminals[:3]
                if term.potential in ("L1", "L2", "L3")
            }) == 3
            for name, motor in motors.items()
        })
        old.update({
            f"MOTOR:{name}": motor.connection_mode() != "PARADO"
            for name, motor in yd_motors.items()
        })
        new = {name: name in snap.energized_coils for name in coils}
        new.update({
            f"LAMP:{name}": load_id in snap.energized_coils
            for name, load_id in adapted.load_ids.items()
        })
        new.update({
            f"MOTOR:{name}": name in snap.running_motors
            for name in list(motors) + list(yd_motors)
        })
        diffs = tuple(
            f"{name}: heredado={old.get(name)} nuevo={new.get(name)}"
            for name in sorted(set(old) | set(new))
            if old.get(name) != new.get(name)
        )
        out.append(ComparisonStep(
            inputs=dict(values),
            legacy_states=old,
            digital_states=new,
            differences=diffs,
            diagnostics=tuple(d.code for d in snap.diagnostics),
            digital_directions=dict(snap.motor_directions),
            legacy_modes={
                name: motor.connection_mode() for name, motor in yd_motors.items()
            },
            digital_modes=dict(snap.motor_modes),
        ))
    return tuple(out)


def compare_file(
    path: str | Path,
    events: Sequence[Mapping[str, bool]],
    *,
    legacy_cycles: int = 3,
) -> tuple[ComparisonStep, ...]:
    with open(path, encoding="utf-8") as fp:
        data = json.load(fp)
    return compare_cade(data, events, legacy_cycles=legacy_cycles)


def _events(value: str) -> list[dict[str, bool]]:
    """Secuencia de ejemplo: S1=1;S1=0;S0=1;S0=0."""
    result = [{}]
    for part in value.split(";"):
        part = part.strip()
        if not part:
            continue
        if "=" not in part:
            raise ValueError(f"Maniobra inválida: {part}")
        label, state = part.split("=", 1)
        if state.strip() not in ("0", "1"):
            raise ValueError(f"Estado inválido en {part}: usa 0 o 1")
        result.append({label.strip().upper(): state.strip() == "1"})
    return result


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Compara el simulador heredado con el motor digital en una hoja .cade"
    )
    parser.add_argument("file", help="Archivo de esquema .cade")
    parser.add_argument(
        "--sequence", default="",
        help="Maniobras separadas por ; (ejemplo: 'S1=1;S1=0;S0=1')",
    )
    args = parser.parse_args()
    try:
        results = compare_file(args.file, _events(args.sequence))
    except (OSError, ValueError, CadeAdapterError) as exc:
        parser.exit(2, f"No se puede comparar el circuito: {exc}\n")

    failures = 0
    for i, step in enumerate(results):
        status = "IGUAL" if not step.differences else "DIFERENTE"
        print(f"Paso {i}: {status} | entradas={dict(step.inputs)} "
              f"| heredado={dict(step.legacy_states)} "
              f"| digital={dict(step.digital_states)} "
              f"| sentido_nuevo={dict(step.digital_directions)}"
              f"| modo_YD_antiguo={dict(step.legacy_modes or {})}"
              f"| modo_YD_nuevo={dict(step.digital_modes or {})}"
              f"| diagnósticos={step.diagnostics}")
        for diff in step.differences:
            print("  Diferencia: " + diff)
        failures += bool(step.differences)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
