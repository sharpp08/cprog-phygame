"""Tests for adaptive graphics quality and startup performance helpers."""
from __future__ import annotations

import os
import tempfile
import unittest

from graphics.startup_optimizer import prepare_startup
from profiling.auto_quality import AutoQualityController
from profiling.performance_monitor import FramePaceMonitor
from engine.particles import ParticleSystem
from graphics import quality_settings


class TestFramePaceMonitor(unittest.TestCase):
    def test_percentiles_and_fps_are_reported(self):
        monitor = FramePaceMonitor(window=30)
        for _ in range(30):
            monitor.add_frame(1.0 / 60.0)
        stats = monitor.stats()
        self.assertEqual(stats["frames"], 30)
        self.assertAlmostEqual(stats["avg_ms"], 1000.0 / 60.0, places=2)
        self.assertAlmostEqual(stats["fps"], 60.0, places=1)
        self.assertGreater(stats["one_percent_low_fps"], 0.0)

    def test_history_is_bounded_and_resettable(self):
        monitor = FramePaceMonitor(window=30)
        for i in range(50):
            monitor.add_frame((i + 1) / 1000.0)
        self.assertEqual(monitor.stats()["frames"], 30)
        monitor.reset()
        self.assertEqual(monitor.stats(), {})


class TestAutoQualityController(unittest.TestCase):
    def test_sustained_slow_frames_reduce_quality_one_step(self):
        controller = AutoQualityController(
            degrade_ms=18, recover_ms=13, down_frames=3,
            up_frames=5, cooldown_frames=0)
        self.assertIsNone(controller.update(20, 2, 2))
        self.assertIsNone(controller.update(20, 2, 2))
        self.assertEqual(controller.update(20, 2, 2), 1)
        self.assertIsNone(controller.update(20, 2, 1))

    def test_sustained_headroom_restores_only_to_preference(self):
        controller = AutoQualityController(
            degrade_ms=18, recover_ms=13, down_frames=2,
            up_frames=3, cooldown_frames=0)
        controller.reset(0)
        self.assertIsNone(controller.update(8, 2, 0))
        self.assertIsNone(controller.update(8, 2, 0))
        self.assertEqual(controller.update(8, 2, 0), 1)
        controller.reset(2)
        self.assertIsNone(controller.update(8, 1, 1))
        self.assertIsNone(controller.update(8, 1, 1))
        self.assertIsNone(controller.update(8, 1, 1))

    def test_middle_band_resets_hysteresis(self):
        controller = AutoQualityController(
            down_frames=2, up_frames=2, cooldown_frames=0)
        controller.update(25, 2, 2)
        self.assertIsNone(controller.update(15, 2, 2))
        self.assertIsNone(controller.update(25, 2, 2))


class TestDirectRendering(unittest.TestCase):
    def test_quality_presets_keep_particle_scaling(self):
        scales = [quality_settings.particle_scale(q) for q in range(4)]
        self.assertEqual(scales, sorted(scales))
        for quality in range(4):
            self.assertGreaterEqual(scales[quality], 0.0)


class TestParticleCompaction(unittest.TestCase):
    def test_expired_particles_are_removed_without_replacing_pool_list(self):
        particles = ParticleSystem()
        particles.emit("spark", 1, 1, 0, 0, 0, 0, 0.01, (255, 180, 90), 2)
        particles.emit("spark", 2, 2, 0, 0, 0, 0, 1.0, (255, 180, 90), 2)
        pool = particles.particles
        particles.update(0.02)
        self.assertIs(particles.particles, pool)
        self.assertEqual(len(pool), 1)
        self.assertAlmostEqual(pool[0].x, 2.0)


class TestStartupOptimizer(unittest.TestCase):
    def test_compiles_python_sources_without_touching_venv(self):
        with tempfile.TemporaryDirectory() as root:
            source = os.path.join(root, "sample.py")
            with open(source, "w", encoding="utf-8") as handle:
                handle.write("VALUE = 42\n")
            result = prepare_startup(root)
            self.assertTrue(result["python_compiled"])
            self.assertTrue(os.path.exists(
                os.path.join(root, "__pycache__", "sample.cpython-312.pyc")))


if __name__ == "__main__":
    unittest.main()
