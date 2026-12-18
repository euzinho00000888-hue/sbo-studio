import sys

from PySide6.QtWidgets import QApplication

from sbo_studio.style import QSS
from sbo_studio.ui import MainWindow


def main():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setApplicationName("SBO Studio")
    app.setStyleSheet(QSS)
    w = MainWindow()
    w.resize(1280, 800)
    w.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
