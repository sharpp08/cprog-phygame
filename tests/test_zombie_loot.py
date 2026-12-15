"""Tests for weighted zombie loot drops."""
import unittest

from systems.inventory import roll_zombie_loot


class FakeRandom:
    def __init__(self, chance_roll, selected):
        self.chance_roll = chance_roll
        self.selected = selected

    def random(self):
        return self.chance_roll

    def choices(self, population, weights, k):
        self.population = population
        self.weights = weights
        self.k = k
        return [self.selected]


class ZombieLootTests(unittest.TestCase):
    def test_no_drop_when_chance_roll_exceeds_threshold(self):
        rng = FakeRandom(0.9, "battery")
        self.assertIsNone(roll_zombie_loot("pistol", rng))

    def test_can_drop_battery(self):
        self.assertEqual(
            roll_zombie_loot("pistol", FakeRandom(0.1, "battery")),
            "battery",
        )

    def test_can_drop_medkit(self):
        self.assertEqual(
            roll_zombie_loot("pistol", FakeRandom(0.1, "medkit")),
            "medkit",
        )

    def test_ammo_matches_equipped_weapon(self):
        self.assertEqual(
            roll_zombie_loot("shotgun", FakeRandom(0.1, "ammo_shotgun")),
            "ammo_shotgun",
        )

    def test_drop_chance_can_be_disabled(self):
        self.assertIsNone(
            roll_zombie_loot("rifle", FakeRandom(0.0, "ammo_rifle"), 0.0)
        )


if __name__ == "__main__":
    unittest.main()
