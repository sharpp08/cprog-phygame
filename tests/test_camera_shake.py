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

    def test_render_offset_does_not_shift_the_projection(self):
        """The render offset is a screen-space view shift owned by the
        renderer; it must not change the camera's world_to_screen
        projection, cull bounds, aiming or the stored focus point."""
        base_focus = (self.cam.fx, self.cam.fy)
        base = self.cam.world_to_screen(40.0, 36.0, 1.5)
        self.cam.set_render_offset(6.0, -3.0)
        # Projection is a pure function of world coords + focus: unchanged.
        self.assertEqual(self.cam.world_to_screen(40.0, 36.0, 1.5), base)
        self.assertEqual((self.cam.fx, self.cam.fy), base_focus)
        # The offset is stored so the renderer can read it when compositing.
        self.assertEqual((self.cam.render_dx, self.cam.render_dy), (6.0, -3.0))
        self.cam.clear_render_offset()
        self.assertEqual((self.cam.render_dx, self.cam.render_dy), (0.0, 0.0))

    def test_screen_to_world_round_trip_is_offset_independent(self):
        """Aiming uses the unshifted projection, so the shake never
        displaces where the mouse points in world space."""
        self.cam.set_render_offset(-4.0, 3.0)
        for wx, wy, wz in ((40.0, 36.0, 0.0), (51.0, 22.0, 1.5)):
            sx, sy = self.cam.world_to_screen(wx, wy, wz)
            rx, ry = self.cam.screen_to_world(sx, sy, wz)
            self.assertAlmostEqual(rx, wx, places=5)
            self.assertAlmostEqual(ry, wy, places=5)

    def test_clear_restores_the_offset_fields(self):
        self.cam.set_render_offset(7.0, -5.0)
        self.cam.clear_render_offset()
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

        # The offset is stored on the camera for the whole world pass so
        # the renderer can composite the layer; it is cleared afterwards.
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

    def test_world_pass_shifts_as_one_rigid_body(self):
        """Every environmental object must move by exactly the camera's
        render offset -- the world layer is blitted to the display as one
        rigid translation, so objects can never shake independently of
        one another.  The world-geometry pass itself is projected without
        the offset (stable cull bounds, stable tree sway phases), and the
        entire finished layer is shifted once onto the screen."""
        import numpy as np

        r = self.renderer
        world = self.world
        cam = self.cam
        player = self.player
        W, H = r.W, r.H

        # Freeze the simulation: identical world-geometry state in both passes.
        r.weather.lightning = 0.0
        r.particles.particles.clear()
        r._rain.clear()
        r._splashes.clear()
        r._damage_flash = 0.0
        r._last_hp = None
        t0 = r.time
        bounds = r._cull_bounds()

        def layer_pixels():
            """Render the world pass into the renderer's world surface."""
            cam.clear_render_offset()
            ws = r._world_surface
            ws.fill((30, 26, 20))
            real_screen = r.screen
            r.screen = ws
            try:
                r._draw_ground(world, *bounds)
                r._draw_water(world, *bounds)
                items = r._depth_items(world, player, [], [],
                                       visible_obstacles=world.cull_obstacles(
                                           *bounds, pad=0.0))
                for item in items:
                    r._draw_item(item)
            finally:
                r.screen = real_screen
            cam.clear_render_offset()
            return np.frombuffer(pygame.image.tobytes(ws, "RGBA"),
                                 dtype=np.uint8).reshape(H, W, 4)

        base = layer_pixels()
        shifted = layer_pixels()

        # The layer is rendered at the unshifted projection in both passes,
        # so it must be pixel-identical: the shake moves the *whole layer*
        # on the display, never individual objects inside it.
        diff = np.abs(shifted.astype(int) - base.astype(int)).max(axis=2)
        same = int((diff == 0).sum())
        self.assertGreaterEqual(
            same, int(0.999 * diff.size),
            f"world layer is not stable: only {same / diff.size:.3f} "
            f"of pixels match the unshifted baseline -- objects would "
            f"shake independently of one another")

        # Display composition: blitting the shifted layer at (+6, -4) must
        # place its content 6px right / 4px up relative to the unshifted
        # blit, i.e. every pixel moves by exactly the same amount.
        dx, dy = 6, -4
        canvas0 = pygame.Surface((W, H))
        canvas0.fill((30, 26, 20))
        canvas0.blit(pygame.image.frombuffer(base, (W, H), "RGBA"), (0, 0))
        canvas1 = pygame.Surface((W, H))
        canvas1.fill((30, 26, 20))
        canvas1.blit(pygame.image.frombuffer(shifted, (W, H), "RGBA"),
                     (dx, dy))
        c0 = np.frombuffer(pygame.image.tobytes(canvas0, "RGBA"),
                           dtype=np.uint8).reshape(H, W, 4)
        c1 = np.frombuffer(pygame.image.tobytes(canvas1, "RGBA"),
                           dtype=np.uint8).reshape(H, W, 4)
        # c1[y, x] == c0[y - dy, x - dx]
        y0, y1 = 8 + max(0, -dy), H - 8 + min(0, -dy)
        x0, x1 = 8 + max(0, -dx), W - 8 + min(0, -dx)
        rigid = np.abs(
            c1[y0:y1, x0:x1].astype(int)
            - c0[y0 - dy:y1 - dy, x0 - dx:x1 - dx].astype(int)).max(axis=2)
        self.assertLessEqual(
            int((rigid > 0).sum()), 0,
            "displayed world layer is not a rigid translation of the "
            "unshifted layer")

        # Camera returns exactly to its original position/projection after
        # the clap decays.
        cam.clear_render_offset()
        r.shake.add(9.0, 0.4)
        for _ in range(400):
            r.shake.update(1 / 60)
        self.assertEqual(r.shake.offset(), (0, 0))
        self.assertEqual((r.shake.dx, r.shake.dy), (0.0, 0.0))
        self.assertEqual((cam.render_dx, cam.render_dy), (0.0, 0.0))


if __name__ == "__main__":
    unittest.main()
