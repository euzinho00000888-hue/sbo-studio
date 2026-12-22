"""Widgets customizados: preview interativo (estilo OBS), VU meter e canal do mixer."""
from PySide6.QtCore import Qt, QPointF, QRectF, QSize, Signal
from PySide6.QtGui import QColor, QCursor, QFont, QImage, QPainter, QPen, QBrush, QLinearGradient
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QMenu, QSlider, QToolButton,
                               QVBoxLayout, QWidget)

from .icons import icon

# índices das alças: 0 TL, 1 T, 2 TR, 3 R, 4 BR, 5 B, 6 BL, 7 L
LEFT, RIGHT = (0, 6, 7), (2, 3, 4)
TOP, BOTTOM = (0, 1, 2), (4, 5, 6)
CORNERS = (0, 2, 4, 6)
CURSORS = {0: Qt.SizeFDiagCursor, 4: Qt.SizeFDiagCursor, 2: Qt.SizeBDiagCursor, 6: Qt.SizeBDiagCursor,
           1: Qt.SizeVerCursor, 5: Qt.SizeVerCursor, 3: Qt.SizeHorCursor, 7: Qt.SizeHorCursor}
HS = 10  # lado da alça em px


class PreviewWidget(QWidget):
    def __init__(self, main, editable=True, title=""):
        super().__init__()
        self.main, self.editable, self.title = main, editable, title
        self.image = None
        self.mode = None
        self.drag_src = None
        self.hidx = -1
        self.guides = []          # guias de ímã: ("v", x) / ("h", y) em coordenadas da tela
        self.orig = (0, 0, 0, 0)
        self.start = QPointF()
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMinimumSize(320, 180)

    # ---- geometria
    def scene(self):
        return self.main.edit_scene if self.editable else self.main.engine.program

    def canvas_rect(self):
        cw, ch = self.main.cfg["base"]
        top = 18 if self.title else 0
        m = 8
        aw, ah = self.width() - 2 * m, self.height() - 2 * m - top
        s = max(0.01, min(aw / cw, ah / ch))
        w, h = cw * s, ch * s
        return QRectF((self.width() - w) / 2, m + top + (ah - h) / 2, w, h)

    def scale(self):
        return self.canvas_rect().width() / self.main.cfg["base"][0]

    def to_canvas(self, p):
        r, s = self.canvas_rect(), self.scale()
        return QPointF((p.x() - r.x()) / s, (p.y() - r.y()) / s)

    def src_rect(self, src):
        r, s = self.canvas_rect(), self.scale()
        return QRectF(r.x() + src.x * s, r.y() + src.y * s, src.w * s, src.h * s)

    @staticmethod
    def handle_points(rc):
        l, t, r, b = rc.left(), rc.top(), rc.right(), rc.bottom()
        cx, cy = rc.center().x(), rc.center().y()
        return [QPointF(l, t), QPointF(cx, t), QPointF(r, t), QPointF(r, cy),
                QPointF(r, b), QPointF(cx, b), QPointF(l, b), QPointF(l, cy)]

    def hit_handle(self, pt, src):
        for i, hp in enumerate(self.handle_points(self.src_rect(src))):
            if abs(pt.x() - hp.x()) <= HS and abs(pt.y() - hp.y()) <= HS:
                return i
        return -1

    def pick(self, pt):
        cp = self.to_canvas(pt)
        for s in self.scene().sources:
            if s.visible and s.x <= cp.x() <= s.x + s.w and s.y <= cp.y() <= s.y + s.h:
                return s
        return None

    # ---- desenho
    def set_frame(self, bgr):
        h, w = bgr.shape[:2]
        self.image = QImage(bgr.data, w, h, w * 3, QImage.Format_BGR888).copy()
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor("#161616"))
        r = self.canvas_rect()
        sc = self.scene()
        if self.title:
            p.setPen(QColor("#9a9a9a"))
            p.drawText(8, 14, self.title)
        if self.image is not None and sc and any(s.visible for s in sc.sources):
            p.drawImage(r, self.image)
        else:
            p.fillRect(r, QColor("#000000"))
            self.draw_logo(p, r)
        if self.editable and sc:
            sel = self.main.selected
            if sel is not None and sel in sc.sources and sel.w > 0:
                rc = self.src_rect(sel)
                p.setPen(QPen(QColor("#ff0000"), 2))
                p.setBrush(Qt.NoBrush)
                p.drawRect(rc)
                if self.guides:
                    p.setPen(QPen(QColor("#ff3fa4"), 1, Qt.DashLine))
                    sc_ = self.scale()
                    for kind, v in self.guides:
                        if kind == "v":
                            x_ = r.x() + v * sc_
                            p.drawLine(QPointF(x_, r.top()), QPointF(x_, r.bottom()))
                        else:
                            y_ = r.y() + v * sc_
                            p.drawLine(QPointF(r.left(), y_), QPointF(r.right(), y_))
                    p.setPen(QPen(QColor("#ff0000"), 2))
                if not sel.locked:
                    p.setBrush(QBrush(QColor("#ff0000")))
                    p.setPen(Qt.NoPen)
                    for hp in self.handle_points(rc):
                        p.drawRect(QRectF(hp.x() - HS / 2, hp.y() - HS / 2, HS, HS))

    @staticmethod
    def draw_logo(p, r):
        d = min(r.width(), r.height()) * 0.32
        c = r.center()
        g = QLinearGradient(c.x() - d / 2, c.y() - d, c.x() + d / 2, c.y())
        g.setColorAt(0, QColor("#4aa3ff"))
        g.setColorAt(1, QColor("#1b3a8a"))
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(g))
        p.drawEllipse(QRectF(c.x() - d / 2, c.y() - d * 0.95, d, d))
        p.setBrush(QBrush(QColor("#000000")))
        p.drawEllipse(QRectF(c.x() - d * 0.17, c.y() - d * 0.62, d * 0.34, d * 0.34))
        f = QFont("Segoe UI", max(10, int(d * 0.22)), QFont.Bold)
        p.setFont(f)
        p.setPen(QColor("#e6e6e6"))
        p.drawText(QRectF(r.x(), c.y() + d * 0.15, r.width(), d * 0.4), Qt.AlignCenter, "SBO Studio")

    # ---- mouse
    def begin(self, mode, src, pt, hidx):
        self.mode, self.drag_src, self.hidx = mode, src, hidx
        self.orig = (src.x, src.y, src.w, src.h)
        self.start = self.to_canvas(pt)

    def mousePressEvent(self, e):
        if not self.editable:
            return
        self.setFocus()
        pt = e.position()
        sc = self.scene()
        if e.button() == Qt.RightButton:
            hit = self.pick(pt)
            if hit is not None:
                self.main.select_source(hit)
            self.context_menu(e.globalPosition().toPoint())
            return
        if e.button() != Qt.LeftButton:
            return
        sel = self.main.selected
        if sel is not None and sel in sc.sources and not sel.locked and sel.w > 0:
            hi = self.hit_handle(pt, sel)
            if hi >= 0:
                self.begin("resize", sel, pt, hi)
                return
            if self.src_rect(sel).contains(pt):
                self.begin("move", sel, pt, -1)
                return
        hit = self.pick(pt)
        self.main.select_source(hit)
        if hit is not None and not hit.locked:
            self.begin("move", hit, pt, -1)

    def mouseMoveEvent(self, e):
        pt = e.position()
        if self.mode and self.drag_src is not None:
            cp = self.to_canvas(pt)
            s = self.drag_src
            ox, oy, ow, oh = self.orig
            if self.mode == "move":
                nx = ox + cp.x() - self.start.x()
                ny = oy + cp.y() - self.start.y()
                if self.main.cfg.get("snap", True) and not (e.modifiers() & Qt.ControlModifier):
                    nx, ny = self.snap_move(s, nx, ny)
                else:
                    self.guides = []
                s.x, s.y = nx, ny
            else:
                self.resize_to(s, cp, bool(e.modifiers() & Qt.ShiftModifier))
            self.main.refresh_previews()
            return
        if self.editable:
            sel = self.main.selected
            cur = Qt.ArrowCursor
            if sel is not None and sel in self.scene().sources and not sel.locked and sel.w > 0:
                hi = self.hit_handle(pt, sel)
                if hi >= 0:
                    cur = CURSORS[hi]
                elif self.src_rect(sel).contains(pt):
                    cur = Qt.SizeAllCursor
            self.setCursor(QCursor(cur))

    def mouseReleaseEvent(self, e):
        self.mode, self.drag_src = None, None
        if self.guides:
            self.guides = []
            self.update()

    def snap_move(self, s, nx, ny):
        """Ímã nas bordas/centro da tela e das outras fontes (Ctrl desliga)."""
        W, H = self.main.cfg["base"]
        thr = 8.0 / max(self.scale(), 0.01)
        xs, ys = [0.0, W / 2.0, float(W)], [0.0, H / 2.0, float(H)]
        for o in self.scene().sources:
            if o is s or not o.visible or o.w <= 0:
                continue
            xs += [o.x, o.x + o.w / 2.0, o.x + o.w]
            ys += [o.y, o.y + o.h / 2.0, o.y + o.h]
        nx, gx = self._snap_axis(nx, s.w, xs, thr)
        ny, gy = self._snap_axis(ny, s.h, ys, thr)
        self.guides = ([("v", gx)] if gx is not None else []) + ([("h", gy)] if gy is not None else [])
        return nx, ny

    @staticmethod
    def _snap_axis(pos, size, targets, thr):
        best = None
        for off in (0.0, size / 2.0, size):
            for t in targets:
                d = t - (pos + off)
                if abs(d) <= thr and (best is None or abs(d) < abs(best[0])):
                    best = (d, t)
        return (pos + best[0], best[1]) if best else (pos, None)

    def resize_to(self, s, cp, free):
        ox, oy, ow, oh = self.orig
        h = self.hidx
        MIN = 8.0
        if h in CORNERS and not free:
            aspect = ow / oh if oh else 1.0
            ax = ox + ow if h in LEFT else ox
            ay = oy + oh if h in TOP else oy
            sx = -1 if h in LEFT else 1
            sy = -1 if h in TOP else 1
            w = max(MIN, (cp.x() - ax) * sx, (cp.y() - ay) * sy * aspect)
            hh = w / aspect
            s.x, s.y = min(ax, ax + sx * w), min(ay, ay + sy * hh)
            s.w, s.h = w, hh
            return
        x0, y0, x1, y1 = ox, oy, ox + ow, oy + oh
        if h in LEFT:
            x0 = min(cp.x(), x1 - MIN)
        if h in RIGHT:
            x1 = max(cp.x(), x0 + MIN)
        if h in TOP:
            y0 = min(cp.y(), y1 - MIN)
        if h in BOTTOM:
            y1 = max(cp.y(), y0 + MIN)
        s.x, s.y, s.w, s.h = x0, y0, x1 - x0, y1 - y0

    def keyPressEvent(self, e):
        s = self.main.selected
        if not self.editable or s is None or s.locked:
            return super().keyPressEvent(e)
        step = 10 if e.modifiers() & Qt.ShiftModifier else 1
        d = {Qt.Key_Left: (-step, 0), Qt.Key_Right: (step, 0),
             Qt.Key_Up: (0, -step), Qt.Key_Down: (0, step)}.get(e.key())
        if d:
            s.x += d[0]
            s.y += d[1]
            self.main.refresh_previews()
        else:
            super().keyPressEvent(e)

    def context_menu(self, gpos):
        m = QMenu(self)
        sel = self.main.selected
        if sel is not None:
            m.addAction(icon("settings"), "Propriedades", self.main.open_properties)
            m.addAction(icon("filter"), "Filtros", self.main.open_filters)
            m.addAction(icon("copy"), "Duplicar", self.main.duplicate_source)
            m.addSeparator()
            tr = m.addMenu(icon("resize"), "Transformar")
            a1 = tr.addAction(icon("fit"), "Ajustar à tela\tCtrl+F")
            a1.triggered.connect(self.main.fit_to_screen)
            a2 = tr.addAction(icon("center"), "Centralizar na tela\tCtrl+D")
            a2.triggered.connect(self.main.center_on_screen)
            a3 = tr.addAction(icon("monitor"), "Ajustar tela ao tamanho da fonte")
            a3.triggered.connect(self.main.canvas_to_source)
            m.addSeparator()
            m.addAction(icon("trash"), "Remover", self.main.remove_source)
        else:
            m.addAction("Nenhuma fonte selecionada").setEnabled(False)
        m.exec(gpos)


class VUMeter(QWidget):
    def __init__(self, channel):
        super().__init__()
        self.ch = channel
        self.disp = -100.0
        self.setFixedWidth(52)
        self.setMinimumHeight(130)

    def tick(self):
        self.disp = max(self.ch.level_db, self.disp - 2.0)
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        top, bot = 6, self.height() - 6
        h = bot - top
        x0 = 24
        p.fillRect(x0, top, self.width() - x0 - 2, h, QColor("#101010"))
        frac = max(0.0, min(1.0, (self.disp + 60) / 60.0))
        fill = int(h * frac)
        # zonas: verde até -20, amarelo até -9, vermelho depois
        for lo, hi, col in ((-60, -20, "#3fb950"), (-20, -9, "#d4b72a"), (-9, 0, "#e0452f")):
            y_hi = bot - h * (hi + 60) / 60.0
            y_lo = bot - h * (lo + 60) / 60.0
            y_top = max(y_hi, bot - fill)
            if y_top < y_lo:
                p.fillRect(QRectF(x0, y_top, self.width() - x0 - 2, y_lo - y_top), QColor(col))
        p.setPen(QColor("#8a8a8a"))
        p.setFont(QFont("Segoe UI", 7))
        for db in range(0, -61, -10):
            y = bot - h * (db + 60) / 60.0
            p.drawLine(x0 - 4, int(y), x0, int(y))
            p.drawText(0, int(y) - 6, x0 - 6, 12, Qt.AlignRight | Qt.AlignVCenter, str(db))


class MixerChannel(QWidget):
    def __init__(self, channel, on_gear):
        super().__init__()
        self.ch = channel
        v = QVBoxLayout(self)
        v.setContentsMargins(4, 2, 4, 2)
        v.setSpacing(2)
        self.name = QLabel(channel.name)
        self.name.setAlignment(Qt.AlignCenter)
        v.addWidget(self.name)
        self.db_label = QLabel("0.0 dB")
        self.db_label.setAlignment(Qt.AlignCenter)
        v.addWidget(self.db_label)
        row = QHBoxLayout()
        self.meter = VUMeter(channel)
        row.addWidget(self.meter)
        self.fader = QSlider(Qt.Vertical)
        self.fader.setRange(-600, 100)
        self.fader.setValue(0)
        self.fader.valueChanged.connect(self.on_fader)
        row.addWidget(self.fader)
        v.addLayout(row, 1)
        btns = QHBoxLayout()
        self.mute = QToolButton()
        self.mute.setCheckable(True)
        self.mute.setIcon(icon("volume"))
        self.mute.setIconSize(QSize(16, 16))
        self.mute.setToolTip("Silenciar")
        self.mute.toggled.connect(self.on_mute)
        gear = QToolButton()
        gear.setIcon(icon("settings"))
        gear.setIconSize(QSize(16, 16))
        gear.setToolTip("Configurações de áudio")
        gear.clicked.connect(on_gear)
        btns.addWidget(self.mute)
        btns.addWidget(gear)
        v.addLayout(btns)

    def on_fader(self, val):
        self.ch.gain_db = val / 10.0
        self.db_label.setText(f"{val / 10.0:.1f} dB")

    def on_mute(self, on):
        self.ch.muted = on
        self.mute.setIcon(icon("volume-off" if on else "volume"))

    def tick(self):
        self.meter.tick()
