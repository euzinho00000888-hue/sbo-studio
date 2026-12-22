"""Processamento de imagem por fonte: corte, espelhamento, cor, opacidade e corte de bordas pretas.

Só depende de NumPy e OpenCV (nada de Qt), então dá para testar isoladamente.
"""
import cv2
import numpy as np


def crop_box(shape, crop):
    """(x0, y0, x1, y1) do corte [esq, topo, dir, baixo], sempre com ao menos 2x2 px."""
    h, w = shape[:2]
    l, t, r, b = (max(0, int(v)) for v in crop)
    x1 = min(w, max(l + 2, w - r))
    x0 = max(0, min(l, x1 - 2))
    y1 = min(h, max(t + 2, h - b))
    y0 = max(0, min(t, y1 - 2))
    return x0, y0, x1, y1


def cropped_size(shape, crop):
    x0, y0, x1, y1 = crop_box(shape, crop)
    return x1 - x0, y1 - y0


def apply_geometry(frame, fx):
    """Corte e espelhamento (feito no frame original, antes de redimensionar)."""
    if any(fx.crop):
        x0, y0, x1, y1 = crop_box(frame.shape, fx.crop)
        frame = np.ascontiguousarray(frame[y0:y1, x0:x1])
    if fx.flip_h and fx.flip_v:
        frame = cv2.flip(frame, -1)
    elif fx.flip_h:
        frame = cv2.flip(frame, 1)
    elif fx.flip_v:
        frame = cv2.flip(frame, 0)
    return frame


def trim_black(frame, thr=12):
    """Remove bordas pretas (todas as linhas/colunas das pontas abaixo de `thr`)."""
    if frame is None or frame.ndim < 3:
        return frame
    small = frame[::4, ::4, :3]
    mask = small.max(axis=2) > thr
    rows = np.flatnonzero(mask.any(axis=1))
    cols = np.flatnonzero(mask.any(axis=0))
    if rows.size == 0 or cols.size == 0:
        return frame
    h, w = frame.shape[:2]
    y0, y1 = int(rows[0]) * 4, min(h, (int(rows[-1]) + 1) * 4)
    x0, x1 = int(cols[0]) * 4, min(w, (int(cols[-1]) + 1) * 4)
    if y1 - y0 < 2 or x1 - x0 < 2 or (y0 == 0 and x0 == 0 and y1 == h and x1 == w):
        return frame
    return np.ascontiguousarray(frame[y0:y1, x0:x1])


def apply_color(img, fx):
    """Brilho, contraste e saturação (BGR ou BGRA). Devolve a mesma imagem se nada mudou."""
    if fx.brightness == 0 and fx.contrast == 0 and fx.saturation == 100:
        return img
    alpha = img[..., 3] if img.shape[2] == 4 else None
    bgr = np.ascontiguousarray(img[..., :3])
    if fx.saturation != 100:
        k = max(0, fx.saturation) / 100.0
        gray = cv2.cvtColor(cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY), cv2.COLOR_GRAY2BGR)
        bgr = cv2.addWeighted(gray, 1.0 - k, bgr, k, 0)
    if fx.brightness != 0 or fx.contrast != 0:
        c = 1.0 + fx.contrast / 100.0
        lut = np.clip((np.arange(256) - 128.0) * c + 128.0 + fx.brightness * 2.55, 0, 255).astype(np.uint8)
        bgr = cv2.LUT(bgr, lut)
    if alpha is not None:
        return np.dstack((bgr, alpha))
    return bgr


def apply_opacity(img, opacity):
    """Opacidade 0-100 → canal alfa."""
    if opacity >= 100:
        return img
    k = max(0, opacity) / 100.0
    if img.shape[2] == 3:
        a = np.full(img.shape[:2], int(round(255 * k)), np.uint8)
        return np.dstack((img, a))
    out = img.copy()
    out[..., 3] = (img[..., 3].astype(np.float32) * k).astype(np.uint8)
    return out
