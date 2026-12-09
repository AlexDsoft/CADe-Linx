import os
import sys
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QApplication
from ui.main_window import MainWindow


def resource_path(relative_path: str) -> str:
    base_path = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base_path, relative_path)


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("CADe Linx")
    app.setDesktopFileName("cade-linx")

    for icon_name in ("icon.svg", "cadelinx.svg", "icon.ico"):
        icon_file = resource_path(icon_name)
        if os.path.exists(icon_file):
            icon = QIcon(icon_file)
            if not icon.isNull():
                app.setWindowIcon(icon)
                break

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
