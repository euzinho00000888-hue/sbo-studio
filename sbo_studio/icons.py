"""Ícones vetoriais (SVG embutido) – substituem os emojis da interface.

Os ícones são desenhados em tempo de execução com QSvgRenderer, então não há
arquivos de imagem para empacotar e eles ficam nítidos em qualquer DPI.
"""
from functools import lru_cache

from PySide6.QtCore import QByteArray, Qt
from PySide6.QtGui import QBrush, QColor, QIcon, QLinearGradient, QPainter, QPen, QPixmap
from PySide6.QtSvg import QSvgRenderer

NORMAL = "#e0e0e0"
DISABLED = "#6b6b6b"

_SVG = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
        'stroke="{c}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">{body}</svg>')

# "CUR" é trocado pela cor do ícone (usado nas formas preenchidas)
_BODY = {
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "minus": '<path d="M5 12h14"/>',
    "up": '<path d="M12 19V5M5 12l7-7 7 7"/>',
    "down": '<path d="M12 5v14M19 12l-7 7-7-7"/>',
    "eye": '<path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
    "eye-off": ('<path d="M2 12s3.6-7 10-7c2 0 3.8.6 5.3 1.5M22 12s-3.6 7-10 7c-2 0-3.8-.6-5.3-1.5"/>'
                '<path d="M9.9 9.9a3 3 0 0 0 4.2 4.2"/><path d="M3 3l18 18"/>'),
    "lock": '<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/>',
    "unlock": '<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 7.5-2"/>',
    "settings": ('<circle cx="12" cy="12" r="3"/><circle cx="12" cy="12" r="6.6"/>'
                 '<path d="M12 2.5V5.4M12 18.6v2.9M2.5 12h2.9M18.6 12h2.9M5.3 5.3l2 2M16.7 16.7l2 2'
                 'M5.3 18.7l2-2M16.7 7.3l2-2"/>'),
    "filter": '<path d="M3 4h18l-7 8.5V19l-4 2v-8.5z"/>',
    "volume": ('<path d="M11 5L6 9H3v6h3l5 4z"/>'
               '<path d="M15.5 8.5a5 5 0 0 1 0 7M18.5 5.5a9 9 0 0 1 0 13"/>'),
    "volume-off": '<path d="M11 5L6 9H3v6h3l5 4z"/><path d="M16 9l5 6M21 9l-5 6"/>',
    "record": '<circle cx="12" cy="12" r="7" fill="CUR"/>',
    "stop": '<rect x="6" y="6" width="12" height="12" rx="1.5" fill="CUR"/>',
    "play": '<path d="M7 5l12 7-12 7z" fill="CUR"/>',
    "broadcast": ('<circle cx="12" cy="12" r="1.8" fill="CUR"/>'
                  '<path d="M8 8a5.6 5.6 0 0 0 0 8M16 8a5.6 5.6 0 0 1 0 8M5 5a9.8 9.8 0 0 0 0 14M19 5a9.8 9.8 0 0 1 0 14"/>'),
    "studio": '<rect x="3" y="5" width="8" height="14" rx="1.5"/><rect x="13" y="5" width="8" height="14" rx="1.5"/>',
    "exit": '<path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4M16 17l5-5-5-5M21 12H9"/>',
    "screenshot": ('<path d="M4 8h3l2-3h6l2 3h3a1 1 0 0 1 1 1v9a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V9a1 1 0 0 1 1-1z"/>'
                   '<circle cx="12" cy="13" r="3.5"/>'),
    "monitor": '<rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 21h8M12 16v5"/>',
    "window": '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 9h18"/>',
    "camera": '<circle cx="12" cy="10" r="6"/><circle cx="12" cy="10" r="2"/><path d="M8 21h8M12 16v5"/>',
    "image": '<rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="9" cy="10" r="1.5"/><path d="M21 16l-5-5-9 9"/>',
    "color": '<rect x="4" y="4" width="16" height="16" rx="2" fill="CUR"/>',
    "text": '<path d="M5 6V4h14v2M12 4v16M9 20h6"/>',
    "copy": '<rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15V6a2 2 0 0 1 2-2h9"/>',
    "folder": '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
    "refresh": '<path d="M20 11a8 8 0 0 0-14.5-3.5M4 4v4h4M4 13a8 8 0 0 0 14.5 3.5M20 20v-4h-4"/>',
    "eyedropper": '<path d="M13 6l5 5M4 20l1-4L15 6l3 3L8 19z"/><path d="M15 6l2.5-2.5a2 2 0 0 1 3 3L18 9"/>',
    "trash": '<path d="M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3"/>',
    "fit": '<path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5"/>',
    "center": '<circle cx="12" cy="12" r="3"/><path d="M12 3v4M12 17v4M3 12h4M17 12h4"/>',
    "layers": '<path d="M12 3l9 5-9 5-9-5z"/><path d="M3 13l9 5 9-5"/>',
    "pencil": '<path d="M4 20l1-4L16 5l3 3L8 19z"/>',
    "mic": '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/>',
    "resize": '<path d="M4 4h6M4 4v6M20 20h-6M20 20v-6M4 4l6 6M20 20l-6-6"/>',
    "pin": '<path d="M9 4h6l-1 6 3 3H7l3-3zM12 13v8"/>',
    "info": '<circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7.5v.01"/>',
}


def _render(name, color, size):
    body = _BODY[name].replace("CUR", color)
    svg = _SVG.format(c=color, body=body)
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    renderer.render(p)
    p.end()
    return pm


@lru_cache(maxsize=None)
def icon(name, color=NORMAL):
    """QIcon do ícone `name` na cor `color` (com variante desabilitada em cinza)."""
    ic = QIcon()
    for size in (16, 24, 32, 48):
        ic.addPixmap(_render(name, color, size), QIcon.Normal)
        ic.addPixmap(_render(name, DISABLED, size), QIcon.Disabled)
    return ic


def app_icon():
    """Ícone do aplicativo (janela/barra de tarefas): anel azul com ponto de gravação."""
    ic = QIcon()
    for s in (16, 24, 32, 48, 64, 128, 256):
        pm = QPixmap(s, s)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        bg = QLinearGradient(0, 0, s, s)
        bg.setColorAt(0, QColor("#2b3038"))
        bg.setColorAt(1, QColor("#14171b"))
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(bg))
        p.drawRoundedRect(0, 0, s, s, s * 0.22, s * 0.22)
        ring = QLinearGradient(0, 0, s, s)
        ring.setColorAt(0, QColor("#59b0ff"))
        ring.setColorAt(1, QColor("#2556c4"))
        p.setPen(QPen(QBrush(ring), max(1.5, s * 0.1)))
        p.setBrush(Qt.NoBrush)
        r = s * 0.29
        p.drawEllipse(s / 2 - r, s / 2 - r, 2 * r, 2 * r)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#ff3b3b"))
        d = s * 0.13
        p.drawEllipse(s / 2 - d, s / 2 - d, 2 * d, 2 * d)
        p.end()
        ic.addPixmap(pm)
    return ic
