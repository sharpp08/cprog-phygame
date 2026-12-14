"""Flashlight-holding arm layer for the player.

The authored idle, run and crouch sheets already draw the far arm with a
glove.  While the flashlight is on, that arm is removed from an in-memory
*copy* of the frame and a dedicated arm, fist and torch layer is drawn behind
it.  Both layers share the player's 44x66 canvas, so scaling, mirroring and
ground anchoring keep them attached.  Source sheets and frames are untouched.
"""
from __future__ import annotations

import math

import pygame

import config

SUPPORTED_STATES = frozenset(
    ("idle", "walk", "run", "hit", "crouch_down", "crouch_idle", "crouch_up"))

# Screen-space pitch of the arm in degrees (negative points up).
PITCHES = (-40, -20, 0, 20, 40)

# (first x, first y) of the baked far arm in each authored crouch frame.
_CROUCH_CUTS = {
    "crouch_idle": ((25, 52), (25, 52), (25, 52), (25, 52)),
    "crouch_up": ((25, 50), (26, 50), (29, 49), (27, 49)),
    "crouch_down": ((27, 49), (26, 51), (25, 52), (26, 56)),
}

_OUTLINE = (28, 24, 28)
_SLEEVE = (76, 89, 128)
_SKIN = (205, 172, 152)
_SKIN_SHADE = (160, 122, 106)
_FOREARM = (170, 136, 120)    # far arm sits in shade, like the source art
_TORCH = (78, 82, 92)
_TORCH_LIGHT = (140, 146, 158)
_LENS = (255, 236, 160)


def aim_pitch(aim) -> int:
    """Quantised arm pitch for a world-space aim vector (matches the beam)."""
    ax, ay = aim
    dx = (ax - ay) * config.SCALE_X
    dy = (ax + ay) * config.SCALE_Y
    if abs(dx) + abs(dy) < 1e-6:
        return 0
    angle = math.degrees(math.atan2(dy, abs(dx)))
    return min(PITCHES, key=lambda pitch: abs(pitch - angle))


def aim_facing(aim, fallback: float) -> float:
    """Screen-space left/right of the aim; ``fallback`` when near vertical."""
    dx = (aim[0] - aim[1]) * config.SCALE_X
    if abs(dx) < 1.0:
        return fallback
    return -1.0 if dx < 0 else 1.0


def _is_shirt(colour) -> bool:
    r, g, b, a = colour
    return a >= 200 and b - r > 22 and b - g > 10


def _shirt_rows(frame: pygame.Surface) -> dict:
    """Map each row containing shirt pixels to its right-most shirt column."""
    rows = {}
    width, height = frame.get_size()
    for y in range(height):
        for x in range(width - 1, -1, -1):
            if _is_shirt(frame.get_at((x, y))):
                rows[y] = x
                break
    return rows


def shoulder_anchor(frame: pygame.Surface, state: str) -> tuple:
    """Shoulder joint read from the torso, so it follows breathing and gait."""
    rows = _shirt_rows(frame)
    if not rows:
        bounds = frame.get_bounding_rect(min_alpha=8)
        return bounds.centerx, bounds.top + bounds.height * 2 // 5
    top = min(rows)
    right = max(x for y, x in rows.items() if y <= top + 8)
    x = right - (1 if state.startswith("crouch") else 2)
    # The torch reaches 18px past the shoulder and must stay on the canvas.
    return min(x, frame.get_width() - 19), top + 5


def strip_far_arm(frame: pygame.Surface, state: str,
                  index: int) -> pygame.Surface:
    """Copy of ``frame`` without the arm that the sheet already draws."""
    body = frame.copy()
    width, height = body.get_size()
    cuts = _CROUCH_CUTS.get(state)
    if cuts:
        x0, y0 = cuts[index % len(cuts)]
        body.fill((0, 0, 0, 0), (x0, y0, width - x0, height - y0))
        # Clear the shaded forearm stub between the torso and that cut.
        for y in range(y0 - 1, min(height, y0 + 6)):
            for x in range(x0 - 4, x0):
                r, _, b, a = body.get_at((x, y))
                if a and r - b > 12 and r < 190:
                    body.set_at((x, y), (0, 0, 0, 0))
        return body
    rows = _shirt_rows(frame)
    if not rows:
        return body
    top = min(rows)
    edge = None
    for y in range(top + 3, min(height, top + 16)):
        edge = rows.get(y, edge)
        if edge is not None and edge + 2 < width:
            body.fill((0, 0, 0, 0), (edge + 2, y, width - edge - 2, 1))
    return body


def build_arm(size: tuple, shoulder: tuple, pitch: int) -> pygame.Surface:
    """Right-facing sleeve, forearm, torch and gripping fist."""
    layer = pygame.Surface(size, pygame.SRCALPHA)
    cos, sin = math.cos(math.radians(pitch)), math.sin(math.radians(pitch))
    sx, sy = shoulder

    def along(origin, distance, drop=0.0):
        return (round(origin[0] + cos * distance),
                round(origin[1] + sin * distance + drop))

    elbow = along((sx, sy), 5, 2)
    hand = along((sx, sy), 10, 1)

    for start, end, colour in (((sx, sy), elbow, _SLEEVE),
                               (elbow, hand, _FOREARM)):
        pygame.draw.line(layer, _OUTLINE, start, end, 4)
        pygame.draw.line(layer, colour, start, end, 2)

    # The handle passes through the fist: butt behind it, head in front.
    butt, head, lens = along(hand, -2), along(hand, 4), along(hand, 6)
    pygame.draw.line(layer, _OUTLINE, butt, head, 4)
    pygame.draw.line(layer, _TORCH, butt, head, 2)
    pygame.draw.line(layer, _OUTLINE, head, lens, 5)
    pygame.draw.line(layer, _TORCH_LIGHT, head, lens, 3)
    nx, ny = -sin, cos
    tip = along(hand, 7)
    pygame.draw.line(layer, _LENS,
                     (round(tip[0] - nx), round(tip[1] - ny)),
                     (round(tip[0] + nx), round(tip[1] + ny)), 1)

    # Fingers wrap over the handle, with creases and a thumb on top.
    hx, hy = hand
    pygame.draw.rect(layer, _OUTLINE, (hx - 2, hy - 2, 5, 6))
    pygame.draw.rect(layer, _SKIN, (hx - 1, hy - 1, 3, 4))
    pygame.draw.line(layer, _SKIN_SHADE, (hx, hy), (hx, hy + 2), 1)
    layer.set_at((hx + 1, hy - 2), _SKIN)
    return layer
