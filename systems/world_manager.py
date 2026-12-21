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
        # Spawn the complete 15-archetype roster near the survivor so every
        # monster is encountered immediately, not hidden behind later waves.
        # Spread them around a safe ring and reject blocked/overlapping tiles.
        # Keep the two easily overlooked dedicated archetypes close enough
        # to be seen during the opening encounter. The rest remain distributed
        # around the wider approach ring.
        priority = ["shrine", "waterfall"]
        remaining = [zt for zt in config.ZOMBIE_OPENING_ROSTER
                     if zt not in priority]
        random.shuffle(remaining)
        opening_roster = priority + remaining
        occupied = []
        for index, zt in enumerate(opening_roster):
            is_signature = zt in ("shrine", "waterfall")
            base_radius = 4.5 if is_signature else 8.0
            # Both signature infected must appear in the opening encounter.
            # Find a clear lane that is not hidden behind tall scenery.
            position = self._opening_spawn_position(
                player, index, occupied, base_radius=base_radius,
                avoid_tall=is_signature)
            if position is None:
                # Retry a wider set of clear tiles while retaining the
                # anti-occlusion rule for both signature monsters.
                position = self._random_clear_tile_safe(
                    player, min_dist=4.5 if is_signature else 6.0,
                    avoid_tall=is_signature)
            x, y = position
            occupied.append(position)
            # Do not play 15 overlapping groans/emergence vocals when
            # New Game starts; ambient and combat sounds begin naturally later.
            # Shrine and Waterfall enter immediately. Their emergence
            # animation previously left them easy to miss behind the dense
            # landmark canopy during the opening seconds.
            z = self.controller.add_zombie(
                None, x, y, zt, emerge=not is_signature,
                play_spawn_audio=False)
            # The opening roster includes a Screamer. Give it an initial
            # cooldown so it cannot trigger its alert scream immediately
            # when the player presses START and the world becomes active.
            # Its normal scream/alert behaviour remains enabled afterwards.
            if zt == "screamer":
                z._scream_timer = 25.0
            z.path = self.nav.a_star((int(x), int(y)),
                                      (int(player.x), int(player.y)))
            z.path_i = 0

    def _hidden_by_tall(self, x: float, y: float) -> bool:
        """True if a tall obstacle would draw over a character at (x, y).

        The renderer is isometric: tall sprites extend *upward* on screen and
        are drawn after anything behind them (larger x + y). A tree a few
        tiles toward the camera can therefore cover a character even when it
        is well outside a simple world-space radius, so test in screen space:
        reject tall obstacles that are in front (up to ~6 depth units) and
        within ~3 tiles laterally, plus anything very close in any direction.
        """
        import math
        nearby = self.world.cull_obstacles(
            x - 3.0, y - 3.0, x + 7.0, y + 7.0, pad=0.0)
        depth = x + y
        lateral = x - y
        for o in nearby:
            if not o.tall:
                continue
            if math.hypot(x - o.x, y - o.y) < 2.4:
                return True
            ahead = (o.x + o.y) - depth
            if 0.0 < ahead <= 6.0 and abs((o.x - o.y) - lateral) < 3.0:
                return True
        return False

    def _opening_spawn_position(self, player, index, occupied,
                                base_radius: float = 8.0,
                                avoid_tall: bool = False):
        """Find a clear, non-overlapping spawn near the player for the opening roster."""
        import math

        # Search expanding rings so the full roster remains in the active
        # encounter area without spawning directly on top of the survivor.
        golden_angle = math.pi * (3.0 - math.sqrt(5.0))
        for ring in range(4):
            radius = base_radius + ring * 2.0
            for attempt in range(36):
                angle = (index * golden_angle + attempt * 0.31) % math.tau
                x = player.x + math.cos(angle) * radius
                y = player.y + math.sin(angle) * radius
                ix, iy = int(x), int(y)
                if not (1 <= ix < self.world.W - 1 and
                        1 <= iy < self.world.H - 1):
                    continue
                if self.grid.is_blocked(ix, iy):
                    continue
                if avoid_tall and self._hidden_by_tall(x, y):
                    continue
                if any(math.hypot(x - ox, y - oy) < 1.8
                       for ox, oy in occupied):
                    continue
                return float(x), float(y)
        return None

    def _random_clear_tile(self):
        g = self.world.grid
        for _ in range(40):
            x = random.randint(2, self.world.W - 3)
            y = random.randint(2, self.world.H - 3)
            if g.is_blocked(x, y):
                continue
            return float(x), float(y)
        return float(self.world.start[0]), float(self.world.start[1])

    def _random_clear_tile_safe(self, player, min_dist: float = 6.0,
                                avoid_tall: bool = False):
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
            if avoid_tall and self._hidden_by_tall(x, y):
                continue
            d = math.hypot(x - player.x, y - player.y)
            if d >= min_dist:
                return float(x), float(y)
            if d > best_d:
                best_d = d
                best = (float(x), float(y))
        if best is not None:
            return best

        # Random sampling can miss a valid open lane on dense generated maps.
        # Exhaustively scan the map before falling back, so signature infected
        # are never silently placed at the hidden/blocked world start.
        fallback = None
        fallback_distance = -1.0
        for ty in range(1, self.world.H - 1):
            for tx in range(1, self.world.W - 1):
                if g.is_blocked(tx, ty):
                    continue
                if avoid_tall and self._hidden_by_tall(tx + 0.5, ty + 0.5):
                    continue
                distance = math.hypot(tx + 0.5 - player.x,
                                      ty + 0.5 - player.y)
                if distance > fallback_distance:
                    fallback = (float(tx) + 0.5, float(ty) + 0.5)
                    fallback_distance = distance
        if fallback is not None:
            return fallback

        # Only a fully obstructed map reaches this final defensive fallback.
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
