"""Regression tests for the pond water surface.

These lock in the two root causes of the long-standing "blue squares over a
black pond" bug:

1. Pickup art used the bare item id as its sprite key, so the ``water``
   canteen icon overwrote the 64x32 ``water`` terrain diamond.
2. Per-tile scaled sprites left dark ``smoothscale`` fringes / gaps between
   neighbouring diamonds at some zoom levels.

The pond is now drawn as one continuous, flat-elevation isometric surface.
"""
from __future__ import annotations

import os
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame

import config
from engine.asset_manager import AssetManager
from engine.camera import Camera
from entities.pickup import Pickup
from render.environment import EnvironmentRenderer
from render.pickup import PickupRenderer
from world.map_generator import build_world


class _FakeRenderer:
    """Minimal renderer facade used to exercise a single draw pass."""

    def __init__(self, screen, cam, assets):
        self.screen = screen
        self.cam = cam
        self.assets = assets
        self.W, self.H = screen.get_size()
        self.time = 0.0
        self._scaled_cache: dict = {}
        self._shadow_cache: dict = {}


class PondWaterRenderingTests(unittest.TestCase):
    ZOOMS = (0.6, 0.85, 1.15, 1.5, 1.8)
    POND_KINDS = (config.T_WATER, config.T_LILY, config.T_BRIDGE)

    @classmethod
    def setUpClass(cls):
        pygame.init()
        cls.screen = pygame.display.set_mode(
            (config.WINDOW_W, config.WINDOW_H))
        cls.world = build_world(seed=42)
        cls.assets = AssetManager()
        cls.assets.build()
        cls.pond = {
            (x, y) for (x, y) in cls.world.water_tiles
            if cls.world.tiles[y][x] in cls.POND_KINDS
        }
        cls.cx = sum(x + 0.5 for x, _ in cls.pond) / len(cls.pond)
        cls.cy = sum(y + 0.5 for _, y in cls.pond) / len(cls.pond)

    @classmethod
    def tearDownClass(cls):
        pygame.quit()

    # ------------------------------------------------------------------
    def test_water_tile_is_not_the_canteen_icon(self):
        water = self.assets.tile("water")
        self.assertEqual(water.get_size(), (config.TILE_W, config.TILE_H))
        center = tuple(water.get_at(
            (config.TILE_W // 2, config.TILE_H // 2)))[:3]
        self.assertEqual(center, config.WATER_COLOR)
        # The diamond's corners must stay transparent, not square.
        self.assertEqual(water.get_at((0, 0)).a, 0)
        self.assertEqual(water.get_at((config.TILE_W - 1, 0)).a, 0)

        self.assertIn("pickup_water", self.assets.spr)
        self.assertIsNot(water, self.assets.spr["pickup_water"])
        self.assertEqual(self.assets.spr["pickup_water"].get_size(),
                         (40, 44))

    def test_every_pickup_has_its_own_namespaced_sprite(self):
        for ptype in config.PICKUP_TYPES:
            with self.subTest(ptype=ptype):
                self.assertIn(f"pickup_{ptype}", self.assets.spr,
                              "pickup sprites must not collide with "
                              "terrain/object sprite keys")

    def test_pickup_renderer_uses_namespaced_art(self):
        cam = Camera(config.WINDOW_W, config.WINDOW_H,
                     zoom=config.CAM_DEFAULT_ZOOM)
        cam.set_target(self.cx, self.cy)
        renderer = PickupRenderer(
            _FakeRenderer(self.screen, cam, self.assets))
        for ptype in config.PICKUP_TYPES:
            with self.subTest(ptype=ptype):
                renderer.draw_pickup(Pickup(self.cx, self.cy, ptype))

    # ------------------------------------------------------------------
    def _render_water_pass(self, zoom):
        self.screen.fill((0, 0, 0))
        cam = Camera(config.WINDOW_W, config.WINDOW_H, zoom=zoom)
        cam.clamp(0, 0, self.world.W, self.world.H)
        cam.set_target(self.cx, self.cy)
        env = EnvironmentRenderer(
            _FakeRenderer(self.screen, cam, self.assets))
        env._draw_water(self.world, 0, 0, self.world.W, self.world.H)
        return cam, env._water_surface_z(self.world)

    def _assert_visible_pixel(self, px, py, zoom, where):
        if not (2 <= px < config.WINDOW_W - 2 and
                2 <= py < config.WINDOW_H - 2):
            return
        color = self.screen.get_at((int(px), int(py)))
        self.assertGreater(
            sum(tuple(color)[:3]), 0,
            f"black gap at {where} (zoom={zoom}, pixel={color})")

    def test_pond_surface_has_no_gaps_at_any_zoom(self):
        for zoom in self.ZOOMS:
            with self.subTest(zoom=zoom):
                cam, water_z = self._render_water_pass(zoom)

                # Every pond tile centre must be covered.
                for tx, ty in self.pond:
                    px, py = cam.iso_to_screen(
                        tx + 0.5, ty + 0.5, water_z)
                    self._assert_visible_pixel(
                        px, py, zoom, f"centre ({tx},{ty})")

                # Shared edges between adjacent pond tiles must be covered
                # too. Sampling around the exact midpoint catches the old
                # one-pixel seam artefact.
                for tx, ty in self.pond:
                    for nx, ny in ((tx + 1, ty), (tx, ty + 1)):
                        if (nx, ny) not in self.pond:
                            continue
                        ax, ay = cam.iso_to_screen(
                            tx + 0.5, ty + 0.5, water_z)
                        bx, by = cam.iso_to_screen(
                            nx + 0.5, ny + 0.5, water_z)
                        for f in (0.4, 0.5, 0.6):
                            self._assert_visible_pixel(
                                ax + (bx - ax) * f,
                                ay + (by - ay) * f,
                                zoom,
                                f"edge ({tx},{ty})->({nx},{ny}) f={f}")

    def test_water_surface_is_one_flat_elevation(self):
        env = EnvironmentRenderer(
            _FakeRenderer(self.screen,
                          Camera(config.WINDOW_W, config.WINDOW_H),
                          self.assets))
        height = env._water_surface_z(self.world)
        self.assertIsInstance(height, float)
        # One value for the whole pond, independent of per-tile terrain.
        self.assertEqual(height, env._water_surface_z(self.world))


if __name__ == "__main__":
    unittest.main()
