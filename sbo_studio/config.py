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
        self.kind = kind            # monitor | window | camera
        self.param = param or {}
        self.x = self.y = 0.0
        self.w = self.h = 0.0       # 0 = ainda não ajustado (auto-fit no 1º frame)
        self.visible = True
        self.locked = False
        self.chroma = Chroma()
        self.last_raw = None        # último frame bruto (conta-gotas)
        self.fill = "fit"           # "fit" | "fill" | "stretch"

    def key(self):
        return (self.kind, json.dumps(self.param, sort_keys=True))

    def to_dict(self):
        return {"name": self.name, "kind": self.kind, "param": self.param,
                "x": self.x, "y": self.y, "w": self.w, "h": self.h,
                "visible": self.visible, "locked": self.locked,
                "fill": self.fill, "chroma": self.chroma.to_dict()}

    @staticmethod
    def from_dict(d):
        s = Source(d["name"], d["kind"], d.get("param"))
        for k in ("x", "y", "w", "h", "visible", "locked"):
            setattr(s, k, d.get(k, getattr(s, k)))
        s.fill = d.get("fill", "fit")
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
