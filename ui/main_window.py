import os
import traceback
import unicodedata
from dataclasses import dataclass

from PyQt6.QtCore import Qt, QTimer, QRectF, QMarginsF, QSize, QPointF
from PyQt6.QtGui import (
    QAction, QPainter, QImage, QPageLayout, QPageSize, QPdfWriter,
    QKeySequence, QIcon, QPixmap, QPen, QColor, QBrush, QPolygonF, QFont
)
from PyQt6.QtWidgets import (
    QMainWindow, QStatusBar, QFileDialog, QMessageBox, QWidget,
    QVBoxLayout, QHBoxLayout, QGridLayout, QFormLayout, QPushButton,
    QToolButton, QLabel, QCheckBox, QButtonGroup, QDialog, QTextBrowser,
    QSizePolicy, QLineEdit, QScrollArea, QFrame, QTabWidget, QTabBar, QComboBox,
    QMenuBar, QSplitter, QSpinBox, QDoubleSpinBox, QPlainTextEdit,
    QInputDialog, QListWidget, QListWidgetItem, QGraphicsItem
)

from canvas.sheet import SchematicScene, SchematicView
from components.base import ElectricalComponent, Wire, FreeTextItem
from components.library import (
    PowerSupply1P, PowerSupply3P, PowerSupply3PN, GroundPE,
    Fuse1P, Breaker1P, Breaker3P, ThermalRelay3P,
    Contactor3P, ContactorCoil, Motor3P, Motor3P_YD,
    PushButtonNO, PushButtonNC, PushButtonNONC,
    EmergencyStopNC, EmergencyStopNONC,
    SwitchNO, SwitchNC, SwitchNONC,
    CamSwitchI0D, CamSwitch0YD,
    AuxContactNO, AuxContactNC, AuxContactNONC,
    AuxThermalNO, AuxThermalNC, AuxThermalNONC,
    TimerCoilTON, TimerCoilTOF,
    TimerContactTON_NO, TimerContactTON_NC, TimerContactTON_NONC,
    TimerContactTOF_NO, TimerContactTOF_NC, TimerContactTOF_NONC,
    PilotLamp, LimitSwitchNO, LimitSwitchNC, LimitSwitchNONC,
    TerminalBlock, Breaker2P, Buzzer, Selector3Pos,
    PressureSwitch, Thermostat, LevelSwitch, _offer_label_sync
)
from app_version import __version__
from engine.simulator import CircuitSimulator
from engine.diagnostics import analyze_scene, SHORT_CIRCUIT_CODES
from engine.storage import save_schematic, load_schematic


def _norm_text(s: str) -> str:
    nfkd = unicodedata.normalize("NFKD", s or "")
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch)).lower()


@dataclass
class SheetTab:
    container: QWidget
    scene: SchematicScene
    view: SchematicView
    simulator: CircuitSimulator
    base_title: str
    file_path: str = None
    dirty: bool = False


class MainWindow(QMainWindow):
    WIRE_OPTIONS = [
        ("Fase (L)", "WIRE_PHASE", "#8B4513"),
        ("Neutro (N)", "WIRE_NEUTRAL", "#0055CC"),
        ("Tierra (PE)", "WIRE_PE", "#16A34A"),
        ("Trifásico (3F)", "WIRE_3PHASE", "#7C2D12"),
    ]

    TEXT_COLORS = [
        ("Pizarra oscuro", "#1E293B"),
        ("Azul eléctrico", "#1D4ED8"),
        ("Rojo", "#DC2626"),
        ("Verde", "#15803D"),
        ("Ámbar", "#B45309"),
        ("Gris", "#475569"),
    ]

    def __init__(self):
        super().__init__()
        self.setWindowTitle("CADe Linx — Simulador de Automatismos Eléctricos")
        self.resize(1340, 820)
        self.setMinimumSize(860, 560)

        self._tab_counter = 0
        self._tabs_data = []
        self._active_sim_tab = None
        self._current_wire_tool = "WIRE_PHASE"
        self._active_tool_label = ""
        self._sidebar_view_mode = "grid"  # "grid" | "list"
        self._category_widgets = []
        self._symbol_buttons = []
        self._icon_cache = {}
        self._updating_props = False
        self._updating_controls = False
        self._diagnostics = ()
        self._diagnostics_signature = None
        self._simulation_fault_paused = False
        # Cámara anterior a la simulación: un diagnóstico puede abrir
        # un panel y/o centrar la vista; nunca debe alterar el encuadre
        # del alumno al volver a edición.
        self._simulation_view_center = None
        self._simulation_geometry_snapshot = None
        self._simulation_geometry_repairs = 0
        self._simulation_movability = {}

        self.sim_timer = QTimer(self)
        self.sim_timer.setInterval(100)
        self.sim_timer.timeout.connect(self.run_simulation_step)

        # 9 categorías / 41 componentes (33 actuales + 8 dobles NA+NC)
        self.categories = [
            ("Alimentación", "cat_power", [
                ("Alim. 1P", "Alimentación monofásica (L + N)", PowerSupply1P, "ln monofasica red"),
                ("Alim. 3P", "Alimentación trifásica (L1-L2-L3)", PowerSupply3P, "trifasica l1 l2 l3 red"),
                ("3P+N+PE", "Alimentación trifásica con neutro y tierra", PowerSupply3PN, "trifasica neutro tierra pe"),
                ("Tierra PE", "Toma de tierra de protección (PE)", GroundPE, "pe masa proteccion"),
            ]),
            ("Protecciones", "cat_protection", [
                ("Fusible 1P", "Fusible monopolar (F)", Fuse1P, "fuse proteccion cortocircuito"),
                ("Disyuntor 1P", "Magnetotérmico 1P (Q)", Breaker1P, "qf pia magnetotermico disyuntor"),
                ("Disyuntor 2P", "Magnetotérmico 2P (Q)", Breaker2P, "qf pia bipolar 2p monofasico magnetotermico disyuntor"),
                ("Disyuntor 3P", "Magnetotérmico 3P (Q)", Breaker3P, "qf pia trifasico magnetotermico disyuntor"),
                ("Relé térmico", "Relé térmico trifásico (F)", ThermalRelay3P, "f1 sobrecarga bimetallico"),
            ]),
            ("Contactores y motores", "cat_motors", [
                ("Contactor 3P", "Contactos principales contactor 3P (KM)", Contactor3P, "km potencia fuerza"),
                ("Bobina KM", "Bobina de contactor / relé (A1-A2)", ContactorCoil, "km bobina mando"),
                ("Motor 3~", "Motor trifásico de 3 bornes + PE (M)", Motor3P, "m1 u1 v1 w1"),
                ("Motor Y/Δ", "Motor trifásico 6 bornes estrella-triángulo", Motor3P_YD, "m1 yd estrella triangulo u2 v2 w2"),
            ]),
            ("Pulsadores y selectores", "cat_buttons", [
                ("Pulsador NA", "Pulsador normalmente abierto (13-14)", PushButtonNO, "s1 marcha na no"),
                ("Pulsador NC", "Pulsador normalmente cerrado (11-12)", PushButtonNC, "s0 paro nc"),
                ("Puls. NA+NC", "Pulsador doble NA+NC (13-14 / 21-22)", PushButtonNONC, "doble marcha paro nonc"),
                ("Emergencia", "Paro de emergencia seta NC (11-12)", EmergencyStopNC, "s_em seta enclavamiento"),
                ("Emerg. NC+NA", "Paro de emergencia doble NC+NA (11-12 / 23-24)", EmergencyStopNONC, "s_em seta doble nonc"),
                ("Interr. NA", "Interruptor mantenido NA (13-14)", SwitchNO, "palanca selector na no"),
                ("Interr. NC", "Interruptor mantenido NC (11-12)", SwitchNC, "palanca selector nc"),
                ("Interr. NA+NC", "Interruptor doble mantenido NA+NC (13-14 / 21-22)", SwitchNONC, "palanca selector doble nonc"),
                ("Selector 1-0-2", "Selector rotativo 3 posiciones Man-0-Aut (11-12-14)", Selector3Pos, "selector man aut 1-0-2 3 posiciones conmutador"),
                ("Levas I-0-D", "Conmutador rotativo inversor (I-0-D)", CamSwitchI0D, "selector inversion giro"),
                ("Levas 0-Y-Δ", "Conmutador estrella-triángulo (0-Y-Δ)", CamSwitch0YD, "selector estrella triangulo"),
            ]),
            ("Contactos auxiliares", "cat_contacts", [
                ("Aux. NA", "Contacto auxiliar NA de contactor (13-14)", AuxContactNO, "km1 no na"),
                ("Aux. NC", "Contacto auxiliar NC de contactor (21-22)", AuxContactNC, "km1 nc"),
                ("Aux. NA+NC", "Contacto auxiliar doble KM (13-14 / 21-22)", AuxContactNONC, "km1 doble nonc"),
                ("Térm. NA", "Contacto auxiliar térmico NA (97-98)", AuxThermalNO, "f1 termico no na alarma"),
                ("Térm. NC", "Contacto auxiliar térmico NC (95-96)", AuxThermalNC, "f1 termico nc disparo"),
                ("Térm. NC+NA", "Contacto térmico doble F (95-96 / 97-98)", AuxThermalNONC, "f1 termico doble nonc"),
            ]),
            ("Temporizadores", "cat_timers", [
                ("Bobina TON", "Temporizador retardo a la conexión (TON)", TimerCoilTON, "kt1 conexion retardo"),
                ("Bobina TOF", "Temporizador retardo a la desconexión (TOF)", TimerCoilTOF, "kt1 desconexion retardo"),
                ("TON NA", "Contacto TON NA (67-68)", TimerContactTON_NO, "kt1 temporizado conexion na no 67 68"),
                ("TON NC", "Contacto TON NC (55-56)", TimerContactTON_NC, "kt1 temporizado conexion nc 55 56"),
                ("TON NC+NA", "Contacto TON doble (55-56 / 67-68)", TimerContactTON_NONC, "kt1 temporizado conexion doble nonc"),
                ("TOF NA", "Contacto TOF NA (57-58)", TimerContactTOF_NO, "kt1 temporizado desconexion na no 57 58"),
                ("TOF NC", "Contacto TOF NC (65-66)", TimerContactTOF_NC, "kt1 temporizado desconexion nc 65 66"),
                ("TOF NC+NA", "Contacto TOF doble (65-66 / 57-58)", TimerContactTOF_NONC, "kt1 temporizado desconexion doble nonc"),
            ]),
            ("Señalización", "cat_lamps", [
                ("Piloto H", "Piloto luminoso configurable (H)", PilotLamp, "bombilla lampara verde rojo amarillo azul"),
                ("Zumbador H", "Zumbador / sirena acústica (X1-X2)", Buzzer, "zumbador sirena alarma acustica timbre h"),
            ]),
            ("Captadores y finales", "cat_limits", [
                ("Final NA", "Final de carrera NA (13-14)", LimitSwitchNO, "bg1 rodillo sensor na no"),
                ("Final NC", "Final de carrera NC (11-12)", LimitSwitchNC, "bg2 rodillo sensor nc"),
                ("Final NA+NC", "Final de carrera doble NA+NC (13-14 / 21-22)", LimitSwitchNONC, "bg1 rodillo sensor doble nonc"),
                ("Presostato", "Presostato configurable NA/NC (B)", PressureSwitch, "presostato presion sensor na nc configurable b"),
                ("Termostato", "Termostato configurable NA/NC (B)", Thermostat, "termostato temperatura sensor na nc configurable b"),
                ("Nivel / Boya", "Detector de nivel configurable NA/NC (B)", LevelSwitch, "boya nivel deposito sensor na nc configurable b"),
            ]),
            ("Conexiones", "cat_conn", [
                ("Borne X", "Borne de paso numerado (1-2)", TerminalBlock, "regleta bornera x"),
            ]),
        ]

        self._apply_global_style()
        self._build_actions()
        self._build_shell()
        self._build_statusbar()

        # Primera pestaña lista para dibujar
        self.add_new_tab("Esquema 1")
        self.update_status_message()
        self.update_zoom_label(100.0)
        self.refresh_properties_panel()

    # ==========================================
    # PROPIEDADES DE COMPATIBILIDAD CON PESTAÑA ACTIVA
    # ==========================================
    def current_tab(self):
        idx = self.tabs.currentIndex() if hasattr(self, "tabs") else -1
        if 0 <= idx < len(self._tabs_data):
            return self._tabs_data[idx]
        return None

    def current_view(self):
        tab = self.current_tab()
        return tab.view if tab else None

    def current_scene(self):
        tab = self.current_tab()
        return tab.scene if tab else None

    @property
    def scene(self):
        return self.current_scene()

    @property
    def view(self):
        return self.current_view()

    @property
    def simulator(self):
        tab = self.current_tab()
        return tab.simulator if tab else None

    # ==========================================
    # ESTILO VISUAL GLOBAL (QSS)
    # ==========================================
    def _apply_global_style(self):
        self.setStyleSheet("""
            QMainWindow {
                background-color: #F8FAFC;
                color: #0F172A;
            }
            QFrame#HeaderBar {
                background-color: #FFFFFF;
                border-bottom: 1px solid #E2E8F0;
            }
            QFrame#ActionBar {
                background-color: #FFFFFF;
                border-bottom: 1px solid #CBD5E1;
            }
            QMenuBar {
                background-color: transparent;
                color: #334155;
                font-size: 13px;
                border: none;
            }
            QMenuBar::item {
                background: transparent;
                padding: 5px 9px;
                border-radius: 5px;
            }
            QMenuBar::item:selected {
                background-color: #EFF6FF;
                color: #1D4ED8;
            }
            QMenu {
                background-color: #FFFFFF;
                color: #0F172A;
                border: 1px solid #CBD5E1;
                padding: 4px;
                font-size: 12px;
            }
            QMenu::item {
                padding: 6px 20px 6px 10px;
                border-radius: 4px;
            }
            QMenu::item:selected {
                background-color: #EFF6FF;
                color: #1D4ED8;
            }
            QMenu::separator {
                height: 1px;
                background: #E2E8F0;
                margin: 4px 6px;
            }
            QLabel#BadgeBeta {
                background-color: #F1F5F9;
                color: #64748B;
                border: 1px solid #E2E8F0;
                border-radius: 4px;
                padding: 3px 8px;
                font-size: 11px;
                font-weight: bold;
                letter-spacing: 0.5px;
            }
            QToolButton.barBtn {
                background-color: transparent;
                color: #1E293B;
                border: 1px solid transparent;
                border-radius: 6px;
                padding: 4px 7px;
                font-size: 12px;
                font-weight: 500;
            }
            QToolButton.barBtn:hover {
                background-color: #F1F5F9;
                border-color: #E2E8F0;
            }
            QToolButton.barBtn:checked {
                background-color: #EFF6FF;
                color: #1D4ED8;
                border: 1px solid #93C5FD;
            }
            QFrame#VDivider {
                color: #E2E8F0;
                background-color: #E2E8F0;
                max-width: 1px;
                margin: 4px 4px;
            }
            QPushButton#BtnSimular {
                background-color: #15803D;
                color: #FFFFFF;
                border: 1px solid #166534;
                border-radius: 6px;
                padding: 5px 14px;
                font-size: 12px;
                font-weight: bold;
            }
            QPushButton#BtnSimular:hover {
                background-color: #166534;
            }
            QPushButton#BtnSimular:disabled {
                background-color: #BBF7D0;
                color: #166534;
                border-color: #86EFAC;
            }
            QPushButton#BtnDetener {
                background-color: #FEF2F2;
                color: #DC2626;
                border: 1px solid #FECACA;
                border-radius: 6px;
                padding: 5px 14px;
                font-size: 12px;
                font-weight: bold;
            }
            QPushButton#BtnDetener:hover:!disabled {
                background-color: #DC2626;
                color: #FFFFFF;
                border-color: #B91C1C;
            }
            QPushButton#BtnDetener:disabled {
                background-color: #FFF5F5;
                color: #FCA5A5;
                border-color: #FEE2E2;
            }
            QFrame#SidePanel {
                background-color: #FFFFFF;
                border-right: 1px solid #E2E8F0;
            }
            QFrame#PropsPanel {
                background-color: #FFFFFF;
                border-left: 1px solid #E2E8F0;
            }
            QLineEdit#SearchInput {
                background-color: #F8FAFC;
                color: #0F172A;
                border: 1px solid #CBD5E1;
                border-radius: 6px;
                padding: 5px 8px;
                font-size: 12px;
            }
            QLineEdit#SearchInput:focus {
                background-color: #FFFFFF;
                border-color: #2563EB;
            }
            QScrollArea#SidebarScroll {
                background-color: #FFFFFF;
                border: none;
            }
            QToolButton#ViewToggleBtn {
                background-color: transparent;
                border: 1px solid transparent;
                border-radius: 5px;
                padding: 3px;
            }
            QToolButton#ViewToggleBtn:hover {
                background-color: #F1F5F9;
            }
            QToolButton#ViewToggleBtn:checked {
                background-color: #DBEAFE;
                border-color: #93C5FD;
            }
            QPushButton.catHeader {
                background-color: #FFFFFF;
                color: #1E293B;
                border: none;
                border-radius: 6px;
                text-align: left;
                padding: 7px 8px;
                font-size: 12px;
                font-weight: bold;
            }
            QPushButton.catHeader:hover {
                background-color: #F8FAFC;
            }
            QPushButton.catHeader[expanded="true"] {
                background-color: #EFF6FF;
                color: #1D4ED8;
            }
            QToolButton.symCard {
                background-color: #FFFFFF;
                color: #1E293B;
                border: 1px solid #E2E8F0;
                border-radius: 7px;
                padding: 4px 2px;
                font-size: 10px;
            }
            QToolButton.symCard:hover {
                background-color: #F8FAFC;
                border-color: #94A3B8;
            }
            QToolButton.symCard:checked {
                background-color: #EFF6FF;
                color: #1D4ED8;
                border: 2px solid #2563EB;
            }
            QToolButton.symRow {
                background-color: #FFFFFF;
                color: #1E293B;
                border: 1px solid transparent;
                border-radius: 6px;
                padding: 4px 6px;
                text-align: left;
                font-size: 11px;
            }
            QToolButton.symRow:hover {
                background-color: #F1F5F9;
            }
            QToolButton.symRow:checked {
                background-color: #EFF6FF;
                color: #1D4ED8;
                border: 1px solid #2563EB;
            }
            QTabWidget::pane {
                border: none;
                border-top: 1px solid #E2E8F0;
                background-color: #FFFFFF;
            }
            QTabBar {
                background-color: #F1F5F9;
            }
            QTabBar::tab {
                background-color: #F1F5F9;
                color: #475569;
                border: none;
                border-right: 1px solid #E2E8F0;
                border-bottom: 2px solid transparent;
                padding: 7px 14px;
                font-size: 12px;
                font-weight: 500;
            }
            QTabBar::tab:hover {
                background-color: #E2E8F0;
                color: #0F172A;
            }
            QTabBar::tab:selected {
                background-color: #FFFFFF;
                color: #1D4ED8;
                font-weight: bold;
                border-bottom: 2px solid #2563EB;
            }
            QComboBox {
                background-color: #FFFFFF;
                color: #1E293B;
                border: 1px solid #CBD5E1;
                border-radius: 5px;
                padding: 2px 8px;
                font-size: 12px;
            }
            QComboBox:hover {
                border-color: #94A3B8;
            }
            QComboBox QAbstractItemView {
                background-color: #FFFFFF;
                color: #0F172A;
                border: 1px solid #CBD5E1;
                selection-background-color: #EFF6FF;
                selection-color: #1D4ED8;
            }
            QLineEdit, QPlainTextEdit, QSpinBox, QDoubleSpinBox {
                background-color: #FFFFFF;
                color: #0F172A;
                border: 1px solid #CBD5E1;
                border-radius: 5px;
                padding: 3px 6px;
                font-size: 12px;
            }
            QLineEdit:focus, QPlainTextEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus {
                border-color: #2563EB;
            }
            QPushButton#PropApplyBtn {
                background-color: #2563EB;
                color: #FFFFFF;
                border: none;
                border-radius: 5px;
                padding: 5px 12px;
                font-size: 12px;
                font-weight: bold;
            }
            QPushButton#PropApplyBtn:hover {
                background-color: #1D4ED8;
            }
            QPushButton#PropSecondaryBtn {
                background-color: #F1F5F9;
                color: #1E293B;
                border: 1px solid #CBD5E1;
                border-radius: 5px;
                padding: 5px 10px;
                font-size: 12px;
            }
            QPushButton#PropSecondaryBtn:hover {
                background-color: #E2E8F0;
            }
            QStatusBar {
                background-color: #FFFFFF;
                color: #334155;
                border-top: 1px solid #E2E8F0;
                font-size: 12px;
            }
            QStatusBar::item {
                border: none;
            }
            QScrollBar:vertical {
                background: transparent;
                width: 8px;
                margin: 2px;
            }
            QScrollBar::handle:vertical {
                background: #CBD5E1;
                border-radius: 4px;
                min-height: 24px;
            }
            QScrollBar::handle:vertical:hover {
                background: #94A3B8;
            }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
                height: 0px;
            }
            QSplitter::handle {
                background-color: transparent;
                width: 2px;
            }
        """)

    # ==========================================
    # ICONOS VECTORIALES PROPIOS Y MINIATURAS
    # ==========================================
    def _make_brand_pixmap(self, size: int = 24) -> QPixmap:
        pm = QPixmap(size, size)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#1565C0"))
        r = size * 0.24
        p.drawRoundedRect(QRectF(0, 0, size, size), r, r)
        s = size / 24.0
        bolt = QPolygonF([
            QPointF(13.5 * s, 3.5 * s),
            QPointF(6.5 * s, 13.0 * s),
            QPointF(11.8 * s, 13.0 * s),
            QPointF(10.5 * s, 20.5 * s),
            QPointF(17.5 * s, 11.0 * s),
            QPointF(12.2 * s, 11.0 * s),
        ])
        p.setBrush(QColor("#FFD600"))
        p.drawPolygon(bolt)
        p.end()
        return pm

    def _make_ui_icon(self, kind: str, color: str = "#334155") -> QIcon:
        key = (kind, color)
        if key in self._icon_cache:
            return self._icon_cache[key]

        pm = QPixmap(20, 20)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = QPen(QColor(color), 1.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)

        if kind == "sidebar":
            p.drawRoundedRect(3, 4, 14, 12, 2, 2)
            p.drawLine(8, 4, 8, 16)
        elif kind == "new":
            p.drawRoundedRect(4, 2, 12, 16, 2, 2)
            p.drawLine(10, 7, 10, 13)
            p.drawLine(7, 10, 13, 10)
        elif kind == "open":
            p.drawPolygon(QPolygonF([
                QPointF(2.5, 5.5), QPointF(8.0, 5.5), QPointF(9.5, 7.5),
                QPointF(17.5, 7.5), QPointF(17.5, 15.5), QPointF(2.5, 15.5)
            ]))
        elif kind == "save":
            p.drawRoundedRect(3, 3, 14, 14, 2, 2)
            p.drawRect(6, 3, 7, 4)
            p.drawRect(5, 11, 10, 6)
        elif kind == "export":
            p.drawLine(10, 3, 10, 13)
            p.drawLine(QPointF(6.5, 9.5), QPointF(10, 13))
            p.drawLine(QPointF(13.5, 9.5), QPointF(10, 13))
            p.drawLine(4, 16, 16, 16)
        elif kind == "undo":
            p.drawArc(5, 7, 11, 8, 0, 160 * 16)
            p.drawLine(5, 10, 3, 7)
            p.drawLine(5, 10, 8, 7)
        elif kind == "redo":
            p.drawArc(4, 7, 11, 8, 20 * 16, 160 * 16)
            p.drawLine(15, 10, 12, 7)
            p.drawLine(15, 10, 17, 7)
        elif kind == "select":
            p.drawPolygon(QPolygonF([
                QPointF(5, 3), QPointF(5, 15), QPointF(8.5, 12),
                QPointF(11, 16.8), QPointF(13, 15.8), QPointF(10.5, 11), QPointF(15, 11)
            ]))
        elif kind == "wire":
            p.drawEllipse(3, 13, 4, 4)
            p.drawEllipse(13, 3, 4, 4)
            p.drawLine(7, 15, 10, 15)
            p.drawLine(10, 15, 10, 5)
            p.drawLine(10, 5, 13, 5)
        elif kind == "text":
            p.drawLine(5, 5, 15, 5)
            p.drawLine(10, 5, 10, 16)
            p.drawLine(QPointF(7.5, 16), QPointF(12.5, 16))
        elif kind == "trash":
            p.drawLine(4, 6, 16, 6)
            p.drawLine(QPointF(8, 3.5), QPointF(12, 3.5))
            p.drawRoundedRect(QRectF(5.5, 6, 9, 11), 1.5, 1.5)
            p.drawLine(QPointF(8.5, 9), QPointF(8.5, 14))
            p.drawLine(QPointF(11.5, 9), QPointF(11.5, 14))
        elif kind == "fit":
            p.drawLine(3, 7, 3, 3); p.drawLine(3, 3, 7, 3)
            p.drawLine(13, 3, 17, 3); p.drawLine(17, 3, 17, 7)
            p.drawLine(3, 13, 3, 17); p.drawLine(3, 17, 7, 17)
            p.drawLine(13, 17, 17, 17); p.drawLine(17, 17, 17, 13)
            p.drawRect(7, 7, 6, 6)
        elif kind == "guides":
            p.setPen(QPen(QColor(color), 1.4, Qt.PenStyle.DashLine))
            p.drawLine(10, 2, 10, 18)
            p.drawLine(2, 10, 18, 10)
            p.setPen(QPen(QColor(color), 1.6))
            p.drawEllipse(8, 8, 4, 4)
        elif kind == "props":
            p.drawLine(3, 6, 17, 6)
            p.drawLine(3, 14, 17, 14)
            p.setBrush(QColor("#FFFFFF"))
            p.drawEllipse(6, 4, 4, 4)
            p.drawEllipse(11, 12, 4, 4)
        elif kind == "view_grid":
            p.drawRoundedRect(3, 3, 6, 6, 1, 1)
            p.drawRoundedRect(11, 3, 6, 6, 1, 1)
            p.drawRoundedRect(3, 11, 6, 6, 1, 1)
            p.drawRoundedRect(11, 11, 6, 6, 1, 1)
        elif kind == "view_list":
            for y in (5, 10, 15):
                p.drawEllipse(3, y - 1, 2, 2)
                p.drawLine(8, y, 17, y)
        elif kind == "cat_power":
            p.drawPolygon(QPolygonF([
                QPointF(11.5, 2.5), QPointF(5.5, 11), QPointF(10, 11),
                QPointF(8.5, 17.5), QPointF(14.5, 9), QPointF(10, 9)
            ]))
        elif kind == "cat_protection":
            p.drawPolygon(QPolygonF([
                QPointF(10, 2.5), QPointF(16, 5), QPointF(15, 12),
                QPointF(10, 17.5), QPointF(5, 12), QPointF(4, 5)
            ]))
        elif kind == "cat_motors":
            p.drawEllipse(3, 3, 14, 14)
            p.drawLine(7, 13, 7, 7); p.drawLine(7, 7, 10, 11)
            p.drawLine(10, 11, 13, 7); p.drawLine(13, 7, 13, 13)
        elif kind == "cat_buttons":
            p.drawLine(5, 14, 5, 6)
            p.drawLine(5, 10, 11, 10)
            p.drawLine(11, 5, 11, 15)
            p.drawLine(11, 10, 16, 6)
        elif kind == "cat_contacts":
            p.drawLine(3, 10, 7, 10)
            p.drawLine(7, 10, 13, 5)
            p.drawLine(13, 10, 17, 10)
        elif kind == "cat_timers":
            p.drawEllipse(3, 3, 14, 14)
            p.drawLine(10, 6, 10, 10)
            p.drawLine(QPointF(10, 10), QPointF(13.5, 12))
        elif kind == "cat_lamps":
            p.drawEllipse(QRectF(3.5, 3.5, 13, 13))
            p.drawLine(QPointF(6.2, 6.2), QPointF(13.8, 13.8))
            p.drawLine(QPointF(6.2, 13.8), QPointF(13.8, 6.2))
        elif kind == "cat_limits":
            p.drawEllipse(3, 8, 4, 4)
            p.drawLine(7, 10, 11, 10)
            p.drawLine(11, 15, 15, 6)
            p.drawLine(15, 3, 15, 6)
        elif kind == "cat_conn":
            p.drawRect(6, 6, 8, 8)
            p.drawLine(10, 2, 10, 6)
            p.drawLine(10, 14, 10, 18)
        elif kind == "close_tab":
            p.setPen(QPen(QColor(color), 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(5, 5, 15, 15)
            p.drawLine(15, 5, 5, 15)

        p.end()
        icon = QIcon(pm)
        self._icon_cache[key] = icon
        return icon

    def _tight_symbol_rect(self, comp: ElectricalComponent) -> QRectF:
        xs = [-16.0, 16.0]
        ys = [-16.0, 16.0]
        for t in comp.terminals:
            xs.append(t.rel_pos.x())
            ys.append(t.rel_pos.y())
        min_x, max_x = min(xs), max(xs)
        min_y, max_y = min(ys), max(ys)

        name = comp.__class__.__name__
        if name in ("PowerSupply1P", "PowerSupply3P", "PowerSupply3PN"):
            min_y = min(min_y, -32.0)
        elif name == "Breaker1P":
            min_x = min(min_x, -28.0)
        elif name == "Breaker2P":
            min_x = min(min_x, -36.0)
        elif name == "Buzzer":
            max_x = max(max_x, 26.0)
        elif name in ("PressureSwitch", "Thermostat", "LevelSwitch"):
            min_x = min(min_x, -32.0)
        elif name in ("Breaker3P", "ThermalRelay3P"):
            min_x = min(min_x, -46.0)
        elif name == "Motor3P":
            max_x = max(max_x, 32.0)
            max_y = max(max_y, 32.0)
        elif name in (
            "PushButtonNO", "PushButtonNC", "SwitchNO", "SwitchNC",
            "LimitSwitchNO", "LimitSwitchNC", "EmergencyStopNC"
        ):
            min_x = min(min_x, -26.0)
        elif name in ("PushButtonNONC", "EmergencyStopNONC", "SwitchNONC", "LimitSwitchNONC"):
            min_x = min(min_x, -42.0)
            max_x = max(max_x, 30.0)
        elif name in ("AuxThermalNO", "AuxThermalNC"):
            min_x = min(min_x, -22.0)
        elif name in ("AuxThermalNONC", "TimerContactTON_NONC", "TimerContactTOF_NONC"):
            min_x = min(min_x, -38.0)
            max_x = max(max_x, 30.0)
        elif name in ("TimerContactTON_NO", "TimerContactTON_NC", "TimerContactTOF_NO", "TimerContactTOF_NC"):
            min_x = min(min_x, -24.0)
        elif name in ("TimerCoilTON", "TimerCoilTOF"):
            max_x = max(max_x, 58.0)
        elif name in ("CamSwitchI0D", "Selector3Pos"):
            min_x = min(min_x, -30.0)
            max_x = max(max_x, 30.0)
        elif name == "CamSwitch0YD":
            min_x = min(min_x, -58.0)
            max_x = max(max_x, 58.0)

        pad = 5.0
        return QRectF(min_x - pad, min_y - pad, (max_x - min_x) + 2 * pad, (max_y - min_y) + 2 * pad)

    def _make_symbol_icon(self, cls, w: int = 52, h: int = 40) -> QIcon:
        key = ("sym", cls.__name__, w, h)
        if key in self._icon_cache:
            return self._icon_cache[key]

        pm = QPixmap(w * 2, h * 2)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        p.scale(2.0, 2.0)

        comp = cls()
        comp._is_thumbnail = True
        br = self._tight_symbol_rect(comp)
        sc = min((w - 6.0) / max(br.width(), 1.0), (h - 4.0) / max(br.height(), 1.0))
        p.translate(w / 2.0, h / 2.0)
        p.scale(sc, sc)
        p.translate(-br.center().x(), -br.center().y())
        comp.paint(p, None, None)
        p.end()

        pm.setDevicePixelRatio(2.0)
        icon = QIcon(pm)
        self._icon_cache[key] = icon
        return icon

    # ==========================================
    # ACCIONES Y MENÚS
    # ==========================================
    def _build_actions(self):
        self.act_new = QAction("Nuevo esquema", self)
        self.act_new.setShortcut(QKeySequence.StandardKey.New)
        self.act_new.triggered.connect(self.new_project)

        self.act_open = QAction("Abrir (.cade)...", self)
        self.act_open.setShortcut(QKeySequence.StandardKey.Open)
        self.act_open.triggered.connect(self.open_project)

        self.act_save = QAction("Guardar", self)
        self.act_save.setShortcut(QKeySequence.StandardKey.Save)
        self.act_save.triggered.connect(self.save_project)

        self.act_save_as = QAction("Guardar como (.cade)...", self)
        self.act_save_as.setShortcut(QKeySequence.StandardKey.SaveAs)
        self.act_save_as.triggered.connect(self.save_project_as)

        self.act_export = QAction("Exportar a PDF / PNG / JPG...", self)
        self.act_export.triggered.connect(self.export_sheet)

        self.act_title_block = QAction("Editar cajetín del plano...", self)
        self.act_title_block.triggered.connect(self.edit_title_block)

        self.act_exit = QAction("Salir", self)
        self.act_exit.setShortcut(QKeySequence.StandardKey.Quit)
        self.act_exit.triggered.connect(self.close)

        self.act_undo = QAction("Deshacer", self)
        self.act_undo.setShortcut(QKeySequence.StandardKey.Undo)
        self.act_undo.triggered.connect(self.action_undo)

        self.act_redo = QAction("Rehacer", self)
        self.act_redo.setShortcut(QKeySequence.StandardKey.Redo)
        self.act_redo.triggered.connect(self.action_redo)

        self.act_copy = QAction("Copiar", self)
        self.act_copy.setShortcut(QKeySequence.StandardKey.Copy)
        self.act_copy.triggered.connect(self.action_copy)

        self.act_paste = QAction("Pegar", self)
        self.act_paste.setShortcut(QKeySequence.StandardKey.Paste)
        self.act_paste.triggered.connect(self.action_paste)

        self.act_delete = QAction("Borrar selección", self)
        self.act_delete.triggered.connect(self.action_delete)

        self.act_toggle_sidebar = QAction("Panel de componentes", self)
        self.act_toggle_sidebar.setCheckable(True)
        self.act_toggle_sidebar.setChecked(True)
        self.act_toggle_sidebar.toggled.connect(self._toggle_sidebar)

        self.act_toggle_props = QAction("Panel de propiedades", self)
        self.act_toggle_props.setCheckable(True)
        self.act_toggle_props.setChecked(False)
        self.act_toggle_props.toggled.connect(self._toggle_props_panel)

        self.act_toggle_guides = QAction("Líneas guía H/V", self)
        self.act_toggle_guides.setCheckable(True)
        self.act_toggle_guides.setChecked(True)
        self.act_toggle_guides.toggled.connect(self._toggle_guides)

        self.act_zoom_in = QAction("Acercar", self)
        self.act_zoom_in.triggered.connect(self.action_zoom_in)

        self.act_zoom_out = QAction("Alejar", self)
        self.act_zoom_out.triggered.connect(self.action_zoom_out)

        self.act_zoom_reset = QAction("Zoom 100 %", self)
        self.act_zoom_reset.triggered.connect(self.action_zoom_reset)

        self.act_fit = QAction("Adaptar hoja y encuadrar", self)
        self.act_fit.triggered.connect(self.action_fit)

        self.act_help = QAction("Manual de uso y Acerca de CADe Linx", self)
        self.act_help.setShortcut("F1")
        self.act_help.triggered.connect(self.show_help_dialog)

    def _make_vdivider(self) -> QFrame:
        div = QFrame()
        div.setObjectName("VDivider")
        div.setFrameShape(QFrame.Shape.VLine)
        div.setFixedHeight(22)
        return div

    def _make_bar_button(self, text: str, icon_kind: str, tooltip: str, checkable: bool = False) -> QToolButton:
        btn = QToolButton()
        btn.setProperty("class", "barBtn")
        btn.setIcon(self._make_ui_icon(icon_kind, "#334155"))
        btn.setIconSize(QSize(16, 16))
        if text:
            btn.setText(text)
            btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        else:
            btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        btn.setToolTip(tooltip)
        btn.setCheckable(checkable)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        return btn

    def _build_shell(self):
        root = QWidget(self)
        root_lay = QVBoxLayout(root)
        root_lay.setContentsMargins(0, 0, 0, 0)
        root_lay.setSpacing(0)

        # --- Fila 1: Logotipo + Menús + Insignia v2 ---
        header = QFrame()
        header.setObjectName("HeaderBar")
        header.setFixedHeight(44)
        h_lay = QHBoxLayout(header)
        h_lay.setContentsMargins(12, 0, 14, 0)
        h_lay.setSpacing(10)

        lbl_logo = QLabel()
        lbl_logo.setPixmap(self._make_brand_pixmap(24))
        h_lay.addWidget(lbl_logo)

        lbl_brand = QLabel('<span style="color:#0F172A; font-weight:800;">CADe</span> <span style="color:#1565C0; font-weight:800;">Linx</span>')
        lbl_brand.setStyleSheet("font-size: 16px;")
        h_lay.addWidget(lbl_brand)

        menubar = QMenuBar(header)
        menubar.setNativeMenuBar(False)
        m_file = menubar.addMenu("Archivo")
        m_file.addAction(self.act_new)
        m_file.addAction(self.act_open)
        m_file.addAction(self.act_save)
        m_file.addAction(self.act_save_as)
        m_file.addSeparator()
        m_file.addAction(self.act_export)
        m_file.addAction(self.act_title_block)
        m_file.addSeparator()
        m_file.addAction(self.act_exit)

        m_edit = menubar.addMenu("Edición")
        m_edit.addAction(self.act_undo)
        m_edit.addAction(self.act_redo)
        m_edit.addSeparator()
        m_edit.addAction(self.act_copy)
        m_edit.addAction(self.act_paste)
        m_edit.addAction(self.act_delete)

        m_view = menubar.addMenu("Ver")
        m_view.addAction(self.act_toggle_sidebar)
        m_view.addAction(self.act_toggle_props)
        m_view.addAction(self.act_toggle_guides)
        m_view.addSeparator()
        m_grid = m_view.addMenu("Rejilla")
        for label, mode in (("Puntos", "dots"), ("Líneas", "lines"), ("Oculta", "none")):
            act = QAction(label, self)
            act.triggered.connect(lambda checked, m=mode: self._set_grid_mode(m))
            m_grid.addAction(act)
        m_view.addSeparator()
        m_view.addAction(self.act_zoom_in)
        m_view.addAction(self.act_zoom_out)
        m_view.addAction(self.act_zoom_reset)
        m_view.addAction(self.act_fit)

        m_help = menubar.addMenu("Ayuda")
        m_help.addAction(self.act_help)

        h_lay.addWidget(menubar)
        h_lay.addStretch(1)

        badge = QLabel(f"v{__version__}")
        badge.setObjectName("BadgeBeta")
        h_lay.addWidget(badge)
        root_lay.addWidget(header)

        # --- Fila 2: Barra compacta de acciones y simulación ---
        abar = QFrame()
        abar.setObjectName("ActionBar")
        abar.setFixedHeight(44)
        a_lay = QHBoxLayout(abar)
        a_lay.setContentsMargins(10, 0, 14, 0)
        a_lay.setSpacing(4)

        self.btn_sidebar = self._make_bar_button("", "sidebar", "Mostrar u ocultar panel de componentes", checkable=True)
        self.btn_sidebar.setChecked(True)
        self.btn_sidebar.toggled.connect(self.act_toggle_sidebar.setChecked)
        self.act_toggle_sidebar.toggled.connect(self.btn_sidebar.setChecked)
        a_lay.addWidget(self.btn_sidebar)

        btn_new = self._make_bar_button("Nuevo", "new", "Nuevo esquema (Ctrl+N)")
        btn_new.clicked.connect(self.new_project)
        a_lay.addWidget(btn_new)

        btn_open = self._make_bar_button("", "open", "Abrir archivo .cade (Ctrl+O)")
        btn_open.clicked.connect(self.open_project)
        a_lay.addWidget(btn_open)

        btn_save = self._make_bar_button("Guardar", "save", "Guardar esquema (Ctrl+S)")
        btn_save.clicked.connect(self.save_project)
        a_lay.addWidget(btn_save)

        a_lay.addWidget(self._make_vdivider())

        btn_undo = self._make_bar_button("", "undo", "Deshacer (Ctrl+Z)")
        btn_undo.clicked.connect(self.action_undo)
        a_lay.addWidget(btn_undo)

        btn_redo = self._make_bar_button("", "redo", "Rehacer (Ctrl+Y)")
        btn_redo.clicked.connect(self.action_redo)
        a_lay.addWidget(btn_redo)

        a_lay.addWidget(self._make_vdivider())

        self.btn_tool_select = self._make_bar_button("Seleccionar", "select", "Seleccionar y mover (Esc)", checkable=True)
        self.btn_tool_select.setChecked(True)
        self.btn_tool_select.clicked.connect(self.reset_tool_selection)
        a_lay.addWidget(self.btn_tool_select)

        self.btn_tool_cable = self._make_bar_button("Cable", "wire", "Trazar cableado", checkable=True)
        self.btn_tool_cable.clicked.connect(self._activate_wire_tool)
        a_lay.addWidget(self.btn_tool_cable)

        self.combo_wire_type = QComboBox()
        for label, code, _hex in self.WIRE_OPTIONS:
            pm = QPixmap(10, 10)
            pm.fill(QColor(_hex))
            self.combo_wire_type.addItem(QIcon(pm), label, code)
        self.combo_wire_type.setFixedHeight(26)
        self.combo_wire_type.setToolTip("Tipo de conductor")
        self.combo_wire_type.currentIndexChanged.connect(self._on_wire_type_changed)
        self.combo_wire_type.setVisible(False)
        a_lay.addWidget(self.combo_wire_type)

        self.btn_tool_text = self._make_bar_button("", "text", "Insertar texto libre", checkable=True)
        self.btn_tool_text.clicked.connect(self._activate_text_tool)
        a_lay.addWidget(self.btn_tool_text)

        self.btn_tool_delete = self._make_bar_button("", "trash", "Borrar elementos al hacer clic", checkable=True)
        self.btn_tool_delete.clicked.connect(self._activate_delete_tool)
        a_lay.addWidget(self.btn_tool_delete)

        a_lay.addWidget(self._make_vdivider())

        btn_fit = self._make_bar_button("", "fit", "Adaptar hoja al contenido y encuadrar")
        btn_fit.clicked.connect(self.action_fit)
        a_lay.addWidget(btn_fit)

        self.btn_guides = self._make_bar_button("Guía H/V", "guides", "Mostrar líneas guía horizontal y vertical", checkable=True)
        self.btn_guides.setChecked(True)
        self.btn_guides.toggled.connect(self.act_toggle_guides.setChecked)
        self.act_toggle_guides.toggled.connect(self.btn_guides.setChecked)
        a_lay.addWidget(self.btn_guides)

        self.btn_props = self._make_bar_button("Propiedades", "props", "Mostrar u ocultar panel de propiedades", checkable=True)
        self.btn_props.setChecked(False)
        self.btn_props.toggled.connect(self.act_toggle_props.setChecked)
        self.act_toggle_props.toggled.connect(self.btn_props.setChecked)
        a_lay.addWidget(self.btn_props)

        a_lay.addStretch(1)

        self.btn_diagnostics = QPushButton("⛔ Cortocircuitos")
        self.btn_diagnostics.setToolTip(
            "Mostrar u ocultar avisos de cortocircuito"
        )
        self.btn_diagnostics.setVisible(False)
        self.btn_diagnostics.clicked.connect(
            lambda: self.diagnostic_panel.setVisible(
                not self.diagnostic_panel.isVisible()
            )
        )
        a_lay.addWidget(self.btn_diagnostics)

        self.btn_sim = QPushButton("▶  Simular")
        self.btn_sim.setObjectName("BtnSimular")
        self.btn_sim.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_sim.clicked.connect(self.start_simulation)
        a_lay.addWidget(self.btn_sim)

        self.btn_stop = QPushButton("■  Detener")
        self.btn_stop.setObjectName("BtnDetener")
        self.btn_stop.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_stop.setEnabled(False)
        self.btn_stop.clicked.connect(self.stop_simulation)
        a_lay.addWidget(self.btn_stop)

        root_lay.addWidget(abar)

        # --- Área principal: Panel lateral | Pestañas | Panel propiedades ---
        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.setChildrenCollapsible(False)

        self.side_panel = self._build_sidebar()
        self.splitter.addWidget(self.side_panel)

        self.tabs = QTabWidget()
        self.tabs.setTabsClosable(False)
        self.tabs.setDocumentMode(True)
        self.tabs.currentChanged.connect(self._on_tab_changed)
        self.tabs.tabCloseRequested.connect(self._close_tab_at)
        self.tabs.tabBarDoubleClicked.connect(self._rename_tab)

        btn_add_tab = QToolButton()
        btn_add_tab.setText("+")
        btn_add_tab.setToolTip("Nuevo esquema en otra pestaña")
        btn_add_tab.setStyleSheet("""
            QToolButton {
                background: transparent; color: #334155;
                font-size: 16px; font-weight: bold;
                border: none; padding: 2px 10px;
            }
            QToolButton:hover { color: #1D4ED8; background: #E2E8F0; border-radius: 4px; }
        """)
        btn_add_tab.clicked.connect(lambda: self.add_new_tab())
        self.tabs.setCornerWidget(btn_add_tab, Qt.Corner.TopRightCorner)

        self.splitter.addWidget(self.tabs)

        self.props_panel = self._build_properties_panel()
        self.props_panel.setVisible(False)
        self.splitter.addWidget(self.props_panel)

        self.splitter.setStretchFactor(0, 0)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setStretchFactor(2, 0)
        self.splitter.setSizes([258, 980, 240])

        root_lay.addWidget(self.splitter, 1)
        root_lay.addWidget(self._build_diagnostics_panel())
        self.setCentralWidget(root)

    def _build_diagnostics_panel(self):
        """Avisos exclusivos de cortocircuito, sin evaluar el trabajo del alumno."""
        self.diagnostic_panel = QFrame()
        self.diagnostic_panel.setObjectName("DiagnosticPanel")
        self.diagnostic_panel.setStyleSheet(
            "QFrame#DiagnosticPanel { background: #FFF7ED; "
            "border-top: 1px solid #F59E0B; }"
        )
        self.diagnostic_panel.setMaximumHeight(155)
        self.diagnostic_panel.setVisible(False)
        layout = QVBoxLayout(self.diagnostic_panel)
        layout.setContentsMargins(12, 4, 12, 7)
        layout.setSpacing(3)

        bar = QHBoxLayout()
        self.lbl_diagnostics = QLabel("Cortocircuitos detectados")
        self.lbl_diagnostics.setStyleSheet(
            "font-size: 12px; font-weight: bold; color: #92400E;"
        )
        bar.addWidget(self.lbl_diagnostics)
        bar.addStretch(1)
        hint = QLabel("Pulsa un cortocircuito para localizarlo")
        hint.setStyleSheet("color: #6B7280; font-size: 11px;")
        bar.addWidget(hint)
        close = QToolButton()
        close.setText("✕")
        close.setToolTip("Ocultar cortocircuitos (se conservan hasta detener)")
        close.clicked.connect(self.diagnostic_panel.hide)
        bar.addWidget(close)
        layout.addLayout(bar)

        self.diagnostics_list = QListWidget()
        self.diagnostics_list.setStyleSheet(
            "QListWidget { background: #FFFBEB; color: #1F2937; "
            "border: 1px solid #FDE68A; border-radius: 3px; "
            "font-size: 12px; }"
        )
        self.diagnostics_list.setMaximumHeight(103)
        self.diagnostics_list.currentRowChanged.connect(
            self._select_diagnostic
        )
        # La primera fila se selecciona automáticamente. Eso solo debe
        # resaltar: centrar la cámara requiere una pulsación REAL del alumno.
        self.diagnostics_list.itemClicked.connect(
            self._navigate_diagnostic
        )
        layout.addWidget(self.diagnostics_list)
        return self.diagnostic_panel

    def _clear_diagnostic_highlights(self):
        tab = self._active_sim_tab or self.current_tab()
        if not tab:
            return
        for item in tab.scene.items():
            if isinstance(item, (Wire, ElectricalComponent)):
                if getattr(item, "diagnostic_level", None) is not None:
                    item.diagnostic_level = None
                    item.update()

    def _select_diagnostic(self, index):
        self._clear_diagnostic_highlights()
        if index < 0 or index >= len(self._diagnostics):
            return
        issue = self._diagnostics[index]
        level = issue.severity if issue.severity in ("error", "warning") else "warning"
        for item in (*issue.wires, *issue.components):
            if item.scene() is None:
                continue
            item.diagnostic_level = level
            item.update()
    def _navigate_diagnostic(self, item):
        """Localizar una avería únicamente si el alumno pulsa su aviso."""
        if item is None or self._active_sim_tab is None:
            return
        index = self.diagnostics_list.row(item)
        if 0 <= index < len(self._diagnostics):
            point = self._diagnostics[index].point
            if point is not None:
                self._active_sim_tab.view.centerOn(QPointF(*point))

    def _render_diagnostics(self, diagnostics):
        signature = tuple(
            (d.code, d.severity, d.title, d.detail, d.point)
            for d in diagnostics
        )
        if signature == self._diagnostics_signature:
            return
        self._diagnostics_signature = signature
        self._diagnostics = tuple(diagnostics)
        self._clear_diagnostic_highlights()
        self.diagnostics_list.blockSignals(True)
        self.diagnostics_list.clear()
        for issue in diagnostics[:40]:
            symbol = {
                "error": "⛔", "warning": "⚠", "info": "ℹ",
            }[issue.severity]
            row = QListWidgetItem(f"{symbol} {issue.title} — {issue.detail}")
            row.setToolTip(issue.detail)
            self.diagnostics_list.addItem(row)
        self.diagnostics_list.blockSignals(False)
        self.lbl_diagnostics.setText(
            f"Cortocircuitos detectados: {len(diagnostics)}"
        )
        self.diagnostic_panel.setVisible(bool(diagnostics))
        self.btn_diagnostics.setVisible(bool(diagnostics))
        self.btn_diagnostics.setText(
            f"⛔ Cortocircuitos ({len(diagnostics)})"
        )
        if diagnostics:
            self.diagnostics_list.setCurrentRow(0)

    # ==========================================
    # PANEL LATERAL DE COMPONENTES (ACORDEÓN)
    # ==========================================
    def _build_sidebar(self) -> QFrame:
        panel = QFrame()
        panel.setObjectName("SidePanel")
        panel.setMinimumWidth(220)
        panel.setMaximumWidth(340)

        lay = QVBoxLayout(panel)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        # Cabecera: Componentes + toggles cuadrícula/lista
        top = QWidget()
        t_lay = QHBoxLayout(top)
        t_lay.setContentsMargins(12, 10, 10, 6)
        lbl = QLabel("Componentes")
        lbl.setStyleSheet("font-size: 13px; font-weight: bold; color: #0F172A;")
        t_lay.addWidget(lbl)
        t_lay.addStretch(1)

        self.btn_mode_grid = QToolButton()
        self.btn_mode_grid.setObjectName("ViewToggleBtn")
        self.btn_mode_grid.setIcon(self._make_ui_icon("view_grid", "#1D4ED8"))
        self.btn_mode_grid.setCheckable(True)
        self.btn_mode_grid.setChecked(True)
        self.btn_mode_grid.setToolTip("Vista en cuadrícula")
        self.btn_mode_grid.clicked.connect(lambda: self._set_sidebar_view_mode("grid"))
        t_lay.addWidget(self.btn_mode_grid)

        self.btn_mode_list = QToolButton()
        self.btn_mode_list.setObjectName("ViewToggleBtn")
        self.btn_mode_list.setIcon(self._make_ui_icon("view_list", "#64748B"))
        self.btn_mode_list.setCheckable(True)
        self.btn_mode_list.setToolTip("Vista en lista")
        self.btn_mode_list.clicked.connect(lambda: self._set_sidebar_view_mode("list"))
        t_lay.addWidget(self.btn_mode_list)
        lay.addWidget(top)

        # Buscador
        search_wrap = QWidget()
        s_lay = QHBoxLayout(search_wrap)
        s_lay.setContentsMargins(12, 2, 12, 8)
        self.search_input = QLineEdit()
        self.search_input.setObjectName("SearchInput")
        self.search_input.setPlaceholderText("Buscar componente...")
        self.search_input.setClearButtonEnabled(True)
        self.search_input.textChanged.connect(self._filter_components)
        s_lay.addWidget(self.search_input)
        lay.addWidget(search_wrap)

        # Scroll con categorías tipo acordeón
        scroll = QScrollArea()
        scroll.setObjectName("SidebarScroll")
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        self.accordion_host = QWidget()
        self.accordion_host.setStyleSheet("background: #FFFFFF;")
        self.accordion_layout = QVBoxLayout(self.accordion_host)
        self.accordion_layout.setContentsMargins(8, 2, 8, 8)
        self.accordion_layout.setSpacing(3)

        self.sym_group = QButtonGroup(self)
        self.sym_group.setExclusive(True)

        self._populate_accordion()
        self.accordion_layout.addStretch(1)
        scroll.setWidget(self.accordion_host)
        lay.addWidget(scroll, 1)

        footer = QLabel("Automatismos eléctricos")
        footer.setStyleSheet("""
            background: #FFFFFF;
            color: #64748B;
            font-size: 11px;
            padding: 8px 12px;
            border-top: 1px solid #E2E8F0;
        """)
        lay.addWidget(footer)
        return panel

    def _populate_accordion(self):
        for cat_idx, (cat_name, cat_icon, items) in enumerate(self.categories):
            wrap = QWidget()
            w_lay = QVBoxLayout(wrap)
            w_lay.setContentsMargins(0, 0, 0, 0)
            w_lay.setSpacing(2)

            initially_open = (cat_idx == 0)

            hdr = QPushButton()
            hdr.setProperty("class", "catHeader")
            hdr.setProperty("expanded", initially_open)
            hdr.setCursor(Qt.CursorShape.PointingHandCursor)

            h_inner = QHBoxLayout(hdr)
            h_inner.setContentsMargins(8, 5, 8, 5)
            h_inner.setSpacing(7)

            lbl_ico = QLabel()
            lbl_ico.setPixmap(self._make_ui_icon(cat_icon, "#1D4ED8" if initially_open else "#475569").pixmap(16, 16))
            lbl_ico.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            h_inner.addWidget(lbl_ico)

            lbl_txt = QLabel(cat_name)
            lbl_txt.setStyleSheet(f"font-size: 12px; font-weight: 600; color: {'#1D4ED8' if initially_open else '#1E293B'}; background: transparent;")
            lbl_txt.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            h_inner.addWidget(lbl_txt, 1)

            lbl_cnt = QLabel(str(len(items)))
            lbl_cnt.setStyleSheet("font-size: 11px; color: #94A3B8; background: transparent;")
            lbl_cnt.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            h_inner.addWidget(lbl_cnt)

            lbl_arr = QLabel("⌄" if initially_open else "›")
            lbl_arr.setStyleSheet(f"font-size: 14px; font-weight: bold; color: {'#1D4ED8' if initially_open else '#94A3B8'}; background: transparent;")
            lbl_arr.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            h_inner.addWidget(lbl_arr)

            body = QWidget()
            body.setVisible(initially_open)
            body_lay = QGridLayout(body)
            body_lay.setContentsMargins(2, 4, 2, 6)
            body_lay.setHorizontalSpacing(5)
            body_lay.setVerticalSpacing(5)

            item_entries = []
            for short_name, tooltip, cls, keywords in items:
                btn = QToolButton()
                btn.setCheckable(True)
                btn.setToolTip(tooltip)
                btn.setCursor(Qt.CursorShape.PointingHandCursor)
                btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
                btn.clicked.connect(lambda checked, c=cls, n=short_name: self._select_symbol(c, n))
                self.sym_group.addButton(btn)
                self._symbol_buttons.append((btn, cls))

                search_blob = _norm_text(f"{short_name} {tooltip} {cat_name} {cls.__name__} {keywords}")
                item_entries.append({
                    "btn": btn,
                    "short": short_name,
                    "tooltip": tooltip,
                    "cls": cls,
                    "blob": search_blob,
                })

            cat_info = {
                "wrap": wrap,
                "hdr": hdr,
                "body": body,
                "grid": body_lay,
                "ico": lbl_ico,
                "txt": lbl_txt,
                "cnt": lbl_cnt,
                "arr": lbl_arr,
                "icon_kind": cat_icon,
                "expanded": initially_open,
                "entries": item_entries,
            }
            hdr.clicked.connect(lambda checked, ci=cat_info: self._toggle_category(ci))

            self._relayout_category(cat_info, item_entries)
            w_lay.addWidget(hdr)
            w_lay.addWidget(body)
            self.accordion_layout.addWidget(wrap)
            self._category_widgets.append(cat_info)

    def _relayout_category(self, cat_info: dict, visible_entries: list):
        grid = cat_info["grid"]
        while grid.count():
            grid.takeAt(0)

        for entry in cat_info["entries"]:
            entry["btn"].setVisible(False)

        mode = self._sidebar_view_mode
        cols = 3 if mode == "grid" else 1
        for i, entry in enumerate(visible_entries):
            btn = entry["btn"]
            if mode == "grid":
                btn.setProperty("class", "symCard")
                btn.setText(entry["short"])
                btn.setIcon(self._make_symbol_icon(entry["cls"], 50, 36))
                btn.setIconSize(QSize(50, 36))
                btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
                btn.setFixedHeight(68)
            else:
                btn.setProperty("class", "symRow")
                btn.setText(f"  {entry['tooltip']}")
                btn.setIcon(self._make_symbol_icon(entry["cls"], 28, 22))
                btn.setIconSize(QSize(28, 22))
                btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
                btn.setFixedHeight(32)
            btn.style().unpolish(btn)
            btn.style().polish(btn)
            btn.setVisible(True)
            grid.addWidget(btn, i // cols, i % cols)

        for col in range(3):
            grid.setColumnStretch(col, 1 if col < cols else 0)

    def _apply_category_header_style(self, cat_info: dict, expanded: bool):
        cat_info["hdr"].setProperty("expanded", expanded)
        cat_info["hdr"].style().unpolish(cat_info["hdr"])
        cat_info["hdr"].style().polish(cat_info["hdr"])
        color = "#1D4ED8" if expanded else "#1E293B"
        ico_col = "#1D4ED8" if expanded else "#475569"
        arr_col = "#1D4ED8" if expanded else "#94A3B8"
        cat_info["ico"].setPixmap(self._make_ui_icon(cat_info["icon_kind"], ico_col).pixmap(16, 16))
        cat_info["txt"].setStyleSheet(f"font-size: 12px; font-weight: 600; color: {color}; background: transparent;")
        cat_info["arr"].setText("⌄" if expanded else "›")
        cat_info["arr"].setStyleSheet(f"font-size: 14px; font-weight: bold; color: {arr_col}; background: transparent;")

    def _toggle_category(self, cat_info: dict):
        new_state = not cat_info["expanded"]
        cat_info["expanded"] = new_state
        if not self.search_input.text().strip():
            cat_info["body"].setVisible(new_state)
            self._apply_category_header_style(cat_info, new_state)

    def _set_sidebar_view_mode(self, mode: str):
        if mode == self._sidebar_view_mode:
            return
        self._sidebar_view_mode = mode
        self.btn_mode_grid.setChecked(mode == "grid")
        self.btn_mode_list.setChecked(mode == "list")
        self.btn_mode_grid.setIcon(self._make_ui_icon("view_grid", "#1D4ED8" if mode == "grid" else "#64748B"))
        self.btn_mode_list.setIcon(self._make_ui_icon("view_list", "#1D4ED8" if mode == "list" else "#64748B"))
        self._filter_components(self.search_input.text())

    def _filter_components(self, raw_query: str):
        q = _norm_text(raw_query.strip())
        for cat_info in self._category_widgets:
            if not q:
                visible = cat_info["entries"]
                cat_info["wrap"].setVisible(True)
                cat_info["cnt"].setText(str(len(visible)))
                self._relayout_category(cat_info, visible)
                cat_info["body"].setVisible(cat_info["expanded"])
                self._apply_category_header_style(cat_info, cat_info["expanded"])
            else:
                visible = [e for e in cat_info["entries"] if q in e["blob"]]
                has_match = len(visible) > 0
                cat_info["wrap"].setVisible(has_match)
                if has_match:
                    cat_info["cnt"].setText(str(len(visible)))
                    self._relayout_category(cat_info, visible)
                    cat_info["body"].setVisible(True)
                    self._apply_category_header_style(cat_info, True)

    # ==========================================
    # PANEL DERECHO DE PROPIEDADES (PLEGABLE)
    # ==========================================
    def _build_properties_panel(self) -> QFrame:
        panel = QFrame()
        panel.setObjectName("PropsPanel")
        panel.setMinimumWidth(220)
        panel.setMaximumWidth(300)

        lay = QVBoxLayout(panel)
        lay.setContentsMargins(12, 10, 12, 12)
        lay.setSpacing(10)

        hdr = QHBoxLayout()
        title = QLabel("Propiedades")
        title.setStyleSheet("font-size: 13px; font-weight: bold; color: #0F172A;")
        hdr.addWidget(title)
        hdr.addStretch(1)
        btn_close = QToolButton()
        btn_close.setText("✕")
        btn_close.setStyleSheet("border: none; color: #64748B; font-size: 12px; padding: 2px 4px;")
        btn_close.clicked.connect(lambda: self.act_toggle_props.setChecked(False))
        hdr.addWidget(btn_close)
        lay.addLayout(hdr)

        self.lbl_prop_info = QLabel("Selecciona un elemento en el esquema para editar sus propiedades.")
        self.lbl_prop_info.setWordWrap(True)
        self.lbl_prop_info.setStyleSheet("font-size: 12px; color: #64748B; padding: 6px 0;")
        lay.addWidget(self.lbl_prop_info)

        # Sección Componente
        self.grp_prop_comp = QWidget()
        fc = QFormLayout(self.grp_prop_comp)
        fc.setContentsMargins(0, 0, 0, 0)
        fc.setSpacing(8)
        self.prop_comp_type = QLabel("-")
        self.prop_comp_type.setStyleSheet("color: #334155; font-weight: 600; font-size: 11px;")
        self.prop_comp_label = QLineEdit()
        self.prop_comp_pos = QLabel("-")
        self.prop_comp_pos.setStyleSheet("color: #64748B; font-family: monospace; font-size: 11px;")
        self.lbl_prop_voltage = QLabel("Tensión bobina (V):")
        self.prop_comp_voltage = QDoubleSpinBox()
        self.prop_comp_voltage.setRange(1.0, 1000.0)
        self.prop_comp_voltage.setDecimals(1)
        self.prop_comp_voltage.setSingleStep(1.0)
        self.lbl_prop_delay = QLabel("Retardo (s):")
        self.prop_comp_delay = QDoubleSpinBox()
        self.prop_comp_delay.setRange(0.5, 3600.0)
        self.prop_comp_delay.setSingleStep(0.5)
        self.prop_comp_delay.setDecimals(1)
        self.lbl_prop_lamp = QLabel("Color piloto:")
        self.prop_comp_lamp = QComboBox()
        self.prop_comp_lamp.addItems(["verde", "rojo", "amarillo", "azul"])
        btn_apply_comp = QPushButton("Aplicar cambios")
        btn_apply_comp.setObjectName("PropApplyBtn")
        btn_apply_comp.clicked.connect(self._apply_comp_props)

        fc.addRow("Tipo:", self.prop_comp_type)
        fc.addRow("Etiqueta:", self.prop_comp_label)
        fc.addRow("Posición:", self.prop_comp_pos)
        fc.addRow(self.lbl_prop_voltage, self.prop_comp_voltage)
        fc.addRow(self.lbl_prop_delay, self.prop_comp_delay)
        fc.addRow(self.lbl_prop_lamp, self.prop_comp_lamp)
        self.lbl_prop_mode = QLabel("Contacto:")
        self.prop_comp_mode = QComboBox()
        self.prop_comp_mode.addItem("NA (13-14)", "NO")
        self.prop_comp_mode.addItem("NC (11-12)", "NC")
        self.prop_comp_mode.currentIndexChanged.connect(self._apply_comp_props)
        fc.addRow(self.lbl_prop_mode, self.prop_comp_mode)
        fc.addRow(btn_apply_comp)
        lay.addWidget(self.grp_prop_comp)

        # Sección Cable
        self.grp_prop_wire = QWidget()
        fw = QFormLayout(self.grp_prop_wire)
        fw.setContentsMargins(0, 0, 0, 0)
        fw.setSpacing(8)
        self.prop_wire_type = QLabel("-")
        self.prop_wire_label = QLineEdit()
        self.prop_wire_label.setPlaceholderText("Ej. 1, L1, N")
        btn_apply_wire = QPushButton("Aplicar cambios")
        btn_apply_wire.setObjectName("PropApplyBtn")
        btn_apply_wire.clicked.connect(self._apply_wire_props)
        fw.addRow("Conductor:", self.prop_wire_type)
        fw.addRow("Numeración:", self.prop_wire_label)
        fw.addRow(btn_apply_wire)
        lay.addWidget(self.grp_prop_wire)

        # Sección Texto libre
        self.grp_prop_text = QWidget()
        ft = QFormLayout(self.grp_prop_text)
        ft.setContentsMargins(0, 0, 0, 0)
        ft.setSpacing(8)
        self.prop_text_body = QPlainTextEdit()
        self.prop_text_body.setFixedHeight(74)
        self.prop_text_size = QSpinBox()
        self.prop_text_size.setRange(8, 48)
        self.prop_text_bold = QCheckBox("Negrita")
        self.prop_text_color = QComboBox()
        for cname, chex in self.TEXT_COLORS:
            self.prop_text_color.addItem(cname, chex)
        btn_apply_text = QPushButton("Aplicar cambios")
        btn_apply_text.setObjectName("PropApplyBtn")
        btn_apply_text.clicked.connect(self._apply_text_props)
        ft.addRow("Texto:", self.prop_text_body)
        ft.addRow("Tamaño:", self.prop_text_size)
        ft.addRow("", self.prop_text_bold)
        ft.addRow("Color:", self.prop_text_color)
        ft.addRow(btn_apply_text)
        lay.addWidget(self.grp_prop_text)

        lay.addStretch(1)

        btn_tb = QPushButton("Editar cajetín del plano...")
        btn_tb.setObjectName("PropSecondaryBtn")
        btn_tb.clicked.connect(self.edit_title_block)
        lay.addWidget(btn_tb)

        self._hide_prop_groups()
        return panel

    def _hide_prop_groups(self):
        self.grp_prop_comp.setVisible(False)
        self.grp_prop_wire.setVisible(False)
        self.grp_prop_text.setVisible(False)

    def refresh_properties_panel(self):
        if not hasattr(self, "props_panel"):
            return
        self._updating_props = True
        try:
            self._hide_prop_groups()
            sc = self.current_scene()
            if not sc:
                self.lbl_prop_info.setText("Sin esquema activo.")
                self.lbl_prop_info.setVisible(True)
                return

            sel = [it for it in sc.selectedItems() if not getattr(it, "_is_ghost", False)]
            sim_on = self._active_sim_tab is not None
            self.grp_prop_comp.setEnabled(not sim_on)
            self.grp_prop_wire.setEnabled(not sim_on)
            self.grp_prop_text.setEnabled(not sim_on)

            if len(sel) == 0:
                self.lbl_prop_info.setText("Selecciona un componente, cable o texto para editar sus propiedades.")
                self.lbl_prop_info.setVisible(True)
            elif len(sel) > 1:
                self.lbl_prop_info.setText(f"{len(sel)} elementos seleccionados.\nSelecciona uno solo para editarlo.")
                self.lbl_prop_info.setVisible(True)
            else:
                it = sel[0]
                self.lbl_prop_info.setVisible(False)
                if isinstance(it, ElectricalComponent):
                    self.grp_prop_comp.setVisible(True)
                    self.prop_comp_type.setText(it.__class__.__name__)
                    self.prop_comp_label.setText(it.label)
                    self.prop_comp_pos.setText(f"X {int(it.pos().x())}  Y {int(it.pos().y())}")
                    has_voltage = isinstance(it, ContactorCoil)
                    self.lbl_prop_voltage.setVisible(has_voltage)
                    self.prop_comp_voltage.setVisible(has_voltage)
                    if has_voltage:
                        self.prop_comp_voltage.setValue(
                            float(it.nominal_voltage)
                        )
                    has_delay = hasattr(it, "delay_sec")
                    self.lbl_prop_delay.setVisible(has_delay)
                    self.prop_comp_delay.setVisible(has_delay)
                    if has_delay:
                        self.prop_comp_delay.setValue(float(it.delay_sec))
                    is_lamp = isinstance(it, PilotLamp)
                    self.lbl_prop_lamp.setVisible(is_lamp)
                    self.prop_comp_lamp.setVisible(is_lamp)
                    if is_lamp:
                        idx = self.prop_comp_lamp.findText(it.lamp_color)
                        if idx >= 0:
                            self.prop_comp_lamp.setCurrentIndex(idx)
                    has_mode = hasattr(it, "contact_mode")
                    self.lbl_prop_mode.setVisible(has_mode)
                    self.prop_comp_mode.setVisible(has_mode)
                    if has_mode:
                        idx_m = self.prop_comp_mode.findData(it.contact_mode)
                        if idx_m >= 0:
                            self.prop_comp_mode.setCurrentIndex(idx_m)
                elif isinstance(it, Wire):
                    self.grp_prop_wire.setVisible(True)
                    w_names = {"PHASE": "Fase (L)", "NEUTRAL": "Neutro (N)", "PE": "Tierra (PE)"}
                    self.prop_wire_type.setText(w_names.get(it.wire_type, it.wire_type))
                    self.prop_wire_label.setText(getattr(it, "label", ""))
                elif isinstance(it, FreeTextItem):
                    self.grp_prop_text.setVisible(True)
                    self.prop_text_body.setPlainText(it.toPlainText())
                    self.prop_text_size.setValue(int(it.font_size))
                    self.prop_text_bold.setChecked(bool(it.is_bold))
                    idx = self.prop_text_color.findData(it.color_hex)
                    if idx >= 0:
                        self.prop_text_color.setCurrentIndex(idx)
                else:
                    self.lbl_prop_info.setText("Elemento sin propiedades editables.")
                    self.lbl_prop_info.setVisible(True)
        finally:
            self._updating_props = False

    def _apply_comp_props(self):
        if self._updating_props or self._active_sim_tab is not None:
            return
        tab = self.current_tab()
        if not tab:
            return
        sel = [it for it in tab.scene.selectedItems() if isinstance(it, ElectricalComponent)]
        if len(sel) != 1:
            return
        comp = sel[0]
        old_label = comp.label
        new_label = self.prop_comp_label.text().strip().upper()
        changed = False

        if new_label and new_label != old_label:
            tab.view.push_undo()
            comp.label = new_label
            _offer_label_sync(comp, old_label, new_label, self)
            changed = True

        if isinstance(comp, ContactorCoil):
            voltage = float(self.prop_comp_voltage.value())
            if abs(voltage - float(comp.nominal_voltage)) > 1e-4:
                if not changed:
                    tab.view.push_undo()
                comp.nominal_voltage = voltage
                changed = True

        if hasattr(comp, "delay_sec"):
            val = float(self.prop_comp_delay.value())
            if abs(val - float(comp.delay_sec)) > 1e-4:
                if not changed:
                    tab.view.push_undo()
                comp.delay_sec = val
                comp.remaining_sec = val
                changed = True

        if isinstance(comp, PilotLamp):
            col = self.prop_comp_lamp.currentText()
            if col != comp.lamp_color:
                if not changed:
                    tab.view.push_undo()
                comp.lamp_color = col
                changed = True

        if hasattr(comp, "contact_mode"):
            mode = self.prop_comp_mode.currentData()
            if mode and mode != comp.contact_mode:
                if not changed:
                    tab.view.push_undo()
                comp.set_contact_mode(mode)
                changed = True

        if changed:
            comp.update()
            self.mark_dirty()

    def _apply_wire_props(self):
        if self._updating_props or self._active_sim_tab is not None:
            return
        tab = self.current_tab()
        if not tab:
            return
        sel = [it for it in tab.scene.selectedItems() if isinstance(it, Wire)]
        if len(sel) != 1:
            return
        w = sel[0]
        new_lbl = self.prop_wire_label.text().strip()
        if new_lbl != getattr(w, "label", ""):
            tab.view.push_undo()
            w.label = new_lbl
            w.update()
            # Las etiquetas se distribuyen conjuntamente; al cambiar un
            # número pueden recolocarse los de conductores adyacentes.
            tab.scene.update()
            self.mark_dirty()

    def _apply_text_props(self):
        if self._updating_props or self._active_sim_tab is not None:
            return
        tab = self.current_tab()
        if not tab:
            return
        sel = [it for it in tab.scene.selectedItems() if isinstance(it, FreeTextItem)]
        if len(sel) != 1:
            return
        txt = sel[0]
        new_text = self.prop_text_body.toPlainText().strip()
        new_size = int(self.prop_text_size.value())
        new_bold = bool(self.prop_text_bold.isChecked())
        new_col = str(self.prop_text_color.currentData() or "#1E293B")
        if (
            new_text
            and (
                new_text != txt.toPlainText()
                or new_size != txt.font_size
                or new_bold != txt.is_bold
                or new_col != txt.color_hex
            )
        ):
            tab.view.push_undo()
            txt.setPlainText(new_text)
            txt.font_size = new_size
            txt.is_bold = new_bold
            txt.color_hex = new_col
            txt.apply_style()
            txt.update()
            self.mark_dirty()

    # ==========================================
    # BARRA DE ESTADO INFERIOR
    # ==========================================
    def _build_statusbar(self):
        sb = QStatusBar(self)
        sb.setSizeGripEnabled(False)
        sb.setFixedHeight(30)
        self.setStatusBar(sb)

        self.lbl_mode = QLabel("● Edición")
        self.lbl_mode.setStyleSheet("color: #1D4ED8; font-weight: bold; padding-left: 8px; padding-right: 6px;")
        sb.addWidget(self.lbl_mode)

        sep = QLabel("|")
        sep.setStyleSheet("color: #CBD5E1; padding-right: 6px;")
        sb.addWidget(sep)

        self.lbl_hint = QLabel("")
        self.lbl_hint.setStyleSheet("color: #475569;")
        sb.addWidget(self.lbl_hint, 1)

        self.lbl_coords = QLabel("X 0000  Y 0000")
        self.lbl_coords.setStyleSheet("color: #475569; font-family: monospace; font-size: 11px; padding-right: 12px;")
        sb.addPermanentWidget(self.lbl_coords)

        self.combo_grid = QComboBox()
        self.combo_grid.addItem("Puntos", "dots")
        self.combo_grid.addItem("Líneas", "lines")
        self.combo_grid.addItem("Oculta", "none")
        self.combo_grid.setFixedHeight(22)
        self.combo_grid.setToolTip("Estilo de rejilla")
        self.combo_grid.currentIndexChanged.connect(self._on_grid_combo_changed)
        sb.addPermanentWidget(self.combo_grid)

        zoom_wrap = QWidget()
        z_lay = QHBoxLayout(zoom_wrap)
        z_lay.setContentsMargins(10, 0, 8, 0)
        z_lay.setSpacing(2)

        z_btn_css = """
            QToolButton {
                background: transparent; color: #334155;
                border: none; border-radius: 4px;
                padding: 1px 6px; font-size: 13px; font-weight: bold;
            }
            QToolButton:hover { background: #E2E8F0; color: #0F172A; }
        """
        btn_zo = QToolButton()
        btn_zo.setText("−")
        btn_zo.setStyleSheet(z_btn_css)
        btn_zo.setToolTip("Alejar")
        btn_zo.clicked.connect(self.action_zoom_out)
        z_lay.addWidget(btn_zo)

        self.btn_zoom_pct = QToolButton()
        self.btn_zoom_pct.setText("100 %")
        self.btn_zoom_pct.setToolTip("Clic para restablecer al 100 %")
        self.btn_zoom_pct.setStyleSheet("""
            QToolButton {
                background: transparent; color: #334155;
                border: none; border-radius: 4px;
                padding: 1px 5px; font-family: monospace; font-size: 11px;
                min-width: 44px;
            }
            QToolButton:hover { background: #E2E8F0; color: #1D4ED8; }
        """)
        self.btn_zoom_pct.clicked.connect(self.action_zoom_reset)
        z_lay.addWidget(self.btn_zoom_pct)

        btn_zi = QToolButton()
        btn_zi.setText("+")
        btn_zi.setStyleSheet(z_btn_css)
        btn_zi.setToolTip("Acercar")
        btn_zi.clicked.connect(self.action_zoom_in)
        z_lay.addWidget(btn_zi)

        sb.addPermanentWidget(zoom_wrap)

    def update_coords(self, x: float, y: float):
        self.lbl_coords.setText(f"X {int(x):04d}  Y {int(y):04d}")

    def update_zoom_label(self, pct: float):
        self.btn_zoom_pct.setText(f"{round(pct)} %")

    def update_status_message(self):
        if self._simulation_fault_paused:
            self.lbl_mode.setText("● Cortocircuito")
            self.lbl_mode.setStyleSheet(
                "color: #DC2626; font-weight: bold; padding-left: 8px;"
            )
            self.lbl_hint.setText(
                "Simulación pausada por cortocircuito. "
                "Pulsa Detener para volver a editar."
            )
            return
        if self.sim_timer.isActive():
            self.lbl_mode.setText("● Simulación")
            self.lbl_mode.setStyleSheet("color: #15803D; font-weight: bold; padding-left: 8px; padding-right: 6px;")
            self.lbl_hint.setText("Clic en Q, F, S_EM o mantén S1/S0 · Shift+Clic enclava pulsadores · Detener para editar")
            return

        self.lbl_mode.setText("● Edición")
        self.lbl_mode.setStyleSheet("color: #1D4ED8; font-weight: bold; padding-left: 8px; padding-right: 6px;")
        v = self.current_view()
        tool = v.active_tool if v else None
        if tool is None:
            self.lbl_hint.setText("Seleccionar · Arrastra para mover · Doble clic para editar · Supr para borrar")
        elif tool == "TEXT":
            self.lbl_hint.setText("Texto libre · Clic en el plano para insertar · Esc para cancelar")
        elif tool == "DELETE":
            self.lbl_hint.setText("Borrar · Clic en componente, cable o texto para eliminar · Esc para cancelar")
        elif isinstance(tool, str) and tool.startswith("WIRE_"):
            w_label = next((lbl for lbl, code, _h in self.WIRE_OPTIONS if code == tool), "Cable")
            self.lbl_hint.setText(f"Cable {w_label} · Clic en borne o vértice · Shift: ángulo libre · Esc para cancelar")
        elif isinstance(tool, type) and issubclass(tool, ElectricalComponent):
            name = self._active_tool_label or tool.__name__
            self.lbl_hint.setText(f"Colocar {name} · Esc para cancelar")
        else:
            self.lbl_hint.setText("Esc para cancelar")

    # ==========================================
    # GESTIÓN DE PESTAÑAS
    # ==========================================
    def _tab_title_text(self, tab: SheetTab) -> str:
        return f"{tab.base_title} *" if tab.dirty else tab.base_title

    def _update_tab_title(self, tab: SheetTab):
        idx = self.tabs.indexOf(tab.container)
        if idx >= 0:
            self.tabs.setTabText(idx, self._tab_title_text(tab))
            tip = tab.file_path if tab.file_path else "Esquema sin guardar"
            self.tabs.setTabToolTip(idx, tip)

    def _is_tab_blank(self, tab: SheetTab) -> bool:
        if tab.file_path or tab.dirty:
            return False
        for it in tab.scene.items():
            if isinstance(it, (ElectricalComponent, Wire, FreeTextItem)) and not getattr(it, "_is_ghost", False):
                return False
        return True

    def add_new_tab(self, title: str = None) -> SheetTab:
        self._tab_counter += 1
        base = title or f"Esquema {self._tab_counter}"
        sc = SchematicScene(self)
        sc.selectionChanged.connect(self.refresh_properties_panel)
        v = SchematicView(sc, self)
        v.show_guides = self.act_toggle_guides.isChecked()
        sim = CircuitSimulator(sc)

        container = QWidget()
        lay = QVBoxLayout(container)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(v)

        tab = SheetTab(container=container, scene=sc, view=v, simulator=sim, base_title=base)
        self._tabs_data.append(tab)
        idx = self.tabs.addTab(container, base)
        close_btn = QToolButton(self.tabs.tabBar())
        close_btn.setIcon(self._make_ui_icon("close_tab", "#64748B"))
        close_btn.setIconSize(QSize(12, 12))
        close_btn.setFixedSize(20, 20)
        close_btn.setToolTip("Cerrar pestaña")
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.setStyleSheet("""
            QToolButton {
                background: transparent;
                border: none;
                border-radius: 4px;
                padding: 0px;
            }
            QToolButton:hover {
                background: #E2E8F0;
            }
        """)
        close_btn.clicked.connect(lambda checked=False, w=container: self._close_tab_at(self.tabs.indexOf(w)))
        self.tabs.tabBar().setTabButton(idx, QTabBar.ButtonPosition.RightSide, close_btn)
        self.tabs.setTabToolTip(idx, "Esquema sin guardar")
        self.tabs.setCurrentIndex(idx)
        return tab

    def _on_tab_changed(self, idx: int):
        if self._active_sim_tab is not None:
            self.stop_simulation()

        tab = self.current_tab()
        if not tab:
            return
        self._updating_controls = True
        try:
            g_idx = self.combo_grid.findData(tab.scene.grid_mode)
            if g_idx >= 0:
                self.combo_grid.setCurrentIndex(g_idx)
        finally:
            self._updating_controls = False

        tab.view.show_guides = self.act_toggle_guides.isChecked()
        self._sync_toolbar_to_active_tool()
        self.update_zoom_label(tab.view.get_zoom_percent())
        self.update_status_message()
        self.refresh_properties_panel()

    def _sync_toolbar_to_active_tool(self):
        v = self.current_view()
        tool = v.active_tool if v else None
        is_sel = (tool is None)
        is_wire = isinstance(tool, str) and tool.startswith("WIRE_")
        is_txt = (tool == "TEXT")
        is_del = (tool == "DELETE")
        self.btn_tool_select.setChecked(is_sel)
        self.btn_tool_cable.setChecked(is_wire)
        self.btn_tool_text.setChecked(is_txt)
        self.btn_tool_delete.setChecked(is_del)
        self.combo_wire_type.setVisible(is_wire)
        if not (isinstance(tool, type) and issubclass(tool, ElectricalComponent)):
            self._uncheck_symbol_buttons()

    def _rename_tab(self, idx: int):
        if not (0 <= idx < len(self._tabs_data)):
            return
        tab = self._tabs_data[idx]
        new_name, ok = QInputDialog.getText(self, "Renombrar pestaña", "Nombre del esquema:", text=tab.base_title)
        if ok and new_name.strip():
            tab.base_title = new_name.strip()
            self._update_tab_title(tab)

    def _confirm_close_tab(self, tab: SheetTab) -> bool:
        if not tab.dirty:
            return True
        resp = QMessageBox.question(
            self,
            "Cambios sin guardar",
            f"El esquema «{tab.base_title}» tiene cambios sin guardar.\n¿Deseas guardarlo antes de cerrarlo?",
            QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel,
        )
        if resp == QMessageBox.StandardButton.Save:
            return self._save_tab(tab, force_dialog=False)
        return resp == QMessageBox.StandardButton.Discard

    def _close_tab_at(self, idx: int):
        if not (0 <= idx < len(self._tabs_data)):
            return
        if self._active_sim_tab is self._tabs_data[idx]:
            self.stop_simulation()
        tab = self._tabs_data[idx]
        if not self._confirm_close_tab(tab):
            return
        if self.tabs.count() == 1:
            tab.view._cancel_wire()
            tab.view.undo_stack.clear()
            tab.view.redo_stack.clear()
            tab.scene.clear()
            tab.scene.setSceneRect(0, 0, SchematicScene.MIN_W, SchematicScene.MIN_H)
            tab.scene.meta_project = "ARRANQUE DIRECTO MOTOR TRIFASICO"
            tab.scene.meta_author = "ALUMNO / PROFESOR"
            tab.scene.meta_system = "CADe Linx"
            tab.scene.meta_break_before_make = []
            tab.file_path = None
            tab.base_title = "Esquema 1"
            tab.dirty = False
            tab.view.reset_zoom()
            self._update_tab_title(tab)
            tab.scene.update()
            self.refresh_properties_panel()
            return

        self._tabs_data.pop(idx)
        self.tabs.removeTab(idx)
        tab.container.deleteLater()

    def mark_dirty(self):
        tab = self.current_tab()
        if tab and not tab.dirty:
            tab.dirty = True
            self._update_tab_title(tab)

    # ==========================================
    # HERRAMIENTAS Y CONTROLES DE BARRA
    # ==========================================
    def _uncheck_symbol_buttons(self):
        self.sym_group.setExclusive(False)
        for btn, _cls in self._symbol_buttons:
            btn.setChecked(False)
        self.sym_group.setExclusive(True)

    def _select_symbol(self, cls, short_name: str):
        if self.sim_timer.isActive():
            self.stop_simulation()
        v = self.current_view()
        if not v:
            return
        self._active_tool_label = short_name
        self.btn_tool_select.setChecked(False)
        self.btn_tool_cable.setChecked(False)
        self.btn_tool_text.setChecked(False)
        self.btn_tool_delete.setChecked(False)
        self.combo_wire_type.setVisible(False)
        v.set_active_tool(cls)

    def _activate_wire_tool(self):
        if self.sim_timer.isActive():
            self.stop_simulation()
        v = self.current_view()
        if not v:
            return
        if not self.btn_tool_cable.isChecked():
            self.reset_tool_selection()
            return
        self._uncheck_symbol_buttons()
        self.btn_tool_select.setChecked(False)
        self.btn_tool_text.setChecked(False)
        self.btn_tool_delete.setChecked(False)
        self.combo_wire_type.setVisible(True)
        v.set_active_tool(self._current_wire_tool)

    def _on_wire_type_changed(self):
        code = self.combo_wire_type.currentData()
        if not code:
            return
        self._current_wire_tool = str(code)
        v = self.current_view()
        if v and self.btn_tool_cable.isChecked():
            v.set_active_tool(self._current_wire_tool)

    def _activate_text_tool(self):
        if self.sim_timer.isActive():
            self.stop_simulation()
        v = self.current_view()
        if not v:
            return
        if not self.btn_tool_text.isChecked():
            self.reset_tool_selection()
            return
        self._uncheck_symbol_buttons()
        self.btn_tool_select.setChecked(False)
        self.btn_tool_cable.setChecked(False)
        self.btn_tool_delete.setChecked(False)
        self.combo_wire_type.setVisible(False)
        v.set_active_tool("TEXT")

    def _activate_delete_tool(self):
        if self.sim_timer.isActive():
            self.stop_simulation()
        v = self.current_view()
        if not v:
            return
        if not self.btn_tool_delete.isChecked():
            self.reset_tool_selection()
            return
        self._uncheck_symbol_buttons()
        self.btn_tool_select.setChecked(False)
        self.btn_tool_cable.setChecked(False)
        self.btn_tool_text.setChecked(False)
        self.combo_wire_type.setVisible(False)
        v.set_active_tool("DELETE")

    def reset_tool_selection(self):
        self._active_tool_label = ""
        self._uncheck_symbol_buttons()
        self.btn_tool_select.setChecked(True)
        self.btn_tool_cable.setChecked(False)
        self.btn_tool_text.setChecked(False)
        self.btn_tool_delete.setChecked(False)
        self.combo_wire_type.setVisible(False)
        v = self.current_view()
        if v:
            v.set_active_tool(None)

    def _toggle_sidebar(self, visible: bool):
        self.side_panel.setVisible(visible)

    def _toggle_props_panel(self, visible: bool):
        self.props_panel.setVisible(visible)
        if visible:
            self.refresh_properties_panel()

    def _toggle_guides(self, checked: bool):
        for tab in self._tabs_data:
            tab.view.show_guides = checked
            tab.view.viewport().update()

    def _set_grid_mode(self, mode: str):
        sc = self.current_scene()
        if not sc:
            return
        sc.set_grid_mode(mode)
        self._updating_controls = True
        try:
            idx = self.combo_grid.findData(mode)
            if idx >= 0:
                self.combo_grid.setCurrentIndex(idx)
        finally:
            self._updating_controls = False

    def _on_grid_combo_changed(self):
        if self._updating_controls:
            return
        mode = self.combo_grid.currentData()
        sc = self.current_scene()
        if sc and mode:
            sc.set_grid_mode(str(mode))

    # Acciones delegadas a la pestaña activa
    def action_undo(self):
        v = self.current_view()
        if v:
            v.undo()

    def action_redo(self):
        v = self.current_view()
        if v:
            v.redo()

    def action_copy(self):
        v = self.current_view()
        if v:
            v.copy_selected()

    def action_paste(self):
        v = self.current_view()
        if v:
            v.paste_clipboard()

    def action_delete(self):
        v = self.current_view()
        if v:
            v.delete_selected()

    def action_zoom_in(self):
        v = self.current_view()
        if v:
            v.zoom_in()

    def action_zoom_out(self):
        v = self.current_view()
        if v:
            v.zoom_out()

    def action_zoom_reset(self):
        v = self.current_view()
        if v:
            v.reset_zoom()

    def action_fit(self):
        v = self.current_view()
        if v:
            v.fit_and_adapt_sheet()

    # ==========================================
    # SIMULACIÓN
    # ==========================================
    @staticmethod
    def _capture_simulation_geometry(tab):
        """Fotografía INMUTABLE de la geometría, sin reconstruir el .cade.

        Ninguna maniobra eléctrica debe escribir en el dibujo del alumno.
        Los cables se guardan por extremos, pues Wire usa coordenadas
        absolutas y no la posición del QGraphicsItem.
        """
        items = {}
        for item in tab.scene.items():
            if getattr(item, "_is_ghost", False):
                continue
            if isinstance(item, Wire):
                items[item] = (
                    "wire", QPointF(item.p1), QPointF(item.p2)
                )
            elif isinstance(item, (ElectricalComponent, FreeTextItem)):
                items[item] = ("position", QPointF(item.pos()))
        return (QRectF(tab.scene.sceneRect()), items)

    def _restore_simulation_geometry(self, tab):
        """Reparar SOLO las coordenadas alteradas por la simulación.

        No mueve elementos correctos, no auto-conecta bornes abiertos,
        ni crea un proyecto nuevo; evita cambios en Deshacer y .cade.
        """
        snapshot = self._simulation_geometry_snapshot
        self._simulation_geometry_snapshot = None
        self._simulation_geometry_repairs = 0
        if snapshot is None or tab is None:
            return

        original_rect, saved_items = snapshot
        scene = tab.scene
        prior_suppression = scene._suppress_elastic
        scene._suppress_elastic = True
        try:
            # Los componentes y anotaciones se restauran antes que los
            # extremos de los cables, sin activar el arrastre elástico.
            for item, state in saved_items.items():
                if state[0] != "position" or item.scene() is not scene:
                    continue
                original = state[1]
                if item.pos() != original:
                    item.setPos(QPointF(original))
                    if isinstance(item, ElectricalComponent):
                        item._last_elastic_pos = QPointF(item.pos())
                    self._simulation_geometry_repairs += 1

            for item, state in saved_items.items():
                if state[0] != "wire" or item.scene() is not scene:
                    continue
                p1, p2 = state[1], state[2]
                if item.p1 != p1 or item.p2 != p2:
                    item.prepareGeometryChange()
                    item.p1 = QPointF(p1)
                    item.p2 = QPointF(p2)
                    item.update()
                    self._simulation_geometry_repairs += 1

            if scene.sceneRect() != original_rect:
                scene.setSceneRect(original_rect)
                self._simulation_geometry_repairs += 1
        finally:
            scene._suppress_elastic = prior_suppression

        if self._simulation_geometry_repairs:
            print(
                "CADe Linx: se han recuperado "
                f"{self._simulation_geometry_repairs} alteraciones "
                "de geometría producidas durante la simulación."
            )

    def start_simulation(self):
        tab = self.current_tab()
        if not tab:
            return
        # Guardar el centro en coordenadas de la escena, no píxeles
        # del widget (el panel de diagnóstico cambia su altura).
        self._simulation_view_center = QPointF(
            tab.view.mapToScene(tab.view.viewport().rect().center())
        )
        self._simulation_fault_paused = False
        self._render_diagnostics(())
        self.reset_tool_selection()
        tab.scene.clearSelection()
        self._simulation_geometry_snapshot = self._capture_simulation_geometry(tab)
        self._simulation_geometry_repairs = 0
        # Los clics en pulsadores y magnetotérmicos deben funcionar,
        # pero arrastrar durante la simulación NUNCA debe mover símbolos.
        # Guardar cada valor anterior para restaurarlo exactamente.
        movable = QGraphicsItem.GraphicsItemFlag.ItemIsMovable
        self._simulation_movability = {}
        for item in tab.scene.items():
            if isinstance(item, (ElectricalComponent, FreeTextItem)) and not getattr(item, "_is_ghost", False):
                self._simulation_movability[item] = bool(item.flags() & movable)
                item.setFlag(movable, False)
        tab.view.is_simulating = True
        self._active_sim_tab = tab
        self.btn_sim.setEnabled(False)
        self.btn_stop.setEnabled(True)
        self.sim_timer.start()
        self.update_status_message()
        self.refresh_properties_panel()
        self.run_simulation_step()

    def stop_simulation(self):
        self.sim_timer.stop()
        saved_view_center = self._simulation_view_center
        self._simulation_view_center = None
        self._clear_diagnostic_highlights()
        self._simulation_fault_paused = False
        self._diagnostics_signature = None
        self._render_diagnostics(())
        sim_tab = self._active_sim_tab
        self._active_sim_tab = None
        if sim_tab is not None:
            sim_tab.view.is_simulating = False
            sim_tab.scene.clearSelection()
            sim_tab.simulator.reset()
            self._restore_simulation_geometry(sim_tab)
            movable = QGraphicsItem.GraphicsItemFlag.ItemIsMovable
            for item, enabled in self._simulation_movability.items():
                if item.scene() is sim_tab.scene:
                    item.setFlag(movable, enabled)
            if saved_view_center is not None:
                # Restaurar la cámara después de ocultar el panel.
                # No se reconstruye la escena ni se cambia el zoom.
                layout = self.centralWidget().layout()
                if layout is not None:
                    layout.activate()
                sim_tab.view.centerOn(saved_view_center)
        self._simulation_movability = {}
        self.btn_sim.setEnabled(True)
        self.btn_stop.setEnabled(False)
        self.update_status_message()
        self.refresh_properties_panel()

    def run_simulation_step(self):
        tab = self._active_sim_tab or self.current_tab()
        if not tab:
            return
        try:
            tab.simulator.step(0.1)
            # Contrato visible: únicamente se muestran cortocircuitos.
            diagnostics = tuple(
                issue for issue in analyze_scene(tab.scene)
                if issue.code in SHORT_CIRCUIT_CODES
            )
            self._render_diagnostics(diagnostics)
            if diagnostics:
                # No inventamos el disparo físico de un magnetotérmico.
                # Congelamos la visualización hasta que se edite el circuito.
                self.sim_timer.stop()
                self._simulation_fault_paused = True
                self.update_status_message()
        except Exception as exc:
            self.stop_simulation()
            traceback.print_exc()
            QMessageBox.critical(
                self,
                "Error en simulación",
                f"La simulación se ha detenido para evitar el cierre de la aplicación.\n\nDetalle: {exc}",
            )

    # ==========================================
    # ARCHIVOS, CAJETÍN Y EXPORTACIÓN
    # ==========================================
    def new_project(self):
        if self._active_sim_tab is not None:
            self.stop_simulation()
        self.add_new_tab()

    def _save_tab(self, tab: SheetTab, force_dialog: bool = False) -> bool:
        if self._active_sim_tab is not None:
            self.stop_simulation()
        path = tab.file_path
        if force_dialog or not path:
            default_name = f"{tab.base_title}.cade"
            path, _ = QFileDialog.getSaveFileName(
                self, "Guardar esquema CADe Linx", default_name, "Archivos CADe Linx (*.cade)"
            )
            if not path:
                return False
            if not path.lower().endswith(".cade"):
                path += ".cade"
        try:
            save_schematic(tab.scene, path)
        except (OSError, ValueError, TypeError) as exc:
            QMessageBox.critical(self, "Error al guardar", f"No se pudo guardar el archivo:\n{exc}")
            return False

        tab.file_path = path
        tab.base_title = os.path.splitext(os.path.basename(path))[0]
        tab.dirty = False
        self._update_tab_title(tab)
        return True

    def save_project(self):
        tab = self.current_tab()
        if tab:
            self._save_tab(tab, force_dialog=False)

    def save_project_as(self):
        tab = self.current_tab()
        if tab:
            self._save_tab(tab, force_dialog=True)

    def open_project(self):
        if self._active_sim_tab is not None:
            self.stop_simulation()
        path, _ = QFileDialog.getOpenFileName(
            self, "Abrir esquema CADe Linx", "", "Archivos CADe Linx (*.cade)"
        )
        if path:
            self.open_file(path)

    def open_file(self, path: str):
        if self._active_sim_tab is not None:
            self.stop_simulation()
        cur = self.current_tab()
        reuse_blank = cur is not None and self._is_tab_blank(cur)
        target = cur if reuse_blank else self.add_new_tab(
            os.path.splitext(os.path.basename(path))[0]
        )
        try:
            load_schematic(target.scene, path)
        except Exception as exc:
            # La carga es transaccional: no perder el esquema anterior y
            # no dejar una pestaña vacía tras abrir un archivo defectuoso.
            if not reuse_blank:
                index = self.tabs.indexOf(target.container)
                self._tabs_data.remove(target)
                if index >= 0:
                    self.tabs.removeTab(index)
                target.container.deleteLater()
                if cur is not None:
                    self.tabs.setCurrentWidget(cur.container)
            QMessageBox.critical(self, "Error al abrir", f"No se pudo abrir el archivo:\n{path}\n\nDetalle: {exc}")
            return
        target.file_path = path
        target.base_title = os.path.splitext(os.path.basename(path))[0]
        target.dirty = False
        target.view.undo_stack.clear()
        target.view.redo_stack.clear()
        target.view.reset_zoom()
        self._update_tab_title(target)
        self.refresh_properties_panel()

    def edit_title_block(self):
        tab = self.current_tab()
        if not tab:
            return
        if self.sim_timer.isActive():
            self.stop_simulation()
        sc = tab.scene
        p, ok1 = QInputDialog.getText(self, "Cajetín — Proyecto", "Título del proyecto:", text=sc.meta_project)
        if not ok1:
            return
        a, ok2 = QInputDialog.getText(self, "Cajetín — Autor", "Autor / Alumno:", text=sc.meta_author)
        if not ok2:
            return
        s, ok3 = QInputDialog.getText(self, "Cajetín — Sistema", "Sistema / Módulo:", text=sc.meta_system)
        if not ok3:
            return
        new_p = p.strip().upper() or sc.meta_project
        new_a = a.strip().upper() or sc.meta_author
        new_s = s.strip() or sc.meta_system
        if new_p != sc.meta_project or new_a != sc.meta_author or new_s != sc.meta_system:
            tab.view.push_undo()
            sc.meta_project = new_p
            sc.meta_author = new_a
            sc.meta_system = new_s
            sc.update()

    def export_sheet(self):
        tab = self.current_tab()
        if not tab:
            return
        if self._active_sim_tab is not None:
            self.stop_simulation()
        self.reset_tool_selection()
        default_name = f"{tab.base_title}.pdf"
        path, selected_filter = QFileDialog.getSaveFileName(
            self, "Exportar esquema", default_name,
            "Documento PDF (*.pdf);;Imagen PNG (*.png);;Imagen JPG (*.jpg)"
        )
        if not path:
            return

        # No convertir una exportación de imagen sin extensión en PDF.
        # Respetar las extensiones que el usuario haya escrito expresamente.
        low = path.lower()
        if not low.endswith((".pdf", ".png", ".jpg", ".jpeg")):
            if "PNG" in selected_filter:
                path += ".png"
            elif "JPG" in selected_filter:
                path += ".jpg"
            else:
                path += ".pdf"

        sc = tab.scene
        selected = tuple(sc.selectedItems())
        for item in selected:
            item.setSelected(False)

        ok = False
        failure = None
        try:
            sr = sc.sceneRect()
            W, H = max(1, int(sr.width())), max(1, int(sr.height()))
            low = path.lower()
            if low.endswith((".png", ".jpg", ".jpeg")):
                image = QImage(W, H, QImage.Format.Format_ARGB32)
                if image.isNull():
                    raise RuntimeError("No se pudo reservar memoria para la imagen.")
                image.fill(Qt.GlobalColor.white)
                painter = QPainter(image)
                if not painter.isActive():
                    raise RuntimeError("No se pudo iniciar el dibujo de la imagen.")
                try:
                    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
                    sc.render(
                        painter, QRectF(0, 0, W, H), QRectF(0, 0, W, H)
                    )
                finally:
                    painter.end()
                fmt = "JPG" if low.endswith((".jpg", ".jpeg")) else "PNG"
                ok = image.save(path, fmt, 95) if fmt == "JPG" else image.save(path, fmt)
            else:
                writer = QPdfWriter(path)
                writer.setResolution(300)
                writer.setPageSize(QPageSize(QPageSize.PageSizeId.A3))
                writer.setPageOrientation(QPageLayout.Orientation.Landscape)
                writer.setPageMargins(
                    QMarginsF(6, 6, 6, 6), QPageLayout.Unit.Millimeter
                )
                painter = QPainter()
                if painter.begin(writer):
                    try:
                        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
                        pw, ph = float(writer.width()), float(writer.height())
                        scale = min(pw / W, ph / H)
                        target_w, target_h = W * scale, H * scale
                        off_x = (pw - target_w) / 2.0
                        off_y = (ph - target_h) / 2.0
                        sc.render(
                            painter,
                            QRectF(off_x, off_y, target_w, target_h),
                            QRectF(0, 0, W, H),
                        )
                    finally:
                        ended = painter.end()
                    ok = bool(ended) and os.path.isfile(path) and os.path.getsize(path) > 0
            if not ok:
                failure = "No se pudo escribir el archivo."
        except (OSError, RuntimeError, ValueError) as exc:
            failure = str(exc)
        finally:
            # La exportación es solo una copia visual del plano:
            # el alumno conserva su selección y el estado del editor.
            for item in selected:
                if item.scene() is sc:
                    item.setSelected(True)

        if ok:
            QMessageBox.information(
                self, "Exportación completada",
                f"Plano exportado correctamente en:\n{path}",
            )
        else:
            QMessageBox.critical(
                self, "Error al exportar",
                f"No se pudo escribir el archivo:\n{path}\n\n{failure or ''}",
            )

    def closeEvent(self, event):
        if self._active_sim_tab is not None:
            self.stop_simulation()
        for tab in list(self._tabs_data):
            if tab.dirty:
                self.tabs.setCurrentWidget(tab.container)
                if not self._confirm_close_tab(tab):
                    event.ignore()
                    return
        event.accept()

    # ==========================================
    # MANUAL DE AYUDA Y ACERCA DE
    # ==========================================
    def show_help_dialog(self):
        if self.sim_timer.isActive():
            self.stop_simulation()
        dlg = QDialog(self)
        dlg.setWindowTitle("Manual de Usuario y Acerca de CADe Linx")
        dlg.resize(860, 640)
        dlg.setStyleSheet("QDialog { background-color: #F8FAFC; }")

        layout = QVBoxLayout(dlg)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)

        browser = QTextBrowser(dlg)
        browser.setOpenExternalLinks(True)
        browser.setStyleSheet("""
            QTextBrowser {
                background-color: #FFFFFF;
                color: #1E293B;
                border: 1px solid #CBD5E1;
                border-radius: 6px;
                padding: 16px;
                font-size: 13px;
            }
        """)
        browser.setHtml("""
        <div style="font-family: SansSerif, Arial;">
            <h1 style="color:#1565C0; margin-bottom:2px;">CADe Linx — Simulador de Automatismos Eléctricos</h1>
            <p style="font-size:13px; margin-top:2px; color:#334155;">
                <b>Creador y Autor:</b> <span style="color:#1565C0; font-weight:bold;">Aleixandre Berlanga</span><br>
                <b>Normativa:</b> UNE-EN 60617 (IEC 60617) &bull; EN 50005 &bull; UNE-EN 81346<br>
                <b>Licencia:</b> GNU General Public License v3.0 (GPL-3.0) &bull; Copyright &copy; 2026 Aleixandre Berlanga
            </p>
            <hr style="border: 1px solid #E2E8F0;">

            <h2 style="color:#0F172A;">1. Novedades de la interfaz v2</h2>
            <ul style="line-height:1.6;">
                <li><b>Panel lateral <i>Componentes</i>:</b> Buscador rápido, vista en cuadrícula o lista y acordeón con <b>9 categorías</b> y miniaturas vectoriales reales de los <b>41 componentes</b> (incluyendo 8 elementos dobles <i>NA+NC</i>).</li>
                <li><b>Trabajo multipestaña:</b> Abre o crea varios esquemas a la vez (botón <b>+</b>), renombra pestañas con doble clic y visualiza cambios pendientes con el asterisco <b>*</b>.</li>
                <li><b>Herramienta de texto libre (T) y Borrar:</b> Añade encabezados (<i>FUERZA</i>, <i>MANDO</i>) y notas guardadas dentro del archivo <code>.cade</code>.</li>
                <li><b>Panel derecho <i>Propiedades</i>:</b> Pleagable desde la barra superior; permite editar etiquetas (con sincronización), retardos de temporizadores, color de pilotos, numeración de cables y textos.</li>
                <li><b>Rejilla y zoom en la barra inferior:</b> Cambia entre <i>Puntos</i>, <i>Líneas</i> y <i>Oculta</i>, y ajusta el zoom con <b>-</b>, <b>100 %</b> y <b>+</b> (o <b>Ctrl + Rueda</b>).</li>
            </ul>

            <h2 style="color:#0F172A;">2. Cableado y edición</h2>
            <ul style="line-height:1.6;">
                <li>Pulsa <b>Cable</b> en la barra superior y elige <i>Fase (L)</i>, <i>Neutro (N)</i>, <i>Tierra (PE)</i> o <i>Trifásico (3F)</i> en el selector desplegable contiguo.</li>
                <li>Haz clic en un borne (círculo verde) y en cada esquina a 90&deg; (mantén <b>Shift</b> para ángulo libre). Clic derecho o <b>Esc</b> cancela el trazo.</li>
                <li>Mover un componente con cables conectados los estira elásticamente sin soltar las conexiones.</li>
                <li>Doble clic en el cajetín inferior derecho (o <i>Archivo &rarr; Editar cajetín</i>) para cambiar proyecto, autor y sistema.</li>
            </ul>

            <h2 style="color:#0F172A;">3. Simulación interactiva</h2>
            <ul style="line-height:1.6;">
                <li>Pulsa <b>Simular</b> para dar tensión al esquema activo y <b>Detener</b> para volver a edición.</li>
                <li><b>Pulsadores (S1, S0, S1 NA+NC):</b> retorno automático al soltar; <b>Shift + Clic</b> los deja enclavados.</li>
                <li><b>Magnetotérmicos (Q), Paro de emergencia (S_EM), Finales de carrera (BG), Interruptores y Relés térmicos (F):</b> conmutan estado con un clic.</li>
            </ul>

            <h2 style="color:#0F172A;">4. Numeración de bornes actualizada (EN 50005)</h2>
            <table border="1" cellspacing="0" cellpadding="6" style="border-collapse:collapse; width:100%; border-color:#CBD5E1; font-size:12px;">
                <tr style="background-color:#EFF6FF; color:#1E293B; font-weight:bold;">
                    <td>Familia</td>
                    <td>Designación</td>
                    <td>Bornes</td>
                    <td>Observaciones</td>
                </tr>
                <tr>
                    <td><b>Temporizador TON</b></td>
                    <td>-KT1, -KT2...</td>
                    <td>Bobina: A1-A2 &bull; NC: <b>55-56</b> &bull; NA: <b>67-68</b></td>
                    <td>Doble NC+NA disponible (55-56 / 67-68)</td>
                </tr>
                <tr>
                    <td><b>Temporizador TOF</b></td>
                    <td>-KT1, -KT2...</td>
                    <td>Bobina: A1-A2 &bull; NC: <b>65-66</b> &bull; NA: <b>57-58</b></td>
                    <td>Doble NC+NA disponible (65-66 / 57-58)</td>
                </tr>
                <tr>
                    <td><b>Relé térmico</b></td>
                    <td>F1, F2...</td>
                    <td>Potencia: 1-2, 3-4, 5-6 &bull; Aux: 95-96 / 97-98</td>
                    <td>Doble NC+NA disponible (95-96 / 97-98)</td>
                </tr>
                <tr>
                    <td><b>Auxiliares KM / Pulsadores / Finales</b></td>
                    <td>KM1, S1, BG1...</td>
                    <td>NA: 13-14 &bull; NC: 21-22 (11-12 en simple NC)</td>
                    <td>Emergencia doble NC+NA: 11-12 / 23-24</td>
                </tr>
            </table>
        </div>
        """)
        layout.addWidget(browser, 1)

        btn_close = QPushButton("Cerrar", dlg)
        btn_close.setObjectName("PropApplyBtn")
        btn_close.clicked.connect(dlg.accept)
        layout.addWidget(btn_close, 0, Qt.AlignmentFlag.AlignRight)
        dlg.exec()
