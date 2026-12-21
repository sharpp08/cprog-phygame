"""Endless survival progression: escalating waves, score and defeat only."""
from __future__ import annotations

import math
import random

import config


class Progression:
    """Owns the endless run clock, wave pacing and run statistics.

    Wave one is delayed briefly, then spawns across the map's landmark and
    forest regions. Subsequent waves reinforce before the horde is cleared. There
    is deliberately no terminal wave or victory state.
    """

    MAX_ACTIVE_WAVE_ENEMIES = 42
    # Keep pressure on the survivor: reinforce before the final infected dies.
    REINFORCE_AT_ACTIVE = 14
    INTERMISSION_SECONDS = 1.8

    # Permanent run perks chosen at each survivor level. They are applied to
    # the player entity and also stored as counts for the HUD and save file.
    PERKS = {
        "vitality": ("Vitality", 12.0, 0.0, 0.0, 0.0),
        "marksman": ("Marksman", 0.0, 0.08, 0.0, 0.0),
        "fleet": ("Fleet Footed", 0.0, 0.0, 0.05, 0.0),
        "field_medic": ("Field Medic", 0.0, 0.0, 0.0, 0.18),
    }
    XP_BASE = 30

    def __init__(self) -> None:
        self.phase = "survival"
        self.state = "playing"       # playing | lost
        self.objective = "SURVIVE THE FOREST"
        self.score = 0
        self.kills = 0
        self.time = 0.0
        self.wave = 1
        self._initial_wave_pending = True
        self.difficulty_multiplier = 1.0
        self._intermission = 0.0
        self._wave_notice = False
        self.message = "SURVIVE. SCAVENGE. STAY ALIVE."
        self.message_timer = 5.0
        self.best_wave = 1
        self.best_score = 0
        self.best_time = 0.0
        # Survivor progression: experience levels grant one permanent perk.
        self.level = 1
        self.xp = 0
        self.xp_to_next = self.XP_BASE
        self.perks: dict = {}
        self._pending_levels = 0
        self._perk_rng = random.Random(0x5EED)
        self.last_perk = ""

    def notify(self, text: str, hold: float = 3.5) -> None:
        self.message = str(text)
        self.message_timer = max(0.0, float(hold))

    @property
    def xp_ratio(self) -> float:
        return max(0.0, min(1.0, self.xp / max(1.0, float(self.xp_to_next))))

    def _grant_perk(self, player) -> str:
        keys = list(self.PERKS.keys())
        key = keys[self._perk_rng.randrange(len(keys))]
        name, hp_bonus, damage_bonus, speed_bonus, heal_bonus = self.PERKS[key]
        self.perks[key] = int(self.perks.get(key, 0)) + 1
        if player is not None:
            if hp_bonus:
                player.max_hp = min(400.0, float(player.max_hp) + hp_bonus)
                player.hp = min(player.max_hp, player.hp + hp_bonus)
            if damage_bonus:
                player.damage_multiplier = min(
                    4.0, float(getattr(player, "damage_multiplier", 1.0))
                    + damage_bonus)
            if speed_bonus:
                player.speed_multiplier = min(
                    2.0, float(getattr(player, "speed_multiplier", 1.0))
                    + speed_bonus)
            if heal_bonus:
                player.heal_multiplier = min(
                    3.0, float(getattr(player, "heal_multiplier", 1.0))
                    + heal_bonus)
        self.last_perk = name
        return name

    def _check_levels(self, player) -> None:
        while self.xp >= self.xp_to_next:
            self.xp -= self.xp_to_next
            self.level += 1
            self.xp_to_next = int(self.XP_BASE + (self.level - 1) * 22)
            if player is None:
                self._pending_levels += 1
                continue
            name = self._grant_perk(player)
            self._pending_levels = max(0, self._pending_levels - 1)
            self.notify(f"LEVEL {self.level}  —  PERK: {name.upper()}", 4.0)

    def restore_progress(self, data) -> None:
        """Restore level/xp/perk counts from a saved progression dict."""
        if not isinstance(data, dict):
            return
        try:
            self.level = max(1, min(999, int(data.get("level", 1))))
            self.xp = max(0, int(data.get("xp", 0)))
            self.xp_to_next = max(
                1, int(data.get("xp_to_next",
                                self.XP_BASE + (self.level - 1) * 22)))
            perks = data.get("perks", {})
            if isinstance(perks, dict):
                for key, value in perks.items():
                    if key in self.PERKS:
                        self.perks[key] = max(0, int(value))
        except (TypeError, ValueError):
            pass

    def on_kill(self, zombie, player=None) -> None:
        multiplier = 1.0 + min(2.0, max(0, self.wave - 1) * 0.025)
        score = int(getattr(zombie, "score", 10) * multiplier)
        self.score += score
        self.kills += 1
        self.xp += max(4, int(round(score * 0.55)))
        self._check_levels(player)

    @staticmethod
    def _alive_total(controller) -> int:
        return sum(1 for zombie in controller.zombies if zombie.alive)

    @staticmethod
    def _spawn_regions(world, controller):
        """Build distinct landmark and outer-forest spawn regions."""
        w = int(getattr(world, "W", getattr(controller, "w", 96)))
        h = int(getattr(world, "H", getattr(controller, "h", 96)))
        regions = []
        for record in getattr(world, "landmarks", ()):
            try:
                regions.append((str(record.get("name", "Landmark")),
                                float(record["x"]), float(record["y"])))
            except (AttributeError, KeyError, TypeError, ValueError):
                continue
        for name, attr in (("Shrine Grove", "shrine"),
                           ("Waterfall Basin", "waterfall"),
                           ("Ancient Ruins", "ruin")):
            point = getattr(world, attr, None)
            if point:
                regions.append((name, float(point[0]), float(point[1])))
        regions.extend((("Northern Forest", w * 0.5, 3.5),
                        ("Eastern Forest", w - 4.0, h * 0.5),
                        ("Southern Forest", w * 0.5, h - 4.0),
                        ("Western Forest", 3.5, h * 0.5)))
        unique, seen = [], set()
        for name, x, y in regions:
            key = (round(x), round(y))
            if key not in seen:
                seen.add(key)
                unique.append((name, x, y))
        return unique

    def _spawn_position(self, player, controller, world, region_index=0):
        """Choose a clear spawn lane near one selected map region."""
        w = int(getattr(world, "W", getattr(controller, "w", 96)))
        h = int(getattr(world, "H", getattr(controller, "h", 96)))
        regions = self._spawn_regions(world, controller)
        if regions:
            _name, ax, ay = regions[region_index % len(regions)]
            for _ in range(48):
                angle = random.random() * math.tau
                radius = random.uniform(3.5, 9.0)
                x, y = ax + math.cos(angle) * radius, ay + math.sin(angle) * radius
                if not (1.0 <= x < w - 1 and 1.0 <= y < h - 1):
                    continue
                if math.hypot(x - player.x, y - player.y) < 9.0:
                    continue
                if controller.grid.is_blocked(int(x), int(y)):
                    continue
                return float(x), float(y)
        candidates = []
        points = getattr(world, "spawn_points",
                         getattr(controller, "_spawn_points", ()))
        for point in points:
            x, y = float(point[0]), float(point[1])
            distance = math.hypot(x - player.x, y - player.y)
            if (9.0 <= distance <= 32.0 and 1.0 <= x < w - 1 and
                    1.0 <= y < h - 1 and
                    not controller.grid.is_blocked(int(x), int(y))):
                candidates.append((x, y))
        if not candidates:
            for _ in range(64):
                x, y = random.uniform(1.0, w - 2.0), random.uniform(1.0, h - 2.0)
                if math.hypot(x - player.x, y - player.y) < 9.0:
                    continue
                if not controller.grid.is_blocked(int(x), int(y)):
                    candidates.append((x, y))
        return random.choice(candidates) if candidates else None

    @staticmethod
    def wave_zombie_types(wave: int) -> tuple[str, ...]:
        """Return the infected roster unlocked for a given survival wave."""
        types = list(config.ZOMBIE_OPENING_ROSTER)
        if wave >= 2:
            types += ["fast", "crawler"]
        if wave >= 3:
            types += ["exploder", "stalker"]
        if wave >= 4:
            types += ["screamer", "armored"]
        if wave >= 5:
            types += ["tank"]
        return tuple(types)

    def _waterfall_spawn_position(self, player, controller, world):
        """Find a clear, visible spawn tile beside the authored waterfall."""
        anchor = getattr(world, "waterfall", None)
        if not anchor:
            return None
        ax, ay = float(anchor[0]), float(anchor[1])
        grid = getattr(world, "grid", controller.grid)
        w = int(getattr(world, "W", getattr(controller, "w", 96)))
        h = int(getattr(world, "H", getattr(controller, "h", 96)))
        candidates = []
        # Search rings around the landmark, preferring open ground and
        # keeping the infected outside the player's immediate safe area.
        for radius in (4, 5, 6, 7, 8, 9):
            for dy in range(-radius, radius + 1):
                for dx in range(-radius, radius + 1):
                    distance = math.hypot(dx, dy)
                    if not (radius - 0.75 <= distance <= radius + 0.75):
                        continue
                    x, y = ax + dx + 0.5, ay + dy + 0.5
                    ix, iy = int(x), int(y)
                    if not (1 <= ix < w - 1 and 1 <= iy < h - 1):
                        continue
                    if math.hypot(x - player.x, y - player.y) < 9.0:
                        continue
                    if grid.is_blocked(ix, iy):
                        continue
                    tile = getattr(world, "tiles", None)
                    if tile is not None and tile[iy][ix] in (
                            config.T_WATER, config.T_LILY, config.T_BRIDGE):
                        continue
                    candidates.append((x, y))
            if candidates:
                return random.choice(candidates)
        return None
    def start_wave(self, player, controller, world, initial=False) -> int:
        if initial:
            self._initial_wave_pending = False
        else:
            self.wave += 1
        self.difficulty_multiplier = 1.0 + (self.wave - 1) * 0.035
        active = self._alive_total(controller)
        capacity = max(0, self.MAX_ACTIVE_WAVE_ENEMIES - active)
        requested = min(14 + self.wave * 4, 36, capacity)
        # Keep every configured archetype eligible from the first horde.
        # Later waves add specialist variants at their intended difficulty
        # tiers, so the full infected roster appears through normal play.
        types = list(self.wave_zombie_types(self.wave))
        spawned = 0
        used = []
        # Explicitly place a guaranteed Waterfall infected at the Waterfall
        # landmark. Do not rely on a random region being the waterfall biome.
        waterfall_position = self._waterfall_spawn_position(
            player, controller, world)
        if waterfall_position is not None and requested > 0:
            waterfall = controller.add_zombie(
                None, waterfall_position[0], waterfall_position[1],
                "waterfall", emerge=False)
            waterfall.max_hp *= self.difficulty_multiplier
            waterfall.hp = waterfall.max_hp
            waterfall.damage *= 1.0 + (self.wave - 1) * 0.018
            waterfall.speed *= 1.0 + min(0.75, (self.wave - 1) * 0.006)
            used.append(waterfall_position)
            spawned += 1
        for index in range(spawned, requested):
            position = self._spawn_position(player, controller, world, index)
            if position is None:
                break
            # If a sampled lane is too close to an existing horde member,
            # request another region rather than stacking on the same tile.
            if any(math.hypot(position[0] - x, position[1] - y) < 3.0
                   for x, y in used):
                continue
            used.append(position)
            ztype = random.choice(types)
            zombie = controller.add_zombie(
                None, position[0], position[1], ztype)
            zombie.max_hp *= self.difficulty_multiplier
            zombie.hp = zombie.max_hp
            zombie.damage *= 1.0 + (self.wave - 1) * 0.018
            zombie.speed *= 1.0 + min(0.75, (self.wave - 1) * 0.006)
            spawned += 1
        self._intermission = 0.0
        self._wave_notice = True
        self.notify(f"WAVE {self.wave}  •  INCOMING INFECTED: {spawned}", 4.0)
        return spawned

    def update(self, dt: float, player, controller, world) -> None:
        dt = max(0.0, min(float(dt), 0.25))
        self.time += dt
        self.message_timer = max(0.0, self.message_timer - dt)
        if self._pending_levels > 0 and player is not None:
            while self._pending_levels > 0:
                self._pending_levels -= 1
                name = self._grant_perk(player)
                self.notify(f"LEVEL {self.level}  —  PERK: {name.upper()}", 4.0)
        if self.state != "playing":
            return
        self.objective = "SURVIVE THE FOREST"
        self.difficulty_multiplier = 1.0 + (self.wave - 1) * 0.035
        alive = self._alive_total(controller)
        # Do not wait for a complete clear. Once the current group is reduced
        # to the reinforcement threshold, start a short warning countdown.
        # If a noise-driven horde pushes the count back up, cancel the timer.
        if alive > self.REINFORCE_AT_ACTIVE:
            self._intermission = 0.0
            self._wave_notice = False
            return
        if self._intermission <= 0.0:
            self._intermission = self.INTERMISSION_SECONDS
            self.notify(
                "INFECTED APPROACHING FROM THE BIOMES",
                self.INTERMISSION_SECONDS)
            return
        self._intermission -= dt
        if self._intermission <= 0.0:
            self.start_wave(player, controller, world,
                            initial=self._initial_wave_pending)

    def check_lose(self, player) -> bool:
        if player.dead and self.state == "playing":
            self.state = "lost"
            self.objective = "YOU DIED"
            return True
        return False


def candidates_for_spawn(player, controller, world):
    """Return clear, safely distant fallback spawn positions."""
    points = []
    for index in range(48):
        angle = math.tau * index / 48.0
        radius = 10.0 + (index % 5) * 2.0
        x = player.x + math.cos(angle) * radius
        y = player.y + math.sin(angle) * radius
        if 1.0 <= x < world.W - 1 and 1.0 <= y < world.H - 1:
            if math.hypot(x - player.x, y - player.y) >= 9.0 and not controller.grid.is_blocked(int(x), int(y)):
                points.append((x, y))
    return points
