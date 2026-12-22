import ctypes
import sys

from PySide6.QtWidgets import QApplication

from sbo_studio.icons import app_icon
from sbo_studio.style import QSS
from sbo_studio.ui import MainWindow


def main():
    try:  # agrupa corretamente o ícone na barra de tarefas do Windows
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("SBO.Studio")
    except Exception:
        pass
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setApplicationName("SBO Studio")
    app.setStyleSheet(QSS)
    app.setWindowIcon(app_icon())
    w = MainWindow()
    w.resize(1280, 800)
    w.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
