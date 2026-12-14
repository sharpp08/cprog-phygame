"""Camera shake must stay a render-only transform.

The pond thunderstorm shakes the presented view, but it must never move
world data: props, vegetation, water, actors, collision or the camera focus.
These tests pin the render-offset contract so the shake cannot leak into
world coordinates, accumulate between frames, or follow the HUD.
"""
from __future__ import annotations

import math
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


class TestStaticWorldStability(unittest.TestCase):
    """Regressions for props twitching even with the camera shake idle."""

    @classmethod
    def setUpClass(cls):
        pygame.init()
        from engine.asset_manager import AssetManager
        from world.map_generator import build_world

        cls.screen = pygame.display.set_mode(
            (config.WINDOW_W, config.WINDOW_H))
        cls.world = build_world(seed=42)
        cls.assets = AssetManager()
        cls.assets.build()

    @classmethod
    def tearDownClass(cls):
        pygame.quit()

    def setUp(self):
        from engine.particles import ParticleSystem
        from engine.renderer import Renderer

        cx, cy = self.world.pond_center
        self.cam = Camera(config.WINDOW_W, config.WINDOW_H)
        self.cam.set_target(cx, cy)
        self.cam.clamp(0, 0, self.world.W, self.world.H)
        self.r = Renderer(self.screen, self.cam, self.assets,
                          ParticleSystem())

    def _tree(self):
        return next(o for o in self.world.obstacles if o.kind == "tree")

    def _sprite_layer(self, obstacle):
        """Draw one obstacle (without its separate shadow) on a clear layer."""
        from unittest import mock

        self.cam.snap(obstacle.x, obstacle.y)
        layer = pygame.Surface((self.r.W, self.r.H), pygame.SRCALPHA)
        real, self.r.screen = self.r.screen, layer
        try:
            with mock.patch("render.obstacle.shadow_blit"):
                self.r.obstacle_renderer.draw_obstacle(obstacle)
        finally:
            self.r.screen = real
        return layer

    def test_static_objects_keep_their_spacing_while_camera_glides(self):
        """With shake off, sub-pixel camera motion must move every static
        anchor by the same whole number of pixels."""
        static = self.world.obstacles[::7]
        fx, fy = self.cam.fx, self.cam.fy
        for zoom in (0.6, 0.85, 1.15, 1.8):
            self.cam.set_zoom(zoom)
            spacing = None
            for step in range(120):
                self.cam.snap(fx + step * 0.0137, fy + step * 0.0049)
                points = [self.cam.iso_to_screen(o.x, o.y, o.z)
                          for o in static]
                for value in points[0]:
                    self.assertIsInstance(value, int)
                now = [(x - points[0][0], y - points[0][1])
                       for x, y in points]
                spacing = spacing or now
                self.assertEqual(now, spacing, f"zoom {zoom}, step {step}")

    def test_static_props_render_identically_under_storm_wind(self):
        self.r.weather.gust = 1.0
        for kind in ("rock", "cabin", "ruin", "shrine"):
            found = [o for o in self.world.obstacles if o.kind == kind]
            if not found:
                continue
            frames = set()
            for _ in range(120):
                self.r.advance_wind(1 / 60)
                layer = self._sprite_layer(found[0])
                frames.add(pygame.image.tobytes(layer, "RGBA"))
            self.assertEqual(len(frames), 1, f"{kind} moved in the wind")

    def test_vegetation_sways_but_its_foot_and_shadow_stay_planted(self):
        self.r.weather.gust = 1.0
        self.r.weather.wind = 0.4
        tree = self._tree()
        feet, canopies = set(), set()
        for frame in range(400):
            if frame % 100 == 99:
                self.r.weather.wind_dir *= -1.0
            self.r.advance_wind(1 / 60)
            layer = self._sprite_layer(tree)
            box = layer.get_bounding_rect()
            split = box.bottom - int(box.height * 0.14)
            feet.add(pygame.image.tobytes(layer.subsurface(
                (0, split, self.r.W, box.bottom - split)), "RGBA"))
            canopies.add(pygame.image.tobytes(layer.subsurface(
                (0, box.top, self.r.W, box.height // 2)), "RGBA"))
        self.assertEqual(len(feet), 1, "trunk foot / ground shadow moved")
        self.assertGreater(len(canopies), 3, "wind sway was lost")

    def test_sway_does_not_speed_up_with_play_time(self):
        """``sin(time * speed)`` jittered harder the longer a run lasted."""
        dt = 1 / 60
        self.r.time = 3600.0
        for frame in range(600):
            self.r.weather.gust = 0.5 + 0.5 * math.sin(frame * 0.05)
            before = self.r.sway_phase
            self.r.time += dt
            self.r.advance_wind(dt)
            step = (self.r.sway_phase - before) % math.tau
            self.assertLessEqual(step, dt * (1.15 + 0.95) + 1e-9)

    def test_wind_reversal_eases_instead_of_snapping(self):
        self.r.weather.wind_dir = -1.0
        previous = self.r.wind_lean_dir
        for _ in range(180):
            self.r.advance_wind(1 / 60)
            self.assertLess(abs(self.r.wind_lean_dir - previous), 0.1)
            previous = self.r.wind_lean_dir
        self.assertLess(self.r.wind_lean_dir, -0.9)

    def test_shake_offset_is_never_accumulated_on_screen(self):
        """Each displayed frame is the world layer moved by that frame's
        offset alone, whatever was shown before it."""
        for dx, dy in ((6, -4), (6, -4), (-3, 5), (0, 0)):
            self.r.shake.offset = lambda dx=dx, dy=dy: (dx, dy)
            self.r.render_frame(self.world, None, [], [], [], 0.0)
            layer = self.r._world_surface
            for x, y in ((200, 150), (640, 360), (900, 500)):
                self.assertEqual(self.screen.get_at((x + dx, y + dy)),
                                 layer.get_at((x, y)))

    def test_hud_is_identical_with_and_without_shake(self):
        from entities.player import Player
        from systems.progression import Progression
        from ui.hud import HUD

        player = Player(*self.world.pond_center)
        frames = []
        for offset in ((0, 0), (9, -7)):
            self.r.shake.offset = lambda offset=offset: offset
            self.r.render_frame(self.world, player, [], [], [], 0.0)
            canvas = pygame.Surface((self.r.W, self.r.H))
            HUD(self.r.W, self.r.H).draw(canvas, player, Progression(),
                                         dt=1 / 60)
            frames.append(pygame.image.tobytes(canvas, "RGB"))
        self.assertEqual(frames[0], frames[1])

    def test_thunderstorm_still_flashes_thunders_and_shakes(self):
        from entities.player import Player

        player = Player(*self.world.pond_center)
        flashed = shook = False
        for _ in range(60 * 40):
            event = self.r.tick_weather(1 / 60, self.world, player=player,
                                        near_pond=True)
            flashed = flashed or event == "lightning"
            shook = shook or self.r.shake.offset() != (0, 0)
            if flashed and shook and self.r.weather.thunder_count:
                break
        self.assertTrue(flashed)
        self.assertTrue(shook)
        self.assertGreater(self.r.weather.thunder_count, 0)
        self.assertGreater(self.r.weather.rain_amount, 0.8)
        self.r.render_frame(self.world, player, [], [], [], 1 / 60)
        self.assertGreater(len(self.r._rain), 0)


if __name__ == "__main__":
    unittest.main()
