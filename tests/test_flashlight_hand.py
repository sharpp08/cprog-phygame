"""The torch arm is a layer that must not disturb other player animations."""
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
from engine.asset_manager import AssetManager
from engine.camera import Camera
from engine.particles import ParticleSystem
from engine.renderer import Renderer
from entities.player import Player
from render.flashlight_hand import STATES, FlashlightHand


def _bytes(surface):
    return pygame.image.tobytes(surface, "RGBA")


class TestFlashlightHand(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        cls.screen = pygame.display.set_mode(
            (config.WINDOW_W, config.WINDOW_H))
        cls.assets = AssetManager()
        cls.assets.build()

    @classmethod
    def tearDownClass(cls):
        pygame.quit()

    def _draw(self, on, **state):
        """Draw the player once the arm has had time to settle."""
        cam = Camera(config.WINDOW_W, config.WINDOW_H)
        cam.set_target(20.0, 20.0)
        renderer = Renderer(self.screen, cam, self.assets, ParticleSystem())
        player = Player(20.0, 20.0)
        player.flashlight_on = on
        for name, value in state.items():
            setattr(player, name, value)
        for frame in range(30):
            renderer.time = frame / 60.0
            self.screen.fill((0, 0, 0))
            renderer.character_renderer.draw_player(player)
        return _bytes(self.screen)

    def test_torch_arm_appears_only_with_the_light_on(self):
        for state in ("idle", "walk", "run", "crouch_idle"):
            pose = dict(anim_state=state, crouching=state.startswith("crouch"))
            self.assertNotEqual(self._draw(True, **pose),
                                self._draw(False, **pose), state)

    def test_two_handed_and_death_frames_are_untouched(self):
        for pose in (dict(_shoot_flash=0.2), dict(anim_state="dead")):
            self.assertEqual(self._draw(True, **pose),
                             self._draw(False, **pose), pose)

    def test_raise_is_gradual_and_resets_after_an_action(self):
        hand = FlashlightHand()
        hand.update(0.0, True, False)
        hand.update(1 / 60, True, False)
        self.assertTrue(0.0 < hand.lift < 0.5)
        for frame in range(2, 30):
            hand.update(frame / 60, True, False)
        self.assertEqual(hand.lift, 1.0)
        hand.update(1.0, True, True)
        self.assertEqual(hand.lift, 0.0)

    def test_source_frames_are_never_modified(self):
        hand = FlashlightHand()
        hand.lift = 1.0
        for state in STATES:
            frames = self.assets.player_frames(state)
            before = [_bytes(f) for f in frames]
            for index in range(len(frames)):
                hand.frame(frames, state, index, (1.0, -1.0), 1, 1.15)
            self.assertEqual([_bytes(f) for f in frames], before, state)

    def test_body_faces_the_side_the_beam_points_on_screen(self):
        player = Player(20.0, 20.0)
        player.set_aim(-0.5, -0.9)          # up and to the right on screen
        self.assertEqual(player._facing_target, 1.0)


if __name__ == "__main__":
    unittest.main()
