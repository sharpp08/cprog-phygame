"""Flashlight arm layered over the player's body animations.

The sprite sheets are not modified.  While the flashlight is on, the small
front arm in a body frame is replaced by one holding a torch that follows the
aim.  Firing, reloading and death frames are never touched (they already pose
both hands); afterwards the arm raises again from the player's side.

Everything is measured from each frame's own head, so idle breathing, the walk
and run bob and the crouch transitions carry the arm with them.
"""
from __future__ import annotations

import math

import pygame

import config
from engine.resource_cache import LRUCache

# Body states that leave a hand free.
STATES = frozenset({"idle", "walk", "run", "crouch_down", "crouch_idle",
                    "crouch_up", "hit"})

RAISE_SPEED = 6.0          # 1 / seconds to raise or lower the arm
LIFT_STEPS = 8             # cached poses along the raise animation
ANGLE_STEP = 10            # degrees between cached aim poses
MAX_PITCH = 60             # the wrist never bends further up or down

_SS = 4                    # supersampling, to match the soft sprite edges
_OUTLINE = (24, 24, 30)
_SLEEVE = (72, 90, 132)
_SKIN = (208, 176, 158)
_GLOVE = (44, 42, 46)
_BODY = (150, 154, 166)
_LENS = (255, 236, 170)


class FlashlightHand:
    """Owns the arm's raise/lower animation and the composed-frame cache."""

    def __init__(self) -> None:
        self.lift = 0.0            # 0 = arm at rest, 1 = torch up
        self._time = None
        self._cache = LRUCache(max_entries=384)

    def update(self, time_now: float, on: bool, busy: bool) -> None:
        """Advance the raise animation.  ``busy`` (a two-handed action)
        drops the pose at once so it can never overlap the gun frames."""
        dt = 0.0 if self._time is None else max(0.0, min(0.1, time_now - self._time))
        self._time = time_now
        if busy:
            self.lift = 0.0
        else:
            step = dt * RAISE_SPEED
            self.lift = (min(1.0, self.lift + step) if on
                         else max(0.0, self.lift - step))

    @staticmethod
    def pitch_step(aim, facing: int) -> int:
        """Quantised screen-space aim angle for a right-facing frame."""
        ax, ay = aim
        dx = (ax - ay) * config.SCALE_X * (1 if facing >= 0 else -1)
        dy = (ax + ay) * config.SCALE_Y
        pitch = math.degrees(math.atan2(dy, abs(dx)))
        pitch = max(-MAX_PITCH, min(MAX_PITCH, pitch))
        return int(round(pitch / ANGLE_STEP))

    def frame(self, frames, state: str, index: int, aim, facing: int,
              zoom: float):
        """Return the zoomed, facing-correct frame with the torch arm, or
        ``None`` when the plain body animation should be drawn."""
        lift = int(round(self.lift * LIFT_STEPS))
        if lift <= 0 or state not in STATES:
            return None
        index %= len(frames)
        pitch = self.pitch_step(aim, facing)
        zq = round(float(zoom), 2)
        key = (state, index, lift, pitch, facing >= 0, zq)
        spr = self._cache.get(key)
        if spr is None:
            spr = self._compose(frames[index], lift / LIFT_STEPS,
                                pitch * ANGLE_STEP)
            if abs(zq - 1.0) >= 0.02:
                spr = pygame.transform.smoothscale(
                    spr, (int(spr.get_width() * zq), int(spr.get_height() * zq)))
            if facing < 0:
                spr = pygame.transform.flip(spr, True, False)
            self._cache[key] = spr
        return spr

    # ------------------------------------------------------------------
    @staticmethod
    def _compose(base: pygame.Surface, lift: float,
                 pitch: float) -> pygame.Surface:
        frame = base.copy()
        w, h = frame.get_size()
        box = frame.get_bounding_rect(min_alpha=128)
        head = [x for y in range(box.top, min(h, box.top + 8))
                for x in range(w) if frame.get_at((x, y)).a >= 128]
        head_x = sum(head) / len(head) if head else w / 2
        shoulder = (head_x - 1.0, box.top + 16.0)

        # Remove the baked front arm where it sticks out past the torso.
        edge = int(round(head_x)) + 5
        frame.fill((0, 0, 0, 0),
                   pygame.Rect(edge, int(shoulder[1]) + 2, w - edge, 16))

        ease = lift * lift * (3.0 - 2.0 * lift)

        def polar(origin, degrees, length):
            a = math.radians(degrees)
            return (origin[0] + math.cos(a) * length,
                    origin[1] + math.sin(a) * length)

        # At rest the arm hangs; raised, the forearm follows the aim.
        elbow = polar(shoulder, 80.0 - 30.0 * ease, 6.5)
        angle = 85.0 + (pitch - 85.0) * ease
        hand = polar(elbow, angle, 6.5)
        butt = polar(hand, angle, -2.0)
        tip = polar(hand, angle, 5.0)

        art = pygame.Surface((w * _SS, h * _SS), pygame.SRCALPHA)

        def bone(a, b, color, width):
            a = (a[0] * _SS, a[1] * _SS)
            b = (b[0] * _SS, b[1] * _SS)
            size = int(width * _SS)
            pygame.draw.line(art, color, a, b, size)
            for end in (a, b):
                pygame.draw.circle(art, color, end, size / 2)

        bone(shoulder, elbow, _OUTLINE, 5.0)
        bone(elbow, hand, _OUTLINE, 4.5)
        bone(shoulder, elbow, _SLEEVE, 3.4)
        bone(elbow, hand, _SKIN, 2.8)
        bone(butt, tip, _OUTLINE, 4.6)
        bone(butt, tip, _BODY, 2.8)
        pygame.draw.circle(art, _GLOVE, (hand[0] * _SS, hand[1] * _SS),
                           2.1 * _SS)
        lens = polar(tip, angle, 0.8)
        pygame.draw.circle(art, _LENS, (lens[0] * _SS, lens[1] * _SS),
                           1.7 * _SS)
        frame.blit(pygame.transform.smoothscale(art, (w, h)), (0, 0))
        return frame
