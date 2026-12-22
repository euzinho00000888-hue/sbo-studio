"""Janela principal do SBO Studio (layout estilo OBS Studio)."""
import os
import time

import cv2
from datetime import datetime
from pathlib import Path

import psutil
from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QAction, QDesktopServices, QKeySequence
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import (QComboBox, QDockWidget, QFileDialog, QHBoxLayout, QInputDialog,
                               QLabel, QListWidget, QListWidgetItem, QMainWindow, QMenu,
                               QMessageBox, QPushButton, QSpinBox, QToolButton, QVBoxLayout,
                               QWidget)

from .audio import AudioEngine
from .config import Model, Scene, Source, load_cfg, save_cfg
from .core import Engine
from .dialogs import (KIND_ICON, KIND_LABEL, FiltersDialog, SettingsDialog, SourceDialog,
                      StreamDialog)
from .icons import icon
from .output import OutputSession, find_ffmpeg
from .widgets import MixerChannel, PreviewWidget

VERSION = "1.1.0"


def tbtn(icon_name, tip, slot):
    b = QToolButton()
    b.setIcon(icon(icon_name))
    b.setIconSize(QSize(16, 16))
    b.setToolTip(tip)
    b.setFixedSize(30, 26)
    b.clicked.connect(slot)
    return b


def pbtn(text, icon_name, color=None):
    b = QPushButton(text)
    b.setIcon(icon(icon_name, color) if color else icon(icon_name))
    b.setIconSize(QSize(18, 18))
    return b


def fmt_size(n):
    for u in ("B", "KB", "MB", "GB"):
        if n < 1024 or u == "GB":
            return f"{n:.0f} {u}" if u == "B" else f"{n:.1f} {u}"
        n /= 1024.0


class SourceRow(QWidget):
    def __init__(self, src, main):
        super().__init__()
        self.src, self.main = src, main
        lay = QHBoxLayout(self)
        lay.setContentsMargins(4, 1, 4, 1)
        self.kind_icon = QLabel()
        self.kind_icon.setPixmap(icon(KIND_ICON.get(src.kind, "layers")).pixmap(16, 16))
        self.kind_icon.setStyleSheet("background:transparent;")
        self.kind_icon.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.eye = QToolButton()
        self.eye.setCheckable(True)
        self.eye.setChecked(src.visible)
        self.eye.setToolTip("Mostrar/ocultar")
        self.lock = QToolButton()
        self.lock.setCheckable(True)
        self.lock.setChecked(src.locked)
        self.lock.setToolTip("Travar posição e tamanho no preview")
        self.name = QLabel(src.name)
        self.name.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.name.setStyleSheet("background:transparent;")
        for b in (self.eye, self.lock):
            b.setIconSize(QSize(16, 16))
            b.setFixedSize(28, 24)
        lay.addWidget(self.kind_icon)
        lay.addWidget(self.name, 1)
        lay.addWidget(self.eye)
        lay.addWidget(self.lock)
        self.eye.toggled.connect(self.on_eye)
        self.lock.toggled.connect(self.on_lock)
        self.paint_state()

    def paint_state(self):
        self.eye.setIcon(icon("eye" if self.eye.isChecked() else "eye-off"))
        self.lock.setIcon(icon("lock" if self.lock.isChecked() else "unlock"))

    def on_eye(self, on):
        self.src.visible = on
        self.paint_state()
        self.main.refresh_previews()

    def on_lock(self, on):
        self.src.locked = on
        self.paint_state()
        self.main.refresh_previews()


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.cfg = load_cfg()
        self.model = Model.load()
        self.edit_scene = self.model.scenes[0]
        self.selected = None
        self.studio = False
        self.rec = self.live = None
        self.rec_t0 = self.live_t0 = 0.0
        self.filters_dialog = None
        self.fps_now = 0.0

        self.audio = AudioEngine()
        self.audio.start(self.cfg)
        self.engine = Engine(self.model, self.cfg)
        self.engine.program = self.engine.preview = self.edit_scene

        self.build_ui()
        self.build_menus()
        self.refresh_scenes()
        self.refresh_sources()
        self.update_title()

        self.engine.frame_ready.connect(self.on_frame)
        self.engine.fps_update.connect(self.on_fps)
        self.engine.start()

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(50)
        self.slow = QTimer(self)
        self.slow.timeout.connect(self.tick_slow)
        self.slow.start(1000)
        psutil.cpu_percent(None)
        if self.audio.errors:
            QTimer.singleShot(600, lambda: QMessageBox.information(
                self, "Áudio", "\n".join(self.audio.errors)))

    # ------------------------------------------------------------------ UI
    def build_ui(self):
        central = QWidget()
        v = QVBoxLayout(central)
        v.setContentsMargins(4, 4, 4, 0)
        views = QHBoxLayout()
        self.preview = PreviewWidget(self, True)
        self.program_view = PreviewWidget(self, False, "Programa")
        self.program_view.hide()
        views.addWidget(self.preview, 1)
        views.addWidget(self.program_view, 1)
        v.addLayout(views, 1)
        qb = QHBoxLayout()
        self.sel_label = QLabel("Nenhuma fonte selecionada")
        self.btn_props = pbtn("Propriedades", "settings")
        self.btn_props.clicked.connect(self.open_properties)
        self.btn_filters = pbtn("Filtros", "filter")
        self.btn_filters.clicked.connect(self.open_filters)
        self.btn_transition = pbtn("Transição", "play")
        self.btn_transition.clicked.connect(self.studio_transition)
        self.btn_transition.hide()
        qb.addWidget(self.sel_label, 1)
        qb.addWidget(self.btn_transition)
        qb.addWidget(self.btn_props)
        qb.addWidget(self.btn_filters)
        v.addLayout(qb)
        self.setCentralWidget(central)
        self.update_quickbar()

        self.docks = []
        # --- Cenas
        self.scene_list = QListWidget()
        self.scene_list.currentRowChanged.connect(self.on_scene_row)
        self.scene_list.itemChanged.connect(self.on_scene_renamed)
        self.dock_scenes = self.add_dock("Cenas", self.panel(
            self.scene_list, [tbtn("plus", "Adicionar cena", self.add_scene),
                              tbtn("minus", "Remover cena", self.remove_scene),
                              tbtn("up", "Subir", lambda: self.move_scene(-1)),
                              tbtn("down", "Descer", lambda: self.move_scene(1))]), "scenes")
        # --- Fontes
        self.source_list = QListWidget()
        self.source_list.currentRowChanged.connect(self.on_source_row)
        self.source_list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.source_list.customContextMenuRequested.connect(self.source_ctx)
        add_btn = QToolButton()
        add_btn.setIcon(icon("plus"))
        add_btn.setIconSize(QSize(16, 16))
        add_btn.setToolTip("Adicionar fonte")
        add_btn.setFixedSize(30, 26)
        add_btn.setPopupMode(QToolButton.InstantPopup)
        am = QMenu(add_btn)
        for k in ("monitor", "window", "camera", "image", "color", "text"):
            am.addAction(icon(KIND_ICON[k]), KIND_LABEL[k],
                         lambda checked=False, kk=k: self.add_source(kk))
        add_btn.setMenu(am)
        self.dock_sources = self.add_dock("Fontes", self.panel(
            self.source_list, [add_btn, tbtn("minus", "Remover fonte", self.remove_source),
                               tbtn("settings", "Propriedades", self.open_properties),
                               tbtn("filter", "Filtros", self.open_filters),
                               tbtn("copy", "Duplicar fonte", self.duplicate_source),
                               tbtn("up", "Subir camada", lambda: self.move_source(-1)),
                               tbtn("down", "Descer camada", lambda: self.move_source(1))]), "sources")
        # --- Mixer
        mix = QWidget()
        ml = QHBoxLayout(mix)
        ml.setContentsMargins(2, 2, 2, 2)
        self.mixers = [MixerChannel(c, self.open_settings) for c in self.audio.channels]
        for m in self.mixers:
            ml.addWidget(m)
        self.dock_mixer = self.add_dock("Mixer de áudio", mix, "mixer")
        # --- Transições
        tw = QWidget()
        tl = QVBoxLayout(tw)
        self.trans_combo = QComboBox()
        self.trans_combo.addItems(["Corte", "Esmaecer"])
        self.trans_dur = QSpinBox()
        self.trans_dur.setRange(50, 5000)
        self.trans_dur.setValue(300)
        self.trans_dur.setSuffix(" ms")
        tl.addWidget(self.trans_combo)
        dr = QHBoxLayout()
        dr.addWidget(QLabel("Duração"))
        dr.addWidget(self.trans_dur, 1)
        tl.addLayout(dr)
        br = QHBoxLayout()
        br.addStretch(1)
        br.addWidget(tbtn("plus", "Transições disponíveis: Corte e Esmaecer", self.trans_info))
        br.addWidget(tbtn("minus", "Remover transição", self.trans_info))
        tl.addLayout(br)
        tl.addStretch(1)
        self.dock_trans = self.add_dock("Transições de cena", tw, "transitions")
        # --- Controles
        cw = QWidget()
        cl = QVBoxLayout(cw)
        self.btn_live = pbtn("Iniciar transmissão", "broadcast")
        self.btn_live.clicked.connect(self.toggle_live)
        self.btn_rec = pbtn("Iniciar gravação", "record", "#ff5555")
        self.btn_rec.clicked.connect(self.toggle_rec)
        self.btn_shot = pbtn("Capturar tela", "screenshot")
        self.btn_shot.clicked.connect(self.take_screenshot)
        self.btn_studio = pbtn("Modo estúdio", "studio")
        self.btn_studio.setCheckable(True)
        self.btn_studio.toggled.connect(self.set_studio)
        btn_set = pbtn("Configurações", "settings")
        btn_set.clicked.connect(self.open_settings)
        btn_exit = pbtn("Sair", "exit")
        btn_exit.clicked.connect(self.close)
        for b in (self.btn_live, self.btn_rec, self.btn_shot, self.btn_studio, btn_set, btn_exit):
            cl.addWidget(b)
        cl.addStretch(1)
        self.dock_ctrl = self.add_dock("Controles", cw, "controls")

        for a, b in zip(self.docks, self.docks[1:]):
            self.splitDockWidget(a, b, Qt.Horizontal)
        self.resizeDocks(self.docks, [200, 300, 260, 220, 200], Qt.Horizontal)
        for d in self.docks:
            d.widget().setMinimumHeight(170)

        sb = self.statusBar()
        self.lb_live = QLabel("LIVE: 00:00:00")
        self.lb_rec = QLabel("REC: 00:00:00")
        self.lb_cpu = QLabel("CPU: 0.0%")
        self.lb_fps = QLabel("0.00 / 30.00 FPS")
        for lb in (self.lb_live, self.lb_rec, self.lb_cpu, self.lb_fps):
            sb.addPermanentWidget(lb)

    def panel(self, lst, buttons):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(2, 2, 2, 2)
        v.addWidget(lst, 1)
        h = QHBoxLayout()
        for b in buttons:
            h.addWidget(b)
        h.addStretch(1)
        v.addLayout(h)
        return w

    def add_dock(self, title, widget, name):
        d = QDockWidget(title, self)
        d.setObjectName(name)
        d.setWidget(widget)
        self.addDockWidget(Qt.BottomDockWidgetArea, d)
        self.docks.append(d)
        return d

    def build_menus(self):
        mb = self.menuBar()
        f = mb.addMenu("Arquivo")
        f.addAction(icon("folder"), "Mostrar gravações", lambda: QDesktopServices.openUrl(
            QUrl.fromLocalFile(self.cfg["folder"])))
        f.addAction(icon("image"), "Mostrar capturas de tela", self.open_shots_folder)
        f.addAction("Salvar coleção de cenas…", self.save_collection)
        f.addAction("Abrir coleção de cenas…", self.load_collection)
        f.addSeparator()
        f.addAction("Sair", self.close)

        e = mb.addMenu("Editar")
        self.act_fit = QAction("Ajustar à tela", self, shortcut=QKeySequence("Ctrl+F"))
        self.act_fit.triggered.connect(self.fit_to_screen)
        self.act_center = QAction("Centralizar na tela", self, shortcut=QKeySequence("Ctrl+D"))
        self.act_center.triggered.connect(self.center_on_screen)
        e.addAction(self.act_fit)
        e.addAction(self.act_center)
        self.addAction(self.act_fit)
        self.addAction(self.act_center)
        self.act_dup = QAction(icon("copy"), "Duplicar fonte", self, shortcut=QKeySequence("Ctrl+Shift+D"))
        self.act_dup.triggered.connect(self.duplicate_source)
        self.act_del = QAction(icon("trash"), "Remover fonte", self, shortcut=QKeySequence("Delete"))
        self.act_del.triggered.connect(self.remove_source)
        self.act_canvas = QAction(icon("monitor"), "Ajustar tela ao tamanho da fonte", self)
        self.act_canvas.triggered.connect(self.canvas_to_source)
        for a_ in (self.act_dup, self.act_del, self.act_canvas):
            e.addAction(a_)
            self.addAction(a_)

        vw = mb.addMenu("Visualizar")
        self.act_studio = vw.addAction("Modo estúdio")
        self.act_studio.setCheckable(True)
        self.act_studio.toggled.connect(self.btn_studio.setChecked)
        self.btn_studio.toggled.connect(self.act_studio.setChecked)

        self.act_top = vw.addAction(icon("pin"), "Sempre no topo")
        self.act_top.setCheckable(True)
        self.act_top.setChecked(bool(self.cfg.get("always_on_top")))
        self.act_top.toggled.connect(self.set_on_top)
        if self.cfg.get("always_on_top"):
            self.setWindowFlag(Qt.WindowStaysOnTopHint, True)

        pn = mb.addMenu("Painéis")
        for d in self.docks:
            pn.addAction(d.toggleViewAction())

        pf = mb.addMenu("Perfil")
        pf.addAction("Renomear perfil…", lambda: self.rename_cfg("profile", "Nome do perfil"))
        cs = mb.addMenu("Coleção de cenas")
        cs.addAction("Renomear coleção…", lambda: self.rename_cfg("collection", "Nome da coleção"))
        cs.addAction("Nova coleção", self.new_collection)

        t = mb.addMenu("Ferramentas")
        self.act_rec = QAction(icon("record", "#ff5555"), "Iniciar/parar gravação", self,
                               shortcut=QKeySequence("F9"))
        self.act_rec.triggered.connect(self.toggle_rec)
        self.act_live = QAction(icon("broadcast"), "Iniciar/parar transmissão", self,
                                shortcut=QKeySequence("F10"))
        self.act_live.triggered.connect(self.toggle_live)
        self.act_shot = QAction(icon("screenshot"), "Capturar tela", self, shortcut=QKeySequence("F12"))
        self.act_shot.triggered.connect(self.take_screenshot)
        for a_ in (self.act_rec, self.act_live, self.act_shot):
            t.addAction(a_)
            self.addAction(a_)
        t.addSeparator()
        t.addAction(icon("settings"), "Configurações", self.open_settings)
        h = mb.addMenu("Ajuda")
        h.addAction("Sobre o SBO Studio", lambda: QMessageBox.about(
            self, "SBO Studio", f"SBO Studio {VERSION}\nGravação e transmissão com Chroma Key.\n\n"
            "Atalhos: F9 gravar · F10 transmitir · F12 capturar tela\n"
            "Ctrl+F ajustar · Ctrl+D centralizar · Ctrl+Shift+D duplicar · Del remover"))

    def update_title(self):
        self.setWindowTitle(f"SBO Studio {VERSION} - Perfil: {self.cfg['profile']} - "
                            f"Cenas: {self.cfg['collection']}")

    def rename_cfg(self, key, label):
        t, ok = QInputDialog.getText(self, label, label + ":", text=self.cfg[key])
        if ok and t.strip():
            self.cfg[key] = t.strip()
            self.update_title()

    # ------------------------------------------------------------- frames
    def on_frame(self, a, b):
        self.preview.set_frame(a)
        if self.studio and b is not None:
            self.program_view.set_frame(b)

    def on_fps(self, f):
        self.fps_now = f
        self.lb_fps.setText(f"{f:.2f} / {float(self.cfg['fps']):.2f} FPS")

    def refresh_previews(self):
        self.preview.update()
        self.program_view.update()

    def tick(self):
        for m in self.mixers:
            m.tick()

    def tick_slow(self):
        self.lb_cpu.setText(f"CPU: {psutil.cpu_percent(None):.1f}%")
        now = time.time()
        for sess, lb, t0, name in ((self.live, self.lb_live, self.live_t0, "LIVE"),
                                   (self.rec, self.lb_rec, self.rec_t0, "REC")):
            s = int(now - t0) if sess else 0
            extra = ""
            if sess and name == "REC":
                try:
                    extra = f" ({fmt_size(os.path.getsize(sess.target))})"
                except OSError:
                    pass
            lb.setText(f"{name}: {s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}{extra}")
        for attr in ("live", "rec"):
            sess = getattr(self, attr)
            if sess and not sess.alive():
                tail = sess.log_tail()
                self.stop_output(attr)
                QMessageBox.warning(self, "FFmpeg", "A saída foi encerrada pelo FFmpeg.\n\n" + tail)

    # ------------------------------------------------------------- cenas
    def refresh_scenes(self):
        self.scene_list.blockSignals(True)
        self.scene_list.clear()
        for sc in self.model.scenes:
            it = QListWidgetItem(sc.name)
            it.setFlags(it.flags() | Qt.ItemIsEditable)
            self.scene_list.addItem(it)
        self.scene_list.setCurrentRow(self.model.scenes.index(self.edit_scene))
        self.scene_list.blockSignals(False)

    def on_scene_row(self, row):
        if row < 0:
            return
        sc = self.model.scenes[row]
        self.edit_scene = sc
        self.selected = None
        if self.studio:
            self.engine.preview = sc
        else:
            self.engine.preview = sc
            self.engine.transition_to(sc, self.trans_combo.currentText() == "Esmaecer",
                                      self.trans_dur.value())
        self.refresh_sources()
        self.update_quickbar()

    def on_scene_renamed(self, item):
        row = self.scene_list.row(item)
        if 0 <= row < len(self.model.scenes):
            self.model.scenes[row].name = item.text()

    def add_scene(self):
        n = 1
        names = {s.name for s in self.model.scenes}
        while f"Cena {n}" in names:
            n += 1
        sc = Scene(f"Cena {n}")
        self.model.scenes.append(sc)
        self.edit_scene = sc
        self.refresh_scenes()
        self.on_scene_row(len(self.model.scenes) - 1)

    def remove_scene(self):
        if len(self.model.scenes) <= 1:
            return
        sc = self.edit_scene
        i = self.model.scenes.index(sc)
        self.model.scenes.remove(sc)
        if self.engine.program is sc:
            self.engine.program = self.model.scenes[max(0, i - 1)]
        self.edit_scene = self.model.scenes[max(0, i - 1)]
        self.engine.preview = self.edit_scene
        self.refresh_scenes()
        self.on_scene_row(self.model.scenes.index(self.edit_scene))

    def move_scene(self, d):
        i = self.model.scenes.index(self.edit_scene)
        j = i + d
        if 0 <= j < len(self.model.scenes):
            self.model.scenes[i], self.model.scenes[j] = self.model.scenes[j], self.model.scenes[i]
            self.refresh_scenes()

    # ------------------------------------------------------------- fontes
    def refresh_sources(self):
        self.source_list.blockSignals(True)
        self.source_list.clear()
        for s in self.edit_scene.sources:
            it = QListWidgetItem()
            row = SourceRow(s, self)
            it.setSizeHint(row.sizeHint())
            self.source_list.addItem(it)
            self.source_list.setItemWidget(it, row)
        if self.selected in self.edit_scene.sources:
            self.source_list.setCurrentRow(self.edit_scene.sources.index(self.selected))
        self.source_list.blockSignals(False)

    def on_source_row(self, row):
        srcs = self.edit_scene.sources
        self.selected = srcs[row] if 0 <= row < len(srcs) else None
        self.update_quickbar()
        self.refresh_previews()

    def select_source(self, src):
        self.selected = src
        self.source_list.blockSignals(True)
        if src is not None and src in self.edit_scene.sources:
            self.source_list.setCurrentRow(self.edit_scene.sources.index(src))
        else:
            self.source_list.setCurrentRow(-1)
        self.source_list.blockSignals(False)
        self.update_quickbar()
        self.refresh_previews()

    def update_quickbar(self):
        s = self.selected
        self.sel_label.setText(s.name if s else "Nenhuma fonte selecionada")
        self.btn_props.setEnabled(s is not None)
        self.btn_filters.setEnabled(s is not None)

    def unique_name(self, base):
        names = {s.name for sc in self.model.scenes for s in sc.sources}
        if base not in names:
            return base
        n = 2
        while f"{base} {n}" in names:
            n += 1
        return f"{base} {n}"

    def add_source(self, kind):
        d = SourceDialog(self, kind, None, self.unique_name(KIND_LABEL[kind]))
        if d.exec():
            name, param = d.result_data()
            src = Source(name, kind, param)
            self.edit_scene.sources.insert(0, src)
            self.selected = src
            self.refresh_sources()
            self.update_quickbar()

    def remove_source(self):
        s = self.selected
        if s is None:
            return
        self.edit_scene.sources.remove(s)
        self.selected = None
        self.refresh_sources()
        self.update_quickbar()

    def move_source(self, d):
        srcs, s = self.edit_scene.sources, self.selected
        if s is None:
            return
        i = srcs.index(s)
        j = i + d
        if 0 <= j < len(srcs):
            srcs[i], srcs[j] = srcs[j], srcs[i]
            self.refresh_sources()

    def source_ctx(self, pos):
        it = self.source_list.itemAt(pos)
        if it is None:
            return
        self.source_list.setCurrentItem(it)
        m = QMenu(self)
        m.addAction(icon("settings"), "Propriedades", self.open_properties)
        m.addAction(icon("filter"), "Filtros", self.open_filters)
        m.addAction(icon("pencil"), "Renomear", self.rename_source)
        m.addAction(icon("copy"), "Duplicar", self.duplicate_source)
        m.addAction(icon("fit"), "Ajustar à tela", self.fit_to_screen)
        m.addAction(icon("center"), "Centralizar na tela", self.center_on_screen)
        m.addAction(icon("monitor"), "Ajustar tela ao tamanho da fonte", self.canvas_to_source)
        m.addSeparator()
        m.addAction(icon("trash"), "Remover", self.remove_source)
        m.exec(self.source_list.mapToGlobal(pos))

    def rename_source(self):
        s = self.selected
        if s is None:
            return
        t, ok = QInputDialog.getText(self, "Renomear fonte", "Nome:", text=s.name)
        if ok and t.strip():
            s.name = t.strip()
            self.refresh_sources()
            self.update_quickbar()

    def open_properties(self):
        s = self.selected
        if s is None:
            return
        d = SourceDialog(self, s.kind, s)
        if d.exec():
            s.name, s.param = d.result_data()
            s.w = s.h = 0  # reajusta ao novo conteúdo
            self.refresh_sources()
            self.update_quickbar()

    def open_filters(self):
        s = self.selected
        if s is None:
            return
        self.filters_dialog = FiltersDialog(self, s)
        self.filters_dialog.show()

    def duplicate_source(self):
        s = self.selected
        if s is None:
            return
        c = Source.from_dict(s.to_dict())
        c.name = self.unique_name(s.name)
        c.x += 20
        c.y += 20
        self.edit_scene.sources.insert(self.edit_scene.sources.index(s), c)
        self.selected = c
        self.refresh_sources()
        self.update_quickbar()
        self.refresh_previews()

    def canvas_to_source(self):
        """Iguala a resolução da tela/saída ao tamanho da fonte (acaba com as faixas pretas)."""
        s = self.selected
        if s is None or not s.native:
            QMessageBox.information(self, "Ajustar tela", "Selecione uma fonte que já esteja aparecendo.")
            return
        if self.rec or self.live:
            QMessageBox.information(self, "Ajustar tela", "Pare a gravação/transmissão antes de mudar a resolução.")
            return
        w = max(16, min(7680, int(s.native[0]) // 2 * 2))
        h = max(16, min(7680, int(s.native[1]) // 2 * 2))
        self.cfg["base"] = [w, h]
        self.cfg["out"] = [w, h]
        s.x = s.y = 0.0
        s.w, s.h = float(w), float(h)
        save_cfg(self.cfg)
        self.statusBar().showMessage(f"Resolução ajustada para {w}x{h}", 5000)
        self.refresh_previews()

    def take_screenshot(self):
        frame = self.engine.last_program
        if frame is None:
            return
        d = Path(self.cfg["folder"]) / "Capturas"
        try:
            d.mkdir(parents=True, exist_ok=True)
            path = d / (datetime.now().strftime("%Y-%m-%d %H-%M-%S") + ".png")
            ok, buf = cv2.imencode(".png", frame)
            if not ok:
                raise RuntimeError("falha ao codificar PNG")
            buf.tofile(str(path))
            self.statusBar().showMessage(f"Captura salva: {path}", 6000)
        except Exception as e:
            QMessageBox.warning(self, "Capturar tela", str(e))

    def open_shots_folder(self):
        d = Path(self.cfg["folder"]) / "Capturas"
        d.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(d)))

    def set_on_top(self, on):
        self.cfg["always_on_top"] = on
        self.setWindowFlag(Qt.WindowStaysOnTopHint, on)
        self.show()

    # ----------------------------------------------------- transformações
    def fit_to_screen(self):
        s = self.selected
        if s is None or s.locked or s.w <= 0:
            return
        W, H = self.cfg["base"]
        k = min(W / s.w, H / s.h)
        s.w, s.h = s.w * k, s.h * k
        s.x, s.y = (W - s.w) / 2, (H - s.h) / 2
        self.refresh_previews()

    def center_on_screen(self):
        s = self.selected
        if s is None or s.locked:
            return
        W, H = self.cfg["base"]
        s.x, s.y = (W - s.w) / 2, (H - s.h) / 2
        self.refresh_previews()

    # ------------------------------------------------------ modo estúdio
    def set_studio(self, on):
        self.studio = on
        self.engine.studio = on
        self.program_view.setVisible(on)
        self.btn_transition.setVisible(on)
        if on:
            self.engine.preview = self.edit_scene
        else:
            # volta a editar a cena do programa
            self.edit_scene = self.engine.program
            self.refresh_scenes()
            self.refresh_sources()

    def studio_transition(self):
        self.engine.transition_to(self.edit_scene, self.trans_combo.currentText() == "Esmaecer",
                                  self.trans_dur.value())

    def trans_info(self):
        QMessageBox.information(self, "Transições", "Transições disponíveis: Corte e Esmaecer.")

    # ------------------------------------------------- gravação / transmissão
    def ensure_ffmpeg(self):
        if find_ffmpeg():
            return True
        QMessageBox.warning(self, "FFmpeg", "ffmpeg não encontrado. Coloque ffmpeg.exe ao lado do app.")
        return False

    def start_output(self, kind, target):
        sess = OutputSession(kind, self.cfg, target)
        try:
            sess.start()
        except Exception as e:
            QMessageBox.warning(self, "Erro", str(e))
            return None
        self.audio.sinks.append(sess.push_audio)
        self.engine.outputs.append(sess)
        return sess

    def stop_output(self, attr):
        sess = getattr(self, attr)
        if not sess:
            return
        setattr(self, attr, None)
        if sess in self.engine.outputs:
            self.engine.outputs.remove(sess)
        if sess.push_audio in self.audio.sinks:
            self.audio.sinks.remove(sess.push_audio)
        sess.stop()
        if attr == "rec":
            btn, txt, ic = self.btn_rec, "Iniciar gravação", icon("record", "#ff5555")
        else:
            btn, txt, ic = self.btn_live, "Iniciar transmissão", icon("broadcast")
        btn.setText(txt)
        btn.setIcon(ic)
        btn.setProperty("active", False)
        btn.style().unpolish(btn)
        btn.style().polish(btn)

    def mark_active(self, btn, text):
        btn.setText(text)
        btn.setIcon(icon("stop", "#ffffff"))
        btn.setProperty("active", True)
        btn.style().unpolish(btn)
        btn.style().polish(btn)

    def toggle_rec(self):
        if self.rec:
            self.stop_output("rec")
            return
        if not self.ensure_ffmpeg():
            return
        Path(self.cfg["folder"]).mkdir(parents=True, exist_ok=True)
        path = str(Path(self.cfg["folder"]) / (datetime.now().strftime("%Y-%m-%d %H-%M-%S")
                                                + "." + self.cfg["fmt"]))
        self.rec = self.start_output("rec", path)
        if self.rec:
            self.rec_t0 = time.time()
            self.mark_active(self.btn_rec, "Parar gravação")

    def toggle_live(self):
        if self.live:
            self.stop_output("live")
            return
        if not self.ensure_ffmpeg():
            return
        d = StreamDialog(self, self.cfg["stream_url"])
        if not d.exec():
            return
        self.cfg["stream_url"] = d.url.text().strip()
        self.live = self.start_output("live", d.target())
        if self.live:
            self.live_t0 = time.time()
            self.mark_active(self.btn_live, "Parar transmissão")

    # ------------------------------------------------------ configurações
    def open_settings(self):
        d = SettingsDialog(self, self.cfg)
        if d.exec():
            d.apply()
            self.audio.start(self.cfg)
            self.on_fps(self.fps_now)
            save_cfg(self.cfg)
            self.refresh_previews()
            if self.audio.errors:
                QMessageBox.information(self, "Áudio", "\n".join(self.audio.errors))

    # --------------------------------------------------- coleção de cenas
    def save_collection(self):
        p, _ = QFileDialog.getSaveFileName(self, "Salvar coleção", f"{self.cfg['collection']}.json",
                                           "JSON (*.json)")
        if p:
            self.model.save(p)

    def load_collection(self):
        p, _ = QFileDialog.getOpenFileName(self, "Abrir coleção", "", "JSON (*.json)")
        if p:
            m = Model.load(p)
            self.apply_model(m)
            self.cfg["collection"] = Path(p).stem
            self.update_title()

    def new_collection(self):
        self.apply_model(Model())
        self.cfg["collection"] = "Sem nome"
        self.update_title()

    def apply_model(self, m):
        self.model.scenes[:] = m.scenes
        self.edit_scene = self.model.scenes[0]
        self.engine.program = self.engine.preview = self.edit_scene
        self.selected = None
        self.refresh_scenes()
        self.refresh_sources()
        self.update_quickbar()

    # ------------------------------------------------------------- saída
    def closeEvent(self, e):
        self.stop_output("rec")
        self.stop_output("live")
        self.timer.stop()
        self.slow.stop()
        self.engine.stop()
        self.audio.stop()
        save_cfg(self.cfg)
        self.model.save()
        super().closeEvent(e)
