"""Creates the live world objects: terrain, pickups and initial zombies."""
from __future__ import annotations

import random

import config
from typing import List

from entities.pickup import Pickup
from entities.zombie import Zombie
from systems.enemy_ai import ZombieController
from systems.navigation import Navigation
from world.environment import World


class WorldManager:
    def __init__(self, seed: int = 1234) -> None:
        from world.map_generator import build_world
        self.world: World = build_world(seed)
        self.grid = self.world.grid
        self.nav = Navigation(self.grid, self.world.W, self.world.H)
        self.controller = ZombieController(self.grid, self.nav,
                                            self.world.W, self.world.H)
        self.pickups: List[Pickup] = \
            [Pickup(x, y, p) for (x, y, p) in self.world.loot]
        self._supply_respawn_timer = 75.0
        for pickup in self.pickups:
            pickup.z = self.world.height_at(pickup.x, pickup.y) * config.TERRAIN_HEIGHT_SCALE

    # ------------------------------------------------------------------
    def setup(self, player, audio, particles) -> None:
        self.controller.set_context(player, audio, particles,
                                    self.world.spawn_points,
                                    world=self.world)
        self.controller.safe_zones = [
            (float(self.world.start[0]), float(self.world.start[1]), 3.5)]
        # Initial zombies scattered around the map at safe distances.
        # Spawn at least 8 (acceptance criterion) around the starting area.
        for i in range(8):
            x, y = self._random_clear_tile_safe(player)
            # Guarantee the Waterfall infected appears in a fresh run.
            # Its stats are an early/mid-game threat, so keep it to one of the
            # eight opening spawns rather than flooding the starting area.
            # The other seven retain the existing regular/survey distribution.
            zt = ("waterfall" if i == 7 else
                  random.choice(["regular", "regular", "survey"]))
            z = self.controller.add_zombie(None, x, y, zt)
            z.path = self.nav.a_star((int(x), int(y)),
                                      (int(player.x), int(player.y)))
            z.path_i = 0

    def _random_clear_tile(self):
        g = self.world.grid
        for _ in range(40):
            x = random.randint(2, self.world.W - 3)
            y = random.randint(2, self.world.H - 3)
            if g.is_blocked(x, y):
                continue
            return float(x), float(y)
        return float(self.world.start[0]), float(self.world.start[1])

    def _random_clear_tile_safe(self, player, min_dist: float = 6.0):
        """Find a clear tile at least ``min_dist`` tiles from the player
        so initial zombies do not spawn on top of the survivor."""
        import math
        g = self.world.grid
        best = None
        best_d = -1.0
        for _ in range(80):
            x = random.randint(2, self.world.W - 3)
            y = random.randint(2, self.world.H - 3)
            if g.is_blocked(x, y):
                continue
            d = math.hypot(x - player.x, y - player.y)
            if d >= min_dist:
                return float(x), float(y)
            if d > best_d:
                best_d = d
                best = (float(x), float(y))
        if best is not None:
            return best
        return float(self.world.start[0]), float(self.world.start[1])


    def spawn_cache(self, x: float, y: float, ptype: str | None = None):
        """Place a survival pickup at a chosen world position.

        Used by the dynamic event director for supply drops so it can reuse
        the same height-aware pickup construction as the passive respawner.
        """
        choices = ("ammo_pistol", "ammo_shotgun", "ammo_rifle", "food",
                   "water", "battery", "medkit", "grenade")
        pickup = Pickup(float(x), float(y), ptype or random.choice(choices))
        pickup.z = (self.world.height_at(pickup.x, pickup.y)
                    * config.TERRAIN_HEIGHT_SCALE)
        self.pickups.append(pickup)
        return pickup

    def update_supply_respawn(self, dt: float, player) -> bool:
        """Replenish scattered survival supplies during long endless runs."""
        import math
        import random
        self._supply_respawn_timer -= max(0.0, min(float(dt), 0.25))
        if self._supply_respawn_timer > 0.0:
            return False
        active = sum(1 for pickup in self.pickups if not pickup.taken)
        if active >= 10:
            self._supply_respawn_timer = 35.0
            return False

        choices = ("ammo_pistol", "ammo_shotgun", "ammo_rifle", "food",
                   "water", "battery", "medkit", "grenade")
        position = None
        for _ in range(100):
            x = random.randint(2, self.world.W - 3)
            y = random.randint(2, self.world.H - 3)
            if self.grid.is_blocked(x, y):
                continue
            if math.hypot(x - player.x, y - player.y) < 7.0:
                continue
            threatened = any(
                zombie.alive and math.hypot(x - zombie.x, y - zombie.y) < 3.5
                for zombie in self.controller.zombies)
            if threatened:
                continue
            position = (float(x) + 0.5, float(y) + 0.5)
            break
        if position is None:
            self._supply_respawn_timer = 20.0
            return False

        self.spawn_cache(position[0], position[1], random.choice(choices))
        self._supply_respawn_timer = random.uniform(70.0, 105.0)
        return True

    # ------------------------------------------------------------------
    def player_pickup_zone(self, player) -> List[Pickup]:
        return [p for p in self.pickups
                if not p.taken and p.overlap(player)]

    def active_pickups(self) -> List[Pickup]:
        return [p for p in self.pickups if not p.taken]
