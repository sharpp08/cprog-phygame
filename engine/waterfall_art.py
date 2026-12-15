"""Procedural animated waterfall: rock cliff, two-tier cascade, foam and mist.

All frames are generated once at load time (drawn at 2x and smoothed down),
so animating the waterfall costs a single cached blit per frame at runtime.
"""
from __future__ import annotations

import math
import random

import pygame

WIDTH, HEIGHT = 192, 200
# Pixels of the sprite that sit below the obstacle's ground point.
ANCHOR_DROP = 36
FRAME_COUNT = 16
FRAME_RATE = 14.0          # animation frames per second

_SS = 2                    # supersampling factor
_ROCK = (98, 94, 86)
_MOSS = (66, 92, 48)


def _shade(color, amount):
    target = 255 if amount >= 0 else 0
    k = abs(amount)
    return tuple(int(c + (target - c) * k) for c in color)


def _pts(points):
    return [(x * _SS, y * _SS) for x, y in points]


def _rect(cx, cy, rx, ry):
    return pygame.Rect(int((cx - rx) * _SS), int((cy - ry) * _SS),
                       max(1, int(rx * 2 * _SS)), max(1, int(ry * 2 * _SS)))


def _boulder(s, rng, cx, cy, rx, ry, base=_ROCK, moss=0.0):
    """An irregular faceted rock lit from the upper left."""
    count = 9
    pts = []
    for i in range(count):
        a = math.tau * i / count + rng.uniform(-0.18, 0.18)
        r = rng.uniform(0.82, 1.14)
        pts.append((cx + math.cos(a) * rx * r, cy + math.sin(a) * ry * r))
    pygame.draw.polygon(s, _shade(base, -0.45),
                        _pts([(x + 2, y + 3) for x, y in pts]))
    pygame.draw.polygon(s, base, _pts(pts))
    crown = [(cx + (x - cx) * 0.66 - rx * 0.12,
              cy + (y - cy) * 0.56 - ry * 0.24) for x, y in pts]
    pygame.draw.polygon(s, _shade(base, 0.13), _pts(crown))
    for _ in range(int(rx * ry / 9)):
        x = cx + rng.uniform(-rx, rx) * 0.7
        y = cy + rng.uniform(-ry, ry) * 0.7
        pygame.draw.circle(s, _shade(base, rng.uniform(-0.22, 0.2)),
                           (int(x * _SS), int(y * _SS)), rng.randint(1, 2))
    start = (cx + rng.uniform(-rx, rx) * 0.3, cy - ry * 0.4)
    mid = (start[0] + rng.uniform(-4, 4), cy + rng.uniform(-2, 3))
    end = (mid[0] + rng.uniform(-4, 4), cy + ry * 0.7)
    pygame.draw.lines(s, _shade(base, -0.38), False,
                      _pts([start, mid, end]), _SS)
    if moss > 0.0:
        for _ in range(int(moss * rx * 1.6)):
            x = cx + rng.uniform(-rx, rx) * 0.72
            y = cy - ry * 0.62 + rng.uniform(-3, 4) + abs(x - cx) * 0.18
            pygame.draw.ellipse(s, _shade(_MOSS, rng.uniform(-0.2, 0.22)),
                                _rect(x, y, rng.uniform(2, 4.5),
                                      rng.uniform(1.2, 2.6)))


def _cliff(rng):
    s = pygame.Surface((WIDTH * _SS, HEIGHT * _SS), pygame.SRCALPHA)
    pygame.draw.ellipse(s, (0, 0, 0, 70), _rect(96, 164, 92, 32))
    # Dark wet rock face behind the falling water.
    pygame.draw.polygon(s, (46, 48, 47), _pts([
        (50, 46), (72, 30), (120, 30), (144, 48), (156, 150), (38, 150)]))
    for _ in range(46):
        x, y = rng.uniform(50, 142), rng.uniform(40, 146)
        pygame.draw.line(s, (60, 62, 58), (x * _SS, y * _SS),
                         ((x + rng.uniform(6, 14)) * _SS, y * _SS), _SS)
    # Side buttresses, stacked from the back (top) to the front (bottom).
    for cx, cy, rx, ry, moss in (
            (68, 38, 22, 15, 1.0), (126, 38, 24, 16, 1.0),
            (47, 60, 21, 19, 0.7), (148, 62, 22, 20, 0.8),
            (38, 90, 23, 21, 0.5), (157, 94, 23, 22, 0.4),
            (52, 110, 19, 15, 0.9), (141, 113, 20, 15, 0.8),
            (31, 124, 24, 22, 0.6), (163, 127, 23, 22, 0.7),
            (44, 148, 24, 18, 0.3), (149, 150, 26, 18, 0.4)):
        tone = _shade(_ROCK, rng.uniform(-0.14, 0.08))
        _boulder(s, rng, cx, cy, rx, ry, tone, moss)
    # Middle ledge that breaks the fall into two tiers.
    _boulder(s, rng, 96, 103, 34, 10, _shade(_ROCK, -0.22))
    # Stream feeding the lip.
    pygame.draw.polygon(s, (54, 112, 122), _pts(
        [(84, 27), (108, 27), (115, 44), (77, 44)]))
    pygame.draw.line(s, (156, 204, 208), (84 * _SS, 33 * _SS),
                     (104 * _SS, 33 * _SS), _SS)
    # Grass and ferns along the crest.
    for x, y in ((58, 27), (73, 22), (119, 23), (134, 28), (148, 46),
                 (43, 45)):
        for _ in range(11):
            dx = rng.uniform(-9, 9)
            pygame.draw.line(
                s, _shade((78, 116, 54), rng.uniform(-0.25, 0.25)),
                (x * _SS, (y + 4) * _SS),
                ((x + dx) * _SS, (y - rng.uniform(2, 10)) * _SS), _SS)
    # Plunge pool.
    pygame.draw.ellipse(s, (36, 76, 86), _rect(96, 165, 66, 26))
    pygame.draw.ellipse(s, (50, 110, 120), _rect(96, 165, 61, 23))
    pygame.draw.ellipse(s, (70, 136, 144), _rect(96, 161, 44, 14))
    return s


def _strands(rng, count, x_top, w_top, x_bottom, w_bottom, y_top, y_bottom):
    """Fixed per-strand parameters so every frame shows the same streams."""
    out = []
    for i in range(count):
        u = (i + rng.uniform(0.15, 0.85)) / count
        out.append((x_top + w_top * u, x_bottom + w_bottom * u,
                    y_top + rng.uniform(-1, 3), y_bottom + rng.uniform(-4, 3),
                    rng.random(), rng.uniform(1.0, 2.6),
                    rng.choice((1, 2))))
    return out


def _fall(layer, strands, t):
    """Draw one tier of falling water at loop position ``t`` in [0, 1)."""
    for xa, xb, ya, yb, phase, width, speed in strands:
        span = yb - ya

        def point(v):
            # Water leaves the lip slowly and arcs outward as it drops.
            bow = math.sin(v * math.pi) * (xb - xa) * 0.12
            wobble = math.sin(v * 9.0 + phase * 6.3) * 0.7
            return ((xa + (xb - xa) * v + bow + wobble) * _SS,
                    (ya + span * v ** 1.15) * _SS)

        steps = 10
        for k in range(steps):
            pygame.draw.line(layer, (118, 178, 192, 150),
                             point(k / steps), point((k + 1) / steps),
                             max(1, int(width * 2.2 * _SS)))
        # Bright dashes slide down each strand; whole-number speeds keep the
        # loop seamless.
        dashes = 3
        for d in range(dashes):
            v = (t * speed + phase + d / dashes) % 1.0
            end = min(1.0, v + 0.17)
            mid = (v + end) / 2.0
            alpha = int(120 + 120 * v)
            pygame.draw.line(layer, (232, 248, 250, alpha),
                             point(v), point(mid), max(1, int(width * _SS)))
            pygame.draw.line(layer, (232, 248, 250, alpha // 2),
                             point(mid), point(end),
                             max(1, int(width * 0.7 * _SS)))


def _blob(layer, color, cx, cy, rx, ry):
    """Alpha-composited ellipse (pygame.draw alone would overwrite alpha)."""
    rect = _rect(cx, cy, rx, ry)
    piece = pygame.Surface(rect.size, pygame.SRCALPHA)
    pygame.draw.ellipse(piece, color, piece.get_rect())
    layer.blit(piece, rect.topleft)


def build_waterfall_frames() -> list:
    """Return the looping list of waterfall surfaces."""
    rng = random.Random(7)       # private: leaves global random untouched
    cliff = _cliff(rng)
    upper = _strands(rng, 13, 82, 28, 74, 44, 42, 101)
    lower = _strands(rng, 21, 70, 52, 56, 80, 103, 160)
    foam = [(rng.uniform(56, 136), rng.uniform(154, 167), rng.uniform(3, 8),
             rng.random()) for _ in range(34)]
    splash = [(rng.uniform(60, 132), rng.uniform(-9, 9), rng.uniform(8, 20),
               rng.random()) for _ in range(30)]
    mist = [(rng.uniform(50, 142), rng.uniform(12, 24), rng.uniform(16, 36),
             rng.random()) for _ in range(12)]
    front = [(52, 173, 13, 8, 0.6), (141, 174, 15, 9, 0.5),
             (70, 184, 9, 5, 0.3), (124, 185, 8, 5, 0.4)]
    front_art = pygame.Surface(cliff.get_size(), pygame.SRCALPHA)
    for cx, cy, rx, ry, moss in front:
        _boulder(front_art, rng, cx, cy, rx, ry, _shade(_ROCK, -0.1), moss)

    frames = []
    for index in range(FRAME_COUNT):
        t = index / FRAME_COUNT
        frame = cliff.copy()

        water = pygame.Surface(frame.get_size(), pygame.SRCALPHA)
        _fall(water, upper, t)
        frame.blit(water, (0, 0))

        for i in range(9):          # splash on the middle ledge
            wave = math.sin(math.tau * (t * 2 + i * 0.37))
            _blob(frame, (222, 242, 246, 150), 76 + i * 5,
                  102 + wave * 1.5, 5 + wave, 3)

        water = pygame.Surface(frame.get_size(), pygame.SRCALPHA)
        _fall(water, lower, t)
        frame.blit(water, (0, 0))

        for k in range(3):          # ripples spreading across the pool
            v = (t + k / 3.0) % 1.0
            ring = pygame.Surface(frame.get_size(), pygame.SRCALPHA)
            pygame.draw.ellipse(ring, (206, 236, 240, int(150 * (1 - v))),
                                _rect(96, 164, 34 + 26 * v, 9 + 12 * v), _SS)
            frame.blit(ring, (0, 0))

        for x, y, r, phase in foam:
            wave = math.sin(math.tau * (t * 2 + phase))
            _blob(frame, (226, 244, 247, int(150 + 60 * wave)),
                  x + wave * 1.6, y - wave * 1.2, r, r * 0.52)

        for x, drift, lift, phase in splash:
            v = (t + phase) % 1.0
            _blob(frame, (240, 252, 255, int(230 * (1 - v))),
                  x + drift * v, 157 - 4 * lift * v * (1 - v) + 6 * v,
                  1.3, 1.3)

        frame.blit(front_art, (0, 0))

        for x, r, rise, phase in mist:
            v = (t + phase) % 1.0
            alpha = int(58 * math.sin(math.pi * v))
            cx = x + math.sin(math.tau * (v + phase)) * 4
            cy = 160 - rise * v
            _blob(frame, (214, 232, 234, alpha // 2), cx, cy, r, r * 0.62)
            _blob(frame, (224, 240, 242, alpha), cx, cy, r * 0.55, r * 0.34)

        frames.append(pygame.transform.smoothscale(frame, (WIDTH, HEIGHT)))
    return frames
