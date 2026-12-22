"""Captura, Chroma Key, composição em camadas e thread do motor de vídeo."""
import ctypes
import threading
import time

import cv2
import mss
import numpy as np
from PySide6.QtCore import QThread, Signal

from .fx import apply_color, apply_geometry, apply_opacity, trim_black

try:
    import win32gui
    import win32ui
    HAS_WIN = True
except ImportError:  # permite importar fora do Windows (testes)
    HAS_WIN = False


# --------------------------------------------------------------------------
# Grabbers
# --------------------------------------------------------------------------
def list_windows():
    res = []
    if not HAS_WIN:
        return res

    def cb(h, _):
        if win32gui.IsWindowVisible(h):
            t = win32gui.GetWindowText(h)
            if t.strip() and not t.startswith("SBO Studio"):
                res.append((h, t))
    win32gui.EnumWindows(cb, None)
    return res


# ponta do cursor = (0, 0)
_ARROW = np.array([(0, 0), (0, 16), (4, 12), (7, 19), (9, 18), (6, 11), (11, 11)], np.float32)


def draw_cursor(img, mon):
    """Desenha uma seta de cursor na posição atual do mouse (só no Windows)."""
    if not HAS_WIN:
        return
    try:
        flags, _h, (cx, cy) = win32gui.GetCursorInfo()
        if not flags & 1:                       # CURSOR_SHOWING
            return
        px, py = cx - mon["left"], cy - mon["top"]
        H, W = img.shape[:2]
        if not (0 <= px < W and 0 <= py < H):
            return
        k = max(1.0, H / 1080.0) * 1.2
        pts = (_ARROW * k + (px, py)).astype(np.int32)
        cv2.fillPoly(img, [pts], (255, 255, 255), cv2.LINE_AA)
        cv2.polylines(img, [pts], True, (0, 0, 0), 1, cv2.LINE_AA)
    except Exception:
        pass


class MonitorGrabber:
    def __init__(self, param):
        self.sct = mss.mss()
        mons = self.sct.monitors
        idx = int(param.get("index", 1))
        self.mon = mons[idx] if 0 < idx < len(mons) else mons[min(1, len(mons) - 1)]
        self.cursor = bool(param.get("cursor", True))

    def grab(self):
        img = np.asarray(self.sct.grab(self.mon))
        img = np.ascontiguousarray(img[:, :, :3])
        if self.cursor:
            draw_cursor(img, self.mon)
        return img

    def close(self):
        self.sct.close()


PW_CLIENTONLY = 1
PW_RENDERFULLCONTENT = 2


def _visible_bounds(hwnd):
    """Retângulo visível da janela, sem a sombra/borda invisível do Windows 10/11."""
    try:
        from ctypes import wintypes
        rect = wintypes.RECT()
        # DWMWA_EXTENDED_FRAME_BOUNDS = 9
        if ctypes.windll.dwmapi.DwmGetWindowAttribute(
                wintypes.HWND(hwnd), 9, ctypes.byref(rect), ctypes.sizeof(rect)) == 0:
            return rect.left, rect.top, rect.right, rect.bottom
    except Exception:
        pass
    return win32gui.GetWindowRect(hwnd)


def _print_window(hwnd, w, h, flags):
    hdc = win32gui.GetWindowDC(hwnd)
    mfc = win32ui.CreateDCFromHandle(hdc)
    save = mfc.CreateCompatibleDC()
    bmp = win32ui.CreateBitmap()
    bmp.CreateCompatibleBitmap(mfc, w, h)
    save.SelectObject(bmp)
    try:
        ctypes.windll.user32.PrintWindow(hwnd, save.GetSafeHdc(), flags)
        bits = bmp.GetBitmapBits(True)
        img = np.frombuffer(bits, np.uint8).reshape(h, w, 4)
        return np.ascontiguousarray(img[:, :, :3])
    finally:
        win32gui.DeleteObject(bmp.GetHandle())
        save.DeleteDC()
        mfc.DeleteDC()
        win32gui.ReleaseDC(hwnd, hdc)


class WindowGrabber:
    """Captura uma janela com PrintWindow (funciona mesmo coberta por outras).

    client_only=True (padrão): só a área de conteúdo – sem barra de título/ícone, menus de
    sistema nem bordas (é isso que elimina a moldura preta enorme do Windows 10/11).
    client_only=False: janela inteira, mas já recortada para a borda visível.
    """

    def __init__(self, param):
        self.title = param.get("title", "")
        self.hwnd = int(param.get("hwnd", 0))
        self.client_only = bool(param.get("client_only", True))
        self.screen_fallback = bool(param.get("screen_fallback", False))
        self.last = None
        self.last_find = 0
        self.sct = None

    def _resolve(self):
        if self.hwnd and HAS_WIN and win32gui.IsWindow(self.hwnd) \
                and win32gui.GetWindowText(self.hwnd) == self.title:
            return self.hwnd
        if time.time() - self.last_find < 1.0:
            return 0
        self.last_find = time.time()
        for h, t in list_windows():
            if t == self.title:
                self.hwnd = h
                return h
        return 0

    def _screen_grab(self, hwnd):
        """Plano B quando o PrintWindow devolve preto: copia da tela (janela precisa estar visível)."""
        if self.client_only:
            _, _, cw, ch = win32gui.GetClientRect(hwnd)
            x, y = win32gui.ClientToScreen(hwnd, (0, 0))
            region = {"left": x, "top": y, "width": cw, "height": ch}
        else:
            l, t, r, b = _visible_bounds(hwnd)
            region = {"left": l, "top": t, "width": r - l, "height": b - t}
        if region["width"] < 2 or region["height"] < 2:
            return None
        if self.sct is None:
            self.sct = mss.mss()
        return np.ascontiguousarray(np.asarray(self.sct.grab(region))[:, :, :3])

    def grab(self):
        if not HAS_WIN:
            return None
        hwnd = self._resolve()
        if not hwnd or win32gui.IsIconic(hwnd):
            return self.last
        if self.client_only:
            _, _, w, h = win32gui.GetClientRect(hwnd)
            if w < 2 or h < 2:
                return self.last
            img = _print_window(hwnd, w, h, PW_CLIENTONLY | PW_RENDERFULLCONTENT)
        else:
            wl, wt, wr, wb = win32gui.GetWindowRect(hwnd)
            w, h = wr - wl, wb - wt
            if w < 2 or h < 2:
                return self.last
            img = _print_window(hwnd, w, h, PW_RENDERFULLCONTENT)
            vl, vt, vr, vb = _visible_bounds(hwnd)
            x0, y0 = max(0, vl - wl), max(0, vt - wt)
            x1, y1 = min(w, vr - wl), min(h, vb - wt)
            if x1 - x0 >= 2 and y1 - y0 >= 2 and (x0, y0, x1, y1) != (0, 0, w, h):
                img = np.ascontiguousarray(img[y0:y1, x0:x1])
        if self.screen_fallback and img[::8, ::8].max() == 0:
            try:
                alt = self._screen_grab(hwnd)
                if alt is not None:
                    img = alt
            except Exception:
                pass
        self.last = img
        return img

    def close(self):
        if self.sct is not None:
            try:
                self.sct.close()
            except Exception:
                pass


class CameraGrabber:
    def __init__(self, param):
        idx = int(param.get("index", 0))
        backend = cv2.CAP_DSHOW if HAS_WIN else 0
        self.cap = cv2.VideoCapture(idx, backend)
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
        self.frame = None
        self.run = True
        self.t = threading.Thread(target=self._loop, daemon=True)
        self.t.start()

    def _loop(self):
        while self.run:
            ok, f = self.cap.read()
            if ok:
                self.frame = f
            else:
                time.sleep(0.05)

    def grab(self):
        return self.frame

    def close(self):
        self.run = False
        self.t.join(1.0)
        self.cap.release()


class ImageGrabber:
    """Imagem estática (PNG/JPG/BMP/WEBP); PNG com transparência é respeitado."""

    def __init__(self, param):
        data = np.fromfile(param.get("path", ""), np.uint8)
        img = cv2.imdecode(data, cv2.IMREAD_UNCHANGED)
        if img is None:
            raise ValueError("imagem inválida")
        if img.dtype != np.uint8:
            img = (img.astype(np.float32) / (257.0 if img.dtype == np.uint16 else 1.0)).clip(0, 255).astype(np.uint8)
        if img.ndim == 2:
            img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
        self.img = np.ascontiguousarray(img)

    def grab(self):
        return self.img

    def close(self):
        pass


class ColorGrabber:
    """Cor sólida (a fonte ocupa a tela inteira ao ser criada)."""

    def __init__(self, param):
        c = str(param.get("color", "#2d5a88")).lstrip("#")
        r, g, b = int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)
        self.img = np.full((16, 16, 3), (b, g, r), np.uint8)

    def grab(self):
        return self.img

    def close(self):
        pass


class TextGrabber:
    """Texto desenhado com Qt (aceita acentos, qualquer fonte instalada e várias linhas)."""

    def __init__(self, param):
        from PySide6.QtCore import QRect
        from PySide6.QtGui import QColor, QFont, QFontMetrics, QImage, QPainter

        text = param.get("text", "") or " "
        font = QFont(param.get("font", "Segoe UI"))
        font.setPixelSize(max(6, int(param.get("size", 64))))
        font.setBold(bool(param.get("bold", False)))
        align = {"left": Qt_AlignLeft, "center": Qt_AlignHCenter, "right": Qt_AlignRight}.get(
            param.get("align", "left"), Qt_AlignLeft)
        pad = max(4, int(param.get("size", 64)) // 8)
        box = QFontMetrics(font).boundingRect(QRect(0, 0, 4000, 4000), align, text)
        w, h = box.width() + 2 * pad, box.height() + 2 * pad
        img = QImage(w, h, QImage.Format_ARGB32_Premultiplied)
        bg = param.get("bg", "")
        img.fill(QColor(bg) if bg else QColor(0, 0, 0, 0))
        p = QPainter(img)
        p.setRenderHint(QPainter.TextAntialiasing)
        p.setRenderHint(QPainter.Antialiasing)
        p.setFont(font)
        p.setPen(QColor(param.get("color", "#ffffff")))
        p.drawText(QRect(pad, pad, box.width(), box.height()), align, text)
        p.end()
        img = img.convertToFormat(QImage.Format_RGBA8888)
        buf = np.frombuffer(img.constBits(), np.uint8).reshape(h, img.bytesPerLine())[:, :w * 4]
        rgba = buf.reshape(h, w, 4)
        self.img = np.ascontiguousarray(cv2.cvtColor(rgba, cv2.COLOR_RGBA2BGRA))

    def grab(self):
        return self.img

    def close(self):
        pass


from PySide6.QtCore import Qt as _Qt  # noqa: E402

Qt_AlignLeft = int(_Qt.AlignLeft)
Qt_AlignHCenter = int(_Qt.AlignHCenter)
Qt_AlignRight = int(_Qt.AlignRight)


def make_grabber(src):
    return {"monitor": MonitorGrabber, "window": WindowGrabber, "camera": CameraGrabber,
            "image": ImageGrabber, "color": ColorGrabber, "text": TextGrabber}[src.kind](src.param)


# --------------------------------------------------------------------------
# Chroma Key
# --------------------------------------------------------------------------
def chroma_key(bgr, ch):
    """Devolve BGRA com alfa calculado pela distância de croma (Cr/Cb) à cor-chave."""
    alpha_in = None
    if bgr.shape[2] == 4:
        alpha_in = bgr[..., 3]
        bgr = np.ascontiguousarray(bgr[..., :3])
    r, g, b = ch.key_rgb()
    ycc = cv2.cvtColor(bgr, cv2.COLOR_BGR2YCrCb).astype(np.float32)
    kc = cv2.cvtColor(np.uint8([[[b, g, r]]]), cv2.COLOR_BGR2YCrCb)[0, 0].astype(np.float32)
    cr = ycc[..., 1] - 128.0
    cb = ycc[..., 2] - 128.0
    kcr, kcb = kc[1] - 128.0, kc[2] - 128.0
    dist = np.sqrt((cr - kcr) ** 2 + (cb - kcb) ** 2)

    t = ch.similarity / 1000.0 * 100.0
    s = max(1.0, ch.smoothness / 1000.0 * 100.0)
    alpha = np.clip((dist - t) / s, 0.0, 1.0)

    kn = float(np.hypot(kcr, kcb))
    if ch.spill > 0 and kn > 1.0:
        sr = ch.spill / 1000.0 * 100.0 + 1.0
        w = np.clip(1.0 - (dist - t) / (s + sr), 0.0, 1.0)
        ux, uy = kcr / kn, kcb / kn
        proj = np.maximum(cr * ux + cb * uy, 0.0) * w
        ycc[..., 1] = 128.0 + cr - proj * ux
        ycc[..., 2] = 128.0 + cb - proj * uy
    out = cv2.cvtColor(np.clip(ycc, 0, 255).astype(np.uint8), cv2.COLOR_YCrCb2BGR)
    a8 = (alpha * 255.0).astype(np.uint8)
    if alpha_in is not None:
        a8 = (a8.astype(np.uint16) * alpha_in // 255).astype(np.uint8)
    return np.dstack((out, a8))


def blend(canvas, img, x, y):
    H, W = canvas.shape[:2]
    h, w = img.shape[:2]
    x0, y0 = max(x, 0), max(y, 0)
    x1, y1 = min(x + w, W), min(y + h, H)
    if x1 <= x0 or y1 <= y0:
        return
    sub = img[y0 - y:y1 - y, x0 - x:x1 - x]
    roi = canvas[y0:y1, x0:x1]
    if sub.shape[2] == 4:
        a = sub[..., 3:4].astype(np.uint16)
        roi[:] = ((roi.astype(np.uint16) * (255 - a) + sub[..., :3].astype(np.uint16) * a) // 255).astype(np.uint8)
    else:
        roi[:] = sub


# --------------------------------------------------------------------------
# Motor
# --------------------------------------------------------------------------
class Engine(QThread):
    frame_ready = Signal(object, object)   # (preview, programa|None) já reduzidos
    fps_update = Signal(float)

    def __init__(self, model, cfg):
        super().__init__()
        self.model, self.cfg = model, cfg
        self.running = True
        self.studio = False
        self.program = model.scenes[0]
        self.preview = model.scenes[0]
        self.grabbers = {}
        self.outputs = []
        self.trans = None
        self.last_program = None

    # ---- grabbers
    def _grabber(self, src):
        ent = self.grabbers.get(src.uid)
        now = time.time()
        if ent and ent[0] == src.key():
            if ent[1] is not None or now - ent[2] < 2.0:   # falhas: tenta de novo a cada 2 s
                return ent[1]
        if ent:
            self._close(ent[1])
            del self.grabbers[src.uid]
        try:
            g = make_grabber(src)
        except Exception:
            g = None
        self.grabbers[src.uid] = (src.key(), g, now)
        return g

    @staticmethod
    def _close(g):
        try:
            g.close()
        except Exception:
            pass

    def _gc(self):
        alive = {s.uid for sc in list(self.model.scenes) for s in sc.sources}
        for uid in [u for u in self.grabbers if u not in alive]:
            self._close(self.grabbers.pop(uid)[1])

    # ---- composição
    def render_scene(self, scene, W, H):
        canvas = np.zeros((H, W, 3), np.uint8)
        if scene is None:
            return canvas
        for src in reversed(list(scene.sources)):
            if not src.visible:
                continue
            g = self._grabber(src)
            if g is None:
                continue
            try:
                frame = g.grab()
            except Exception:
                frame = None
            if frame is None:
                continue
            src.last_raw = frame if frame.shape[2] == 3 else np.ascontiguousarray(frame[..., :3])
            frame = apply_geometry(frame, src.fx)
            if src.param.get("trim_black"):
                frame = trim_black(frame)
            fh, fw = frame.shape[:2]
            src.native = (fw, fh)
            if src.w <= 0 or src.h <= 0:      # auto-fit no primeiro frame
                if src.kind == "color":
                    src.x = src.y = 0.0
                    src.w, src.h = float(W), float(H)
                else:
                    # monitor/janela preenchem a tela (sem moldura preta enorme); o resto só reduz
                    s_fit = min(W / fw, H / fh)
                    if src.kind not in ("monitor", "window"):
                        s_fit = min(1.0, s_fit)
                    src.w, src.h = fw * s_fit, fh * s_fit
                    src.x, src.y = (W - src.w) / 2, (H - src.h) / 2
            w, h = int(round(src.w)), int(round(src.h))
            x, y = int(round(src.x)), int(round(src.y))
            if w < 2 or h < 2 or x >= W or y >= H or x + w <= 0 or y + h <= 0:
                continue
            interp = cv2.INTER_AREA if w < fw else cv2.INTER_LINEAR
            img = cv2.resize(frame, (w, h), interpolation=interp)
            if src.chroma.enabled:
                img = chroma_key(img, src.chroma)
            img = apply_color(img, src.fx)
            img = apply_opacity(img, src.fx.opacity)
            blend(canvas, img, x, y)
        return canvas

    def transition_to(self, scene, fade, ms):
        if scene is self.program:
            return
        if fade and ms > 0 and self.last_program is not None:
            self.trans = (time.perf_counter(), ms / 1000.0, self.last_program)
        self.program = scene

    def run(self):
        count, tfps, n = 0, time.perf_counter(), 0
        while self.running:
            t0 = time.perf_counter()
            fps = max(1, int(self.cfg["fps"]))
            W, H = self.cfg["base"]
            prog = self.render_scene(self.program, W, H)
            if self.trans:
                ts, dur, frm = self.trans
                k = (t0 - ts) / dur
                if k >= 1 or frm.shape != prog.shape:
                    self.trans = None
                else:
                    prog = cv2.addWeighted(frm, 1 - k, prog, k, 0)
            self.last_program = prog

            pw = 960
            ph = max(2, int(pw * H / W))
            prev_small = None
            if self.studio:
                prev = self.render_scene(self.preview, W, H)
                prev_small = cv2.resize(prev, (pw, ph), interpolation=cv2.INTER_AREA)
            prog_small = cv2.resize(prog, (pw, ph), interpolation=cv2.INTER_AREA)
            if self.studio:
                self.frame_ready.emit(prev_small, prog_small)
            else:
                self.frame_ready.emit(prog_small, None)

            outs = list(self.outputs)
            if outs:
                cache = {}
                for o in outs:
                    key = o.size
                    if key not in cache:
                        f = prog if key == (W, H) else cv2.resize(prog, key, interpolation=cv2.INTER_AREA)
                        cache[key] = f.tobytes()
                    o.push_video(cache[key])

            count += 1
            n += 1
            if n % 90 == 0:
                self._gc()
            now = time.perf_counter()
            if now - tfps >= 1.0:
                self.fps_update.emit(count / (now - tfps))
                count, tfps = 0, now
            d = 1.0 / fps - (time.perf_counter() - t0)
            if d > 0:
                time.sleep(d)
        for ent in self.grabbers.values():
            self._close(ent[1])
        self.grabbers.clear()

    def stop(self):
        self.running = False
        self.wait(3000)
