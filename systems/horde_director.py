"""Performance-bounded, sound-attracted horde pressure director."""
from __future__ import annotations

import math
import random


class HordeDirector:
    """Turns sustained noise into delayed, varied threats from safe lanes."""

    def __init__(self, seed=None) -> None:
        self.rng = random.Random(seed)
        self.noise_exposure = 0.0
        self.cooldown = 0.0
        self.hordes_spawned = 0
        self.last_spawn_count = 0

    def update(self, dt, player, controller, survival_time=0.0,
               noise_radius=0.0, noise_timer=0.0):
        dt = max(0.0, min(float(dt), 0.25))
        self.cooldown = max(0.0, self.cooldown - dt)
        loud = noise_radius >= 15.0 and noise_timer > 0.0
        if loud:
            self.noise_exposure = min(8.0, self.noise_exposure + dt)
        else:
            self.noise_exposure = max(0.0, self.noise_exposure - dt * 0.65)

        if self.noise_exposure < 2.2 or self.cooldown > 0:
            return 0

        elapsed = max(0.0, float(survival_time))
        requested = 3 + min(8, int(elapsed / 150.0))
        active = sum(1 for zombie in controller.zombies if zombie.alive)
        capacity = max(0, min(requested, 40 - active))
        if capacity <= 0:
            self.noise_exposure = 0.0
            self.cooldown = 20.0
            return 0

        points = list(getattr(controller, "_spawn_points", ()))
        if not points:
            points = [(2, 2), (2, controller.h - 3),
                      (controller.w - 3, 2), (controller.w - 3, controller.h - 3)]
        candidates = []
        for point in points:
            x, y = float(point[0]), float(point[1])
            distance = math.hypot(x - player.x, y - player.y)
            if 9.0 <= distance <= 26.0 and not controller.grid.is_blocked(int(x), int(y)):
                candidates.append((x, y))
        for index in range(24):
            angle = math.tau * index / 24.0
            radius = 12.0 + (index % 4) * 2.0
            x = player.x + math.cos(angle) * radius
            y = player.y + math.sin(angle) * radius
            if 1.0 <= x < controller.w - 1 and 1.0 <= y < controller.h - 1:
                if not controller.grid.is_blocked(int(x), int(y)):
                    candidates.append((x, y))

        self.rng.shuffle(candidates)
        chosen = []
        for candidate in candidates:
            if all(math.hypot(candidate[0] - other[0],
                              candidate[1] - other[1]) >= 4.0
                   for other in chosen):
                chosen.append(candidate)
            if len(chosen) >= capacity:
                break

        # Noise-attracted hordes can reinforce the complete infected roster.
        # Dedicated archetypes remain common; specialist threats gain weight
        # as the run progresses instead of being omitted from this spawn path.
        pool = (
            ["regular"] * 5 + ["survey"] * 3 + ["ranger"] * 2
            + ["relay"] * 2 + ["waterfall"] * 2
            + ["bunker", "shrine", "stone", "fast", "crawler"]
        )
        if elapsed >= 120:
            pool += ["exploder", "stalker", "screamer"]
        if elapsed >= 240:
            pool += ["armored", "tank"]
        spawned = 0
        for x, y in chosen:
            controller.add_zombie(None, x, y, self.rng.choice(pool))
            spawned += 1

        self.noise_exposure = 0.0
        self.cooldown = max(24.0, 48.0 - min(16.0, elapsed / 180.0))
        if spawned:
            self.hordes_spawned += 1
        self.last_spawn_count = spawned
        return spawned
