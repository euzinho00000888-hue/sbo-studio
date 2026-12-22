"""Gera assets/icon.ico e assets/icon.png (mesmo desenho do ícone da janela). Requer Pillow."""
from pathlib import Path

from PIL import Image, ImageDraw

S = 1024
img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(img)
d.rounded_rectangle((0, 0, S - 1, S - 1), radius=int(S * 0.22), fill=(30, 34, 40, 255))
r = S * 0.29
d.ellipse((S / 2 - r, S / 2 - r, S / 2 + r, S / 2 + r), outline=(74, 163, 255, 255), width=int(S * 0.1))
q = S * 0.13
d.ellipse((S / 2 - q, S / 2 - q, S / 2 + q, S / 2 + q), fill=(255, 59, 59, 255))
out = Path(__file__).resolve().parent.parent / "assets"
out.mkdir(exist_ok=True)
img.resize((256, 256), Image.LANCZOS).save(out / "icon.png")
img.save(out / "icon.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
