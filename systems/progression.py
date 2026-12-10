"""Endless survival progression: escalating waves, score and defeat only."""
from __future__ import annotations

import math
import random


class Progression:
    """Owns the endless run clock, wave pacing and run statistics.

    Wave one is the eight infected placed by WorldManager at run start.
    Subsequent waves begin after a short clear-area recovery interval. There
    is deliberately no terminal wave or victory state.
    """

    MAX_ACTIVE_WAVE_ENEMIES = 36
    INTERMISSION_SECONDS = 7.0

    def __init__(self) -> None:
        self.phase = "survival"
        self.state = "playing"       # playing | lost
        self.objective = "SURVIVE THE FOREST"
        self.score = 0
        self.kills = 0
        self.time = 0.0
        self.wave = 1
        self.difficulty_multiplier = 1.0
        self._intermission = 0.0
        self._wave_notice = False
        self.message = "SURVIVE. SCAVENGE. STAY ALIVE."
        self.message_timer = 5.0
        self.best_wave = 1
        self.best_score = 0
        self.best_time = 0.0

    def notify(self, text: str, hold: float = 3.5) -> None:
        self.message = str(text)
        self.message_timer = max(0.0, float(hold))

    def on_kill(self, zombie) -> None:
        multiplier = 1.0 + min(2.0, max(0, self.wave - 1) * 0.025)
        self.score += int(getattr(zombie, "score", 10) * multiplier)
        self.kills += 1

    @staticmethod
    def _alive_total(controller) -> int:
        return sum(1 for zombie in controller.zombies if zombie.alive)

    def _spawn_position(self, player, controller, world):
        """Choose a clear spawn lane safely away from the survivor."""
        candidates = []
        for point in getattr(controller, "_spawn_points", ()):
            x, y = float(point[0]), float(point[1])
            distance = math.hypot(x - player.x, y - player.y)
            if 9.0 <= distance <= 25.0 and not controller.grid.is_blocked(
                    int(x), int(y)):
                candidates.append((x, y, distance))
        # If authored edge lanes are unavailable, search radial approach
        # points. Never spawn within nine tiles or inside blocked geometry.
        if not candidates:
            for index in range(32):
                angle = math.tau * index / 32.0
                radius = 11.0 + (index % 4) * 2.0
                x = player.x + math.cos(angle) * radius
                y = player.y + math.sin(angle) * radius
                if not (1.0 <= x < world.W - 1 and
                        1.0 <= y < world.H - 1):
                    continue
                if controller.grid.is_blocked(int(x), int(y)):
                    continue
                candidates.append((x, y, radius))
        if not candidates:
            return None
        # Randomise among valid lanes to avoid a predictable spawn direction.
        random.shuffle(candidates)
        return candidates[0][0], candidates[0][1]

    def start_wave(self, player, controller, world) -> int:
        self.wave += 1
        self.difficulty_multiplier = 1.0 + min(4.0, (self.wave - 1) * 0.035)
        active = self._alive_total(controller)
        capacity = max(0, self.MAX_ACTIVE_WAVE_ENEMIES - active)
        requested = min(6 + self.wave * 2, 24, capacity)
        types = ["regular"] * 6
        if self.wave >= 2:
            types += ["fast", "crawler"]
        if self.wave >= 4:
            types += ["exploder", "stalker"]
        if self.wave >= 6:
            types += ["armored", "screamer"]
        if self.wave >= 9:
            types += ["tank"]
        spawned = 0
        used = []
        for index in range(requested):
            position = self._spawn_position(player, controller, world)
            if position is None:
                break
            # Spread a wave across available lanes; avoid stacking spawn points.
            if used and all(math.hypot(position[0] - x, position[1] - y) < 3.0
                            for x, y in used):
                alternatives = [p for p in candidates_for_spawn(player, controller, world)
                                if all(math.hypot(p[0] - x, p[1] - y) >= 3.0
                                       for x, y in used)]
                if alternatives:
                    position = random.choice(alternatives)
            used.append(position)
            ztype = random.choice(types)
            zombie = controller.add_zombie(None, position[0], position[1], ztype)
            # Scale per-instance stats only; global archetype definitions stay
            # unchanged for other systems and for future runs.
            zombie.max_hp *= self.difficulty_multiplier
            zombie.hp = zombie.max_hp
            zombie.damage *= 1.0 + min(1.5, (self.wave - 1) * 0.018)
            zombie.speed *= 1.0 + min(0.35, (self.wave - 1) * 0.006)
            spawned += 1
        self._intermission = 0.0
        self._wave_notice = True
        self.notify(f"WAVE {self.wave}  •  INCOMING INFECTED: {spawned}", 4.0)
        return spawned

    def update(self, dt: float, player, controller, world) -> None:
        dt = max(0.0, min(float(dt), 0.25))
        self.time += dt
        self.message_timer = max(0.0, self.message_timer - dt)
        if self.state != "playing":
            return
        self.objective = "SURVIVE THE FOREST"
        self.difficulty_multiplier = 1.0 + min(4.0, (self.wave - 1) * 0.035)
        alive = self._alive_total(controller)
        if alive > 0:
            self._intermission = 0.0
            self._wave_notice = False
            return
        if self._intermission <= 0.0:
            self._intermission = self.INTERMISSION_SECONDS
            self.notify("AREA CLEAR — SCAVENGE AND PREPARE", self.INTERMISSION_SECONDS)
            return
        self._intermission -= dt
        if self._intermission <= 0.0:
            self.start_wave(player, controller, world)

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
