"""Pickup and objective-beacon renderer."""
from __future__ import annotations

import math

import pygame

import config
from render.renderers import scale_sprite, shadow_blit


class PickupRenderer:
    """Draws ground pickups (bobbing, glowing) and the objective beacon."""

    def __init__(self, renderer) -> None:
        self.r = renderer

    def draw_pickup(self, p) -> None:
        r = self.r
        # Pickup art lives in its own namespace so item ids cannot shadow
        # terrain sprites such as the pond's ``water`` diamond.
        spr = scale_sprite(r.assets.spr[f"pickup_{p.ptype}"],
                           r._scaled_cache, r.cam.zoom)
        cam = r.cam
        cx, cy = cam.iso_to_screen(p.x, p.y, getattr(p, "z", 0.0))
        bob = math.sin(p.bob * 3.0) * 3 * cam.zoom
        shadow_blit(r, p.x, p.y, 20, 60, getattr(p, "z", 0.0))
        r.screen.blit(spr, (cx - spr.get_width() / 2,
                            cy - spr.get_height() - 6 * cam.zoom + bob))
        pygame.draw.ellipse(r.screen, (255, 230, 150, 60),
                            (cx - 14 * cam.zoom, cy - 2 * cam.zoom,
                             28 * cam.zoom, 12 * cam.zoom))

    def draw_beacon(self, pos) -> None:
        r = self.r
        cam = r.cam
        cx, cy = cam.iso_to_screen(pos[0] + 0.5, pos[1] + 0.5, 0.0)
        spr = scale_sprite(r.assets.spr["beacon"], r._scaled_cache, cam.zoom)
        off = math.sin(r.time * 2.0) * 4 * cam.zoom
        r.screen.blit(spr, (cx - spr.get_width() / 2,
                             cy - 120 * cam.zoom + off))
        a = int(150 + 70 * math.sin(r.time * 3))
        r._beacon_glow.set_alpha(a)
        glow = scale_sprite(r._beacon_glow, r._scaled_cache, cam.zoom)
        r.screen.blit(glow, (cx - glow.get_width() / 2,
                             cy - 136 * cam.zoom + off))