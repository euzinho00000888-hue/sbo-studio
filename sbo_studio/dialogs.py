"""Diálogos: fonte, filtros (Chroma Key), conta-gotas, configurações e transmissão."""
import cv2
import mss
from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPixmap
from PySide6.QtWidgets import (QCheckBox, QColorDialog, QComboBox, QDialog, QDialogButtonBox,
                               QFileDialog, QFontComboBox, QFormLayout, QHBoxLayout, QLabel,
                               QLineEdit, QListWidget, QListWidgetItem, QPlainTextEdit,
                               QPushButton, QSlider, QSpinBox, QStackedWidget, QVBoxLayout,
                               QWidget)

from .audio import input_device_names
from .config import KEY_PRESETS
from .core import list_windows
from .fx import cropped_size
from .icons import icon

KIND_LABEL = {"monitor": "Captura de monitor", "window": "Captura de janela",
              "camera": "Dispositivo de captura de vídeo", "image": "Imagem",
              "color": "Cor sólida", "text": "Texto"}
KIND_ICON = {"monitor": "monitor", "window": "window", "camera": "camera",
             "image": "image", "color": "color", "text": "text"}
ENCODERS = [("x264 (CPU)", "x264"), ("NVENC (placa NVIDIA)", "nvenc"),
            ("QuickSync (Intel)", "qsv"), ("AMF (placa AMD)", "amf")]


def _buttons(dlg, ok="OK"):
    bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    bb.button(QDialogButtonBox.Ok).setText(ok)
    bb.button(QDialogButtonBox.Cancel).setText("Cancelar")
    bb.accepted.connect(dlg.accept)
    bb.rejected.connect(dlg.reject)
    return bb


class ColorButton(QPushButton):
    """Botão que mostra a cor escolhida e abre o seletor de cores."""

    def __init__(self, color="#ffffff"):
        super().__init__()
        self.color = QColor(color)
        self.setFixedWidth(84)
        self.clicked.connect(self.choose)
        self.paint()

    def paint(self):
        fg = "#000" if self.color.lightness() > 128 else "#fff"
        self.setText(self.color.name().upper())
        self.setStyleSheet(f"background:{self.color.name()}; color:{fg};")

    def choose(self):
        c = QColorDialog.getColor(self.color, self, "Escolher cor")
        if c.isValid():
            self.color = c
            self.paint()

    def hex(self):
        return self.color.name()


class SourceDialog(QDialog):
    def __init__(self, parent, kind, src=None, default_name=""):
        super().__init__(parent)
        self.kind = kind
        self.setWindowTitle("Propriedades" if src else f"Adicionar: {KIND_LABEL[kind]}")
        self.setMinimumWidth(440)
        form = QFormLayout(self)
        self.name = QLineEdit(src.name if src else default_name)
        form.addRow("Nome:", self.name)
        p = src.param if src else {}
        if kind == "monitor":
            self.combo = QComboBox()
            with mss.mss() as s:
                for i, m in enumerate(s.monitors[1:], 1):
                    self.combo.addItem(f"Monitor {i}: {m['width']}x{m['height']}", i)
            i = self.combo.findData(p.get("index", 1))
            self.combo.setCurrentIndex(max(0, i))
            form.addRow("Monitor:", self.combo)
            self.cursor = QCheckBox("Capturar cursor do mouse")
            self.cursor.setChecked(bool(p.get("cursor", True)))
            form.addRow("", self.cursor)
        elif kind == "window":
            self.combo = QComboBox()
            self.reload_windows(p)
            refresh = QPushButton()
            refresh.setIcon(icon("refresh"))
            refresh.setIconSize(QSize(16, 16))
            refresh.setToolTip("Atualizar lista de janelas")
            refresh.setFixedWidth(34)
            refresh.clicked.connect(lambda checked=False: self.reload_windows({}))
            row = QHBoxLayout()
            row.addWidget(self.combo, 1)
            row.addWidget(refresh)
            form.addRow("Janela:", row)
            self.client_only = QCheckBox("Somente o conteúdo (sem barra de título, ícone e bordas)")
            self.client_only.setChecked(bool(p.get("client_only", True)))
            self.trim = QCheckBox("Cortar bordas pretas automaticamente")
            self.trim.setChecked(bool(p.get("trim_black", False)))
            self.fallback = QCheckBox("Se a captura vier preta, copiar da tela (janela visível)")
            self.fallback.setChecked(bool(p.get("screen_fallback", False)))
            for c in (self.client_only, self.trim, self.fallback):
                form.addRow("", c)
        elif kind == "camera":
            self.spin = QSpinBox()
            self.spin.setRange(0, 9)
            self.spin.setValue(int(p.get("index", 0)))
            form.addRow("Dispositivo nº:", self.spin)
        elif kind == "image":
            self.path = QLineEdit(p.get("path", ""))
            br = QPushButton()
            br.setIcon(icon("folder"))
            br.setIconSize(QSize(16, 16))
            br.setFixedWidth(34)
            br.clicked.connect(self.browse_image)
            row = QHBoxLayout()
            row.addWidget(self.path, 1)
            row.addWidget(br)
            form.addRow("Arquivo:", row)
        elif kind == "color":
            self.color = ColorButton(p.get("color", "#2d5a88"))
            form.addRow("Cor:", self.color)
        elif kind == "text":
            self.text = QPlainTextEdit(p.get("text", "Meu texto"))
            self.text.setFixedHeight(80)
            form.addRow("Texto:", self.text)
            self.font = QFontComboBox()
            self.font.setCurrentText(p.get("font", "Segoe UI"))
            form.addRow("Fonte:", self.font)
            self.size = QSpinBox()
            self.size.setRange(8, 400)
            self.size.setSuffix(" px")
            self.size.setValue(int(p.get("size", 64)))
            form.addRow("Tamanho:", self.size)
            self.bold = QCheckBox("Negrito")
            self.bold.setChecked(bool(p.get("bold", False)))
            form.addRow("", self.bold)
            self.align = QComboBox()
            for lab, val in (("Esquerda", "left"), ("Centro", "center"), ("Direita", "right")):
                self.align.addItem(lab, val)
            self.align.setCurrentIndex(max(0, self.align.findData(p.get("align", "left"))))
            form.addRow("Alinhamento:", self.align)
            self.tcolor = ColorButton(p.get("color", "#ffffff"))
            form.addRow("Cor do texto:", self.tcolor)
            self.use_bg = QCheckBox("Cor de fundo")
            self.use_bg.setChecked(bool(p.get("bg")))
            self.bg = ColorButton(p.get("bg") or "#000000")
            row = QHBoxLayout()
            row.addWidget(self.use_bg)
            row.addWidget(self.bg)
            row.addStretch(1)
            form.addRow("", row)
        form.addRow(_buttons(self))

    def reload_windows(self, p):
        self.combo.clear()
        for h, t in list_windows():
            self.combo.addItem(t[:80], (h, t))
        if p.get("title"):
            i = self.combo.findText(p["title"][:80])
            if i < 0:
                self.combo.addItem(p["title"][:80], (p.get("hwnd", 0), p["title"]))
                i = self.combo.count() - 1
            self.combo.setCurrentIndex(i)

    def browse_image(self):
        f, _ = QFileDialog.getOpenFileName(self, "Escolher imagem", self.path.text(),
                                           "Imagens (*.png *.jpg *.jpeg *.bmp *.webp)")
        if f:
            self.path.setText(f)

    def result_data(self):
        name = self.name.text().strip() or KIND_LABEL[self.kind]
        k = self.kind
        if k == "monitor":
            param = {"index": self.combo.currentData() or 1, "cursor": self.cursor.isChecked()}
        elif k == "window":
            d = self.combo.currentData()
            param = {"hwnd": d[0], "title": d[1]} if d else {}
            param.update(client_only=self.client_only.isChecked(), trim_black=self.trim.isChecked(),
                         screen_fallback=self.fallback.isChecked())
        elif k == "camera":
            param = {"index": self.spin.value()}
        elif k == "image":
            param = {"path": self.path.text().strip()}
        elif k == "color":
            param = {"color": self.color.hex()}
        else:
            param = {"text": self.text.toPlainText(), "font": self.font.currentFont().family(),
                     "size": self.size.value(), "bold": self.bold.isChecked(),
                     "align": self.align.currentData(), "color": self.tcolor.hex(),
                     "bg": self.bg.hex() if self.use_bg.isChecked() else ""}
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
        self.src, self.ch, self.fx = src, src.chroma, src.fx
        self.setWindowTitle(f"Filtros para '{src.name}'")
        self.resize(700, 460)
        root = QHBoxLayout(self)
        left = QListWidget()
        left.setMaximumWidth(210)
        self.item = QListWidgetItem("Chroma Key (Tela Verde)")
        self.item.setFlags(self.item.flags() | Qt.ItemIsUserCheckable)
        self.item.setCheckState(Qt.Checked if self.ch.enabled else Qt.Unchecked)
        left.addItem(self.item)
        left.addItem(QListWidgetItem("Corte e espelhamento"))
        left.addItem(QListWidgetItem("Cor e opacidade"))
        left.itemChanged.connect(
            lambda it: self._set(self.ch, "enabled", it.checkState() == Qt.Checked) if it is self.item else None)
        root.addWidget(left)

        self.stack = QStackedWidget()
        self.stack.addWidget(self.page_chroma())
        self.stack.addWidget(self.page_crop())
        self.stack.addWidget(self.page_color())
        left.currentRowChanged.connect(self.stack.setCurrentIndex)
        left.setCurrentRow(0)

        right = QVBoxLayout()
        right.addWidget(self.stack, 1)
        close = QPushButton("Fechar")
        close.clicked.connect(self.close)
        right.addWidget(close, 0, Qt.AlignRight)
        root.addLayout(right, 1)
        self.update_swatch()

    # ---- páginas
    def page_chroma(self):
        w = QWidget()
        form = QFormLayout(w)
        self.preset = QComboBox()
        self.preset.addItems(list(KEY_PRESETS) + ["Personalizado"])
        self.preset.setCurrentText(self.ch.preset)
        self.preset.currentTextChanged.connect(self.on_preset)
        form.addRow("Tipo de cor chave:", self.preset)
        crow = QHBoxLayout()
        self.color_btn = QPushButton("Cor…")
        self.color_btn.clicked.connect(self.pick_color)
        self.drop_btn = QPushButton("Conta-gotas")
        self.drop_btn.setIcon(icon("eyedropper"))
        self.drop_btn.setIconSize(QSize(16, 16))
        self.drop_btn.clicked.connect(self.eyedropper)
        crow.addWidget(self.color_btn)
        crow.addWidget(self.drop_btn)
        form.addRow("Cor personalizada:", crow)
        for label, attr in (("Similaridade", "similarity"), ("Suavidade", "smoothness"),
                            ("Redução de derramamento de cor", "spill")):
            form.addRow(label + ":", self._slider(self.ch, attr, 1, 1000))
        return w

    def page_crop(self):
        w = QWidget()
        form = QFormLayout(w)
        self.crop_spins = []
        for i, label in enumerate(("Esquerda", "Topo", "Direita", "Baixo")):
            sp = QSpinBox()
            sp.setRange(0, 8000)
            sp.setSuffix(" px")
            sp.setValue(int(self.fx.crop[i]))
            sp.valueChanged.connect(lambda v, i=i: self.on_crop(i, v))
            self.crop_spins.append(sp)
            form.addRow(label + ":", sp)
        fh = QCheckBox("Espelhar horizontalmente")
        fh.setChecked(self.fx.flip_h)
        fh.toggled.connect(lambda v: self._set(self.fx, "flip_h", v))
        fv = QCheckBox("Espelhar verticalmente")
        fv.setChecked(self.fx.flip_v)
        fv.toggled.connect(lambda v: self._set(self.fx, "flip_v", v))
        form.addRow("", fh)
        form.addRow("", fv)
        reset = QPushButton("Redefinir corte")
        reset.clicked.connect(lambda: [sp.setValue(0) for sp in self.crop_spins])
        form.addRow("", reset)
        return w

    def page_color(self):
        w = QWidget()
        form = QFormLayout(w)
        self.color_sliders = {}
        for label, attr, lo, hi, dflt in (("Brilho", "brightness", -100, 100, 0),
                                          ("Contraste", "contrast", -100, 100, 0),
                                          ("Saturação", "saturation", 0, 200, 100),
                                          ("Opacidade", "opacity", 0, 100, 100)):
            sl = self._slider(self.fx, attr, lo, hi)
            self.color_sliders[attr] = (sl, dflt)
            form.addRow(label + ":", sl)
        reset = QPushButton("Redefinir cor e opacidade")
        reset.clicked.connect(self.reset_color)
        form.addRow("", reset)
        return w

    def reset_color(self):
        for sl, dflt in self.color_sliders.values():
            sl.findChild(QSpinBox).setValue(dflt)

    # ---- helpers
    @staticmethod
    def _set(obj, attr, val):
        setattr(obj, attr, val)

    def on_crop(self, i, v):
        old, new = list(self.fx.crop), list(self.fx.crop)
        new[i] = v
        s, raw = self.src, self.src.last_raw
        if raw is not None and s.w > 0 and s.h > 0:
            ow, oh = cropped_size(raw.shape, old)
            nw, nh = cropped_size(raw.shape, new)
            sx, sy = s.w / ow, s.h / oh
            s.x += (new[0] - old[0]) * sx      # o conteúdo visível fica no mesmo lugar
            s.y += (new[1] - old[1]) * sy
            s.w, s.h = nw * sx, nh * sy
        self.fx.crop = new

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
        sp.valueChanged.connect(lambda x: self._set(obj, attr, x))
        h.addWidget(sl, 1)
        h.addWidget(sp)
        return w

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
        self.enc = QComboBox()
        for lab, val in ENCODERS:
            self.enc.addItem(lab, val)
        self.enc.setCurrentIndex(max(0, self.enc.findData(cfg.get("encoder", "x264"))))
        self.preset = QComboBox()
        self.preset.addItems(["ultrafast", "superfast", "veryfast", "faster", "fast", "medium"])
        self.preset.setCurrentText(cfg.get("x264_preset", "veryfast"))
        self.snap = QCheckBox("Ímã e guias ao mover fontes (segure Ctrl para desligar)")
        self.snap.setChecked(bool(cfg.get("snap", True)))
        self.desk = QCheckBox("Capturar áudio do desktop (loopback)")
        self.desk.setChecked(cfg["desktop_audio"])
        form.addRow("Resolução base (tela):", self.base)
        form.addRow("Resolução de saída:", self.out)
        form.addRow("FPS:", self.fps)
        form.addRow("Codificador:", self.enc)
        form.addRow("Preset do x264:", self.preset)
        form.addRow("Bitrate de vídeo:", self.vb)
        form.addRow("Bitrate de áudio:", self.ab)
        form.addRow("Formato de gravação:", self.fmt)
        form.addRow("Pasta de saída:", frow)
        form.addRow("Microfone:", self.mic)
        form.addRow("", self.desk)
        form.addRow("", self.snap)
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
        c["encoder"], c["x264_preset"] = self.enc.currentData(), self.preset.currentText()
        c["snap"] = self.snap.isChecked()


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
