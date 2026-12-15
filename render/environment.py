"""Terrain, water and static environment layer renderer.

Owns the ground tiles, animated water, objective beacon and depth-sorted
static/obstacle blitting.  A single ``Renderer`` holds one instance and
passes its ``screen`` / ``cam`` / ``assets`` / ``particles`` down; nothing
here touches gameplay.
"""
from __future__ import annotations

import math
from typing import Optional, Sequence, Tuple

import pygame

import config
from render.renderers import (  # shared sprite-cache helpers
    cull_bounds, flip_frame, scale_sprite, shadow_blit, white_flash,
)


class EnvironmentRenderer:
    """Draws the static scene: ground, water, obstacles, the beacon and
    depth sorting of all non-character world items."""

    def __init__(self, renderer) -> None:
        self.r = renderer            # owning Renderer facade (has .screen/.cam/.assets)
        self._tree_sway_cache: dict = {}

    # ------------------------------------------------------------------
    def draw_world(self, world, player, zombies: Sequence, pickups: Sequence,
                   bullets: Sequence, grenades: Sequence = ()) -> None:
        r = self.r
        bounds = cull_bounds(r.cam, r.W, r.H)
        minx, miny, maxx, maxy = bounds
        # Cull static obstacles exactly once per frame. The same visible
        # list feeds depth sorting and diagnostics instead of scanning the
        # full map repeatedly.
        visible_obstacles = world.cull_obstacles(minx, miny, maxx, maxy, pad=0.0)
        self._draw_ground(world, minx, miny, maxx, maxy)
        self._draw_water(world, minx, miny, maxx, maxy)
        items = r._depth_items(
            world, player, zombies, pickups,
            visible_obstacles=visible_obstacles)
        for it in items:
            r._draw_item(it)
        r._draw_bullets(bullets)
        r._draw_grenades(grenades)
        r._draw_particles()
        r._apply_lighting(world, player, zombies)

    # ------------------------------------------------------------------
    @staticmethod
    def _water_surface_z(world) -> float:
        """Return one level height for the entire pond surface.

        The procedural terrain height field is intentionally uneven. Sampling
        it independently for every water tile tilts and separates adjacent
        diamonds, exposing the clear colour as black gaps. Water is a flat
        surface, so sample the centre of the authored pond once instead.
        """
        tiles = getattr(world, "water_tiles", ())
        if not tiles:
            return 0.0
        cx = sum(tx + 0.5 for tx, _ in tiles) / len(tiles)
        cy = sum(ty + 0.5 for _, ty in tiles) / len(tiles)
        return world.height_at(cx, cy) * config.TERRAIN_HEIGHT_SCALE

    # ------------------------------------------------------------------
    def _draw_ground(self, world, minx, miny, maxx, maxy) -> None:
        r = self.r
        cam = r.cam
        assets = r.assets
        w, h = world.W, world.H
        water_z = self._water_surface_z(world)
        for ty in range(miny, min(maxy, h)):
            row = world.tiles[ty]
            for tx in range(minx, min(maxx, w)):
                t = row[tx]
                tile_z = (water_z if t == config.T_LILY else
                          world.height_at(tx + 0.5, ty + 0.5)
                          * config.TERRAIN_HEIGHT_SCALE)
                x, y = cam.iso_to_screen(tx + 0.5, ty + 0.5, tile_z)
                if x < -40 or x > r.W + 40 or y < -40 or y > r.H + 40:
                    continue
                if t == config.T_WATER:
                    continue
                if t == config.T_LILY:
                    spr = scale_sprite(assets.tile("water_tile"), r._scaled_cache,
                                       cam.zoom * 1.025)
                    r.screen.blit(spr, (x - spr.get_width() / 2,
                                        y - spr.get_height() / 2))
                    spr = scale_sprite(assets.spr["lily"], r._scaled_cache,
                                       cam.zoom * 1.025)
                    r.screen.blit(spr, (x - spr.get_width() / 2,
                                        y - spr.get_height() / 2))
                    continue
                if t == config.T_BRIDGE:
                    spr = assets.tile("bridge")
                elif t == config.T_PATH:
                    spr = assets.tile("path")
                elif t == config.T_DIRT:
                    spr = assets.tile("dirt")
                elif t == config.T_ROCK:
                    spr = assets.tile("rock")
                else:
                    spr = assets.tile("grass", variant=world.grass_var[ty][tx])
                spr = scale_sprite(spr, r._scaled_cache, cam.zoom * 1.025)
                r.screen.blit(spr, (x - spr.get_width() / 2,
                                    y - spr.get_height() / 2))

    # ------------------------------------------------------------------
    def _draw_water(self, world, minx, miny, maxx, maxy) -> None:
        r = self.r
        cam = r.cam
        spr = scale_sprite(r.assets.tile("water_tile"), r._scaled_cache,
                          cam.zoom * 1.025)
        half = (spr.get_width() / 2, spr.get_height() / 2)
        ripple = r.assets.spr.get("ripple")
        if ripple is not None and world.water_tiles:
            ripple = scale_sprite(ripple, r._scaled_cache, cam.zoom)
        phase = int(r.time * 1.7)
        t = r.time
        z = cam.zoom
        water_z = self._water_surface_z(world)

        for i, (tx, ty) in enumerate(world.water_tiles):
            if tx < minx or tx > maxx or ty < miny or ty > maxy:
                continue
            if world.tiles[ty][tx] != config.T_WATER:
                continue
            # Every tile shares one flat pond elevation. Per-tile terrain
            # samples make neighbouring water diamonds drift vertically and
            # leave black gaps between otherwise adjacent tiles.
            x, y = cam.iso_to_screen(tx + 0.5, ty + 0.5, water_z)
            if x < -40 or x > r.W + 40 or y < -40 or y > r.H + 40:
                continue

            r.screen.blit(spr, (x - half[0], y - half[1]))
            if (tx * 7 + ty * 13 + i) % 4 == 0:
                alpha = int(28 + 20 * math.sin(t * 2.2 + i))
                pygame.draw.ellipse(
                    r.screen, (150, 188, 205, alpha),
                    (int(x - 12 * z), int(y - 5 * z),
                     max(2, int(24 * z)), max(2, int(9 * z))), 0)

            if ripple is not None and (i + phase * 3) % 13 == 0:
                ripple.set_alpha(
                    42 + int(24 * (0.5 + 0.5 * math.sin(t * 2.0 + i))))
                r.screen.blit(ripple, (x - 20, y - 12))
