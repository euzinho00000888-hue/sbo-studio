"""Configuração, modelo de cenas e fontes do SBO Studio."""
import json
import uuid
from pathlib import Path

APP_DIR = Path.home() / ".sbo_studio"
CFG_FILE = APP_DIR / "config.json"
SCENES_FILE = APP_DIR / "scenes.json"

DEFAULT_CFG = {
    "base": [1920, 1080],
    "out": [1920, 1080],
    "fps": 30,
    "vbitrate": 6000,
    "abitrate": 160,
    "folder": str(Path.home() / "Videos"),
    "fmt": "mp4",
    "mic_device": "",          # vazio = padrão do sistema
    "desktop_audio": True,
    "profile": "Sem nome",
    "collection": "Sem nome",
    "stream_url": "rtmp://a.rtmp.youtube.com/live2",
}

KEY_PRESETS = {"Verde": (0, 255, 0), "Azul": (0, 0, 255), "Magenta": (255, 0, 255)}

# Estilo comum às fontes de texto (texto, relógio, cronômetro)
TEXT_STYLE = {
    "family": "Arial", "size": 72, "color": [255, 255, 255],
    "bold": False, "italic": False, "align": "center",
    "outline": 0, "outline_color": [0, 0, 0], "shadow": False,
    "bg": False, "bg_color": [0, 0, 0], "bg_alpha": 60,
}

# Parâmetros padrão de cada tipo de fonte
DEFAULTS = {
    "monitor": {"index": 1},
    "region": {"index": 1, "x": 0, "y": 0, "w": 800, "h": 600},
    "window": {},
    "camera": {"index": 0},
    "image": {"path": ""},
    "slideshow": {"folder": "", "interval": 5, "shuffle": False, "w": 1920, "h": 1080},
    "video": {"path": "", "loop": True},
    "text": {**TEXT_STYLE, "text": "Meu texto", "file": ""},
    "clock": {**TEXT_STYLE, "fmt": "%H:%M:%S"},
    "timer": {**TEXT_STYLE, "mode": "countdown", "seconds": 300, "end_text": "00:00:00"},
    "color": {"color": [0, 120, 255], "alpha": 100, "w": 1920, "h": 1080},
    "gradient": {"color": [255, 60, 60], "color2": [60, 60, 255], "angle": 90,
                 "w": 1920, "h": 1080},
}
SIZED_KINDS = ("color", "gradient", "slideshow")   # nascem do tamanho da tela base
TEXT_KINDS = ("text", "clock", "timer")


def load_cfg():
    cfg = dict(DEFAULT_CFG)
    try:
        cfg.update(json.loads(CFG_FILE.read_text(encoding="utf-8")))
    except Exception:
        pass
    return cfg


def save_cfg(cfg):
    try:
        APP_DIR.mkdir(parents=True, exist_ok=True)
        CFG_FILE.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    except Exception:
        pass


class Chroma:
    def __init__(self):
        self.enabled = False
        self.preset = "Verde"
        self.color = (0, 255, 0)  # RGB, usado em "Personalizado"
        self.similarity = 400
        self.smoothness = 80
        self.spill = 100

    def key_rgb(self):
        return tuple(self.color) if self.preset == "Personalizado" else KEY_PRESETS[self.preset]

    def to_dict(self):
        d = dict(self.__dict__)
        d["color"] = list(self.color)
        return d

    @staticmethod
    def from_dict(d):
        c = Chroma()
        for k, v in (d or {}).items():
            if hasattr(c, k):
                setattr(c, k, tuple(v) if k == "color" else v)
        return c


class Source:
    def __init__(self, name, kind, param=None):
        self.uid = uuid.uuid4().hex
        self.name = name
        self.kind = kind            # ver DEFAULTS
        self.param = param or {}
        self.x = self.y = 0.0
        self.w = self.h = 0.0       # 0 = ainda não ajustado (auto-fit no 1º frame)
        self.visible = True
        self.locked = False
        self.chroma = Chroma()
        self.opacity = 100          # 0-100
        self.brightness = 0         # -100..100
        self.contrast = 100         # 0..300 (%)
        self.saturation = 100       # 0..300 (%)
        self.anchor = None          # (x, y) para manter a posição ao reajustar o tamanho
        self.last_raw = None        # último frame bruto (conta-gotas)

    def key(self):
        return (self.kind, json.dumps(self.param, sort_keys=True))

    def to_dict(self):
        return {"name": self.name, "kind": self.kind, "param": self.param,
                "x": self.x, "y": self.y, "w": self.w, "h": self.h,
                "visible": self.visible, "locked": self.locked,
                "chroma": self.chroma.to_dict(), "opacity": self.opacity,
                "brightness": self.brightness, "contrast": self.contrast,
                "saturation": self.saturation}

    @staticmethod
    def from_dict(d):
        s = Source(d["name"], d["kind"], d.get("param"))
        for k in ("x", "y", "w", "h", "visible", "locked",
                  "opacity", "brightness", "contrast", "saturation"):
            setattr(s, k, d.get(k, getattr(s, k)))
        s.chroma = Chroma.from_dict(d.get("chroma"))
        return s


class Scene:
    def __init__(self, name):
        self.name = name
        self.sources = []           # índice 0 = camada do topo

    def to_dict(self):
        return {"name": self.name, "sources": [s.to_dict() for s in self.sources]}

    @staticmethod
    def from_dict(d):
        sc = Scene(d["name"])
        sc.sources = [Source.from_dict(s) for s in d.get("sources", [])]
        return sc


class Model:
    def __init__(self):
        sc = Scene("Cena")
        sc.sources.append(Source("Captura de monitor", "monitor", {"index": 1}))
        self.scenes = [sc]

    def to_dict(self):
        return {"scenes": [s.to_dict() for s in self.scenes]}

    @staticmethod
    def from_dict(d):
        m = Model()
        scenes = [Scene.from_dict(s) for s in d.get("scenes", [])]
        if scenes:
            m.scenes = scenes
        return m

    def save(self, path=SCENES_FILE):
        try:
            Path(path).parent.mkdir(parents=True, exist_ok=True)
            Path(path).write_text(json.dumps(self.to_dict(), indent=2), encoding="utf-8")
            return True
        except Exception:
            return False

    @staticmethod
    def load(path=SCENES_FILE):
        try:
            return Model.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))
        except Exception:
            return Model()
