"""Tests for radar coordinate mapping and threat rendering."""
import os
import unittest
from types import SimpleNamespace

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame

import config
from ui.radar import Radar


class RadarCoordinateTests(unittest.TestCase):
    def test_world_origin_maps_to_radar_origin(self):
        rect = pygame.Rect(10, 20, 100, 80)
        self.assertEqual(Radar.world_to_radar(0, 0, 96, 96, rect), (10, 20))

    def test_world_max_maps_to_radar_max(self):
        rect = pygame.Rect(10, 20, 100, 80)
        self.assertEqual(Radar.world_to_radar(95, 95, 96, 96, rect), (109, 99))

    def test_coordinates_are_clamped(self):
        rect = pygame.Rect(10, 20, 100, 80)
        self.assertEqual(Radar.world_to_radar(-5, 200, 96, 96, rect), (10, 99))


class RadarDrawTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        cls.screen = pygame.display.set_mode((640, 480))

    def make_world(self):
        return SimpleNamespace(
            W=96, H=96,
            tiles=[[config.T_GRASS] * 96 for _ in range(96)],
            landmarks=[{"id": "ranger_cabin", "kind": "cabin",
                        "name": "Ranger Cabin", "x": 12.0, "y": 12.0}],
        )

    def test_draw_renders_landmarks_and_threat_pings(self):
        radar = Radar(640, 480)
        world = self.make_world()
        player = SimpleNamespace(x=48.0, y=48.0)
        journal = SimpleNamespace(discovered={"ranger_cabin"})
        enemy = SimpleNamespace(x=49.5, y=48.0, alive=True, spawning=False,
                                state="pursue", detect=10.0)
        self.screen.fill((0, 0, 0))
        radar.draw(self.screen, world, player, [enemy], journal=journal)
        # The radar panel must now contain rendered content.
        panel = pygame.Rect(640 - radar.size - radar.margin,
                            480 - radar.size - radar.margin,
                            radar.size, radar.size)
        region = self.screen.subsurface(panel)
        colors = pygame.surfarray.array3d(region)
        self.assertGreater(int((colors != 0).any(axis=2).sum()), 100)

    def test_draw_accepts_journal_without_landmarks(self):
        radar = Radar(640, 480)
        world = SimpleNamespace(
            W=32, H=32,
            tiles=[[config.T_GRASS] * 32 for _ in range(32)],
            landmarks=[], start=(2, 2), ruin=(10, 10),
            waterfall=(20, 20), shrine=(30, 30))
        player = SimpleNamespace(x=16.0, y=16.0)
        self.screen.fill((0, 0, 0))
        radar.draw(self.screen, world, player, [], journal=None)


if __name__ == "__main__":
    unittest.main()
