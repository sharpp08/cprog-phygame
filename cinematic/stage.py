"""Cinematic stage: the real game world rendered off-screen at 1280x720.

The stage owns a private Pygame display surface, the actual ``World`` built by
``world.map_generator``, the real ``AssetManager`` sprites and the real
``Renderer`` pipeline (terrain, water, vegetation sway, particles, rain,
lightning, environmental lighting and flashlight beam).  It is a thin,
read-only orchestrator: no gameplay module is imported for side effects and
nothing is written into the project except the trailer output.
"""
from __future__ import annotations

import os
import sys
from typing import Iterable, List, Sequence, Tuple

# Headless SDL before pygame is imported.
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

import pygame  # noqa: E402
import numpy as np  # noqa: E402

import config  # noqa: E402
from engine.asset_manager import AssetManager  # noqa: E402
from engine.camera import Camera  # noqa: E402
from engine.particles import ParticleSystem  # noqa: E402
from engine.renderer import Renderer  # noqa: E402
from entities.player import Player  # noqa: E402
from entities.zombie import Zombie  # noqa: E402
from world.map_generator import build_world  # noqa: E402

# Internal render resolution.  The final film is upscaled to 1920x1080 which
# keeps the isometric pixel art crisp while cutting render time roughly in half.
RENDER_W = 1280
RENDER_H = 720
WORLD_SEED = 1234          # the canonical WorldManager seed


class Stage:
    """Owns the off-screen game world, camera and renderer."""

    def __init__(self, seed: int = WORLD_SEED) -> None:
        pygame.init()
        pygame.font.init()
        self.screen = pygame.display.set_mode((RENDER_W, RENDER_H))
        self.world = build_world(seed=seed)
        self.assets = AssetManager()
        self.assets.build()
        self.cam = Camera(RENDER_W, RENDER_H, zoom=1.0)
        self.particles = ParticleSystem()
        self.renderer = Renderer(self.screen, self.cam, self.assets,
                                 self.particles)
        self.renderer._apply_quality(3)
        self.renderer.W, self.renderer.H = RENDER_W, RENDER_H
        self.renderer._prep_fog()
        self.renderer.show_debug = False
        # The flashlight battery never runs out in the trailer.
        self.renderer.set_battery(100.0)

        # Night baseline is the game's own darkness, pushed slightly deeper.
        config.NIGHT_DARKNESS = 0.86

        self.base_lights: List[Tuple[float, float, float, float]] = \
            list(self.world.lights)
        self.extra_lights: List[Tuple[float, float, float, float]] = []
        self.shot_lights: List[Tuple[float, float, float, float]] = \
            list(self.base_lights)
        # A soft pool of moonlight centred on frame.  It only lifts the
        # darkness mask; it is not a visible source.
        self.ambient_glow: Tuple[float, float] = (0.0, 0.0)
        # Cinematic beam strength (the game runs at 1.0).  A slightly softer
        # cone keeps wet ground from clipping to white at film zoom.
        self.flashlight_level: float = 0.62
        self.player = Player(48.5, 46.5)
        self.player.flashlight_on = True
        self.zombies: List[Zombie] = []
        self.show_player = True

        # Seed the ambient particle population once so the forest is alive
        # from the first frame.
        for _ in range(6):
            self.particles.spawn_ambient(self.world, scale=2.4)
        self.particles.spawn_fireflies(self.world)

        self._last_frame: np.ndarray | None = None

    # ------------------------------------------------------------------
    # entity helpers
    # ------------------------------------------------------------------
    def reset_lights(self,
                     extra: Iterable[Tuple[float, float, float, float]] = (),
                     exclude: Iterable[Tuple[float, float]] = ()):
        """Restore the authored lights, optionally dropping some of them.

        ``exclude`` holds world positions (x, y) of lights that would ruin a
        shot -- for example the shrine's very strong amber pool when the
        camera is meant to be in pitch darkness.
        """
        self.extra_lights = [tuple(l) for l in extra]
        skip = [(float(x), float(y)) for (x, y) in exclude]
        keep = [l for l in self.base_lights
                if not any(abs(l[0] - x) < 0.05 and abs(l[1] - y) < 0.05
                           for (x, y) in skip)]
        self.shot_lights = keep
        self.world.lights = keep + self.extra_lights

    def make_zombies(self, specs: Sequence[Tuple[float, float, str]]) -> List[Zombie]:
        self.zombies = [Zombie(x, y, kind) for (x, y, kind) in specs]
        for z in self.zombies:
            z.spawning = False
            z.state = "pursue"
            z.anim_state = "run"
            z.anim_blend = 1.0
            z.frame_index = 0
            # Never show the gameplay HP bar in a cinematic shot.
            z.max_hp = z.hp
        return self.zombies

    def place_player(self, x: float, y: float, aim: Tuple[float, float],
                     state: str = "idle", frame: int = 0,
                     facing: float | None = None,
                     flashlight: bool = True) -> None:
        p = self.player
        p.x, p.y = float(x), float(y)
        p.z = 0.0
        p.aim = (float(aim[0]), float(aim[1]))
        if facing is None:
            screen_dx = aim[0] - aim[1]
            facing = -1.0 if screen_dx < 0 else 1.0
        p.facing = float(facing)
        p._facing_target = p.facing
        p.anim_state = state
        p.prev_anim_state = state
        p.anim_blend = 1.0
        p.prev_frame_index = frame
        p.frame_index = int(frame)
        p.moving = state in ("walk", "run")
        p.running = state == "run"
        p.crouching = False
        p.flashlight_on = bool(flashlight)
        p.hp = p.max_hp
        p.invuln = 0.0
        p.dmg_flash = 0.0
        p._shoot_flash = 0.0
        p.weapon.reloading = False
        p.weapon.reload_timer = 0.0
        p.weapon.muzzle_timer = 0.0

    def place_zombie(self, index: int, x: float, y: float, state: str = "idle",
                     frame: int = 0, facing: float = 1.0,
                     spawning: bool = False, emerge: float = 0.0,
                     emerge_time: float = 1.0, emerge_style: str = "fog") -> None:
        z = self.zombies[index]
        z.x, z.y = float(x), float(y)
        z.facing = float(facing)
        z.alive = True
        z.state = "pursue"
        z.anim_state = state
        z.prev_anim_state = state
        z.anim_blend = 1.0
        z.frame_index = int(frame)
        z.hit_flash = 0.0
        z.stagger_timer = 0.0
        z.hp = z.max_hp
        if spawning:
            z.spawning = True
            z.emerge_style = emerge_style
            z.emerge_t = float(emerge)
            z.emerge_total = max(0.2, float(emerge_time))
        else:
            z.spawning = False
            z.emerge_t = 1.0
            z.emerge_style = None

    # ------------------------------------------------------------------
    # weather / camera
    # ------------------------------------------------------------------
    def set_weather(self, rain: float = 0.0, fog: float = 0.4,
                    wind: float = 0.35, gust: float = 0.4,
                    lightning: float = 0.0,
                    bolt_angle: float = -0.7) -> None:
        w = self.renderer.weather
        w.rain_amount = float(rain)
        w.fog_density = float(fog)
        w.wind = float(wind)
        w.gust = float(gust)
        w.lightning = float(lightning)
        w.last_strike_angle = float(bolt_angle)
        w.last_strike_distance = 12.0
        w.listener = (self.cam.fx, self.cam.fy)
        if lightning > 0.02 and self.renderer._lightning_strike is None:
            self.renderer._lightning_strike = (self.cam.fx + 2.0, self.cam.fy - 4.0)

    def set_camera(self, fx: float, fy: float, zoom: float) -> None:
        self.cam.fx = float(fx)
        self.cam.fy = float(fy)
        self.cam.zoom = float(zoom)

    # ------------------------------------------------------------------
    # frame
    # ------------------------------------------------------------------
    def render(self, dt: float = 1.0 / 24.0, tension: float = 0.0) -> np.ndarray:
        self.particles.update(dt, self.world,
                              wind=self.renderer.weather.wind
                              * self.renderer.weather.wind_dir)
        self.renderer.shake.update(dt)
        py, iy = self.ambient_glow
        if py > 0.0:
            self.world.lights = self.shot_lights + self.extra_lights + [
                (self.cam.fx, self.cam.fy, float(py), float(iy))]
        else:
            self.world.lights = self.shot_lights + self.extra_lights
        player = self.player if self.show_player else None
        vis = self.renderer.visual
        vis._fl_level = self.flashlight_level if self.show_player else 0.0
        vis._last_lt = self.renderer.time
        self.renderer.render_frame(self.world, player, self.zombies,
                                   [], [], dt, tension=tension)
        raw = pygame.image.tostring(self.screen, "RGB")
        self._last_frame = np.frombuffer(raw, dtype=np.uint8).reshape(
            RENDER_H, RENDER_W, 3)
        return self._last_frame

    def close(self) -> None:
        pygame.quit()
