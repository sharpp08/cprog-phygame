"""The player character: movement, aiming and weapon/animation state."""
from __future__ import annotations

import math
from typing import List, Optional, Tuple

import config
from entities.entity_base import Entity
from entities.weapon import Weapon


class Player(Entity):
    def __init__(self, x: float, y: float,
                 weapons: Optional[List[Weapon]] = None) -> None:
        super().__init__(x, y, radius=config.PLAYER_RADIUS, z=0.0)
        self.kind = "player"
        self.hp = config.PLAYER_MAX_HP
        self.max_hp = config.PLAYER_MAX_HP
        self.weapons = weapons if weapons else [Weapon("pistol")]
        if "pistol" not in [w.kind for w in self.weapons]:
            self.weapons.insert(0, Weapon("pistol"))
        self.current = 0
        # Uninstalled field upgrades carried in the pack, keyed by attachment
        # id.  They are installed from the field inventory onto the equipped
        # weapon and persist with the run.
        self.attachment_inventory: dict = {}
        # Permanent run perks (progression levels) modify these scales.
        self.damage_multiplier = 1.0
        self.speed_multiplier = 1.0
        self.heal_multiplier = 1.0

        self.aim: Tuple[float, float] = (0.0, 0.0)
        self.facing = 1.0
        self._facing_target = 1.0
        self.speed = config.PLAYER_WALK_SPEED
        self.moving = False
        self.running = False
        self.crouching = False
        # Velocity is eased independently on each axis. Animation is driven by
        # measured post-collision displacement, never requested input, which
        # prevents feet cycling while pressed against geometry.
        self._velocity = (0.0, 0.0)
        self.actual_speed = 0.0
        self._move_amt = 0.0        # 0 (idle)..1 (full run)
        self._cur_speed = 0.0

        self.invuln = 0.0
        self.damage_timer = 0.0
        self.dmg_flash = 0.0
        self._shoot_flash = 0.0

        self.anim_state = "idle"
        self.prev_anim_state = "idle"
        self.prev_frame_index = 0
        self.anim_blend = 1.0
        self.anim_timer = 0.0
        self.frame_index = 0
        # Gait phase drives the cached eight-frame walk/run cycle (0..1).
        self._gait = 0.0
        # Footstep cadence: which foot hits next + stride accumulator.
        self._foot = 0.0
        self._stride = 0.0
        self._step_side = 0
        self.footstep_sound = False
        self._last_footstep_state = 0

    # ------------------------------------------------------------------
    @property
    def weapon(self) -> Weapon:
        return self.weapons[self.current]

    @property
    def dead(self) -> bool:
        return self.hp <= 0

    def select_weapon(self, index: int) -> None:
        self.current = index % len(self.weapons)

    def has_weapon(self, kind: str) -> bool:
        return any(w.kind == kind for w in self.weapons)

    def add_weapon(self, w: Weapon) -> None:
        if not self.has_weapon(w.kind):
            self.weapons.append(w)
            self.current = len(self.weapons) - 1

    # -- field upgrades -------------------------------------------------
    def add_attachment(self, attachment: str) -> bool:
        """Store one uninstalled field upgrade; False for unknown ids."""
        if attachment not in config.ATTACHMENT_TYPES:
            return False
        self.attachment_inventory[attachment] = \
            int(self.attachment_inventory.get(attachment, 0)) + 1
        return True

    def attachment_count(self) -> int:
        return sum(int(v) for v in self.attachment_inventory.values())

    def install_attachment(self, attachment: str,
                           weapon_index: int | None = None) -> bool:
        """Install a carried upgrade onto the equipped (or given) weapon."""
        index = self.current if weapon_index is None else int(weapon_index)
        if not (0 <= index < len(self.weapons)):
            return False
        if int(self.attachment_inventory.get(attachment, 0)) <= 0:
            return False
        if not self.weapons[index].install_attachment(attachment):
            return False
        remaining = int(self.attachment_inventory[attachment]) - 1
        if remaining > 0:
            self.attachment_inventory[attachment] = remaining
        else:
            self.attachment_inventory.pop(attachment, None)
        return True

    # ------------------------------------------------------------------
    def set_aim(self, dirx: float, diry: float) -> None:
        self.aim = (dirx, diry)
        # Left/right is judged on screen (isometric x is world x - y), so the
        # body and the torch arm face the same side as the flashlight beam.
        screen_dx = dirx - diry
        if abs(screen_dx) > 0.04:
            self._facing_target = -1.0 if screen_dx < 0 else 1.0
        # Facing is eased in update() so aim changes do not snap the sprite.

    def apply_movement(self, mv: Tuple[float, float], running: bool,
                       dt: float, grid, speed_scale: float = 1.0) -> None:
        """Accelerated movement; gait follows measured displacement.

        Velocity is eased toward the requested input so starting, stopping
        and turning feel natural instead of snapping.  The gait phase and
        footstep cadence advance from the actual post-collision distance
        travelled, which prevents foot sliding while blocked by geometry.
        """
        dt = max(0.0, min(float(dt), 0.1))
        requested = abs(mv[0]) + abs(mv[1]) > 1e-6
        # This flag is an edge event, not persistent animation state.
        self.footstep_sound = False
        target_speed = (config.PLAYER_RUN_SPEED if running
                        else config.PLAYER_WALK_SPEED) * max(0.2, min(1.0, speed_scale))
        target_speed *= max(0.5, min(2.0, float(self.speed_multiplier)))
        if requested:
            mag = math.hypot(mv[0], mv[1]) or 1.0
            target_vx = mv[0] / mag * target_speed
            target_vy = mv[1] / mag * target_speed
        else:
            target_vx = target_vy = 0.0

        vx, vy = self._velocity
        response = 16.0 if requested else 22.0
        blend = 1.0 - math.exp(-response * dt)
        vx += (target_vx - vx) * blend
        vy += (target_vy - vy) * blend
        if not requested and math.hypot(vx, vy) < 0.04:
            vx = vy = 0.0
        old_x, old_y = self.x, self.y
        self.x, self.y = grid.move_circle(
            (old_x, old_y), (vx * dt, vy * dt), self.radius)
        actual_dx = self.x - old_x
        actual_dy = self.y - old_y
        travelled = math.hypot(actual_dx, actual_dy)
        self.actual_speed = travelled / dt if dt > 0.0 else 0.0
        self._cur_speed = self.actual_speed
        # Collision-resolved velocity preserves wall sliding and clears blocked axes.
        self._velocity = ((actual_dx / dt, actual_dy / dt)
                          if dt > 0.0 else (0.0, 0.0))
        self.moving = self.actual_speed > 0.05
        self.running = (running and self.moving and
                        self.actual_speed > config.PLAYER_WALK_SPEED * 1.05)
        target_amt = min(1.0, self.actual_speed / config.PLAYER_RUN_SPEED)
        self._move_amt += (target_amt - self._move_amt) * blend

        # Aim has priority for a shooter. If there is no meaningful aim vector,
        # face the collision-resolved travel direction rather than requested
        # input, so wall sliding and diagonal turns cannot flip the sprite wrong.
        if travelled > 1e-6 and math.hypot(*self.aim) < 0.04:
            screen_dx = actual_dx - actual_dy
            if abs(screen_dx) > 1e-5:
                self._facing_target = -1.0 if screen_dx < 0.0 else 1.0

        if travelled > 1e-6:
            # Gait phase follows actual displacement, with a longer sprint
            # stride and shorter walking stride to prevent foot sliding.
            # Match the backward sweep of the planted foot to the distance
            # travelled during half a gait cycle.  Running has a longer stride
            # (lower cycles per tile); walking uses shorter, quicker steps.
            gait_rate = 0.44 if self.running else 0.81
            self._gait = (self._gait + travelled * gait_rate) % 1.0
            self._stride += travelled
            step_length = 1.14 if self.running else 0.62
            if self._stride >= step_length:
                self._stride %= step_length
                self._step_side = 1 - self._step_side
                self.footstep_sound = True
                self._last_footstep_state = 1
        elif not requested:
            # Decelerate: keep the gait phase for a seamless next step, but
            # clear cadence debt once the character has physically settled.
            self._stride = 0.0
            self._last_footstep_state = 0

    # ------------------------------------------------------------------
    def mark_shoot(self) -> None:
        # Keep the firing pose visible long enough for the state crossfade
        # to finish, even while the player is moving.
        self._shoot_flash = 0.24
        self.anim_timer = 0.0

    def _set_anim_state(self, state: str) -> None:
        if state == self.anim_state:
            return
        self.prev_anim_state = self.anim_state
        self.prev_frame_index = self.frame_index
        self.anim_state = state
        self.anim_timer = 0.0
        self.anim_blend = 0.0

    def take_damage(self, dmg: float) -> None:
        if self.invuln > 0 or self.dead:
            return
        self.hp = max(0.0, self.hp - dmg)
        self.damage_timer = 0.25
        self.dmg_flash = 0.5
        self.invuln = config.PLAYER_INVULN

    # ------------------------------------------------------------------
    def update(self, dt: float) -> None:
        if self.dead:
            self.alive = False
            self._set_anim_state("dead")
            self.anim_blend = min(1.0, self.anim_blend + max(0.0, dt) / 0.20)
            self.frame_index = 0
            return
        self.invuln = max(0.0, self.invuln - dt)
        self.damage_timer = max(0.0, self.damage_timer - dt)
        self.dmg_flash = max(0.0, self.dmg_flash - dt)
        self._shoot_flash = max(0.0, self._shoot_flash - dt)
        self.weapon.update(dt)
        # Smoothly rotate the sprite toward aim; this is frame-rate independent.
        facing_blend = 1.0 - math.exp(-config.PLAYER_TURN_SMOOTH * max(0.0, dt))
        self.facing += (self._facing_target - self.facing) * facing_blend

        # Crouching takes priority over weapon and movement animations.
        # Otherwise a held fire/reload state can keep selecting the standing
        # sprite set while the crouch key is down.
        if self.crouching:
            next_anim_state = (
                self.anim_state
                if self.anim_state in ("crouch_down", "crouch_idle")
                else "crouch_down"
            )
        elif self.damage_timer > 0:
            next_anim_state = "hit"
        elif self.weapon.reloading:
            next_anim_state = "reload"
        elif self._shoot_flash > 0:
            next_anim_state = "shoot"
        elif self.anim_state in ("crouch_down", "crouch_idle", "crouch_up"):
            next_anim_state = "crouch_up"
        elif self.running:
            next_anim_state = "run"
        elif self.moving:
            next_anim_state = "walk"
        else:
            next_anim_state = "idle"

        # Preserve the outgoing state/frame and crossfade into the new pose.
        self._set_anim_state(next_anim_state)
        self.anim_blend = min(1.0, self.anim_blend + max(0.0, dt) / 0.16)

        # Crouch transitions play once; the crouch idle loops while held.
        if self.anim_state in ("crouch_down", "crouch_up"):
            self.anim_timer += dt
            transition_frames = 4
            frame = int(self.anim_timer * 10.0)
            if frame >= transition_frames:
                if self.anim_state == "crouch_down":
                    self._set_anim_state("crouch_idle")
                    self.frame_index = 0
                else:
                    # Finish standing into the currently appropriate locomotion pose.
                    standing_state = ("run" if self.running else
                                      "walk" if self.moving else "idle")
                    self._set_anim_state(standing_state)
                    self.frame_index = 0
            else:
                self.frame_index = frame
        elif self.anim_state == "crouch_idle":
            self.anim_timer += dt
            self.frame_index = int(self.anim_timer * 5.0) % 4
        elif self.anim_state in ("walk", "run"):
            self.frame_index = int(self._gait * 8) % 8
        elif self.anim_state == "idle":
            # Idle uses the authored idle sheet (8 frames) cycling slowly.
            self.anim_timer += dt
            self.frame_index = int(self.anim_timer * 1.0) % 8
        elif self.anim_state == "reload":
            self.anim_timer += dt
            self.frame_index = int(self.anim_timer * 3.0) % 4
        else:
            self.frame_index = 0

    def to_dict(self) -> dict:
        return {
            "x": self.x, "y": self.y, "hp": self.hp,
            "max_hp": self.max_hp,
            "weapons": [w.to_dict() for w in self.weapons],
            "current": self.current,
            "attachments": dict(sorted(self.attachment_inventory.items())),
            "damage_multiplier": self.damage_multiplier,
            "speed_multiplier": self.speed_multiplier,
            "heal_multiplier": self.heal_multiplier,
        }
