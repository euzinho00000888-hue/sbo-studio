"""Diálogos: fonte, filtros (Chroma Key), conta-gotas, configurações e transmissão."""
import cv2
import mss
import numpy as np
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QFont, QImage, QPixmap
from PySide6.QtWidgets import (QCheckBox, QColorDialog, QComboBox, QDialog, QDialogButtonBox,
                               QFileDialog, QFontComboBox, QFormLayout, QGroupBox, QHBoxLayout,
                               QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox,
                               QPlainTextEdit, QPushButton, QSlider, QSpinBox, QVBoxLayout,
                               QWidget)

from .audio import input_device_names
from .config import DEFAULTS, KEY_PRESETS, SIZED_KINDS
from .core import list_windows

KIND_LABEL = {
    "monitor": "Captura de monitor", "region": "Região da tela",
    "window": "Captura de janela", "camera": "Dispositivo de captura de vídeo",
    "image": "Imagem", "slideshow": "Apresentação de slides", "video": "Arquivo de vídeo",
    "text": "Texto", "clock": "Relógio (data e hora)", "timer": "Cronômetro / Contagem regressiva",
    "color": "Cor sólida", "gradient": "Gradiente",
}
KIND_ICON = {
    "monitor": "🖥", "region": "⛶", "window": "🗔", "camera": "📷", "image": "🖼",
    "slideshow": "🎞", "video": "🎬", "text": "🅣", "clock": "🕒", "timer": "⏱",
    "color": "🟦", "gradient": "🌈",
}
# ordem e grupos do menu "+"
KIND_MENU = [
    ("Captura", ("monitor", "region", "window", "camera")),
    ("Mídia", ("image", "slideshow", "video")),
    ("Texto", ("text", "clock", "timer")),
    ("Cores", ("color", "gradient")),
]
CLOCK_FORMATS = ["%H:%M:%S", "%H:%M", "%d/%m/%Y", "%d/%m/%Y %H:%M:%S", "%A, %d de %B de %Y",
                 "%I:%M %p"]


def _buttons(dlg, ok="OK"):
    bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    bb.button(QDialogButtonBox.Ok).setText(ok)
    bb.button(QDialogButtonBox.Cancel).setText("Cancelar")
    bb.accepted.connect(dlg.accept)
    bb.rejected.connect(dlg.reject)
    return bb


class ColorButton(QPushButton):
    """Botão que mostra a cor atual e abre o seletor de cores."""

    def __init__(self, rgb):
        super().__init__()
        self.rgb = tuple(int(v) for v in rgb)
        self.clicked.connect(self.pick)
        self.paint()

    def paint(self):
        r, g, b = self.rgb
        lum = 0.299 * r + 0.587 * g + 0.114 * b
        self.setText(f"#{r:02X}{g:02X}{b:02X}")
        self.setStyleSheet(f"background:rgb({r},{g},{b}); color:{'#000' if lum > 140 else '#fff'};")

    def pick(self):
        c = QColorDialog.getColor(QColor(*self.rgb), self.window(), "Escolher cor")
        if c.isValid():
            self.rgb = (c.red(), c.green(), c.blue())
            self.paint()

    def value(self):
        return list(self.rgb)


def _spin(lo, hi, val, suffix=""):
    sp = QSpinBox()
    sp.setRange(lo, hi)
    sp.setValue(int(val))
    if suffix:
        sp.setSuffix(suffix)
    return sp


def _file_row(edit, title, flt="", folder=False):
    """Linha 'campo + botão procurar'."""
    row = QHBoxLayout()
    btn = QPushButton("…")
    btn.setMaximumWidth(30)

    def browse():
        if folder:
            p = QFileDialog.getExistingDirectory(btn, title, edit.text())
        else:
            p, _ = QFileDialog.getOpenFileName(btn, title, edit.text(), flt)
        if p:
            edit.setText(p)
    btn.clicked.connect(browse)
    row.addWidget(edit, 1)
    row.addWidget(btn)
    return row


class TextStyleForm:
    """Linhas de formulário com o estilo de texto (fonte, cor, contorno, fundo...)."""

    def __init__(self, form, p):
        self.family = QFontComboBox()
        self.family.setCurrentFont(QFont(p["family"]))
        self.size = _spin(6, 600, p["size"], " px")
        self.color = ColorButton(p["color"])
        self.bold = QCheckBox("Negrito")
        self.bold.setChecked(p["bold"])
        self.italic = QCheckBox("Itálico")
        self.italic.setChecked(p["italic"])
        self.align = QComboBox()
        for label, key in (("Esquerda", "left"), ("Centro", "center"), ("Direita", "right")):
            self.align.addItem(label, key)
        self.align.setCurrentIndex(max(0, self.align.findData(p["align"])))
        self.outline = _spin(0, 40, p["outline"], " px")
        self.outline_color = ColorButton(p["outline_color"])
        self.shadow = QCheckBox("Sombra")
        self.shadow.setChecked(p["shadow"])
        self.bg = QCheckBox("Fundo")
        self.bg.setChecked(p["bg"])
        self.bg_color = ColorButton(p["bg_color"])
        self.bg_alpha = _spin(0, 100, p["bg_alpha"], " %")

        form.addRow("Fonte:", self.family)
        form.addRow("Tamanho:", self.size)
        form.addRow("Cor do texto:", self.color)
        r = QHBoxLayout()
        r.addWidget(self.bold)
        r.addWidget(self.italic)
        r.addWidget(self.shadow)
        form.addRow("Estilo:", r)
        form.addRow("Alinhamento:", self.align)
        o = QHBoxLayout()
        o.addWidget(self.outline)
        o.addWidget(self.outline_color)
        form.addRow("Contorno:", o)
        b = QHBoxLayout()
        b.addWidget(self.bg)
        b.addWidget(self.bg_color)
        b.addWidget(self.bg_alpha)
        form.addRow("Fundo:", b)

    def value(self):
        return {
            "family": self.family.currentFont().family(), "size": self.size.value(),
            "color": self.color.value(), "bold": self.bold.isChecked(),
            "italic": self.italic.isChecked(), "align": self.align.currentData(),
            "outline": self.outline.value(), "outline_color": self.outline_color.value(),
            "shadow": self.shadow.isChecked(), "bg": self.bg.isChecked(),
            "bg_color": self.bg_color.value(), "bg_alpha": self.bg_alpha.value(),
        }


class SourceDialog(QDialog):
    def __init__(self, parent, kind, src=None, default_name="", base=(1920, 1080)):
        super().__init__(parent)
        self.kind = kind
        self.setWindowTitle("Propriedades" if src else f"Adicionar: {KIND_LABEL[kind]}")
        self.setMinimumWidth(460)
        form = QFormLayout(self)
        self.name = QLineEdit(src.name if src else default_name)
        form.addRow("Nome:", self.name)
        p = {**DEFAULTS.get(kind, {}), **(src.param if src else {})}
        if not src and kind in SIZED_KINDS:
            p["w"], p["h"] = base
        build = getattr(self, "build_" + kind)
        build(form, p)
        form.addRow(_buttons(self))

    # ---- captura
    def build_monitor(self, form, p):
        self.combo = self._monitor_combo(p)
        form.addRow("Monitor:", self.combo)

    @staticmethod
    def _monitor_combo(p):
        combo = QComboBox()
        with mss.mss() as s:
            for i, m in enumerate(s.monitors[1:], 1):
                combo.addItem(f"Monitor {i}: {m['width']}x{m['height']}", i)
        combo.setCurrentIndex(max(0, combo.findData(p.get("index", 1))))
        return combo

    def build_region(self, form, p):
        self.combo = self._monitor_combo(p)
        self.rx, self.ry = _spin(0, 20000, p["x"], " px"), _spin(0, 20000, p["y"], " px")
        self.rw, self.rh = _spin(16, 20000, p["w"], " px"), _spin(16, 20000, p["h"], " px")
        form.addRow("Monitor:", self.combo)
        form.addRow("X (esquerda):", self.rx)
        form.addRow("Y (topo):", self.ry)
        form.addRow("Largura:", self.rw)
        form.addRow("Altura:", self.rh)

    def build_window(self, form, p):
        self.combo = QComboBox()
        for h, t in list_windows():
            self.combo.addItem(t[:80], (h, t))
        if p.get("title"):
            i = self.combo.findText(p["title"][:80])
            if i < 0:
                self.combo.addItem(p["title"][:80], (p.get("hwnd", 0), p["title"]))
                i = self.combo.count() - 1
            self.combo.setCurrentIndex(i)
        form.addRow("Janela:", self.combo)

    def build_camera(self, form, p):
        self.spin = _spin(0, 9, p["index"])
        form.addRow("Dispositivo nº:", self.spin)

    # ---- mídia
    def build_image(self, form, p):
        self.path = QLineEdit(p["path"])
        form.addRow("Arquivo:", _file_row(
            self.path, "Escolher imagem",
            "Imagens (*.png *.jpg *.jpeg *.bmp *.webp *.gif *.tif *.tiff *.svg);;Todos (*.*)"))
        form.addRow("", QLabel("Aceita PNG com transparência e GIF/WebP animados."))

    def build_slideshow(self, form, p):
        self.folder = QLineEdit(p["folder"])
        self.interval = _spin(1, 3600, p["interval"], " s")
        self.shuffle = QCheckBox("Ordem aleatória")
        self.shuffle.setChecked(p["shuffle"])
        self.sw, self.sh = _spin(16, 8000, p["w"], " px"), _spin(16, 8000, p["h"], " px")
        form.addRow("Pasta de imagens:", _file_row(self.folder, "Escolher pasta", folder=True))
        form.addRow("Tempo por imagem:", self.interval)
        form.addRow("", self.shuffle)
        form.addRow("Largura:", self.sw)
        form.addRow("Altura:", self.sh)

    def build_video(self, form, p):
        self.path = QLineEdit(p["path"])
        self.loop = QCheckBox("Repetir (loop)")
        self.loop.setChecked(p["loop"])
        form.addRow("Arquivo:", _file_row(
            self.path, "Escolher vídeo",
            "Vídeos (*.mp4 *.mkv *.avi *.mov *.webm *.wmv *.flv *.m4v);;Todos (*.*)"))
        form.addRow("", self.loop)
        form.addRow("", QLabel("O vídeo é exibido sem áudio."))

    # ---- texto
    def build_text(self, form, p):
        self.text = QPlainTextEdit(p["text"])
        self.text.setMinimumHeight(80)
        self.file = QLineEdit(p["file"])
        form.addRow("Texto:", self.text)
        form.addRow("Ler de arquivo (opcional):", _file_row(
            self.file, "Escolher arquivo de texto", "Texto (*.txt);;Todos (*.*)"))
        self.style = TextStyleForm(form, p)

    def build_clock(self, form, p):
        self.fmt = QComboBox()
        self.fmt.setEditable(True)
        self.fmt.addItems(CLOCK_FORMATS)
        self.fmt.setCurrentText(p["fmt"])
        form.addRow("Formato:", self.fmt)
        form.addRow("", QLabel("%H hora · %M minuto · %S segundo · %d dia · %m mês · %Y ano"))
        self.style = TextStyleForm(form, p)

    def build_timer(self, form, p):
        self.mode = QComboBox()
        self.mode.addItem("Contagem regressiva", "countdown")
        self.mode.addItem("Cronômetro (progressivo)", "stopwatch")
        self.mode.setCurrentIndex(max(0, self.mode.findData(p["mode"])))
        sec = int(p["seconds"])
        self.th, self.tm, self.ts = (_spin(0, 99, sec // 3600, " h"),
                                     _spin(0, 59, sec % 3600 // 60, " min"),
                                     _spin(0, 59, sec % 60, " s"))
        row = QHBoxLayout()
        for w in (self.th, self.tm, self.ts):
            row.addWidget(w)
        self.end_text = QLineEdit(p["end_text"])
        form.addRow("Modo:", self.mode)
        form.addRow("Duração (regressiva):", row)
        form.addRow("Texto ao terminar:", self.end_text)
        self.style = TextStyleForm(form, p)

    # ---- cores
    def _size_rows(self, form, p):
        self.sw, self.sh = _spin(16, 8000, p["w"], " px"), _spin(16, 8000, p["h"], " px")
        form.addRow("Largura:", self.sw)
        form.addRow("Altura:", self.sh)

    def build_color(self, form, p):
        self.c1 = ColorButton(p["color"])
        self.alpha = _spin(0, 100, p["alpha"], " %")
        form.addRow("Cor:", self.c1)
        form.addRow("Opacidade:", self.alpha)
        self._size_rows(form, p)

    def build_gradient(self, form, p):
        self.c1, self.c2 = ColorButton(p["color"]), ColorButton(p["color2"])
        self.angle = _spin(0, 359, p["angle"], " °")
        form.addRow("Cor inicial:", self.c1)
        form.addRow("Cor final:", self.c2)
        form.addRow("Ângulo:", self.angle)
        form.addRow("", QLabel("0° = esquerda→direita · 90° = cima→baixo"))
        self._size_rows(form, p)

    # ---- resultado
    def accept(self):
        missing = {"image": "uma imagem", "video": "um vídeo"}
        if self.kind in missing and not self.path.text().strip():
            QMessageBox.warning(self, "Fonte", f"Escolha {missing[self.kind]}.")
            return
        if self.kind == "slideshow" and not self.folder.text().strip():
            QMessageBox.warning(self, "Fonte", "Escolha a pasta com as imagens.")
            return
        super().accept()

    def result_data(self):
        k = self.kind
        name = self.name.text().strip() or KIND_LABEL[k]
        if k == "monitor":
            param = {"index": self.combo.currentData() or 1}
        elif k == "region":
            param = {"index": self.combo.currentData() or 1, "x": self.rx.value(),
                     "y": self.ry.value(), "w": self.rw.value(), "h": self.rh.value()}
        elif k == "window":
            d = self.combo.currentData()
            param = {"hwnd": d[0], "title": d[1]} if d else {}
        elif k == "camera":
            param = {"index": self.spin.value()}
        elif k == "image":
            param = {"path": self.path.text().strip()}
        elif k == "slideshow":
            param = {"folder": self.folder.text().strip(), "interval": self.interval.value(),
                     "shuffle": self.shuffle.isChecked(), "w": self.sw.value(), "h": self.sh.value()}
        elif k == "video":
            param = {"path": self.path.text().strip(), "loop": self.loop.isChecked()}
        elif k == "text":
            param = {**self.style.value(), "text": self.text.toPlainText(),
                     "file": self.file.text().strip()}
        elif k == "clock":
            param = {**self.style.value(), "fmt": self.fmt.currentText()}
        elif k == "timer":
            secs = self.th.value() * 3600 + self.tm.value() * 60 + self.ts.value()
            param = {**self.style.value(), "mode": self.mode.currentData(),
                     "seconds": max(1, secs), "end_text": self.end_text.text()}
        elif k == "color":
            param = {"color": self.c1.value(), "alpha": self.alpha.value(),
                     "w": self.sw.value(), "h": self.sh.value()}
        else:  # gradient
            param = {"color": self.c1.value(), "color2": self.c2.value(),
                     "angle": self.angle.value(), "w": self.sw.value(), "h": self.sh.value()}
        return name, param


class PickLabel(QLabel):
    picked = Signal(int, int)

    def mouseReleaseEvent(self, e):
        self.picked.emit(int(e.position().x()), int(e.position().y()))


class EyedropperDialog(QDialog):
    """Mostra o último frame bruto da fonte; clique para escolher a cor-chave."""

    def __init__(self, parent, frame):
        super().__init__(parent)
        self.setWindowTitle("Conta-gotas: clique na cor do fundo")
        self.rgb = None
        if frame.shape[2] == 4:
            frame = np.ascontiguousarray(frame[..., :3])
        h, w = frame.shape[:2]
        self.scale = min(1.0, 900 / w, 520 / h)
        small = cv2.resize(frame, (int(w * self.scale), int(h * self.scale)))
        self.small = small
        img = QImage(small.data, small.shape[1], small.shape[0], small.shape[1] * 3,
                     QImage.Format_BGR888).copy()
        lay = QVBoxLayout(self)
        self.lbl = PickLabel()
        self.lbl.setPixmap(QPixmap.fromImage(img))
        self.lbl.setFixedSize(img.width(), img.height())
        self.lbl.setCursor(Qt.CrossCursor)
        self.lbl.picked.connect(self.on_pick)
        lay.addWidget(self.lbl)

    def on_pick(self, x, y):
        h, w = self.small.shape[:2]
        x, y = max(0, min(w - 1, x)), max(0, min(h - 1, y))
        b, g, r = (int(v) for v in self.small[y, x])
        self.rgb = (r, g, b)
        self.accept()


class FiltersDialog(QDialog):
    """Não modal: ajustes aplicados em tempo real no preview."""

    def __init__(self, parent, src):
        super().__init__(parent)
        self.src, self.ch = src, src.chroma
        self.setWindowTitle(f"Filtros para '{src.name}'")
        self.resize(700, 560)
        root = QHBoxLayout(self)
        left = QListWidget()
        left.setMaximumWidth(210)
        self.item = QListWidgetItem("Chroma Key (Tela Verde)")
        self.item.setFlags(self.item.flags() | Qt.ItemIsUserCheckable)
        self.item.setCheckState(Qt.Checked if self.ch.enabled else Qt.Unchecked)
        left.addItem(self.item)
        left.setCurrentRow(0)
        left.itemChanged.connect(lambda it: self._set("enabled", it.checkState() == Qt.Checked))
        root.addWidget(left)

        right = QVBoxLayout()
        form = QFormLayout()
        self.preset = QComboBox()
        self.preset.addItems(list(KEY_PRESETS) + ["Personalizado"])
        self.preset.setCurrentText(self.ch.preset)
        self.preset.currentTextChanged.connect(self.on_preset)
        form.addRow("Tipo de cor chave:", self.preset)
        crow = QHBoxLayout()
        self.color_btn = QPushButton("Cor…")
        self.color_btn.clicked.connect(self.pick_color)
        self.drop_btn = QPushButton("Conta-gotas")
        self.drop_btn.clicked.connect(self.eyedropper)
        crow.addWidget(self.color_btn)
        crow.addWidget(self.drop_btn)
        form.addRow("Cor personalizada:", crow)
        for label, attr in (("Similaridade", "similarity"), ("Suavidade", "smoothness"),
                            ("Redução de derramamento de cor", "spill")):
            form.addRow(label + ":", self._slider(self.ch, attr, 1, 1000))
        right.addLayout(form)

        box = QGroupBox("Aparência")
        af = QFormLayout(box)
        for label, attr, lo, hi in (("Opacidade (%)", "opacity", 0, 100),
                                    ("Brilho", "brightness", -100, 100),
                                    ("Contraste (%)", "contrast", 0, 300),
                                    ("Saturação (%)", "saturation", 0, 300)):
            af.addRow(label + ":", self._slider(self.src, attr, lo, hi))
        reset = QPushButton("Restaurar aparência")
        reset.clicked.connect(self.reset_look)
        af.addRow(reset)
        right.addWidget(box)
        right.addStretch(1)
        close = QPushButton("Fechar")
        close.clicked.connect(self.close)
        right.addWidget(close, 0, Qt.AlignRight)
        root.addLayout(right, 1)
        self.update_swatch()

    def _set(self, attr, val):
        setattr(self.ch, attr, val)

    def _slider(self, obj, attr, lo, hi):
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        sl = QSlider(Qt.Horizontal)
        sl.setRange(lo, hi)
        sp = QSpinBox()
        sp.setRange(lo, hi)
        v = getattr(obj, attr)
        sl.setValue(v)
        sp.setValue(v)
        sl.valueChanged.connect(sp.setValue)
        sp.valueChanged.connect(sl.setValue)
        sp.valueChanged.connect(lambda x: setattr(obj, attr, x))
        self.look_widgets = getattr(self, "look_widgets", [])
        if obj is self.src:
            self.look_widgets.append((sp, attr))
        h.addWidget(sl, 1)
        h.addWidget(sp)
        return w

    def reset_look(self):
        defaults = {"opacity": 100, "brightness": 0, "contrast": 100, "saturation": 100}
        for sp, attr in self.look_widgets:
            sp.setValue(defaults[attr])

    def update_swatch(self):
        r, g, b = self.ch.key_rgb()
        self.color_btn.setStyleSheet(f"background:rgb({r},{g},{b}); color:{'#000' if g > 128 else '#fff'};")

    def on_preset(self, text):
        self.ch.preset = text
        self.update_swatch()

    def set_custom(self, rgb):
        self.ch.color = tuple(rgb)
        self.ch.preset = "Personalizado"
        self.preset.blockSignals(True)
        self.preset.setCurrentText("Personalizado")
        self.preset.blockSignals(False)
        self.update_swatch()

    def pick_color(self):
        r, g, b = self.ch.key_rgb()
        c = QColorDialog.getColor(QColor(r, g, b), self, "Cor chave")
        if c.isValid():
            self.set_custom((c.red(), c.green(), c.blue()))

    def eyedropper(self):
        if self.src.last_raw is None:
            return
        d = EyedropperDialog(self, self.src.last_raw.copy())
        if d.exec() and d.rgb:
            self.set_custom(d.rgb)


class SettingsDialog(QDialog):
    RES = ["1920x1080", "1600x900", "1280x720", "1024x576", "854x480"]

    def __init__(self, parent, cfg):
        super().__init__(parent)
        self.cfg = cfg
        self.setWindowTitle("Configurações")
        self.setMinimumWidth(460)
        form = QFormLayout(self)
        self.base = QComboBox()
        self.base.setEditable(True)
        self.base.addItems(self.RES)
        self.base.setCurrentText("x".join(map(str, cfg["base"])))
        self.out = QComboBox()
        self.out.setEditable(True)
        self.out.addItems(self.RES)
        self.out.setCurrentText("x".join(map(str, cfg["out"])))
        self.fps = QSpinBox()
        self.fps.setRange(5, 120)
        self.fps.setValue(cfg["fps"])
        self.vb = QSpinBox()
        self.vb.setRange(500, 50000)
        self.vb.setSuffix(" kbps")
        self.vb.setValue(cfg["vbitrate"])
        self.ab = QSpinBox()
        self.ab.setRange(64, 320)
        self.ab.setSuffix(" kbps")
        self.ab.setValue(cfg["abitrate"])
        self.fmt = QComboBox()
        self.fmt.addItems(["mp4", "mkv"])
        self.fmt.setCurrentText(cfg["fmt"])
        self.folder = QLineEdit(cfg["folder"])
        fb = QPushButton("…")
        fb.setMaximumWidth(30)
        fb.clicked.connect(self.browse)
        frow = QHBoxLayout()
        frow.addWidget(self.folder)
        frow.addWidget(fb)
        self.mic = QComboBox()
        self.mic.addItem("Padrão do sistema", "")
        for n in input_device_names():
            self.mic.addItem(n, n)
        i = self.mic.findData(cfg["mic_device"])
        self.mic.setCurrentIndex(max(0, i))
        self.desk = QCheckBox("Capturar áudio do desktop (loopback)")
        self.desk.setChecked(cfg["desktop_audio"])
        form.addRow("Resolução base (tela):", self.base)
        form.addRow("Resolução de saída:", self.out)
        form.addRow("FPS:", self.fps)
        form.addRow("Bitrate de vídeo:", self.vb)
        form.addRow("Bitrate de áudio:", self.ab)
        form.addRow("Formato de gravação:", self.fmt)
        form.addRow("Pasta de saída:", frow)
        form.addRow("Microfone:", self.mic)
        form.addRow("", self.desk)
        form.addRow(_buttons(self, "Aplicar"))

    def browse(self):
        d = QFileDialog.getExistingDirectory(self, "Pasta de saída", self.folder.text())
        if d:
            self.folder.setText(d)

    @staticmethod
    def _res(text, fallback):
        try:
            w, h = text.lower().replace(" ", "").split("x")
            return [max(16, int(w)), max(16, int(h))]
        except Exception:
            return fallback

    def apply(self):
        c = self.cfg
        c["base"] = self._res(self.base.currentText(), c["base"])
        c["out"] = self._res(self.out.currentText(), c["out"])
        c["fps"], c["vbitrate"], c["abitrate"] = self.fps.value(), self.vb.value(), self.ab.value()
        c["fmt"], c["folder"] = self.fmt.currentText(), self.folder.text()
        c["mic_device"], c["desktop_audio"] = self.mic.currentData() or "", self.desk.isChecked()


class StreamDialog(QDialog):
    def __init__(self, parent, url):
        super().__init__(parent)
        self.setWindowTitle("Iniciar transmissão")
        self.setMinimumWidth(460)
        form = QFormLayout(self)
        self.url = QLineEdit(url)
        self.key = QLineEdit()
        self.key.setEchoMode(QLineEdit.Password)
        form.addRow("URL do servidor (RTMP):", self.url)
        form.addRow("Chave de transmissão:", self.key)
        form.addRow(_buttons(self, "Iniciar"))

    def target(self):
        return self.url.text().strip().rstrip("/") + "/" + self.key.text().strip()
