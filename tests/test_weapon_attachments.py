"""Regression tests for persisted field weapon attachments."""
import unittest

from entities.weapon import Weapon


class WeaponAttachmentTests(unittest.TestCase):
    def test_scope_reduces_spread(self):
        weapon = Weapon("pistol")
        base = weapon.try_fire()["spread"]
        scoped = Weapon("pistol")
        self.assertTrue(scoped.install_attachment("scope"))
        self.assertLess(scoped.try_fire()["spread"], base)

    def test_extended_magazine_increases_capacity_once(self):
        weapon = Weapon("pistol")
        original = weapon.mag_size
        self.assertTrue(weapon.install_attachment("extended_mag"))
        self.assertEqual(weapon.mag_size, int(round(original * 1.5)))
        self.assertFalse(weapon.install_attachment("extended_mag"))

    def test_suppressor_reduces_noise_signature(self):
        weapon = Weapon("rifle")
        self.assertEqual(weapon.noise_multiplier, 1.0)
        weapon.install_attachment("suppressor")
        self.assertLess(weapon.noise_multiplier, 1.0)

    def test_attachments_survive_save_round_trip(self):
        weapon = Weapon("shotgun")
        weapon.install_attachment("scope")
        weapon.install_attachment("extended_mag")
        restored = Weapon.from_dict(weapon.to_dict())
        self.assertEqual(restored.attachments, weapon.attachments)
        self.assertEqual(restored.mag_size, weapon.mag_size)

    def test_unknown_attachment_is_rejected(self):
        self.assertFalse(Weapon("pistol").install_attachment("rocket_launcher"))


if __name__ == "__main__":
    unittest.main()
