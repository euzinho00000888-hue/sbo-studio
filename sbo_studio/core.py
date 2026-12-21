"""Captura, Chroma Key, composição em camadas e thread do motor de vídeo."""
import ctypes
import threading
import time

import cv2
import mss
import numpy as np
from PySide6.QtCore import QThread, Signal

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
            if t.strip():
                res.append((h, t))
    win32gui.EnumWindows(cb, None)
    return res


class MonitorGrabber:
    def __init__(self, param):
        self.sct = mss.mss()
        mons = self.sct.monitors
        idx = int(param.get("index", 1))
        self.mon = mons[idx] if 0 < idx < len(mons) else mons[min(1, len(mons) - 1)]

    def grab(self):
        img = np.asarray(self.sct.grab(self.mon))
        return np.ascontiguousarray(img[:, :, :3])

    def close(self):
        self.sct.close()


class WindowGrabber:
    def __init__(self, param):
        self.title = param.get("title", "")
        self.hwnd = int(param.get("hwnd", 0))
        self.last = None
        self.last_find = 0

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

    def grab(self):
        if not HAS_WIN:
            return None
        hwnd = self._resolve()
        if not hwnd or win32gui.IsIconic(hwnd):
            return self.last
        # Área de cliente apenas (sem barra de título, menus nem bordas da janela)
        cl, ct, cr, cb = win32gui.GetClientRect(hwnd)
        cw, ch = cr - cl, cb - ct
        if cw < 2 or ch < 2:
            return self.last
        # Converte a origem da área de cliente para coordenadas de tela
        pt = win32gui.POINT(0, 0)
        win32gui.ClientToScreen(hwnd, ctypes.byref(pt))
        l, t = pt.x, pt.y
        hdc = win32gui.GetWindowDC(hwnd)
        mfc = win32ui.CreateDCFromHandle(hdc)
        save = mfc.CreateCompatibleDC()
        bmp = win32ui.CreateBitmap()
        bmp.CreateCompatibleBitmap(mfc, cw, ch)
        save.SelectObject(bmp)
        try:
            ctypes.windll.user32.PrintWindow(hwnd, save.GetSafeHdc(), 1)  # PW_CLIENTONLY
            bits = bmp.GetBitmapBits(True)
            img = np.frombuffer(bits, np.uint8).reshape(ch, cw, 4)
            self.last = np.ascontiguousarray(img[:, :, :3])
        finally:
            win32gui.DeleteObject(bmp.GetHandle())
            save.DeleteDC()
            mfc.DeleteDC()
            win32gui.ReleaseDC(hwnd, hdc)
        return self.last

    def close(self):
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
    """Imagem estática (fonte de imagem). Carrega o arquivo uma vez e repete o frame."""
    def __init__(self, param):
        self.path = param.get("path", "")
        self.frame = None
        self._load()

    def _load(self):
        if self.path:
            f = cv2.imread(self.path, cv2.IMREAD_COLOR)
            if f is not None:
                self.frame = f

    def grab(self):
        return self.frame

    def close(self):
        pass


class TextGrabber:
    """Texto estático renderizado com OpenCV."""
    def __init__(self, param):
        self.text = param.get("text", "Texto")
        self.size = int(param.get("size", 40))
        color = param.get("color", [255, 255, 255])
        self.color = (int(color[0]), int(color[1]), int(color[2])) if len(color) == 3 else (255, 255, 255)
        self.frame = None
        self._render()

    def _render(self):
        # Tamanho base do canvas do texto (será redimensionado pelo preenchimento da fonte)
        fw, fh = 960, 540
        f = np.zeros((fh, fw, 3), np.uint8)
        font = cv2.FONT_HERSHEY_SIMPLEX
        scale = self.size / 30.0
        thick = max(1, int(self.size / 20.0))
        (tw, th), _ = cv2.getTextSize(self.text, font, scale, thick)
        x = max(0, (fw - tw) // 2)
        y = max(th, (fh + th) // 2)
        cv2.putText(f, self.text, (x, y), font, scale, self.color, thick, cv2.LINE_AA)
        self.frame = f

    def grab(self):
        return self.frame

    def close(self):
        pass


def make_grabber(src):
    return {"monitor": MonitorGrabber, "window": WindowGrabber,
            "camera": CameraGrabber, "image": ImageGrabber,
            "text": TextGrabber}[src.kind](src.param)


# --------------------------------------------------------------------------
# Chroma Key
# --------------------------------------------------------------------------
def chroma_key(bgr, ch):
    """Devolve BGRA com alfa calculado pela distância de croma (Cr/Cb) à cor-chave."""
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
        if ent and ent[0] == src.key():
            return ent[1]
        if ent:
            self._close(ent[1])
            del self.grabbers[src.uid]
        try:
            g = make_grabber(src)
        except Exception:
            return None
        self.grabbers[src.uid] = (src.key(), g)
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
            src.last_raw = frame
            fh, fw = frame.shape[:2]
            if src.w <= 0 or src.h <= 0:      # auto-fit no primeiro frame
                if src.fill == "stretch":
                    src.w, src.h = float(W), float(H)
                    src.x, src.y = 0.0, 0.0
                elif src.fill == "fill":
                    s = max(W / fw, H / fh)
                    src.w, src.h = fw * s, fh * s
                    src.x, src.y = (W - src.w) / 2, (H - src.h) / 2
                else:  # fit (mantém proporção, pode sobrar borda)
                    s = min(1.0, W / fw, H / fh)
                    src.w, src.h = fw * s, fh * s
                    src.x, src.y = (W - src.w) / 2, (H - src.h) / 2
            w, h = int(round(src.w)), int(round(src.h))
            x, y = int(round(src.x)), int(round(src.y))
            if w < 2 or h < 2 or x >= W or y >= H or x + w <= 0 or y + h <= 0:
                continue
            interp = cv2.INTER_AREA if w < fw else cv2.INTER_LINEAR
            img = cv2.resize(frame, (w, h), interpolation=interp)
            if src.chroma.enabled:
                img = chroma_key(img, src.chroma)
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
