"""Film-style post processing for captured game frames.

Everything is deterministic and vectorised.  Static masks (vignette, depth of
field, fog sheets, letterbox geometry) are precomputed once, so a 1080p frame
costs a handful of float32 operations plus two small PIL blurs.

The look keeps the game's authored palette intact: teal shadows, warm firelight,
soft highlight bloom, low ground mist, a gentle edge blur, fine grain and a
2.39:1 letterbox.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from PIL import Image, ImageFilter

OUT_W = 1920
OUT_H = 1080
ASPECT = 2.39
VISIBLE_H = 804
BAR = (OUT_H - VISIBLE_H) // 2  # 138 px top and bottom


@dataclass
class Look:
    """Per-shot grade parameters."""

    exposure: float = 1.35
    lift: tuple = (0.005, 0.007, 0.010)
    contrast: float = 0.20
    saturation: float = 0.94
    shadow: tuple = (-0.006, 0.010, 0.026)
    high: tuple = (0.020, 0.008, -0.008)
    bloom: float = 0.45
    bloom_thresh: float = 0.50
    fog: float = 0.14
    fog_color: tuple = (0.40, 0.48, 0.49)
    fog_height: float = 0.52      # 0 top .. 1 bottom band start
    dof: float = 0.24
    vignette: float = 0.34
    grain: float = 0.015
    ca: float = 1.5               # pixels of channel separation at output
    sharpen: float = 0.0


def _fbm(h: int, w: int, octaves: int = 5, seed: int = 0,
         persistence: float = 0.55) -> np.ndarray:
    rng = np.random.default_rng(seed)
    acc = np.zeros((h, w), np.float32)
    amp = 1.0
    total = 0.0
    for o in range(octaves):
        gh = max(2, int(h / (2 ** (octaves - 1 - o))))
        gw = max(2, int(w / (2 ** (octaves - 1 - o))))
        grid = (rng.random((gh, gw)) * 255).astype(np.uint8)
        up = np.asarray(Image.fromarray(grid).resize((w, h), Image.BICUBIC),
                        np.float32) / 255.0
        acc += up * amp
        total += amp
        amp *= persistence
    return acc / max(1e-6, total)


class Post:
    """Stateful post processor (precomputes masks and fog sheets)."""

    def __init__(self, src_w: int = 1280, src_h: int = 720) -> None:
        self.w = src_w
        self.h = src_h
        self._build_masks()

    # ------------------------------------------------------------------
    def _build_masks(self) -> None:
        h, w = self.h, self.w
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        nx = (xx / w - 0.5) * 2.0
        ny = (yy / h - 0.5) * 2.0
        # Vignette: gentle on the sides, heavier toward the crop corners.
        d = np.sqrt(nx * nx * 0.92 + ny * ny * 0.78) / math.sqrt(2.0)
        self.vignette = np.clip(1.0 - d ** 2.3 * 1.02, 0.0, 1.0)[..., None]
        # Radial depth-of-field mask (the subject holds focus in the middle).
        self.dof_mask = np.clip((d - 0.34) / 0.62, 0.0, 1.0) ** 1.5
        self.dof_mask = (self.dof_mask * 0.85)[..., None]
        # Ground mist band, heavier toward the bottom of frame.
        band = np.clip((yy / h - 0.40) / 0.62, 0.0, 1.0) ** 1.25
        self.band = band[..., None].astype(np.float32)
        # Two wide seamless-ish fog sheets so scrolling never shows the edge.
        self.fog_a = _fbm(h, w * 2, 5, 7).astype(np.float32)
        self.fog_b = _fbm(h, w * 2, 4, 21).astype(np.float32)
        # Small static dither to break banding in the deep shadows.
        rng = np.random.default_rng(4)
        self.dither = rng.normal(0.0, 0.55, (h, w, 1)).astype(np.float32)

        # Pre-generate 24 blurred grain frames so we avoid per-frame rng + blur
        self._grain_bank: list[np.ndarray] = []
        grng = np.random.default_rng(42)
        for _ in range(24):
            raw_g = grng.normal(0.0, 1.0, (h, w)).astype(np.float32)
            g_blur = self._pil_blur(raw_g * 0.5 + 0.5, 0.55) * 2.0 - 1.0
            self._grain_bank.append(g_blur[..., None].astype(np.float32))

    # ------------------------------------------------------------------
    @staticmethod
    def _pil_blur(a: np.ndarray, radius: float) -> np.ndarray:
        im = Image.fromarray((np.clip(a, 0.0, 1.0) * 255.0).astype(np.uint8))
        return np.asarray(im.filter(ImageFilter.GaussianBlur(radius)),
                          np.float32) / 255.0

    def _bloom(self, a: np.ndarray, thresh: float, strength: float) -> np.ndarray:
        h, w = self.h, self.w
        small = np.asarray(
            Image.fromarray((np.clip(a, 0.0, 1.0) * 255).astype(np.uint8))
            .resize((w // 4, h // 4), Image.BILINEAR), np.float32) / 255.0
        lum = small.max(axis=2, keepdims=True)
        bright = small * np.clip((lum - thresh) / max(1e-4, 1.0 - thresh),
                                 0.0, 1.0)
        bright = self._pil_blur(bright, 3.2)
        up = np.asarray(
            Image.fromarray((np.clip(bright, 0, 1) * 255).astype(np.uint8))
            .resize((w, h), Image.BICUBIC), np.float32) / 255.0
        return 1.0 - (1.0 - np.clip(a, 0, 1)) * (1.0 - up * strength)

    def _fog(self, a: np.ndarray, look: Look, t: float) -> np.ndarray:
        h, w = self.h, self.w
        off_a = int((t * 7.0) % w)
        off_b = int((t * 4.0 + 211) % w)
        tex_a = self.fog_a[:, off_a:off_a + w]
        tex_b = self.fog_b[:, off_b:off_b + w]
        sheet = np.clip((tex_a * 0.62 + tex_b * 0.38) * 1.18 - 0.10, 0, 1)
        sheet = sheet[..., None] * self.band * float(look.fog)
        color = np.asarray(look.fog_color, np.float32)
        return a * (1.0 - sheet) + color * sheet

    def _dof(self, a: np.ndarray, amount: float) -> np.ndarray:
        if amount <= 0.01:
            return a
        h, w = self.h, self.w
        small = np.asarray(
            Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8))
            .resize((w // 2, h // 2), Image.BILINEAR), np.float32) / 255.0
        small = self._pil_blur(small, 2.6)
        blurred = np.asarray(
            Image.fromarray((np.clip(small, 0, 1) * 255).astype(np.uint8))
            .resize((w, h), Image.BICUBIC), np.float32) / 255.0
        m = self.dof_mask * amount
        return a * (1.0 - m) + blurred * m

    # ------------------------------------------------------------------
    def apply(self, frame_rgb: np.ndarray, look: Look, t: float,
              fade: float = 1.0,
              overlay: np.ndarray | None = None) -> np.ndarray:
        """Grade one captured frame and return a finished 1920x1080 image."""
        a = frame_rgb.astype(np.float32) * (1.0 / 255.0)
        a *= float(look.exposure)
        a += np.asarray(look.lift, np.float32)
        a = np.clip(a, 0.0, 1.0)

        # Filmic S-curve (blend toward smoothstep) and channel balance.
        smooth = a * a * (3.0 - 2.0 * a)
        c = float(look.contrast)
        a = a * (1.0 - c) + smooth * c

        lum = (a[..., 0] * 0.2126 + a[..., 1] * 0.7152 + a[..., 2] * 0.0722)
        lum3 = lum[..., None]
        a = lum3 + (a - lum3) * float(look.saturation)

        shadow = np.clip(1.0 - lum * 2.6, 0.0, 1.0)[..., None]
        high = np.clip((lum - 0.52) * 2.4, 0.0, 1.0)[..., None]
        a += shadow * np.asarray(look.shadow, np.float32)
        a += high * np.asarray(look.high, np.float32)

        a = self._bloom(a, float(look.bloom_thresh), float(look.bloom))
        a = self._fog(a, look, t)
        a = self._dof(a, float(look.dof))
        a = a * self.vignette

        # Fine luminance-weighted grain, using the precomputed grain bank.
        g_idx = int(round(t * 24.0)) % len(self._grain_bank)
        g = self._grain_bank[g_idx]
        gw = (0.30 + 0.85 * (1.0 - np.clip(lum, 0, 1))) * float(look.grain)
        a += g * gw[..., None]
        a += self.dither * (1.0 / 255.0) * 0.35
        a = np.clip(a, 0.0, 1.0)

        # Upscale to the film master and letterbox to 2.39:1.
        im = Image.fromarray((a * 255.0 + 0.5).astype(np.uint8))
        im = im.resize((OUT_W, VISIBLE_H), Image.LANCZOS)
        out = np.zeros((OUT_H, OUT_W, 3), np.uint8)
        out[BAR:BAR + VISIBLE_H] = np.asarray(im, np.uint8)

        # Subtle lateral chromatic aberration on the visible image.
        shift = int(round(look.ca))
        if shift > 0:
            vis = out[BAR:BAR + VISIBLE_H]
            vis[..., 0] = np.roll(vis[..., 0], shift, axis=1)
            vis[..., 2] = np.roll(vis[..., 2], -shift, axis=1)

        if fade < 0.999:
            f = max(0.0, min(1.0, fade))
            out[BAR:BAR + VISIBLE_H] = (
                out[BAR:BAR + VISIBLE_H].astype(np.float32) * f).astype(np.uint8)

        if overlay is not None:
            self.composite_overlay(out, overlay)
        return out

    @staticmethod
    def composite_overlay(out: np.ndarray, overlay: np.ndarray,
                          alpha: float = 1.0) -> None:
        """Alpha-composite a 1080p RGBA overlay onto ``out`` in place."""
        if alpha <= 0.001:
            return
        rgb = overlay[..., :3].astype(np.float32)
        a = overlay[..., 3:4].astype(np.float32) * (1.0 / 255.0) * alpha
        dst = out.astype(np.float32)
        out[...] = np.clip(dst * (1.0 - a) + rgb * a, 0, 255).astype(np.uint8)


def save_reference(frame: np.ndarray, path: str) -> None:
    Image.fromarray(frame).save(path)
