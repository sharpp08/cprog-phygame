"""Obstacle / vegetation renderer (trees, rocks, shrines, waterfalls, ruins)."""
from __future__ import annotations

import math

import pygame

import config
from engine import waterfall_art
from render.renderers import scale_sprite, shadow_blit


class ObstacleRenderer:
    """Draws world obstacles with tree-sway, contact shadows and Z offsets."""

    def __init__(self, renderer) -> None:
        self.r = renderer

    def draw_obstacle(self, o) -> None:
        r = self.r
        if o.kind in ("fallen_log", "roots"):
            cam = r.cam
            cx, cy = cam.iso_to_screen(o.x, o.y, o.z)
            if not (-80 <= cx <= r.W + 80 and -80 <= cy <= r.H + 80):
                return
            scale = cam.zoom * o.scale
            if o.kind == "fallen_log":
                length = int(30 * scale)
                width = max(2, int(7 * scale))
                angle = ((o.variant * 37 + int(o.x * 13 + o.y * 7)) % 55) - 27
                radians = math.radians(angle)
                dx = math.cos(radians) * length * 0.5
                dy = math.sin(radians) * length * 0.5
                pygame.draw.line(r.screen, (54, 43, 31),
                                 (int(cx - dx), int(cy - dy)),
                                 (int(cx + dx), int(cy + dy)), width + 2)
                pygame.draw.line(r.screen, (103, 76, 48),
                                 (int(cx - dx * 0.82), int(cy - dy * 0.82)),
                                 (int(cx + dx * 0.82), int(cy + dy * 0.82)), width)
                pygame.draw.circle(r.screen, (126, 94, 60),
                                   (int(cx + dx), int(cy + dy)), max(2, width // 2))
            else:
                for arm in range(3):
                    angle = (o.variant * 41 + arm * 57) * math.pi / 180.0
                    ex = cx + math.cos(angle) * (8 + arm * 3) * scale
                    ey = cy + math.sin(angle) * (4 + arm) * scale
                    pygame.draw.line(r.screen, (76, 67, 48),
                                     (int(cx), int(cy)), (int(ex), int(ey)),
                                     max(1, int(2 * scale)))
            return
        if o.kind == "waterfall":
            frames = r.assets.waterfall_frames
            base = frames[int(r.time * waterfall_art.FRAME_RATE) % len(frames)]
        else:
            base = r.assets.sprite(o.kind, o.variant)
        spr = scale_sprite(base, r._scaled_cache, r.cam.zoom * o.scale)
        if o.kind == "tree" and r.quality >= 1:
            sway = int(round(math.sin(r.time * 1.15 +
                                      o.x * 0.63 + o.y * 0.41) * 1.25))
            if sway:
                moved = r._tree_sway_cache.get((id(spr), sway))
                if moved is None:
                    moved = pygame.transform.rotate(spr, sway * 1.15)
                    r._tree_sway_cache[(id(spr), sway)] = moved
                spr = moved
        cam = r.cam
        cx, cy = cam.iso_to_screen(o.x, o.y, 0.0)
        below = 320 if o.kind == "waterfall" else 80
        if cx < -180 or cx > r.W + 180 or cy < -180 or cy > r.H + below:
            return
        if o.kind in ("tree", "shrine", "ruin", "rock",
                      "cabin", "tent", "bunker", "relay"):
            width = 30 if o.kind in ("rock", "tent") else (
                64 if o.kind == "cabin" else 48)
            shadow_blit(r, o.x, o.y, width, 70, o.z)
        oy = -o.z * config.SCALE_Z * cam.zoom
        drop = waterfall_art.ANCHOR_DROP if o.kind == "waterfall" else 8
        r.screen.blit(spr, (cx - spr.get_width() / 2,
                             cy - spr.get_height() + oy + drop * cam.zoom))
