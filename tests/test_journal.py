"""Journal discovery, bestiary and persistence tests."""
from __future__ import annotations

import unittest
from types import SimpleNamespace

from systems.journal import Journal, landmark_distance
from world.map_generator import build_world


class JournalTests(unittest.TestCase):
    def setUp(self):
        self.world = build_world(seed=1234)
        self.journal = Journal()
        self.journal.bind_world(self.world)

    def test_world_exposes_four_landmarks(self):
        self.assertEqual(len(self.world.landmarks), 4)
        self.assertEqual(self.journal.total_landmarks, 4)
        names = {record["name"] for record in self.world.landmarks}
        self.assertEqual(names, {"Ranger Cabin", "Survey Camp",
                                 "Relay Station", "Flooded Bunker"})

    def test_nearby_landmark_is_discovered_once(self):
        record = self.world.landmarks[0]
        player = SimpleNamespace(x=record["x"] + 1.0, y=record["y"])
        found = self.journal.update(0.0, player, self.world)
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["id"], record["id"])
        self.assertIn(record["id"], self.journal.discovered)
        # A second scan must not re-announce the same site.
        self.assertEqual(self.journal.update(0.0, player, self.world), [])

    def test_scan_interval_limits_checks(self):
        record = self.world.landmarks[0]
        player = SimpleNamespace(x=record["x"], y=record["y"])
        self.journal._scan_timer = Journal.SCAN_INTERVAL
        # The cooldown prevents a scan on the next frame.
        self.assertEqual(self.journal.update(0.01, player, self.world), [])
        self.assertEqual(
            len(self.journal.update(Journal.SCAN_INTERVAL, player, self.world)),
            1)

    def test_kills_record_bestiary_entries(self):
        zombie = SimpleNamespace(ztype="shrine")
        self.journal.record_kill(zombie)
        self.journal.record_kill(zombie)
        self.assertEqual(self.journal.kills["shrine"], 2)
        rows = {title: count for title, _text, count
                in self.journal.bestiary_records()}
        self.assertEqual(rows["Sacred Pond and Shrine"], 2)
        self.assertTrue(any("Sacred Pond and Shrine" in note
                            for note in self.journal.notes))

    def test_wave_notes_only_start_at_wave_two(self):
        self.journal.record_wave(1)
        self.assertFalse(any("wave" in note.lower()
                             for note in self.journal.notes))
        self.journal.record_wave(3)
        self.assertTrue(any("wave 3" in note.lower()
                            for note in self.journal.notes))

    def test_json_round_trip_preserves_progress(self):
        record = self.world.landmarks[0]
        player = SimpleNamespace(x=record["x"], y=record["y"])
        self.journal.update(0.0, player, self.world)
        self.journal.record_kill(SimpleNamespace(ztype="fast"))
        self.journal.add_note("A handmade note.")

        restored = Journal.from_dict(self.journal.to_dict())
        restored.bind_world(self.world)
        self.assertEqual(restored.discovered, self.journal.discovered)
        self.assertEqual(restored.kills, self.journal.kills)
        self.assertEqual(restored.notes, self.journal.notes)

    def test_unknown_saved_data_is_dropped_safely(self):
        journal = Journal.from_dict({"discovered": ["bogus", 42],
                                     "kills": {"regular": "lots", "fast": 3},
                                     "notes": ["kept", None, "  "]})
        self.assertEqual(journal.discovered, {"bogus", "42"})
        self.assertEqual(journal.kills.get("fast"), 3)
        self.assertNotIn("regular", journal.kills)
        self.assertEqual(journal.notes, ["kept"])

    def test_landmark_distance_helper(self):
        record = {"x": 10.0, "y": 14.0}
        player = SimpleNamespace(x=7.0, y=10.0)
        self.assertAlmostEqual(landmark_distance(player, record), 5.0)


if __name__ == "__main__":
    unittest.main()
