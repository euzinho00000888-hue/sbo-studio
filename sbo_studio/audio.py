"""Captura de microfone e áudio do sistema (loopback WASAPI) + mixagem 48 kHz estéreo."""
import threading
import time

import numpy as np

try:
    import sounddevice as sd
except Exception:
    sd = None
try:
    import pyaudiowpatch as pyaudio
except Exception:
    pyaudio = None

RATE = 48000
CHUNK = 1024


def to_stereo48(a, rate):
    if a.ndim == 1:
        a = a[:, None]
    a = np.repeat(a, 2, 1) if a.shape[1] == 1 else a[:, :2]
    if rate != RATE and len(a) > 1:
        n = int(len(a) * RATE / rate)
        x = np.linspace(0, len(a) - 1, n)
        idx = np.arange(len(a))
        a = np.stack([np.interp(x, idx, a[:, i]) for i in range(2)], 1)
    return a.astype(np.float32)


def input_device_names():
    if sd is None:
        return []
    try:
        return [d["name"] for d in sd.query_devices() if d["max_input_channels"] > 0]
    except Exception:
        return []


class Channel:
    def __init__(self, name):
        self.name = name
        self.gain_db = 0.0
        self.muted = False
        self.level_db = -100.0
        self.buf = np.zeros((0, 2), np.float32)
        self.lock = threading.Lock()

    def push(self, arr):
        with self.lock:
            self.buf = np.concatenate((self.buf, arr))
            if len(self.buf) > RATE // 2:
                self.buf = self.buf[-RATE // 4:]

    def pull(self, n):
        with self.lock:
            out = self.buf[:n]
            self.buf = self.buf[n:]
        if len(out) < n:
            out = np.concatenate((out, np.zeros((n - len(out), 2), np.float32)))
        return out


class AudioEngine:
    def __init__(self):
        self.mic = Channel("Mic/Aux")
        self.desktop = Channel("Áudio do desktop")
        self.channels = [self.mic, self.desktop]
        self.sinks = []
        self.errors = []
        self.running = False
        self._mic_stream = None
        self._pa = None
        self._pa_stream = None
        self._thread = None

    # ---- dispositivos
    def _start_mic(self, name):
        if sd is None:
            raise RuntimeError("sounddevice indisponível")
        dev = None
        if name:
            for i, d in enumerate(sd.query_devices()):
                if d["name"] == name and d["max_input_channels"] > 0:
                    dev = i
                    break
        info = sd.query_devices(dev, "input")
        ch = max(1, min(2, int(info["max_input_channels"])))
        rate = int(info["default_samplerate"])

        def cb(indata, frames, t, status):
            self.mic.push(to_stereo48(indata.copy(), rate))
        self._mic_stream = sd.InputStream(device=dev, channels=ch, samplerate=rate,
                                          dtype="float32", callback=cb)
        self._mic_stream.start()

    def _start_loopback(self):
        if pyaudio is None:
            raise RuntimeError("PyAudioWPatch indisponível")
        self._pa = pyaudio.PyAudio()
        wasapi = self._pa.get_host_api_info_by_type(pyaudio.paWASAPI)
        out = self._pa.get_device_info_by_index(wasapi["defaultOutputDevice"])
        if not out.get("isLoopbackDevice"):
            for lb in self._pa.get_loopback_device_info_generator():
                if out["name"] in lb["name"]:
                    out = lb
                    break
        ch = int(out["maxInputChannels"]) or 2
        rate = int(out["defaultSampleRate"])

        def cb(data, frames, ti, status):
            a = np.frombuffer(data, np.int16).reshape(-1, ch).astype(np.float32) / 32768.0
            self.desktop.push(to_stereo48(a, rate))
            return (None, pyaudio.paContinue)
        self._pa_stream = self._pa.open(format=pyaudio.paInt16, channels=ch, rate=rate, input=True,
                                        input_device_index=out["index"], frames_per_buffer=CHUNK,
                                        stream_callback=cb)

    def start(self, cfg):
        self.stop_devices()
        self.errors = []
        try:
            self._start_mic(cfg.get("mic_device", ""))
        except Exception as e:
            self.errors.append(f"Microfone: {e}")
        if cfg.get("desktop_audio", True):
            try:
                self._start_loopback()
            except Exception as e:
                self.errors.append(f"Áudio do desktop: {e}")
        if not self.running:
            self.running = True
            self._thread = threading.Thread(target=self._mix_loop, daemon=True)
            self._thread.start()

    def stop_devices(self):
        for obj in (self._mic_stream, self._pa_stream):
            try:
                if obj:
                    obj.stop()
                    obj.close()
            except Exception:
                pass
        try:
            if self._pa:
                self._pa.terminate()
        except Exception:
            pass
        self._mic_stream = self._pa_stream = self._pa = None

    def stop(self):
        self.running = False
        self.stop_devices()

    # ---- mixagem em tempo real
    def _mix_loop(self):
        period = CHUNK / RATE
        nxt = time.perf_counter()
        while self.running:
            mix = np.zeros((CHUNK, 2), np.float32)
            for ch in self.channels:
                data = ch.pull(CHUNK) * (10 ** (ch.gain_db / 20.0))
                pk = float(np.abs(data).max())
                if ch.muted:
                    ch.level_db = -100.0
                    continue
                ch.level_db = 20 * np.log10(pk) if pk > 1e-5 else -100.0
                mix += data
            pcm = (np.clip(mix, -1, 1) * 32767).astype(np.int16).tobytes()
            for s in list(self.sinks):
                s(pcm)
            nxt += period
            d = nxt - time.perf_counter()
            if d > 0:
                time.sleep(d)
            elif d < -0.5:
                nxt = time.perf_counter()
