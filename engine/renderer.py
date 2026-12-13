"""Isometric world renderer: ground, water, obstacles, characters, effects,
lighting and fog.  Everything is drawn in screen space through the camera;
world coordinates never leak into the UI layer.
"""
from __future__ import annotations

import math
import random
from typing import Optional, Sequence, Tuple

import pygame

from engine.visual_enhancement import VisualEnhancement
from graphics import quality_settings
from engine.screen_shake import ScreenShake
from graphics.render_pipeline import RenderPipeline
from engine.resource_cache import LRUCache
from systems.weather import Weather
from render.environment import EnvironmentRenderer
from render.character import CharacterRenderer
from render.obstacle import ObstacleRenderer
from render.pickup import PickupRenderer

import config
from engine.collision import distance2


class Renderer:
    def __init__(self, screen, cam, assets, particles) -> None:
        self.screen = screen
        self.cam = cam
        self.assets = assets
        self.particles = particles
        self.W = config.WINDOW_W
        self.H = config.WINDOW_H
        self.quality = 1
        self.time = 0.0
        self.visual = VisualEnhancement(self.W, self.H)
        # Lightweight camera feedback and weather; no post-processing.
        self.shake = ScreenShake()
        self._damage_flash = 0.0
        self.weather = Weather(seed=1)
        self._battery = 100.0
        self._last_hp: Optional[float] = None
        self._rain: list = []
        self._splashes: list = []
        # The world pass (terrain, water, props, actors, particles, rain and
        # the lighting vignette) is rendered into this full-screen layer at
        # the camera's unshifted projection, then blitted to the display with
        # the shake offset applied exactly once.  That keeps cull bounds,
        # tree sway and water tiles numerically identical frame to frame --
        # only the whole layer moves -- so environmental objects can never
        # appear to shake independently of one another.
        self._world_surface = pygame.Surface((self.W, self.H)).convert()
        self._rain_layer = pygame.Surface((self.W, self.H), pygame.SRCALPHA)
        self._weather_tint = pygame.Surface((self.W, self.H), pygame.SRCALPHA)
        self._lightning_flash = pygame.Surface((self.W, self.H), pygame.SRCALPHA)
        self._lightning_glow = pygame.Surface((112, 64), pygame.SRCALPHA)
        pygame.draw.ellipse(self._lightning_glow, (190, 220, 255, 255),
                            self._lightning_glow.get_rect())
        self._lightning_tint = pygame.Surface((self.W, self.H), pygame.SRCALPHA)
        self._lightning_strike = None   # world-space (x, y), never screen-locked
        # Bounded caches prevent transformed surfaces accumulating forever.
        self._shadow_cache = LRUCache(max_entries=128)
        self._scaled_cache = LRUCache(max_entries=512)
        self._tree_sway_cache = LRUCache(max_entries=256)
        # Vegetation wind animation state (see ``advance_wind``).
        self.sway_phase = 0.0
        self.wind_lean_dir = 1.0
        self._flip_cache = LRUCache(max_entries=256)
        self._beacon_glow = pygame.Surface((48, 48), pygame.SRCALPHA)
        pygame.draw.circle(self._beacon_glow, (255, 210, 120, 110),
                           (24, 24), 23)
        pygame.draw.circle(self._beacon_glow, (255, 235, 170, 70),
                           (24, 24), 14)
        self._flashes = LRUCache(max_entries=64)
        # Ordered, independently measurable rendering stages.
        self.world_pipeline = RenderPipeline(sample_window=120)
        self.world_pipeline.register("ground", self._pass_ground)
        self.world_pipeline.register("water", self._pass_water)
        self.world_pipeline.register("depth_entities", self._pass_entities)
        self.world_pipeline.register("projectiles", self._pass_projectiles)
        self.world_pipeline.register("particles", self._pass_particles)
        self.world_pipeline.register("lighting", self._pass_lighting)
        self.show_debug = False
        self._fps = 0.0
        self._dbg_font = None
        self._dbg_counts: dict = {}
        # Independent subsystem renderers. Each owns a narrow visual
        # responsibility; the Renderer stays a thin facade + cache owner.
        self.env_renderer = EnvironmentRenderer(self)
        self.character_renderer = CharacterRenderer(self)
        self.obstacle_renderer = ObstacleRenderer(self)
        self.pickup_renderer = PickupRenderer(self)
        self._apply_quality(self.quality)
        self._prep_fog()

    # ------------------------------------------------------------------
    def _apply_quality(self, quality: int) -> None:
        """Propagate a quality level to lightweight environment and particles."""
        self.quality = max(0, min(3, int(quality)))
        scale = quality_settings.particle_scale(self.quality)
        self.particles.set_max(int(self.particles.MAX_PARTICLES * scale))

    # ------------------------------------------------------------------
    def _prep_fog(self) -> None:
        """Resize cached atmosphere surfaces after a display mode change."""
        self.visual.resize(self.W, self.H)
        self._world_surface = pygame.Surface((self.W, self.H)).convert()
        self._rain_layer = pygame.Surface((self.W, self.H), pygame.SRCALPHA)
        self._weather_tint = pygame.Surface((self.W, self.H), pygame.SRCALPHA)
        self._lightning_flash = pygame.Surface((self.W, self.H), pygame.SRCALPHA)
        self._lightning_tint = pygame.Surface((self.W, self.H), pygame.SRCALPHA)
        self._damage_overlay = pygame.Surface((self.W, self.H), pygame.SRCALPHA)

    def _scale_sprite(self, spr: pygame.Surface, zoom=None):
        """Return a cached sprite scaled to the current isometric camera zoom."""
        factor = self.cam.zoom if zoom is None else float(zoom)
        zq = round(factor, 2)
        if abs(zq - 1.0) < 0.02:
            return spr
        key = (id(spr), zq)
        scaled = self._scaled_cache.get(key)
        if scaled is None:
            scaled = pygame.transform.smoothscale(
                spr, (max(2, int(spr.get_width() * zq)),
                      max(2, int(spr.get_height() * zq))))
            self._scaled_cache[key] = scaled
        return scaled

    # ------------------------------------------------------------------
    # ------------------------------------------------------------------
    def _cull_bounds(self) -> Tuple[int, int, int, int]:
        cam = self.cam
        pts = [cam.screen_to_world(x, y, 0.0) for (x, y) in
               ((0, 0), (self.W, 0), (0, self.H), (self.W, self.H))]
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        pad = 2
        minx = int(math.floor(min(xs))) - pad
        miny = int(math.floor(min(ys))) - pad
        maxx = int(math.ceil(max(xs))) + pad
        maxy = int(math.ceil(max(ys))) + pad
        minx = max(0, minx)
        miny = max(0, miny)
        return minx, miny, maxx, maxy

    # ------------------------------------------------------------------
    def _pass_ground(self, ctx: dict) -> None:
        self._draw_ground(ctx["world"], *ctx["bounds"])

    def _pass_water(self, ctx: dict) -> None:
        self._draw_water(ctx["world"], *ctx["bounds"])

    def _pass_entities(self, ctx: dict) -> None:
        for item in ctx["items"]:
            self._draw_item(item)

    def _pass_projectiles(self, ctx: dict) -> None:
        self._draw_bullets(ctx["bullets"])
        self._draw_grenades(ctx["grenades"])

    def _pass_particles(self, ctx: dict) -> None:
        self._draw_particles()

    def _pass_lighting(self, ctx: dict) -> None:
        self._apply_lighting(ctx["world"], ctx["player"], ctx["zombies"])

    def draw_world(self, world, player, zombies: Sequence, pickups: Sequence,
                   bullets: Sequence, grenades: Sequence = ()) -> None:
        cam = self.cam
        bounds = self._cull_bounds()
        minx, miny, maxx, maxy = bounds
        # Cull static obstacles once and share the visible set across passes.
        visible_obstacles = world.cull_obstacles(
            minx, miny, maxx, maxy, pad=0.0)
        items = self._depth_items(
            world, player, zombies, pickups,
            visible_obstacles=visible_obstacles)
        context = {
            "world": world, "player": player, "zombies": zombies,
            "pickups": pickups, "bullets": bullets, "grenades": grenades,
            "bounds": bounds, "visible_obstacles": visible_obstacles,
            "items": items,
        }
        self.world_pipeline.profiling_enabled = self.show_debug
        self.world_pipeline.run(context)

        # Debug-only counters/projections are skipped during normal play.
        if self.show_debug:
            cam_x, cam_y = cam.fx, cam.fy
            psx, psy = (
                cam.iso_to_screen(player.x, player.y, 0.0)
                if player is not None else (0.0, 0.0)
            )
            self._dbg_counts = {
                "tiles_total": world.W * world.H,
                "obstacles_total": len(world.obstacles),
                "obstacles_visible": len(visible_obstacles),
                "depth_items": len(items),
                "drawn_items": len(items),
                "zombies": len(zombies),
                "pickups": len(pickups),
                "bullets": len(bullets),
                "cam_x": cam_x, "cam_y": cam_y, "cam_zoom": cam.zoom,
                "player_x": player.x if player else 0.0,
                "player_y": player.y if player else 0.0,
                "player_sx": psx, "player_sy": psy,
            }

    # ------------------------------------------------------------------
    def _draw_ground(self, world, minx, miny, maxx, maxy) -> None:
        """Compatibility shim: delegate to the environment renderer."""
        self.env_renderer._draw_ground(world, minx, miny, maxx, maxy)

    # ------------------------------------------------------------------
    def _draw_water(self, world, minx, miny, maxx, maxy) -> None:
        """Compatibility shim: delegate to the environment renderer."""
        self.env_renderer._draw_water(world, minx, miny, maxx, maxy)

    # ------------------------------------------------------------------
    def _depth_items(self, world, player, zombies, pickups,
                     visible_obstacles=None) -> list:
        if visible_obstacles is None:
            minx, miny, maxx, maxy = self._cull_bounds()
            visible_obstacles = world.cull_obstacles(
                minx, miny, maxx, maxy, pad=0.0)
        items = [(o.depth, "obs", o) for o in visible_obstacles]
        items.extend((z.depth, "zombie", z) for z in zombies if z.alive)
        items.extend((p.depth, "pickup", p) for p in pickups if not p.taken)
        if player is not None:
            items.append((player.depth, "player", player))
        # objective beacon above the shrine
        items.append((sum(world.shrine) + 0.4, "beacon", world.shrine))
        items.sort(key=lambda a: a[0])
        return items

    def _draw_item(self, item) -> None:
        # item is a 3-tuple: (depth, kind_string, object)
        # The kind_string selects which draw method handles it.
        _, key, obj = item
        if key == "obs":
            self.obstacle_renderer.draw_obstacle(obj)
        elif key == "zombie":
            self.character_renderer.draw_zombie(obj)
        elif key == "pickup":
            self.pickup_renderer.draw_pickup(obj)
        elif key == "player":
            self.character_renderer.draw_player(obj)
        elif key == "beacon":
            self.pickup_renderer.draw_beacon(obj)

    def _shadow(self, x: float, y: float, size: float, alpha=90, z: float = 0.0) -> None:
        size = size * self.cam.zoom
        key = (int(size), int(alpha))
        s = self._shadow_cache.get(key)
        if s is None:
            s = pygame.Surface((max(2, int(size)),
                                max(2, int(size / 2))), pygame.SRCALPHA)
            pygame.draw.ellipse(s, (0, 0, 0, alpha), s.get_rect())
            self._shadow_cache[key] = s
        cam = self.cam
        cx, cy = cam.iso_to_screen(x, y, z)
        self.screen.blit(s, (cx - s.get_width() / 2,
                             cy - s.get_height() / 2 + 4 * cam.zoom))

    def _white_flash(self, w: int, h: int, cx: int, cy: int,
                    alpha: int) -> None:
        key = (w, h)
        if key not in self._flashes:
            fs = pygame.Surface((w, h), pygame.SRCALPHA)
            pygame.draw.ellipse(fs, (255, 255, 255, 255),
                                (0, 0, w, h))
            self._flashes[key] = fs
        fs = self._flashes[key]
        fs.set_alpha(max(0, min(255, alpha)))
        self.screen.blit(fs, (cx - w // 2, cy - h // 2))

    def _draw_obstacle(self, o) -> None:
        """Compatibility shim: delegate to the obstacle renderer."""
        self.obstacle_renderer.draw_obstacle(o)

    def _draw_zombie(self, z) -> None:
        """Compatibility shim: delegate to the character renderer."""
        self.character_renderer.draw_zombie(z)

    def _draw_pickup(self, p) -> None:
        """Compatibility shim: delegate to the pickup renderer."""
        self.pickup_renderer.draw_pickup(p)

    def _draw_beacon(self, pos) -> None:
        """Compatibility shim: delegate to the pickup renderer."""
        self.pickup_renderer.draw_beacon(pos)

    # ------------------------------------------------------------------
    def _draw_player(self, p) -> None:
        """Compatibility shim: delegate to the character renderer."""
        self.character_renderer.draw_player(p)

    def _draw_bullets(self, bullets) -> None:
        cam = self.cam
        tracer = self._scale_sprite(self.assets.spr["tracer"])
        for b in bullets:
            x, y = cam.iso_to_screen(b.x, b.y, b.z)
            ex, ey = cam.iso_to_screen(b.x - b.dx * 0.5,
                                       b.y - b.dy * 0.5, b.z)
            dx = x - ex
            dy = y - ey
            ang = math.atan2(dy, dx)
            rot = pygame.transform.rotate(tracer, -math.degrees(ang))
            self.screen.blit(rot, (x - rot.get_width() / 2,
                                   y - rot.get_height() / 2))
            if b.pellets > 1:
                p = self._scale_sprite(self.assets.spr["pellet"])
                self.screen.blit(p, (x - 3 * cam.zoom, y - 3 * cam.zoom))

    def _draw_grenades(self, grenades) -> None:
        for grenade in grenades:
            x, y = self.cam.iso_to_screen(grenade["x"], grenade["y"], 0.18)
            radius = max(3, int(5 * self.cam.zoom))
            pygame.draw.circle(self.screen, (45, 52, 42), (int(x), int(y)), radius + 2)
            pygame.draw.circle(self.screen, (125, 145, 95), (int(x), int(y)), radius)
            pygame.draw.circle(self.screen, (220, 190, 115),
                               (int(x - radius * 0.35), int(y - radius * 0.35)),
                               max(1, radius // 3))

    def _draw_particles(self) -> None:
        self.particles.draw(self.screen, self.cam, self.quality)

    # ------------------------------------------------------------------
    def tick_weather(self, dt: float, world=None, player=None,
                     near_pond: bool = False) -> Optional[str]:
        """Advance the weather clock, shake decay and ambient particles.

        Returns a weather event name ("lightning") when it fired this
        frame so the caller can hook sounds; the visual reactions
        (flash, shake) are applied here automatically.  Thunder shake is
        applied when the delayed clap actually arrives, not on the flash.
        """
        self.shake.update(dt)
        if player is not None:
            self.weather.set_listener(player.x, player.y)
        ev = self.weather.update(dt, near_pond=near_pond)
        self.particles.set_wind(self.weather.wind_effect
                                * self.weather.wind_dir)
        if ev == "lightning":
            self._place_lightning_strike(world)
        thunder = self.weather.consume_thunder()
        if thunder is not None:
            # Closer/heavier claps shake a little more, but never enough to
            # disturb aiming: this only offsets the presented frame.
            self.shake.add(1.2 + 5.8 * thunder.power,
                           0.32 + 0.45 * thunder.power)
        return ev

    # ------------------------------------------------------------------
    def wind_energy(self) -> float:
        """0..1 energy driving how far and how fast vegetation sways."""
        return min(1.0, self.weather.wind_effect + self.weather.gust * 0.45)

    def advance_wind(self, dt: float) -> None:
        """Integrate the vegetation sway phase and ease the lean direction.

        The phase is accumulated: computing it as ``time * speed`` turns every
        small change in wind speed into a jump that grows with play time.  The
        lean direction is eased because ``weather.wind_dir`` flips instantly.
        """
        self.sway_phase = (self.sway_phase
                           + dt * (1.15 + 0.95 * self.wind_energy())) % math.tau
        self.wind_lean_dir += ((self.weather.wind_dir - self.wind_lean_dir)
                               * min(1.0, dt * 1.5))

    # ------------------------------------------------------------------
    def _place_lightning_strike(self, world) -> None:
        """Anchor the visible bolt at the strike distance chosen by weather."""
        wx, wy = self.weather.listener
        angle = self.weather.last_strike_angle
        distance = self.weather.last_strike_distance
        sx = wx + math.cos(angle) * distance
        sy = wy + math.sin(angle) * distance
        if world is not None:
            sx = max(2.0, min(world.W - 2.0, sx))
            sy = max(2.0, min(world.H - 2.0, sy))
        self._lightning_strike = (sx, sy)

    # ------------------------------------------------------------------
    def set_battery(self, battery: float) -> None:
        """Feed the survival system's flashlight battery to the lighting
        layer (drives the critical-low flicker)."""
        self._battery = float(battery)

    # ------------------------------------------------------------------
    def _draw_rain(self, dt: float, world=None) -> None:
        """Render rain as world-anchored 3D drops that fall onto real terrain.

        Drops carry their own speed, thickness, length and slant so the storm
        reads as varied sheets instead of one repeating streak.  Drops that
        land in the pond raise a bright expanding ring; land falls keep the
        original dust ring.
        """
        w = self.weather
        layer = self._rain_layer
        layer.fill((0, 0, 0, 0))
        if world is None or w.rain_amount < 0.06 or self.quality < 1:
            self._rain.clear()
            self._splashes.clear()
            return

        scale = quality_settings.particle_scale(self.quality)
        target = int((260 + 460 * w.rain_amount) * scale)
        minx, miny, maxx, maxy = self._cull_bounds()
        minx, miny = max(0, minx - 3), max(0, miny - 3)
        maxx, maxy = min(world.W, maxx + 3), min(world.H, maxy + 3)

        # Each drop lives at a world x/y coordinate and a real height above
        # the ground. Camera movement therefore reveals new rain in the world
        # instead of carrying a fixed screen-space rain texture with the player.
        while len(self._rain) < target:
            self._rain.append([
                random.uniform(minx, max(minx + 0.01, maxx)),
                random.uniform(miny, max(miny + 0.01, maxy)),
                random.uniform(2.5, 7.5),             # height
                random.uniform(0.65, 1.45),           # fall speed
                random.uniform(0.35, 1.0),            # depth / nearness
                random.uniform(0.72, 1.55),           # streak length
                random.choice((1, 1, 1, 2)),          # thickness
                random.uniform(-0.17, 0.17),          # per-drop slant
            ])
        if len(self._rain) > target:
            del self._rain[target:]

        wind = w.wind_effect * w.wind_dir
        water_z = None
        max_splashes = int((70 + 100 * w.rain_amount) * scale)
        alive_drops = []
        for drop in self._rain:
            wx, wy, z, speed, depth, length, thick, jitter = drop
            speed *= (0.9 + 0.5 * w.rain_amount)
            # Gusts push near drops harder; each drop adds its own slant.
            wx += (wind * (0.8 + depth * 2.0) + jitter) * dt
            wy += (wind * 0.22 + jitter * 0.35) * dt
            old_z = z
            z -= speed * (2.8 + depth * 1.8) * dt

            if z <= 0.0:
                tx, ty = int(wx), int(wy)
                if (0 <= tx < world.W and 0 <= ty < world.H
                        and len(self._splashes) < max_splashes):
                    kind = world.tiles[ty][tx]
                    if kind in (config.T_WATER, config.T_LILY,
                                config.T_BRIDGE):
                        if water_z is None:
                            water_z = self.env_renderer._water_surface_z(world)
                        self._splashes.append([
                            wx, wy, random.uniform(0.20, 0.42), 0.40,
                            random.uniform(0.10, 0.20), water_z, 1])
                    else:
                        ground_z = (world.height_at(wx, wy)
                                    * config.TERRAIN_HEIGHT_SCALE)
                        self._splashes.append([
                            wx, wy, random.uniform(0.12, 0.28), 0.28,
                            random.uniform(0.12, 0.22), ground_z, 0])
                continue

            sx, sy = self.cam.iso_to_screen(wx, wy, z)
            ex, ey = self.cam.iso_to_screen(wx - wind * 0.10,
                                             wy - wind * 0.025,
                                             max(0.0, old_z - 0.8))
            if -30 <= sx <= self.W + 30 and -40 <= sy <= self.H + 40:
                alpha = int((75 + 145 * depth) * w.rain_amount)
                color = (145 + int(30 * depth), 174 + int(28 * depth),
                         205 + int(25 * depth), min(235, alpha))
                dx = (ex - sx) * length
                dy = (ey - sy) * length
                pygame.draw.line(layer, color,
                                 (int(sx), int(sy)),
                                 (int(sx + dx), int(sy + dy)),
                                 thick)
            # Recycle drops that leave the simulated world bounds.
            if minx - 4 <= wx <= maxx + 4 and miny - 4 <= wy <= maxy + 4:
                drop[0], drop[1], drop[2] = wx, wy, z
                alive_drops.append(drop)
        self._rain = alive_drops

        # Splash rings are stored on the terrain/water too, so they remain in
        # place as the camera pans and are projected through the same view.
        alive_splashes = []
        for wx, wy, life, duration, radius, z, on_water in self._splashes:
            life -= dt
            if life <= 0:
                continue
            progress = 1.0 - life / duration
            sx, sy = self.cam.iso_to_screen(wx, wy, z)
            if on_water:
                rx = max(1, int(radius * self.cam.zoom *
                                (0.55 + progress * 2.6) * 34))
                ry = max(1, int(rx * 0.34))
                alpha = int(155 * (1.0 - progress) *
                            (0.55 + 0.45 * self.weather.rain_amount))
                if -24 <= sx <= self.W + 24 and -24 <= sy <= self.H + 24:
                    pygame.draw.ellipse(
                        layer, (188, 224, 240, alpha),
                        (int(sx - rx), int(sy - ry), rx * 2, ry * 2), 1)
                    if progress < 0.55:
                        pygame.draw.ellipse(
                            layer, (220, 240, 250, alpha // 2),
                            (int(sx - rx * 0.55), int(sy - ry * 0.55),
                             max(2, int(rx * 1.1)), max(1, int(ry * 1.1))), 1)
                    if progress < 0.22:
                        pygame.draw.line(
                            layer, (225, 242, 252, alpha),
                            (int(sx), int(sy - 3 * self.cam.zoom)),
                            (int(sx), int(sy - 8 * self.cam.zoom)), 1)
            else:
                rx = max(1, int(radius * self.cam.zoom *
                                (0.45 + progress * 2.0) * 32))
                ry = max(1, int(rx * 0.30))
                alpha = int(170 * (1.0 - progress))
                if -24 <= sx <= self.W + 24 and -24 <= sy <= self.H + 24:
                    pygame.draw.ellipse(layer, (175, 205, 225, alpha),
                                        (int(sx - rx), int(sy - ry),
                                         rx * 2, ry * 2), 1)
                    if progress < 0.24:
                        crown = max(1, int(rx * (1.0 - progress)))
                        pygame.draw.arc(layer, (215, 230, 242, alpha),
                                        (int(sx - crown), int(sy - crown * 0.5),
                                         crown * 2, max(2, crown)),
                                        0.12, 3.02, 1)
            alive_splashes.append(
                [wx, wy, life, duration, radius, z, on_water])
        self._splashes = alive_splashes
        self.screen.blit(layer, (0, 0))

    def _draw_lightning_bolt(self) -> None:
        """Draw a branching lightning strike anchored to a world location."""
        if self._lightning_strike is None or self.weather.lightning <= 0.03:
            return
        wx, wy = self._lightning_strike
        top = self.cam.iso_to_screen(wx, wy, 8.5)
        ground = self.cam.iso_to_screen(wx, wy, 0.0)
        if not (-180 <= ground[0] <= self.W + 180 and
                -220 <= ground[1] <= self.H + 180):
            # The strike is beyond the view: light the distant canopy instead.
            self._draw_sheet_lightning(wx, wy)
            return

        # Deterministic branches: the strike jitters in height, but does not
        # jump around the screen as the camera moves.
        rng = random.Random(int(wx * 7919 + wy * 104729))
        points = [top]
        for i in range(1, 9):
            z = 8.5 * (1.0 - i / 9.0)
            px = wx + rng.uniform(-0.42, 0.42)
            py = wy + rng.uniform(-0.28, 0.28)
            points.append(self.cam.iso_to_screen(px, py, z))
        points.append(ground)
        pts = [(int(x), int(y)) for x, y in points]
        power = float(getattr(self.weather, "last_strike_power", 0.7))
        pygame.draw.lines(self.screen, (95, 145, 205), False, pts,
                          3 + int(round(3 * power)))
        pygame.draw.lines(self.screen, (205, 226, 255), False, pts,
                          1 + int(round(power)))
        pygame.draw.lines(self.screen, (245, 250, 255), False, pts, 1)

        # A few short forks branch from the main channel toward the ground.
        for index in (2, 4, 6):
            x, y = pts[index]
            fork = [(x, y), (x + rng.randint(-22, 22),
                              y + rng.randint(12, 30)),
                    (x + rng.randint(-34, 34),
                     y + rng.randint(28, 48))]
            pygame.draw.lines(self.screen, (185, 215, 250), False, fork, 1)

        # Ground flash is localized at the strike point, not attached to player.
        gx, gy = ground
        self._lightning_glow.set_alpha(
            int((70 + 70 * power) * self.weather.lightning))
        self.screen.blit(self._lightning_glow,
                         (int(gx - 56), int(gy - 32)))

    def _draw_sheet_lightning(self, wx: float, wy: float) -> None:
        """Soft horizon glow for a strike that is outside the viewport."""
        flash = float(self.weather.lightning)
        if flash <= 0.03:
            return
        band = self._lightning_flash
        band.fill((0, 0, 0, 0))
        rng = random.Random(int(wx * 104729 + wy * 7919))
        base_y = int(self.H * 0.10)
        for i in range(4):
            alpha = int((42 - i * 8) * flash * (0.75 + 0.25 * rng.random()))
            if alpha <= 0:
                continue
            cx = rng.randint(-self.W // 4, self.W + self.W // 4)
            w = int(self.W * (0.55 - i * 0.10))
            y = base_y + i * int(self.H * 0.055)
            pygame.draw.ellipse(band, (190, 214, 245, alpha),
                                (cx - w // 2, y, w, max(18, self.H // 8)))
        self.screen.blit(band, (0, 0))

    def _draw_weather_tint(self) -> None:
        """Subtle cool wet-weather grading and a brief whole-scene lightning flash."""
        amount = self.weather.rain_amount
        fog = self.weather.fog_density
        alpha = int(22 * amount + 10 * fog)
        self._weather_tint.fill((12, 22, 38, min(64, alpha)))
        self.screen.blit(self._weather_tint, (0, 0))

    # ------------------------------------------------------------------
    def _enemy_lights(self, player, zombies: Sequence):
        """Subtle cool glow around nearby pursuing enemies (max 4, so
        light sources never reveal positions across the map)."""
        out = []
        if player is None:
            return out
        for z in zombies:
            if len(out) >= 4:
                break
            if not z.alive or z.state not in ("pursue", "attack",
                                              "investigating", "searching"):
                continue
            if z.dist2(player) > 30.0:
                continue
            sx, sy = self.cam.iso_to_screen(z.x, z.y, 0.0)
            out.append((sx, sy, 2.6, 0.30))
        return out

    # ------------------------------------------------------------------
    def _apply_lighting(self, world, player, zombies=()) -> None:
        # Lighting surfaces and radial light textures are cached by VisualEnhancement.
        # Keep a stable integration point for all quality presets and avoid
        # rebuilding full-resolution NumPy arrays on every frame.
        fog_beam = self.weather.rain_amount > 0.2
        # Zombies receive no artificial glow: they stay hidden until the
        # flashlight or a real environmental light source illuminates them.
        self.visual.apply_lighting(
            self.screen, self.cam, world, player, self.quality,
            battery=self._battery, fog_beam=fog_beam,
            time_value=self.time)

    # ------------------------------------------------------------------
    def render_frame(self, world, player, zombies, pickups, bullets,
                     dt: float, tension: float = 0.0,
                     grenades: Sequence = ()) -> None:
        """Render one full frame: world -> rain -> lighting ->
        lightweight atmospheric rendering. The HUD is drawn by the caller
        on top of the result, so UI stays perfectly readable.

        Screen shake is a *screen-space* view offset, not a change to the
        camera's world coordinates:

        1. The world pass (terrain, water, props, actors, rain and the
           lighting vignette) is drawn into ``_world_surface`` at the
           camera's unshifted projection.
        2. That whole layer is blitted to the display with the shake
           offset applied exactly once, so every environmental object
           moves together as one rigid body.
        3. The offset is cleared before returning, which keeps the HUD,
           inventory and menus drawn by the caller perfectly stationary
           and never leaks into aiming / collision / the next frame.
        """
        self.time += dt
        self.advance_wind(dt)
        if dt > 0:
            self._fps = self._fps * 0.9 + (1.0 / dt) * 0.1
        shake_dx, shake_dy = self.shake.offset()
        self.cam.set_render_offset(shake_dx, shake_dy)
        # The camera projection is intentionally *not* shifted by the
        # render offset: it stays a pure function of the world focus.  The
        # offset is stored on the camera so it can be read back after the
        # frame (used by tests / tools) and cleared in the ``finally``.
        try:
            # --- world pass into the unshifted layer -----------------
            ws = self._world_surface
            ws.fill((30, 26, 20))
            # All object renderers target ``self.screen``; for the duration
            # of the world pass we draw into the layer instead.
            real_screen = self.screen
            self.screen = ws
            try:
                self.draw_world(world, player, zombies, pickups, bullets, grenades)
                self._draw_rain(dt, world)
                self._draw_weather_tint()
                # Flashlight vignette / environmental lighting.
                if player is not None:
                    hp = getattr(player, "hp", 0.0)
                    if self._last_hp is not None and hp < self._last_hp - 0.01:
                        damage = min(1.0, (self._last_hp - hp) / 12.0)
                        self._damage_flash = max(self._damage_flash,
                                                 0.22 + 0.20 * damage)
                        self.shake.add(4.0, 0.5)
                    self._last_hp = hp
                    weapon = player.weapon
                    if weapon is not None and weapon.muzzle_timer > 0.04:
                        self.shake.add(1.4, 0.18)
                # Lightning bolt + flash are world-anchored; draw them on
                # the same layer so they shift with the storm.
                flash = float(self.weather.lightning)
                if flash > 0.02:
                    flash_alpha = max(0, min(225, int(18 + 205 * flash)))
                    self._lightning_tint.fill((205, 222, 245, flash_alpha))
                    ws.blit(self._lightning_tint, (0, 0))
                    self._draw_lightning_bolt()
                elif flash <= 0.0:
                    self._lightning_strike = None
            finally:
                self.screen = real_screen

            # --- composite the layer onto the display, shifted -------
            # The screen was already filled with the base colour in
            # previous frames; clear it first so the edge bands reveal
            # the dark background instead of a stale frame.
            self.screen.fill((30, 26, 20))
            if shake_dx or shake_dy:
                # One blit of the whole world layer at the shake offset.
                # The 6-px border is filled with the background colour so
                # no edge artefacts appear.
                self.screen.blit(ws, (int(shake_dx), int(shake_dy)))
            else:
                self.screen.blit(ws, (0, 0))

            # --- damage overlay (screen-space, does not shake) ------
            if self._damage_flash > 0.0:
                alpha = min(72, int(72 * self._damage_flash / 0.42))
                self._damage_overlay.fill((125, 18, 12, alpha))
                self.screen.blit(self._damage_overlay, (0, 0))
                self._damage_flash = max(0.0, self._damage_flash - dt)

            if self.show_debug:
                self._draw_debug()
        finally:
            # Never leak the shake into gameplay input, menus or the next
            # frame; the base camera focus was never modified to begin with.
            self.cam.clear_render_offset()



    # ------------------------------------------------------------------
    def _draw_debug(self) -> None:
        d = self._dbg_counts
        if not d:
            return
        if self._dbg_font is None:
            self._dbg_font = pygame.font.SysFont(
                "consolas,couriernew,monospace", 16)
        lines = [
            f"FPS: {self._fps:5.1f}",
            f"Player world: ({d['player_x']:.2f}, {d['player_y']:.2f})",
            f"Player screen: ({d['player_sx']:.0f}, {d['player_sy']:.0f})",
            f"Camera: ({d['cam_x']:.2f}, {d['cam_y']:.2f})  zoom={d['cam_zoom']:.2f}",
            f"Map tiles: {d['tiles_total']}",
            f"Obstacles total/visible: {d['obstacles_total']}/{d['obstacles_visible']}",
            f"Depth items: {d['depth_items']}  drawn: {d['drawn_items']}",
            f"Zombies: {d['zombies']}  Pickups: {d['pickups']}  Bullets: {d['bullets']}",
        ]
        timings = self.world_pipeline.timing_summary()
        if timings:
            lines.append("Render passes (ms):")
            lines.extend(f"  {name}: {ms:.2f}" for name, ms in timings[:4])
        x, y = 12, self.H - len(lines) * 20 - 12
        bg = pygame.Surface((360, len(lines) * 20 + 8), pygame.SRCALPHA)
        bg.fill((0, 0, 0, 160))
        self.screen.blit(bg, (x - 6, y - 4))
        for line in lines:
            surf = self._dbg_font.render(line, True, (200, 255, 160))
            self.screen.blit(surf, (x, y))
            y += 20

