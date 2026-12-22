"""Sessões de saída FFmpeg (gravação em arquivo e transmissão RTMP)."""
import os
import queue
import shutil
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

from .config import APP_DIR


def find_ffmpeg():
    base = getattr(sys, "_MEIPASS", None)
    cands = []
    if base:
        cands.append(Path(base) / "ffmpeg.exe")
    here = Path(__file__).resolve().parent.parent
    cands += [here / "ffmpeg.exe", here / "ffmpeg"]
    for c in cands:
        if c.exists():
            return str(c)
    return shutil.which("ffmpeg")


def _free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def video_codec_args(cfg):
    enc = cfg.get("encoder", "x264")
    if enc == "nvenc":
        return ["-c:v", "h264_nvenc", "-preset", "p4", "-rc", "cbr"]
    if enc == "qsv":
        return ["-c:v", "h264_qsv", "-preset", "veryfast"]
    if enc == "amf":
        return ["-c:v", "h264_amf", "-quality", "speed"]
    return ["-c:v", "libx264", "-preset", cfg.get("x264_preset", "veryfast")]


class OutputSession:
    """kind: 'rec' (target = caminho do arquivo) ou 'live' (target = URL RTMP completa)."""

    def __init__(self, kind, cfg, target):
        self.kind, self.cfg, self.target = kind, cfg, target
        ow, oh = cfg["out"]
        self.size = (int(ow) // 2 * 2, int(oh) // 2 * 2)
        self.vq = queue.Queue(maxsize=4)
        self.aq = queue.Queue(maxsize=400)
        self.proc = None
        self.port = _free_port()
        self.log = APP_DIR / f"ffmpeg_{kind}.log"
        self.stopping = False

    def start(self):
        ff = find_ffmpeg()
        if not ff:
            raise RuntimeError("ffmpeg não encontrado (coloque ffmpeg.exe ao lado do app).")
        c = self.cfg
        vb = int(c["vbitrate"])
        fps = int(c["fps"])
        cmd = [ff, "-y", "-loglevel", "warning",
               "-thread_queue_size", "512", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{self.size[0]}x{self.size[1]}",
               "-framerate", str(fps), "-i", "-",
               "-thread_queue_size", "512", "-f", "s16le", "-ar", "48000", "-ac", "2", "-i", f"tcp://127.0.0.1:{self.port}?listen=1",
               *video_codec_args(c), "-pix_fmt", "yuv420p",
               "-b:v", f"{vb}k", "-maxrate", f"{vb}k", "-bufsize", f"{vb * 2}k", "-g", str(fps * 2),
               "-c:a", "aac", "-b:a", f"{int(c['abitrate'])}k"]
        if self.kind == "live":
            cmd += ["-f", "flv", self.target]
        else:
            Path(self.target).parent.mkdir(parents=True, exist_ok=True)
            cmd += [self.target]
        APP_DIR.mkdir(parents=True, exist_ok=True)
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                                     stderr=open(self.log, "wb"), creationflags=flags)
        threading.Thread(target=self._video_loop, daemon=True).start()
        threading.Thread(target=self._audio_loop, daemon=True).start()

    def alive(self):
        return self.proc is not None and self.proc.poll() is None

    def log_tail(self):
        try:
            return self.log.read_text(errors="ignore")[-600:]
        except Exception:
            return ""

    def push_video(self, data):
        try:
            self.vq.put_nowait(data)
        except queue.Full:
            pass

    def push_audio(self, data):
        try:
            self.aq.put_nowait(data)
        except queue.Full:
            pass

    def _video_loop(self):
        try:
            while True:
                d = self.vq.get()
                if d is None:
                    break
                self.proc.stdin.write(d)
        except Exception:
            pass
        finally:
            try:
                self.proc.stdin.close()
            except Exception:
                pass

    def _audio_loop(self):
        sock = None
        t0 = time.time()
        while time.time() - t0 < 20 and not self.stopping:
            try:
                sock = socket.create_connection(("127.0.0.1", self.port), timeout=2)
                break
            except OSError:
                time.sleep(0.2)
        if sock is None:
            return
        try:
            while True:
                d = self.aq.get()
                if d is None:
                    break
                sock.sendall(d)
        except Exception:
            pass
        finally:
            try:
                sock.close()
            except Exception:
                pass

    def stop(self):
        self.stopping = True
        self.vq.put(None) if not self.vq.full() else self._force_none(self.vq)
        self.aq.put(None) if not self.aq.full() else self._force_none(self.aq)
        if self.proc:
            try:
                self.proc.wait(timeout=10)
            except Exception:
                self.proc.kill()

    @staticmethod
    def _force_none(q):
        try:
            while True:
                q.get_nowait()
        except queue.Empty:
            pass
        q.put(None)
