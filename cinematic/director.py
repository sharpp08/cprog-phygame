"""Shot list and frame director for the WHEN THE WOODS BLEED trailer.

Six sequences, 78 seconds at 24 fps, rendered from the real game world:

  1. aerial forest drift over the whole map
  2. the four abandoned landmarks (cabin, camp, relay, bunker)
  3. the survivor: running, scanning, and a close flashlight pass
  4. the infected: distant shapes, a mist emergence, a close lunging reveal
  5. the encounter: chase, gunfire, reload, storm, retreat
  6. title reveal

Each shot calls the real ``Renderer`` once per frame.  Only presentation state
is written (entity positions/anim indices, camera, weather, lights).
"""
from __future__ import annotations

import math
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from cinematic.look import Look, Post, BAR, VISIBLE_H
from cinematic.stage import Stage
from cinematic import typography

FPS = 24
DT = 1.0 / FPS
TOTAL = 78.0


# ----------------------------------------------------------------------
# small helpers
# ----------------------------------------------------------------------
def smooth(u: float) -> float:
    u = max(0.0, min(1.0, u))
    return u * u * (3.0 - 2.0 * u)


def lerp(a: float, b: float, u: float) -> float:
    return a + (b - a) * u


def ease(a: float, b: float, u: float) -> float:
    return lerp(a, b, smooth(u))


def envelope(t: float, t0: float, t1: float, fade_in: float,
             fade_out: float) -> float:
    if t < t0 or t > t1:
        return 0.0
    a = smooth((t - t0) / max(1e-5, fade_in))
    b = smooth((t1 - t) / max(1e-5, fade_out))
    return min(a, b)


def camera_keys(stage: Stage, u: float,
                keys: Sequence[Tuple[float, float, float, float]]) -> None:
    """Interpolate (u, fx, fy, zoom) camera keys with eased segments."""
    u = max(0.0, min(1.0, u))
    for i in range(len(keys) - 1):
        a, b = keys[i], keys[i + 1]
        if a[0] <= u <= b[0]:
            k = smooth((u - a[0]) / max(1e-5, b[0] - a[0]))
            stage.set_camera(lerp(a[1], b[1], k), lerp(a[2], b[2], k),
                             lerp(a[3], b[3], k))
            return
    last = keys[-1]
    stage.set_camera(last[1], last[2], last[3])


def anim(stage: Stage, state: str, t: float, rate: float,
         phase: float = 0.0) -> None:
    p = stage.player
    frames = stage.assets.player_frames(state)
    p.anim_state = state
    p.prev_anim_state = state
    p.anim_blend = 1.0
    p.frame_index = int(t * rate + phase) % max(1, len(frames))


def zanim(z, state: str, t: float, rate: float, phase: float = 0.0) -> None:
    z.anim_state = state
    z.prev_anim_state = state
    z.anim_blend = 1.0
    z.frame_index = int(t * rate + phase) % 8


def burst(stage: Stage, kind: str, x: float, y: float, z: float, count: int,
          colour: tuple, speed: float, life: float, size: float,
          gravity: float = 0.0, upward: bool = False) -> None:
    stage.particles.burst(kind, x, y, z, count, colour, speed=speed,
                          life=life, size=size, gravity=gravity,
                          upward=upward)


# ----------------------------------------------------------------------
# shot builders
# ----------------------------------------------------------------------
def _aerial() -> dict:
    def setup(stage: Stage) -> None:
        stage.show_player = False
        stage.zombies = []
        stage.reset_lights()
        stage.ambient_glow = (7.0, 0.20)

    def update(stage: Stage, f: int, t: float, u: float) -> dict:
        camera_keys(stage, u, [(0.0, 53.0, 45.0, 0.50),
                               (0.55, 49.0, 46.6, 0.53),
                               (1.0, 45.6, 47.6, 0.58)])
        stage.set_weather(rain=0.10 + 0.06 * u, fog=0.50,
                          wind=0.45, gust=0.50)
        return {}

    return dict(name="Aerial forest", dur=12.5, setup=setup, update=update,
                darkness=0.70, look=Look(exposure=1.55, fog=0.22,
                                         dof=0.10, grain=0.012,
                                         vignette=0.30, bloom=0.36),
                fade_in=18, fade_out=0)


def _abandoned(name: str, focus0, focus1, z0, z1, weather: dict,
               darkness: float, lightning_at: Optional[float] = None,
               extra_lights=()) -> dict:
    def setup(stage: Stage) -> None:
        stage.show_player = False
        stage.zombies = []
        stage.reset_lights(extra_lights)
        stage.ambient_glow = (4.6, 0.16)

    def update(stage: Stage, f: int, t: float, u: float) -> dict:
        camera_keys(stage, u, [(0.0, focus0[0], focus0[1], z0),
                               (1.0, focus1[0], focus1[1], z1)])
        storm = 0.0
        if lightning_at is not None:
            dt = t - lightning_at
            if -0.06 <= dt < 0.10:
                storm = 0.085 + 0.045 * math.cos(dt * 34.0)
            elif 0.10 <= dt < 0.26:
                storm = 0.030 * (1.0 - (dt - 0.10) / 0.16)
        stage.set_weather(rain=weather["rain"], fog=weather["fog"],
                          wind=weather.get("wind", 0.5),
                          gust=weather.get("gust", 0.6),
                          lightning=max(0.0, storm))
        dyn = {}
        if storm > 0.07:
            dyn["exposure"] = 1.0 + 0.05 * storm
            if f % 2 == 0:
                stage.renderer.shake.add(2.2, 0.30)
        return dyn

    return dict(name=f"Abandoned: {name}", dur=3.6, setup=setup,
                update=update, darkness=darkness,
                look=Look(exposure=1.42, fog=0.15, dof=0.30,
                          vignette=0.36, grain=0.015, bloom=0.46),
                fade_in=4, fade_out=4)


def _survivor_run() -> dict:
    start = (21.8, 23.2)
    end = (19.6, 21.0)

    def setup(stage: Stage) -> None:
        stage.show_player = True
        stage.zombies = []
        stage.reset_lights()
        stage.ambient_glow = (3.2, 0.10)
        stage.place_player(start[0], start[1], (-0.7, -0.7), "run", 0,
                           facing=1.0)
        stage.cam.zoom = 2.45

    def update(stage: Stage, f: int, t: float, u: float) -> dict:
        k = smooth(u)
        x = lerp(start[0], end[0], k)
        y = lerp(start[1], end[1], k)
        stage.place_player(x, y, (-0.7, -0.7), "run", 0, facing=1.0)
        p = stage.player
        anim(stage, "run", t, 10.5)
        p.moving = True
        p.running = True
        # Keep the lit cabin just ahead of the survivor, centre-left.
        stage.set_camera(x - 0.45, y - 0.45, lerp(2.45, 2.58, smooth(u)))
        stage.set_weather(rain=0.42, fog=0.40, wind=0.55, gust=0.6)
        return {}

    return dict(name="Survivor: run", dur=5.7, setup=setup, update=update,
                darkness=0.845,
                look=Look(exposure=1.42, fog=0.12, dof=0.28, bloom=0.46,
                          vignette=0.36, grain=0.015),
                fade_in=6, fade_out=0)


def _survivor_scan() -> dict:
    home = (20.0, 20.4)

    def setup(stage: Stage) -> None:
        stage.show_player = True
        stage.zombies = []
        stage.reset_lights()
        stage.ambient_glow = (3.2, 0.10)
        stage.place_player(home[0], home[1], (-0.7, -0.7), "idle", 0,
                           facing=1.0)
        stage.cam.zoom = 2.7

    def update(stage: Stage, f: int, t: float, u: float) -> dict:
        p = stage.player
        # Slow torch sweep from the cabin side out into the treeline.
        a = smooth(min(1.0, t / 3.1))
        aim_x = lerp(-0.72, 1.0, a)
        aim_y = lerp(-0.70, -0.18, a)
        stage.place_player(home[0], home[1], (aim_x, aim_y), "idle", 0,
                           facing=1.0 if aim_x - aim_y >= 0 else -1.0)
        anim(stage, "idle", t, 1.6)
        p.moving = False
        p.running = False
        stage.set_camera(home[0] + 0.1, home[1] + 0.7, lerp(2.70, 2.82, smooth(u)))
        stage.set_weather(rain=0.30, fog=0.36, wind=0.4, gust=0.45)
        return {}

    return dict(name="Survivor: scan", dur=3.8, setup=setup, update=update,
                darkness=0.845,
                look=Look(exposure=1.42, fog=0.12, dof=0.32, bloom=0.48,
                          vignette=0.36, grain=0.015),
                fade_in=0, fade_out=0)


def _survivor_profile() -> dict:
    start = (20.6, 20.2)
    end = (19.0, 21.8)

    def setup(stage: Stage) -> None:
        stage.show_player = True
        stage.zombies = []
        stage.reset_lights()
        stage.ambient_glow = (3.2, 0.10)
        stage.place_player(start[0], start[1], (-1.0, 0.55), "walk", 0,
                           facing=-1.0)
        stage.cam.zoom = 2.75

    def update(stage: Stage, f: int, t: float, u: float) -> dict:
        k = smooth(u)
        x = lerp(start[0], end[0], k)
        y = lerp(start[1], end[1], k)
        stage.place_player(x, y, (-1.0, 0.55), "walk", 0, facing=-1.0)
        p = stage.player
        anim(stage, "walk", t, 7.6)
        p.moving = True
        p.running = False
        stage.set_camera(x - 0.25, y - 0.55, lerp(2.75, 2.90, smooth(u)))
        stage.set_weather(rain=0.40, fog=0.40, wind=0.55, gust=0.6)
        return {}

    return dict(name="Survivor: flashlight", dur=4.5, setup=setup,
                update=update, darkness=0.85,
                look=Look(exposure=1.40, fog=0.12, dof=0.34, bloom=0.50,
                          vignette=0.36, grain=0.015),
                fade_in=0, fade_out=5)


def _infected_distant() -> dict:
    def setup(stage: Stage) -> None:
        stage.show_player = True
        stage.zombies = stage.make_zombies([
            (61.2, 58.2, "stalker"),
            (61.9, 57.7, "regular"),
            (62.6, 57.1, "crawler"),
        ])
        stage.reset_lights(extra=((61.8, 57.9, 2.6, 0.20),),
                           exclude=((54.0, 59.0),))
        stage.ambient_glow = (0.0, 0.0)
        stage.flashlight_level = 0.42
        stage.place_player(60.2, 59.4, (0.72, -0.69), "idle", 0, facing=1.0)
        burst(stage, "mist", 61.4, 57.8, 0.3, 30, (64, 78, 82), 0.9, 2.4, 4.6,
              gravity=-0.08, upward=True)

    def update(stage: Stage, f: int, t: float, u: float) -> dict:
        stage.place_player(60.2, 59.4, (0.72, -0.69), "idle", 0, facing=1.0)
        anim(stage, "idle", t, 1.4)
        for i, z in enumerate(stage.zombies):
            zanim(z, "idle", t + i * 0.7, 1.1, i * 2)
            z.facing = -1.0
        stage.set_camera(60.7, 58.7, lerp(2.34, 2.44, smooth(u)))
        stage.set_weather(rain=0.46, fog=0.50, wind=0.55, gust=0.6)
        return {}

    return dict(name="Infected: distant", dur=3.5, setup=setup, update=update,
                darkness=0.885,
                look=Look(exposure=1.36, fog=0.14, dof=0.38, bloom=0.40,
                          vignette=0.42, grain=0.016),
                fade_in=6, fade_out=0)


def _infected_emerge() -> dict:
    state: Dict[str, float] = {}

    def setup(stage: Stage) -> None:
        stage.show_player = True
        stage.zombies = stage.make_zombies([
            (61.2, 58.1, "tank"),
            (62.0, 57.5, "regular"),
        ])
        stage.reset_lights(extra=((61.8, 58.0, 2.6, 0.18),),
                           exclude=((54.0, 59.0),))
        stage.ambient_glow = (0.0, 0.0)
        stage.flashlight_level = 0.40
        stage.place_player(60.0, 59.6, (0.72, -0.69), "idle", 0, facing=1.0)
        state["burst"] = 0
        # Mist boils off the water around the rising silhouettes.
        burst(stage, "mist", 61.2, 58.1, 0.2, 34, (70, 86, 88), 1.4, 1.6, 4.0,
              gravity=-0.15, upward=True)
        burst(stage, "dirt", 61.2, 58.1, 0.0, 28, (58, 64, 58), 1.8, 1.0, 3.0,
              gravity=1.5, upward=True)

    def update(stage: Stage, f: int, t: float, u: float) -> dict:
        stage.place_player(60.0, 59.6, (0.72, -0.69), "idle", 0, facing=1.0)
        anim(stage, "idle", t, 1.4)
        z0, z1 = stage.zombies
        # First silhouette starts rising immediately, the second lags.
        if t < 0.2:
            stage.place_zombie(0, 61.2, 58.1, spawning=True, emerge=0.06,
                               emerge_time=3.1, emerge_style="fog")
        if t < 1.3:
            stage.place_zombie(1, 62.0, 57.5, spawning=True, emerge=0.02,
                               emerge_time=3.4, emerge_style="ground")
        for z in (z0, z1):
            if z.spawning:
                z.update(DT)
            else:
                zanim(z, "idle", t, 1.0)
                z.facing = -1.0
        if t > 0.4 and state.get("burst", 0) == 0:
            state["burst"] = 1
            burst(stage, "mist", 62.0, 57.5, 0.1, 26, (66, 84, 86), 1.1, 1.8,
                  3.6, gravity=-0.2, upward=True)
        if t > 2.9 and state.get("burst", 0) == 1:
            state["burst"] = 2
            stage.renderer.shake.add(2.6, 0.55)
            burst(stage, "mist", 61.2, 58.1, 0.1, 34, (74, 88, 90), 2.0, 1.1,
                  3.2, gravity=1.2, upward=True)
        stage.set_camera(60.6, 58.9, lerp(2.50, 2.66, smooth(u)))
        stage.set_weather(rain=0.50, fog=0.54, wind=0.5, gust=0.55)
        return {}

    return dict(name="Infected: emergence", dur=4.4, setup=setup,
                update=update, darkness=0.89,
                look=Look(exposure=1.32, fog=0.16, dof=0.42, bloom=0.40,
                          vignette=0.42, grain=0.017),
                fade_in=0, fade_out=0)


def _infected_close() -> dict:
    def setup(stage: Stage) -> None:
        stage.show_player = True
        stage.zombies = stage.make_zombies([(61.2, 58.3, "fast")])
        stage.reset_lights(extra=((61.2, 58.3, 2.2, 0.22),),
                           exclude=((54.0, 59.0),))
        stage.ambient_glow = (0.0, 0.0)
        stage.flashlight_level = 0.38
        stage.place_player(60.0, 59.7, (0.70, -0.71), "idle", 0, facing=1.0)
        stage.cam.zoom = 2.85

    def update(stage: Stage, f: int, t: float, u: float) -> dict:
        stage.place_player(60.0, 59.7, (0.70, -0.71), "idle", 0, facing=1.0)
        anim(stage, "idle", t, 1.6)
        z = stage.zombies[0]
        z.facing = -1.0
        if t < 2.4:
            zanim(z, "idle", t, 1.3)
        elif t < 2.9:
            zanim(z, "attack", t, 6.2)
        else:
            zanim(z, "walk", t + 0.35, 7.4)
        storm = 0.0
        dt = t - 2.15
        if -0.05 <= dt < 0.08:
            storm = 0.16
        elif 0.08 <= dt < 0.24:
            storm = 0.09 * (1.0 - (dt - 0.08) / 0.16)
        stage.set_weather(rain=0.55, fog=0.48, wind=0.55, gust=0.6,
                          lightning=storm)
        stage.set_camera(60.6, 59.0, lerp(2.85, 3.00, smooth(u)))
        dyn = {}
        if storm > 0.12:
            dyn["exposure"] = 1.02
            if f % 2 == 0:
                stage.renderer.shake.add(3.4, 0.35)
        return dyn

    return dict(name="Infected: close", dur=5.1, setup=setup, update=update,
                darkness=0.89,
                look=Look(exposure=1.32, fog=0.13, dof=0.46, bloom=0.42,
                          vignette=0.42, grain=0.017),
                fade_in=0, fade_out=0)


def _encounter_chase() -> dict:
    start = (36.6, 59.6)
    end = (31.6, 64.6)
    offsets = [(2.3, -2.3, "fast"), (3.6, -3.6, "regular"),
               (0.8, -0.8, "crawler"), (4.9, -4.9, "tank")]

    def setup(stage: Stage) -> None:
        stage.show_player = True
        stage.zombies = stage.make_zombies(
            [(start[0] + ox, start[1] + oy, k) for (ox, oy, k) in offsets])
        stage.reset_lights()
        stage.ambient_glow = (3.2, 0.08)
        stage.place_player(start[0], start[1], (0.7, -0.7), "run", 0,
                           facing=1.0)

    def update(stage: Stage, f: int, t: float, u: float) -> dict:
        k = smooth(u)
        px = lerp(start[0], end[0], k)
        py = lerp(start[1], end[1], k)
        stage.place_player(px, py, (0.7, -0.7), "run", 0, facing=1.0)
        p = stage.player
        anim(stage, "run", t, 10.0)
        p.moving = True
        p.running = True
        close = smooth(u) * 1.15
        for i, (ox, oy, kind) in enumerate(offsets):
            z = stage.zombies[i]
            z.x = px + ox - close
            z.y = py + oy + close
            z.facing = -1.0
            zanim(z, "run", t + i * 0.37, 9.0 + i * 0.4, i * 2)
            z.moving = True
            z.state = "pursue"
        stage.set_camera(px + 1.45, py - 1.45, lerp(1.98, 2.08, smooth(u)))
        stage.set_weather(rain=0.62, fog=0.50, wind=0.65, gust=0.7)
        dyn = {}
        if 1.6 < t < 1.9:
            stage.set_weather(rain=0.62, fog=0.50, wind=0.65, gust=0.7,
                              lightning=0.40)
            dyn["exposure"] = 1.03
        return dyn

    return dict(name="Encounter: chase", dur=3.7, setup=setup, update=update,
                darkness=0.855,
                look=Look(exposure=1.28, fog=0.12, dof=0.30, bloom=0.46,
                          vignette=0.34, grain=0.016),
                fade_in=6, fade_out=0)


def _encounter_fire() -> dict:
    state: Dict[str, float] = {}
    shots = (0.30, 0.72, 1.14, 1.56)

    def setup(stage: Stage) -> None:
        stage.show_player = True
        stage.zombies = stage.make_zombies([
            (33.6, 62.4, "fast"),
            (35.0, 61.0, "regular"),
            (32.6, 63.5, "crawler"),
            (36.4, 59.6, "tank"),
        ])
        for z in stage.zombies:
            z.facing = -1.0
        stage.reset_lights()
        stage.ambient_glow = (3.2, 0.10)
        stage.place_player(31.0, 64.9, (0.707, -0.707), "idle", 0,
                           facing=1.0)
        state.clear()
        state["shot"] = 0
    def update(stage: Stage, f: int, t: float, u: float) -> dict:
        p = stage.player
        stage.place_player(31.0, 64.9, (0.707, -0.707), "idle", 0,
                           facing=1.0)
        anim(stage, "idle", t, 1.2)
        p._shoot_flash = max(0.0, p._shoot_flash - DT)
        # Approaching horde.
        for i, z in enumerate(stage.zombies):
            if not z.alive:
                continue
            z.x -= 0.055 * DT * (1.2 + i * 0.15)
            z.y += 0.055 * DT * (1.2 + i * 0.15)
            z.facing = -1.0
            zanim(z, "run", t + i * 0.3, 8.2 + i * 0.5, i * 3)
            z.moving = True
            z.hit_flash = max(0.0, z.hit_flash - DT)
            z.stagger_timer = max(0.0, z.stagger_timer - DT)
        while state["shot"] < len(shots) and t >= shots[int(state["shot"])]:
            idx = int(state["shot"])
            p._shoot_flash = 0.24
            p.frame_index = 0
            stage.renderer.shake.add(4.4, 0.16)
            stage.renderer.shake.add(1.8, 0.30)
            if idx in (0, 1):
                target = stage.zombies[0]
            elif idx == 2:
                target = stage.zombies[2]
            else:
                target = stage.zombies[1]
            burst(stage, "blood", target.x, target.y, 0.55, 12,
                  (120, 20, 16), 1.9, 0.5, 2.2, gravity=2.4)
            if idx == 1:
                target.alive = False
                target.hp = target.max_hp
                target.anim_state = "dead"
                target.frame_index = 1
                target.death_fall = 1
            elif idx == 3:
                target.alive = False
                target.hp = target.max_hp
                target.anim_state = "dead"
                target.frame_index = 0
                target.death_fall = 2
            else:
                target.hit_flash = 0.12
                target.stagger_timer = 0.25
            state["shot"] += 1
        stage.set_camera(32.2, 63.2, lerp(2.14, 2.24, smooth(u)))
        stage.set_weather(rain=0.66, fog=0.48, wind=0.6, gust=0.65)
        dyn = {}
        if p._shoot_flash > 0.18:
            dyn["exposure"] = 1.06
        return dyn

    return dict(name="Encounter: firefight", dur=3.4, setup=setup,
                update=update, darkness=0.85,
                look=Look(exposure=1.28, fog=0.11, dof=0.32, bloom=0.55,
                          vignette=0.34, grain=0.016),
                fade_in=0, fade_out=0)


def _encounter_reload() -> dict:
    def setup(stage: Stage) -> None:
        stage.show_player = True
        stage.zombies = stage.make_zombies([
            (34.0, 61.9, "fast"),
            (35.4, 60.5, "regular"),
            (33.0, 62.9, "crawler"),
            (36.6, 59.2, "tank"),
        ])
        for z in stage.zombies:
            z.facing = -1.0
        stage.reset_lights()
        stage.ambient_glow = (3.4, 0.10)
        stage.place_player(32.0, 64.0, (0.707, -0.707), "reload", 0,
                           facing=1.0)
        p = stage.player
        p.weapon.reloading = True
        p.weapon.reload_timer = p.weapon.reload_time

    def update(stage: Stage, f: int, t: float, u: float) -> dict:
        p = stage.player
        stage.place_player(32.0, 64.0, (0.707, -0.707), "reload", 0,
                           facing=1.0)
        p.weapon.reloading = t < 2.55
        if p.weapon.reloading:
            progress = min(0.999, t / 2.55)
            p.weapon.reload_timer = p.weapon.reload_time * (1.0 - progress)
        p._shoot_flash = max(0.0, p._shoot_flash - DT)
        # The horde closes in from the right; one lunge near the end.
        for i, z in enumerate(stage.zombies):
            z.x = lerp(34.0 + i * 0.5, 33.0 + i * 0.28, smooth(u))
            z.y = lerp(61.9 - i * 0.6, 62.8 - i * 0.34, smooth(u))
            z.facing = -1.0
            if i == 2 and t > 2.0:
                zanim(z, "attack", t, 6.0)
            else:
                zanim(z, "run", t + i * 0.35, 8.6 + i * 0.4, i * 2)
            z.moving = not (i == 2 and t > 2.0)
        storm = 0.0
        if 1.45 <= t < 1.60:
            storm = 0.55
        elif 1.60 <= t < 1.80:
            storm = 0.22 * (1.0 - (t - 1.6) / 0.2)
        stage.set_weather(rain=0.82, fog=0.55, wind=0.75, gust=0.8,
                          lightning=storm)
        stage.set_camera(32.9, 63.1, lerp(2.30, 2.42, smooth(u)))
        dyn = {}
        if storm > 0.34:
            dyn["exposure"] = 1.05
            if f % 2 == 0:
                stage.renderer.shake.add(3.6, 0.4)
        return dyn

    return dict(name="Encounter: reload", dur=3.0, setup=setup, update=update,
                darkness=0.85,
                look=Look(exposure=1.25, fog=0.14, dof=0.36, bloom=0.48,
                          vignette=0.36, grain=0.017),
                fade_in=0, fade_out=0)


def _encounter_flee() -> dict:
    start = (32.0, 64.0)
    end = (28.8, 67.2)

    def setup(stage: Stage) -> None:
        stage.show_player = True
        stage.zombies = stage.make_zombies([
            (34.2, 61.8, "fast"), (35.6, 60.4, "regular"),
            (33.2, 62.8, "crawler"), (36.8, 59.2, "tank"),
        ])
        for z in stage.zombies:
            z.facing = -1.0
        stage.reset_lights()
        stage.ambient_glow = (3.2, 0.08)
        stage.place_player(start[0], start[1], (0.7, -0.7), "run", 0,
                           facing=1.0)

    def update(stage: Stage, f: int, t: float, u: float) -> dict:
        k = smooth(u)
        px = lerp(start[0], end[0], k)
        py = lerp(start[1], end[1], k)
        stage.place_player(px, py, (0.7, -0.7), "run", 0, facing=1.0)
        p = stage.player
        anim(stage, "run", t, 11.0)
        p.moving = True
        p.running = True
        for i, z in enumerate(stage.zombies):
            z.x = px + 2.2 + i * 0.7
            z.y = py - 2.2 - i * 0.4
            z.facing = -1.0
            zanim(z, "run", t + i * 0.4, 9.4 + i * 0.5, i * 2)
            z.moving = True
        stage.set_camera(px + 1.6, py - 1.6, lerp(1.88, 2.00, smooth(u)))
        stage.set_weather(rain=0.9, fog=0.58, wind=0.85, gust=0.9)
        dyn = {}
        if 0.2 < t < 0.45:
            stage.set_weather(rain=0.9, fog=0.58, wind=0.85, gust=0.9,
                              lightning=0.45)
            dyn["exposure"] = 1.04
        return dyn

    return dict(name="Encounter: retreat", dur=2.4, setup=setup, update=update,
                darkness=0.85,
                look=Look(exposure=1.24, fog=0.15, dof=0.36, bloom=0.46,
                          vignette=0.36, grain=0.018),
                fade_in=0, fade_out=22)


def _title() -> dict:
    def setup(stage: Stage) -> None:
        stage.show_player = False
        stage.zombies = []
        # The shrine's authored light is replaced with a much smaller pool so
        # the title sits over a dark, red-lit altar instead of an amber plaza.
        stage.reset_lights(
            extra=((48.0, 48.0, 4.2, 0.55), (54.0, 59.0, 5.0, 0.22)),
            exclude=((48.0, 48.0),))
        stage.ambient_glow = (0.0, 0.0)
        stage.cam.zoom = 1.08

    def update(stage: Stage, f: int, t: float, u: float) -> dict:
        camera_keys(stage, u, [(0.0, 49.5, 52.0, 1.08),
                               (1.0, 48.2, 50.8, 1.00)])
        stage.set_weather(rain=0.18, fog=0.74, wind=0.35, gust=0.4)
        return {}

    return dict(name="Title", dur=11.0, setup=setup, update=update,
                darkness=0.90,
                look=Look(exposure=1.18, fog=0.38, dof=0.28, bloom=0.28,
                          vignette=0.58, grain=0.014, contrast=0.22),
                fade_in=10, fade_out=0)


# ----------------------------------------------------------------------
# trailer director
# ----------------------------------------------------------------------
class Trailer:
    def __init__(self) -> None:
        self.stage = Stage()
        self.post = Post()
        self.shots: List[dict] = [
            _aerial(),
            _abandoned("ranger cabin", (19.6, 20.2), (18.4, 19.0),
                       1.62, 1.88, dict(rain=0.06, fog=0.30),
                       darkness=0.84,
                       extra_lights=((18.0, 17.6, 5.5, 0.55),
                                     (20.0, 20.8, 3.2, 0.22))),
            _abandoned("survey camp", (21.7, 77.0), (20.9, 76.2),
                       1.55, 1.72, dict(rain=0.10, fog=0.36),
                       darkness=0.815,
                       extra_lights=((21.0, 78.8, 3.0, 0.10),)),
            _abandoned("relay station", (82.9, 22.4), (83.7, 21.5),
                       1.62, 1.80, dict(rain=0.58, fog=0.42,
                                        wind=0.8, gust=0.9),
                       darkness=0.85, lightning_at=2.20,
                       extra_lights=((86.5, 24.0, 6.0, 0.28),)),
            _abandoned("flooded bunker", (76.8, 82.2), (76.0, 81.4),
                       1.70, 1.88, dict(rain=0.36, fog=0.48),
                       darkness=0.815,
                       extra_lights=((76.5, 81.3, 3.0, 0.30),)),
            _survivor_run(),
            _survivor_scan(),
            _survivor_profile(),
            _infected_distant(),
            _infected_emerge(),
            _infected_close(),
            _encounter_chase(),
            _encounter_fire(),
            _encounter_reload(),
            _encounter_flee(),
            _title(),
        ]
        t = 0.0
        for shot in self.shots:
            shot["start"] = t
            shot["frames"] = int(round(shot["dur"] * FPS))
            t += shot["dur"]
        self.total = t
        self.cards = [
            dict(text="THE FOREST HAS BEEN WAITING.", t0=8.15, t1=12.05,
                 y=512, layer=None),
            dict(text="AND IT KNOWS YOUR NAME.", t0=51.95, t1=53.75,
                 y=250, layer=None),
        ]
        for c in self.cards:
            c["layer"] = typography.card(c["text"], y=c["y"])
        self.title_layer, self.tag_layer = typography.title_layers()
        self._shot_index = 0
        self._prepared = False

    # ------------------------------------------------------------------
    def _shot_at(self, t: float) -> Tuple[dict, int, float]:
        for shot in self.shots:
            if shot["start"] <= t < shot["start"] + shot["dur"]:
                f = int((t - shot["start"]) * FPS)
                return shot, f, t - shot["start"]
        last = self.shots[-1]
        return last, last["frames"] - 1, last["dur"] - 1e-4

    def _prepare(self, shot: dict) -> None:
        if self._prepared:
            return
        shot["setup"](self.stage)
        self._prepared = True
        self._shot_index = self.shots.index(shot)

    def _overlay_for(self, t: float) -> Tuple[Optional[object], float]:
        for c in self.cards:
            a = envelope(t, c["t0"], c["t1"], 0.85, 0.7)
            if a > 0.002:
                return c["layer"], a
        if t >= 67.4:
            a = envelope(t, 67.9, 76.85, 2.1, 1.15)
            if a > 0.002:
                return self.title_layer, a
        return None, 0.0

    def _title_tag_alpha(self, t: float) -> float:
        if t < 70.0:
            return 0.0
        return envelope(t, 72.15, 76.5, 1.9, 0.9)

    # ------------------------------------------------------------------
    def render_sample(self, t: float,
                      with_render: bool = True) -> Tuple[object, dict]:
        """Advance the world to time ``t`` and return (frame, info).

        Used by the look-dev preview tool; the full renderer calls
        :meth:`iter_frames` instead so every frame is rendered exactly once.
        """
        shot, f, local = self._shot_at(t)
        if shot is not self.shots[self._shot_index] or not self._prepared:
            if self._shot_index != 0 or not self._prepared:
                # Fresh setup for the requested shot.  Entities are rebuilt so
                # previewing an arbitrary time is deterministic.
                self.stage.close()
                self.stage = Stage()
                self._prepared = False
            self._prepare(shot)
        # Fast-forward the particle/entity simulation without rendering.
        for i in range(f):
            self.stage.renderer.time += DT
            self.stage.particles.update(DT, self.stage.world,
                                        wind=self.stage.renderer.weather.wind
                                        * self.stage.renderer.weather.wind_dir)
            shot["update"](self.stage, i, i * DT, (i * DT) / shot["dur"])
        dyn = shot["update"](self.stage, f, local, local / shot["dur"])
        import config
        config.NIGHT_DARKNESS = shot["darkness"]
        # Previews skip intermediate frames, so force the eased flashlight to
        # its steady state instead of starting from zero.
        vis = self.stage.renderer.visual
        vis._fl_level = 1.0 if self.stage.show_player else 0.0
        vis._last_lt = self.stage.renderer.time
        frame = self.stage.render() if with_render else None
        info = dict(shot=shot, f=f, local=local, dyn=dyn)
        return frame, info

    # ------------------------------------------------------------------
    def iter_frames(self):
        """Yield (index, total, shot, frame) for the whole trailer."""
        self.stage.close()
        self.stage = Stage()
        self._prepared = False
        self._shot_index = -1
        total = sum(s["frames"] for s in self.shots)
        idx = 0
        for shot in self.shots:
            shot["setup"](self.stage)
            self._prepared = True
            self._shot_index = self.shots.index(shot)
            vis = self.stage.renderer.visual
            if self.stage.show_player:
                vis._fl_level = getattr(self.stage, "flashlight_level", 1.0)
                vis._last_lt = self.stage.renderer.time
            else:
                vis._fl_level = 0.0
            for f in range(shot["frames"]):
                t = shot["start"] + f * DT
                u = f / max(1, shot["frames"] - 1)
                dyn = shot["update"](self.stage, f, f * DT, u)
                import config
                config.NIGHT_DARKNESS = shot["darkness"]
                frame = self.stage.render(DT)
                yield idx, total, shot, f, t, frame, dyn
                idx += 1

    def close(self) -> None:
        self.stage.close()
