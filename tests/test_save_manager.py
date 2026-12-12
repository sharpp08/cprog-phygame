"""Regression tests for safe, portable save-game persistence."""
import json

import config
import tempfile
import unittest
from types import SimpleNamespace

from systems.save_manager import SaveManager, SAVE_VERSION


class SaveManagerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.manager = SaveManager(self.temp.name)
        self.player = SimpleNamespace(to_dict=lambda: {
            "x": 4.5, "y": 8.25, "hp": 80, "weapons": []})
        self.progression = SimpleNamespace(
            phase="explore", state="playing", score=10, kills=1,
            time=12.5, wave=0, shrine_reached=False)
        self.settings = {"master": 0.8}

    def tearDown(self):
        self.temp.cleanup()

    def test_round_trip_creates_resumable_save(self):
        self.assertTrue(self.manager.save(
            self.player, self.progression, self.settings))
        data = self.manager.load()
        self.assertIsNotNone(data)
        self.assertEqual(data["player"]["hp"], 80)
        self.assertEqual(data["settings"]["master"], 0.8)
        self.assertEqual(data["world"]["width"], config.MAP_W)
        self.assertEqual(data["world"]["height"], config.MAP_H)

    def test_corrupt_save_is_rejected(self):
        with open(self.manager.path, "w", encoding="utf-8") as handle:
            handle.write("{broken")
        self.assertIsNone(self.manager.load())

    def test_dead_player_save_is_not_resumable(self):
        dead = SimpleNamespace(to_dict=lambda: {
            "x": 4, "y": 8, "hp": 0, "weapons": []})
        self.assertTrue(self.manager.save(dead, self.progression, self.settings))
        self.assertIsNone(self.manager.load())

    def test_invalid_nested_shapes_are_rejected(self):
        with open(self.manager.path, "w", encoding="utf-8") as handle:
            json.dump({"version": SAVE_VERSION, "player": [],
                       "progression": {}}, handle)
        self.assertIsNone(self.manager.load())

    def test_run_records_persist_personal_bests(self):
        run = SimpleNamespace(wave=12, score=3450, time=987.0, kills=83)
        records = self.manager.record_run(run)
        self.assertEqual(records["best_wave"], 12)
        self.assertEqual(records["best_score"], 3450)
        self.assertEqual(records["best_time"], 987.0)
        self.assertEqual(records["total_runs"], 1)
        self.assertEqual(records["total_kills"], 83)
        self.assertEqual(self.manager.load_records(), records)

    def test_run_records_keep_previous_personal_bests(self):
        self.manager.record_run(SimpleNamespace(
            wave=12, score=3450, time=987.0, kills=83))
        records = self.manager.record_run(SimpleNamespace(
            wave=4, score=500, time=100.0, kills=7))
        self.assertEqual(records["best_wave"], 12)
        self.assertEqual(records["best_score"], 3450)
        self.assertEqual(records["best_time"], 987.0)
        self.assertEqual(records["total_runs"], 2)
        self.assertEqual(records["total_kills"], 90)

    def test_journal_and_survivor_level_persist(self):
        self.progression.level = 3
        self.progression.xp = 12
        self.progression.xp_to_next = 74
        self.progression.perks = {"vitality": 2}
        journal = SimpleNamespace(to_dict=lambda: {
            "discovered": ["ranger_cabin"],
            "kills": {"fast": 2},
            "notes": ["Found the cabin."],
        })
        self.assertTrue(self.manager.save(
            self.player, self.progression, self.settings, journal=journal))
        data = self.manager.load()
        self.assertIsNotNone(data)
        self.assertEqual(data["progression"]["level"], 3)
        self.assertEqual(data["progression"]["xp"], 12)
        self.assertEqual(data["progression"]["xp_to_next"], 74)
        self.assertEqual(data["progression"]["perks"], {"vitality": 2})
        self.assertEqual(data["journal"]["discovered"], ["ranger_cabin"])
        self.assertEqual(data["journal"]["kills"], {"fast": 2})

    def test_malformed_progression_fields_are_clamped(self):
        self.progression.level = 0
        self.progression.xp = -4
        self.progression.xp_to_next = 0
        self.progression.perks = {"vitality": -2, "bogus": 4}
        self.assertTrue(self.manager.save(
            self.player, self.progression, self.settings))
        data = self.manager.load()
        self.assertEqual(data["progression"]["level"], 1)
        self.assertEqual(data["progression"]["xp"], 0)
        self.assertEqual(data["progression"]["xp_to_next"], 1)
        self.assertNotIn("bogus", data["progression"]["perks"])
        self.assertEqual(data["progression"]["perks"]["vitality"], 0)

    def test_corrupt_optional_fields_are_sanitized(self):
        raw = {
            "version": SAVE_VERSION,
            "player": {
                "x": 4, "y": 8, "hp": 70, "weapons": [],
                "max_hp": "lots", "damage_multiplier": "high",
                "speed_multiplier": None,
                "attachments": {"scope": "many", "bogus": 2,
                                "suppressor": 40},
            },
            "progression": {
                "score": "many", "kills": None, "time": "later",
                "wave": "soon", "level": "high", "xp": {},
                "xp_to_next": "never", "perks": "none",
            },
        }
        with open(self.manager.path, "w", encoding="utf-8") as handle:
            json.dump(raw, handle)
        data = self.manager.load()
        self.assertIsNotNone(data)
        self.assertEqual(data["player"]["max_hp"], config.PLAYER_MAX_HP)
        self.assertEqual(data["player"]["damage_multiplier"], 1.0)
        self.assertEqual(data["player"]["speed_multiplier"], 1.0)
        # Unparseable attachment counts are dropped; unknown ids too.
        self.assertEqual(data["player"]["attachments"],
                         {"suppressor": 9})
        self.assertEqual(data["progression"]["level"], 1)
        self.assertEqual(data["progression"]["wave"], 1)
        self.assertEqual(data["progression"]["xp_to_next"], 30)
        self.assertEqual(data["progression"]["perks"], {})

    def test_delete_is_idempotent(self):
        self.manager.delete()
        self.manager.delete()
        self.assertFalse(self.manager.has_save())


if __name__ == "__main__":
    unittest.main()