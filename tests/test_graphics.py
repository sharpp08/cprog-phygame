"""Headless tests for lightweight Pygame rendering, weather, and particles."""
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
from graphics import quality_settings
from engine.screen_shake import ScreenShake
from systems.weather import Weather
from engine.particles import ParticleSystem
from systems.save_manager import SaveManager
from entities.player import Player
from entities.weapon import Weapon


class TestQualitySettings(unittest.TestCase):
    def test_four_quality_levels(self):
        self.assertEqual(len(config.QUALITY), 4)
        self.assertEqual(list(config.QUALITY),
                         ["low", "medium", "high", "ultra"])

    def test_presets_are_monotonic(self):
        p = [quality_settings.particle_scale(q) for q in range(4)]
        self.assertTrue(p[0] <= p[1] <= p[2] <= p[3])



class TestScreenShake(unittest.TestCase):
    def test_shake_decays_to_zero(self):
        s = ScreenShake()
        s.add(6.0, 0.5)
        for _ in range(120):
            s.update(1.0 / 60.0)
        self.assertEqual(s.offset(), (0, 0))

    def test_shake_is_active_immediately(self):
        s = ScreenShake()
        s.add(8.0, 1.0)
        s.update(1.0 / 60.0)
        dx, dy = s.offset()
        self.assertGreaterEqual(abs(dx) + abs(dy), 1)




class TestWeather(unittest.TestCase):
    def test_lightning_only_in_heavy_rain(self):
        w = Weather(seed=7)
        w.target_state = "heavy_rain"
        w.state = "heavy_rain"
        w._lightning_timer = 0.0
        w.lightning = 0.0
        events = [w.update(0.1) for _ in range(3)]
        self.assertEqual(events[0], "lightning")
        self.assertGreater(w.lightning, 0.0)

    def test_no_lightning_when_clear(self):
        w = Weather(seed=3)
        w.state = "clear"
        self.assertIsNone(w.update(0.5))
        self.assertEqual(w.rain_amount, 0.0)

    def test_rain_amount_eases_toward_target(self):
        w = Weather(seed=11)
        w.target_state = "heavy_rain"
        w._next_transition = 10_000.0  # no re-roll during the test
        for _ in range(4000):
            w.update(1.0 / 30.0)
        self.assertGreater(w.rain_amount, 0.95)
        self.assertEqual(w.rain_intensity(), 2)



class TestAmbientParticles(unittest.TestCase):
    def test_ambient_spawner_respects_pool(self):
        ps = ParticleSystem()
        ps.set_max(120)
        world = type("W", (), {"shrine": (10, 10), "W": 20, "H": 20})()
        ps.spawn_ambient(world, scale=1.0)
        kinds = {p.kind for p in ps.particles}
        self.assertIn("leaf", kinds)
        self.assertIn("dust", kinds)
        self.assertIn("ember", kinds)
        self.assertLessEqual(len(ps.particles), ps._max)

    def test_wind_drifts_leaves(self):
        ps = ParticleSystem()
        ps.set_wind(0.9)
        world = type("W", (), {"shrine": (5, 5), "W": 20, "H": 20})()
        ps.spawn_ambient(world)
        leaves = [p for p in ps.particles if p.kind == "leaf"]
        self.assertTrue(leaves)
        x0 = sum(p.x for p in leaves) / len(leaves)
        for _ in range(10):
            ps.update(1.0, world, wind=0.9)
        alive = [p for p in ps.particles if p.kind == "leaf"]
        if alive:
            x1 = sum(p.x for p in alive) / len(alive)
            self.assertGreater(x1, x0 - 0.5)


class TestRendererGraphicsIntegration(unittest.TestCase):
    def setUp(self):
        pygame.init()
        self.screen = pygame.display.set_mode(
            (config.WINDOW_W, config.WINDOW_H))
        from engine.asset_manager import AssetManager
        from engine.camera import Camera
        from engine.renderer import Renderer
        from world.map_generator import build_world
        self.world = build_world(seed=42)
        self.player = Player(21.0, 20.0)
        self.player.aim = (0.8, -0.3)
        cam = Camera(config.WINDOW_W, config.WINDOW_H,
                     zoom=config.CAM_DEFAULT_ZOOM)
        cam.set_target(self.player.x, self.player.y)
        cam.clamp(0, 0, self.world.W, self.world.H)
        assets = AssetManager()
        assets.build()
        self.renderer = Renderer(self.screen, cam, assets,
                                 ParticleSystem())

    def tearDown(self):
        pygame.quit()

    def test_every_character_model_has_an_eight_frame_run_cycle(self):
        self.assertEqual(len(self.renderer.assets.player_frames("run")), 8)
        for ztype in config.ZOMBIE_TYPES:
            with self.subTest(ztype=ztype):
                frames = self.renderer.assets.frames[f"zombie_{ztype}"]["run"]
                self.assertEqual(len(frames), 8)

    def test_run_cycles_use_distinct_cached_poses(self):
        player_frames = self.renderer.assets.player_frames("run")
        self.assertEqual(len({pygame.image.tostring(f, "RGBA")
                              for f in player_frames}), 8)
        for ztype in config.ZOMBIE_TYPES:
            with self.subTest(ztype=ztype):
                frames = self.renderer.assets.frames[f"zombie_{ztype}"]["run"]
                self.assertEqual(len({pygame.image.tostring(f, "RGBA")
                                      for f in frames}), 8)

    def test_crawler_run_pose_stays_lower_than_upright_zombies(self):
        frames = self.renderer.assets.frames
        crawler = frames["zombie_crawler"]["run"][0].get_bounding_rect()
        regular = frames["zombie_regular"]["run"][0].get_bounding_rect()
        self.assertGreater(crawler.top, regular.top)

    def test_renderer_owns_graphics_subsystems(self):
        r = self.renderer
        self.assertFalse(hasattr(r, "post"))
        self.assertTrue(hasattr(r, "shake"))
        self.assertTrue(hasattr(r, "weather"))

    def test_quality_switching_does_not_crash(self):
        for q in range(4):
            self.renderer._apply_quality(q)
            self.renderer.render_frame(self.world, self.player,
                                       [], [], [], 1 / 60.0)
        self.assertEqual(self.renderer.quality, 3)


    def test_damage_triggers_flash_and_shake(self):
        self.renderer._last_hp = 100.0
        self.player.hp = 70.0
        self.renderer.render_frame(self.world, self.player,
                                   [], [], [], 1 / 60.0)
        self.assertGreater(self.renderer._damage_flash, 0.0)

    def test_weather_tick_and_lightning_flash(self):
        w = self.renderer.weather
        w.target_state = "heavy_rain"
        w.state = "heavy_rain"
        w._lightning_timer = 0.0
        ev = self.renderer.tick_weather(0.1)
        self.assertEqual(ev, "lightning")
        self.assertGreater(self.renderer.weather.lightning, 0.0)

    def test_rain_rendering_does_not_crash(self):
        self.renderer.weather.rain_amount = 1.0
        self.renderer._apply_quality(1)
        self.renderer.render_frame(self.world, self.player,
                                   [], [], [], 1 / 60.0)
        self.assertGreater(len(self.renderer._rain), 0)

    def test_rain_drops_vary_in_speed_length_and_thickness(self):
        r = self.renderer
        r.weather.rain_amount = 1.0
        r._apply_quality(3)
        r.render_frame(self.world, self.player, [], [], [], 1 / 60.0)
        drops = r._rain
        self.assertGreater(len(drops), 100)
        self.assertGreater(len({round(d[3], 3) for d in drops}), 5)
        self.assertGreater(len({round(d[5], 3) for d in drops}), 5)
        self.assertGreater(len({d[6] for d in drops}), 1)

    def test_thunder_arrival_triggers_camera_shake(self):
        r = self.renderer
        r.shake._mag = r.shake._t = r.shake._decay = 0.0
        r.weather._thunder_queue = [[0.0, 0.9, 7.0, 0.0]]
        r.tick_weather(0.1, self.world, player=self.player)
        self.assertGreater(r.shake._mag, 0.0)

    def test_pond_rain_impact_creates_water_rings(self):
        r = self.renderer
        cx, cy = self.world.pond_center
        r.cam.set_target(cx, cy)
        r.cam.clamp(0, 0, self.world.W, self.world.H)
        r.weather.rain_amount = 1.0
        r._splashes.clear()
        # Force one drop to land on the pond this frame.
        r._rain = [[cx, cy, 0.02, 1.2, 0.9, 1.0, 1, 0.0]]
        r._draw_rain(1 / 60.0, self.world)
        self.assertTrue(r._splashes)
        self.assertTrue(any(splash[6] for splash in r._splashes))


class TestSettingsPersistence(unittest.TestCase):
    def test_graphics_settings_roundtrip(self):
        import tempfile
        sm = SaveManager(save_dir=tempfile.mkdtemp())
        player = Player(1.0, 1.0)
        player.weapons = [Weapon("pistol")]
        progression = type("P", (), {
            "phase": "explore", "state": "playing", "score": 5,
            "kills": 1, "time": 3.0, "wave": 0,
            "shrine_reached": False})()
        settings = {"master": 0.5, "music": 0.4, "sfx": 0.7,
                    "resolution": 0, "fullscreen": False, "quality": 3,
                    "zoom": 1.2}
        self.assertTrue(sm.save(player, progression, settings))
        data = sm.load()
        self.assertIsNotNone(data)
        self.assertEqual(data["settings"]["quality"], 3)
        os.remove(sm.path)


if __name__ == "__main__":
    unittest.main()

