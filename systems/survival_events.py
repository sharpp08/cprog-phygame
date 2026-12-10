"""Random survival events with no story, clue or investigation objectives."""
from __future__ import annotations

import math
import random


class SurvivalEventDirector:
    """Injects occasional optional threats and supply opportunities."""

    def __init__(self, seed=None) -> None:
        self.rng = random.Random(seed)
        self.timer = self.rng.uniform(75.0, 115.0)
        self.events_triggered = 0

    def _remote_clear_position(self, player, world_manager):
        world = world_manager.world
        grid = world_manager.grid
        for _ in range(80):
            x = self.rng.randint(2, world.W - 3)
            y = self.rng.randint(2, world.H - 3)
            if grid.is_blocked(x, y):
                continue
            if math.hypot(x - player.x, y - player.y) < 12.0:
                continue
            if any(z.alive and math.hypot(x - z.x, y - z.y) < 4.0
                   for z in world_manager.controller.zombies):
                continue
            return float(x), float(y)
        return None

    def update(self, dt, player, world_manager, progression):
        self.timer -= max(0.0, min(float(dt), 0.25))
        if self.timer > 0.0:
            return None
        self.timer = self.rng.uniform(85.0, 135.0)
        self.events_triggered += 1
        event = self.rng.choice(("distress", "lights", "cache"))
        controller = world_manager.controller
        position = self._remote_clear_position(player, world_manager)

        if event == "distress":
            progression.notify(
                "DISTRESS SIGNAL — INFECTED ARE GATHERING BEYOND THE TREES.", 5.0)
            if position is not None:
                for _ in range(self.rng.randint(2, 4)):
                    spawn = self._remote_clear_position(player, world_manager)
                    if spawn is None:
                        break
                    controller.add_zombie(None, spawn[0], spawn[1],
                                           self.rng.choice(("regular", "regular", "fast")))
        elif event == "lights":
            progression.notify(
                "MYSTERIOUS LIGHTS FLICKER BETWEEN THE TREES. SOMETHING MOVES.", 5.0)
            if position is not None:
                controller.add_zombie(None, position[0], position[1], "stalker")
        else:
            progression.notify(
                "ABANDONED SURVIVOR CACHE REPORTED — SCAVENGE THE FOREST.", 5.0)
            world_manager._supply_respawn_timer = 0.0
            world_manager.update_supply_respawn(0.0, player)
        return event
