"""Regression tests for the monster aggression, pursuit and attack model.

The upgraded AI keeps one implementation (``systems.enemy_ai``) and layers
sanity tiers, per-archetype personalities and committed attacks on top of the
existing detection/pathing code.  These tests pin the behaviour that matters
for the horror escalation: detection, pursuit memory, telegraphed single-hit
attacks, wall safety, archetype variety and bounded update cost.
"""
import math
import time
import unittest

import config
from entities.zombie import Zombie
from systems.enemy_ai import ZombieController


class Grid:
    def __init__(self):
        self.blocked = set()

    def is_blocked(self, x, y):
        return (x, y) in self.blocked

    def move_circle(self, pos, delta, radius):
        return pos[0] + delta[0], pos[1] + delta[1]


class Nav:
    def __init__(self):
        self.plans = 0

    def plan(self, zombie):
        self.plans += 1
        zombie.path = [(int(zombie.x), int(zombie.y))]
        zombie.path_i = 0

    def velocity(self, zombie, target_x, target_y):
        dx = target_x - zombie.x
        dy = target_y - zombie.y
        length = math.hypot(dx, dy)
        if length < 1e-6:
            return 0.0, 0.0
        return dx / length, dy / length


class FakePlayer:
    def __init__(self, x, y, invuln=True):
        self.x = float(x)
        self.y = float(y)
        self.flashlight_on = True
        self.crouching = False
        self.hp = 100.0
        self.max_hp = 100.0
        self.dead = False
        self.invuln = 0.0
        self.apply_invuln = invuln
        self.damage_taken = []

    def take_damage(self, dmg):
        if (self.apply_invuln and self.invuln > 0.0) or self.dead:
            return
        self.hp = max(0.0, self.hp - float(dmg))
        self.damage_taken.append(float(dmg))
        if self.apply_invuln:
            self.invuln = config.PLAYER_INVULN

    def tick(self, dt):
        self.invuln = max(0.0, self.invuln - dt)


class FakeAudio:
    def __init__(self):
        self.played = []
        self.sfx = {"zombie_scream": object(), "zombie_groan": object(),
                    "zombie_growl": object(), "zombie_hit": object(),
                    "zombie_step": object(), "zombie_die": object(),
                    "zombie_emerge": object()}

    def play(self, name):
        self.played.append(name)

    def play_spatial(self, name, pan, distance, max_distance):
        self.played.append(name)


def build(controller, player, ztype, x, y):
    zombie = Zombie(x, y, ztype)
    zombie.spawning = False
    zombie.state = "idle"
    zombie._repath_cd = 0.5
    controller.zombies.append(zombie)
    return zombie


class MonsterAggressionTests(unittest.TestCase):
    def setUp(self):
        self.grid = Grid()
        self.nav = Nav()
        self.controller = ZombieController(self.grid, self.nav, 48, 48)
        self.player = FakePlayer(20.0, 20.0)
        self.controller.set_context(self.player, None, None,
                                    [(2, 2), (45, 45)], world=None)
        self.controller.sanity = 100.0

    # ------------------------------------------------------------------
    # Sanity tiers
    # ------------------------------------------------------------------
    def test_sanity_tiers_escalate_as_the_survivor_breaks(self):
        self.assertEqual(self.controller._tier()[1]["name"], "calm")
        self.controller.sanity = 55.0
        self.assertEqual(self.controller._tier()[1]["name"], "alert")
        self.controller.sanity = 30.0
        self.assertEqual(self.controller._tier()[1]["name"], "hunting")
        self.controller.sanity = 5.0
        level, tier = self.controller._tier()
        self.assertEqual(tier["name"], "frenzy")
        self.assertEqual(level, len(config.AGGRESSION_TIERS) - 1)
        # The ladder must never leave a gap or an inverted threshold.
        self.assertEqual(config.AGGRESSION_TIERS[-1]["min_sanity"], 0.0)
        for previous, current in zip(config.AGGRESSION_TIERS,
                                     config.AGGRESSION_TIERS[1:]):
            self.assertGreater(previous["min_sanity"], current["min_sanity"])

    def test_lower_sanity_makes_the_same_monster_faster(self):
        zombie = build(self.controller, self.player, "regular", 10.0, 10.0)
        zombie.state = "pursue"
        self.controller.sanity = 100.0
        level, tier = self.controller._tier()
        calm = self.controller._speed_multiplier(zombie, tier, level, 0.0, 5.0)
        self.controller.sanity = 5.0
        level, tier = self.controller._tier()
        frenzy = self.controller._speed_multiplier(zombie, tier, level, 0.95, 5.0)
        self.assertGreater(frenzy, calm * 1.2)

    def test_detection_range_grows_as_sanity_falls(self):
        zombie = build(self.controller, self.player, "regular", 5.0, 20.0)
        zombie.detect = 12.0
        self.controller.sanity = 100.0
        self.assertFalse(self.controller._can_see_player(zombie, self.player, 20.0))
        self.controller.sanity = 5.0
        self.assertTrue(self.controller._can_see_player(zombie, self.player, 20.0))

    def test_rage_shortens_the_wind_up_but_not_the_damage(self):
        calm = build(self.controller, self.player, "regular", 10.0, 10.0)
        self.controller.sanity = 100.0
        level, tier = self.controller._tier()
        self.controller._begin_attack(calm, self.player, tier, level, 0.0)
        calm_windup = calm.attack_windup
        calm_damage = calm.damage

        angry = build(self.controller, self.player, "regular", 10.0, 10.0)
        self.controller.sanity = 5.0
        self.player.hp = 20.0
        level, tier = self.controller._tier()
        self.assertTrue(self.controller._is_enraged(angry, 4.0, level))
        angry.enraged = True
        self.controller._begin_attack(angry, self.player, tier, level, 0.95)
        self.assertLess(angry.attack_windup, calm_windup)
        self.assertEqual(angry.damage, calm_damage)

    # ------------------------------------------------------------------
    # Perception, pursuit and memory
    # ------------------------------------------------------------------
    def test_pursuit_closes_distance_toward_the_survivor(self):
        zombie = build(self.controller, self.player, "regular", 10.0, 20.0)
        self.player.x, self.player.y = 20.0, 20.0
        start = zombie.dist((self.player.x, self.player.y))
        dt = 1.0 / 60.0
        for _ in range(120):
            zombie.update(dt)
            self.controller._behaviour(zombie, dt, self.player)
            zombie.update(0.0)
        self.assertEqual(zombie.state, "pursue")
        self.assertLess(zombie.dist((self.player.x, self.player.y)), start - 1.0)

    def test_lost_sight_searches_the_last_known_position(self):
        zombie = build(self.controller, self.player, "regular", 5.0, 5.0)
        self.player.x, self.player.y = 12.0, 5.0
        self.grid.blocked.add((8, 5))  # a trunk breaks the sight line
        zombie.search_timer = 2.0
        zombie.last_known = (12.0, 5.0)
        self.controller._behaviour(zombie, 1.0 / 60.0, self.player)
        self.assertEqual(zombie.state, "searching")
        self.assertEqual(zombie.last_known, (12.0, 5.0))
        goal = zombie._search_goal
        self.assertIsNotNone(goal)
        self.assertLessEqual(math.hypot(goal[0] - 12.0, goal[1] - 5.0),
                             float(zombie.spec["search_radius"]) + 0.05)

    def test_loud_noise_pulls_a_pack_to_the_source_without_sight(self):
        zombie = build(self.controller, self.player, "regular", 5.0, 5.0)
        self.player.x, self.player.y = 30.0, 30.0
        self.grid.blocked.add((8, 5))
        self.controller.emit_noise(6.0, 5.0, 9.0, 2.0)
        self.controller._behaviour(zombie, 1.0 / 60.0, self.player)
        self.assertEqual(zombie.state, "investigating")
        self.assertGreaterEqual(zombie.suspicion, 0.5)

    def test_crouching_and_darkness_still_hide_from_the_pack(self):
        zombie = build(self.controller, self.player, "regular", 5.0, 20.0)
        zombie.detect = 12.0
        self.controller.sanity = 100.0
        self.player.crouching = True
        self.assertFalse(self.controller._can_see_player(zombie, self.player, 8.0))
        self.player.crouching = False
        self.player.flashlight_on = False
        self.assertFalse(self.controller._can_see_player(zombie, self.player, 9.0))

    # ------------------------------------------------------------------
    # Attack timing / hit detection
    # ------------------------------------------------------------------
    def test_attacks_wind_up_before_they_can_damage(self):
        zombie = build(self.controller, self.player, "regular", 20.0, 20.7)
        dt = 1.0 / 60.0
        for _ in range(4):
            zombie.update(dt)
            self.controller._behaviour(zombie, dt, self.player)
        self.assertEqual(zombie.state, "attack")
        self.assertEqual(self.player.damage_taken, [], "hit before the wind-up")

        for _ in range(60):
            zombie.update(dt)
            self.controller._behaviour(zombie, dt, self.player)
            zombie.update(0.0)
        self.assertEqual(len(self.player.damage_taken), 1)

    def test_one_attack_resolves_exactly_one_hit(self):
        self.player.apply_invuln = False
        zombie = build(self.controller, self.player, "regular", 20.0, 20.7)
        dt = 1.0 / 60.0
        hits_per_frame = []
        for _ in range(int(5.0 / dt)):
            before = len(self.player.damage_taken)
            zombie.update(dt)
            self.controller._behaviour(zombie, dt, self.player)
            zombie.update(0.0)
            hits_per_frame.append(len(self.player.damage_taken) - before)
        # Wind-up 0.36 + recovery 0.42 + cooldown 0.9 -> about three swings.
        self.assertGreaterEqual(len(self.player.damage_taken), 2)
        self.assertLessEqual(len(self.player.damage_taken), 4)
        self.assertLessEqual(max(hits_per_frame), 1, "damage applied per frame")
        self.assertTrue(all(abs(d - zombie.damage) < 1e-6
                            for d in self.player.damage_taken))

    def test_attacks_cannot_reach_through_walls(self):
        zombie = build(self.controller, self.player, "tank", 5.0, 5.0)
        self.player.x, self.player.y = 6.5, 5.0
        self.grid.blocked.add((6, 5))
        self.controller.sanity = 100.0
        level, tier = self.controller._tier()
        self.controller._begin_attack(zombie, self.player, tier, level, 0.0)
        zombie.attack_t = zombie.attack_windup
        self.controller._resolve_attack(zombie, self.player, 0.0, level)
        self.assertEqual(self.player.damage_taken, [])

        self.grid.blocked.clear()
        self.controller._resolve_attack(zombie, self.player, 0.0, level)
        self.assertEqual(len(self.player.damage_taken), 1)

    def test_attacks_respect_their_reach(self):
        zombie = build(self.controller, self.player, "regular", 30.0, 20.0)
        self.player.x, self.player.y = 20.0, 20.0  # ten tiles away
        self.controller.sanity = 100.0
        level, tier = self.controller._tier()
        self.controller._begin_attack(zombie, self.player, tier, level, 0.0)
        zombie.attack_t = zombie.attack_windup
        self.controller._resolve_attack(zombie, self.player, 0.0, level)
        self.assertEqual(self.player.damage_taken, [])

    def test_multiple_attackers_strike_independently(self):
        first = build(self.controller, self.player, "regular", 19.3, 20.0)
        second = build(self.controller, self.player, "fast", 20.7, 20.0)
        third = build(self.controller, self.player, "crawler", 20.0, 19.3)

        strikes = []
        original = self.controller._resolve_attack

        def spy(zombie, player, pressure, level):
            strikes.append(zombie)
            return original(zombie, player, pressure, level)

        self.controller._resolve_attack = spy
        dt = 1.0 / 60.0
        for _ in range(int(4.0 / dt)):
            self.player.tick(dt)
            self.controller.update(dt)
        for zombie in (first, second, third):
            self.assertGreaterEqual(zombie.attack_serial, 1)
        self.assertGreaterEqual(len(strikes), 3)
        self.assertGreaterEqual(len(self.player.damage_taken), 1)
        # i-frames still limit how fast a pack can chunk the survivor.
        self.assertLessEqual(len(self.player.damage_taken),
                             int(4.0 / config.PLAYER_INVULN) + 1)

    # ------------------------------------------------------------------
    # Archetype personalities
    # ------------------------------------------------------------------
    def test_every_archetype_has_a_distinct_combat_identity(self):
        signatures = set()
        for ztype, spec in config.ZOMBIE_TYPES.items():
            with self.subTest(ztype=ztype):
                zombie = Zombie(10.0, 10.0, ztype)
                self.assertIn(spec["attack_style"],
                              ("swipe", "lunge", "heavy", "crawl", "burst",
                               "call", "cleave", "ambush"))
                self.assertGreater(spec["windup"], 0.0)
                self.assertGreater(spec["recover"], 0.0)
                signature = (round(zombie.speed, 3), zombie.damage,
                             zombie.attack_cd, zombie.attack_windup)
                self.assertNotIn(signature, signatures,
                                 f"{ztype} duplicates another archetype")
                signatures.add(signature)

    def test_archetype_timing_and_damage_are_ordered_sensibly(self):
        runner = Zombie(0.0, 0.0, "fast")
        regular = Zombie(0.0, 0.0, "regular")
        tank = Zombie(0.0, 0.0, "tank")
        self.assertLess(runner.attack_windup, regular.attack_windup)
        self.assertLess(regular.attack_windup, tank.attack_windup)
        self.assertGreater(tank.damage, runner.damage)
        self.assertGreater(runner.speed, tank.speed)
        self.assertGreater(regular.attack_recover, runner.attack_recover)

    def test_stalker_keeps_its_distance_from_a_healthy_survivor(self):
        zombie = build(self.controller, self.player, "stalker", 15.0, 20.0)
        far = self.controller._pursuit_target(zombie, self.player, {"flank": 0.55},
                                              0, 5.0)
        self.assertGreater(math.hypot(far[0] - self.player.x,
                                      far[1] - self.player.y), 3.0)
        self.player.crouching = True
        close = self.controller._pursuit_target(zombie, self.player,
                                                {"flank": 0.55}, 0, 5.0)
        self.assertLess(math.hypot(close[0] - self.player.x,
                                   close[1] - self.player.y), 3.0)

    def test_exploder_detonates_once_and_hurts_the_pack(self):
        exploder = build(self.controller, self.player, "exploder", 20.6, 20.0)
        ally = build(self.controller, self.player, "regular", 21.0, 20.5)
        controller = self.controller
        controller.sanity = 100.0
        level, tier = controller._tier()
        controller._begin_attack(exploder, self.player, tier, level, 0.0)
        exploder.attack_t = exploder.attack_windup
        controller._update_attack(exploder, 0.0, self.player, 0.0, tier, level)
        self.assertFalse(exploder.alive)
        self.assertLess(ally.hp, ally.max_hp)
        # The blast does not repeat on a corpse.
        controller._update_attack(exploder, 1.0 / 60.0, self.player,
                                  0.0, tier, level)
        self.assertFalse(exploder.alive)

    def test_screamer_alerts_the_pack_without_spamming_the_scream(self):
        audio = FakeAudio()
        self.controller.set_context(self.player, audio, None, [(2, 2)], world=None)
        screamer = build(self.controller, self.player, "screamer", 24.0, 20.0)
        ally = build(self.controller, self.player, "regular", 30.0, 20.0)
        self.controller.sanity = 100.0
        dt = 1.0 / 60.0
        for _ in range(120):  # two seconds of direct sight
            screamer.update(dt)
            self.controller._behaviour(screamer, dt, self.player)
        self.assertEqual(ally.last_known, (self.player.x, self.player.y))
        self.assertTrue(ally.alerted)
        self.assertEqual(audio.played.count("zombie_scream"), 1)

    def test_ambient_growls_are_rate_limited(self):
        audio = FakeAudio()
        self.controller.set_context(self.player, audio, None, [(2, 2)], world=None)
        build(self.controller, self.player, "regular", 10.0, 20.0)
        self.controller.sanity = 5.0
        dt = 1.0 / 60.0
        for _ in range(int(6.0 / dt)):
            self.controller.update(dt)
        growls = sum(audio.played.count(name)
                     for name in ("zombie_groan", "zombie_growl"))
        self.assertGreaterEqual(growls, 1)
        self.assertLessEqual(growls, 8)

    # ------------------------------------------------------------------
    # Spawning pressure and update cost
    # ------------------------------------------------------------------
    def test_low_sanity_pressure_spawns_far_away_and_respects_the_cap(self):
        self.controller.sanity = 10.0
        self.controller._pressure_timer = 0.0
        self.controller._update_pressure(0.1, self.player)
        self.assertEqual(len(self.controller.zombies), 1)
        spawned = self.controller.zombies[0]
        self.assertGreaterEqual(spawned.dist((self.player.x, self.player.y)),
                                config.MONSTER_PRESSURE_MIN_DISTANCE)

        # Fill the active cap: a stressed director must not keep spawning.
        self.controller.zombies = []
        for index in range(int(config.ZOMBIE_MAX_ACTIVE *
                              config.MONSTER_PRESSURE_COUNT_CAP) + 2):
            self.controller.zombies.append(
                Zombie(40.0 + index * 0.01, 40.0, "regular"))
        for zombie in self.controller.zombies:
            zombie.spawning = False
        before = len(self.controller.zombies)
        self.controller._pressure_timer = 0.0
        self.controller._update_pressure(0.1, self.player)
        self.assertEqual(len(self.controller.zombies), before)

    def test_large_pack_update_stays_cheap(self):
        for index in range(40):
            zombie = build(self.controller, self.player, "fast",
                           10.0 + (index % 8) * 0.5,
                           10.0 + (index // 8) * 0.5)
            zombie.state = "pursue"
        self.controller.sanity = 10.0
        dt = 1.0 / 60.0
        started = time.perf_counter()
        for _ in range(30):
            self.controller.update(dt)
        elapsed = time.perf_counter() - started
        self.assertLess(elapsed, 3.0,
                        f"30 updates of a 40-strong pack took {elapsed:.2f}s")


if __name__ == "__main__":
    unittest.main()
