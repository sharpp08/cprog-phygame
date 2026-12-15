"""Zombie behaviour: detection, pursuit, pathing, attacking and death.

:class:`ZombieController` owns the live zombie list and drives each zombie's
per-frame decision.  Pathfinding is delegated to :class:`systems.navigation.
Navigation`, audio and particles are injected so this module stays testable.

Aggression model
----------------
Every archetype keeps its own speed, damage, cooldown and attack personality
(``config.ZOMBIE_TYPES``).  On top of that the controller applies a global
:class:`config.AGGRESSION_TIERS` tier derived from the survivor's sanity:
``calm`` -> ``alert`` -> ``hunting`` -> ``frenzy``.  Tiers only scale pursuit
speed, perception, cooldowns, memory and hearing; base damage and HP are never
touched.  A per-monster ``RAGE`` overdrive layers faster wind-ups on top of
frenzy when the survivor is close, badly hurt or deeply broken.

Attacks are committed telegraphs: the monster winds up (readable animation),
deals damage exactly once at the strike frame, then recovers.  A line-of-sight
raycast keeps claws from reaching through trees, rocks and walls.
"""
from __future__ import annotations

import math
import random
from typing import TYPE_CHECKING, List, Optional, Tuple

import config

if TYPE_CHECKING:
    from entities.zombie import Zombie


class ZombieController:
    # Seconds each emergence style takes to fully materialise.
    _EMERGE_TIME = {"ground": 1.5, "fog": 2.1, "forest": 1.7}
    # Reaches an attack may lunge past its nominal range (still LOS-checked).
    _ATTACK_RANGE_SCALE = {
        "swipe": 1.15, "lunge": 1.20, "heavy": 1.25, "crawl": 1.15,
        "burst": 1.30, "call": 1.10, "cleave": 1.25, "ambush": 1.20,
    }
    # Styles that physically dash forward during their wind-up.
    _LUNGE_STYLES = {"lunge": 1.55, "crawl": 1.30, "burst": 1.45,
                     "ambush": 1.50}
    # Base seconds between audible footsteps, per archetype.
    _STEP_INTERVAL = {
        "fast": 0.34, "crawler": 0.42, "stalker": 0.36, "exploder": 0.50,
        "regular": 0.58, "screamer": 0.60, "armored": 0.78, "tank": 0.95,
    }

    def __init__(self, grid, nav, w: int, h: int) -> None:
        self.grid = grid
        self.nav = nav
        self.w = w
        self.h = h
        self.zombies: List = []
        self._spawn_points: List[Tuple[int, int]] = []
        self._groan_timer = 0.0
        self.sanity = 100.0  # mirrored from SurvivalSystem once per simulation step
        self.player_hp = 100.0  # mirrored from the player for RAGE conditions
        self.aggression_level = 0
        self.aggression_name = "calm"
        self._audio = None
        self._particles = None
        self._player = None
        self._world = None
        self.noise_pos = None
        self.noise_radius = 0.0
        self.noise_timer = 0.0
        self.safe_zones = []
        self.rain_amount = 0.0
        # Monotonic tick used for cheap distance-based AI level-of-detail.
        self._ai_tick = 0
        self._lod_stride = 3
        self._lod_distance2 = 38.0 * 38.0
        self._pressure_timer = random.uniform(22.0, 34.0)

    # ------------------------------------------------------------------
    def set_context(self, player, audio, particles,
                    spawn_points: List[Tuple[int, int]],
                    world=None) -> None:
        self._player = player
        self._audio = audio
        self._particles = particles
        self._world = world
        self._spawn_points = spawn_points

    def emit_noise(self, x: float, y: float, radius: float,
                   duration: float = 1.0) -> None:
        """Let nearby zombies investigate a loud player action."""
        self.noise_pos = (float(x), float(y))
        self.noise_radius = max(self.noise_radius, float(radius))
        self.noise_timer = max(self.noise_timer, float(duration))

    # ------------------------------------------------------------------
    def _tier(self) -> Tuple[int, dict]:
        """Return ``(level, tier)`` for the current sanity.

        Tiers are ordered by descending ``min_sanity`` so the first match is
        the most intense tier the survivor currently qualifies for.
        """
        sanity = max(0.0, min(100.0, float(self.sanity)))
        for index, tier in enumerate(config.AGGRESSION_TIERS):
            if sanity >= tier["min_sanity"]:
                self.aggression_level = index
                self.aggression_name = tier["name"]
                return index, tier
        self.aggression_level = len(config.AGGRESSION_TIERS) - 1
        self.aggression_name = config.AGGRESSION_TIERS[-1]["name"]
        return self.aggression_level, config.AGGRESSION_TIERS[-1]

    def _is_enraged(self, z, distance: float, level: int) -> bool:
        if level < len(config.AGGRESSION_TIERS) - 1:
            return False
        return (self.player_hp <= config.MONSTER_RAGE_HP
                or self.sanity <= config.MONSTER_RAGE_SANITY
                or distance <= config.MONSTER_RAGE_DISTANCE)

    def _player_isolated(self, p) -> bool:
        """True when the survivor is outside every safe pocket."""
        for sx, sy, radius in self.safe_zones:
            if (p.x - sx) ** 2 + (p.y - sy) ** 2 <= radius * radius:
                return False
        return True

    # ------------------------------------------------------------------
    def add_zombie(self, z, x: float, y: float, ztype: str = "regular",
                   emerge: bool = True, style: str = None,
                   duration: float = None) -> "Zombie":
        from entities.zombie import Zombie
        z = Zombie(x, y, ztype)
        if self._world is not None:
            z.z = self._world.height_at(x, y) * config.TERRAIN_HEIGHT_SCALE
        z._repath_cd = random.uniform(0.4, 0.8)
        z._tx = self._player.x if self._player else x
        z._ty = self._player.y if self._player else y
        # Golden-angle approach slots spread a group around the survivor
        # instead of letting every infected converge on the same line.
        z._flank_offset = ((len(self.zombies) * 2.399963) % 1.2566) - 0.6283
        z._flank_radius = 0.78 + (len(self.zombies) % 3) * 0.12
        z._slot_phase = (len(self.zombies) * 0.72) % math.tau
        if style is None:
            style = self._pick_emerge_style(x, y)
        if emerge:
            z.begin_emergence(style,
                              duration if duration else self._EMERGE_TIME[style])
        else:
            z.spawning = False
            z.state = "pursue"
        self.zombies.append(z)
        if self._audio:
            self._audio.play("zombie_emerge" if style in ("fog", "forest")
                             else "zombie_groan")
        return z

    def _pick_emerge_style(self, x: float, y: float) -> str:
        """Choose a cinematic spawn variant from the local environment.

        Fog over water, forest ambush next to dense cover, otherwise the
        classic ground emergence.
        """
        w = self._world
        if w is not None:
            tile = w.tiles[int(y)][int(x)]
            if tile in (config.T_WATER, config.T_LILY, config.T_BRIDGE):
                return "fog"
            near_cover = any(
                o.kind in ("tree", "bush")
                for o in w.cull_obstacles(int(x) - 1, int(y) - 1,
                                          int(x) + 1, int(y) + 1, 0.0))
            if near_cover:
                return "forest"
        return "ground"

    def _roll_ztype(self) -> str:
        weights = [("regular", 0.40), ("fast", 0.19), ("tank", 0.08),
                   ("crawler", 0.08), ("exploder", 0.06),
                   ("screamer", 0.05), ("armored", 0.06), ("stalker", 0.08)]
        r = random.random()
        acc = 0.0
        for name, w in weights:
            acc += w
            if r <= acc:
                return name
        return "regular"

    def spawn_random(self) -> Optional["Zombie"]:
        return self.spawn_near(random.choice(self._spawn_points)
                               if self._spawn_points else (2, 2))

    def spawn_near(self, pos: Tuple[int, int]) -> Optional["Zombie"]:
        """Spawn a zombie at the best spawn point closest to ``pos``."""
        if not self._spawn_points:
            self._spawn_points = [(2, 2), (2, self.h - 3),
                                  (self.w - 3, 2), (self.w - 3, self.h - 3)]
        best = min(self._spawn_points,
                   key=lambda s: (s[0] - pos[0]) ** 2 + (s[1] - pos[1]) ** 2)
        x, y = best[0] + random.uniform(-0.5, 0.5), \
            best[1] + random.uniform(-0.5, 0.5)
        z = self.add_zombie(None, x, y, self._roll_ztype())
        if self._audio:
            self._audio.play("zombie_groan")
        return z

    # ------------------------------------------------------------------
    def update(self, dt: float) -> None:
        p = self._player
        if p is None:
            return
        self.noise_timer = max(0.0, self.noise_timer - dt)
        if self.noise_timer <= 0:
            self.noise_radius = 0.0
            self.noise_pos = None
        level, tier = self._tier()
        # Ambient vocals are spaced by the current tier so a frenzy sounds
        # denser without turning into a continuous loop.
        self._groan_timer -= dt
        if self._groan_timer <= 0 and self.zombies:
            self._groan_timer = random.uniform(tier["growl_min"],
                                               tier["growl_max"])
            self._ambient_vocal(p)
        self._update_pressure(dt, p)
        self._ai_tick += 1
        for z in self.zombies:
            # Still emerging: let the spawn cinematics run, no AI yet.
            if z.spawning:
                z.update(dt)
                self._emit_spawn_fx(z)
                continue
            z._tx, z._ty = p.x, p.y
            z.update(dt)
            # Footsteps carry distance information to the survivor.
            if z.moving:
                self._update_footsteps(z, p)

            # Level of detail: infected far beyond the camera only need a
            # decision every few frames. Their elapsed time is accumulated so
            # the deferred step still integrates the same distance, which keeps
            # distant groups advancing at the correct speed.
            far = ((z.x - p.x) ** 2 + (z.y - p.y) ** 2) > self._lod_distance2
            if far:
                z._lod_dt = getattr(z, "_lod_dt", 0.0) + dt
                z._lod_phase = getattr(z, "_lod_phase", 0) + 1
                if z._lod_phase % self._lod_stride:
                    if self._world is not None:
                        z.z = (self._world.height_at(z.x, z.y)
                               * config.TERRAIN_HEIGHT_SCALE)
                    continue
                step, z._lod_dt = z._lod_dt, 0.0
            else:
                z._lod_dt = 0.0
                z._lod_phase = 0
                step = dt

            self._behaviour(z, step, p)
            if self._world is not None:
                z.z = self._world.height_at(z.x, z.y) * config.TERRAIN_HEIGHT_SCALE
            # Refresh the selected pose after AI/movement without advancing
            # timers twice; animation now reflects this step's resolved travel.
            z.update(0.0)
        self.zombies = [z for z in self.zombies if z.alive]

    # ------------------------------------------------------------------
    def _emit_spawn_fx(self, z) -> None:
        """Cinematic particle cues while a zombie materialises."""
        if not z.spawn_particles:
            return
        if self._particles is None:
            return
        prog = z.emerge_t
        style = z.emerge_style
        if style == "ground" and prog < 0.6:
            # Dirt churns as the body breaks the surface.
            self._particles.burst(
                "smoke", z.x, z.y, 0.1, 2, (90, 70, 50),
                speed=0.5, life=0.7, size=4.0, upward=True)
            z.spawn_particles = False
        elif style == "fog" and prog > 0.15 and prog < 0.85:
            # Thick fog gathers around the silhouette.
            self._particles.burst(
                "smoke", z.x, z.y, 0.3, 1, (150, 165, 175),
                speed=0.3, life=1.2, size=6.0)
        elif style == "forest" and prog > 0.4 and prog < 0.9:
            # Leaves scatter as it breaks the cover.
            self._particles.burst(
                "leaf", z.x, z.y, 0.4, 2, (150, 110, 55),
                speed=0.6, life=0.8, size=2.0)

    def _separation(self, z, dt: float):
        """Steer away from nearby zombies to avoid stacking/clumping."""
        sx = sy = 0.0
        count = 0
        for index, other in enumerate(self.zombies):
            if other is z or not other.alive or getattr(other, "spawning", False):
                continue
            dx = z.x - other.x
            dy = z.y - other.y
            d2 = dx * dx + dy * dy
            min_d = z.radius + other.radius + 0.15
            if d2 < min_d * min_d:
                if d2 <= 1e-6:
                    # Coincident centres have no geometric separation vector.
                    # Use a stable per-pair direction so overlap is resolved
                    # deterministically instead of allowing permanent stacking.
                    angle = (index + 1) * 2.399963229728653 + z.x * 0.37 + z.y * 0.61
                    dx, dy, d = math.cos(angle), math.sin(angle), 1.0
                    push = 1.0
                else:
                    d = math.sqrt(d2)
                    push = (min_d - d) / min_d
                sx += (dx / d) * push
                sy += (dy / d) * push
                count += 1
        if count:
            return sx, sy
        return 0.0, 0.0

    # ------------------------------------------------------------------
    def _behaviour(self, z, dt: float, p) -> None:
        if not z.alive:
            return
        level, tier = self._tier()
        d = z.dist((p.x, p.y))
        sanity_pressure = 1.0 - max(0.0, min(100.0, self.sanity)) / 100.0
        z.aggression_level = level
        z.enraged = self._is_enraged(z, d, level)
        # temporary safe zone: lose trail while survivor hides in start camp
        if any(((p.x - sx) ** 2 + (p.y - sy) ** 2) <= radius ** 2
               for sx, sy, radius in self.safe_zones):
            z.state = "wandering"
            z.search_timer = 0.0
            z.apply_move(0.0, 0.0, dt, self.grid)
            return
        # stagger interrupts actions briefly
        z.stagger_timer = max(0.0, getattr(z, "stagger_timer", 0.0) - dt)
        if z.stagger_timer > 0:
            z.state = "staggering"
            z.apply_move(0.0, 0.0, dt, self.grid)
            return

        # noise investigation (hearing improves with tier and each type)
        noise_target = None
        if self.noise_pos is not None and self.noise_timer > 0:
            nd = ((z.x - self.noise_pos[0]) ** 2 +
                  (z.y - self.noise_pos[1]) ** 2) ** 0.5
            hearing = tier["hearing"] * float(z.spec.get("hearing", 1.0))
            masked_radius = self.noise_radius * hearing * (
                1.0 - 0.28 * self.rain_amount)
            if nd <= masked_radius:
                noise_target = self.noise_pos

        # detection + memory
        can_see = self._can_see_player(z, p, d)
        z._scream_timer = max(0.0, getattr(z, "_scream_timer", 0.0) - dt)
        if can_see:
            z.last_known = (p.x, p.y)
            z.search_timer = max(getattr(z, "search_timer", 0.0),
                                 3.5 * tier["search"])
            z.suspicion = min(1.0, getattr(z, "suspicion", 0.0)
                              + dt * (1.5 + 0.35 * level))
            z.alerted = True
            z._search_goal = None
            # group alert: nearby zombies react
            self._alert_nearby(z, 6.0 + 0.8 * level)
            if z.ztype == "screamer" and z._scream_timer <= 0.0:
                z._scream_timer = max(6.0, 18.0 - 3.0 * level)
                self._alert_nearby(z, 14.0 + 2.0 * level)
                self._play_voice(z, "zombie_scream", p, gain=1.0)
        else:
            z.suspicion = max(0.0, getattr(z, "suspicion", 0.0)
                              - dt * max(0.05, 0.40 - 0.09 * level))
            z.search_timer = max(0.0, getattr(z, "search_timer", 0.0) - dt)
        # Loud actions raise suspicion and hand the pack the noise source as
        # a search anchor, so a briefly unseen survivor is still hunted.
        if noise_target is not None and not can_see:
            z.suspicion = max(getattr(z, "suspicion", 0.0), 0.55)
            z.alerted = True
            if self.noise_radius >= 12.0:
                z.last_known = noise_target
                z.search_timer = max(getattr(z, "search_timer", 0.0),
                                     2.2 * tier["search"])

        # Committed attacks resolve on their own clock before a new decision.
        if z.state == "attack":
            self._update_attack(z, dt, p, sanity_pressure, tier, level)
            return

        # A monster adjacent to its prey may still be recovering; it holds
        # and faces them instead of shoving through the player model.
        if (can_see and d <= z.attack_range * 1.45
                and z._attack_timer > 0.0):
            z.state = "pursue"
            z.face_target(p.x, p.y, dt, 8.0)
            z.apply_move(0.0, 0.0, dt, self.grid)
            return

        reach = z.attack_range * self._ATTACK_RANGE_SCALE.get(
            z.attack_style, 1.15)
        if can_see and d <= reach and z._attack_timer <= 0.0:
            self._begin_attack(z, p, tier, level, sanity_pressure)
            self._update_attack(z, dt, p, sanity_pressure, tier, level)
            return

        # state selection
        if can_see:
            z.state = "pursue"
        elif noise_target is not None:
            z.state = "investigating"
        elif z.ztype == "stalker" and z.search_timer > 0:
            z.state = "stalking"
        elif z.suspicion > 0.35:
            z.state = "investigating"
        elif z.search_timer > 0 and getattr(z, "last_known", None):
            z.state = "searching"
        elif z.suspicion > 0.10 and getattr(z, "last_known", None):
            z.state = "alert"
        elif z.wander_target is not None or z.repath_timer > 0:
            z.state = "wandering"
        else:
            z.state = "idle"

        if z.state in ("pursue", "investigating", "searching",
                       "stalking", "alert"):
            z.repath_timer -= dt
            if z.state == "pursue":
                target = self._pursuit_target(z, p, tier, level, d)
            elif z.state == "investigating" and noise_target is not None:
                target = noise_target
            elif z.state == "searching":
                target = self._search_goal_point(z, tier, level, dt)
            else:
                target = getattr(z, "last_known", (p.x, p.y))
            if ((target[0] - z.x) ** 2 + (target[1] - z.y) ** 2) < 0.20:
                z.apply_move(0.0, 0.0, dt, self.grid)
                if z.state == "searching":
                    # Keep sweeping the last-known area instead of freezing.
                    z._search_goal = None
                    z.search_timer = max(0.0, z.search_timer - dt * 1.5)
                    z.repath_timer = 0.0
                elif z.state == "investigating":
                    z.search_timer = max(0.0, z.search_timer - dt * 2.0)
                return
            if z.repath_timer <= 0 or z.path is None:
                z._tx, z._ty = target[0], target[1]
                self.nav.plan(z)
                z.repath_timer = z._repath_cd
            vx, vy = self.nav.velocity(z, target[0], target[1])
            if abs(vx) + abs(vy) < 1e-8:
                # stuck: force a short wander repath
                z.path = None
                z.repath_timer = 0.0
                return
            sx, sy = self._separation(z, dt)
            vx += sx * 0.9
            vy += sy * 0.9
            spd_mult = self._speed_multiplier(z, tier, level,
                                              sanity_pressure, d)
            # As sanity collapses, pursuit becomes less coordinated and more
            # violent: infected weave unpredictably while closing the gap.
            if sanity_pressure > 0.25:
                wobble = math.sin(self._ai_tick * 0.31 + z.x * 1.7 + z.y) \
                         * (0.30 + 0.12 * level) * sanity_pressure
                cs, sn = math.cos(wobble), math.sin(wobble)
                vx, vy = vx * cs - vy * sn, vx * sn + vy * cs
            z.apply_move(vx, vy, dt, self.grid,
                         speed_multiplier=spd_mult,
                         accel_scale=1.0 + 0.22 * level)
        else:  # idle / wandering
            z.repath_timer -= dt
            if z.wander_target is None or z.repath_timer <= 0:
                z.wander_target = self._rand_walk_target(z)
                z.path = self.nav.a_star((int(z.x), int(z.y)),
                                          z.wander_target)
                z.path_i = 0
                z.repath_timer = random.uniform(1.5, 3.5)
            if z.path:
                vx, vy = self.nav.velocity(z, z.wander_target[0],
                                            z.wander_target[1])
                # Calm packs amble; once sanity breaks they roam with purpose.
                wander_speed = 0.45 + 0.10 * level
                z.apply_move(vx * wander_speed, vy * wander_speed,
                             dt, self.grid)

    # ------------------------------------------------------------------
    def _pursuit_target(self, z, p, tier, level, distance):
        """Steer to a flanking slot rather than directly onto the survivor."""
        bearing = math.atan2(z.y - p.y, z.x - p.x)
        lane = max(-1.0, min(1.0,
                             getattr(z, "_flank_offset", 0.0) / 0.6283))
        spread = float(z.spec.get("flank", 0.55)) * (
            0.80 + 0.35 * level) * (tier["flank"] / 0.55)
        spread = max(0.15, min(1.20, spread))
        angle = bearing + lane * spread
        radius = getattr(z, "_flank_radius", 0.9)
        if z.ztype == "stalker":
            flashlight = bool(getattr(p, "flashlight_on", True))
            vulnerable = (bool(getattr(p, "crouching", False))
                          or not flashlight
                          or getattr(p, "hp", 100.0) <= 50.0
                          or self.sanity <= 40.0)
            if vulnerable:
                radius = max(0.7, radius * 0.72)
            else:
                # Circle at a standoff distance; back off if it drifted close.
                radius = 4.2 + 0.5 * abs(lane)
                if distance < 3.0:
                    radius = 5.0
        elif z.ztype == "screamer":
            radius = max(0.8, radius)
        return p.x + math.cos(angle) * radius, p.y + math.sin(angle) * radius

    def _speed_multiplier(self, z, tier, level, sanity_pressure, distance):
        hunt = float(z.spec.get("chase", 1.0)) * tier["speed"]
        hunt *= 1.0 + 0.16 * sanity_pressure
        state = z.state
        if state == "stalking":
            hunt *= 0.62
        elif state == "alert":
            hunt *= 0.35
        elif state == "investigating":
            hunt *= 0.92
        elif state == "searching":
            hunt *= 0.82
        elif state == "pursue" and distance < 6.0:
            hunt *= 1.04 + 0.03 * level
        if z.enraged:
            hunt *= 1.12
        if z.ztype == "screamer" and self._screamer_emboldened(z, distance):
            hunt *= 1.25
        return max(0.1, min(2.0, hunt))

    def _screamer_emboldened(self, z, distance: float) -> bool:
        """A screamer turns on the survivor when it has no pack to hide behind."""
        if not self._player_isolated(self._player):
            return False
        if distance > 12.0:
            return False
        allies = sum(
            1 for other in self.zombies
            if other is not z and other.alive
            and not getattr(other, "spawning", False)
            and other.dist((z.x, z.y)) < 8.0)
        return allies == 0

    # ------------------------------------------------------------------
    def _begin_attack(self, z, p, tier, level, sanity_pressure) -> None:
        windup = z.attack_windup * tier["windup"]
        recover = z.attack_recover
        if z.enraged:
            windup *= 0.85
            recover *= 0.72
        z.begin_attack(windup, recover)
        z._tx, z._ty = p.x, p.y
        z.face_target(p.x, p.y, 0.1, strength=20.0)
        # A short vocal telegraph on some attacks; never every swing.
        if z._voice_timer <= 0.0:
            z._voice_timer = random.uniform(2.6, 5.5)
            if random.random() < 0.55:
                sfx = getattr(self._audio, "sfx", {}) if self._audio else {}
                name = ("zombie_growl" if z.enraged and "zombie_growl" in sfx
                        else "zombie_groan")
                self._play_voice(z, name, p, gain=0.45)

    def _update_attack(self, z, dt, p, sanity_pressure, tier, level) -> None:
        """Drive a committed attack: wind-up, one strike, recovery."""
        z.face_target(p.x, p.y, dt, 11.0)
        style = z.attack_style
        dashing = (style in self._LUNGE_STYLES
                   and not z.attack_struck
                   and z.attack_t < z.attack_windup)
        if dashing:
            dx, dy = p.x - z.x, p.y - z.y
            length = math.hypot(dx, dy)
            if length > 0.2:
                dash = self._LUNGE_STYLES[style] * (1.0 + 0.10 * level)
                z.apply_move(dx / length, dy / length, dt, self.grid,
                             speed_multiplier=dash, accel_scale=1.7)
            else:
                z.apply_move(0.0, 0.0, dt, self.grid)
        else:
            z.apply_move(0.0, 0.0, dt, self.grid)

        if not z.attack_struck and z.attack_t >= z.attack_windup:
            z.attack_struck = True
            self._resolve_attack(z, p, sanity_pressure, level)
            if not z.alive:
                return

        if z.attack_t >= z.attack_windup + z.attack_recover:
            z.state = "pursue"
            z.attack_struck = False
            cooldown = z.attack_cd * tier["attack_cd"]
            if z.enraged:
                cooldown *= 0.82
            z._attack_timer = max(z._attack_timer, cooldown)

    def _resolve_attack(self, z, p, sanity_pressure, level) -> None:
        """Apply at most one hit, behind a wall/cover check."""
        style = z.attack_style
        reach = z.attack_range * self._ATTACK_RANGE_SCALE.get(style, 1.15)
        distance = z.dist((p.x, p.y))
        if distance > reach:
            return
        if not self._line_clear(z.x, z.y, p.x, p.y):
            # The survivor slipped behind a trunk or wall: no damage through it.
            return
        damage = z.damage * (1.0 + 0.20 * sanity_pressure)
        if style == "burst" and distance < 1.6:
            damage *= 1.6
        p.take_damage(damage)
        self._play_voice(z, "zombie_hit", p, gain=0.9)
        if self._particles:
            self._particles.burst(
                "blood", p.x, p.y, 0.4, 6 if style != "heavy" else 9,
                (150, 30, 30), speed=1.2, life=0.5, upward=True)
        if style == "burst":
            self._explode(z, p)
        elif style in ("heavy", "cleave") and self._particles:
            self._particles.burst(
                "smoke", z.x, z.y, 0.2, 3, (90, 88, 80),
                speed=0.5, life=0.5, size=4.0, upward=True)

    def _explode(self, z, p) -> None:
        """One-shot detonation for the exploder archetype."""
        if self._particles:
            self._particles.burst("smoke", z.x, z.y, 0.5, 14, (160, 120, 60),
                                  speed=1.8, life=0.6, upward=True)
            self._particles.burst("spark", z.x, z.y, 0.7, 18, (255, 170, 70),
                                  speed=2.4, life=0.5, size=4.0)
        if self._audio:
            self._audio.play("explosion")
        # The blast also tears into other infected - pack positioning matters.
        for other in self.zombies:
            if other is z or not other.alive or getattr(other, "spawning", False):
                continue
            dd = other.dist((z.x, z.y))
            if dd <= 2.4:
                other.on_hit(28.0 * (1.0 - 0.5 * dd / 2.4), None,
                             knock_dir=(other.x - z.x, other.y - z.y))
        z.hp = 0
        z.alive = False
        z.spawning = False
        z.state = "dead"
        z.death_stagger = 0.4
        z._corpse_t = 0.9

    # ------------------------------------------------------------------
    def _search_goal_point(self, z, tier, level, dt):
        """Pick successive points around the last-known position."""
        z._search_retarget = max(0.0,
                                 getattr(z, "_search_retarget", 0.0) - dt)
        goal = getattr(z, "_search_goal", None)
        lk = getattr(z, "last_known", (z.x, z.y))
        stale = (goal is None or z._search_retarget <= 0.0
                 or ((goal[0] - z.x) ** 2 + (goal[1] - z.y) ** 2) < 0.25)
        if stale:
            radius = (float(z.spec.get("search_radius", 2.6))
                      + 0.7 * level) * (tier["search"] ** 0.5)
            angle = random.uniform(0.0, math.tau)
            px = lk[0] + math.cos(angle) * random.uniform(0.4, radius)
            py = lk[1] + math.sin(angle) * random.uniform(0.4, radius)
            if self.grid.is_blocked(int(px), int(py)):
                px, py = lk
            z._search_goal = (px, py)
            z._search_retarget = random.uniform(1.1, 2.0)
        return z._search_goal

    # ------------------------------------------------------------------
    def _can_see_player(self, z, player, distance=None) -> bool:
        """Check range, stealth, weather and solid geometry before detection."""
        distance = z.dist((player.x, player.y)) if distance is None else distance
        flashlight = bool(getattr(player, "flashlight_on", True))
        crouching = bool(getattr(player, "crouching", False))
        ztype = getattr(z, "ztype", "regular")
        level, tier = self._tier()
        sanity_pressure = 1.0 - max(0.0, min(100.0, self.sanity)) / 100.0
        # At critical sanity the infected seem to sense the survivor through
        # darkness, overriding their normal reduced vision without a lamp.
        range_scale = (1.12 if flashlight else 0.68) + 0.75 * sanity_pressure
        range_scale *= tier["detect"]
        if getattr(z, "enraged", False):
            range_scale *= 1.06
        if crouching:
            # Stalkers hunt low to the ground and are far less fooled by a
            # crouched silhouette than the shambling archetypes.
            range_scale *= 0.82 if ztype == "stalker" else 0.58
        if ztype == "screamer":
            # Screamers are the pack's lookouts: they notice movement first.
            range_scale *= 1.16
        range_scale *= 1.0 - 0.18 * max(0.0, min(1.0, self.rain_amount))
        if distance >= z.detect * range_scale:
            return False
        return self._line_clear(z.x, z.y, player.x, player.y)

    def _line_clear(self, x1: float, y1: float, x2: float, y2: float) -> bool:
        """True when no solid tile blocks the segment (sight and melee)."""
        distance = math.hypot(x2 - x1, y2 - y1)
        steps = max(1, int(distance / 0.45))
        for index in range(1, steps):
            t = index / steps
            x = x1 + (x2 - x1) * t
            y = y1 + (y2 - y1) * t
            if self.grid.is_blocked(int(x), int(y)):
                return False
        return True

    def _alert_nearby(self, source, radius: float) -> None:
        """Share last known player position with nearby zombies."""
        lk = getattr(source, "last_known", None)
        if lk is None:
            return
        r2 = radius * radius
        for z in self.zombies:
            if z is source or not z.alive or getattr(z, "spawning", False):
                continue
            dx = z.x - source.x
            dy = z.y - source.y
            if dx * dx + dy * dy <= r2:
                z.last_known = lk
                z.search_timer = max(getattr(z, "search_timer", 0.0), 2.0)
                z.suspicion = max(getattr(z, "suspicion", 0.0), 0.5)
                z.alerted = True
                z._search_goal = None
                if z.state in ("idle", "wandering"):
                    z.state = "investigating"

    def _rand_walk_target(self, z):
        for _ in range(6):
            tx = int(random.randint(2, self.w - 3))
            ty = int(random.randint(2, self.h - 3))
            if not self.grid.is_blocked(tx, ty):
                return tx, ty
        return int(z.x), int(z.y)

    # ------------------------------------------------------------------
    # Audio feedback
    # ------------------------------------------------------------------
    def _play_voice(self, z, name: str, p, gain: float = 1.0) -> None:
        """Spatially play a monster vocal without ever spamming it."""
        audio = self._audio
        if audio is None or name not in getattr(audio, "sfx", {}):
            return
        distance = z.dist((p.x, p.y))
        if hasattr(audio, "play_spatial"):
            relative_x = (z.x - p.x) - (z.y - p.y)
            # Attenuate by pushing the perceived distance further out.
            audio.play_spatial(name, relative_x,
                               distance + (1.0 - gain) * 12.0, 28.0)
        else:
            audio.play(name)

    def _ambient_vocal(self, p) -> None:
        """Sparse distant growls that communicate where the pack is."""
        nearest = None
        nearest_d = 1e9
        for z in self.zombies:
            if not z.alive or getattr(z, "spawning", False):
                continue
            d = z.dist((p.x, p.y))
            if d > 40.0:
                continue
            if d < nearest_d:
                nearest, nearest_d = z, d
        if nearest is None:
            return
        audio = self._audio
        sfx = getattr(audio, "sfx", {}) if audio is not None else {}
        name = "zombie_groan"
        if nearest.enraged and "zombie_growl" in sfx:
            name = "zombie_growl"
        elif nearest.ztype == "screamer" and random.random() < 0.18:
            name = "zombie_scream"
        self._play_voice(nearest, name, p, gain=0.75)

    def _update_footsteps(self, z, p) -> None:
        if z._step_timer > 0.0:
            return
        base = self._STEP_INTERVAL.get(z.ztype, 0.6)
        pace = max(0.6, min(1.8, 0.6 + z._actual_speed * 0.45))
        z._step_timer = base / pace * random.uniform(0.9, 1.1)
        audio = self._audio
        if audio is None or "zombie_step" not in getattr(audio, "sfx", {}):
            return
        distance = z.dist((p.x, p.y))
        if distance > 20.0:
            return
        relative_x = (z.x - p.x) - (z.y - p.y)
        if hasattr(audio, "play_spatial"):
            audio.play_spatial("zombie_step", relative_x, distance, 20.0)
        else:
            audio.play("zombie_step")

    # ------------------------------------------------------------------
    def _update_pressure(self, dt: float, p) -> None:
        """Low-sanity reinforcements from a distant lane (bounded)."""
        self._pressure_timer = max(0.0, self._pressure_timer - dt)
        if self._pressure_timer > 0.0:
            return
        self._pressure_timer = random.uniform(*config.MONSTER_PRESSURE_INTERVAL)
        if self.sanity > config.MONSTER_PRESSURE_MIN_SANITY:
            return
        if not self._spawn_points:
            return
        alive = [z for z in self.zombies
                 if z.alive and not getattr(z, "spawning", False)]
        cap = int(config.ZOMBIE_MAX_ACTIVE * config.MONSTER_PRESSURE_COUNT_CAP)
        if len(alive) >= cap:
            return
        nearest = min((z.dist((p.x, p.y)) for z in alive), default=999.0)
        if nearest < 14.0:
            return
        far = max(self._spawn_points,
                  key=lambda s: (s[0] - p.x) ** 2 + (s[1] - p.y) ** 2)
        if math.hypot(far[0] - p.x, far[1] - p.y) < \
                config.MONSTER_PRESSURE_MIN_DISTANCE:
            return
        self.add_zombie(None, float(far[0]), float(far[1]), self._roll_ztype())

    # ------------------------------------------------------------------
    def kill(self, z) -> int:
        """Remove a zombie; returns its score."""
        z.alive = False
        if self._particles:
            self._particles.burst(
                "blood", z.x, z.y, 0.3, 14, (120, 40, 30),
                speed=1.6, life=0.7, size=3.0, upward=True)
            self._particles.burst(
                "smoke", z.x, z.y, 0.2, 6, (80, 80, 80),
                speed=0.4, life=1.2, size=5.0)
        if self._audio:
            self._audio.play("zombie_die")
        return z.score

    @property
    def alive_count(self) -> int:
        return len([z for z in self.zombies if z.alive and not z.spawning])
