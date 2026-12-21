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

    def test_waterfall_has_its_own_complete_sprite_animation_source(self):
        from pathlib import Path

        infected_dir = Path(config.PROJECT_ROOT) / "assets" / "sprites" / "infected"
        waterfall_dir = infected_dir / "waterfall"
        self.assertTrue(waterfall_dir.is_dir())
        for state in ("Idle", "Walk", "Run", "Attack", "Hit", "Knockback", "Die"):
            with self.subTest(state=state):
                self.assertTrue(list(waterfall_dir.glob(f"{state}_*.png")))


    def test_special_archetypes_keep_independent_identity(self):
        expected = ('fast', 'tank', 'crawler', 'exploder', 'screamer', 'armored', 'stalker')
        for ztype in expected:
            with self.subTest(ztype=ztype):
                zombie = Zombie(10.0, 10.0, ztype)
                self.assertEqual(zombie.ztype, ztype)
                self.assertEqual(zombie.kind, 'zombie_' + ztype)
                self.assertIs(zombie.spec, config.ZOMBIE_TYPES[ztype])

    def test_every_archetype_has_a_complete_sprite_animation_source(self):
        from pathlib import Path

        infected_dir = Path(config.PROJECT_ROOT) / "assets" / "sprites" / "infected"
        states = ("Idle", "Walk", "Run", "Attack", "Hit", "Knockback", "Die")
        missing_own_folders = {
            ztype for ztype in config.ZOMBIE_TYPES
            if not (infected_dir / ztype).is_dir()
        }

        # Every archetype without its own authored folder must have an
        # explicit fallback. No implicit Regular or Idle substitution.
        self.assertEqual(missing_own_folders, set(config.ZOMBIE_SPRITE_FALLBACKS))

        for ztype in config.ZOMBIE_TYPES:
            with self.subTest(ztype=ztype):
                own_dir = infected_dir / ztype
                source_name = (
                    ztype if own_dir.is_dir()
                    else config.ZOMBIE_SPRITE_FALLBACKS[ztype]
                )
                source_dir = infected_dir / source_name
                self.assertTrue(source_dir.is_dir(), source_name)
                for state in states:
                    with self.subTest(state=state, source=source_name):
                        self.assertTrue(
                            list(source_dir.glob(f"{state}_*.png")),
                            f"{ztype!r} has no {state} frames in {source_dir}",
                        )


    def test_hit_and_knockback_states_advance_through_their_animation(self):
        zombie = Zombie(10.0, 10.0, "regular")
        zombie.spawning = False
        zombie.on_hit(5.0, None)
        zombie.update(0.05)
        self.assertEqual(zombie.anim_state, "hit")
        self.assertGreater(zombie.frame_index, 0.0)

        zombie.on_hit(30.0, None)
        zombie.update(0.05)
        self.assertEqual(zombie.anim_state, "knockback")
        self.assertGreater(zombie.frame_index, 0.0)

    def test_animation_frame_progress_is_normalized_for_variable_asset_counts(self):
        for ztype in config.ZOMBIE_TYPES:
            with self.subTest(ztype=ztype):
                zombie = Zombie(10.0, 10.0, ztype)
                zombie.spawning = False
                zombie.moving = True
                zombie._actual_speed = zombie.speed
                zombie.state = "pursue"
                zombie.update(0.05)
                self.assertGreaterEqual(zombie.frame_index, 0.0)
                self.assertLess(zombie.frame_index, 1.0)

    def test_all_eight_infected_portraits_exist(self):
        from pathlib import Path

        portrait_dir = Path(config.PROJECT_ROOT) / "assets" / "sprites" / "infected" / "portraits"
        for name in ("bunker", "ranger", "regular", "relay",
                     "shrine", "stone", "survey", "waterfall"):
            with self.subTest(name=name):
                self.assertTrue((portrait_dir / f"{name}.png").is_file())

    def test_unknown_archetype_falls_back_to_regular_sprite_identity(self):
        zombie = Zombie(10.0, 10.0, "missing_monster_type")
        self.assertEqual(zombie.ztype, "regular")
        self.assertEqual(zombie.kind, "zombie_regular")
        self.assertIs(zombie.spec, config.ZOMBIE_TYPES["regular"])

    def test_special_archetypes_have_distinct_profiles(self):
        self.assertGreater(config.ZOMBIE_TYPES['tank']['hp'], config.ZOMBIE_TYPES['bunker']['hp'])
        self.assertGreater(config.ZOMBIE_TYPES['exploder']['damage'], config.ZOMBIE_TYPES['regular']['damage'])
        self.assertGreater(config.ZOMBIE_TYPES['screamer']['detect'], config.ZOMBIE_TYPES['regular']['detect'])
        self.assertTrue(config.ZOMBIE_TYPES['armored']['stagger_immune'])

    def test_opening_roster_contains_every_configured_infected(self):
        self.assertEqual(
            set(config.ZOMBIE_OPENING_ROSTER),
            set(config.ZOMBIE_TYPES),
        )
        self.assertEqual(config.ZOMBIE_START_COUNT, len(config.ZOMBIE_TYPES))

    def test_opening_roster_includes_all_eight_dedicated_animation_families(self):
        from pathlib import Path

        infected_dir = Path(config.PROJECT_ROOT) / "assets" / "sprites" / "infected"
        dedicated = {
            name for name in config.ZOMBIE_TYPES
            if (infected_dir / name).is_dir()
        }
        self.assertEqual(dedicated, {
            "regular", "ranger", "survey", "relay",
            "bunker", "shrine", "stone", "waterfall",
        })

    def test_all_fifteen_archetypes_unlock_by_wave_five(self):
        from systems.progression import Progression

        self.assertEqual(
            set(Progression.wave_zombie_types(1)),
            set(config.ZOMBIE_OPENING_ROSTER),
        )
        self.assertEqual(
            set(Progression.wave_zombie_types(5)),
            set(config.ZOMBIE_TYPES),
        )
        self.assertIn("tank", Progression.wave_zombie_types(5))
        self.assertNotIn("tank", Progression.wave_zombie_types(4))


    def test_ranged_archetypes_launch_visible_projectiles(self):
        from systems.enemy_ai import ZombieController

        class OpenGrid:
            blocks = [[config.BLOCK_NONE for _ in range(20)] for _ in range(20)]

            @staticmethod
            def in_bounds(x, y):
                return 0 <= x < 20 and 0 <= y < 20

        controller = ZombieController(OpenGrid(), None, 20, 20)
        class Player:
            x, y = 10.0, 10.0
            radius = 0.42

        player = Player()
        for ztype in ("ranger", "shrine", "stone", "waterfall"):
            with self.subTest(ztype=ztype):
                controller.projectiles.clear()
                zombie = Zombie(4.0, 10.0, ztype)
                controller._launch_projectile(zombie, player)
                self.assertEqual(len(controller.projectiles), 1)
                shot = controller.projectiles[0]
                self.assertEqual(shot["kind"], config.ZOMBIE_TYPES[ztype]["attack_kind"])
                self.assertGreater(shot["vx"], 0.0)
                self.assertGreater(shot["damage"], 0.0)

    def test_hostile_projectile_can_hit_player_and_is_removed(self):
        from systems.enemy_ai import ZombieController

        class OpenGrid:
            blocks = [[config.BLOCK_NONE for _ in range(20)] for _ in range(20)]

            @staticmethod
            def in_bounds(x, y):
                return 0 <= x < 20 and 0 <= y < 20

        class Player:
            x, y = 5.0, 10.0
            radius = 0.42
            hp = 100.0

            def take_damage(self, amount):
                self.hp -= amount

        controller = ZombieController(OpenGrid(), None, 20, 20)
        player = Player()
        controller._launch_projectile(Zombie(2.0, 10.0, "ranger"), player)
        controller._update_projectiles(0.1, player)
        self.assertLess(player.hp, 100.0)
        self.assertEqual(controller.projectiles, [])

if __name__ == "__main__":
    unittest.main()


class TestOpeningSpawnVisibility(unittest.TestCase):
    """The opening roster must not spawn behind tall scenery."""

    @staticmethod
    def _manager(obstacles):
        from systems.world_manager import WorldManager

        class FakeWorld:
            @staticmethod
            def cull_obstacles(minx, miny, maxx, maxy, pad=0.0):
                return [o for o in obstacles
                        if minx <= o.x <= maxx and miny <= o.y <= maxy]

        class Tree:
            tall = True

            def __init__(self, x, y):
                self.x, self.y = x, y

        manager = object.__new__(WorldManager)
        manager.world = FakeWorld()
        return manager, Tree

    def test_tall_tree_in_front_of_spawn_hides_it_even_outside_radius(self):
        manager, Tree = self._manager([])
        tree = Tree(14.5, 88.5)  # 2.5 tiles away, toward the camera
        manager, _ = self._manager([tree])
        self.assertTrue(manager._hidden_by_tall(12.5, 87.0))

    def test_tall_tree_behind_spawn_does_not_hide_it(self):
        manager, Tree = self._manager([])
        manager, _ = self._manager([Tree(9.5, 85.5)])  # 3+ tiles behind
        self.assertFalse(manager._hidden_by_tall(12.5, 87.0))
