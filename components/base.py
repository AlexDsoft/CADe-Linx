from PyQt6.QtWidgets import (
    QGraphicsItem, QGraphicsObject, QGraphicsTextItem,
    QStyle, QInputDialog
)
from PyQt6.QtCore import Qt, QRectF, QPointF
from PyQt6.QtGui import (
    QPen, QColor, QBrush, QPainter, QFont, QFontMetricsF,
    QPainterPath, QPainterPathStroker,
)
import math


def _px_font(pt: int, bold: bool = False) -> QFont:
    f = QFont("SansSerif")
    f.setPixelSize(max(1, round(pt * 96 / 72)))
    if bold:
        f.setWeight(QFont.Weight.Bold)
    return f


class Terminal:
    def __init__(self, parent_comp, name: str, rel_x: float, rel_y: float):
        self.parent = parent_comp
        self.name = name
        self.rel_pos = QPointF(rel_x, rel_y)
        self.potential = None  # "L1", "L2", "L3", "N", "PE", None

    def scene_pos(self) -> QPointF:
        return self.parent.mapToScene(self.rel_pos)


class Wire(QGraphicsItem):
    COLOR_MAP = {
        "PHASE": QColor("#8B4513"),    # Marrón fase IEC
        "NEUTRAL": QColor("#0055CC"),  # Azul neutro IEC
        "PE": QColor("#228B22"),       # Verde/Amarillo protección
    }

    def __init__(self, p1: QPointF, p2: QPointF, wire_type: str = "PHASE"):
        super().__init__()
        self.p1 = QPointF(p1)
        self.p2 = QPointF(p2)
        self.wire_type = wire_type
        self.label = ""
        self.energized = False
        self.potential = None
        self.diagnostic_level = None
        self.junction_p1 = False
        self.junction_p2 = False
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable, True)
        self.setZValue(1)

    def boundingRect(self) -> QRectF:
        # Margen suficiente para los números situados a ambos lados.
        # La selección sigue el trazo real en shape(), no este rectángulo.
        x1, y1 = min(self.p1.x(), self.p2.x()), min(self.p1.y(), self.p2.y())
        x2, y2 = max(self.p1.x(), self.p2.x()), max(self.p1.y(), self.p2.y())
        return QRectF(x1 - 125, y1 - 65, (x2 - x1) + 250, (y2 - y1) + 130)

    def shape(self) -> QPainterPath:
        # Un boundingRect amplio no debe dificultar la selección de
        # otros conductores y componentes próximos.
        path = QPainterPath()
        path.moveTo(self.p1)
        path.lineTo(self.p2)
        stroke = QPainterPathStroker()
        stroke.setWidth(9.0)
        area = stroke.createStroke(path)
        # Permitir seleccionar el cable pulsando también sobre su
        # número, sin convertir todo el boundingRect en zona activa.
        if self.scene() is not None and getattr(self, "label", "").strip():
            label_rect = wire_label_layout(self.scene()).get(self)
            if label_rect is not None:
                area.addRect(label_rect.adjusted(-2, -2, 2, 2))
        return area

    def paint(self, painter: QPainter, option, widget=None):
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        sim_active = bool(self.scene() and any(getattr(v, "is_simulating", False) for v in self.scene().views()))
        if self.diagnostic_level == "error":
            pen = QPen(QColor("#DC2626"), 5.0, Qt.PenStyle.DashLine)
        elif self.diagnostic_level == "warning":
            pen = QPen(QColor("#D97706"), 4.0, Qt.PenStyle.DashLine)
        elif self.isSelected() and not sim_active:
            pen = QPen(QColor("#2563EB"), 3.0, Qt.PenStyle.DashLine)
        elif self.energized:
            if self.potential == "N":
                pen = QPen(QColor("#0088FF"), 3.2)
            else:
                pen = QPen(QColor("#FF1111"), 3.2)
        else:
            base_col = self.COLOR_MAP.get(self.wire_type, QColor("#222222"))
            style = Qt.PenStyle.DashDotLine if self.wire_type == "PE" else Qt.PenStyle.SolidLine
            pen = QPen(base_col, 2.0, style)

        painter.setPen(pen)
        painter.drawLine(self.p1, self.p2)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(pen.color()))
        if self.junction_p1:
            painter.drawEllipse(self.p1, 3.5, 3.5)
        if self.junction_p2:
            painter.drawEllipse(self.p2, 3.5, 3.5)

        lbl = getattr(self, "label", "").strip()
        if lbl:
            # La distribución se calcula para todas las etiquetas de la
            # escena conjuntamente, evitando superposiciones entre ellas.
            rectangles = wire_label_layout(self.scene())
            rect = rectangles.get(self)
            if rect is not None:
                font = _px_font(8, True)
                painter.setFont(font)
                painter.setPen(QPen(QColor("#111111"), 1.2))
                ascent = QFontMetricsF(font).ascent()
                painter.drawText(QPointF(rect.left(), rect.top() + ascent), lbl)




def _label_line_intersects_rect(a: QPointF, b: QPointF, rect: QRectF) -> bool:
    """Intersección exacta segmento-rectángulo, sin interpretar nudos."""
    x0, y0 = a.x(), a.y()
    dx, dy = b.x() - x0, b.y() - y0
    low, high = 0.0, 1.0
    for slope, distance in (
        (-dx, x0 - rect.left()),
        (dx, rect.right() - x0),
        (-dy, y0 - rect.top()),
        (dy, rect.bottom() - y0),
    ):
        if abs(slope) < 1e-10:
            if distance < 0:
                return False
            continue
        quotient = distance / slope
        if slope < 0:
            low = max(low, quotient)
        else:
            high = min(high, quotient)
        if low > high:
            return False
    return True


def _wire_label_signature(items) -> tuple:
    """Invalidación al mover cables, símbolos, anotaciones o etiquetas."""
    signature = []
    for item in items:
        if isinstance(item, Wire):
            signature.append((
                "W", id(item),
                item.p1.x(), item.p1.y(), item.p2.x(), item.p2.y(),
                getattr(item, "label", ""),
            ))
        elif isinstance(item, ElectricalComponent) and not getattr(item, "_is_ghost", False):
            signature.append(("C", id(item), item.pos().x(), item.pos().y()))
        elif isinstance(item, FreeTextItem) and not getattr(item, "_is_ghost", False):
            signature.append((
                "T", id(item), item.pos().x(), item.pos().y(),
                item.toPlainText(), item.font_size, item.is_bold,
            ))
    return tuple(signature)


def _wire_label_candidates(wire: Wire, width: float, height: float):
    """Prioridad: centro; lado contrario; desplazamiento mínimo.

    Vertical -> izquierda/derecha; horizontal -> encima/debajo.
    El caso diagonal se desplaza perpendicularmente al trazo.
    """
    dx = wire.p2.x() - wire.p1.x()
    dy = wire.p2.y() - wire.p1.y()
    length = math.hypot(dx, dy)
    gap = 9.0
    fractions = (0.5, 0.4, 0.6, 0.3, 0.7, 0.2, 0.8)

    for fraction in fractions:
        center_x = wire.p1.x() + fraction * dx
        center_y = wire.p1.y() + fraction * dy
        for side in (-1, 1):
            if abs(dx) < 1e-6 or abs(dy) < 1e-6:
                if abs(dy) > abs(dx):  # vertical
                    left = center_x - gap - width if side == -1 else center_x + gap
                    top = center_y - height / 2
                else:  # horizontal o tramo puntual
                    left = center_x - width / 2
                    top = center_y - gap - height if side == -1 else center_y + gap
            else:
                normal_x = -dy / length
                normal_y = dx / length
                # Offset suficiente para que un texto horizontal no
                # atraviese una línea oblicua.
                clearance = math.hypot(width, height) / 2 + gap
                left = center_x + normal_x * side * clearance - width / 2
                top = center_y + normal_y * side * clearance - height / 2
            yield QRectF(left, top, width, height), fraction, side


def wire_label_layout(scene) -> dict[Wire, QRectF]:
    """Situar automáticamente las etiquetas sin modificar el esquema.

    Se calcula una solución común para impedir que los números se
    tapen entre sí. El resultado solo afecta a la representación
    visual: las coordenadas del cable y los datos .cade no cambian.
    """
    if scene is None:
        return {}

    items = scene.items()
    signature = _wire_label_signature(items)
    if getattr(scene, "_wire_label_signature_cache", None) == signature:
        return scene._wire_label_layout_cache

    wires = [item for item in items if isinstance(item, Wire)]
    labeled = [wire for wire in wires if getattr(wire, "label", "").strip()]
    if not labeled:
        scene._wire_label_signature_cache = signature
        scene._wire_label_layout_cache = {}
        return {}

    obstacles = [
        item.sceneBoundingRect().adjusted(-2, -2, 2, 2)
        for item in items
        if (
            (isinstance(item, ElectricalComponent) or isinstance(item, FreeTextItem))
            and not getattr(item, "_is_ghost", False)
            and not getattr(item, "_is_thumbnail", False)
        )
    ]
    font_metrics = QFontMetricsF(_px_font(8, True))
    height = font_metrics.height()
    # Los tramos más largos tienen prioridad, luego el orden espacial;
    # de esta manera el resultado no depende del orden de pintado.
    labeled.sort(key=lambda wire: (
        -math.hypot(wire.p2.x() - wire.p1.x(), wire.p2.y() - wire.p1.y()),
        min(wire.p1.x(), wire.p2.x()),
        min(wire.p1.y(), wire.p2.y()),
        max(wire.p1.x(), wire.p2.x()),
        max(wire.p1.y(), wire.p2.y()),
        wire.label,
        id(wire),
    ))
    chosen = {}
    placed = []

    for wire in labeled:
        label = wire.label.strip()
        width = max(1.0, font_metrics.horizontalAdvance(label))
        best_rect = None
        best_score = float("inf")

        for rect, fraction, side in _wire_label_candidates(wire, width, height):
            close = rect.adjusted(-2, -2, 2, 2)
            # Ponderación: evitar textos repetidos y componentes es
            # prioritario; el centro gana siempre que esté despejado.
            overlaps_labels = sum(close.intersects(other) for other in placed)
            overlaps_components = sum(close.intersects(other) for other in obstacles)
            overlaps_wires = sum(
                _label_line_intersects_rect(
                    candidate.p1, candidate.p2, close
                )
                for candidate in wires
            )
            score = (
                2000 * overlaps_labels
                + 1000 * overlaps_components
                + 180 * overlaps_wires
                + 75 * abs(fraction - 0.5)
            )
            if score < best_score:
                best_rect = rect
                best_score = score
            if score == 0:
                break

        chosen[wire] = best_rect
        placed.append(best_rect.adjusted(-2, -2, 2, 2))

    scene._wire_label_signature_cache = signature
    scene._wire_label_layout_cache = chosen
    return chosen


class ElectricalComponent(QGraphicsObject):
    def __init__(self, label: str = "X1"):
        super().__init__()
        self.label = label
        self.terminals = []
        self.is_simulating = False
        self.energized = False
        self.active_state = False
        self.diagnostic_level = None
        self._is_ghost = False
        self._is_thumbnail = False
        self._last_elastic_pos = QPointF(0, 0)
        self._attached_wires_p1 = []
        self._attached_wires_p2 = []

        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable, True)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsMovable, True)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges, True)
        self.setZValue(2)

    def add_terminal(self, name: str, x: float, y: float) -> Terminal:
        t = Terminal(self, name, x, y)
        self.terminals.append(t)
        return t

    def detach_wire(self, wire):
        if wire in self._attached_wires_p1:
            self._attached_wires_p1.remove(wire)
        if wire in self._attached_wires_p2:
            self._attached_wires_p2.remove(wire)

    def boundingRect(self) -> QRectF:
        return QRectF(-60, -50, 120, 100)

    def itemChange(self, change, value):
        if change == QGraphicsItem.GraphicsItemChange.ItemSceneHasChanged and self.scene():
            # Un símbolo puede haber recibido setPos() ANTES de addItem().
            # Su posición anterior válida será la que tiene en la escena.
            self._last_elastic_pos = QPointF(self.pos())
        if change == QGraphicsItem.GraphicsItemChange.ItemPositionChange and self.scene():
            # Capturar la posición real antes del movimiento. El valor
            # _last_elastic_pos puede estar desactualizado tras cargar un .cade.
            self._pending_old_pos = QPointF(self.pos())
            new_pos = value
            return QPointF(round(new_pos.x() / 10) * 10, round(new_pos.y() / 10) * 10)
        if change == QGraphicsItem.GraphicsItemChange.ItemPositionHasChanged and self.scene():
            old_pos = getattr(self, "_pending_old_pos", None)
            if old_pos is None:
                old_pos = getattr(self, "_last_elastic_pos", None)
            if hasattr(self, "_pending_old_pos"):
                del self._pending_old_pos
            new_pos = QPointF(value)
            if (
                old_pos is not None
                and old_pos != new_pos
                and not getattr(self, "_is_ghost", False)
                and not getattr(self.scene(), "_suppress_elastic", False)
            ):
                delta = new_pos - old_pos
                scene = self.scene()
                # No confiar en _attached_wires_*: su registro puede estar
                # vacío tras abrir un archivo o después de una edición.
                # Detectamos los bornes REALES a los que acababan los
                # cables antes del movimiento del componente.
                previous_terminals = [
                    terminal.scene_pos() - delta
                    for terminal in self.terminals
                ]
                attached_p1 = []
                attached_p2 = []
                for wire in scene.items():
                    if not isinstance(wire, Wire):
                        continue
                    move_p1 = any(
                        (wire.p1 - pos).manhattanLength() < 3
                        for pos in previous_terminals
                    )
                    move_p2 = any(
                        (wire.p2 - pos).manhattanLength() < 3
                        for pos in previous_terminals
                    )
                    if not (move_p1 or move_p2):
                        continue
                    wire.prepareGeometryChange()
                    if move_p1:
                        wire.p1 = QPointF(wire.p1 + delta)
                        attached_p1.append(wire)
                    if move_p2:
                        wire.p2 = QPointF(wire.p2 + delta)
                        attached_p2.append(wire)
                    wire.update()
                self._attached_wires_p1 = attached_p1
                self._attached_wires_p2 = attached_p2
            self._last_elastic_pos = QPointF(new_pos)
        return super().itemChange(change, value)

    def draw_terminals_and_label(self, painter: QPainter, label_offset=QPointF(-42, 5)):
        if getattr(self, "_is_thumbnail", False):
            return

        painter.setFont(_px_font(7, False))
        for t in self.terminals:
            painter.setPen(QPen(QColor("#CC0000"), 1.2))
            painter.setBrush(QBrush(QColor("#FF3333")))
            painter.drawEllipse(t.rel_pos, 2.5, 2.5)
            painter.setPen(QPen(QColor("#555555"), 1.0))
            painter.drawText(QPointF(t.rel_pos.x() + 4, t.rel_pos.y() - 3), t.name)

        painter.setFont(_px_font(9, True))
        painter.setPen(QPen(QColor("#0F172A"), 1.2))
        painter.drawText(label_offset, self.label)

        if self.diagnostic_level in ("error", "warning"):
            color = QColor("#DC2626" if self.diagnostic_level == "error" else "#D97706")
            painter.setPen(QPen(color, 2.2, Qt.PenStyle.DashLine))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(self.boundingRect().adjusted(8, 8, -8, -8), 5, 5)
        elif self.isSelected() and not self.is_simulating:
            painter.setPen(QPen(QColor("#2563EB"), 1.4, Qt.PenStyle.DashLine))
            painter.setBrush(QBrush(QColor(37, 99, 235, 16)))
            painter.drawRoundedRect(self.boundingRect().adjusted(4, 4, -4, -4), 4, 4)

    def internal_connections(self):
        return []


class FreeTextItem(QGraphicsTextItem):
    """Anotación de texto libre para títulos de esquema (FUERZA, MANDO, notas)."""

    def __init__(self, text: str = "Texto", font_size: int = 12, bold: bool = True, color_hex: str = "#1E293B"):
        super().__init__(text)
        self.font_size = int(font_size)
        self.is_bold = bool(bold)
        self.color_hex = str(color_hex)
        self.is_simulating = False
        self._is_ghost = False

        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable, True)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsMovable, True)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges, True)
        self.setZValue(3)
        self.apply_style()

    def apply_style(self):
        self.setFont(_px_font(self.font_size, self.is_bold))
        self.setDefaultTextColor(QColor(self.color_hex))

    def itemChange(self, change, value):
        if change == QGraphicsItem.GraphicsItemChange.ItemPositionChange and self.scene():
            return QPointF(round(value.x() / 10) * 10, round(value.y() / 10) * 10)
        return super().itemChange(change, value)

    def paint(self, painter: QPainter, option, widget=None):
        old_state = option.state
        option.state &= ~(QStyle.StateFlag.State_Selected | QStyle.StateFlag.State_HasFocus)
        super().paint(painter, option, widget)
        option.state = old_state
        if self.isSelected() and not self.is_simulating:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(QPen(QColor("#2563EB"), 1.3, Qt.PenStyle.DashLine))
            painter.setBrush(QBrush(QColor(37, 99, 235, 16)))
            painter.drawRoundedRect(self.boundingRect().adjusted(-2, -1, 2, 1), 3, 3)

    def mouseDoubleClickEvent(self, event):
        if self.is_simulating:
            return
        view = self.scene().views()[0] if (self.scene() and self.scene().views()) else None
        text, ok = QInputDialog.getMultiLineText(
            view, "Editar Texto", "Contenido de la etiqueta:", self.toPlainText()
        )
        if ok and text.strip():
            if view and hasattr(view, "push_undo"):
                view.push_undo()
            self.setPlainText(text.strip())
            if view:
                win = view.window()
                if hasattr(win, "mark_dirty"):
                    win.mark_dirty()
                if hasattr(win, "refresh_properties_panel"):
                    win.refresh_properties_panel()
