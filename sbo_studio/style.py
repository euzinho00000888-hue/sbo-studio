"""Tema escuro inspirado no Yami do OBS Studio."""

QSS = """
QWidget { background:#2b2b2b; color:#e0e0e0; font-size:12px; }
QMainWindow, QDialog { background:#1e1e1e; }
QDockWidget { titlebar-close-icon:none; }
QDockWidget::title { background:#383838; padding:5px 8px; border:1px solid #1e1e1e; }
QMenuBar { background:#383838; }
QMenuBar::item { padding:4px 10px; background:transparent; }
QMenuBar::item:selected { background:#4a4a4a; }
QMenu { background:#2b2b2b; border:1px solid #1e1e1e; }
QMenu::item { padding:5px 26px 5px 20px; }
QMenu::item:selected { background:#2d5a88; }
QMenu::separator { height:1px; background:#1e1e1e; margin:3px 0; }
QListWidget { background:#1e1e1e; border:1px solid #1a1a1a; outline:0; }
QListWidget::item { padding:2px; }
QListWidget::item:selected { background:#2d5a88; }
QPushButton { background:#383838; border:1px solid #1e1e1e; padding:6px 10px; border-radius:2px; }
QPushButton:hover { background:#454545; }
QPushButton:pressed, QPushButton:checked { background:#2d5a88; }
QPushButton:disabled { color:#777; }
QPushButton[active="true"] { background:#8a2a2a; }
QToolButton { background:#383838; border:1px solid #1e1e1e; border-radius:2px; padding:2px 5px; }
QToolButton:hover { background:#454545; }
QToolButton:checked { background:#2d5a88; }
QLineEdit, QSpinBox, QComboBox, QDoubleSpinBox { background:#1e1e1e; border:1px solid #1a1a1a; padding:3px; border-radius:2px; }
QComboBox QAbstractItemView { background:#1e1e1e; selection-background-color:#2d5a88; }
QSlider::groove:horizontal { height:4px; background:#1e1e1e; border-radius:2px; }
QSlider::handle:horizontal { width:12px; margin:-5px 0; background:#cfcfcf; border-radius:6px; }
QSlider::sub-page:horizontal { background:#2d5a88; border-radius:2px; }
QSlider::groove:vertical { width:4px; background:#1e1e1e; border-radius:2px; }
QSlider::handle:vertical { height:10px; margin:0 -5px; background:#cfcfcf; border-radius:3px; }
QStatusBar { background:#383838; }
QStatusBar QLabel { background:transparent; padding:0 10px; }
QGroupBox { border:1px solid #1e1e1e; margin-top:8px; padding-top:8px; }
QGroupBox::title { subcontrol-origin:margin; left:8px; }
QTabWidget::pane { border:1px solid #1e1e1e; }
QTabBar::tab { background:#383838; padding:5px 12px; }
QTabBar::tab:selected { background:#2d5a88; }
QToolTip { background:#1e1e1e; color:#e0e0e0; border:1px solid #444; }
"""
