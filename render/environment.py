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
        # The pond (water, lily pads and the bridge deck) is drawn as one
        # continuous surface in :meth:`_draw_water`, after the ground.
        pond = (config.T_WATER, config.T_LILY, config.T_BRIDGE)
        for ty in range(miny, min(maxy, h)):
            row = world.tiles[ty]
            for tx in range(minx, min(maxx, w)):
                t = row[tx]
                if t in pond:
                    continue
                tile_z = (world.height_at(tx + 0.5, ty + 0.5)
                          * config.TERRAIN_HEIGHT_SCALE)
                x, y = cam.iso_to_screen(tx + 0.5, ty + 0.5, tile_z)
                if x < -40 or x > r.W + 40 or y < -40 or y > r.H + 40:
                    continue
                if t == config.T_PATH:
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
        """Draw the pond as one flat, seam-free isometric water surface.

        Earlier versions blitted an individually scaled *sprite* per tile.
        That approach was fragile in two independent ways:

        * the pickup generator also owned the sprite key ``"water"``, so the
          canteen icon silently replaced the pond diamond, and
        * ``smoothscale`` fringes on each diamond left dark seam lines / gaps
          between neighbouring tiles at some zoom levels.

        Drawing the union of the pond diamonds directly with native Pygame
        polygons at one shared elevation removes both failure modes and is
        cheaper than scaling dozens of sprites every frame.
        """
        r = self.r
        cam = r.cam
        screen = r.screen
        zoom = cam.zoom
        water_z = self._water_surface_z(world)
        color = config.WATER_COLOR
        pond_kinds = (config.T_WATER, config.T_LILY, config.T_BRIDGE)

        # --- continuous water body ------------------------------------
        # One polygon per tile, expanded by a pixel so adjacent diamonds
        # overlap with no seam. All tiles share ``water_z``: sampling the
        # uneven terrain per tile used to tilt neighbours and open gaps.
        for tx, ty in world.water_tiles:
            if tx < minx or tx > maxx or ty < miny or ty > maxy:
                continue
            if world.tiles[ty][tx] not in pond_kinds:
                continue
            ax, ay = cam.iso_to_screen(tx, ty, water_z)
            bx, by = cam.iso_to_screen(tx + 1, ty, water_z)
            cx, cy = cam.iso_to_screen(tx + 1, ty + 1, water_z)
            dx, dy = cam.iso_to_screen(tx, ty + 1, water_z)
            left, right = min(ax, bx, cx, dx), max(ax, bx, cx, dx)
            top, bottom = min(ay, by, cy, dy), max(ay, by, cy, dy)
            if right < -2 or left > r.W + 2 or bottom < -2 or top > r.H + 2:
                continue
            midx = (left + right) * 0.5
            midy = (top + bottom) * 0.5
            pygame.draw.polygon(screen, color, (
                (midx, top - 1.0),
                (right + 1.0, midy),
                (midx, bottom + 1.0),
                (left - 1.0, midy),
            ))

        # --- animated ripples -----------------------------------------
        t = r.time
        ripple = r.assets.spr.get("ripple")
        if ripple is not None:
            ripple = scale_sprite(ripple, r._scaled_cache, zoom)
        phase = int(t * 1.7)
        for i, (tx, ty) in enumerate(world.water_tiles):
            if tx < minx or tx > maxx or ty < miny or ty > maxy:
                continue
            if world.tiles[ty][tx] != config.T_WATER:
                continue
            x, y = cam.iso_to_screen(tx + 0.5, ty + 0.5, water_z)
            if x < -40 or x > r.W + 40 or y < -40 or y > r.H + 40:
                continue
            if (tx * 7 + ty * 13 + i) % 4 == 0:
                alpha = int(28 + 20 * math.sin(t * 2.2 + i))
                pygame.draw.ellipse(
                    screen, (150, 188, 205, alpha),
                    (int(x - 12 * zoom), int(y - 5 * zoom),
                     max(2, int(24 * zoom)), max(2, int(9 * zoom))), 0)
            if ripple is not None and (i + phase * 3) % 13 == 0:
                ripple.set_alpha(
                    42 + int(24 * (0.5 + 0.5 * math.sin(t * 2.0 + i))))
                screen.blit(ripple, (x - ripple.get_width() / 2,
                                     y - ripple.get_height() / 2))

        # --- lily pads (water already drawn underneath) ---------------
        lily = r.assets.spr.get("lily")
        if lily is not None:
            lily_spr = scale_sprite(lily, r._scaled_cache, zoom * 1.025)
            lw, lh = lily_spr.get_width() / 2, lily_spr.get_height() / 2
            for tx, ty in world.lily_tiles:
                if tx < minx or tx > maxx or ty < miny or ty > maxy:
                    continue
                if world.tiles[ty][tx] != config.T_LILY:
                    continue
                x, y = cam.iso_to_screen(tx + 0.5, ty + 0.5, water_z)
                if x < -40 or x > r.W + 40 or y < -40 or y > r.H + 40:
                    continue
                screen.blit(lily_spr, (x - lw, y - lh))

        # --- bridge deck sits on top of the water ---------------------
        bridge_spr = None
        for tx, ty in world.bridge:
            if tx < minx or tx > maxx or ty < miny or ty > maxy:
                continue
            if world.tiles[ty][tx] != config.T_BRIDGE:
                continue
            if bridge_spr is None:
                bridge_spr = scale_sprite(
                    r.assets.tile("bridge"), r._scaled_cache,
                    zoom * 1.025)
            x, y = cam.iso_to_screen(tx + 0.5, ty + 0.5, water_z)
            if x < -40 or x > r.W + 40 or y < -40 or y > r.H + 40:
                continue
            screen.blit(bridge_spr, (x - bridge_spr.get_width() / 2,
                                     y - bridge_spr.get_height() / 2))
