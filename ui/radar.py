"""Compact real-time overview radar for the expanded isometric forest.

The terrain layer is cached once per generated world; only player, landmark,
and nearby hostile markers are redrawn each frame.
"""
from __future__ import annotations

import math
import pygame

import config


class Radar:
    """Cached full-world radar with live player and nearby threat markers."""

    def __init__(self, screen_w: int, screen_h: int, size: int = 184) -> None:
        self.W, self.H = int(screen_w), int(screen_h)
        self.size = max(150, min(210, int(size)))
        self.margin = 18
        self._world_key = None
        self._terrain = None
        self._map_rect = None
        # Cached fonts + reusable overlay so the radar never allocates a
        # surface or rebuilds fonts every frame.
        self._font = pygame.font.Font(None, 19)
        self._alert_font = pygame.font.Font(None, 17)
        self._overlay = pygame.Surface((self.size, self.size), pygame.SRCALPHA)
        self._overlay.fill((5, 11, 10, 218))

    def set_size(self, w: int, h: int) -> None:
        self.W, self.H = w, h

    @staticmethod
    def world_to_radar(x: float, y: float, world_w: int, world_h: int,
                       rect: pygame.Rect) -> tuple[int, int]:
        """Map world coordinates into the radar's map rectangle."""
        px = rect.left + int(max(0.0, min(world_w - 1.0, x)) /
                             max(1.0, world_w - 1.0) * (rect.width - 1))
        py = rect.top + int(max(0.0, min(world_h - 1.0, y)) /
                           max(1.0, world_h - 1.0) * (rect.height - 1))
        return px, py

    def _build_terrain(self, world) -> None:
        inner = self.size - 26
        scale = min(inner / max(1, world.W), inner / max(1, world.H))
        mw = max(1, int(world.W * scale))
        mh = max(1, int(world.H * scale))
        terrain = pygame.Surface((mw, mh)).convert()
        terrain.fill((22, 31, 24))
        colors = {
            config.T_GRASS: (37, 55, 37),
            config.T_DIRT: (91, 70, 49),
            config.T_PATH: (119, 91, 60),
            config.T_WATER: (25, 62, 69),
            config.T_BRIDGE: (128, 94, 57),
            config.T_LILY: (48, 91, 70),
            config.T_ROCK: (91, 91, 77),
        }
        for ty, row in enumerate(world.tiles):
            for tx, tile in enumerate(row):
                px = int(tx * scale)
                py = int(ty * scale)
                color = colors.get(tile, colors[config.T_GRASS])
                pygame.draw.rect(terrain, color,
                                (px, py, max(1, math.ceil(scale)),
                                 max(1, math.ceil(scale))))
        self._terrain = terrain
        self._map_rect = pygame.Rect(0, 0, mw, mh)
        self._world_key = (id(world), world.W, world.H)

    def draw(self, screen, world, player, zombies=(), exploration=None) -> None:
        key = (id(world), world.W, world.H)
        if self._world_key != key or self._terrain is None:
            self._build_terrain(world)

        x = self.W - self.size - self.margin
        y = self.H - self.size - self.margin
        panel = pygame.Rect(x, y, self.size, self.size)
        screen.blit(self._overlay, panel.topleft)
        pygame.draw.rect(screen, (111, 127, 96), panel, 1, border_radius=7)
        screen.blit(self._font.render("FIELD RADAR  [M]", True,
                                       (218, 211, 180)), (x + 9, y + 7))
        map_x = x + (self.size - self._terrain.get_width()) // 2
        map_y = y + 27 + (self.size - 30 - self._terrain.get_height()) // 2
        map_rect = pygame.Rect(map_x, map_y, self._terrain.get_width(),
                               self._terrain.get_height())
        screen.blit(self._terrain, map_rect.topleft)
        pygame.draw.rect(screen, (87, 101, 78), map_rect, 1)

        def point(wx, wy):
            return self.world_to_radar(wx, wy, world.W, world.H, map_rect)

        # Known fixed landmarks provide orientation without objective spoilers.
        for pos, color, radius in (
            (world.start, (125, 190, 125), 2),
            (world.ruin, (185, 153, 103), 2),
            (world.waterfall, (95, 190, 202), 2),
            (world.shrine, (226, 190, 104), 3),
        ):
            pygame.draw.circle(screen, color, point(*pos), radius)

        # Exploration markers appear only after discovery or when nearby.
        if exploration is not None:
            for site in exploration.visible_sites(player):
                color = (195, 165, 105) if site["id"] != "ritual_site" else (170, 105, 175)
                pygame.draw.circle(screen, color, point(*site["pos"]), 3)

        # Nearby active infected produce animated red threat pings.
        nearby_threats = []
        for enemy in zombies:
            if not getattr(enemy, "alive", False) or getattr(enemy, "spawning", False):
                continue
            distance = math.hypot(enemy.x - player.x, enemy.y - player.y)
            if distance <= 13.0 and getattr(enemy, "state", "idle") in (
                    "pursue", "investigating", "searching", "stalking", "attack"):
                nearby_threats.append((enemy, distance))

        pulse_phase = (pygame.time.get_ticks() % 900) / 900.0
        for enemy, distance in nearby_threats:
            ex, ey = point(enemy.x, enemy.y)
            phase = (pulse_phase + distance * 0.035) % 1.0
            ring_radius = 3 + int(phase * 5)
            pygame.draw.circle(screen, (255, 65, 55), (ex, ey), ring_radius, 1)
            pygame.draw.circle(screen, (235, 48, 42), (ex, ey), 2)
            pygame.draw.circle(screen, (255, 120, 95), (ex, ey), 1)

        if nearby_threats:
            alert = self._alert_font.render(
                f"THREAT DETECTED  {len(nearby_threats)}", True,
                (255, 92, 76))
            screen.blit(alert, (x + 9, y + self.size - 19))

        px, py = point(player.x, player.y)
        pygame.draw.circle(screen, (245, 228, 167), (px, py), 4)
        pygame.draw.circle(screen, (24, 25, 18), (px, py), 4, 1)
        pygame.draw.line(screen, (245, 228, 167), (px - 6, py), (px + 6, py), 1)
        pygame.draw.line(screen, (245, 228, 167), (px, py - 6), (px, py + 6), 1)
