"""Headless checks for the procedural sound-effect library."""
import os
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

from engine.audio_manager import AudioManager

# Effects introduced or relied on by the overhaul. Missing keys are silent in
# release builds, so the test suite guards the synthesis table directly.
EXPECTED_SFX = (
    "shot_pistol", "reload", "footstep", "pickup", "ui",
    "inventory_open", "inventory_close", "item_select",
    "weapon_switch", "medkit_use", "battery_swap",
    "zombie_groan", "zombie_hit", "zombie_die", "zombie_scream",
    "zombie_emerge", "explosion", "attachment_install",
    "journal_open", "journal_close", "discovery", "level_up",
)


class ProceduralAudioTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.audio = AudioManager()
        cls.audio.init()

    def test_expected_effects_are_synthesised(self):
        if not self.audio._ready:
            self.skipTest("audio mixer unavailable in this environment")
        missing = [name for name in EXPECTED_SFX
                   if name not in self.audio.sfx]
        self.assertEqual(missing, [])
        for name in EXPECTED_SFX:
            self.assertIsNotNone(self.audio.sfx[name], name)

    def test_playing_unknown_effect_is_silent_and_safe(self):
        self.audio.play("not_a_real_sound")


if __name__ == "__main__":
    unittest.main()
