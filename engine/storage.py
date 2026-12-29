import json
import inspect
import math
import os
import tempfile
from PyQt6.QtCore import QPointF
from PyQt6.QtWidgets import QGraphicsScene
from components.base import ElectricalComponent, Wire, FreeTextItem
import components.library as _lib

COMP_CLASSES = {
    _name: _cls
    for _name, _cls in inspect.getmembers(_lib, inspect.isclass)
    if issubclass(_cls, ElectricalComponent) and _cls is not ElectricalComponent and not _name.startswith("_")
}


def serialize_scene_to_dict(scene) -> dict:
    rect = scene.sceneRect()
    data = {
        "metadata": {
            "project": getattr(scene, "meta_project", "ARRANQUE DIRECTO MOTOR TRIFASICO"),
            "author": getattr(scene, "meta_author", "ALUMNO / PROFESOR"),
            "system": getattr(scene, "meta_system", "CADe Linx"),
            "width": int(rect.width()),
            "height": int(rect.height()),
        },
        "components": [],
        "wires": [],
        "texts": [],
    }
    # Opcional: no perder los pares de exclusión al guardar una hoja .cade.
    interlocks = getattr(scene, "meta_break_before_make", [])
    if interlocks:
        data["metadata"]["break_before_make"] = [
            list(pair) for pair in interlocks
        ]
    for item in scene.items():
        if isinstance(item, ElectricalComponent):
            if getattr(item, "_is_ghost", False) or item.opacity() < 0.9:
                continue
            comp_data = {
                "type": item.__class__.__name__,
                "label": item.label,
                "x": float(item.pos().x()),
                "y": float(item.pos().y()),
            }
            if hasattr(item, "nominal_voltage"):
                comp_data["nominal_voltage"] = float(item.nominal_voltage)
            if hasattr(item, "delay_sec"):
                comp_data["delay_sec"] = float(item.delay_sec)
            if hasattr(item, "lamp_color"):
                comp_data["lamp_color"] = item.lamp_color
            if hasattr(item, "contact_mode"):
                comp_data["contact_mode"] = item.contact_mode
            data["components"].append(comp_data)
        elif isinstance(item, Wire):
            data["wires"].append({
                "x1": float(item.p1.x()),
                "y1": float(item.p1.y()),
                "x2": float(item.p2.x()),
                "y2": float(item.p2.y()),
                "wire_type": item.wire_type,
                "label": getattr(item, "label", ""),
                "j1": bool(item.junction_p1),
                "j2": bool(item.junction_p2),
            })
        elif isinstance(item, FreeTextItem):
            data["texts"].append({
                "text": item.toPlainText(),
                "x": float(item.pos().x()),
                "y": float(item.pos().y()),
                "font_size": int(item.font_size),
                "bold": bool(item.is_bold),
                "color": item.color_hex,
            })
    return data


def restore_scene_from_dict(scene, data: dict):
    for v in scene.views():
        v.preview_line = None
        v.snap_marker = None
        v.wire_start = None
        v.ghost_item = None
        if hasattr(v, "preview_lines_3ph"):
            v.preview_lines_3ph = []
        v._last_3ph_wires = None
        v._last_3ph_dir = None
        v._last_single_wire = None

    scene.clear()
    meta = data.get("metadata", {}) if isinstance(data.get("metadata"), dict) else {}
    scene.meta_project = str(meta.get("project", "ARRANQUE DIRECTO MOTOR TRIFASICO"))
    scene.meta_author = str(meta.get("author", "ALUMNO / PROFESOR"))
    scene.meta_system = str(meta.get("system", "CADe Linx"))
    interlocks = meta.get("break_before_make", [])
    if (
        not isinstance(interlocks, list)
        or any(
            not isinstance(pair, list)
            or len(pair) != 2
            or not all(isinstance(label, str) and label.strip() for label in pair)
            for pair in interlocks
        )
    ):
        raise ValueError(
            "metadata.break_before_make debe contener pares de bobinas válidos"
        )
    scene.meta_break_before_make = [list(pair) for pair in interlocks]
    try:
        w_sheet = max(1600, int(meta.get("width", 1600)))
    except (TypeError, ValueError):
        w_sheet = 1600
    try:
        h_sheet = max(1100, int(meta.get("height", 1100)))
    except (TypeError, ValueError):
        h_sheet = 1100
    scene.setSceneRect(0, 0, w_sheet, h_sheet)

    for c in data.get("components", []):
        cls_name = c.get("type")
        cls = COMP_CLASSES.get(cls_name)
        if cls:
            item = cls()
            item.label = str(c.get("label", getattr(item, "label", "X1")))
            try:
                px, py = float(c.get("x", 0)), float(c.get("y", 0))
            except (TypeError, ValueError):
                px, py = 0.0, 0.0
            item.setPos(QPointF(px, py))
            item._last_elastic_pos = QPointF(item.pos())
            if "nominal_voltage" in c and hasattr(item, "nominal_voltage"):
                try:
                    value = float(c["nominal_voltage"])
                    if 1.0 <= value <= 1000.0:
                        item.nominal_voltage = value
                    else:
                        raise ValueError("nominal_voltage fuera de rango")
                except (TypeError, ValueError) as exc:
                    raise ValueError(
                        f"Tensión nominal no válida en {item.label}"
                    ) from exc
            if "delay_sec" in c:
                try:
                    d_val = float(c["delay_sec"])
                    item.delay_sec = d_val
                    item.remaining_sec = d_val
                except (TypeError, ValueError):
                    pass
            if "lamp_color" in c:
                item.lamp_color = str(c["lamp_color"])
            if "contact_mode" in c and hasattr(item, "set_contact_mode"):
                item.set_contact_mode(str(c["contact_mode"]))
            scene.addItem(item)

    for w_data in data.get("wires", []):
        try:
            p1 = QPointF(float(w_data["x1"]), float(w_data["y1"]))
            p2 = QPointF(float(w_data["x2"]), float(w_data["y2"]))
        except (KeyError, TypeError, ValueError):
            continue
        w = Wire(p1, p2, w_data.get("wire_type", "PHASE"))
        w.label = str(w_data.get("label", ""))
        w.junction_p1 = bool(w_data.get("j1", False))
        w.junction_p2 = bool(w_data.get("j2", False))
        scene.addItem(w)

    for t_data in data.get("texts", []):
        try:
            tx, ty = float(t_data.get("x", 0)), float(t_data.get("y", 0))
        except (TypeError, ValueError):
            tx, ty = 0.0, 0.0
        txt = FreeTextItem(
            str(t_data.get("text", "Texto")),
            font_size=int(t_data.get("font_size", 12)),
            bold=bool(t_data.get("bold", True)),
            color_hex=str(t_data.get("color", "#1E293B")),
        )
        txt.setPos(QPointF(tx, ty))
        scene.addItem(txt)

    scene.update()
    for v in scene.views():
        if hasattr(v, "_update_ghost_item"):
            v._update_ghost_item()


def save_schematic(scene, filepath: str):
    """Guardar sin destruir la versión anterior si falla la escritura.

    El fichero temporal reside en la misma carpeta que el destino, de
    modo que os.replace sustituye el archivo de forma atómica.
    """
    data = serialize_scene_to_dict(scene)
    destination = os.path.abspath(filepath)
    directory = os.path.dirname(destination)
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=directory,
            prefix=".cade-linx-", suffix=".tmp", delete=False,
        ) as temp:
            tmp_path = temp.name
            json.dump(data, temp, indent=2, ensure_ascii=False)
            temp.flush()
            os.fsync(temp.fileno())
        os.replace(tmp_path, destination)
        tmp_path = None
    finally:
        if tmp_path is not None and os.path.exists(tmp_path):
            os.unlink(tmp_path)


def _validate_loaded_schematic(data):
    """Rechazar archivos dañados antes de alterar la hoja abierta.

    Un tipo desconocido o un tramo roto no deben desaparecer en silencio
    cuando el alumno vuelve a guardar el proyecto.
    """
    if not isinstance(data, dict):
        raise ValueError("El archivo .cade debe contener un objeto JSON")
    for required in ("components", "wires"):
        if required not in data:
            raise ValueError(f"Archivo .cade incompleto: falta {required}")
    for field in ("components", "wires", "texts"):
        if not isinstance(data.get(field, []), list):
            raise ValueError(f"El campo {field} debe ser una lista")
    for i, component in enumerate(data.get("components", [])):
        if not isinstance(component, dict):
            raise ValueError(f"Componente {i} no válido")
        name = component.get("type")
        if name not in COMP_CLASSES:
            raise ValueError(
                f"Componente {i} no reconocido: {name!s}. "
                "No se abre el archivo para evitar perder elementos."
            )
        try:
            coordinates = (float(component.get("x", 0)), float(component.get("y", 0)))
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Coordenadas inválidas en componente {i}") from exc
        if not all(map(math.isfinite, coordinates)):
            raise ValueError(f"Coordenadas inválidas en componente {i}")
    for i, wire in enumerate(data.get("wires", [])):
        if not isinstance(wire, dict):
            raise ValueError(f"Cable {i} no válido")
        try:
            coordinates = tuple(float(wire[k]) for k in ("x1", "y1", "x2", "y2"))
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"Coordenadas inválidas en cable {i}") from exc
        if not all(map(math.isfinite, coordinates)):
            raise ValueError(f"Coordenadas inválidas en cable {i}")
    for i, annotation in enumerate(data.get("texts", [])):
        if not isinstance(annotation, dict):
            raise ValueError(f"Anotación {i} no válida")


def load_schematic(scene, filepath: str):
    """Validar la apertura completa antes de sustituir la hoja actual."""
    with open(filepath, "r", encoding="utf-8") as source:
        data = json.load(source)
    _validate_loaded_schematic(data)
    # La restauración valida también metadatos y propiedades. Si falla,
    # la escena del alumno permanece intacta: solo se limpia la temporal.
    staging = QGraphicsScene()
    restore_scene_from_dict(staging, data)
    restore_scene_from_dict(scene, data)
