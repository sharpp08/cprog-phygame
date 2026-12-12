"""Reachability, footprint and loot tests for the four landmark sites."""
from __future__ import annotations

import unittest

import config
from systems.navigation import Navigation
from world.map_generator import build_world

EXPECTED_ATTACHMENTS = {
    "ranger_cabin": "attachment_scope",
    "survey_camp": "attachment_reinforced_spring",
    "relay_station": "attachment_suppressor",
    "military_bunker": "attachment_extended_mag",
}


class LandmarkSiteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.world = build_world(seed=1234)
        cls.nav = Navigation(cls.world.grid, cls.world.W, cls.world.H)

    def test_all_landmark_footprints_are_solid(self):
        for record in self.world.landmarks:
            lx, ly = int(record["x"]) - 1, int(record["y"]) - 1
            for ox in range(2):
                for oy in range(2):
                    tx, ty = lx + ox, ly + oy
                    self.assertEqual(self.world.blocks[ty][tx],
                                     config.BLOCK_SOLID,
                                     f"{record['id']} footprint is walkable "
                                     f"at {(tx, ty)}")

    def test_every_landmark_deploys_its_attachment_cache(self):
        loot_types = [ptype for _x, _y, ptype in self.world.loot]
        for landmark_id, ptype in EXPECTED_ATTACHMENTS.items():
            self.assertIn(ptype, loot_types,
                          f"{landmark_id} is missing {ptype}")

    def test_landmark_edges_are_reachable_from_start(self):
        for record in self.world.landmarks:
            lx, ly = int(record["x"]) - 1, int(record["y"]) - 1
            candidates = [
                (lx - 1, ly), (lx + 2, ly), (lx, ly - 1), (lx, ly + 2),
                (lx - 1, ly + 1), (lx + 2, ly + 1),
                (lx, ly - 1), (lx + 1, ly + 2),
            ]
            reached = False
            for tx, ty in candidates:
                if not (0 <= tx < self.world.W and 0 <= ty < self.world.H):
                    continue
                if self.world.grid.is_blocked(tx, ty):
                    continue
                path = self.nav.a_star(self.world.start, (tx, ty))
                if path:
                    reached = True
                    break
            self.assertTrue(reached,
                            f"{record['id']} has no reachable approach tile")

    def test_landmark_records_include_lore(self):
        for record in self.world.landmarks:
            self.assertIn("id", record)
            self.assertIn("kind", record)
            self.assertTrue(record.get("lore"))
            self.assertGreater(record["x"], 0)
            self.assertGreater(record["y"], 0)


if __name__ == "__main__":
    unittest.main()
