"""Tests for timed supply replenishment in long survival runs."""
from __future__ import annotations

import unittest

from systems.world_manager import WorldManager


class FakeGrid:
    @staticmethod
    def is_blocked(_x, _y):
        return False


class FakeWorld:
    W = 32
    H = 32

    @staticmethod
    def height_at(_x, _y):
        return 0.0


class FakeController:
    zombies = []


class FakePlayer:
    x = 16.0
    y = 16.0


class SupplyRespawnTests(unittest.TestCase):
    def make_manager(self):
        manager = object.__new__(WorldManager)
        manager.world = FakeWorld()
        manager.grid = FakeGrid()
        manager.controller = FakeController()
        manager.pickups = []
        manager._supply_respawn_timer = 0.0
        return manager

    def test_supply_respawns_when_timer_expires(self):
        manager = self.make_manager()
        self.assertTrue(manager.update_supply_respawn(0.1, FakePlayer()))
        self.assertEqual(len(manager.pickups), 1)
        self.assertIn(manager.pickups[0].ptype, {
            "ammo_pistol", "ammo_shotgun", "ammo_rifle", "food",
            "water", "battery", "medkit", "grenade"})
        self.assertGreater(manager._supply_respawn_timer, 0.0)

    def test_supply_respawn_respects_active_pickup_cap(self):
        manager = self.make_manager()
        # Existing pickups can be simple objects because only taken is read.
        from types import SimpleNamespace
        manager.pickups = [SimpleNamespace(taken=False) for _ in range(10)]
        self.assertFalse(manager.update_supply_respawn(0.1, FakePlayer()))
        self.assertEqual(len(manager.pickups), 10)
        self.assertEqual(manager._supply_respawn_timer, 35.0)

    def test_supply_spawn_never_uses_blocked_tiles(self):
        manager = self.make_manager()

        class BlockedGrid:
            @staticmethod
            def is_blocked(_x, _y):
                return True

        manager.grid = BlockedGrid()
        self.assertFalse(manager.update_supply_respawn(0.1, FakePlayer()))
        self.assertEqual(manager.pickups, [])
        self.assertEqual(manager._supply_respawn_timer, 20.0)


if __name__ == "__main__":
    unittest.main()
