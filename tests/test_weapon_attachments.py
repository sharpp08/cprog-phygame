"""Regression tests for persisted field weapon attachments."""
import unittest

from entities.pickup import Pickup
from entities.player import Player
from entities.weapon import Weapon
from systems.inventory import apply_pickup
from systems.survival import SurvivalSystem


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

    def test_pickup_is_carried_then_installed_on_equipped_weapon(self):
        player = Player(5.0, 5.0)
        pickup = Pickup(5.0, 5.0, "attachment_scope")
        apply_pickup(player, pickup)
        self.assertTrue(pickup.taken)
        self.assertEqual(player.attachment_count(), 1)
        self.assertTrue(player.install_attachment("scope"))
        self.assertIn("scope", player.weapon.attachments)
        self.assertEqual(player.attachment_count(), 0)
        # The inventory is empty, so a second install must fail.
        self.assertFalse(player.install_attachment("scope"))

    def test_attachment_pickup_rejects_unknown_ids(self):
        player = Player(5.0, 5.0)
        self.assertFalse(player.add_attachment("rocket_launcher"))
        self.assertEqual(player.attachment_count(), 0)

    def test_craft_ammo_consumes_scrap(self):
        survival = SurvivalSystem()
        survival.scrap = 10
        weapon = Weapon("pistol")
        weapon.reserve = 0
        self.assertTrue(survival.craft_ammo(weapon))
        self.assertEqual(survival.scrap, 6)
        self.assertGreater(weapon.reserve, 0)

    def test_craft_grenade_consumes_scrap_and_caps(self):
        survival = SurvivalSystem()
        survival.scrap = 12
        before = survival.grenades
        self.assertTrue(survival.craft_grenade())
        self.assertEqual(survival.scrap, 7)
        self.assertEqual(survival.grenades, before + 1)
        survival.grenades = 9
        survival.scrap = 20
        self.assertFalse(survival.craft_grenade())

    def test_malformed_weapon_dict_falls_back_safely(self):
        restored = Weapon.from_dict({
            "kind": "plasma_cannon", "mag": "lots", "reserve": None,
            "attachments": 7,
        })
        self.assertEqual(restored.kind, "pistol")
        self.assertEqual(restored.mag, restored.mag_size)
        self.assertGreaterEqual(restored.reserve, 0)

    def test_reinforced_spring_does_not_change_damage(self):
        base = Weapon("rifle").try_fire()["damage"]
        spring = Weapon("rifle")
        spring.install_attachment("reinforced_spring")
        self.assertAlmostEqual(spring.try_fire()["damage"], base)
        self.assertLess(spring.reload_time, Weapon("rifle").reload_time)

    def test_crafting_without_materials_fails(self):
        survival = SurvivalSystem()
        survival.scrap = 0
        self.assertFalse(survival.craft_ammo(Weapon("rifle")))
        self.assertFalse(survival.craft_grenade())


if __name__ == "__main__":
    unittest.main()
