"""Fontes geradas: texto, relógio, cronômetro, cor, gradiente, imagem, apresentação de
slides, vídeo e região da tela. Todos os grabbers expõem grab() -> ndarray BGR/BGRA|None."""
import math
import os
import random
import re
import threading
import time
from datetime import datetime

import cv2
import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtGui import (QColor, QFont, QFontMetricsF, QImage, QImageReader, QPainter,
                           QPainterPath, QPen)

from .config import DEFAULTS

IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".bmp", ".webp", ".gif", ".tif", ".tiff", ".svg")
VIDEO_EXTS = (".mp4", ".mkv", ".avi", ".mov", ".webm", ".wmv", ".flv", ".m4v")

_QT_LOCK = threading.Lock()


def merged(kind, param):
    return {**DEFAULTS.get(kind, {}), **(param or {})}


# --------------------------------------------------------------------------
# Utilitários de imagem
# --------------------------------------------------------------------------
def qimage_to_bgra(img):
    img = img.convertToFormat(QImage.Format_ARGB32)
    w, h = img.width(), img.height()
    buf = np.frombuffer(img.constBits(), np.uint8, count=img.sizeInBytes())
    arr = buf.reshape(h, img.bytesPerLine() // 4, 4)[:, :w]
    return np.ascontiguousarray(arr)          # ARGB32 little-endian = bytes B,G,R,A


def drop_opaque_alpha(bgra):
    if bgra.shape[2] == 4 and bgra[..., 3].min() == 255:
        return np.ascontiguousarray(bgra[..., :3])
    return bgra


def load_frames(path, max_frames=300):
    """Lê imagem (ou GIF/WebP animado) -> lista de (frame, atraso_ms)."""
    with _QT_LOCK:
        r = QImageReader(path)
        r.setAutoTransform(True)
        frames = []
        if r.supportsAnimation() and r.imageCount() > 1:
            while len(frames) < max_frames:
                delay = r.nextImageDelay()
                img = r.read()
                if img.isNull():
                    break
                frames.append((drop_opaque_alpha(qimage_to_bgra(img)), max(20, delay)))
        else:
            img = r.read()
            if not img.isNull():
                frames.append((drop_opaque_alpha(qimage_to_bgra(img)), 0))
    return frames


def letterbox(img, W, H):
    """Encaixa a imagem em um quadro BGRA WxH transparente, mantendo a proporção."""
    if img.shape[2] == 3:
        img = np.dstack((img, np.full(img.shape[:2], 255, np.uint8)))
    h, w = img.shape[:2]
    s = min(W / w, H / h)
    nw, nh = max(1, int(w * s)), max(1, int(h * s))
    small = cv2.resize(img, (nw, nh), interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_LINEAR)
    out = np.zeros((H, W, 4), np.uint8)
    x, y = (W - nw) // 2, (H - nh) // 2
    out[y:y + nh, x:x + nw] = small
    return out


# --------------------------------------------------------------------------
# Texto
# --------------------------------------------------------------------------
def render_text(p, text, measure=None):
    """Desenha o texto com QPainter e devolve BGRA (alfa direto)."""
    with _QT_LOCK:
        font = QFont(p["family"])
        font.setPixelSize(max(4, int(p["size"])))
        font.setBold(bool(p["bold"]))
        font.setItalic(bool(p["italic"]))
        fm = QFontMetricsF(font)
        lines = (text if text else " ").split("\n")
        mlines = (measure if measure else (text if text else " ")).split("\n")
        lh = fm.lineSpacing()
        ow = float(p["outline"])
        shadow = bool(p["shadow"])
        sh_off = max(2.0, p["size"] * 0.05) if shadow else 0.0
        pad = 8 + ow + sh_off
        tw = max(1.0, max(fm.horizontalAdvance(ln) for ln in mlines))
        wd = int(min(4096, math.ceil(tw + 2 * pad)))
        ht = int(min(4096, math.ceil(lh * len(lines) + 2 * pad)))

        img = QImage(wd, ht, QImage.Format_ARGB32)
        img.fill(0)
        qp = QPainter(img)
        qp.setRenderHint(QPainter.Antialiasing, True)
        qp.setRenderHint(QPainter.TextAntialiasing, True)
        if p["bg"]:
            r, g, b = p["bg_color"]
            qp.fillRect(img.rect(), QColor(r, g, b, int(p["bg_alpha"] * 2.55)))
        path = QPainterPath()
        for i, ln in enumerate(lines):
            lw = fm.horizontalAdvance(ln)
            if p["align"] == "left":
                x = pad
            elif p["align"] == "right":
                x = pad + tw - lw
            else:
                x = pad + (tw - lw) / 2
            path.addText(x, pad + i * lh + fm.ascent(), font, ln)
        if shadow:
            qp.save()
            qp.translate(sh_off, sh_off)
            qp.fillPath(path, QColor(0, 0, 0, 160))
            qp.restore()
        if ow > 0:
            orr, og, ob = p["outline_color"]
            qp.setPen(QPen(QColor(orr, og, ob), ow * 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            qp.drawPath(path)
        r, g, b = p["color"]
        qp.fillPath(path, QColor(r, g, b))
        qp.end()
        return qimage_to_bgra(img)


def _digits_to_8(s):
    return re.sub(r"\d", "8", s)


class TextGrabber:
    def __init__(self, param):
        self.p = merged("text", param)
        self.file = self.p.get("file", "").strip()
        self.img = None
        self.mtime = None
        self.last_check = 0.0
        self._render(self._read_text())

    def _read_text(self):
        if self.file:
            try:
                with open(self.file, "r", encoding="utf-8-sig", errors="replace") as f:
                    return f.read().rstrip("\n")
            except Exception:
                return "(arquivo não encontrado)"
        return self.p["text"]

    def _render(self, text):
        self.cur = text
        self.img = render_text(self.p, text)

    def grab(self):
        if self.file and time.time() - self.last_check > 1.0:
            self.last_check = time.time()
            t = self._read_text()
            if t != self.cur:
                self._render(t)
        return self.img

    def close(self):
        pass


class ClockGrabber:
    def __init__(self, param):
        self.p = merged("clock", param)
        self.sec = None
        self.img = None

    def grab(self):
        sec = int(time.time())
        if sec != self.sec:
            self.sec = sec
            try:
                text = datetime.now().strftime(self.p["fmt"])
            except Exception:
                text = "formato inválido"
            self.img = render_text(self.p, text, _digits_to_8(text))
        return self.img

    def close(self):
        pass


class TimerGrabber:
    def __init__(self, param):
        self.p = merged("timer", param)
        self.t0 = time.time()
        self.shown = None
        self.img = None

    def grab(self):
        el = time.time() - self.t0
        if self.p["mode"] == "countdown":
            left = max(0.0, self.p["seconds"] - el)
            n = int(math.ceil(left))
            done = left <= 0
        else:
            n = int(el)
            done = False
        if n != self.shown:
            self.shown = n
            text = f"{n // 3600:02d}:{n % 3600 // 60:02d}:{n % 60:02d}"
            if done and self.p.get("end_text"):
                text = self.p["end_text"]
            self.img = render_text(self.p, text, _digits_to_8(text))
        return self.img

    def close(self):
        pass


# --------------------------------------------------------------------------
# Cor e gradiente
# --------------------------------------------------------------------------
class ColorGrabber:
    def __init__(self, param):
        p = merged("color", param)
        w, h = max(2, int(p["w"])), max(2, int(p["h"]))
        r, g, b = p["color"]
        a = int(max(0, min(100, p["alpha"])) * 2.55)
        if a >= 255:
            self.img = np.empty((h, w, 3), np.uint8)
            self.img[:] = (b, g, r)
        else:
            self.img = np.empty((h, w, 4), np.uint8)
            self.img[:] = (b, g, r, a)

    def grab(self):
        return self.img

    def close(self):
        pass


class GradientGrabber:
    def __init__(self, param):
        p = merged("gradient", param)
        w, h = max(2, int(p["w"])), max(2, int(p["h"]))
        c1 = np.array(p["color"][::-1], np.float32)
        c2 = np.array(p["color2"][::-1], np.float32)
        ang = math.radians(p["angle"])
        dx, dy = math.cos(ang), math.sin(ang)
        # trabalha em resolução menor e amplia (o degradê é suave)
        sw, sh = max(2, w // 4), max(2, h // 4)
        xs = np.linspace(-0.5, 0.5, sw, dtype=np.float32)[None, :] * w
        ys = np.linspace(-0.5, 0.5, sh, dtype=np.float32)[:, None] * h
        span = abs(dx) * w + abs(dy) * h
        t = np.clip((xs * dx + ys * dy) / max(span, 1e-6) + 0.5, 0.0, 1.0)[..., None]
        small = (c1 * (1 - t) + c2 * t).astype(np.uint8)
        self.img = cv2.resize(small, (w, h), interpolation=cv2.INTER_LINEAR)

    def grab(self):
        return self.img

    def close(self):
        pass


# --------------------------------------------------------------------------
# Imagem, apresentação de slides e vídeo
# --------------------------------------------------------------------------
class ImageGrabber:
    def __init__(self, param):
        p = merged("image", param)
        self.frames = load_frames(p["path"]) if p["path"] else []
        self.total = sum(d for _, d in self.frames) or 1
        self.t0 = time.time()

    def grab(self):
        if not self.frames:
            return None
        if len(self.frames) == 1:
            return self.frames[0][0]
        t = ((time.time() - self.t0) * 1000) % self.total
        acc = 0
        for f, d in self.frames:
            acc += d
            if t < acc:
                return f
        return self.frames[-1][0]

    def close(self):
        pass


class SlideshowGrabber:
    FADE = 0.6

    def __init__(self, param):
        p = merged("slideshow", param)
        self.W, self.H = max(2, int(p["w"])), max(2, int(p["h"]))
        self.interval = max(1.0, float(p["interval"]))
        folder = p["folder"]
        try:
            files = sorted((f for f in os.listdir(folder) if f.lower().endswith(IMAGE_EXTS)),
                           key=lambda s: [int(t) if t.isdigit() else t.lower()
                                          for t in re.split(r"(\d+)", s)])
        except Exception:
            files = []
        self.files = [os.path.join(folder, f) for f in files]
        if p["shuffle"]:
            random.shuffle(self.files)
        self.t0 = time.time()
        self.idx = -1
        self.cur = self.prev = None
        self.switched = 0.0

    def _load(self, i):
        for k in range(len(self.files)):           # pula arquivos ilegíveis
            fr = load_frames(self.files[(i + k) % len(self.files)], 1)
            if fr:
                return letterbox(fr[0][0], self.W, self.H)
        return None

    def grab(self):
        if not self.files:
            return None
        now = time.time()
        idx = int((now - self.t0) / self.interval) % len(self.files)
        if idx != self.idx:
            self.prev, self.idx = self.cur, idx
            self.cur = self._load(idx)
            self.switched = now
        if self.cur is None:
            return None
        k = (now - self.switched) / self.FADE
        if self.prev is not None and k < 1.0 and self.interval > 2 * self.FADE:
            return cv2.addWeighted(self.prev, 1 - k, self.cur, k, 0)
        return self.cur

    def close(self):
        pass


class VideoGrabber:
    """Reproduz um arquivo de vídeo local (sem áudio) em tempo real."""

    def __init__(self, param):
        p = merged("video", param)
        self.loop = bool(p["loop"])
        self.cap = cv2.VideoCapture(p["path"]) if p["path"] else None
        self.frame = None
        self.run = True
        if self.cap is not None and self.cap.isOpened():
            fps = self.cap.get(cv2.CAP_PROP_FPS)
            self.dt = 1.0 / fps if 1 <= fps <= 240 else 1 / 30.0
            self.t = threading.Thread(target=self._loop, daemon=True)
            self.t.start()
        else:
            self.t = None

    def _loop(self):
        nxt = time.perf_counter()
        while self.run:
            ok, f = self.cap.read()
            if ok:
                self.frame = f
            elif self.loop:
                self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                continue
            else:
                time.sleep(0.1)
                continue
            nxt += self.dt
            d = nxt - time.perf_counter()
            if d > 0:
                time.sleep(d)
            else:
                nxt = time.perf_counter()

    def grab(self):
        return self.frame

    def close(self):
        self.run = False
        if self.t is not None:
            self.t.join(1.0)
        if self.cap is not None:
            self.cap.release()


# --------------------------------------------------------------------------
# Região da tela
# --------------------------------------------------------------------------
class RegionGrabber:
    def __init__(self, param):
        import mss
        p = merged("region", param)
        self.sct = mss.mss()
        mons = self.sct.monitors
        idx = int(p["index"])
        m = mons[idx] if 0 < idx < len(mons) else mons[min(1, len(mons) - 1)]
        x = max(0, min(int(p["x"]), m["width"] - 2))
        y = max(0, min(int(p["y"]), m["height"] - 2))
        w = max(2, min(int(p["w"]), m["width"] - x))
        h = max(2, min(int(p["h"]), m["height"] - y))
        self.box = {"left": m["left"] + x, "top": m["top"] + y, "width": w, "height": h}

    def grab(self):
        img = np.asarray(self.sct.grab(self.box))
        return np.ascontiguousarray(img[:, :, :3])

    def close(self):
        self.sct.close()


GRABBERS = {
    "text": TextGrabber, "clock": ClockGrabber, "timer": TimerGrabber,
    "color": ColorGrabber, "gradient": GradientGrabber,
    "image": ImageGrabber, "slideshow": SlideshowGrabber, "video": VideoGrabber,
    "region": RegionGrabber,
}
