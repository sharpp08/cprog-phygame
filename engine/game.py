"""The game: owns state, the loop, menus and ties every system together."""
from __future__ import annotations

from typing import Callable, Optional
import json
import os
from time import perf_counter

import pygame

import config
from engine.asset_manager import AssetManager
from engine.audio_manager import AudioManager
from engine.camera import Camera
from engine.input_manager import InputManager
from engine.particles import ParticleSystem
from engine.renderer import Renderer
from entities.player import Player
from entities.weapon import Weapon
from systems.combat import CombatSystem
from systems.inventory import apply_pickup, roll_zombie_loot
from systems.progression import Progression
from systems.horror_director import HorrorDirector
from systems.horde_director import HordeDirector
from systems.survival import SurvivalSystem
from systems.survival_events import SurvivalEventDirector
from systems.journal import Journal
from systems.save_manager import SaveManager
from graphics.startup_optimizer import prepare_startup
from profiling.auto_quality import AutoQualityController
from profiling.performance_monitor import FramePaceMonitor
from ui.game_over import GameOver
from ui.hud import HUD
from ui.main_menu import MainMenu
from ui.pause_menu import PauseMenu
from ui.inventory_menu import InventoryMenu
from ui.journal_menu import JournalMenu
from ui.settings_menu import SettingsMenu
from ui.widgets import FontSet
from ui.loading_screen import LoadingScreen
from engine.cinematic import OpeningCinematic


def _ease(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return t * t * (3.0 - 2.0 * t)


class Game:
    def __init__(self, window) -> None:
        self.window = window
        self.screen = window.screen
        self.settings = {
            "master": config.MASTER_VOL, "music": config.MUSIC_VOL,
            "sfx": config.SFX_VOL, "resolution": config.DEFAULT_RESOLUTION,
            "fullscreen": config.FULLSCREEN, "quality": 2,
            "zoom": config.DEFAULT_ZOOM,
            "auto_quality": True,
        }
        self._settings_path = os.path.join(config.SAVE_DIR, "settings.json")
        self._load_user_settings()
        self.audio = AudioManager()
        self.assets = AssetManager()
        self.particles = ParticleSystem()
        self.input = InputManager()
        self.save_manager = SaveManager()
        self.fonts = FontSet()
        # Opt-in subsystem profiler (off by default; F2 toggles + reports).
        from profiling.system_profiler import SystemProfiler
        self.profiler = SystemProfiler(enabled=False)
        self.frame_monitor = FramePaceMonitor(window=240)
        self.auto_quality = AutoQualityController()
        self._effective_quality = int(self.settings["quality"])

        self.state = "menu"
        self._settings_return = "menu"
        self.running = True
        self.clock = pygame.time.Clock()
        self.dt = 1.0 / config.TARGET_FPS
        self._fixed_dt = 1.0 / config.TARGET_FPS
        self._sim_accumulator = 0.0
        self._menu_time = 0.0

        # menus
        self.main_menu = MainMenu(*self.screen.get_size(),
                                  self.save_manager.has_save())
        self.loading_screen = LoadingScreen(config.WINDOW_W, config.WINDOW_H)
        self.pause_menu: Optional[PauseMenu] = None
        self.inventory_menu: Optional[InventoryMenu] = None
        self.journal_menu: Optional[JournalMenu] = None
        self.settings_menu: Optional[SettingsMenu] = None
        self.game_over: Optional[GameOver] = None
        self.hud: Optional[HUD] = None

        # per-game objects (None until a game starts)
        self.wm = None
        self.player: Optional[Player] = None
        self.cam: Optional[Camera] = None
        self.renderer: Optional[Renderer] = None
        self.combat: Optional[CombatSystem] = None
        self.progression: Optional[Progression] = None
        self.survival: Optional[SurvivalSystem] = None
        self.events: Optional[SurvivalEventDirector] = None
        self.horror: Optional[HorrorDirector] = None
        self.hordes: Optional[HordeDirector] = None
        self.journal: Optional[Journal] = None
        self._last_wave = 1
        self._last_level = 1
        self._prev_hp = 0.0
        self._heartbeat_timer = 0.0
        self._breath_timer = 0.0
        self._last_nearby_threats = 0
        self._last = pygame.time.get_ticks()

    # ------------------------------------------------------------------
    def _load_user_settings(self) -> None:
        """Load validated user preferences independently of the game save."""
        try:
            with open(self._settings_path, "r", encoding="utf-8") as handle:
                saved = json.load(handle)
            if not isinstance(saved, dict):
                return
            for key in ("master", "music", "sfx"):
                if key in saved:
                    self.settings[key] = max(0.0, min(1.0, float(saved[key])))
            if "resolution" in saved:
                self.settings["resolution"] = max(0, min(
                    len(config.RESOLUTIONS) - 1, int(saved["resolution"])))
            if "fullscreen" in saved:
                self.settings["fullscreen"] = bool(saved["fullscreen"])
            if "quality" in saved:
                self.settings["quality"] = max(0, min(3, int(saved["quality"])))
            if "zoom" in saved:
                self.settings["zoom"] = max(config.ZOOM_MIN, min(
                    config.ZOOM_MAX, float(saved["zoom"])))
            if "auto_quality" in saved:
                self.settings["auto_quality"] = bool(saved["auto_quality"])
        except (OSError, ValueError, TypeError, json.JSONDecodeError):
            pass

    def _save_user_settings(self) -> None:
        """Persist preferences even when the player has no active save."""
        try:
            os.makedirs(os.path.dirname(self._settings_path), exist_ok=True)
            with open(self._settings_path, "w", encoding="utf-8") as handle:
                json.dump(self.settings, handle, indent=2)
        except OSError as exc:
            print(f"[Settings] Could not save preferences: {exc}")

    def _init_audio(self) -> None:
        self.audio.init()
        self.audio.set_volumes(self.settings["master"], self.settings["music"],
                               self.settings["sfx"])

    # ------------------------------------------------------------------
    def apply_settings(self, apply_window: bool = True) -> None:
        self.assets.set_quality(int(self.settings["quality"]))
        if self.cam is not None:
            self.cam.set_zoom(float(self.settings["zoom"]))
        if self.renderer is not None:
            self.renderer._apply_quality(int(self.settings["quality"]))
            self._effective_quality = int(self.settings["quality"])
        self.auto_quality.reset(self._effective_quality)
        if apply_window:
            self.window.set_mode(self.settings["resolution"],
                                self.settings["fullscreen"])
            self.screen = self.window.screen
            # Asset generation is deferred until the startup loading scene is
            # already visible; a display change does not require rebuilding it.
            self._rebind_game()
            w, h = self.screen.get_size()
            self.loading_screen = LoadingScreen(w, h)
            if self.renderer is not None:
                    self.main_menu = MainMenu(w, h, self.save_manager.has_save())
            if self.hud is not None:
                self.hud.set_size(w, h)
            if self.pause_menu is not None:
                self.pause_menu = PauseMenu(w, h)
            if self.game_over is not None:
                self.game_over = GameOver(w, h)
        self.audio.set_volumes(self.settings["master"],
                              self.settings["music"],
                              self.settings["sfx"])
        self._save_user_settings()

    def _rebind_game(self) -> None:
        w, h = self.screen.get_size()
        if self.cam is not None:
            self.cam.set_size(w, h)
        if self.renderer is not None:
            self.renderer.screen = self.screen
            self.renderer.W, self.renderer.H = w, h
            self.renderer._prep_fog()
        self.hud = HUD(w, h)

    # ------------------------------------------------------------------
    # Transitions
    # ------------------------------------------------------------------
    def _pump_transition_events(self) -> bool:
        """Handle quit/alt-f4 while a transition holds the loop; True=alive."""
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.running = False
                return False
            if event.type == pygame.KEYDOWN and                     event.key == pygame.K_F4 and                     (pygame.key.get_mods() & pygame.KMOD_ALT):
                self.running = False
                return False
        return True

    def _crossfade(self, render_new: Callable[[], None],
                   duration: float = 0.7) -> None:
        """Blend smoothly from the current frame to render_new()'s frame.

        Eliminates black-screen flashes and abrupt scene changes between
        the menu, loading screen, gameplay and settings.
        """
        if not self.running:
            return
        prev = self.screen.copy()
        render_new()
        nxt = self.screen.copy()
        clock = pygame.time.Clock()
        started = pygame.time.get_ticks()
        ms = max(1, int(duration * 1000))
        while self.running:
            if not self._pump_transition_events():
                return
            k = min(1.0, (pygame.time.get_ticks() - started) / ms)
            e = _ease(k)
            self.screen.blit(prev, (0, 0))
            nxt.set_alpha(int(255 * e))
            self.screen.blit(nxt, (0, 0))
            nxt.set_alpha(255)
            pygame.display.flip()
            if k >= 1.0:
                break
            clock.tick(60)
        self.screen.blit(nxt, (0, 0))
        pygame.display.flip()

    def _present(self) -> None:
        """Immediately draw and show the current state (post mode change)."""
        self._render()
        pygame.display.flip()

    def _draw_menu_scene(self) -> None:
        self.main_menu.draw(self.screen, self.fonts,
                            self.dt if self.dt > 0 else 1.0 / 60.0)

    # ------------------------------------------------------------------
    def start_new(self) -> None:
        # Fade out of whatever screen we are on into the loading interstitial
        # so world generation never starts from a black or stale frame.
        self.audio.stop_weather()
        self._crossfade(lambda: self.loading_screen.draw(
            self.screen, 0.0, "GENERATING A NEW WORLD"), duration=0.45)
        self._show_loading_screen("GENERATING A NEW WORLD")
        self._init_world()
        self.player = Player(float(self.wm.world.start[0]),
                             float(self.wm.world.start[1]))
        self.wm.setup(self.player, self.audio, self.particles)
        self.combat = CombatSystem(self.wm.grid)
        self.progression = Progression()
        self.survival = SurvivalSystem()
        self.events = SurvivalEventDirector()
        self.journal = Journal()
        self.journal.bind_world(self.wm.world)
        self._last_wave = 1
        self._last_level = 1
        self.player.flashlight_on = self.survival.flashlight_on
        self.horror = HorrorDirector()
        self.hordes = HordeDirector()
        self.cam = Camera(*self.screen.get_size(),
                          zoom=self.settings["zoom"])
        self.cam.set_target(self.player.x, self.player.y)
        self.cam.clamp(0, 0, self.wm.world.W, self.wm.world.H)
        self.renderer = Renderer(self.screen, self.cam, self.assets,
                                 self.particles)
        self.renderer._apply_quality(int(self.settings["quality"]))
        self._effective_quality = int(self.settings["quality"])
        self.auto_quality.reset(self._effective_quality)
        self.renderer.weather.set_audio(self.audio)
        w, h = self.screen.get_size()
        self.renderer.W, self.renderer.H = w, h
        self.renderer._prep_fog()
        self.hud = HUD(w, h)
        self._prev_hp = self.player.hp
        self._last_nearby_threats = 0
        self.state = "playing"
        self.save_manager.delete()
        self.audio.play_music("ambient")
        self.progression.notify("Survive the forest. Scavenge what you need.")
        # Ease into the first gameplay frame instead of popping.
        self._present()
        self._crossfade(self._render, duration=0.6)
        self._print_world_diagnostics()

    def _show_loading_screen(self, message: str) -> None:
        """Present a short animated forest interstitial before world setup."""
        if not self.running:
            return
        clock = pygame.time.Clock()
        started = pygame.time.get_ticks()
        duration = 1050
        while self.running and pygame.time.get_ticks() - started < duration:
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    self.running = False
                    return
                if event.type == pygame.KEYDOWN and event.key == pygame.K_F4 and (pygame.key.get_mods() & pygame.KMOD_ALT):
                    self.running = False
                    return
            elapsed = (pygame.time.get_ticks() - started) / 1000.0
            self.loading_screen.draw(self.screen, elapsed, message)
            pygame.display.flip()
            clock.tick(45)

    def _init_world(self) -> None:
        from systems.world_manager import WorldManager
        self.wm = WorldManager()
        self.particles.clear()

    # ------------------------------------------------------------------
    def _print_world_diagnostics(self) -> None:
        """Print a one-time diagnostic summary of entity creation and
        registration to confirm the world is populated at startup."""
        w = self.wm.world
        trees = [o for o in w.obstacles if o.kind == "tree"]
        rocks = [o for o in w.obstacles if o.kind == "rock"]
        bushes = [o for o in w.obstacles if o.kind == "bush"]
        zombies = self.wm.controller.zombies
        psx, psy = self.cam.iso_to_screen(self.player.x, self.player.y, 0.0)
        in_view = 0
        for o in w.obstacles:
            ox, oy = self.cam.iso_to_screen(o.x, o.y, 0.0)
            if -160 <= ox <= self.cam.sw + 160 and \
                    -180 <= oy <= self.cam.sh + 80:
                in_view += 1
        print("=" * 60)
        print("WORLD INITIALIZED: YES")
        print(f"PLAYER CREATED: YES  pos=({self.player.x:.1f}, "
              f"{self.player.y:.1f}) hp={self.player.hp}")
        print(f"PLAYER REGISTERED: YES  screen=({psx:.0f}, {psy:.0f})")
        print(f"TREES GENERATED: {len(trees)}")
        print(f"TREES REGISTERED: {len(trees)} (in world.obstacles)")
        print(f"ROCKS GENERATED: {len(rocks)}")
        print(f"BUSHES GENERATED: {len(bushes)}")
        print(f"ENEMIES SPAWNED: {len(zombies)}")
        print(f"ENEMIES REGISTERED: {len(zombies)} (in controller.zombies)")
        print(f"RENDERABLE ENTITIES (obstacles): {len(w.obstacles)}")
        print(f"VISIBLE ENTITIES (obstacles in view): {in_view}")
        print(f"PICKUPS: {len(self.wm.pickups)}")
        print(f"MAP: {w.W}x{w.H}  CAMERA: ({self.cam.fx:.1f}, "
              f"{self.cam.fy:.1f}) zoom={self.cam.zoom:.2f}")
        print("=" * 60)

    # ------------------------------------------------------------------
    def load_game(self) -> bool:
        self.audio.stop_weather()
        self._crossfade(lambda: self.loading_screen.draw(
            self.screen, 0.0, "RESTORING YOUR LAST JOURNEY"), duration=0.45)
        self._show_loading_screen("RESTORING YOUR LAST JOURNEY")
        data = self.save_manager.load()
        if data is None:
            self.start_new()
            return False
        self._init_world()
        pd = data["player"]
        saved_world = data.get("world", {})
        if not isinstance(saved_world, dict):
            saved_world = {}
        saved_w = max(2, int(saved_world.get("width", 48)))
        saved_h = max(2, int(saved_world.get("height", 48)))
        px = float(pd["x"]) * (self.wm.world.W - 1) / (saved_w - 1)
        py = float(pd["y"]) * (self.wm.world.H - 1) / (saved_h - 1)
        # Old 48x48 saves are proportionally migrated to the expanded forest.
        if self.wm.grid.is_blocked(int(round(px)), int(round(py))):
            clear_x, clear_y = self.wm.grid.find_clear_tile((px, py))
            px, py = clear_x + 0.5, clear_y + 0.5
        weapons = [Weapon.from_dict(w) for w in pd["weapons"]]
        self.player = Player(px, py, weapons=weapons)
        self.player.current = pd.get("current", 0)
        self.player.max_hp = max(config.PLAYER_MAX_HP,
                                 min(400.0, float(pd.get(
                                     "max_hp", config.PLAYER_MAX_HP))))
        self.player.hp = min(self.player.max_hp,
                             float(pd.get("hp", config.PLAYER_MAX_HP)))
        self.player.damage_multiplier = max(
            0.5, min(4.0, float(pd.get("damage_multiplier", 1.0))))
        self.player.speed_multiplier = max(
            0.5, min(2.0, float(pd.get("speed_multiplier", 1.0))))
        self.player.heal_multiplier = max(
            1.0, min(3.0, float(pd.get("heal_multiplier", 1.0))))
        attachments = pd.get("attachments", {})
        if isinstance(attachments, dict):
            for attachment, count in attachments.items():
                try:
                    amount = max(0, min(9, int(count)))
                except (TypeError, ValueError):
                    continue
                for _ in range(amount):
                    self.player.add_attachment(str(attachment))
        pg = data["progression"]
        self.wm.setup(self.player, self.audio, self.particles)
        self.combat = CombatSystem(self.wm.grid)
        self.progression = Progression()
        self.survival = SurvivalSystem()
        self.events = SurvivalEventDirector()
        self.journal = Journal.from_dict(data.get("journal", {}))
        self.journal.bind_world(self.wm.world)
        self.horror = HorrorDirector()
        self.hordes = HordeDirector()
        sd = data.get("survival", {})
        self.survival.stamina = float(sd.get("stamina", 100.0))
        self.survival.scrap = int(sd.get("scrap", 0))
        self.survival.flashlight_battery = float(sd.get("flashlight_battery", 100.0))
        self.survival.sanity = max(0.0, min(100.0, float(sd.get("sanity", 100.0))))
        self.survival.battery_cells = int(sd.get("battery_cells", 2))
        self.survival.flashlight_on = bool(sd.get("flashlight_on", True))
        self.survival.medkits = max(0, min(9, int(sd.get("medkits", 1))))
        self.survival.grenades = max(0, min(9, int(sd.get("grenades", 2))))
        self.survival.hunger = max(0.0, min(100.0, float(sd.get("hunger", 100.0))))
        self.survival.thirst = max(0.0, min(100.0, float(sd.get("thirst", 100.0))))
        self.survival.food = max(0, min(9, int(sd.get("food", 2))))
        self.survival.water = max(0, min(9, int(sd.get("water", 2))))
        self.player.flashlight_on = self.survival.flashlight_on
        self.progression.state = "playing"
        self.progression.score = pg.get("score", 0)
        self.progression.kills = pg.get("kills", 0)
        self.progression.time = pg.get("time", 0.0)
        self.progression.wave = max(1, int(pg.get("wave", 1)))
        self.progression.restore_progress(pg)
        self._last_wave = self.progression.wave
        self._last_level = self.progression.level
        self.cam = Camera(*self.screen.get_size(),
                          zoom=self.settings["zoom"])
        self.cam.set_target(self.player.x, self.player.y)
        self.cam.clamp(0, 0, self.wm.world.W, self.wm.world.H)
        self.renderer = Renderer(self.screen, self.cam, self.assets,
                                 self.particles)
        self.renderer._apply_quality(int(self.settings["quality"]))
        self.renderer.weather.set_audio(self.audio)
        w, h = self.screen.get_size()
        self.renderer.W, self.renderer.H = w, h
        self.renderer._prep_fog()
        self.hud = HUD(w, h)
        self._prev_hp = self.player.hp
        self._last_nearby_threats = 0
        self.state = "playing"
        self.audio.play_music("ambient")
        # restore persisted graphics / audio settings from the save
        self.settings.update({k: v for k, v in
                              data.get("settings", {}).items()
                              if k in self.settings})
        self._present()
        self._crossfade(self._render, duration=0.6)
        return True

    # ------------------------------------------------------------------
    def _enter_gameover(self) -> None:
        self.state = "gameover"
        self.game_over = GameOver(*self.screen.get_size())
        self._run_records = self.save_manager.record_run(self.progression)
        self.audio.stop_music()
        self.audio.stop_weather()
        # A lost run must not be offered as a resumable Continue save with
        # zero HP. Progress is saved only when the player deliberately
        # returns to the main menu while still alive.
        self.save_manager.delete()
        # Present the game-over screen through the shared renderer first so
        # the crossfade starts from the live world frame, not a stale menu.
        self._present()
        self._crossfade(self._render, duration=0.55)

    # ------------------------------------------------------------------
    def _play_opening_cinematic(self) -> bool:
        """Play the real-time opening sequence once per launch.

        Returns True when it reached the menu transition on its own, False if
        it was skipped, interrupted or could not start.
        """
        if not self.running:
            return False
        try:
            cinematic = OpeningCinematic(
                self.screen, self.assets, self.audio,
                fonts=self.fonts,
                quality=int(self.settings["quality"]),
                menu_renderer=self._draw_menu_scene)
        except Exception as exc:
            print(f"[Cinematic] Could not start: {exc}")
            return False

        print("[Cinematic] Opening sequence playing (ESC / SPACE to skip)")
        clock = pygame.time.Clock()
        dt = 1.0 / 60.0
        try:
            while self.running and cinematic.update(dt):
                for event in pygame.event.get():
                    if event.type == pygame.QUIT:
                        self.running = False
                        break
                    if (event.type == pygame.KEYDOWN
                            and event.key == pygame.K_F4
                            and (pygame.key.get_mods() & pygame.KMOD_ALT)):
                        self.running = False
                        break
                    cinematic.handle_event(event)
                if not self.running:
                    break
                # Let the menu that fades in on the last scene animate at the
                # cinematic's real frame rate rather than a stale fixed step.
                self.dt = max(dt, 1e-4)
                cinematic.render(self.screen)
                pygame.display.flip()
                dt = min(max(clock.tick(60) / 1000.0, 0.0), 0.05)
        except Exception as exc:
            print(f"[Cinematic] Sequence interrupted: {exc}")
        finally:
            cinematic.cleanup()

        if cinematic.skipped and self.running:
            print("[Cinematic] Skipped by player")
        return cinematic.finished and not cinematic.skipped

    def run(self) -> None:
        self._init_audio()
        self.loading_screen = LoadingScreen(*self.screen.get_size())
        self._show_loading_screen("INITIALIZING THE FOREST")
        # Prepare changed Python bytecode before entering the menu. This is
        # non-fatal and does not initialize graphics APIs.
        startup = prepare_startup(config.PROJECT_ROOT)
        if startup["python_compiled"]:
            print("[Startup] Python bytecode preparation complete")
        else:
            detail = startup["python_error"] or "one or more modules could not be compiled"
            print(f"[Startup] Python precompile warning: {detail}")
        self.assets.build()
        print("[Assets] Prebuilt asset groups: " + ", ".join(
            f"{name}={ms:.1f}ms" for name, ms in self.assets.build_timings.items()))
        # The opening cinematic is rendered in-engine and plays once per
        # launch. Assets must exist before it starts; skipping is immediate.
        completed = self._play_opening_cinematic()
        if not self.running:
            self._save_user_settings()
            pygame.quit()
            return
        self.audio.play_music("menu")
        self.state = "menu"
        if completed:
            # The final cinematic scene already cross-faded into the live menu.
            self._draw_menu_scene()
            pygame.display.flip()
        else:
            self._crossfade(self._draw_menu_scene, duration=0.45)
        while self.running:
            self._frame()
        self._save_user_settings()
        pygame.quit()

    def _draw_game_cursor(self) -> None:
        """Draw the in-game aiming reticle over the world, not over menus."""
        if self.state != "playing":
            return
        x, y = pygame.mouse.get_pos()
        surface = self.screen

        # Dark under-stroke keeps the thin reticle readable over bright ground.
        arms = (
            ((x - 13, y), (x - 5, y)),
            ((x + 5, y), (x + 13, y)),
            ((x, y - 13), (x, y - 5)),
            ((x, y + 5), (x, y + 13)),
        )
        for start, end in arms:
            pygame.draw.line(surface, (8, 10, 11), start, end, 5)
        for start, end in arms:
            pygame.draw.line(surface, (225, 232, 222), start, end, 2)

        pygame.draw.circle(surface, (8, 10, 11), (x, y), 4, 2)
        pygame.draw.circle(surface, (190, 42, 36), (x, y), 2)
        pygame.draw.circle(surface, (225, 232, 222), (x, y), 1)

    # ------------------------------------------------------------------
    def _frame(self) -> None:
        prof = self.profiler
        frame_started = perf_counter()
        prof.begin_frame()
        # Fixed-step simulation keeps movement, collision and animation stable.
        frame_dt = min(max((pygame.time.get_ticks() - self._last) / 1000.0,
                           0.0), 0.1)
        self._last = pygame.time.get_ticks()
        for event in pygame.event.get():
            self._on_event(event)
        self._sim_accumulator = min(
            self._sim_accumulator + frame_dt, self._fixed_dt * 8.0)
        steps = 0
        while self._sim_accumulator >= self._fixed_dt and steps < 8:
            self.dt = self._fixed_dt
            self._update(self._fixed_dt)
            self._sim_accumulator -= self._fixed_dt
            steps += 1
        if prof.enabled:
            prof.record("simulation")
        if self.state != "playing":
            self.audio.set_walking(0.0)  # silent while paused or in menus
        if self.state == "menu":
            # Menu animations run on real frame time, not the fixed step.
            self.dt = max(frame_dt, 1e-4)
        # Keep the operating-system pointer for menus; use our reticle in play.
        pygame.mouse.set_visible(self.state != "playing")
        self._render()
        self._draw_game_cursor()
        if prof.enabled:
            prof.record("render")
        # Work time excludes the intentional frame-cap wait. Auto quality
        # reacts to simulation/render cost, not to the selected FPS limiter.
        work_seconds = max(0.0, perf_counter() - frame_started)
        self.clock.tick(config.MAX_RENDER_FPS)
        pygame.display.flip()
        # Frame pacing includes presentation and the limiter so the reported
        # FPS/1%-low figures match the cadence actually experienced in-game.
        actual_seconds = max(0.0, perf_counter() - frame_started)
        self.frame_monitor.add_frame(actual_seconds, work_seconds)
        if self.state == "playing" and self.settings.get("auto_quality", True):
            next_quality = self.auto_quality.update(
                work_seconds * 1000.0, int(self.settings["quality"]),
                self._effective_quality)
            if next_quality is not None and self.renderer is not None:
                self._effective_quality = next_quality
                self.renderer._apply_quality(next_quality)
                print(f"[Auto Graphics] Quality adjusted to "
                      f"{config.QUALITY[next_quality]}")
        self.input.end_frame()
        if prof.enabled:
            prof.record("present")
            prof.end_frame()

    # ------------------------------------------------------------------
    def _on_event(self, event) -> None:
        if event.type == pygame.QUIT:
            self.running = False
            return
        if event.type == pygame.KEYDOWN and event.key == pygame.K_F1:
            if self.renderer is not None:
                self.renderer.show_debug = not self.renderer.show_debug
            return
        if event.type == pygame.KEYDOWN and event.key == pygame.K_F3:
            self.settings["auto_quality"] = not self.settings.get(
                "auto_quality", True)
            if not self.settings["auto_quality"]:
                self._effective_quality = int(self.settings["quality"])
                if self.renderer is not None:
                    self.renderer._apply_quality(self._effective_quality)
            self.auto_quality.reset(self._effective_quality)
            if self.settings_menu is not None:
                self.settings_menu._refresh_labels()
            state = "ON" if self.settings["auto_quality"] else "OFF"
            if self.progression is not None and self.state == "playing":
                self.progression.notify(f"Automatic graphics: {state}", 1.8)
            else:
                print(f"[Auto Graphics] {state}")
            self._save_user_settings()
            return
        if event.type == pygame.KEYDOWN and event.key == pygame.K_F2:
            # Toggle the opt-in subsystem profiler and print a ranked report.
            self.profiler.enabled = not self.profiler.enabled
            if self.profiler.enabled:
                self.profiler.reset()
            else:
                print(self.profiler.report())
                print(self.frame_monitor.report())
            return
        if self.state == "menu":
            self._handle_menu_result(self.main_menu.handle(event,
                                                           self.audio))
        elif self.state == "playing":
            if event.type == pygame.KEYDOWN and event.key in (pygame.K_i, pygame.K_TAB):
                self._open_inventory()
                return
            if event.type == pygame.KEYDOWN and event.key == pygame.K_j:
                self._open_journal()
                return
            self.input.process(event)
            if event.type == pygame.KEYDOWN and event.key == pygame.K_m:
                if self.hud is not None:
                    self.hud.radar_enabled = not self.hud.radar_enabled
                    self.progression.notify(
                        "Field radar enabled" if self.hud.radar_enabled
                        else "Field radar hidden", 1.2)
            if event.type == pygame.KEYDOWN and event.key == pygame.K_f:
                if self.survival is not None:
                    enabled = self.survival.toggle_flashlight()
                    self.player.flashlight_on = enabled
                    self.progression.notify(
                        "Flashlight ON" if enabled else "Flashlight OFF", 1.5)
            if event.type == pygame.KEYDOWN and event.key == pygame.K_b:
                if self.survival and self.survival.replace_battery():
                    self.player.flashlight_on = self.survival.flashlight_on
                    self.progression.notify("Fresh flashlight cell installed", 2.0)
                    self.audio.play("battery_swap")
                elif self.survival:
                    self.progression.notify("No spare cell or battery is already full", 2.0)
            if event.type == pygame.KEYDOWN and event.key == pygame.K_c:
                if self.survival and self.survival.craft_medkit(self.player):
                    self.progression.notify("Medkit crafted and stored", 2.5)
                    self.audio.play("pickup")
                elif self.survival:
                    self.progression.notify("Need 3 scrap and missing health to craft", 2.0)
            if event.type == pygame.KEYDOWN and event.key == pygame.K_q:
                if self.combat is not None and \
                        self.combat.request_melee(self.player):
                    self.wm.controller.emit_noise(
                        self.player.x, self.player.y, 4.5, 0.5)
                    self.audio.play("weapon_switch")
            if event.type == pygame.KEYDOWN and event.key == pygame.K_n:
                if self.survival and self.survival.craft_ammo(self.player.weapon):
                    self.progression.notify("Ammunition crafted from scrap", 2.0)
                    self.audio.play("reload")
                elif self.survival:
                    self.progression.notify("Need 4 scrap and reserve space", 2.0)
            if event.type == pygame.KEYDOWN and event.key == pygame.K_g:
                if self.survival and self.survival.grenades > 0 and self.combat:
                    if self.combat.throw_grenade(self.player, self.player.aim):
                        self.survival.grenades -= 1
                        self.wm.controller.emit_noise(self.player.x, self.player.y, 15.0, 1.0)
                elif self.survival:
                    self.progression.notify("No grenades available", 1.5)
            if event.type == pygame.KEYDOWN and event.key == pygame.K_x:
                if self.survival and self.survival.eat_food():
                    self.progression.notify("Ration eaten — hunger reduced", 1.8)
                elif self.survival:
                    self.progression.notify("No food available or hunger is already low", 1.8)
            if event.type == pygame.KEYDOWN and event.key == pygame.K_v:
                if self.survival and self.survival.drink_water():
                    self.progression.notify("Water consumed — thirst reduced", 1.8)
                elif self.survival:
                    self.progression.notify("No clean water available or thirst is low", 1.8)
            if event.type == pygame.KEYDOWN and event.key == pygame.K_h:
                if self.survival and self.survival.use_medkit(self.player):
                    self.progression.notify("Medkit used (+40 HP)", 1.8)
                    self.audio.play("medkit_use")
                elif self.survival:
                    self.progression.notify("No medkit or health is already full", 1.8)
            if InputManager.pause_pressed():
                self._open_pause()
        elif self.state == "inventory":
            if self.inventory_menu is not None:
                result = self.inventory_menu.handle(
                    event, self.player, self.survival, self.audio)
                if result == "close":
                    self.inventory_menu = None
                    self.state = "playing"
        elif self.state == "journal":
            if self.journal_menu is not None:
                if self.journal_menu.handle(event, self.audio) == "close":
                    self.journal_menu = None
                    self.state = "playing"
        elif self.state == "paused":
            self._handle_pause_result(self.pause_menu.handle(event,
                                                             self.audio))
        elif self.state == "settings":
            if self.settings_menu is not None:
                res = self.settings_menu.handle(event)
                if res == "back":
                    self.apply_settings(True)
                    self.state = self._settings_return
                    self.settings_menu = None
                    # Re-present immediately so a resolution/fullscreen
                    # change never leaves a black or stale frame visible.
                    self._present()
        elif self.state == "gameover":
            if self.game_over:
                res = self.game_over.handle(event, self.audio)
                if res == "restart":
                    self.start_new()
                elif res == "main_menu":
                    self._to_main_menu()

    # ------------------------------------------------------------------
    def _handle_menu_result(self, res) -> None:
        if res == "start":
            self.start_new()
        elif res == "continue":
            self.load_game()
        elif res == "settings":
            self._open_settings("menu")
        elif res == "exit":
            self.running = False

    def _open_settings(self, return_state: str) -> None:
        self._settings_return = return_state
        self.settings_menu = SettingsMenu(
            *self.screen.get_size(), self.settings, self.audio,
            camera=self.cam, on_apply=lambda: self.apply_settings(False))
        self.settings_menu.set_back_target(return_state)
        self.state = "settings"
        # Fade into the settings page over the preserved background.
        self._crossfade(self._render, duration=0.35)

    def _open_inventory(self) -> None:
        self.inventory_menu = InventoryMenu(*self.screen.get_size())
        self.state = "inventory"
        self.audio.play("inventory_open")
        self._crossfade(self._render, duration=0.18)

    def _open_journal(self) -> None:
        self.journal_menu = JournalMenu(*self.screen.get_size())
        self.state = "journal"
        self.audio.play("journal_open")
        self._crossfade(self._render, duration=0.18)

    def _open_pause(self) -> None:
        self.pause_menu = PauseMenu(*self.screen.get_size())
        self.state = "paused"
        self._crossfade(self._render, duration=0.3)

    def _handle_pause_result(self, res) -> None:
        if res == "resume":
            self.state = "playing"
            self._present()
            self._crossfade(self._render, duration=0.3)
        elif res == "settings":
            self._open_settings("paused")
        elif res == "restart":
            self.start_new()
        elif res == "main_menu":
            self._to_main_menu()
        elif res == "exit":
            self.running = False

    def _to_main_menu(self) -> None:
        if self.player is not None and self.progression is not None \
                and self.progression.state == "playing":
            self.save_manager.save(self.player, self.progression,
                                   self.settings, self.survival,
                                   getattr(self, "journal", None))
        self.audio.stop_weather()
        self.state = "menu"
        self.settings_menu = None
        self.pause_menu = None
        self.main_menu = MainMenu(*self.screen.get_size(),
                                  self.save_manager.has_save())
        self.audio.play_music("menu")
        # Crossfade from the live world/settings frame back to the menu.
        self._crossfade(self._draw_menu_scene, duration=0.8)

    # ------------------------------------------------------------------
    def _update(self, dt: float) -> None:
        if self.state == "playing":
            self._update_playing(dt)

    def _update_playing(self, dt: float) -> None:
        player = self.player
        cam = self.cam
        # aim + facing
        aim = InputManager.compute_aim(cam, player)
        player.set_aim(aim[0], aim[1])
        # movement
        mv = InputManager.move_vector()
        requested_run = InputManager.running() and (mv[0] != 0.0 or mv[1] != 0.0)
        keys = pygame.key.get_pressed()
        crouching = bool(keys[pygame.K_LCTRL] or keys[pygame.K_RCTRL])
        player.crouching = crouching
        sprinting = requested_run and not crouching
        can_run = self.survival.update(dt, sprinting, player) if self.survival else True
        if self.survival is not None:
            player.flashlight_on = self.survival.flashlight_on
        player.apply_movement(mv, sprinting and can_run, dt, self.wm.grid,
                              speed_scale=0.52 if crouching else 1.0)
        player.update(dt)
        player.z = self.wm.world.height_at(player.x, player.y) * config.TERRAIN_HEIGHT_SCALE
        # Walking and crouching use the looping recording; running keeps the
        # per-step footfalls.
        walking = player.moving and not player.running
        self.audio.set_walking((0.45 if crouching else 1.0) if walking else 0.0)
        if player.footstep_sound:
            if player.running or not self.audio.has_walk_loop:
                self.audio.play("footstep_run" if player.running else ("footstep_crouch" if crouching else "footstep_walk"))
            if self.wm.controller:
                self.wm.controller.emit_noise(
                    player.x, player.y,
                    11.0 if player.running else (2.4 if crouching else 5.0),
                    1.1 if player.running else 0.45)
            player.footstep_sound = False
        # weapon switching 1/2/3
        k = pygame.key.get_pressed()
        for idx, key in ((0, pygame.K_1), (1, pygame.K_2),
                         (2, pygame.K_3)):
            if k[key] and idx < len(player.weapons) and \
                    idx != player.current:
                player.select_weapon(idx)
        # reload
        w = player.weapon
        if k[pygame.K_r] and w.start_reload():
            self.audio.play_reload(w.kind)
        # firing
        auto = w.fire_mode == "auto"
        if self.input.mouse_down and (auto or self.input.mouse_pressed):
            # Only a shot that actually left the barrel can be heard; dry
            # clicks and blocked trigger pulls must not broadcast noise.
            if self.combat.fire(player, aim, self.audio, self.particles):
                noise = max(3.0, 19.0 * w.noise_multiplier)
                self.wm.controller.emit_noise(
                    player.x, player.y, noise,
                    1.6 * w.noise_multiplier)
        elif self.input.mouse_pressed and w.is_empty():
            if w.start_reload():
                self.audio.play_reload(w.kind)
        # Weather masks hearing and visibility for this simulation step.
        self.wm.controller.rain_amount = (
            self.renderer.weather.rain_amount if self.renderer else 0.0)
        # zombies
        self.wm.controller.sanity = self.survival.sanity if self.survival else 100.0
        # The aggression model reads the survivor's health for the RAGE
        # overdrive (low HP makes the pack commit harder).
        self.wm.controller.player_hp = player.hp
        self.wm.controller.update(dt)
        player.z = self.wm.world.height_at(player.x, player.y) * config.TERRAIN_HEIGHT_SCALE
        # Reward a clean escape with a short recovery window.
        nearby_threats = sum(
            1 for z in self.wm.controller.zombies
            if z.alive and not getattr(z, "spawning", False)
            and z.dist((player.x, player.y)) < 9.0)
        if (self.horror is not None and self._last_nearby_threats >= 2
                and nearby_threats == 0):
            self.horror.begin_recovery(14.0)
        self._last_nearby_threats = nearby_threats
        # bullets
        killed = self.combat.update(dt, self.wm.controller.zombies,
                                    self.particles, self.audio)
        for z in killed:
            self.wm.controller.kill(z)
            self.progression.on_kill(z, player)
            if self.survival is not None:
                self.survival.add_scrap(1)
            # Infected sometimes carry useful supplies. Keep the roll at the
            # death event so a corpse can never generate duplicate loot.
            loot_type = roll_zombie_loot(player.weapon.kind)
            if loot_type is not None:
                self.wm.spawn_cache(z.x, z.y, loot_type)
            if self.journal is not None:
                self.journal.record_kill(z)
        self.wm.controller.zombies = [z for z in self.wm.controller.zombies
                                       if z.alive]
        # pickups
        for p in self.wm.player_pickup_zone(player):
            apply_pickup(player, p, self.audio, self.survival)
        # progression + world + particles
        self.progression.update(dt, player, self.wm.controller, self.wm.world)
        if self.progression.level != self._last_level:
            self._last_level = self.progression.level
            self.audio.play("level_up")
        if self.journal is not None:
            for record in self.journal.update(dt, player, self.wm.world):
                self.progression.notify(
                    "LOCATION RECORDED  —  "
                    + str(record.get("name", "UNKNOWN")).upper(), 3.5)
                self.audio.play("discovery")
            if self.progression.wave != self._last_wave:
                self._last_wave = self.progression.wave
                self.journal.record_wave(self._last_wave)
        self.wm.update_supply_respawn(dt, player)
        if self.events is not None:
            self.events.update(dt, player, self.wm, self.progression)
        if self.horror is not None:
            horror_msg = self.horror.update(
                dt, player, self.wm.controller, self.progression,
                self.survival,
                self.wm.controller.noise_radius,
                self.renderer.weather.rain_amount if self.renderer else 0.0)
            if horror_msg is not None:
                if "branch" in horror_msg.lower():
                    self.audio.play("branch_snap")
                else:
                    self.audio.play("forest_whisper")
                if self.renderer is not None:
                    # A restrained visual sting; keep the scene sharp.
                    self.renderer.shake.add(2.5, 0.8)
        # Sustained gunfire draws a delayed horde from distant spawn lanes.
        if self.hordes is not None:
            spawned = self.hordes.update(
                dt, player, self.wm.controller, self.progression.time,
                self.wm.controller.noise_radius,
                self.wm.controller.noise_timer)
            if spawned:
                self.progression.notify(
                    "Gunfire echoes through the forest. Something is coming.", 4.0)
        # Short, non-looping physiological cues; timers prevent repetition.
        self._update_survival_audio(dt, player)
        # dynamic combat/ambient music based on nearby threat
        self._update_dynamic_music(player)
        self.wm.world.update(dt)
        self.particles.update(dt, self.wm.world)
        # weather + flashlight battery (drives flicker / rain / fog visuals).
        # Around the pond the weather escalates into a thunderstorm; once the
        # player leaves, the storm hold expires and both the visuals and the
        # ambience beds ease away.
        if self.renderer is not None:
            self.renderer.set_battery(self.survival.flashlight_battery
                                     if self.survival else 100.0)
            near_pond = self.wm.world.near_pond(
                player.x, player.y, config.STORM_POND_RADIUS)
            self.renderer.tick_weather(dt, self.wm.world, player=player,
                                       near_pond=near_pond)
            weather = self.renderer.weather
            self.audio.set_rain(weather.rain_amount)
            self.audio.set_wind(weather.wind_audio)
        # camera follow
        cam.update(self.dt, player.x, player.y)
        # damage feedback pulse
        if player.hp < self._prev_hp:
            self.hud.damage_pulse(1.0)
        self._prev_hp = player.hp
        # lose / win
        if self.progression.check_lose(player):
            self._enter_gameover()

    def _update_survival_audio(self, dt: float, player) -> None:
        """Trigger restrained heartbeat/breathing cues from survival pressure."""
        self._heartbeat_timer = max(0.0, self._heartbeat_timer - dt)
        self._breath_timer = max(0.0, self._breath_timer - dt)
        nearby = sum(
            1 for z in self.wm.controller.zombies
            if z.alive and not getattr(z, "spawning", False)
            and z.dist((player.x, player.y)) < 7.0)
        critical = player.hp <= 35.0 or nearby >= 3
        exhausted = (self.survival is not None
                     and self.survival.stamina <= 28.0)
        if critical and self._heartbeat_timer <= 0.0:
            self.audio.play("heartbeat")
            self._heartbeat_timer = 1.05 if player.hp <= 20.0 else 1.45
        if exhausted and self._breath_timer <= 0.0:
            self.audio.play("breathing")
            self._breath_timer = 1.65

    def _update_dynamic_music(self, player) -> None:
        """Crossfade between ambient and combat music based on threat."""
        if self.wm is None or self.progression is None:
            return
        close = 0
        for z in self.wm.controller.zombies:
            if not z.alive or getattr(z, "spawning", False):
                continue
            d2 = (z.x - player.x) ** 2 + (z.y - player.y) ** 2
            if d2 < 100.0:  # within ~10 tiles
                close += 1
                if d2 < 25.0 or z.state in ("attack", "pursue",
                                            "investigating", "searching",
                                            "stalking"):
                    close += 1
        in_combat = close >= 3
        target = "combat" if in_combat else "ambient"
        if self.audio.playing_music in ("menu", None):
            self.audio.play_music(target)
        elif self.audio.playing_music != target and self.state == "playing":
            self.audio.play_music(target)

    # ------------------------------------------------------------------
    def _render(self) -> None:
        has_world = self.renderer is not None and self.wm is not None
        if self.state in ("playing", "paused", "settings", "inventory",
                          "journal") and has_world:
            tension = self.horror.tension if self.horror is not None else 0.0
            if self.state != "playing":
                # The shake only advances while the simulation runs. Without
                # this, pausing mid-thunderclap would leave the world frozen
                # off-centre behind the menu.
                self.renderer.shake.reset()
            self.renderer.render_frame(self.wm.world, self.player,
                                       self.wm.controller.zombies,
                                       self.wm.active_pickups(),
                                       self.combat.bullets, self.dt,
                                       tension=tension,
                                       grenades=self.combat.grenades)
            self.hud.draw(self.screen, self.player, self.progression,
                          self.survival, self.dt,
                          horror=self.horror,
                          world=self.wm.world,
                          zombies=self.wm.controller.zombies,
                          journal=self.journal)
            if self.state == "paused" and self.pause_menu is not None:
                self.pause_menu.draw(self.screen, self.fonts)
            elif self.state == "settings" and self.settings_menu is not None:
                self.settings_menu.draw(self.screen, self.fonts)
            elif self.state == "inventory" and self.inventory_menu is not None:
                self.inventory_menu.draw(self.screen, self.player,
                                         self.survival)
            elif self.state == "journal" and self.journal_menu is not None \
                    and self.journal is not None:
                self.journal_menu.draw(self.screen, self.journal, self.player)
        elif self.state == "settings":
            # Settings can be opened directly from the main menu, before a
            # world/renderer exists. Keep the cinematic menu visible beneath
            # the settings overlay instead of leaving the display black.
            self.audio.stop_weather()
            self._draw_menu_scene()
            if self.settings_menu is not None:
                self.settings_menu.draw(self.screen, self.fonts)
        elif self.state not in ("playing", "paused"):
            self.audio.stop_weather()
        if self.state == "menu":
            self._draw_menu_bg()
            self._draw_menu_scene()
        elif self.state == "gameover" and self.game_over is not None:
            self.game_over.draw(
                self.screen, self.fonts, self.progression.wave,
                self.progression.score, self.progression.kills,
                self.progression.time, getattr(self, "_run_records", None))

    def _draw_menu_bg(self) -> None:
        # The cinematic menu scene is fully painted by MainMenu itself;
        # this hook only clears leftovers when returning from other states.
        self.screen.fill((5, 10, 11))
