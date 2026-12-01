"""Tests for radar coordinate mapping."""
import unittest
import pygame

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


if __name__ == "__main__":
    unittest.main()
