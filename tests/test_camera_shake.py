"""Camera shake must stay a render-only transform.

The pond thunderstorm shakes the presented view, but it must never move
world data: props, vegetation, water, actors, collision or the camera focus.
These tests pin the render-offset contract so the shake cannot leak into
world coordinates, accumulate between frames, or follow the HUD.
"""
from __future__ import annotations

import os
import sys
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pygame

import config
from engine.camera import Camera
from engine.screen_shake import ScreenShake


class TestCameraRenderOffset(unittest.TestCase):
    def setUp(self):
        self.cam = Camera(config.WINDOW_W, config.WINDOW_H, zoom=1.15)
        self.cam.set_target(48.0, 47.0)

    def test_render_offset_translates_projection_only(self):
        base_focus = (self.cam.fx, self.cam.fy)
        base = self.cam.world_to_screen(40.0, 36.0, 1.5)
        self.cam.set_render_offset(6.0, -3.0)
        shifted = self.cam.world_to_screen(40.0, 36.0, 1.5)
        self.assertAlmostEqual(shifted[0] - base[0], 6.0, places=5)
        self.assertAlmostEqual(shifted[1] - base[1], -3.0, places=5)
        # The camera's world focus is untouched by screen shake.
        self.assertEqual((self.cam.fx, self.cam.fy), base_focus)

    def test_all_world_points_shift_by_the_same_amount(self):
        points = ((12.0, 9.0, 0.0), (70.0, 30.0, 2.0), (40.5, 51.25, 0.4))
        before = [self.cam.world_to_screen(*p) for p in points]
        self.cam.set_render_offset(5.0, 2.0)
        after = [self.cam.world_to_screen(*p) for p in points]
        deltas = [(round(a[0] - b[0], 5), round(a[1] - b[1], 5))
                  for a, b in zip(after, before)]
        self.assertEqual(deltas, [(5.0, 2.0)] * len(points))

    def test_screen_to_world_inverts_the_offset(self):
        self.cam.set_render_offset(-4.0, 3.0)
        for wx, wy, wz in ((40.0, 36.0, 0.0), (51.0, 22.0, 1.5)):
            sx, sy = self.cam.world_to_screen(wx, wy, wz)
            rx, ry = self.cam.screen_to_world(sx, sy, wz)
            self.assertAlmostEqual(rx, wx, places=5)
            self.assertAlmostEqual(ry, wy, places=5)

    def test_clear_restores_the_exact_projection(self):
        base = self.cam.world_to_screen(33.0, 44.0)
        self.cam.set_render_offset(7.0, -5.0)
        self.cam.clear_render_offset()
        self.assertEqual(self.cam.world_to_screen(33.0, 44.0), base)
        self.assertEqual((self.cam.render_dx, self.cam.render_dy), (0.0, 0.0))


class TestScreenShakeEnvelope(unittest.TestCase):
    def test_shake_returns_to_exact_zero(self):
        shake = ScreenShake()
        for power in (2.5, 7.0, 4.0):
            shake.add(power, 0.4)
            for _ in range(30):
                shake.update(1.0 / 60.0)
        for _ in range(240):
            shake.update(1.0 / 60.0)
        self.assertEqual(shake.offset(), (0, 0))
        self.assertEqual((shake.dx, shake.dy), (0.0, 0.0))
        self.assertFalse(shake.active)

    def test_stronger_clap_displaces_more(self):
        weak = ScreenShake()
        strong = ScreenShake()
        weak.add(2.0, 0.6)
        strong.add(9.0, 0.6)
        for _ in range(6):
            weak.update(1.0 / 60.0)
            strong.update(1.0 / 60.0)
        weak_d = (weak.dx ** 2 + weak.dy ** 2) ** 0.5
        strong_d = (strong.dx ** 2 + strong.dy ** 2) ** 0.5
        self.assertGreater(strong_d, weak_d)

    def test_new_clap_does_not_stack_without_bound(self):
        shake = ScreenShake()
        for _ in range(20):
            shake.add(6.0, 0.5)
            shake.update(1.0 / 60.0)
        self.assertLessEqual(abs(shake.offset()[0]) + abs(shake.offset()[1]), 13)


class TestRendererShakeIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        from engine.asset_manager import AssetManager
        from engine.particles import ParticleSystem
        from engine.renderer import Renderer
        from world.map_generator import build_world

        cls.screen = pygame.display.set_mode(
            (config.WINDOW_W, config.WINDOW_H))
        cls.world = build_world(seed=42)
        assets = AssetManager()
        assets.build()
        cam = Camera(config.WINDOW_W, config.WINDOW_H,
                     zoom=config.CAM_DEFAULT_ZOOM)
        cx, cy = cls.world.pond_center
        cam.set_target(cx, cy)
        cam.clamp(0, 0, cls.world.W, cls.world.H)
        cls.cam = cam
        cls.renderer = Renderer(cls.screen, cam, assets, ParticleSystem())

    @classmethod
    def tearDownClass(cls):
        pygame.quit()

    def setUp(self):
        from entities.player import Player

        self.world = type(self).world
        self.renderer = type(self).renderer
        self.cam = type(self).cam
        cx, cy = self.world.pond_center
        self.player = Player(cx, cy + 2.0)
        self.renderer.shake.reset()
        self.cam.clear_render_offset()

    # ------------------------------------------------------------------
    def test_render_offset_is_applied_during_the_world_pass_only(self):
        r = self.renderer
        r.shake.add(8.0, 0.6)
        # Freeze the envelope so the expected offset is deterministic.
        r.shake._decay = 0.0
        r.shake._t = 10.0
        r.shake._phase = 0.7
        r.shake._advance_offset()
        expected = r.shake.offset()
        self.assertNotEqual(expected, (0, 0))

        seen = {}
        original_world = r.draw_world
        original_rain = r._draw_rain

        def world_pass(*args, **kwargs):
            seen["world"] = (self.cam.render_dx, self.cam.render_dy)
            return original_world(*args, **kwargs)

        def rain_pass(*args, **kwargs):
            seen["rain"] = (self.cam.render_dx, self.cam.render_dy)
            return original_rain(*args, **kwargs)

        r.draw_world = world_pass
        r._draw_rain = rain_pass
        try:
            r.render_frame(self.world, self.player, [], [], [], 1 / 60.0)
        finally:
            r.draw_world = original_world
            r._draw_rain = original_rain

        self.assertEqual(seen["world"], expected)
        self.assertEqual(seen["rain"], expected)
        # Cleared before the caller draws the HUD/menus.
        self.assertEqual((self.cam.render_dx, self.cam.render_dy), (0.0, 0.0))

    def test_rendering_shakes_nothing_in_world_space(self):
        obstacles = [(o.x, o.y) for o in self.world.obstacles]
        pond = self.world.pond_center
        player = (self.player.x, self.player.y)
        focus = (self.cam.fx, self.cam.fy)

        for frame in range(90):
            self.renderer.shake.add(7.0 if frame % 20 == 0 else 0.4, 0.5)
            self.renderer.shake.update(1 / 60.0)
            self.renderer.render_frame(self.world, self.player,
                                       [], [], [], 1 / 60.0)
            self.assertEqual((self.cam.render_dx, self.cam.render_dy),
                             (0.0, 0.0))

        self.assertEqual([(o.x, o.y) for o in self.world.obstacles],
                         obstacles)
        self.assertEqual(self.world.pond_center, pond)
        self.assertEqual((self.player.x, self.player.y), player)
        self.assertEqual((self.cam.fx, self.cam.fy), focus)

    def test_finished_shake_leaves_no_camera_drift(self):
        focus = (self.cam.fx, self.cam.fy)
        base = self.cam.world_to_screen(self.player.x, self.player.y)
        for _ in range(12):
            self.renderer.shake.add(6.0, 0.3)
        for _ in range(240):
            self.renderer.shake.update(1.0 / 60.0)
            self.renderer.render_frame(self.world, self.player,
                                       [], [], [], 1 / 60.0)
        self.assertEqual(self.renderer.shake.offset(), (0, 0))
        self.assertEqual((self.cam.fx, self.cam.fy), focus)
        self.assertEqual(self.cam.world_to_screen(self.player.x,
                                                  self.player.y), base)


if __name__ == "__main__":
    unittest.main()
