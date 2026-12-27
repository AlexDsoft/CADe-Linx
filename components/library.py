import re
import math
from PyQt6.QtCore import Qt, QRectF, QPointF
from PyQt6.QtGui import QPen, QColor, QBrush, QPainter, QFont, QPolygonF
from PyQt6.QtWidgets import QInputDialog, QMessageBox
from components.base import ElectricalComponent


def _px_font(pt: int, bold: bool = False) -> QFont:
    f = QFont("SansSerif")
    f.setPixelSize(max(1, round(pt * 96 / 72)))
    if bold:
        f.setWeight(QFont.Weight.Bold)
    return f


def _sync_same_label_items(comp: ElectricalComponent):
    if not comp.scene():
        return
    target = comp.label.strip().upper()
    for it in comp.scene().items():
        if (
            isinstance(it, ElectricalComponent)
            and it is not comp
            and not getattr(it, "_is_ghost", False)
            and it.label.strip().upper() == target
        ):
            it.active_state = comp.active_state
            it.update()


# ==========================================
# 1. ALIMENTACIÓN (UNE-EN 60617-02)
# ==========================================
class PowerSupply1P(ElectricalComponent):
    def __init__(self, label: str = "L-N"):
        super().__init__(label)
        self.t_l = self.add_terminal("L", -10, 20)
        self.t_n = self.add_terminal("N", 10, 20)

    def paint(self, painter: QPainter, option, widget=None):
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor("#8B4513"), 2.0))
        painter.drawLine(-10, -15, -10, 20)
        painter.drawEllipse(QPointF(-10, -18), 3, 3)
        painter.setPen(QPen(QColor("#0055CC"), 2.0))
        painter.drawLine(10, -15, 10, 20)
        painter.drawEllipse(QPointF(10, -18), 3, 3)
        painter.setFont(_px_font(8, True))
        painter.setPen(QPen(QColor("#111111"), 1.2))
        painter.drawText(QPointF(-14, -25), "L")
        painter.drawText(QPointF(6, -25), "N")
        self.draw_terminals_and_label(painter, QPointF(-42, 0))


class PowerSupply3P(ElectricalComponent):
    def __init__(self, label: str = "L1-L3"):
        super().__init__(label)
        self.t_l1 = self.add_terminal("L1", -20, 20)
        self.t_l2 = self.add_terminal("L2", 0, 20)
        self.t_l3 = self.add_terminal("L3", 20, 20)

    def paint(self, painter: QPainter, option, widget=None):
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        for x, name in [(-20, "L1"), (0, "L2"), (20, "L3")]:
            painter.setPen(QPen(QColor("#8B4513"), 2.0))
            painter.drawLine(x, -15, x, 20)
            painter.drawEllipse(QPointF(x, -18), 3, 3)
            painter.setFont(_px_font(8, True))
            painter.setPen(QPen(QColor("#111111"), 1.2))
            painter.drawText(QPointF(x - 7, -25), name)
        self.draw_terminals_and_label(painter, QPointF(-58, 0))


class PowerSupply3PN(ElectricalComponent):
    def __init__(self, label: str = "3P+N+PE"):
        super().__init__(label)
        self.t_l1 = self.add_terminal("L1", -30, 20)
        self.t_l2 = self.add_terminal("L2", -10, 20)
        self.t_l3 = self.add_terminal("L3", 10, 20)
        self.t_n = self.add_terminal("N", 30, 20)
        self.t_pe = self.add_terminal("PE", 50, 20)

    def boundingRect(self) -> QRectF:
        return QRectF(-75, -50, 145, 100)

    def paint(self, painter: QPainter, option, widget=None):
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        for x, name, col in [
            (-30, "L1", "#8B4513"), (-10, "L2", "#8B4513"), (10, "L3", "#8B4513"),
            (30, "N", "#0055CC"), (50, "PE", "#228B22")
        ]:
            painter.setPen(QPen(QColor(col), 2.0))
            painter.drawLine(x, -15, x, 20)
            painter.drawEllipse(QPointF(x, -18), 3, 3)
            painter.setFont(_px_font(7, True))
            painter.setPen(QPen(QColor("#111111"), 1.2))
            painter.drawText(QPointF(x - 7, -25), name)
        self.draw_terminals_and_label(painter, QPointF(-70, 0))


class GroundPE(ElectricalComponent):
    def __init__(self, label: str = "PE"):
        super().__init__(label)
        self.t_pe = self.add_terminal("PE", 0, -20)

    def paint(self, painter: QPainter, option, widget=None):
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor("#228B22"), 2.0))
        painter.drawLine(0, -20, 0, 0)
        painter.drawLine(-14, 0, 14, 0)
        painter.drawLine(-9, 5, 9, 5)
        painter.drawLine(-4, 10, 4, 10)
        self.draw_terminals_and_label(painter, QPointF(-35, 5))


# ==========================================
# 2. FUSIBLES Y DISYUNTORES MAGNETOTÉRMICOS (UNE-EN 60617-07)
# ==========================================
class Fuse1P(ElectricalComponent):
    def __init__(self, label: str = "F1"):
        super().__init__(label)
        self.add_terminal("1", 0, -30)
        self.add_terminal("2", 0, 30)
        self.active_state = True

    def paint(self, painter: QPainter, option, widget=None):
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor("#111111"), 2.0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(-6, -15, 12, 30)
        painter.drawLine(0, -30, 0, 30)
        self.draw_terminals_and_label(painter, QPointF(-35, 5))

    def internal_connections(self):
        return [(self.terminals[0], self.terminals[1])] if self.active_state else []


class Breaker1P(ElectricalComponent):
    def __init__(self, label: str = "Q1"):
        super().__init__(label)
        self.add_terminal("1", 0, -30)
        self.add_terminal("2", 0, 30)

    def mousePressEvent(self, event):
        if self.is_simulating and event.button() == Qt.MouseButton.LeftButton:
            self.active_state = not self.active_state
            self.update()
            return
        super().mousePressEvent(event)

    def paint(self, painter: QPainter, option, widget=None):
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        col = QColor("#CC0000") if self.active_state else QColor("#111111")
        painter.setPen(QPen(col, 2.0))
        painter.drawLine(0, -30, 0, -12)
        painter.drawLine(0, 12, 0, 30)
        painter.drawLine(-3, -15, 3, -9)
        painter.drawLine(-3, -9, 3, -15)
        if self.active_state:
            painter.drawLine(0, 12, 0, -12)
        else:
            painter.drawLine(0, 12, -10, -10)
        painter.setPen(QPen(QColor("#333333"), 1.2, Qt.PenStyle.DashLine))
        painter.drawLine(-12, 0, -5, 0)
        painter.setPen(QPen(QColor("#111111"), 1.4))
        painter.setBrush(QBrush(QColor("#FFFFFF")))
        painter.drawRect(-26, -12, 14, 24)
        painter.drawLine(-26, 0, -12, 0)
        painter.drawLine(-22, -6, -19, -6)
        painter.drawLine(-19, -6, -19, -9)
        painter.drawLine(-19, -9, -16, -9)
        painter.setFont(_px_font(6, True))
        painter.drawText(QPointF(-24, 9), "I>")
        self.draw_terminals_and_label(painter, QPointF(-48, 5))

    def internal_connections(self):
        return [(self.terminals[0], self.terminals[1])] if self.active_state else []


class Breaker3P(ElectricalComponent):
    def __init__(self, label: str = "Q1"):
        super().__init__(label)
        for idx, x in enumerate((-20, 0, 20)):
            self.add_terminal(str(idx * 2 + 1), x, -30)
            self.add_terminal(str(idx * 2 + 2), x, 30)

    def mousePressEvent(self, event):
        if self.is_simulating and event.button() == Qt.MouseButton.LeftButton:
            self.active_state = not self.active_state
            _sync_same_label_items(self)
            self.update()
            return
        super().mousePressEvent(event)

    def paint(self, painter: QPainter, option, widget=None):
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        col = QColor("#CC0000") if self.active_state else QColor("#111111")
        painter.setPen(QPen(col, 2.0))
        for x in (-20, 0, 20):
            painter.drawLine(x, -30, x, -12)
            painter.drawLine(x, 12, x, 30)
            painter.drawLine(x - 3, -15, x + 3, -9)
            painter.drawLine(x - 3, -9, x + 3, -15)
            if self.active_state:
                painter.drawLine(x, 12, x, -12)
            else:
                painter.drawLine(x, 12, x - 10, -10)
        painter.setPen(QPen(QColor("#333333"), 1.2, Qt.PenStyle.DashLine))
        painter.drawLine(-30, 0, 16, 0)
        painter.setPen(QPen(QColor("#111111"), 1.4))
        painter.setBrush(QBrush(QColor("#FFFFFF")))
        painter.drawRect(-44, -12, 14, 24)
        painter.drawLine(-44, 0, -30, 0)
        painter.drawLine(-40, -6, -37, -6)
        painter.drawLine(-37, -6, -37, -9)
        painter.drawLine(-37, -9, -34, -9)
        painter.setFont(_px_font(6, True))
        painter.drawText(QPointF(-42, 9), "I>")
        self.draw_terminals_and_label(painter, QPointF(-68, 5))

    def internal_connections(self):
        if not self.active_state:
            return []
        return [
            (self.terminals[0], self.terminals[1]),
            (self.terminals[2], self.terminals[3]),
            (self.terminals[4], self.terminals[5]),
        ]


# ==========================================
# 3. CONTACTORES, RELÉ TÉRMICO (F1) Y MOTORES (UNE-EN 60617-07 / 06)
# ==========================================
class Contactor3P(ElectricalComponent):
    def __init__(self, label: str = "KM1"):
        super().__init__(label)
        for idx, x in enumerate((-20, 0, 20)):
            self.add_terminal(str(idx * 2 + 1), x, -30)
            self.add_terminal(str(idx * 2 + 2), x, 30)

    def paint(self, painter: QPainter, option, widget=None):
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        col = QColor("#CC0000") if self.active_state else QColor("#111111")
        painter.setPen(QPen(col, 2.0))
        for x in (-20, 0, 20):
            painter.drawLine(x, -30, x, -12)
            painter.drawLine(x, 12, x, 30)
            painter.drawArc(x - 4, -15, 8, 6, 0, -180 * 16)
            if self.active_state:
                painter.drawLine(x, 12, x, -12)
            else:
                painter.drawLine(x, 12, x - 10, -10)
        painter.setPen(QPen(QColor("#333333"), 1.2, Qt.PenStyle.DashLine))
        painter.drawLine(-25, 0, 16, 0)
        self.draw_terminals_and_label(painter, QPointF(-58, 5))

    def internal_connections(self):
        if not self.active_state:
            return []
        return [
            (self.terminals[0], self.terminals[1]),
            (self.terminals[2], self.terminals[3]),
            (self.terminals[4], self.terminals[5]),
        ]


class ThermalRelay3P(ElectricalComponent):
    def __init__(self, label: str = "F1"):
        super().__init__(label)
        for idx, x in enumerate((-20, 0, 20)):
            self.add_terminal(str(idx * 2 + 1), x, -30)
            self.add_terminal(str(idx * 2 + 2), x, 30)

    def mousePressEvent(self, event):
        if self.is_simulating and event.button() == Qt.MouseButton.LeftButton:
            self.active_state = not self.active_state
            _sync_same_label_items(self)
            self.update()
            return
        super().mousePressEvent(event)

    def paint(self, painter: QPainter, option, widget=None):
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        col = QColor("#FF6600") if self.active_state else QColor("#111111")
        painter.setPen(QPen(col, 2.0))
        for x in (-20, 0, 20):
            painter.drawLine(x, -30, x, -10)
            painter.drawLine(x, -10, x - 6, -10)
            painter.drawLine(x - 6, -10, x - 6, 4)
            painter.drawLine(x - 6, 4, x, 4)
            painter.drawLine(x, 4, x, 30)
        painter.setPen(QPen(QColor("#333333"), 1.2, Qt.PenStyle.DashLine))
        painter.drawLine(-32, -3, 18, -3)
        painter.setPen(QPen(col, 1.4))
        painter.setBrush(QBrush(QColor("#FFE0B2") if self.active_state else QColor("#FFFFFF")))
        painter.drawRect(-44, -11, 12, 16)
        self.draw_terminals_and_label(painter, QPointF(-66, 5))

    def internal_connections(self):
        return [
            (self.terminals[0], self.terminals[1]),
            (self.terminals[2], self.terminals[3]),
            (self.terminals[4], self.terminals[5]),
        ]


class Motor3P(ElectricalComponent):
    """Motor trifásico con indicación gráfica del sentido de giro.

    El motor antiguo ya propaga el orden de potenciales L1/L2/L3 a
    U1/V1/W1; no se necesita sustituir su lógica para dibujar la flecha.
    """

    _DIRECT_PHASES = {
        ("L1", "L2", "L3"),
        ("L2", "L3", "L1"),
        ("L3", "L1", "L2"),
    }

    def __init__(self, label: str = "M1"):
        super().__init__(label)
        self.add_terminal("U1", -20, -30)
        self.add_terminal("V1", 0, -30)
        self.add_terminal("W1", 20, -30)
        self.add_terminal("PE", 30, 5)

    def rotation_direction(self) -> str:
        """Estado teórico: DIRECTA, INVERSA o PARADO."""
        phases = tuple(t.potential for t in self.terminals[:3])
        if set(phases) != {"L1", "L2", "L3"}:
            return "PARADO"
        return "DIRECTA" if phases in self._DIRECT_PHASES else "INVERSA"

    @staticmethod
    def _draw_direction_arrow(painter: QPainter, direction: str):
        """Arco y punta vectoriales, sin depender de un glifo del sistema."""
        forward = direction == "DIRECTA"
        color = QColor("#15734C" if forward else "#B45309")
        rect = QRectF(-32, 29, 23, 19)
        start = 80 if forward else 100
        span = -265 if forward else 265
        painter.setPen(QPen(color, 2.4, Qt.PenStyle.SolidLine))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawArc(rect, start * 16, span * 16)

        # La punta sigue la tangente real del arco para ambos sentidos.
        theta = math.radians(start + span)
        rx, ry = rect.width() / 2.0, rect.height() / 2.0
        center_x = rect.x() + rx
        center_y = rect.y() + ry
        px = center_x + rx * math.cos(theta)
        py = center_y - ry * math.sin(theta)
        sign = 1 if span > 0 else -1
        tx = sign * (-rx * math.sin(theta))
        ty = sign * (-ry * math.cos(theta))
        length = math.hypot(tx, ty)
        tx, ty = tx / length, ty / length
        nx, ny = -ty, tx
        tip = QPointF(px + 2.0 * tx, py + 2.0 * ty)
        base = QPointF(px - 5.0 * tx, py - 5.0 * ty)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(color))
        painter.drawPolygon(QPolygonF([
            tip,
            QPointF(base.x() + 3.2 * nx, base.y() + 3.2 * ny),
            QPointF(base.x() - 3.2 * nx, base.y() - 3.2 * ny),
        ]))
        painter.setPen(QPen(color, 1))
        painter.setFont(_px_font(7, True))
        painter.drawText(QPointF(3, 43), direction)

    def paint(self, painter: QPainter, option, widget=None):
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        direction = self.rotation_direction()
        running = direction != "PARADO"
        painter.setPen(QPen(QColor("#111111"), 2.0))
        painter.drawLine(-20, -30, -20, -14)
        painter.drawLine(0, -30, 0, -19)
        painter.drawLine(20, -30, 20, -14)
        painter.drawLine(24, 5, 30, 5)
        painter.setBrush(QBrush(QColor("#B9F6CA") if running else QColor("#FFFFFF")))
        painter.drawEllipse(QPointF(0, 5), 24, 24)
        painter.setFont(_px_font(10, True))
        painter.drawText(QRectF(-20, -12, 40, 20), Qt.AlignmentFlag.AlignCenter, "M")
        painter.drawText(QRectF(-20, 4, 40, 20), Qt.AlignmentFlag.AlignCenter, "3~")
        self.draw_terminals_and_label(painter, QPointF(-54, 10))

        # En el editor y en las miniaturas no se representa una marcha ficticia.
        if self.is_simulating and not getattr(self, "_is_thumbnail", False):
            if running:
                self._draw_direction_arrow(painter, direction)
            else:
                painter.setPen(QPen(QColor("#64748B"), 1))
                painter.setFont(_px_font(7, True))
                painter.drawText(QPointF(-15, 44), "PARADO")


class Motor3P_YD(ElectricalComponent):
    """Motor de 6 bornes: informa si su conexión simulada es Y o Δ.

    El estado es una indicación didáctica basada en continuidad y fases.
    No estima corrientes de arranque, velocidad ni par.
    """

    def __init__(self, label: str = "M1"):
        super().__init__(label)
        self.add_terminal("U1", -20, -30)
        self.add_terminal("V1", 0, -30)
        self.add_terminal("W1", 20, -30)
        self.add_terminal("W2", -20, 30)
        self.add_terminal("U2", 0, 30)
        self.add_terminal("V2", 20, 30)

    def connection_mode(self) -> str:
        """PARADO, ESTRELLA o TRIANGULO (sin acento para código)."""
        top = tuple(t.potential for t in self.terminals[:3])
        bottom = tuple(t.potential for t in self.terminals[3:6])
        if set(top) != {"L1", "L2", "L3"}:
            return "PARADO"
        # El motor heredado marca Y solo si hay puente real W2-U2-V2.
        if bottom == ("Y", "Y", "Y"):
            return "ESTRELLA"
        # En triángulo: U1-W2, V1-U2, W1-V2.
        if bottom == top:
            return "TRIANGULO"
        return "PARADO"

    def paint(self, painter: QPainter, option, widget=None):
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        mode = self.connection_mode()
        running = mode != "PARADO"
        painter.setPen(QPen(QColor("#111111"), 2.0))
        for x in (-20, 0, 20):
            painter.drawLine(x, -30, x, -15)
            painter.drawLine(x, 15, x, 30)
        painter.setBrush(QBrush(QColor("#B9F6CA") if running else QColor("#FFFFFF")))
        painter.drawEllipse(QPointF(0, 0), 22, 22)
        painter.setFont(_px_font(9, True))
        painter.drawText(QRectF(-20, -14, 40, 18), Qt.AlignmentFlag.AlignCenter, "M")
        painter.drawText(QRectF(-20, 0, 40, 18), Qt.AlignmentFlag.AlignCenter, "3~")
        self.draw_terminals_and_label(painter, QPointF(-54, 5))
        if self.is_simulating and not getattr(self, "_is_thumbnail", False):
            col = {
                "ESTRELLA": "#15734C",
                "TRIANGULO": "#B45309",
                "PARADO": "#64748B",
            }[mode]
            painter.setFont(_px_font(8, True))
            painter.setPen(QPen(QColor(col), 1.4))
            painter.drawText(QPointF(-22, 48), {
                "ESTRELLA": "Y",
                "TRIANGULO": "Δ",
                "PARADO": "PARADO",
            }[mode])


# ==========================================
# 4. HELPERS DE CONTACTOS Y ACCIONAMIENTOS (UNE-EN 60617-07)
# ==========================================
def _draw_no_contact(painter: QPainter, active: bool, col: QColor, x: int = 0) -> int:
    painter.setPen(QPen(col, 2.0))
    painter.drawLine(x, -30, x, -12)
    painter.drawLine(x, 12, x, 30)
    bx = x if active else x - 11
    painter.drawLine(x, 12, bx, -11)
    return (x + bx) // 2


def _draw_nc_contact(painter: QPainter, active: bool, col: QColor, x: int = 0) -> int:
    painter.setPen(QPen(col, 2.0))
    painter.drawLine(x, -30, x, -12)
    painter.drawLine(x, -12, x + 7, -12)
    painter.drawLine(x, 12, x, 30)
    bx = x - 9 if active else x + 5
    painter.drawLine(x, 12, bx, -14)
    return (x + bx) // 2


def _draw_mech_link(painter: QPainter, x1: int, x2: int):
    painter.setPen(QPen(QColor("#333333"), 1.3, Qt.PenStyle.DashLine))
    painter.drawLine(x1, 0, x2, 0)


def _draw_pushbutton_actuator(painter: QPainter, mid_x: int, col: QColor, left_x: int = -18):
    _draw_mech_link(painter, left_x, mid_x)
    painter.setPen(QPen(col, 2.0))
    painter.drawLine(left_x, -7, left_x, 7)
    painter.drawLine(left_x, -7, left_x + 4, -7)
    painter.drawLine(left_x, 7, left_x + 4, 7)


def _draw_switch_actuator(painter: QPainter, mid_x: int, active: bool, col: QColor, base_x: int = -16):
    _draw_mech_link(painter, base_x, mid_x)
    painter.setPen(QPen(col, 2.0))
    painter.drawLine(base_x, -5, base_x, 5)
    lever_y = 6 if active else -6
    painter.drawLine(base_x, 0, base_x - 7, lever_y)
    painter.setBrush(QBrush(col))
    painter.drawEllipse(QPointF(base_x - 7, lever_y), 2.0, 2.0)


def _draw_thermal_pulse(painter: QPainter, x_start: int, x_end: int, col: QColor):
    painter.setPen(QPen(col, 1.5))
    painter.drawLine(x_end, 0, x_start + 9, 0)
    painter.drawLine(x_start + 9, 0, x_start + 9, -4)
    painter.drawLine(x_start + 9, -4, x_start + 4, -4)
    painter.drawLine(x_start + 4, -4, x_start + 4, 0)
    painter.drawLine(x_start + 4, 0, x_start, 0)


def _draw_parachute_ton(painter: QPainter, x_end: int, arc_x: int = -22):
    painter.setPen(QPen(QColor("#0055AA"), 1.4))
    lx = arc_x + 8
    painter.drawLine(lx, -2, x_end, -2)
    painter.drawLine(lx, 2, x_end, 2)
    painter.drawArc(arc_x, -7, 10, 14, 90 * 16, 180 * 16)


def _draw_parachute_tof(painter: QPainter, x_end: int, arc_x: int = -20):
    painter.setPen(QPen(QColor("#0055AA"), 1.4))
    lx = arc_x + 5
    painter.drawLine(lx, -2, x_end, -2)
    painter.drawLine(lx, 2, x_end, 2)
    painter.drawArc(arc_x, -7, 10, 14, -90 * 16, 180 * 16)


# ==========================================
# 5. PULSADORES, SETAS, INTERRUPTORES Y FINALES DE CARRERA
# ==========================================
class PushButtonNO(ElectricalComponent):
    def __init__(self, label: str = "S1"):
        super().__init__(label)
        self.add_terminal("13", 0, -30)
        self.add_terminal("14", 0, 30)

    def mousePressEvent(self, event):
        if self.is_simulating and event.button() == Qt.MouseButton.LeftButton:
            if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                self.active_state = not self.active_state
            else:
                self.active_state = True
            _sync_same_label_items(self)
            self.update()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if self.is_simulating and event.button() == Qt.MouseButton.LeftButton:
            if not (event.modifiers() & Qt.KeyboardModifier.ShiftModifier):
                self.active_state = False
                _sync_same_label_items(self)
                self.update()
            return
        super().mouseReleaseEvent(event)

    def paint(self, painter: QPainter, option, widget=None):
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        col = QColor("#009900") if self.active_state else QColor("#111111")
        mid_x = _draw_no_contact(painter, self.active_state, col)
        _draw_pushbutton_actuator(painter, mid_x, col)
        self.draw_terminals_and_label(painter, QPointF(-46, 5))

    def internal_connections(self):
        return [(self.terminals[0], self.terminals[1])] if self.active_state else []


class PushButtonNC(ElectricalComponent):
    def __init__(self, label: str = "S0"):
        super().__init__(label)
        self.add_terminal("11", 0, -30)
        self.add_terminal("12", 0, 30)

    def mousePressEvent(self, event):
        if self.is_simulating and event.button() == Qt.MouseButton.LeftButton:
            if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                self.active_state = not self.active_state
            else:
                self.active_state = True
            _sync_same_label_items(self)
            self.update()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if self.is_simulating and event.button() == Qt.MouseButton.LeftButton:
            if not (event.modifiers() & Qt.KeyboardModifier.ShiftModifier):
                self.active_state = False
                _sync_same_label_items(self)
                self.update()
            return
        super().mouseReleaseEvent(event)

    def paint(self, painter: QPainter, option, widget=None):
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        col = QColor("#CC0000") if self.active_state else QColor("#111111")
        mid_x = _draw_nc_contact(painter, self.active_state, col)
        _draw_pushbutton_actuator(painter, mid_x, col)
        self.draw_terminals_and_label(painter, QPointF(-46, 5))

    def internal_connections(self):
        return [] if self.active_state else [(self.terminals[0], self.terminals[1])]


class PushButtonNONC(ElectricalComponent):
    """Pulsador doble NA+NC (13-14 / 21-22) con retorno automático."""

    def __init__(self, label: str = "S1"):
        super().__init__(label)
        self.t_no1 = self.add_terminal("13", -10, -30)
        self.t_no2 = self.add_terminal("14", -10, 30)
        self.t_nc1 = self.add_terminal("21", 20, -30)
        self.t_nc2 = self.add_terminal("22", 20, 30)

    def boundingRect(self) -> QRectF:
        return QRectF(-82, -50, 134, 100)

    def mousePressEvent(self, event):
        if self.is_simulating and event.button() == Qt.MouseButton.LeftButton:
            if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                self.active_state = not self.active_state
            else:
                self.active_state = True
            _sync_same_label_items(self)
            self.update()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if self.is_simulating and event.button() == Qt.MouseButton.LeftButton:
            if not (event.modifiers() & Qt.KeyboardModifier.ShiftModifier):
                self.active_state = False
                _sync_same_label_items(self)
                self.update()
            return
        super().mouseReleaseEvent(event)

    def paint(self, painter: QPainter, option, widget=None):
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        col = QColor("#009900") if self.active_state else QColor("#111111")
        _draw_no_contact(painter, self.active_state, col, x=-10)
        mid_r = _draw_nc_contact(painter, self.active_state, col, x=20)
        _draw_pushbutton_actuator(painter, mid_r, col, left_x=-34)
        self.draw_terminals_and_label(painter, QPointF(-74, 5))

    def internal_connections(self):
        return [(self.t_no1, self.t_no2)] if self.active_state else [(self.t_nc1, self.t_nc2)]


class EmergencyStopNC(PushButtonNC):
    def __init__(self, label: str = "S_EM"):
        super().__init__(label)

    def mousePressEvent(self, event):
        if self.is_simulating and event.button() == Qt.MouseButton.LeftButton:
            self.active_state = not self.active_state
            _sync_same_label_items(self)
            self.update()
            return
        super(PushButtonNC, self).mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if self.is_simulating:
            return
        super(PushButtonNC, self).mouseReleaseEvent(event)

    def paint(self, painter: QPainter, option, widget=None):
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        col = QColor("#CC0000") if self.active_state else QColor("#111111")
        mid_x = _draw_nc_contact(painter, self.active_state, col)
        painter.setPen(QPen(QColor("#333333"), 1.3, Qt.PenStyle.DashLine))
        painter.drawLine(-16, 0, -10, 0)
        painter.drawLine(-10, 0, -8, -4)
        painter.drawLine(-8, -4, -6, 0)
        painter.drawLine(-6, 0, mid_x, 0)
        painter.setPen(QPen(QColor("#CC0000"), 2.0))
        painter.setBrush(QBrush(QColor("#FF3333")))
        painter.drawChord(-23, -8, 12, 16, 90 * 16, 180 * 16)
        self.draw_terminals_and_label(painter, QPointF(-52, 5))


class EmergencyStopNONC(ElectricalComponent):
    """Paro de emergencia tipo seta con enclavamiento NC+NA (11-12 / 23-24)."""

    def __init__(self, label: str = "S_EM"):
        super().__init__(label)
        self.t_nc1 = self.add_terminal("11", -10, -30)
        self.t_nc2 = self.add_terminal("12", -10, 30)
        self.t_no1 = self.add_terminal("23", 20, -30)
        self.t_no2 = self.add_terminal("24", 20, 30)

    def boundingRect(self) -> QRectF:
        return QRectF(-82, -50, 134, 100)

    def mousePressEvent(self, event):
        if self.is_simulating and event.button() == Qt.MouseButton.LeftButton:
            self.active_state = not self.active_state
            _sync_same_label_items(self)
            self.update()
            return
        super().mousePressEvent(event)

    def paint(self, painter: QPainter, option, widget=None):
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        col = QColor("#CC0000") if self.active_state else QColor("#111111")
        _draw_nc_contact(painter, self.active_state, col, x=-10)
        mid_r = _draw_no_contact(painter, self.active_state, col, x=20)
        painter.setPen(QPen(QColor("#333333"), 1.3, Qt.PenStyle.DashLine))
        painter.drawLine(-34, 0, -29, 0)
        painter.drawLine(-29, 0, -27, -4)
        painter.drawLine(-27, -4, -25, 0)
        painter.drawLine(-25, 0, mid_r, 0)
        painter.setPen(QPen(QColor("#CC0000"), 2.0))
        painter.setBrush(QBrush(QColor("#FF3333")))
        painter.drawChord(-40, -8, 12, 16, 90 * 16, 180 * 16)
        self.draw_terminals_and_label(painter, QPointF(-78, 5))

    def internal_connections(self):
        return [(self.t_no1, self.t_no2)] if self.active_state else [(self.t_nc1, self.t_nc2)]


class LimitSwitchNO(PushButtonNO):
    def __init__(self, label: str = "BG1"):
        super().__init__(label)

    def mousePressEvent(self, event):
        if self.is_simulating and event.button() == Qt.MouseButton.LeftButton:
            self.active_state = not self.active_state
            _sync_same_label_items(self)
            self.update()
            return
        super(PushButtonNO, self).mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if self.is_simulating:
            return
        super(PushButtonNO, self).mouseReleaseEvent(event)

    def paint(self, painter: QPainter, option, widget=None):
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        col = QColor("#009900") if self.active_state else QColor("#111111")
        mid_x = _draw_no_contact(painter, self.active_state, col)
        _draw_mech_link(painter, -14, mid_x)
        painter.setPen(QPen(col, 1.8))
        painter.setBrush(QBrush(QColor("#FFFFFF")))
        painter.drawEllipse(QPointF(-18, 0), 4, 4)
        self.draw_terminals_and_label(painter, QPointF(-48, 5))


class LimitSwitchNC(PushButtonNC):
    def __init__(self, label: str = "BG2"):
        super().__init__(label)

    def mousePressEvent(self, event):
        if self.is_simulating and event.button() == Qt.MouseButton.LeftButton:
            self.active_state = not self.active_state
            _sync_same_label_items(self)
            self.update()
            return
        super(PushButtonNC, self).mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if self.is_simulating:
            return
        super(PushButtonNC, self).mouseReleaseEvent(event)

    def paint(self, painter: QPainter, option, widget=None):
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        col = QColor("#CC0000") if self.active_state else QColor("#111111")
        mid_x = _draw_nc_contact(painter, self.active_state, col)
        _draw_mech_link(painter, -14, mid_x)
        painter.setPen(QPen(col, 1.8))
        painter.setBrush(QBrush(QColor("#FFFFFF")))
        painter.drawEllipse(QPointF(-18, 0), 4, 4)
        self.draw_terminals_and_label(painter, QPointF(-48, 5))


class LimitSwitchNONC(ElectricalComponent):
    """Final de carrera doble NA+NC (13-14 / 21-22) con enclavamiento de prueba."""

    def __init__(self, label: str = "BG1"):
        super().__init__(label)
        self.t_no1 = self.add_terminal("13", -10, -30)
        self.t_no2 = self.add_terminal("14", -10, 30)
        self.t_nc1 = self.add_terminal("21", 20, -30)
        self.t_nc2 = self.add_terminal("22", 20, 30)

    def boundingRect(self) -> QRectF:
        return QRectF(-82, -50, 134, 100)

    def mousePressEvent(self, event):
        if self.is_simulating and event.button() == Qt.MouseButton.LeftButton:
            self.active_state = not self.active_state
            _sync_same_label_items(self)
            self.update()
            return
        super().mousePressEvent(event)

    def paint(self, painter: QPainter, option, widget=None):
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        col = QColor("#009900") if self.active_state else QColor("#111111")
        _draw_no_contact(painter, self.active_state, col, x=-10)
        mid_r = _draw_nc_contact(painter, self.active_state, col, x=20)
        _draw_mech_link(painter, -28, mid_r)
        painter.setPen(QPen(col, 1.8))
        painter.setBrush(QBrush(QColor("#FFFFFF")))
        painter.drawEllipse(QPointF(-32, 0), 4, 4)
        self.draw_terminals_and_label(painter, QPointF(-76, 5))

    def internal_connections(self):
        return [(self.t_no1, self.t_no2)] if self.active_state else [(self.t_nc1, self.t_nc2)]


class SwitchNO(PushButtonNO):
    def __init__(self, label: str = "S1"):
        super().__init__(label)

    def mousePressEvent(self, event):
        if self.is_simulating and event.button() == Qt.MouseButton.LeftButton:
            self.active_state = not self.active_state
            _sync_same_label_items(self)
            self.update()
            return
        super(PushButtonNO, self).mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if self.is_simulating:
            return
        super(PushButtonNO, self).mouseReleaseEvent(event)

    def paint(self, painter: QPainter, option, widget=None):
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        col = QColor("#009900") if self.active_state else QColor("#111111")
        mid_x = _draw_no_contact(painter, self.active_state, col)
        _draw_switch_actuator(painter, mid_x, self.active_state, col)
        self.draw_terminals_and_label(painter, QPointF(-48, 5))


class SwitchNC(PushButtonNC):
    def __init__(self, label: str = "S0"):
        super().__init__(label)

    def mousePressEvent(self, event):
        if self.is_simulating and event.button() == Qt.MouseButton.LeftButton:
            self.active_state = not self.active_state
            _sync_same_label_items(self)
            self.update()
            return
        super(PushButtonNC, self).mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if self.is_simulating:
            return
        super(PushButtonNC, self).mouseReleaseEvent(event)

    def paint(self, painter: QPainter, option, widget=None):
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        col = QColor("#CC0000") if self.active_state else QColor("#111111")
        mid_x = _draw_nc_contact(painter, self.active_state, col)
        _draw_switch_actuator(painter, mid_x, self.active_state, col)
        self.draw_terminals_and_label(painter, QPointF(-48, 5))


class SwitchNONC(ElectricalComponent):
    """Interruptor mantenido doble NA+NC (13-14 / 21-22)."""

    def __init__(self, label: str = "S1"):
        super().__init__(label)
        self.t_no1 = self.add_terminal("13", -10, -30)
        self.t_no2 = self.add_terminal("14", -10, 30)
        self.t_nc1 = self.add_terminal("21", 20, -30)
        self.t_nc2 = self.add_terminal("22", 20, 30)

    def boundingRect(self) -> QRectF:
        return QRectF(-82, -50, 134, 100)

    def mousePressEvent(self, event):
        if self.is_simulating and event.button() == Qt.MouseButton.LeftButton:
            self.active_state = not self.active_state
            _sync_same_label_items(self)
            self.update()
            return
        super().mousePressEvent(event)

    def paint(self, painter: QPainter, option, widget=None):
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        col = QColor("#009900") if self.active_state else QColor("#111111")
        _draw_no_contact(painter, self.active_state, col, x=-10)
        mid_r = _draw_nc_contact(painter, self.active_state, col, x=20)
        _draw_switch_actuator(painter, mid_r, self.active_state, col, base_x=-29)
        self.draw_terminals_and_label(painter, QPointF(-76, 5))

    def internal_connections(self):
        return [(self.t_no1, self.t_no2)] if self.active_state else [(self.t_nc1, self.t_nc2)]


# ==========================================
# 6. CONTACTOS AUXILIARES (MANIOBRA, TÉRMICOS Y TEMPORIZADOS EN 50005 / UNE-EN 60617)
# ==========================================
class AuxContactNO(ElectricalComponent):
    def __init__(self, label: str = "KM1"):
        super().__init__(label)
        self.add_terminal("13", 0, -30)
        self.add_terminal("14", 0, 30)

    def paint(self, painter: QPainter, option, widget=None):
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        col = QColor("#CC0000") if self.active_state else QColor("#111111")
        _draw_no_contact(painter, self.active_state, col)
        self.draw_terminals_and_label(painter, QPointF(-42, 5))

    def internal_connections(self):
        return [(self.terminals[0], self.terminals[1])] if self.active_state else []


class AuxContactNC(ElectricalComponent):
    def __init__(self, label: str = "KM1"):
        super().__init__(label)
        self.add_terminal("21", 0, -30)
        self.add_terminal("22", 0, 30)

    def paint(self, painter: QPainter, option, widget=None):
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        col = QColor("#CC0000") if self.active_state else QColor("#111111")
        _draw_nc_contact(painter, self.active_state, col)
        self.draw_terminals_and_label(painter, QPointF(-42, 5))

    def internal_connections(self):
        return [] if self.active_state else [(self.terminals[0], self.terminals[1])]


class AuxContactNONC(ElectricalComponent):
    """Contacto auxiliar doble KM NA+NC (13-14 / 21-22)."""

    def __init__(self, label: str = "KM1"):
        super().__init__(label)
        self.t_no1 = self.add_terminal("13", -10, -30)
        self.t_no2 = self.add_terminal("14", -10, 30)
        self.t_nc1 = self.add_terminal("21", 20, -30)
        self.t_nc2 = self.add_terminal("22", 20, 30)

    def boundingRect(self) -> QRectF:
        return QRectF(-76, -50, 128, 100)

    def paint(self, painter: QPainter, option, widget=None):
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        col = QColor("#CC0000") if self.active_state else QColor("#111111")
        mid_l = _draw_no_contact(painter, self.active_state, col, x=-10)
        mid_r = _draw_nc_contact(painter, self.active_state, col, x=20)
        _draw_mech_link(painter, mid_l, mid_r)
        self.draw_terminals_and_label(painter, QPointF(-68, 5))

    def internal_connections(self):
        return [(self.t_no1, self.t_no2)] if self.active_state else [(self.t_nc1, self.t_nc2)]


class AuxThermalNO(AuxContactNO):
    def __init__(self, label: str = "F1"):
        super().__init__(label)
        self.terminals[0].name = "97"
        self.terminals[1].name = "98"

    def paint(self, painter: QPainter, option, widget=None):
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        col = QColor("#FF6600") if self.active_state else QColor("#111111")
        mid_x = _draw_no_contact(painter, self.active_state, col)
        _draw_thermal_pulse(painter, -19, mid_x, col)
        self.draw_terminals_and_label(painter, QPointF(-45, 5))


class AuxThermalNC(AuxContactNC):
    def __init__(self, label: str = "F1"):
        super().__init__(label)
        self.terminals[0].name = "95"
        self.terminals[1].name = "96"

    def paint(self, painter: QPainter, option, widget=None):
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        col = QColor("#FF6600") if self.active_state else QColor("#111111")
        mid_x = _draw_nc_contact(painter, self.active_state, col)
        _draw_thermal_pulse(painter, -19, mid_x, col)
        self.draw_terminals_and_label(painter, QPointF(-45, 5))


class AuxThermalNONC(ElectricalComponent):
    """Contacto auxiliar térmico doble F (95-96 NC / 97-98 NA)."""

    def __init__(self, label: str = "F1"):
        super().__init__(label)
        self.t_nc1 = self.add_terminal("95", -10, -30)
        self.t_nc2 = self.add_terminal("96", -10, 30)
        self.t_no1 = self.add_terminal("97", 20, -30)
        self.t_no2 = self.add_terminal("98", 20, 30)

    def boundingRect(self) -> QRectF:
        return QRectF(-82, -50, 134, 100)

    def paint(self, painter: QPainter, option, widget=None):
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        col = QColor("#FF6600") if self.active_state else QColor("#111111")
        _draw_nc_contact(painter, self.active_state, col, x=-10)
        mid_r = _draw_no_contact(painter, self.active_state, col, x=20)
        _draw_thermal_pulse(painter, -33, mid_r, col)
        self.draw_terminals_and_label(painter, QPointF(-70, 5))

    def internal_connections(self):
        return [(self.t_no1, self.t_no2)] if self.active_state else [(self.t_nc1, self.t_nc2)]


# Temporizadores según EN 50005 / IEC 60947-5-1:
# TON: NC 55-56 / NA 67-68   |   TOF: NC 65-66 / NA 57-58
class TimerContactTON_NO(AuxContactNO):
    def __init__(self, label: str = "-KT1"):
        super().__init__(label)
        self.terminals[0].name = "67"
        self.terminals[1].name = "68"

    def paint(self, painter: QPainter, option, widget=None):
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        col = QColor("#CC0000") if self.active_state else QColor("#111111")
        mid_x = _draw_no_contact(painter, self.active_state, col)
        _draw_parachute_ton(painter, mid_x, arc_x=-22)
        self.draw_terminals_and_label(painter, QPointF(-52, 5))


class TimerContactTON_NC(AuxContactNC):
    def __init__(self, label: str = "-KT1"):
        super().__init__(label)
        self.terminals[0].name = "55"
        self.terminals[1].name = "56"

    def paint(self, painter: QPainter, option, widget=None):
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        col = QColor("#CC0000") if self.active_state else QColor("#111111")
        mid_x = _draw_nc_contact(painter, self.active_state, col)
        _draw_parachute_ton(painter, mid_x, arc_x=-22)
        self.draw_terminals_and_label(painter, QPointF(-52, 5))


class TimerContactTON_NONC(ElectricalComponent):
    """Contacto temporizado a la conexión (TON) doble (55-56 NC / 67-68 NA)."""

    def __init__(self, label: str = "-KT1"):
        super().__init__(label)
        self.t_nc1 = self.add_terminal("55", -10, -30)
        self.t_nc2 = self.add_terminal("56", -10, 30)
        self.t_no1 = self.add_terminal("67", 20, -30)
        self.t_no2 = self.add_terminal("68", 20, 30)

    def boundingRect(self) -> QRectF:
        return QRectF(-82, -50, 134, 100)

    def paint(self, painter: QPainter, option, widget=None):
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        col = QColor("#CC0000") if self.active_state else QColor("#111111")
        _draw_nc_contact(painter, self.active_state, col, x=-10)
        mid_r = _draw_no_contact(painter, self.active_state, col, x=20)
        _draw_parachute_ton(painter, mid_r, arc_x=-35)
        self.draw_terminals_and_label(painter, QPointF(-78, 5))

    def internal_connections(self):
        return [(self.t_no1, self.t_no2)] if self.active_state else [(self.t_nc1, self.t_nc2)]


class TimerContactTOF_NO(AuxContactNO):
    def __init__(self, label: str = "-KT1"):
        super().__init__(label)
        self.terminals[0].name = "57"
        self.terminals[1].name = "58"

    def paint(self, painter: QPainter, option, widget=None):
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        col = QColor("#CC0000") if self.active_state else QColor("#111111")
        mid_x = _draw_no_contact(painter, self.active_state, col)
        _draw_parachute_tof(painter, mid_x, arc_x=-20)
        self.draw_terminals_and_label(painter, QPointF(-52, 5))


class TimerContactTOF_NC(AuxContactNC):
    def __init__(self, label: str = "-KT1"):
        super().__init__(label)
        self.terminals[0].name = "65"
        self.terminals[1].name = "66"

    def paint(self, painter: QPainter, option, widget=None):
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        col = QColor("#CC0000") if self.active_state else QColor("#111111")
        mid_x = _draw_nc_contact(painter, self.active_state, col)
        _draw_parachute_tof(painter, mid_x, arc_x=-20)
        self.draw_terminals_and_label(painter, QPointF(-52, 5))


class TimerContactTOF_NONC(ElectricalComponent):
    """Contacto temporizado a la desconexión (TOF) doble (65-66 NC / 57-58 NA)."""

    def __init__(self, label: str = "-KT1"):
        super().__init__(label)
        self.t_nc1 = self.add_terminal("65", -10, -30)
        self.t_nc2 = self.add_terminal("66", -10, 30)
        self.t_no1 = self.add_terminal("57", 20, -30)
        self.t_no2 = self.add_terminal("58", 20, 30)

    def boundingRect(self) -> QRectF:
        return QRectF(-82, -50, 134, 100)

    def paint(self, painter: QPainter, option, widget=None):
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        col = QColor("#CC0000") if self.active_state else QColor("#111111")
        _draw_nc_contact(painter, self.active_state, col, x=-10)
        mid_r = _draw_no_contact(painter, self.active_state, col, x=20)
        _draw_parachute_tof(painter, mid_r, arc_x=-33)
        self.draw_terminals_and_label(painter, QPointF(-78, 5))

    def internal_connections(self):
        return [(self.t_no1, self.t_no2)] if self.active_state else [(self.t_nc1, self.t_nc2)]


# ==========================================
# 7. BOBINAS, TEMPORIZADORES Y PILOTOS LUMINOSOS (UNE-EN 60617-07 / 08)
# ==========================================
class ContactorCoil(ElectricalComponent):
    def __init__(self, label: str = "KM1"):
        super().__init__(label)
        # Editable en propiedades; valor predeterminado conservado para
        # los archivos .cade creados con versiones anteriores.
        self.nominal_voltage = 230.0
        self.add_terminal("A1", 0, -30)
        self.add_terminal("A2", 0, 30)

    def paint(self, painter: QPainter, option, widget=None):
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor("#111111"), 2.0))
        painter.drawLine(0, -30, 0, -12)
        painter.drawLine(0, 12, 0, 30)
        painter.setBrush(QBrush(QColor("#FF9999") if self.energized else QColor("#FFFFFF")))
        painter.drawRect(-16, -12, 32, 24)
        self.draw_terminals_and_label(painter, QPointF(-48, 5))


class TimerCoilTON(ContactorCoil):
    def __init__(self, label: str = "-KT1"):
        super().__init__(label)
        self.delay_sec = 3.0
        self.remaining_sec = 3.0

    def paint(self, painter: QPainter, option, widget=None):
        super().paint(painter, option, widget)
        painter.setPen(QPen(QColor("#111111"), 1.5))
        painter.drawLine(-6, -12, -6, 12)
        painter.drawLine(-16, -12, -6, 12)
        painter.drawLine(-6, -12, -16, 12)
        painter.setFont(_px_font(7, True))
        painter.setPen(QPen(QColor("#0044AA"), 1.2))
        txt = f"{self.remaining_sec:.1f}s" if self.is_simulating else f"TON {self.delay_sec:.1f}s"
        painter.drawText(QPointF(20, 4), txt)


class TimerCoilTOF(ContactorCoil):
    def __init__(self, label: str = "-KT1"):
        super().__init__(label)
        self.delay_sec = 3.0
        self.remaining_sec = 3.0

    def paint(self, painter: QPainter, option, widget=None):
        super().paint(painter, option, widget)
        painter.setBrush(QBrush(QColor("#222222")))
        painter.drawRect(-16, -12, 10, 24)
        painter.setFont(_px_font(7, True))
        painter.setPen(QPen(QColor("#0044AA"), 1.2))
        txt = f"{self.remaining_sec:.1f}s" if self.is_simulating else f"TOF {self.delay_sec:.1f}s"
        painter.drawText(QPointF(20, 4), txt)


class PilotLamp(ElectricalComponent):
    COLOR_PALETTE = {
        "verde": ("#C8E6C9", "#00E676"),
        "rojo": ("#FFCDD2", "#FF1744"),
        "amarillo": ("#FFF9C4", "#FFEA00"),
        "azul": ("#BBDEFB", "#2979FF"),
    }

    def __init__(self, label: str = "H1"):
        super().__init__(label)
        self.lamp_color = "verde"
        self.add_terminal("X1", 0, -30)
        self.add_terminal("X2", 0, 30)

    def paint(self, painter: QPainter, option, widget=None):
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        off_hex, on_hex = self.COLOR_PALETTE.get(self.lamp_color, ("#C8E6C9", "#00E676"))
        painter.setPen(QPen(QColor("#111111"), 2.0))
        painter.drawLine(0, -30, 0, -14)
        painter.drawLine(0, 14, 0, 30)
        painter.setBrush(QBrush(QColor(on_hex if self.energized else off_hex)))
        painter.drawEllipse(QPointF(0, 0), 14, 14)
        painter.drawLine(-10, -10, 10, 10)
        painter.drawLine(-10, 10, 10, -10)
        self.draw_terminals_and_label(painter, QPointF(-42, 5))


# ==========================================
# 8. CONEXIONES Y CONMUTADORES DE LEVAS
# ==========================================
class TerminalBlock(ElectricalComponent):
    def __init__(self, label: str = "1"):
        super().__init__(label)
        self.t_in = self.add_terminal("1", 0, -15)
        self.t_out = self.add_terminal("2", 0, 15)

    def internal_connections(self):
        return [(self.t_in, self.t_out)]

    def paint(self, painter: QPainter, option, widget=None):
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor("#111111"), 2.0))
        painter.setBrush(QBrush(QColor("#F5F5F5")))
        painter.drawRect(QRectF(-10, -10, 20, 20))
        painter.drawLine(0, -15, 0, -10)
        painter.drawLine(0, 10, 0, 15)
        self.draw_terminals_and_label(painter, QPointF(14, 4))


class CamSwitchI0D(ElectricalComponent):
    def __init__(self, label: str = "S1"):
        super().__init__(label)
        self.pos_idx = 0
        self.t_l1 = self.add_terminal("1", -20, -30)
        self.t_l2 = self.add_terminal("3", 0, -30)
        self.t_l3 = self.add_terminal("5", 20, -30)
        self.t_u = self.add_terminal("2", -20, 30)
        self.t_v = self.add_terminal("4", 0, 30)
        self.t_w = self.add_terminal("6", 20, 30)

    def mousePressEvent(self, event):
        if self.is_simulating and event.button() == Qt.MouseButton.LeftButton:
            self.pos_idx = (self.pos_idx + 1) % 3
            self.update()
            return
        super().mousePressEvent(event)

    def internal_connections(self):
        if self.pos_idx == 1:
            return [(self.t_l1, self.t_u), (self.t_l2, self.t_v), (self.t_l3, self.t_w)]
        if self.pos_idx == 2:
            return [(self.t_l1, self.t_u), (self.t_l2, self.t_w), (self.t_l3, self.t_v)]
        return []

    def paint(self, painter: QPainter, option, widget=None):
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        pos_txt = ("0", "D", "I")[self.pos_idx]
        painter.setPen(QPen(QColor("#111111"), 2.0))
        painter.setBrush(QBrush(QColor("#FFF3E0" if self.pos_idx else "#F5F5F5")))
        painter.drawRect(QRectF(-28, -22, 56, 44))
        for x in (-20, 0, 20):
            painter.drawLine(x, -30, x, -22)
            painter.drawLine(x, 22, x, 30)
        painter.setFont(_px_font(7, True))
        painter.drawText(QRectF(-28, -20, 56, 14), Qt.AlignmentFlag.AlignCenter, "I - 0 - D")
        painter.setFont(_px_font(11, True))
        painter.setPen(QPen(QColor("#D32F2F" if self.pos_idx else "#111111"), 1.5))
        painter.drawText(QRectF(-28, -4, 56, 22), Qt.AlignmentFlag.AlignCenter, pos_txt)
        self.draw_terminals_and_label(painter, QPointF(-58, 4))


class CamSwitch0YD(ElectricalComponent):
    def __init__(self, label: str = "S2"):
        super().__init__(label)
        self.pos_idx = 0
        self.t_l1 = self.add_terminal("L1", -20, -30)
        self.t_l2 = self.add_terminal("L2", 0, -30)
        self.t_l3 = self.add_terminal("L3", 20, -30)
        self.t_u1 = self.add_terminal("U1", -50, 30)
        self.t_v1 = self.add_terminal("V1", -30, 30)
        self.t_w1 = self.add_terminal("W1", -10, 30)
        self.t_w2 = self.add_terminal("W2", 10, 30)
        self.t_u2 = self.add_terminal("U2", 30, 30)
        self.t_v2 = self.add_terminal("V2", 50, 30)

    def boundingRect(self) -> QRectF:
        return QRectF(-92, -50, 158, 100)

    def mousePressEvent(self, event):
        if self.is_simulating and event.button() == Qt.MouseButton.LeftButton:
            self.pos_idx = (self.pos_idx + 1) % 3
            self.update()
            return
        super().mousePressEvent(event)

    def internal_connections(self):
        if self.pos_idx == 1:
            return [
                (self.t_l1, self.t_u1), (self.t_l2, self.t_v1), (self.t_l3, self.t_w1),
                (self.t_w2, self.t_u2), (self.t_u2, self.t_v2)
            ]
        if self.pos_idx == 2:
            return [
                (self.t_l1, self.t_u1), (self.t_l2, self.t_v1), (self.t_l3, self.t_w1),
                (self.t_l1, self.t_w2), (self.t_l2, self.t_u2), (self.t_l3, self.t_v2)
            ]
        return []

    def paint(self, painter: QPainter, option, widget=None):
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        pos_txt = ("0", "Y", "Δ")[self.pos_idx]
        painter.setPen(QPen(QColor("#111111"), 2.0))
        painter.setBrush(QBrush(QColor("#E8F5E9" if self.pos_idx else "#F5F5F5")))
        painter.drawRect(QRectF(-56, -22, 112, 44))
        for x in (-20, 0, 20):
            painter.drawLine(x, -30, x, -22)
        for x in (-50, -30, -10, 10, 30, 50):
            painter.drawLine(x, 22, x, 30)
        painter.setFont(_px_font(7, True))
        painter.drawText(QRectF(-56, -20, 112, 14), Qt.AlignmentFlag.AlignCenter, "0 - Y - Δ")
        painter.setFont(_px_font(11, True))
        painter.setPen(QPen(QColor("#2E7D32" if self.pos_idx else "#111111"), 1.5))
        painter.drawText(QRectF(-56, -4, 112, 22), Qt.AlignmentFlag.AlignCenter, pos_txt)
        self.draw_terminals_and_label(painter, QPointF(-86, 4))


# ==========================================
# 9. AUTONUMERACIÓN CORRELATIVA Y RENOMBRADO SINCRONIZADO
# ==========================================
def get_next_available_label(scene, base_label: str) -> str:
    existing = {
        item.label.strip().upper()
        for item in scene.items()
        if isinstance(item, ElectricalComponent) and hasattr(item, "label") and not getattr(item, "_is_ghost", False)
    }
    clean_base = base_label.strip()
    if clean_base.upper() not in existing:
        return clean_base
    m = re.match(r"^(.*?)(\d+)$", clean_base)
    if m:
        prefix = m.group(1)
        num = int(m.group(2)) + 1
    else:
        prefix = clean_base
        num = 1
    while f"{prefix}{num}".upper() in existing:
        num += 1
    return f"{prefix}{num}"



# ==========================================
# 9. LOTE 1: MAGNETOTÉRMICO 2P, ZUMBADOR, SELECTOR 1-0-2 Y CAPTADORES
# ==========================================
class Breaker2P(ElectricalComponent):
    def __init__(self, label: str = "Q1"):
        super().__init__(label)
        for idx, x in enumerate((-10, 10)):
            self.add_terminal(str(idx * 2 + 1), x, -30)
            self.add_terminal(str(idx * 2 + 2), x, 30)

    def mousePressEvent(self, event):
        if self.is_simulating and event.button() == Qt.MouseButton.LeftButton:
            self.active_state = not self.active_state
            _sync_same_label_items(self)
            self.update()
            return
        super().mousePressEvent(event)

    def paint(self, painter: QPainter, option, widget=None):
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        col = QColor("#CC0000") if self.active_state else QColor("#111111")
        painter.setPen(QPen(col, 2.0))
        for x in (-10, 10):
            painter.drawLine(x, -30, x, -12)
            painter.drawLine(x, 12, x, 30)
            painter.drawLine(x - 3, -15, x + 3, -9)
            painter.drawLine(x - 3, -9, x + 3, -15)
            if self.active_state:
                painter.drawLine(x, 12, x, -12)
            else:
                painter.drawLine(x, 12, x - 10, -10)
        painter.setPen(QPen(QColor("#333333"), 1.2, Qt.PenStyle.DashLine))
        painter.drawLine(-20, 0, 10 if self.active_state else 5, 0)
        painter.setPen(QPen(QColor("#111111"), 1.4))
        painter.setBrush(QBrush(QColor("#FFFFFF")))
        painter.drawRect(-34, -12, 14, 24)
        painter.drawLine(-34, 0, -20, 0)
        painter.drawLine(-30, -6, -27, -6)
        painter.drawLine(-27, -6, -27, -9)
        painter.drawLine(-27, -9, -24, -9)
        painter.setFont(_px_font(6, True))
        painter.drawText(QPointF(-32, 9), "I>")
        self.draw_terminals_and_label(painter, QPointF(-58, 5))

    def internal_connections(self):
        if not self.active_state:
            return []
        return [
            (self.terminals[0], self.terminals[1]),
            (self.terminals[2], self.terminals[3]),
        ]


class Buzzer(ElectricalComponent):
    def __init__(self, label: str = "H1"):
        super().__init__(label)
        self.add_terminal("X1", 0, -30)
        self.add_terminal("X2", 0, 30)

    def paint(self, painter: QPainter, option, widget=None):
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen_col = QColor("#E65100") if self.energized else QColor("#111111")
        fill_col = QColor("#FFB300") if self.energized else QColor("#ECEFF1")
        painter.setPen(QPen(pen_col, 2.0))
        painter.drawLine(0, -30, 0, -14)
        painter.drawLine(0, 14, 0, 30)
        painter.setBrush(QBrush(fill_col))
        painter.drawPie(QRectF(-12, -14, 24, 28), -90 * 16, 180 * 16)
        if self.energized:
            painter.setBrush(QBrush())
            painter.setPen(QPen(QColor("#E65100"), 1.6))
            painter.drawArc(QRectF(-18, -18, 36, 36), -40 * 16, 80 * 16)
            painter.drawArc(QRectF(-24, -24, 48, 48), -40 * 16, 80 * 16)
        self.draw_terminals_and_label(painter, QPointF(-42, 5))


class Selector3Pos(ElectricalComponent):
    def __init__(self, label: str = "S1"):
        super().__init__(label)
        self.pos_idx = 0
        self.t_com = self.add_terminal("11", 0, -30)
        self.t_pos1 = self.add_terminal("12", -20, 30)
        self.t_pos2 = self.add_terminal("14", 20, 30)

    def mousePressEvent(self, event):
        if self.is_simulating and event.button() == Qt.MouseButton.LeftButton:
            self.pos_idx = (self.pos_idx + 1) % 3
            self.update()
            return
        super().mousePressEvent(event)

    def internal_connections(self):
        if self.pos_idx == 1:
            return [(self.t_com, self.t_pos1)]
        if self.pos_idx == 2:
            return [(self.t_com, self.t_pos2)]
        return []

    def paint(self, painter: QPainter, option, widget=None):
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        bg = ("#F5F5F5", "#E8F5E9", "#E3F2FD")[self.pos_idx]
        active_col = (QColor("#111111"), QColor("#009900"), QColor("#1565C0"))[self.pos_idx]

        painter.setPen(QPen(QColor("#555555"), 1.2, Qt.PenStyle.DashLine))
        painter.setBrush(QBrush(QColor(bg)))
        painter.drawRect(QRectF(-28, -18, 56, 36))

        painter.setPen(QPen(QColor("#111111"), 2.0))
        painter.drawLine(0, -30, 0, -10)
        painter.drawLine(-20, 8, -20, 30)
        painter.drawLine(20, 8, 20, 30)

        painter.setBrush(QBrush(QColor("#111111")))
        painter.drawEllipse(QPointF(0, -10), 2.3, 2.3)
        painter.drawEllipse(QPointF(-20, 8), 2.3, 2.3)
        painter.drawEllipse(QPointF(20, 8), 2.3, 2.3)

        target = ((0, 3), (-20, 8), (20, 8))[self.pos_idx]
        painter.setPen(QPen(active_col, 2.2))
        painter.drawLine(0, -10, target[0], target[1])

        painter.setFont(_px_font(7, True))
        painter.setPen(QPen(QColor("#009900") if self.pos_idx == 1 else QColor("#666666")))
        painter.drawText(QRectF(-27, -16, 14, 11), Qt.AlignmentFlag.AlignCenter, "1")
        painter.setPen(QPen(QColor("#111111") if self.pos_idx == 0 else QColor("#666666")))
        painter.drawText(QRectF(-8, 4, 16, 12), Qt.AlignmentFlag.AlignCenter, "0")
        painter.setPen(QPen(QColor("#1565C0") if self.pos_idx == 2 else QColor("#666666")))
        painter.drawText(QRectF(13, -16, 14, 11), Qt.AlignmentFlag.AlignCenter, "2")

        self.draw_terminals_and_label(painter, QPointF(-58, 4))


class _SensorSwitchBase(ElectricalComponent):
    def __init__(self, label: str = "B1", contact_mode: str = "NO"):
        super().__init__(label)
        self.contact_mode = "NO"
        self.add_terminal("13", 0, -30)
        self.add_terminal("14", 0, 30)
        self.set_contact_mode(contact_mode)

    def set_contact_mode(self, mode: str):
        m = "NC" if str(mode).strip().upper() in ("NC", "NF") else "NO"
        self.contact_mode = m
        if len(self.terminals) >= 2:
            if m == "NC":
                self.terminals[0].name = "11"
                self.terminals[1].name = "12"
            else:
                self.terminals[0].name = "13"
                self.terminals[1].name = "14"
        self.update()

    def mousePressEvent(self, event):
        if self.is_simulating and event.button() == Qt.MouseButton.LeftButton:
            self.active_state = not self.active_state
            _sync_same_label_items(self)
            self.update()
            return
        super().mousePressEvent(event)

    def internal_connections(self):
        closed = (not self.active_state) if self.contact_mode == "NC" else self.active_state
        return [(self.terminals[0], self.terminals[1])] if closed else []

    def _draw_actuator(self, painter: QPainter, col: QColor):
        raise NotImplementedError

    def paint(self, painter: QPainter, option, widget=None):
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.contact_mode == "NC":
            col = QColor("#CC0000") if self.active_state else QColor("#111111")
            mid_x = _draw_nc_contact(painter, self.active_state, col)
        else:
            col = QColor("#009900") if self.active_state else QColor("#111111")
            mid_x = _draw_no_contact(painter, self.active_state, col)
        _draw_mech_link(painter, -14, mid_x)
        self._draw_actuator(painter, col)
        self.draw_terminals_and_label(painter, QPointF(-54, 5))


class PressureSwitch(_SensorSwitchBase):
    def _draw_actuator(self, painter: QPainter, col: QColor):
        painter.setPen(QPen(col, 1.6))
        painter.setBrush(QBrush(QColor("#FFFFFF")))
        painter.drawRect(QRectF(-28, -7, 14, 14))
        painter.setFont(_px_font(8, True))
        painter.drawText(QRectF(-28, -7, 14, 14), Qt.AlignmentFlag.AlignCenter, "P")


class Thermostat(_SensorSwitchBase):
    def _draw_actuator(self, painter: QPainter, col: QColor):
        painter.setPen(QPen(col, 1.6))
        painter.setBrush(QBrush(QColor("#FFFFFF")))
        painter.drawRect(QRectF(-28, -7, 14, 14))
        painter.setFont(_px_font(8, True))
        painter.drawText(QRectF(-28, -7, 14, 14), Qt.AlignmentFlag.AlignCenter, "θ")


class LevelSwitch(_SensorSwitchBase):
    def _draw_actuator(self, painter: QPainter, col: QColor):
        painter.setPen(QPen(col, 1.6))
        painter.drawLine(-17, 0, -14, 0)
        painter.drawLine(-30, 0, -27, 0)
        painter.setBrush(QBrush(QColor("#FFFFFF")))
        painter.drawEllipse(QPointF(-22, 0), 5, 5)
        painter.setBrush(QBrush(QColor("#29B6F6") if self.active_state else QColor("#90CAF9")))
        painter.drawPie(QRectF(-27, -5, 10, 10), -180 * 16, 180 * 16)


AUTO_NUMBER_CLASSES = (
    CamSwitchI0D, CamSwitch0YD, TerminalBlock,
    Fuse1P, Breaker1P, Breaker2P, Breaker3P, Contactor3P, ThermalRelay3P,
    Motor3P, Motor3P_YD,
    PushButtonNO, PushButtonNC, PushButtonNONC,
    EmergencyStopNC, EmergencyStopNONC,
    SwitchNO, SwitchNC, SwitchNONC, Selector3Pos,
    LimitSwitchNO, LimitSwitchNC, LimitSwitchNONC,
    PressureSwitch, Thermostat, LevelSwitch,
    ContactorCoil, TimerCoilTON, TimerCoilTOF, PilotLamp, Buzzer
)


def _offer_label_sync(comp: ElectricalComponent, old_label: str, new_label: str, parent_widget):
    # Desactivado: al renombrar un elemento solo se modifica el elemento tocado.
    return


def _synced_double_click(self, event):
    if self.is_simulating:
        return
    view = self.scene().views()[0] if (self.scene() and self.scene().views()) else None
    old_label = self.label
    changed = False

    if isinstance(self, PilotLamp):
        colores = ["verde", "rojo", "amarillo", "azul"]
        idx = colores.index(self.lamp_color) if self.lamp_color in colores else 0
        col_sel, ok_c = QInputDialog.getItem(
            view, "Color de la Bombilla", "Selecciona el color del piloto:", colores, idx, False
        )
        if ok_c and col_sel and col_sel != self.lamp_color:
            if view and hasattr(view, "push_undo"):
                view.push_undo()
            self.lamp_color = col_sel
            changed = True

    if hasattr(self, "contact_mode"):
        opciones = ["NA (13-14)", "NC (11-12)"]
        idx = 1 if self.contact_mode == "NC" else 0
        modo_sel, ok_m = QInputDialog.getItem(
            view, "Tipo de Contacto", "Selecciona la configuración del contacto:", opciones, idx, False
        )
        if ok_m and modo_sel:
            new_mode = "NC" if modo_sel.startswith("NC") else "NO"
            if new_mode != self.contact_mode:
                if view and hasattr(view, "push_undo"):
                    view.push_undo()
                self.set_contact_mode(new_mode)
                changed = True

    if hasattr(self, "delay_sec"):
        new_label, ok = QInputDialog.getText(
            view, "Renombrar Temporizador", "Identificador (ej. -KT1):", text=self.label
        )
        val, ok2 = QInputDialog.getDouble(
            view, "Tiempo del Temporizador", "Segundos (TON/TOF):",
            value=float(self.delay_sec), min=0.5, max=3600.0, decimals=1
        )
        if (ok and new_label.strip()) or ok2:
            if not changed and view and hasattr(view, "push_undo"):
                view.push_undo()
            if ok and new_label.strip():
                clean = new_label.strip().upper()
                self.label = clean
                _offer_label_sync(self, old_label, clean, view)
            if ok2:
                self.delay_sec = val
                self.remaining_sec = val
            changed = True
    else:
        new_label, ok = QInputDialog.getText(
            view, "Renombrar Componente", "Identificador (ej. KM1, Q1, S1, F1):", text=self.label
        )
        if ok and new_label.strip():
            clean = new_label.strip().upper()
            if not changed and view and hasattr(view, "push_undo"):
                view.push_undo()
            self.label = clean
            _offer_label_sync(self, old_label, clean, view)
            changed = True

    if changed:
        self.update()
        if view:
            win = view.window()
            if hasattr(win, "mark_dirty"):
                win.mark_dirty()
            if hasattr(win, "refresh_properties_panel"):
                win.refresh_properties_panel()


ElectricalComponent.mouseDoubleClickEvent = _synced_double_click
