"""Headless tests for the pond thunderstorm system.

The storm must stay layered on top of the existing weather: a pond visit
escalates rain, lightning always precedes its distance-delayed thunder, and
the renderer reacts to the clap (not the flash) with camera shake.
"""
from __future__ import annotations

import os
import sys
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config
from systems.weather import Weather
from world.map_generator import build_world


class _StubAudio:
    """Minimal audio facade recording thunder requests."""

    def __init__(self) -> None:
        self.thunder: list = []
        self.named: list = []

    def play(self, name: str) -> None:
        self.named.append(name)

    def play_thunder(self, distance: float, power: float,
                     pan: float = 0.0) -> None:
        self.thunder.append((distance, power, pan))


class TestPondStormWeather(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.world = build_world(seed=42)

    # ------------------------------------------------------------------
    def test_pond_proximity_holds_a_heavy_storm(self):
        w = Weather(seed=9)
        for _ in range(600):            # 20 s at 30 Hz
            w.update(1.0 / 30.0, near_pond=True)
        self.assertGreater(w.rain_amount, 0.9)
        self.assertEqual(w.target_state, "heavy_rain")
        self.assertEqual(w.state, "heavy_rain")

    def test_storm_hold_expires_after_leaving_the_pond(self):
        w = Weather(seed=9)
        for _ in range(300):
            w.update(1.0 / 30.0, near_pond=True)
        peak = w.rain_amount
        for _ in range(300):            # 10 s away: hold expires, storm eases
            w.update(1.0 / 30.0, near_pond=False)
        self.assertLess(w.rain_amount, peak)
        self.assertLessEqual(w._storm_hold, 0.0)

    def test_lightning_precedes_its_distance_delayed_thunder(self):
        audio = _StubAudio()
        w = Weather(seed=7)
        w.set_audio(audio)
        w.state = w.target_state = "heavy_rain"
        w._lightning_timer = 0.0
        flash_time = None
        thunder_time = None
        elapsed = 0.0
        for _ in range(200):
            elapsed += 0.1
            if w.update(0.1) == "lightning" and flash_time is None:
                flash_time = elapsed
            if w.consume_thunder() is not None and thunder_time is None:
                thunder_time = elapsed
            if flash_time is not None and thunder_time is not None:
                break
        self.assertIsNotNone(flash_time)
        self.assertIsNotNone(thunder_time)
        self.assertGreater(thunder_time, flash_time)
        self.assertEqual(len(audio.thunder), 1)
        distance, power, pan = audio.thunder[0]
        self.assertGreater(distance, 0.0)
        self.assertGreaterEqual(power, 0.28)
        self.assertLessEqual(power, 1.0)
        self.assertGreaterEqual(pan, -1.0)
        self.assertLessEqual(pan, 1.0)

    def test_strike_distance_and_delay_stay_in_believable_bands(self):
        w = Weather(seed=4)
        for _ in range(200):
            w._thunder_queue.clear()
            w._strike()
            delay, power, distance, pan = w._thunder_queue[0]
            with self.subTest(distance=distance):
                self.assertGreaterEqual(distance, 4.9)
                self.assertLessEqual(distance, 75.1)
                self.assertGreaterEqual(delay, 0.18)
                self.assertLessEqual(delay, config.STORM_THUNDER_MAX_DELAY)
                self.assertGreaterEqual(power, 0.28)
                self.assertLessEqual(power, 1.0)
                self.assertGreaterEqual(pan, -1.0)
                self.assertLessEqual(pan, 1.0)

    def test_world_reports_pond_influence(self):
        cx, cy = self.world.pond_center
        self.assertTrue(self.world.near_pond(
            cx, cy, config.STORM_POND_RADIUS))
        self.assertFalse(self.world.near_pond(
            cx + self.world.W * 0.5, cy, config.STORM_POND_RADIUS))

    def test_gust_envelope_drives_wind_effect(self):
        w = Weather(seed=2)
        w.rain_amount = 1.0
        w.gust = 0.8
        w.wind = 0.4
        self.assertAlmostEqual(w.wind_effect, 1.0, places=5)
        self.assertGreater(w.storm_intensity, 0.4)


if __name__ == "__main__":
    unittest.main()
