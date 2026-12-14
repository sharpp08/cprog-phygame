"""Trailer typography: interstitial cards, title and tagline.

Layers are rendered once at 1920x1080 as RGBA images and composited per
frame, so animated fades cost almost nothing.  Fonts are real system serifs
(Cinzel Black for the title, Sorts Mill Goudy for everything else).

The look is letterpress, not digital: a tight drop shadow, an optional
low dark-red underglow and a very soft black scrim.  Nothing is ever drawn
as a solid rectangle behind the text.
"""
from __future__ import annotations

import os
from typing import Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from cinematic.look import OUT_H, OUT_W

_FONT_DIR = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
_CINZEL = os.path.join(_FONT_DIR, "Cinzel-Black.ttf")
_GOLDY = os.path.join(_FONT_DIR, "SortsMillGoudy-Regular.ttf")
_GEORGIA = os.path.join(_FONT_DIR, "georgia.ttf")


def _font(path: str, size: int) -> ImageFont.FreeTypeFont:
    for candidate in (path, _GOLDY, _GEORGIA):
        try:
            return ImageFont.truetype(candidate, size)
        except OSError:
            continue
    return ImageFont.load_default()


def _tracked_mask(text: str, font: ImageFont.FreeTypeFont,
                  tracking: float) -> Image.Image:
    widths = [font.getlength(ch) for ch in text]
    total = sum(widths) + tracking * max(0, len(text) - 1)
    pad = int(font.size * 0.9) + 8
    mask = Image.new("L", (int(total) + pad * 2, int(font.size * 2.1) + pad),
                     0)
    d = ImageDraw.Draw(mask)
    x = float(pad)
    for ch, w in zip(text, widths):
        d.text((x, pad * 0.55), ch, font=font, fill=255)
        x += w + tracking
    box = mask.getbbox()
    return mask.crop(box) if box else mask


def _fit_font(text: str, path: str, start: int, tracking: float,
              max_w: int) -> Tuple[ImageFont.FreeTypeFont, float]:
    size = start
    while size > 18:
        font = _font(path, size)
        widths = sum(font.getlength(ch) for ch in text)
        if widths + tracking * max(0, len(text) - 1) <= max_w:
            return font, tracking
        size -= 2
        tracking *= 0.985
    return _font(path, 18), tracking


def _alpha(array: np.ndarray, amount: float) -> Image.Image:
    a = np.clip(np.asarray(array, np.float32) * amount, 0.0, 255.0)
    return Image.fromarray(a.astype(np.uint8))


def _scrim(y: int, w: int, h: int, alpha: int) -> Image.Image:
    """Wide, very soft elliptical darkening behind a line of type."""
    s = Image.new("L", (OUT_W, OUT_H), 0)
    d = ImageDraw.Draw(s)
    x0 = (OUT_W - w) // 2
    d.ellipse([x0, y - h // 2, x0 + w, y + h // 2], fill=int(alpha))
    s = s.filter(ImageFilter.GaussianBlur(h * 0.42))
    layer = Image.new("RGBA", (OUT_W, OUT_H), (0, 0, 0, 0))
    layer.putalpha(s)
    return layer


def _stack(mask: Image.Image, top_rgb: tuple, bottom_rgb: tuple,
           y: int, shadow: tuple | None = None,
           glow: tuple | None = None) -> Image.Image:
    """Composite glow, shadow and a gradient-filled glyph mask.

    shadow / glow are ``(rgb, alpha, blur, dx, dy)`` tuples.  Every element is
    a separate RGBA layer, which keeps a thin halo instead of a filled plate.
    """
    w, h = mask.size
    x = (OUT_W - w) // 2
    y0 = int(y - h / 2)
    out = Image.new("RGBA", (OUT_W, OUT_H), (0, 0, 0, 0))

    if glow is not None:
        rgb, alpha, blur, dx, dy = glow
        g = mask.filter(ImageFilter.GaussianBlur(blur))
        # Keep the halo low and falloff-shaped rather than clipping a solid.
        ga = _alpha(np.asarray(g, np.float32) / 255.0, alpha)
        gl = Image.new("RGBA", (w, h), tuple(rgb) + (0,))
        gl.putalpha(ga)
        out.alpha_composite(gl, (x + dx, y0 + dy))

    if shadow is not None:
        rgb, alpha, blur, dx, dy = shadow
        g = mask.filter(ImageFilter.GaussianBlur(blur))
        ga = _alpha(np.asarray(g, np.float32) / 255.0, alpha)
        sh = Image.new("RGBA", (w, h), tuple(rgb) + (0,))
        sh.putalpha(ga)
        out.alpha_composite(sh, (x + dx, y0 + dy))

    yy = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None, None]
    top = np.asarray(top_rgb, np.float32)[None, None, :]
    bot = np.asarray(bottom_rgb, np.float32)[None, None, :]
    rgb = np.broadcast_to(top * (1.0 - yy) + bot * yy, (h, w, 3))
    text = Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8), "RGB")
    text = text.convert("RGBA")
    text.putalpha(mask)
    out.alpha_composite(text, (x, y0))
    return out


def card(text: str, size: int = 40, tracking: float = 16.0,
         colour: tuple = (208, 202, 188), y: int = 512) -> np.ndarray:
    """A single spaced serif line, centred inside the 2.39:1 frame."""
    font, track = _fit_font(text, _GOLDY, size, tracking, 1420)
    mask = _tracked_mask(text, font, track)
    layer = _scrim(y, min(1500, int(mask.width * 1.9)), 230, 78)
    line = _stack(
        mask,
        tuple(int(c * 0.96) for c in colour),
        tuple(int(c * 0.80) for c in colour),
        y,
        shadow=((0, 0, 0), 190, 7.0, 2, 4),
        glow=((70, 86, 88), 46, 15.0, 0, 0),
    )
    layer.alpha_composite(line)
    return np.asarray(layer, np.uint8)


def title_layers() -> Tuple[np.ndarray, np.ndarray]:
    """Return (main title layer, tagline layer), both 1080p RGBA."""
    text = "WHEN THE WOODS BLEED"
    font, track = _fit_font(text, _CINZEL, 104, 14.0, 1350)
    mask = _tracked_mask(text, font, track)
    main = _scrim(474, 1660, 330, 64)
    main.alpha_composite(_stack(
        mask,
        (238, 232, 218), (198, 190, 172), 470,
        shadow=((0, 0, 0), 205, 9.0, 3, 6),
        glow=((78, 10, 8), 112, 26.0, 0, 8),
    ))

    # Two hairline rules flank the tagline, like a print poster.
    tag = "THE FOREST REMEMBERS."
    tfont, ttrack = _fit_font(tag, _GOLDY, 44, 16.0, 1040)
    tmask = _tracked_mask(tag, tfont, ttrack)
    tagline = _stack(
        tmask, (196, 189, 172), (150, 143, 127), 690,
        shadow=((0, 0, 0), 170, 5.0, 2, 3),
        glow=((60, 76, 78), 30, 11.0, 0, 0),
    )
    _rules(tagline, tmask.width, 690)
    return np.asarray(main, np.uint8), np.asarray(tagline, np.uint8)


def _rules(layer: Image.Image, text_w: int, y: int,
           width: int = 160, gap: int = 44) -> None:
    """Thin letterpress rules either side of the tagline."""
    d = ImageDraw.Draw(layer)
    cy = y - 3
    left_end = (OUT_W - text_w) // 2 - gap
    right_start = (OUT_W + text_w) // 2 + gap
    d.line([left_end - width, cy, left_end, cy], fill=(150, 143, 130, 92),
           width=1)
    d.line([right_start, cy, right_start + width, cy],
           fill=(150, 143, 130, 92), width=1)


def end_card() -> np.ndarray:
    """Small end mark used while the title holds."""
    font, track = _fit_font("SURVIVE THE NIGHT", _GOLDY, 26, 10.0, 900)
    mask = _tracked_mask("SURVIVE THE NIGHT", font, track)
    layer = _stack(
        mask, (156, 150, 136), (112, 107, 97), 792,
        shadow=((0, 0, 0), 150, 4.0, 1, 2),
        glow=((80, 98, 100), 24, 8.0, 0, 0),
    )
    return np.asarray(layer, np.uint8)
