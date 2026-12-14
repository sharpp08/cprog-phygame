"""Regression tests for the flashlight-holding arm layer."""
import os
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame

from engine.asset_manager import AssetManager
from entities.player import Player
from render.character import CharacterRenderer
from render.flashlight_arm import (PITCHES, SUPPORTED_STATES, aim_facing,
                                   aim_pitch)

# World-space aim vectors that point screen-right and screen-left.
AIM_RIGHT = (0.707, -0.707)
AIM_LEFT = (-0.707, 0.707)


class FakeCamera:
    zoom = 1.0

    def iso_to_screen(self, x, y, z=0.0):
        return 60, 80


class FakeRenderer:
    def __init__(self, assets):
        self.assets = assets
        self.cam = FakeCamera()
        self.screen = pygame.Surface((120, 120), pygame.SRCALPHA)
        self._scaled_cache, self._flip_cache = {}, {}
        self._shadow_cache, self._flashes = {}, {}


def pixels(surface):
    return pygame.image.tobytes(surface, "RGBA")


class TestFlashlightArm(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        pygame.display.set_mode((1, 1))
        cls.assets = AssetManager()
        cls.assets.build()

    def render(self, state="idle", on=True, aim=AIM_RIGHT, index=0,
               shooting=0.0, reloading=False, crouching=False):
        player = Player(1.0, 1.0)
        player.flashlight_on = on
        player.aim = aim
        player.facing = aim_facing(aim, 1.0)
        player.anim_state = player.prev_anim_state = state
        player.frame_index = index
        player.anim_blend = 1.0
        player._shoot_flash = shooting
        player.weapon.reloading = reloading
        player.crouching = crouching
        renderer = FakeRenderer(self.assets)
        CharacterRenderer(renderer).draw_player(player)
        return renderer.screen

    def test_layer_only_appears_when_flashlight_is_on(self):
        for state in ("idle", "walk", "run", "crouch_idle"):
            with self.subTest(state=state):
                self.assertNotEqual(pixels(self.render(state, on=True)),
                                    pixels(self.render(state, on=False)))

    def test_player_without_flag_renders_as_flashlight_off(self):
        player = Player(1.0, 1.0)
        self.assertFalse(getattr(player, "flashlight_on", False))

    def test_every_supported_frame_keeps_arm_attached_and_on_canvas(self):
        for state in sorted(SUPPORTED_STATES):
            for index in range(len(self.assets.player_frames(state))):
                for pitch in PITCHES:
                    with self.subTest(state=state, index=index, pitch=pitch):
                        body, arm = self.assets.flashlight_layers(
                            state, index, pitch)
                        self.assertEqual(body.get_size(), arm.get_size())
                        bounds = arm.get_bounding_rect()
                        self.assertLess(bounds.right, arm.get_width())
                        near = pygame.mask.from_surface(body).convolve(
                            pygame.mask.Mask((3, 3), fill=True))
                        self.assertGreater(near.overlap_area(
                            pygame.mask.from_surface(arm), (1, 1)), 0)

    def test_source_frames_are_not_modified(self):
        states = sorted(SUPPORTED_STATES)
        before = [pixels(f) for s in states for f in self.assets.player_frames(s)]
        for state in states:
            for index in range(len(self.assets.player_frames(state))):
                self.assets.flashlight_layers(state, index, 0)
        after = [pixels(f) for s in states for f in self.assets.player_frames(s)]
        self.assertEqual(before, after)

    def test_layers_are_cached(self):
        first = self.assets.flashlight_layers("run", 2, 20)
        second = self.assets.flashlight_layers("run", 10, 20)
        self.assertIs(first[0], second[0])
        self.assertIs(first[1], second[1])

    def test_left_facing_is_a_mirror_of_right_facing(self):
        right = self.render(aim=AIM_RIGHT)
        left = self.render(aim=AIM_LEFT)
        mirrored = pygame.transform.flip(right, True, False)
        self.assertEqual(mirrored.get_bounding_rect().size,
                         left.get_bounding_rect().size)
        self.assertGreater(right.get_bounding_rect().right - 60,
                           60 - right.get_bounding_rect().left)
        self.assertGreater(60 - left.get_bounding_rect().left,
                           left.get_bounding_rect().right - 60)

    def test_facing_and_pitch_follow_the_screen_space_beam(self):
        # World x is positive here, but the beam points screen-left.
        self.assertEqual(aim_facing((0.45, 0.89), 1.0), -1.0)
        self.assertEqual(aim_facing((0.7, 0.7), -1.0), -1.0)
        self.assertEqual(aim_pitch(AIM_RIGHT), 0)
        self.assertEqual(aim_pitch((-0.707, -0.707)), PITCHES[0])
        self.assertEqual(aim_pitch((0.707, 0.707)), PITCHES[-1])

    def test_crouching_lowers_the_arm(self):
        standing = self.assets.flashlight_layers("idle", 0, 0)[1]
        crouched = self.assets.flashlight_layers("crouch_idle", 0, 0)[1]
        self.assertGreater(crouched.get_bounding_rect().top,
                           standing.get_bounding_rect().top + 8)

    def test_firing_and_reloading_art_is_untouched(self):
        for kwargs in ({"state": "shoot", "shooting": 0.18},
                       {"state": "reload", "reloading": True}):
            with self.subTest(**kwargs):
                self.assertEqual(pixels(self.render(on=True, **kwargs)),
                                 pixels(self.render(on=False, **kwargs)))


if __name__ == "__main__":
    unittest.main()
