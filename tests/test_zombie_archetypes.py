"""Tests for special zombie archetypes and damage profiles."""
import unittest

import config
from entities.zombie import Zombie


class TestZombieArchetypes(unittest.TestCase):
    def test_shrine_has_distinct_detection_and_alert_profile(self):
        shrine = Zombie(10.0, 10.0, "shrine")
        regular = Zombie(10.0, 10.0, "regular")
        self.assertGreater(shrine.detect, regular.detect)
        self.assertEqual(config.ZOMBIE_TYPES["shrine"]["label"], "Sacred Pond and Shrine")

    def test_chase_speed_accelerates_gradually(self):
        class OpenGrid:
            def move_circle(self, pos, delta, radius):
                return pos[0] + delta[0], pos[1] + delta[1]
        zombie = Zombie(2.0, 2.0, "regular")
        zombie.spawning = False
        zombie.state = "pursue"
        initial = zombie._speed_current
        zombie.apply_move(1.0, 0.0, 0.1, OpenGrid())
        self.assertGreater(zombie._speed_current, initial)
        self.assertLess(zombie._speed_current, zombie.speed)

    def test_all_infected_archetypes_enter_their_run_cycle_when_chasing(self):
        for ztype in config.ZOMBIE_TYPES:
            with self.subTest(ztype=ztype):
                zombie = Zombie(10.0, 10.0, ztype)
                zombie.spawning = False
                zombie.state = "pursue"
                zombie.moving = True
                zombie._actual_speed = zombie.speed
                zombie.update(1.0 / 60.0)
                self.assertEqual(zombie.anim_state, "run")

    def test_relay_has_a_distinct_stealth_profile(self):
        relay = Zombie(10.0, 10.0, "relay")
        regular = Zombie(10.0, 10.0, "regular")
        self.assertNotEqual(relay.speed, regular.speed)
        self.assertEqual(config.ZOMBIE_TYPES["relay"]["label"], "Relay Station")

    def test_bunker_is_stagger_immune_and_resilient(self):
        bunker = Zombie(10.0, 10.0, "bunker")
        before = bunker.hp
        bunker.on_hit(30.0, None)
        self.assertTrue(bunker.spec["stagger_immune"])
        self.assertEqual(bunker.stagger_timer, 0.0)

    def test_waterfall_prefers_water_speed(self):
        wf = Zombie(10.0, 10.0, "waterfall")
        self.assertEqual(wf.spec["water_speed_mult"], 1.25)


if __name__ == "__main__":
    unittest.main()
