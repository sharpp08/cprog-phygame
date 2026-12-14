"""Regression tests for thunderclap camera shake.

The contract under test:

* the shake is a temporary, whole-pixel, render-only view offset;
* it is applied exactly once, to the composed world frame, so terrain, pond,
  bridge, props, actors, lighting, rain and the world-anchored lightning bolt
  all move together as one rigid image;
* camera / world / collision data are never modified;
* screen-space UI is never shaken;
* the view returns *exactly* to rest after every clap.

Run with:  python -m unittest tests.test_camera_shake
"""
from __future__ import annotations

import os
import sys
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
import pygame

import config
from engine.screen_shake import ScreenShake


# ----------------------------------------------------------------------
class TestShakeEnvelope(unittest.TestCase):
    def _run(self, shake, frames, dt=1 / 60.0):
        out = []
        for _ in range(frames):
            shake.update(dt)
            out.append(shake.offset())
        return out

    def test_rest_is_exactly_zero(self):
        s = ScreenShake()
        self.assertEqual(s.offset(), (0, 0))
        s.update(1 / 60.0)
        self.assertEqual(s.offset(), (0, 0))

    def test_offsets_are_whole_pixels(self):
        s = ScreenShake()
        s.add(7.0, 0.72)
        for dx, dy in self._run(s, 60):
            self.assertIsInstance(dx, int)
            self.assertIsInstance(dy, int)

    def test_requested_duration_is_honoured(self):
        """A 0.72 s clap must still be moving well after a couple of frames."""
        s = ScreenShake()
        s.add(7.0, 0.72)
        seq = self._run(s, 90)
        moving = [i for i, o in enumerate(seq) if o != (0, 0)]
        self.assertTrue(moving)
        self.assertGreaterEqual(max(moving) + 1, 20,
                                "shake collapsed far shorter than requested")
        self.assertLessEqual(max(moving) + 1, 44,
                             "shake outlasted its requested duration")

    def test_returns_exactly_to_rest(self):
        s = ScreenShake()
        s.add(7.0, 0.72)
        seq = self._run(s, 120)
        self.assertEqual(seq[-1], (0, 0))
        self.assertEqual((s._peak, s._dur, s._t), (0.0, 0.0, 0.0))

    def test_repeated_claps_are_identical_and_leave_no_residue(self):
        """No stale state: the 2nd clap behaves exactly like the 1st."""
        s = ScreenShake()
        sequences = []
        for _ in range(3):
            s._phase = 0.0
            s.add(7.0, 0.72)
            sequences.append(self._run(s, 90))
            self.assertEqual(s.offset(), (0, 0))
        self.assertEqual(sequences[0], sequences[1])
        self.assertEqual(sequences[1], sequences[2])

    def test_small_shake_after_big_one_uses_its_own_envelope(self):
        """Regression: a stale decay rate used to leak between events."""
        fresh = ScreenShake()
        fresh.add(1.4, 0.18)
        expected = self._run(fresh, 30)
        s = ScreenShake()
        s.add(7.0, 0.72)
        self._run(s, 120)
        s._phase = 0.0
        s.add(1.4, 0.18)
        self.assertEqual(self._run(s, 30), expected)

    def test_weaker_event_never_cuts_stronger_one_short(self):
        s = ScreenShake()
        s.add(7.0, 0.72)
        self._run(s, 5)
        before = s._amplitude()
        s.add(1.4, 0.18)            # e.g. muzzle shake during a clap
        self.assertEqual(s._amplitude(), before)

    def test_disabled_shake_never_moves(self):
        s = ScreenShake()
        s.enabled = False
        s.add(7.0, 0.72)
        for off in self._run(s, 60):
            self.assertEqual(off, (0, 0))

    def test_reset_returns_to_rest_immediately(self):
        s = ScreenShake()
        s.add(7.0, 0.72)
        self._run(s, 3)
        s.reset()
        self.assertEqual(s.offset(), (0, 0))


# ----------------------------------------------------------------------
class TestWorldShakeRendering(unittest.TestCase):
    """Pixel-level checks on the real renderer, headless."""

    @classmethod
    def setUpClass(cls):
        import io
        import contextlib
        pygame.init()
        cls.screen = pygame.display.set_mode(
            (config.WINDOW_W, config.WINDOW_H))
        from engine.asset_manager import AssetManager
        from world.map_generator import build_world
        with contextlib.redirect_stdout(io.StringIO()):
            cls.world = build_world(seed=42)
            cls.assets = AssetManager()
            cls.assets.build()

    @classmethod
    def tearDownClass(cls):
        pygame.quit()

    def setUp(self):
        from engine.camera import Camera
        from engine.particles import ParticleSystem
        from engine.renderer import Renderer
        from entities.player import Player
        self.player = Player(21.0, 20.0)
        self.player.aim = (0.8, -0.3)
        self.cam = Camera(config.WINDOW_W, config.WINDOW_H,
                          zoom=config.CAM_DEFAULT_ZOOM)
        self.cam.set_target(self.player.x, self.player.y)
        self.cam.clamp(0, 0, self.world.W, self.world.H)
        self.r = Renderer(self.screen, self.cam, self.assets,
                          ParticleSystem())
        # Calm, deterministic scene: no rain, no lightning, time frozen
        # (dt=0) after the lighting has settled.
        self.r.weather.rain_amount = 0.0
        self.r.weather.lightning = 0.0
        for _ in range(90):
            self._frame(dt=1 / 60.0)

    # -- helpers --------------------------------------------------------
    def _frame(self, dt=0.0, offset=None):
        if offset is not None:
            self.r.shake.offset = lambda o=offset: o
        else:
            self.r.shake.__dict__.pop("offset", None)
        self.r.render_frame(self.world, self.player, [], [], [], dt)
        return pygame.surfarray.array3d(self.screen).astype(np.int32)

    @staticmethod
    def _rigid_mismatch(base, img, dx, dy):
        w, h = base.shape[:2]
        x0, x1 = max(0, dx), w + min(0, dx)
        y0, y1 = max(0, dy), h + min(0, dy)
        a = base[x0 - dx:x1 - dx, y0 - dy:y1 - dy]
        b = img[x0:x1, y0:y1]
        return int((np.abs(a - b).sum(axis=2) > 0).sum())

    # -- tests ----------------------------------------------------------
    def test_shaken_frame_is_exact_rigid_translation(self):
        base = self._frame()
        for off in [(5, -3), (-6, 4), (7, 0), (0, -5), (4, 4), (-7, -5)]:
            with self.subTest(offset=off):
                img = self._frame(offset=off)
                self.assertEqual(self.r.last_shake_offset, off)
                self.assertEqual(self._rigid_mismatch(base, img, *off), 0,
                                 "objects moved independently of the world")

    def test_uncovered_edge_strip_is_exactly_the_offset_wide(self):
        """Regression: the strip used max(|dx|,|dy|) on both axes."""
        base = self._frame()
        dx, dy = 6, -2
        img = self._frame(offset=(dx, dy))
        bar = np.array(self.r._SHAKE_BAR)
        w, h = img.shape[:2]
        self.assertTrue((img[:dx, :] == bar).all())            # left strip
        self.assertTrue((img[:, h + dy:] == bar).all())        # bottom strip
        # the row just inside the bottom strip is still real world content
        self.assertFalse((img[dx:, h + dy - 1] == bar).all())
        self.assertEqual(self._rigid_mismatch(base, img, dx, dy), 0)

    def test_lightning_bolt_shakes_with_the_world(self):
        """Regression: the world-anchored bolt used to be drawn after the
        shake and so stayed put while the world moved."""
        self.r.weather.lightning = 0.8
        self.r._lightning_strike = (self.player.x, self.player.y)
        base = self._frame()
        for off in [(5, -3), (-6, 4)]:
            with self.subTest(offset=off):
                img = self._frame(offset=off)
                self.assertEqual(self._rigid_mismatch(base, img, *off), 0)

    def test_world_and_camera_state_are_never_modified(self):
        cam = self.cam
        before = (cam.fx, cam.fy, cam.fz, cam.zoom, cam.sw, cam.sh)
        ppos = (self.player.x, self.player.y)
        obstacles = [(o.x, o.y, o.z) for o in self.world.obstacles]
        water = list(self.world.water_tiles)
        self.r.shake.enabled = True
        self.r.shake.add(7.0, 0.72)
        for _ in range(60):
            self.r.shake.update(1 / 60.0)
            self.r.render_frame(self.world, self.player, [], [], [], 0.0)
        self.assertEqual(
            before, (cam.fx, cam.fy, cam.fz, cam.zoom, cam.sw, cam.sh))
        self.assertEqual(ppos, (self.player.x, self.player.y))
        self.assertEqual(
            obstacles, [(o.x, o.y, o.z) for o in self.world.obstacles])
        self.assertEqual(water, list(self.world.water_tiles))

    def test_projection_ignores_shake(self):
        """Camera projection stays pure; shake is not folded into it."""
        a = self.cam.world_to_screen(21.0, 20.0, 0.3)
        self.r.shake.add(7.0, 0.72)
        self.r.shake.update(1 / 60.0)
        self._frame()
        self.assertEqual(self.cam.world_to_screen(21.0, 20.0, 0.3), a)

    def test_shake_is_applied_exactly_once_per_frame(self):
        calls = {"stage": 0, "offset": 0}
        orig_stage = self.r._apply_world_shake
        real_offset = ScreenShake.offset

        def stage(flash=0.0):
            calls["stage"] += 1
            return orig_stage(flash)

        def offset(shake):
            calls["offset"] += 1
            return real_offset(shake)

        self.r._apply_world_shake = stage
        self.r.shake.add(7.0, 0.72)
        self.r.shake.update(1 / 60.0)
        ScreenShake.offset = offset
        try:
            self.r.render_frame(self.world, self.player, [], [], [], 0.0)
        finally:
            ScreenShake.offset = real_offset
        self.assertEqual(calls["stage"], 1)
        self.assertEqual(calls["offset"], 1)

    def test_screen_space_overlay_is_not_shaken(self):
        """Anything drawn after the world stage (debug overlay here, then
        the HUD/menus drawn by the caller) stays at fixed screen coords."""
        marker = pygame.Rect(100, 100, 24, 24)

        def fake_debug():
            self.screen.fill((255, 0, 255), marker)

        self.r._draw_debug = fake_debug
        self.r.show_debug = True
        for off in [(5, -3), (-6, 4), (0, 0)]:
            with self.subTest(offset=off):
                img = self._frame(offset=off)
                inside = img[marker.x:marker.right, marker.y:marker.bottom]
                self.assertTrue((inside == (255, 0, 255)).all())
                # and it is not smeared one pixel beyond the marker
                self.assertFalse(
                    (img[marker.right, marker.y:marker.bottom]
                     == (255, 0, 255)).all())

    def test_view_returns_exactly_after_a_thunderclap(self):
        base = self._frame()
        self.r.shake.enabled = True
        self.r.shake.add(7.0, 0.72)
        moved = 0
        for _ in range(90):
            self.r.shake.update(1 / 60.0)
            img = self._frame()
            if self.r.last_shake_offset != (0, 0):
                moved += 1
        self.assertGreater(moved, 10)
        self.assertEqual(self.r.last_shake_offset, (0, 0))
        self.assertTrue((img == base).all(),
                        "view did not return exactly to its original frame")

    def test_disabled_vs_enabled(self):
        base = self._frame()
        # disabled: the clap changes nothing at all
        self.r.shake.enabled = False
        self.r.shake.add(7.0, 0.72)
        for _ in range(45):
            self.r.shake.update(1 / 60.0)
            self.assertTrue((self._frame() == base).all())
            self.assertEqual(self.r.last_shake_offset, (0, 0))
        # enabled: the world visibly moves, rigidly, then settles
        self.r.shake.enabled = True
        self.r.shake.add(7.0, 0.72)
        differed = False
        for _ in range(90):
            self.r.shake.update(1 / 60.0)
            img = self._frame()
            off = self.r.last_shake_offset
            self.assertEqual(self._rigid_mismatch(base, img, *off), 0)
            differed |= not (img == base).all()
        self.assertTrue(differed)
        self.assertTrue((img == base).all())

    def test_storm_with_rain_lightning_and_shake_renders(self):
        """Full thunderstorm path (rain + bolt + flash + shake) still runs."""
        w = self.r.weather
        w.state = w.target_state = "heavy_rain"
        w.rain_amount = 1.0
        w._lightning_timer = 0.0
        ev = self.r.tick_weather(1 / 60.0, self.world)
        self.assertEqual(ev, "lightning")
        self.assertGreater(w.lightning, 0.0)
        self.assertIsNotNone(self.r._lightning_strike)
        shaken = False
        for _ in range(60):
            self.r.tick_weather(1 / 60.0, self.world)
            self.r.render_frame(self.world, self.player, [], [], [],
                                1 / 60.0)
            shaken |= self.r.last_shake_offset != (0, 0)
        self.assertTrue(shaken)
        self.assertGreater(len(self.r._rain), 0)

    def test_object_renderers_hold_no_shake_logic(self):
        """Guard against per-object shake offsets creeping back in."""
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        for folder in ("render",):
            d = os.path.join(root, folder)
            for name in os.listdir(d):
                if name.endswith(".py"):
                    with open(os.path.join(d, name), encoding="utf-8") as fh:
                        self.assertNotIn("shake", fh.read().lower(), name)


if __name__ == "__main__":
    unittest.main()
