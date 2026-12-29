import os
import sys
from PyQt6.QtCore import QPointF
from PyQt6.QtGui import QColor, QIcon, QPainter, QPixmap, QPolygonF
from PyQt6.QtWidgets import QApplication
from ui.main_window import MainWindow
from app_version import __version__


def build_builtin_icon() -> QIcon:
    icon = QIcon()
    for sz in (32, 64, 128):
        pm = QPixmap(sz, sz)
        pm.fill(QColor(0, 0, 0, 0))
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QColor("#0D47A1"))
        p.setBrush(QColor("#1565C0"))
        r = sz * 0.18
        p.drawRoundedRect(1, 1, sz - 2, sz - 2, r, r)
        s = sz / 128.0
        bolt = QPolygonF([
            QPointF(74 * s, 16 * s), QPointF(32 * s, 72 * s),
            QPointF(62 * s, 72 * s), QPointF(54 * s, 112 * s),
            QPointF(96 * s, 56 * s), QPointF(66 * s, 56 * s),
        ])
        p.setPen(QColor("#F57F17"))
        p.setBrush(QColor("#FFD600"))
        p.drawPolygon(bolt)
        p.end()
        icon.addPixmap(pm)
    return icon


def resource_path(relative_path: str) -> str:
    base_path = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base_path, relative_path)


def main():
    app = QApplication(sys.argv)
    app.setApplicationVersion(__version__)
    app.setApplicationName(os.environ.get("CADELINX_APP_NAME", "CADe Linx"))
    app.setDesktopFileName(os.environ.get("CADELINX_DESKTOP_ID", "cade-linx"))

    app_icon = build_builtin_icon()
    for icon_name in ("icon.svg", "cadelinx.svg", "icon.ico"):
        icon_file = resource_path(icon_name)
        if os.path.exists(icon_file):
            candidate = QIcon(icon_file)
            if not candidate.isNull() and not candidate.pixmap(64, 64).isNull():
                app_icon = candidate
                break
    app.setWindowIcon(app_icon)

    window = MainWindow()
    if not app.windowIcon().isNull():
        window.setWindowIcon(app.windowIcon())
    window.show()
    for arg in sys.argv[1:]:
        if os.path.isfile(arg):
            window.open_file(os.path.abspath(arg))
            break
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
