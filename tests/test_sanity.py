"""Tests for flashlight-driven sanity loss and recovery."""
import unittest

from systems.survival import SurvivalSystem


class TestSanitySystem(unittest.TestCase):
    def test_sanity_falls_when_flashlight_is_off(self):
        survival = SurvivalSystem()
        survival.flashlight_on = False

        for _ in range(20):
            survival.update(0.25, False)

        self.assertAlmostEqual(survival.sanity, 92.0)

    def test_sanity_recovers_when_flashlight_is_on(self):
        survival = SurvivalSystem()
        survival.sanity = 40.0
        survival.flashlight_on = True

        for _ in range(20):
            survival.update(0.25, False)

        self.assertAlmostEqual(survival.sanity, 45.0)

    def test_sanity_never_exceeds_its_maximum(self):
        survival = SurvivalSystem()
        survival.sanity = 99.5
        survival.flashlight_on = True

        for _ in range(20):
            survival.update(0.25, False)

        self.assertEqual(survival.sanity, 100.0)

    def test_sanity_never_falls_below_zero(self):
        survival = SurvivalSystem()
        survival.sanity = 0.5
        survival.flashlight_on = False

        for _ in range(20):
            survival.update(0.25, False)

        self.assertEqual(survival.sanity, 0.0)

    def test_sanity_does_not_recover_when_flashlight_battery_is_empty(self):
        survival = SurvivalSystem()
        survival.sanity = 40.0
        survival.flashlight_on = True
        survival.flashlight_battery = 0.0

        for _ in range(20):
            survival.update(0.25, False)

        self.assertLess(survival.sanity, 40.0)


if __name__ == "__main__":
    unittest.main()
