"""Settings-menu tests for graphics quality presets."""
from __future__ import annotations

import os
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame

from ui.settings_menu import SettingsMenu


class TestGraphicsPresetSelection(unittest.TestCase):
    def setUp(self):
        pygame.init()
        pygame.display.set_mode((1280, 720))
        self.settings = {
            "master": 0.8, "music": 0.6, "sfx": 0.8,
            "zoom": 1.15, "resolution": 1, "fullscreen": False,
            "quality": 2, "post_fx": None, "auto_quality": True,
        }
        self.menu = SettingsMenu(1280, 720, self.settings)

    def tearDown(self):
        pygame.quit()

    def click_graphics(self):
        rect = self.menu.q_button.rect
        event = pygame.event.Event(
            pygame.MOUSEBUTTONDOWN,
            {"button": 1, "pos": rect.center})
        self.menu.handle(event)

    def test_auto_is_a_real_graphics_preset(self):
        self.assertIn("AUTO", self.menu.q_button.label)
        self.click_graphics()
        self.assertFalse(self.settings["auto_quality"])
        self.assertEqual(self.settings["quality"], 0)
        self.assertIn("LOW", self.menu.q_button.label)

    def test_cycle_includes_all_fixed_presets_and_auto(self):
        self.click_graphics()  # Auto -> Low
        self.click_graphics()  # Low -> Medium
        self.assertEqual(self.settings["quality"], 1)
        self.click_graphics()  # Medium -> High
        self.assertEqual(self.settings["quality"], 2)
        self.click_graphics()  # High -> Ultra
        self.assertEqual(self.settings["quality"], 3)
        self.click_graphics()  # Ultra -> Auto
        self.assertTrue(self.settings["auto_quality"])
        self.assertIn("AUTO", self.menu.q_button.label)


if __name__ == "__main__":
    unittest.main()
