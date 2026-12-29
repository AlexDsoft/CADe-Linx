import math
import copy
from PyQt6.QtWidgets import (
    QGraphicsScene, QGraphicsView, QGraphicsLineItem,
    QGraphicsEllipseItem, QInputDialog
)
from PyQt6.QtCore import Qt, QRectF, QPointF
from PyQt6.QtGui import (
    QPen, QColor, QBrush, QPainter, QFont, QKeySequence, QPolygonF
)

from components.base import ElectricalComponent, Wire, FreeTextItem
from components.library import get_next_available_label, AUTO_NUMBER_CLASSES
from engine.storage import serialize_scene_to_dict, restore_scene_from_dict, COMP_CLASSES


def _px_font(pt: int, bold: bool = False) -> QFont:
    f = QFont("SansSerif")
    f.setPixelSize(max(1, round(pt * 96 / 72)))
    if bold:
        f.setWeight(QFont.Weight.Bold)
    return f


class SchematicScene(QGraphicsScene):
    MIN_W = 1600
    MIN_H = 1100

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setSceneRect(0, 0, self.MIN_W, self.MIN_H)
        self.meta_project = "ARRANQUE DIRECTO MOTOR TRIFASICO"
        self.meta_author = "ALUMNO / PROFESOR"
        self.meta_system = "CADe Linx"
        # Enclavamientos de seguridad declarados por la hoja .cade.
        # Conservarlos al abrir, editar y guardar; no añadir ninguno por defecto.
        self.meta_break_before_make = []
        self.grid_mode = "dots"  # "dots", "lines", "none"
        self._suppress_elastic = False

    def set_grid_mode(self, mode: str):
        if mode in ("dots", "lines", "none"):
            self.grid_mode = mode
            self.update()

    def ensure_margin_for_point(self, pt: QPointF):
        """Amplía automáticamente la hoja si se coloca un elemento cerca del borde derecho o inferior."""
        r = self.sceneRect()
        w, h = r.width(), r.height()
        changed = False
        if pt.x() > w - 180:
            w = int((pt.x() + 400) // 100) * 100
            changed = True
        if pt.y() > h - 180:
            h = int((pt.y() + 400) // 100) * 100
            changed = True
        if changed:
            self.setSceneRect(0, 0, w, h)
            self.update()

    def fit_sheet_to_content(self):
        """Adapta el tamaño del formato al contenido real dibujado (respetando el mínimo 1600x1100)."""
        max_x, max_y = 0.0, 0.0
        for item in self.items():
            if isinstance(item, (ElectricalComponent, FreeTextItem)) and not getattr(item, "_is_ghost", False):
                br = item.sceneBoundingRect()
                max_x = max(max_x, br.right())
                max_y = max(max_y, br.bottom())
            elif isinstance(item, Wire):
                max_x = max(max_x, item.p1.x(), item.p2.x())
                max_y = max(max_y, item.p1.y(), item.p2.y())
        new_w = max(self.MIN_W, int((max_x + 220) // 100) * 100)
        new_h = max(self.MIN_H, int((max_y + 200) // 100) * 100)
        self.setSceneRect(0, 0, new_w, new_h)
        self.update()

    def title_block_rect(self) -> QRectF:
        r = self.sceneRect()
        w, h = int(r.width()), int(r.height())
        return QRectF(w - 620, h - 100, 600, 80)

    def drawBackground(self, painter: QPainter, rect: QRectF):
        painter.fillRect(rect, QColor("#FFFFFF"))
        sr = self.sceneRect()
        W, H = int(sr.width()), int(sr.height())

        min_x = max(21, int(math.floor(rect.left())))
        max_x = min(W - 21, int(math.ceil(rect.right())))
        min_y = max(21, int(math.floor(rect.top())))
        max_y = min(H - 21, int(math.ceil(rect.bottom())))

        if self.grid_mode == "lines" and min_x <= max_x and min_y <= max_y:
            start_x10 = int(math.ceil(min_x / 10.0)) * 10
            start_y10 = int(math.ceil(min_y / 10.0)) * 10
            painter.setPen(QPen(QColor("#F1F5F9"), 0.8))
            for x in range(start_x10, max_x + 1, 10):
                painter.drawLine(x, min_y, x, max_y)
            for y in range(start_y10, max_y + 1, 10):
                painter.drawLine(min_x, y, max_x, y)

            start_x50 = int(math.ceil(min_x / 50.0)) * 50
            start_y50 = int(math.ceil(min_y / 50.0)) * 50
            painter.setPen(QPen(QColor("#CBD5E1"), 1.0))
            for x in range(start_x50, max_x + 1, 50):
                painter.drawLine(x, min_y, x, max_y)
            for y in range(start_y50, max_y + 1, 50):
                painter.drawLine(min_x, y, max_x, y)

        elif self.grid_mode == "dots" and min_x <= max_x and min_y <= max_y:
            start_x = int(math.ceil(min_x / 10.0)) * 10
            start_y = int(math.ceil(min_y / 10.0)) * 10
            minor_pts = []
            major_pts = []
            for x in range(start_x, max_x + 1, 10):
                xm = (x % 50 == 0)
                for y in range(start_y, max_y + 1, 10):
                    if xm and (y % 50 == 0):
                        major_pts.append(QPointF(x, y))
                    else:
                        minor_pts.append(QPointF(x, y))
            if minor_pts:
                painter.setPen(QPen(QColor("#CBD5E1"), 1.5))
                painter.drawPoints(QPolygonF(minor_pts))
            if major_pts:
                painter.setPen(QPen(QColor("#94A3B8"), 2.0))
                painter.drawPoints(QPolygonF(major_pts))

        # Marco normalizado dinámico y cajetín técnico
        painter.setPen(QPen(QColor("#334155"), 1.8))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(20, 20, W - 40, H - 40)

        tb_x, tb_y, tb_w, tb_h = W - 620, H - 100, 600, 80
        painter.setBrush(QBrush(QColor("#F8FAFC")))
        painter.drawRect(tb_x, tb_y, tb_w, tb_h)
        painter.setPen(QPen(QColor("#64748B"), 1.0))
        painter.drawLine(tb_x, tb_y + 28, tb_x + tb_w, tb_y + 28)
        painter.drawLine(tb_x, tb_y + 54, tb_x + tb_w, tb_y + 54)
        painter.drawLine(tb_x + 380, tb_y + 28, tb_x + 380, tb_y + tb_h)

        painter.setFont(_px_font(9, True))
        painter.setPen(QPen(QColor("#1D4ED8"), 1.2))
        painter.drawText(tb_x + 12, tb_y + 19, f"PROYECTO: {self.meta_project}")

        painter.setFont(_px_font(8, False))
        painter.setPen(QPen(QColor("#1E293B"), 1.0))
        painter.drawText(tb_x + 12, tb_y + 46, f"AUTOR: {self.meta_author}")
        painter.drawText(tb_x + 390, tb_y + 46, "NORMA: UNE-EN 60617")
        painter.drawText(tb_x + 12, tb_y + 71, f"SISTEMA: {self.meta_system}")
        painter.drawText(tb_x + 390, tb_y + 71, f"FORMATO: {W}x{H} (Doble clic)")


class SchematicView(QGraphicsView):
    MIN_ZOOM = 0.25
    MAX_ZOOM = 4.0

    def __init__(self, scene: SchematicScene, parent=None):
        super().__init__(scene, parent)
        self.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        self.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        self.setMouseTracking(True)
        self.setDragMode(QGraphicsView.DragMode.RubberBandDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        self.setFrameShape(QGraphicsView.Shape.NoFrame)

        self.active_tool = None
        self.is_simulating = False
        self.show_guides = True
        self.guide_pos = QPointF(0, 0)

        self.wire_start = None
        self.preview_line = None
        self.preview_lines_3ph = []
        self.snap_marker = None
        self.ghost_item = None
        self._last_3ph_wires = None
        self._last_3ph_dir = None
        self._last_single_wire = None

        self.undo_stack = []
        self.redo_stack = []
        self._clipboard = None
        self._drag_snapshot = None

    # ==========================================
    # NOTIFICACIONES A LA VENTANA PRINCIPAL
    # ==========================================
    def _notify_dirty(self):
        win = self.window()
        if hasattr(win, "mark_dirty"):
            win.mark_dirty()

    def _notify_zoom(self):
        win = self.window()
        if hasattr(win, "update_zoom_label"):
            win.update_zoom_label(self.get_zoom_percent())

    def _notify_selection(self):
        win = self.window()
        if hasattr(win, "refresh_properties_panel"):
            win.refresh_properties_panel()

    def _notify_status(self):
        win = self.window()
        if hasattr(win, "update_status_message"):
            win.update_status_message()

    # ==========================================
    # ZOOM Y ENCUADRE
    # ==========================================
    def get_zoom_percent(self) -> float:
        return max(1.0, self.transform().m11() * 100.0)

    def apply_zoom_factor(self, factor: float):
        cur = self.transform().m11()
        if cur <= 0:
            cur = 1.0
        target = max(self.MIN_ZOOM, min(self.MAX_ZOOM, cur * factor))
        real_factor = target / cur
        if abs(real_factor - 1.0) > 1e-4:
            self.scale(real_factor, real_factor)
        self._notify_zoom()

    def zoom_in(self):
        self.apply_zoom_factor(1.15)

    def zoom_out(self):
        self.apply_zoom_factor(1.0 / 1.15)

    def reset_zoom(self):
        self.resetTransform()
        self._notify_zoom()

    def fit_and_adapt_sheet(self):
        """Ajusta el tamaño del formato al contenido y adapta el zoom de la ventana."""
        self.scene().fit_sheet_to_content()
        self.fitInView(self.scene().sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)
        self._notify_zoom()

    # ==========================================
    # HISTORIAL DESHACER / REHACER
    # ==========================================
    def push_undo(self):
        if self.is_simulating:
            return
        state = serialize_scene_to_dict(self.scene())
        if self.undo_stack and self.undo_stack[-1] == state:
            return
        self.undo_stack.append(copy.deepcopy(state))
        if len(self.undo_stack) > 50:
            self.undo_stack.pop(0)
        self.redo_stack.clear()
        self._notify_dirty()

    def undo(self):
        if self.is_simulating or not self.undo_stack:
            return
        self._cancel_group_drag()
        self._cancel_wire()
        current = serialize_scene_to_dict(self.scene())
        self.redo_stack.append(copy.deepcopy(current))
        prev_state = self.undo_stack.pop()
        restore_scene_from_dict(self.scene(), prev_state)
        self._notify_dirty()
        self._notify_selection()

    def redo(self):
        if self.is_simulating or not self.redo_stack:
            return
        self._cancel_group_drag()
        self._cancel_wire()
        current = serialize_scene_to_dict(self.scene())
        self.undo_stack.append(copy.deepcopy(current))
        next_state = self.redo_stack.pop()
        restore_scene_from_dict(self.scene(), next_state)
        self._notify_dirty()
        self._notify_selection()

    # ==========================================
    # BORRADO SEGURO, COPIAR Y PEGAR
    # ==========================================
    def delete_items(self, items):
        if self.is_simulating or not items:
            return
        targets = [it for it in items if it is not None and not getattr(it, "_is_ghost", False)]
        if not targets:
            return
        self.push_undo()
        cur_scene = self.scene()
        all_comps = [
            it for it in cur_scene.items()
            if isinstance(it, ElectricalComponent) and not getattr(it, "_is_ghost", False)
        ]
        for item in targets:
            if isinstance(item, Wire):
                for c in all_comps:
                    c.detach_wire(item)
                if item is self._last_single_wire:
                    self._last_single_wire = None
                if self._last_3ph_wires and item in self._last_3ph_wires:
                    self._last_3ph_wires = None
                    self._last_3ph_dir = None
            if item.scene() is cur_scene:
                cur_scene.removeItem(item)
        cur_scene.update()
        self._notify_selection()

    def delete_selected(self):
        if self.is_simulating:
            return
        selected = self.scene().selectedItems()
        if selected:
            self.delete_items(selected)

    def copy_selected(self):
        if self.is_simulating:
            return
        selected = self.scene().selectedItems()
        if not selected:
            return
        comps, wires, texts = [], [], []
        for item in selected:
            if isinstance(item, ElectricalComponent) and not getattr(item, "_is_ghost", False):
                c_data = {
                    "type": item.__class__.__name__,
                    "label": item.label,
                    "x": float(item.pos().x()),
                    "y": float(item.pos().y()),
                }
                if hasattr(item, "nominal_voltage"):
                    c_data["nominal_voltage"] = float(item.nominal_voltage)
                if hasattr(item, "delay_sec"):
                    c_data["delay_sec"] = float(item.delay_sec)
                if hasattr(item, "lamp_color"):
                    c_data["lamp_color"] = item.lamp_color
                if hasattr(item, "contact_mode"):
                    c_data["contact_mode"] = item.contact_mode
                comps.append(c_data)
            elif isinstance(item, Wire):
                wires.append({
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
                texts.append({
                    "text": item.toPlainText(),
                    "x": float(item.pos().x()),
                    "y": float(item.pos().y()),
                    "font_size": int(item.font_size),
                    "bold": bool(item.is_bold),
                    "color": item.color_hex,
                })
        if comps or wires or texts:
            self._clipboard = {"components": comps, "wires": wires, "texts": texts}

    def paste_clipboard(self):
        if self.is_simulating or not self._clipboard:
            return
        self.push_undo()
        for it in self.scene().selectedItems():
            it.setSelected(False)

        offset = QPointF(40, 40)
        label_map = {}

        for c in self._clipboard.get("components", []):
            cls = COMP_CLASSES.get(c["type"])
            if cls:
                orig_lbl = c["label"]
                if orig_lbl in label_map:
                    new_lbl = label_map[orig_lbl]
                else:
                    new_lbl = get_next_available_label(self.scene(), orig_lbl)
                    label_map[orig_lbl] = new_lbl
                item = cls()
                item.label = new_lbl
                new_pos = QPointF(c["x"], c["y"]) + offset
                item.setPos(new_pos)
                item._last_elastic_pos = QPointF(item.pos())
                if "nominal_voltage" in c and hasattr(item, "nominal_voltage"):
                    item.nominal_voltage = float(c["nominal_voltage"])
                if "delay_sec" in c:
                    item.delay_sec = float(c["delay_sec"])
                    item.remaining_sec = float(c["delay_sec"])
                if "lamp_color" in c:
                    item.lamp_color = c["lamp_color"]
                if "contact_mode" in c and hasattr(item, "set_contact_mode"):
                    item.set_contact_mode(c["contact_mode"])
                self.scene().addItem(item)
                item.setSelected(True)
                self.scene().ensure_margin_for_point(new_pos)

        for w_data in self._clipboard.get("wires", []):
            p1 = QPointF(w_data["x1"], w_data["y1"]) + offset
            p2 = QPointF(w_data["x2"], w_data["y2"]) + offset
            w = Wire(p1, p2, w_data.get("wire_type", "PHASE"))
            w.label = w_data.get("label", "")
            w.junction_p1 = w_data.get("j1", False)
            w.junction_p2 = w_data.get("j2", False)
            self.scene().addItem(w)
            w.setSelected(True)
            self.scene().ensure_margin_for_point(p1)
            self.scene().ensure_margin_for_point(p2)

        for t_data in self._clipboard.get("texts", []):
            pos = QPointF(t_data["x"], t_data["y"]) + offset
            txt = FreeTextItem(
                t_data.get("text", "Texto"),
                font_size=int(t_data.get("font_size", 12)),
                bold=bool(t_data.get("bold", True)),
                color_hex=str(t_data.get("color", "#1E293B")),
            )
            txt.setPos(pos)
            self.scene().addItem(txt)
            txt.setSelected(True)
            self.scene().ensure_margin_for_point(pos)

        for c in self._clipboard.get("components", []):
            c["x"] += 40
            c["y"] += 40
        for w_data in self._clipboard.get("wires", []):
            w_data["x1"] += 40
            w_data["y1"] += 40
            w_data["x2"] += 40
            w_data["y2"] += 40
        for t_data in self._clipboard.get("texts", []):
            t_data["x"] += 40
            t_data["y"] += 40

        self._notify_selection()

    # ==========================================
    # VÍNCULO ELÁSTICO DE CABLES
    # ==========================================
    def _bind_elastic_wires(self):
        wires = [it for it in self.scene().items() if isinstance(it, Wire)]
        for item in self.scene().items():
            if isinstance(item, ElectricalComponent) and not getattr(item, "_is_ghost", False):
                item._last_elastic_pos = QPointF(item.pos())
                item._attached_wires_p1 = []
                item._attached_wires_p2 = []
                term_pts = [t.scene_pos() for t in item.terminals]
                for w in wires:
                    for tp in term_pts:
                        if (w.p1 - tp).manhattanLength() < 3:
                            item._attached_wires_p1.append(w)
                        elif (w.p2 - tp).manhattanLength() < 3:
                            item._attached_wires_p2.append(w)

    # ==========================================
    # GESTIÓN DE HERRAMIENTAS Y VISTA PREVIA FANTASMA
    # ==========================================
    def set_active_tool(self, tool):
        self._cancel_group_drag()
        self._cancel_wire()
        self.active_tool = tool
        if tool is None:
            self.setCursor(Qt.CursorShape.ArrowCursor)
            self.setDragMode(QGraphicsView.DragMode.RubberBandDrag)
        elif tool == "TEXT":
            self.setCursor(Qt.CursorShape.IBeamCursor)
            self.setDragMode(QGraphicsView.DragMode.NoDrag)
        elif tool == "DELETE":
            self.setCursor(Qt.CursorShape.PointingHandCursor)
            self.setDragMode(QGraphicsView.DragMode.NoDrag)
        else:
            self.setCursor(Qt.CursorShape.CrossCursor)
            self.setDragMode(QGraphicsView.DragMode.NoDrag)
        self._clear_snap_marker()
        self._update_ghost_item()
        self.viewport().update()
        self._notify_status()

    def _clear_snap_marker(self):
        if self.snap_marker and self.snap_marker.scene():
            self.scene().removeItem(self.snap_marker)
        self.snap_marker = None

    def _update_ghost_item(self):
        if self.ghost_item and self.ghost_item.scene():
            self.scene().removeItem(self.ghost_item)
        self.ghost_item = None
        if (
            not self.is_simulating
            and isinstance(self.active_tool, type)
            and issubclass(self.active_tool, ElectricalComponent)
        ):
            self.ghost_item = self.active_tool()
            self.ghost_item._is_ghost = True
            if isinstance(self.ghost_item, AUTO_NUMBER_CLASSES):
                self.ghost_item.label = get_next_available_label(self.scene(), self.ghost_item.label)
            self.ghost_item.setOpacity(0.45)
            self.ghost_item.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
            self.ghost_item.setFlag(ElectricalComponent.GraphicsItemFlag.ItemIsSelectable, False)
            self.ghost_item.setFlag(ElectricalComponent.GraphicsItemFlag.ItemIsMovable, False)
            self.scene().addItem(self.ghost_item)
            self.ghost_item.setPos(self.guide_pos)

    def _clear_3ph_preview(self):
        for ln in self.preview_lines_3ph:
            if ln.scene():
                self.scene().removeItem(ln)
        self.preview_lines_3ph.clear()

    def _cancel_wire(self):
        self.wire_start = None
        self._last_3ph_wires = None
        self._last_3ph_dir = None
        self._last_single_wire = None
        if self.preview_line and self.preview_line.scene():
            self.scene().removeItem(self.preview_line)
        self.preview_line = None
        self._clear_3ph_preview()

    # ==========================================
    # IMÁN INTELIGENTE Y EMPALMES
    # ==========================================
    def _snap_smart(self, raw_pt: QPointF, start_pt: QPointF = None, free_angle: bool = False):
        for item in self.scene().items():
            if isinstance(item, ElectricalComponent) and not getattr(item, "_is_ghost", False):
                for t in item.terminals:
                    tp = t.scene_pos()
                    if (tp - raw_pt).manhattanLength() <= 14:
                        return tp, "TERMINAL"

        grid_pt = QPointF(round(raw_pt.x() / 10) * 10, round(raw_pt.y() / 10) * 10)
        if start_pt is not None and not free_angle:
            if abs(grid_pt.x() - start_pt.x()) >= abs(grid_pt.y() - start_pt.y()):
                ortho_pt = QPointF(grid_pt.x(), start_pt.y())
            else:
                ortho_pt = QPointF(start_pt.x(), grid_pt.y())
        else:
            ortho_pt = grid_pt

        for item in self.scene().items():
            if isinstance(item, Wire):
                x1, y1, x2, y2 = item.p1.x(), item.p1.y(), item.p2.x(), item.p2.y()
                if abs(x1 - x2) < 1 and min(y1, y2) <= ortho_pt.y() <= max(y1, y2):
                    if abs(ortho_pt.x() - x1) <= 10:
                        return QPointF(x1, ortho_pt.y()), "WIRE"
                elif abs(y1 - y2) < 1 and min(x1, x2) <= ortho_pt.x() <= max(x1, x2):
                    if abs(ortho_pt.y() - y1) <= 10:
                        return QPointF(ortho_pt.x(), y1), "WIRE"

        return ortho_pt, "GRID"

    def _split_wires_at(self, pt: QPointF) -> bool:
        created_junction = False
        wires = [it for it in self.scene().items() if isinstance(it, Wire)]
        for w in wires:
            if (w.p1 - pt).manhattanLength() < 2 or (w.p2 - pt).manhattanLength() < 2:
                continue
            x1, y1, x2, y2 = w.p1.x(), w.p1.y(), w.p2.x(), w.p2.y()
            on_vert = abs(x1 - x2) < 1 and abs(pt.x() - x1) < 2 and min(y1, y2) < pt.y() < max(y1, y2)
            on_horz = abs(y1 - y2) < 1 and abs(pt.y() - y1) < 2 and min(x1, x2) < pt.x() < max(x1, x2)
            if on_vert or on_horz:
                old_p2 = QPointF(w.p2)
                old_j2 = w.junction_p2
                w.prepareGeometryChange()
                w.p2 = QPointF(pt)
                w.junction_p2 = True
                w.update()
                w2 = Wire(QPointF(pt), old_p2, w.wire_type)
                w2.junction_p2 = old_j2
                self.scene().addItem(w2)
                created_junction = True
        return created_junction

    def _update_3ph_preview(self, p1: QPointF, p2: QPointF):
        self._clear_3ph_preview()
        dx, dy = p2.x() - p1.x(), p2.y() - p1.y()
        cur_dir = "H" if abs(dx) >= abs(dy) else "V"
        for idx, off in enumerate((-20, 0, 20)):
            if cur_dir == "H":
                a = QPointF(p1.x(), p1.y() + off)
                b = QPointF(p2.x(), p1.y() + off)
            else:
                a = QPointF(p1.x() + off, p1.y())
                b = QPointF(p1.x() + off, p2.y())
            if self._last_3ph_wires and self._last_3ph_dir and self._last_3ph_dir != cur_dir:
                prev_w = self._last_3ph_wires[idx]
                if prev_w and prev_w.scene() is self.scene():
                    a = QPointF(prev_w.p1.x(), a.y()) if self._last_3ph_dir == "V" else QPointF(a.x(), prev_w.p1.y())
            ln = QGraphicsLineItem(a.x(), a.y(), b.x(), b.y())
            ln.setPen(QPen(QColor("#8B4513"), 1.5, Qt.PenStyle.DashLine))
            self.scene().addItem(ln)
            self.preview_lines_3ph.append(ln)

    def _find_wire_near(self, pt: QPointF, max_dist: float = 10.0):
        closest = None
        min_d = float("inf")
        for item in self.scene().items():
            if isinstance(item, Wire):
                d = self.point_to_segment_distance(pt, item.p1, item.p2)
                if d < max_dist and d < min_d:
                    min_d = d
                    closest = item
        return closest

    def _find_editable_item_at(self, view_pos):
        for it in self.items(view_pos):
            if isinstance(it, (ElectricalComponent, FreeTextItem)) and not getattr(it, "_is_ghost", False):
                return it
        return None

    def _cancel_group_drag(self):
        self._drag_snapshot = None
        if self.scene():
            self.scene()._suppress_elastic = False

    def _begin_group_drag(self, raw_pt: QPointF, clicked_already_selected=None):
        sc = self.scene()
        selected = sc.selectedItems()
        sel_comps = [
            it for it in selected
            if isinstance(it, ElectricalComponent) and not getattr(it, "_is_ghost", False)
        ]
        sel_texts = [
            it for it in selected
            if isinstance(it, FreeTextItem) and not getattr(it, "_is_ghost", False)
        ]
        sel_wires = [it for it in selected if isinstance(it, Wire)]

        sel_wire_set = set(sel_wires)
        term_pts = [t.scene_pos() for c in sel_comps for t in c.terminals]

        elastic_wires = []
        if term_pts:
            for it in sc.items():
                if isinstance(it, Wire) and it not in sel_wire_set:
                    m1 = any((it.p1 - tp).manhattanLength() < 3 for tp in term_pts)
                    m2 = any((it.p2 - tp).manhattanLength() < 3 for tp in term_pts)
                    if m1 or m2:
                        elastic_wires.append((it, QPointF(it.p1), QPointF(it.p2), m1, m2))

        self._drag_snapshot = {
            "raw_start": QPointF(raw_pt),
            "last_delta": QPointF(0, 0),
            "moved": False,
            "pre_state": serialize_scene_to_dict(sc),
            "clicked_already_selected": clicked_already_selected,
            "comps": [(c, QPointF(c.pos())) for c in sel_comps],
            "texts": [(t, QPointF(t.pos())) for t in sel_texts],
            "sel_wires": [(w, QPointF(w.p1), QPointF(w.p2)) for w in sel_wires],
            "elastic_wires": elastic_wires,
        }

    def _apply_group_drag_delta(self, delta: QPointF):
        snap = self._drag_snapshot
        if not snap:
            return
        sc = self.scene()
        sc._suppress_elastic = True
        try:
            for c, orig_pos in snap["comps"]:
                if c.scene() is sc:
                    c.setPos(orig_pos + delta)
                    c._last_elastic_pos = QPointF(c.pos())
            for t, orig_pos in snap["texts"]:
                if t.scene() is sc:
                    t.setPos(orig_pos + delta)
            for w, op1, op2 in snap["sel_wires"]:
                if w.scene() is sc:
                    w.prepareGeometryChange()
                    w.p1 = op1 + delta
                    w.p2 = op2 + delta
                    w.update()
            for w, op1, op2, m1, m2 in snap["elastic_wires"]:
                if w.scene() is sc:
                    w.prepareGeometryChange()
                    w.p1 = (op1 + delta) if m1 else QPointF(op1)
                    w.p2 = (op2 + delta) if m2 else QPointF(op2)
                    w.update()
        finally:
            sc._suppress_elastic = False

    # ==========================================
    # EVENTOS DE RATÓN, RUEDA Y TECLADO
    # ==========================================
    def leaveEvent(self, event):
        self._clear_snap_marker()
        if self.ghost_item:
            self.ghost_item.setVisible(False)
        super().leaveEvent(event)

    def mouseMoveEvent(self, event):
        raw_pt = self.mapToScene(event.pos())
        if self._drag_snapshot is not None:
            raw_delta = raw_pt - self._drag_snapshot["raw_start"]
            delta = QPointF(round(raw_delta.x() / 10) * 10, round(raw_delta.y() / 10) * 10)
            if delta != self._drag_snapshot["last_delta"]:
                self._apply_group_drag_delta(delta)
                self._drag_snapshot["last_delta"] = delta
                if delta.x() != 0 or delta.y() != 0:
                    self._drag_snapshot["moved"] = True
            if hasattr(self.window(), "update_coords"):
                snapped_pt = QPointF(round(raw_pt.x() / 10) * 10, round(raw_pt.y() / 10) * 10)
                self.window().update_coords(snapped_pt.x(), snapped_pt.y())
            self.viewport().update()
            event.accept()
            return
        free_angle = bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
        snapped_pt, snap_type = self._snap_smart(raw_pt, self.wire_start, free_angle)
        self.guide_pos = snapped_pt

        if self.ghost_item:
            self.ghost_item.setVisible(not self.is_simulating)
            self.ghost_item.setPos(snapped_pt)

        self._clear_snap_marker()
        show_snap = (
            not self.is_simulating
            and self.active_tool not in (None, "DELETE", "TEXT")
            and snap_type in ("TERMINAL", "WIRE")
        )
        if show_snap:
            self.snap_marker = QGraphicsEllipseItem(snapped_pt.x() - 5, snapped_pt.y() - 5, 10, 10)
            col = QColor("#16A34A") if snap_type == "TERMINAL" else QColor("#2563EB")
            self.snap_marker.setPen(QPen(col, 2.0))
            self.snap_marker.setZValue(10)
            self.scene().addItem(self.snap_marker)

        if self.wire_start is not None:
            if self.active_tool == "WIRE_3PHASE":
                self._update_3ph_preview(self.wire_start, snapped_pt)
            elif self.preview_line:
                self.preview_line.setLine(
                    self.wire_start.x(), self.wire_start.y(),
                    snapped_pt.x(), snapped_pt.y()
                )

        if hasattr(self.window(), "update_coords"):
            self.window().update_coords(snapped_pt.x(), snapped_pt.y())

        self.viewport().update()
        super().mouseMoveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.RightButton:
            if self.wire_start is not None:
                self._cancel_wire()
                self._notify_status()
            else:
                self.set_active_tool(None)
                if hasattr(self.window(), "reset_tool_selection"):
                    self.window().reset_tool_selection()
            return

        if self.is_simulating:
            super().mousePressEvent(event)
            return

        if event.button() == Qt.MouseButton.LeftButton:
            raw_pt = self.mapToScene(event.pos())
            free_angle = bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)

            if self.active_tool is None:
                mods = event.modifiers()
                if mods & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier):
                    hit_comp = self._find_editable_item_at(event.pos())
                    if hit_comp is None:
                        hit_wire = self._find_wire_near(raw_pt, 8.0)
                        if hit_wire is not None:
                            hit_wire.setSelected(not hit_wire.isSelected())
                            self._notify_selection()
                            self.setFocus()
                            event.accept()
                            return
                    super().mousePressEvent(event)
                    return

                hit = self._find_editable_item_at(event.pos())
                if hit is None:
                    hit = self._find_wire_near(raw_pt, 8.0)

                if hit is not None:
                    already_selected = hit.isSelected()
                    clicked_multi = hit if (already_selected and len(self.scene().selectedItems()) > 1) else None
                    if not already_selected:
                        for it in self.scene().selectedItems():
                            it.setSelected(False)
                        hit.setSelected(True)
                        self._notify_selection()
                    self._begin_group_drag(raw_pt, clicked_already_selected=clicked_multi)
                    self.setFocus()
                    event.accept()
                    return

                super().mousePressEvent(event)
                return

            if self.active_tool == "DELETE":
                hit = self._find_editable_item_at(event.pos())
                if hit is not None:
                    self.delete_items([hit])
                else:
                    w = self._find_wire_near(raw_pt, 10.0)
                    if w is not None:
                        self.delete_items([w])
                return

            if self.active_tool == "TEXT":
                pt = QPointF(round(raw_pt.x() / 10) * 10, round(raw_pt.y() / 10) * 10)
                text, ok = QInputDialog.getMultiLineText(
                    self, "Insertar Texto", "Escribe el texto (ej. FUERZA, MANDO, nota):"
                )
                if ok and text.strip():
                    self.push_undo()
                    item = FreeTextItem(text.strip(), font_size=12, bold=True, color_hex="#1E293B")
                    item.setPos(pt)
                    self.scene().addItem(item)
                    for it in self.scene().selectedItems():
                        it.setSelected(False)
                    item.setSelected(True)
                    self.scene().ensure_margin_for_point(pt)
                    self._notify_selection()
                return

            if isinstance(self.active_tool, type) and issubclass(self.active_tool, ElectricalComponent):
                self.push_undo()
                pt = QPointF(round(raw_pt.x() / 10) * 10, round(raw_pt.y() / 10) * 10)
                comp = self.active_tool()
                if isinstance(comp, AUTO_NUMBER_CLASSES):
                    comp.label = get_next_available_label(self.scene(), comp.label)
                comp.setPos(pt)
                comp._last_elastic_pos = QPointF(comp.pos())
                self.scene().addItem(comp)
                self.scene().ensure_margin_for_point(pt)
                self._update_ghost_item()
                return

            if self.active_tool in ("WIRE_PHASE", "WIRE_NEUTRAL", "WIRE_PE"):
                w_map = {"WIRE_PHASE": "PHASE", "WIRE_NEUTRAL": "NEUTRAL", "WIRE_PE": "PE"}
                w_type = w_map[self.active_tool]
                pt, snap_type = self._snap_smart(raw_pt, self.wire_start, free_angle)
                if self.wire_start is None:
                    self.wire_start = pt
                    self.preview_line = QGraphicsLineItem(pt.x(), pt.y(), pt.x(), pt.y())
                    self.preview_line.setPen(QPen(Wire.COLOR_MAP[w_type], 1.8, Qt.PenStyle.DashLine))
                    self.scene().addItem(self.preview_line)
                else:
                    if (pt - self.wire_start).manhattanLength() >= 5:
                        self.push_undo()
                        self.scene().ensure_margin_for_point(pt)
                        last_w = self._last_single_wire
                        if (
                            last_w
                            and last_w.scene() is self.scene()
                            and last_w.wire_type == w_type
                            and (last_w.p2 - self.wire_start).manhattanLength() < 1.5
                        ):
                            same_h = abs(last_w.p1.y() - last_w.p2.y()) < 1 and abs(pt.y() - self.wire_start.y()) < 1
                            same_v = abs(last_w.p1.x() - last_w.p2.x()) < 1 and abs(pt.x() - self.wire_start.x()) < 1
                            if same_h or same_v:
                                last_w.prepareGeometryChange()
                                last_w.p2 = pt
                                last_w.junction_p2 = self._split_wires_at(pt)
                                last_w.update()
                                if snap_type in ("TERMINAL", "WIRE"):
                                    self._cancel_wire()
                                else:
                                    self.wire_start = pt
                                    if self.preview_line:
                                        self.preview_line.setLine(pt.x(), pt.y(), pt.x(), pt.y())
                                return
                        j1 = self._split_wires_at(self.wire_start)
                        j2 = self._split_wires_at(pt)
                        w = Wire(self.wire_start, pt, w_type)
                        w.junction_p1 = j1
                        w.junction_p2 = j2
                        self.scene().addItem(w)
                        self._last_single_wire = w
                        if snap_type in ("TERMINAL", "WIRE"):
                            self._cancel_wire()
                        else:
                            self.wire_start = pt
                            if self.preview_line:
                                self.preview_line.setLine(pt.x(), pt.y(), pt.x(), pt.y())
                return

            if self.active_tool == "WIRE_3PHASE":
                pt, snap_type = self._snap_smart(raw_pt, self.wire_start, False)
                if self.wire_start is None:
                    self.wire_start = pt
                    self._last_3ph_wires = None
                    self._last_3ph_dir = None
                else:
                    dx, dy = pt.x() - self.wire_start.x(), pt.y() - self.wire_start.y()
                    if abs(dx) + abs(dy) >= 5:
                        self.push_undo()
                        self.scene().ensure_margin_for_point(pt)
                        cur_dir = "H" if abs(dx) >= abs(dy) else "V"
                        new_wires = []
                        for idx, off in enumerate((-20, 0, 20)):
                            if cur_dir == "H":
                                a = QPointF(self.wire_start.x(), self.wire_start.y() + off)
                                b = QPointF(pt.x(), self.wire_start.y() + off)
                            else:
                                a = QPointF(self.wire_start.x() + off, self.wire_start.y())
                                b = QPointF(self.wire_start.x() + off, pt.y())
                            if self._last_3ph_wires and self._last_3ph_dir and self._last_3ph_dir != cur_dir:
                                prev_w = self._last_3ph_wires[idx]
                                if prev_w and prev_w.scene() is self.scene():
                                    corner = QPointF(prev_w.p1.x(), a.y()) if self._last_3ph_dir == "V" else QPointF(a.x(), prev_w.p1.y())
                                    prev_w.prepareGeometryChange()
                                    prev_w.p2 = corner
                                    prev_w.update()
                                    a = corner
                            j1 = self._split_wires_at(a)
                            j2 = self._split_wires_at(b)
                            w = Wire(a, b, "PHASE")
                            w.junction_p1 = j1
                            w.junction_p2 = j2
                            self.scene().addItem(w)
                            new_wires.append(w)
                        if snap_type in ("TERMINAL", "WIRE"):
                            self._cancel_wire()
                        else:
                            self.wire_start = (
                                QPointF(pt.x(), self.wire_start.y())
                                if cur_dir == "H"
                                else QPointF(self.wire_start.x(), pt.y())
                            )
                            self._last_3ph_wires = new_wires
                            self._last_3ph_dir = cur_dir
                return

        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if self._drag_snapshot is not None and event.button() == Qt.MouseButton.LeftButton:
            snap = self._drag_snapshot
            self._drag_snapshot = None
            sc = self.scene()
            sc._suppress_elastic = False

            if snap["moved"]:
                for c, _orig in snap["comps"]:
                    if c.scene() is sc:
                        sc.ensure_margin_for_point(c.pos())
                for t, _orig in snap["texts"]:
                    if t.scene() is sc:
                        sc.ensure_margin_for_point(t.pos())
                for w, _op1, _op2 in snap["sel_wires"]:
                    if w.scene() is sc:
                        sc.ensure_margin_for_point(w.p1)
                        sc.ensure_margin_for_point(w.p2)
                for w, _op1, _op2, m1, m2 in snap["elastic_wires"]:
                    if w.scene() is sc:
                        if m1:
                            sc.ensure_margin_for_point(w.p1)
                        if m2:
                            sc.ensure_margin_for_point(w.p2)
                cur_state = serialize_scene_to_dict(sc)
                if cur_state != snap["pre_state"]:
                    self.undo_stack.append(snap["pre_state"])
                    if len(self.undo_stack) > 50:
                        self.undo_stack.pop(0)
                    self.redo_stack.clear()
                    self._notify_dirty()
            elif snap["clicked_already_selected"] is not None:
                target = snap["clicked_already_selected"]
                if target.scene() is sc:
                    for it in sc.selectedItems():
                        if it is not target:
                            it.setSelected(False)
                    target.setSelected(True)

            self._notify_selection()
            self.viewport().update()
            event.accept()
            return

        super().mouseReleaseEvent(event)
        if hasattr(self, "_pre_drag_state"):
            pre_state = self._pre_drag_state
            delattr(self, "_pre_drag_state")
            if not self.is_simulating and self.active_tool is None:
                for it in self.scene().selectedItems():
                    if isinstance(it, (ElectricalComponent, FreeTextItem)):
                        self.scene().ensure_margin_for_point(it.pos())
                cur_state = serialize_scene_to_dict(self.scene())
                if cur_state != pre_state:
                    self.undo_stack.append(pre_state)
                    if len(self.undo_stack) > 50:
                        self.undo_stack.pop(0)
                    self.redo_stack.clear()
                    self._notify_dirty()
                self._notify_selection()

    def mouseDoubleClickEvent(self, event):
        if self.is_simulating:
            return
        pt = self.mapToScene(event.pos())
        if self.scene().title_block_rect().contains(pt):
            sc = self.scene()
            p, ok1 = QInputDialog.getText(self, "Cajetín Proyecto", "Título del proyecto:", text=sc.meta_project)
            a, ok2 = QInputDialog.getText(self, "Cajetín Autor", "Autor / Alumno:", text=sc.meta_author)
            new_p = p.strip().upper() if (ok1 and p.strip()) else sc.meta_project
            new_a = a.strip().upper() if (ok2 and a.strip()) else sc.meta_author
            if new_p != sc.meta_project or new_a != sc.meta_author:
                self.push_undo()
                sc.meta_project = new_p
                sc.meta_author = new_a
                sc.update()
            return

        if self._find_editable_item_at(event.pos()) is not None:
            super().mouseDoubleClickEvent(event)
            return

        closest_cable = self._find_wire_near(pt, 10.0)
        if closest_cable is not None:
            current_lbl = getattr(closest_cable, "label", "")
            text, ok = QInputDialog.getText(
                self,
                "Numeración de Cable",
                "Introduce la identificación del cable (ej. 1, L1, N):",
                text=current_lbl
            )
            if ok:
                new_lbl = text.strip()
                if new_lbl != current_lbl:
                    self.push_undo()
                    closest_cable.label = new_lbl
                    closest_cable.update()
                    # La etiqueta vecina puede cambiar de lado al aparecer
                    # esta numeración: refrescar todas las etiquetas visibles.
                    self.scene().update()
                    self._notify_selection()
            return

        super().mouseDoubleClickEvent(event)

    def point_to_segment_distance(self, p, p1, p2):
        l2 = (p2.x() - p1.x()) ** 2 + (p2.y() - p1.y()) ** 2
        if l2 == 0:
            return math.hypot(p.x() - p1.x(), p.y() - p1.y())
        t = max(0.0, min(1.0, ((p.x() - p1.x()) * (p2.x() - p1.x()) + (p.y() - p1.y()) * (p2.y() - p1.y())) / l2))
        proj_x = p1.x() + t * (p2.x() - p1.x())
        proj_y = p1.y() + t * (p2.y() - p1.y())
        return math.hypot(p.x() - proj_x, p.y() - proj_y)

    def drawForeground(self, painter: QPainter, rect: QRectF):
        super().drawForeground(painter, rect)
        if (
            self.show_guides
            and not self.is_simulating
            and self.active_tool is not None
            and self.active_tool != "DELETE"
        ):
            pen = QPen(QColor(37, 99, 235, 120), 1.0, Qt.PenStyle.DashLine)
            painter.setPen(pen)
            gx, gy = self.guide_pos.x(), self.guide_pos.y()
            painter.drawLine(int(rect.left()), int(gy), int(rect.right()), int(gy))
            painter.drawLine(int(gx), int(rect.top()), int(gx), int(rect.bottom()))

    def wheelEvent(self, event):
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            factor = 1.15 if event.angleDelta().y() > 0 else (1.0 / 1.15)
            self.apply_zoom_factor(factor)
        else:
            super().wheelEvent(event)

    def keyPressEvent(self, event):
        if event.matches(QKeySequence.StandardKey.Undo):
            self.undo()
            return
        if event.matches(QKeySequence.StandardKey.Redo):
            self.redo()
            return
        if event.matches(QKeySequence.StandardKey.Copy):
            self.copy_selected()
            return
        if event.matches(QKeySequence.StandardKey.Paste):
            self.paste_clipboard()
            return
        if event.key() == Qt.Key.Key_Escape:
            if self._drag_snapshot is not None:
                self._apply_group_drag_delta(QPointF(0, 0))
                self._cancel_group_drag()
                self.viewport().update()
                return
            if self.wire_start is not None:
                self._cancel_wire()
                self._notify_status()
            else:
                self.set_active_tool(None)
                if hasattr(self.window(), "reset_tool_selection"):
                    self.window().reset_tool_selection()
            return
        if event.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace) and not self.is_simulating:
            self.delete_selected()
            return
        super().keyPressEvent(event)
