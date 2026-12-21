"""Diálogos: fonte, filtros (Chroma Key), conta-gotas, configurações e transmissão."""
import cv2
import mss
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QImage, QPixmap
from PySide6.QtWidgets import (QCheckBox, QColorDialog, QComboBox, QDialog, QDialogButtonBox,
                               QFileDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QPushButton, QSlider, QSpinBox,
                               QVBoxLayout, QWidget)

from .audio import input_device_names
from .config import KEY_PRESETS
from .core import list_windows

KIND_LABEL = {"monitor": "Captura de monitor", "window": "Captura de janela",
              "camera": "Dispositivo de captura de vídeo",
              "image": "Imagem", "text": "Texto"}


def _buttons(dlg, ok="OK"):
    bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    bb.button(QDialogButtonBox.Ok).setText(ok)
    bb.button(QDialogButtonBox.Cancel).setText("Cancelar")
    bb.accepted.connect(dlg.accept)
    bb.rejected.connect(dlg.reject)
    return bb


class SourceDialog(QDialog):
    def __init__(self, parent, kind, src=None, default_name=""):
        super().__init__(parent)
        self.kind = kind
        self.setWindowTitle("Propriedades" if src else f"Adicionar: {KIND_LABEL[kind]}")
        self.setMinimumWidth(420)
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
        elif kind == "window":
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
        elif kind == "image":
            row = QHBoxLayout()
            self.img_path = QLineEdit(p.get("path", ""))
            self.img_path.setPlaceholderText("Caminho da imagem (png/jpg/bmp…)")
            btn = QPushButton("…")
            btn.setFixedSize(24, 24)
            btn.clicked.connect(self.pick_image)
            row.addWidget(self.img_path)
            row.addWidget(btn)
            form.addRow("Arquivo:", row)
        elif kind == "text":
            self.txt_text = QLineEdit(p.get("text", "Texto"))
            self.txt_size = QSpinBox()
            self.txt_size.setRange(10, 200)
            self.txt_size.setValue(int(p.get("size", 40)))
            form.addRow("Texto:", self.txt_text)
            form.addRow("Tamanho:", self.txt_size)
        else:
            self.spin = QSpinBox()
            self.spin.setRange(0, 9)
            self.spin.setValue(int(p.get("index", 0)))
            form.addRow("Dispositivo nº:", self.spin)
        self.fill = QComboBox()
        self.fill.addItems(["Ajustar (com bordas)", "Preencher tela (cortar)", "Esticar"])
        fill_map_inv = {"fit": "Ajustar (com bordas)", "fill": "Preencher tela (cortar)", "stretch": "Esticar"}
        cur = src.fill if src else "fit"
        self.fill.setCurrentText(fill_map_inv.get(cur, "Ajustar (com bordas)"))
        form.addRow("Preenchimento:", self.fill)
        form.addRow(_buttons(self))

    def pick_image(self):
        d, _ = QFileDialog.getOpenFileName(self, "Escolher imagem", "",
                                           "Imagens (*.png *.jpg *.jpeg *.bmp *.webp *.tif *.tiff)")
        if d:
            self.img_path.setText(d)

    def result_data(self):
        name = self.name.text().strip() or KIND_LABEL[self.kind]
        if self.kind == "monitor":
            param = {"index": self.combo.currentData() or 1}
        elif self.kind == "window":
            d = self.combo.currentData()
            param = {"hwnd": d[0], "title": d[1]} if d else {}
        elif self.kind == "image":
            param = {"path": self.img_path.text().strip()}
        elif self.kind == "text":
            param = {"text": self.txt_text.text().strip(), "size": self.txt_size.value()}
        else:
            param = {"index": self.spin.value()}
        fill_map = {"Ajustar (com bordas)": "fit", "Preencher tela (cortar)": "fill", "Esticar": "stretch"}
        return name, param, fill_map[self.fill.currentText()]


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
        self.src, self.ch = src, src.chroma
        self.setWindowTitle(f"Filtros para '{src.name}'")
        self.resize(680, 400)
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
            form.addRow(label + ":", self._slider(attr))
        right.addLayout(form)
        right.addStretch(1)
        close = QPushButton("Fechar")
        close.clicked.connect(self.close)
        right.addWidget(close, 0, Qt.AlignRight)
        root.addLayout(right, 1)
        self.update_swatch()

    def _set(self, attr, val):
        setattr(self.ch, attr, val)

    def _slider(self, attr):
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        sl = QSlider(Qt.Horizontal)
        sl.setRange(1, 1000)
        sp = QSpinBox()
        sp.setRange(1, 1000)
        v = getattr(self.ch, attr)
        sl.setValue(v)
        sp.setValue(v)
        sl.valueChanged.connect(sp.setValue)
        sp.valueChanged.connect(sl.setValue)
        sp.valueChanged.connect(lambda x: self._set(attr, x))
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
