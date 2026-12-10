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
from graphics.post_processing import PostPipeline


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


class TestShaderQualityPreservation(unittest.TestCase):
    def test_every_quality_preset_keeps_post_processing_pipeline_enabled(self):
        for quality in range(4):
            with self.subTest(quality=quality):
                self.assertTrue(quality_settings.specs_for(quality)["post_fx"])

    def test_low_quality_retains_restrained_cinematic_shader_effects(self):
        specs = quality_settings.specs_for(0)
        self.assertGreater(specs["grade"], 0.0)
        self.assertGreater(specs["vignette"], 0.0)
        self.assertGreater(specs["grain"], 0.0)

    def test_post_pipeline_stays_enabled_after_quality_and_resize_changes(self):
        pipeline = PostPipeline(320, 240, quality=0)
        self.assertTrue(pipeline.enabled)
        pipeline.resize(640, 360, quality=1)
        self.assertTrue(pipeline.enabled)
        pipeline.resize(800, 450, quality=3)
        self.assertTrue(pipeline.enabled)

    def test_explicit_post_state_is_preserved_across_resize(self):
        pipeline = PostPipeline(320, 240, quality=2, post_fx=False)
        self.assertFalse(pipeline.enabled)
        pipeline.resize(640, 360, quality=1)
        self.assertFalse(pipeline.enabled)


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
