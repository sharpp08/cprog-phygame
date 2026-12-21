"""Opening Cinematic for WHEN THE WOODS BLEED.

A real-time, in-engine cinematic sequence rendered directly with Pygame-ce
using the project's actual world generator, renderer, character/zombie sprites,
flashlight raycasting, dynamic lighting, weather, and audio synthesis.

Scenes:
1. THE DARKNESS (0.0s - 4.5s): Black screen, ambient wind, slow reveal of forest.
2. THE FORGOTTEN FOREST (4.5s - 11.5s): Camera tracks past the abandoned cabin & ruins.
3. SOMETHING IS WRONG (11.5s - 18.5s): Stalker silhouette glides between shadowed pines.
4. THE SHRINE (18.5s - 25.5s): Slow approach to the ancient lantern-lit stone shrine.
5. THE MONSTER (25.5s - 32.5s): Flashlight sweeps darkness, reveals monster, scream & camera impact.
6. TITLE REVEAL (32.5s - 38.5s): Deep cinematic impact BRAAM, "WHEN THE WOODS BLEED", "THE FOREST REMEMBERS."
7. MAIN MENU (38.5s - 41.5s): Title holds, dips through black, then rises into the interactive Main Menu.

Controls:
- ESC / SPACE: Skip cinematic immediately and proceed to the main menu.
"""
from __future__ import annotations

import math
import os
from typing import Callable, Dict, List, Optional

import numpy as np
import pygame

import config
from engine.asset_manager import AssetManager
from engine.audio_manager import AudioManager
from engine.camera import Camera
from engine.particles import ParticleSystem
from engine.renderer import Renderer
from entities.player import Player
from entities.zombie import Zombie
from world.environment import World
from world.map_generator import build_world


def _smoothstep(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return t * t * (3.0 - 2.0 * t)


def _ease_in_out(t: float) -> float:
    t = max(0.0, min(1.0, t))
    if t < 0.5:
        return 4.0 * t * t * t
    return 1.0 - math.pow(-2.0 * t + 2.0, 3) / 2.0


def _lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def _synthesize_impact_sound(rate: int = 44100, duration: float = 3.8) -> Optional[pygame.mixer.Sound]:
    """Synthesize a deep cinematic sub-bass impact / BRAAM in memory."""
    try:
        n = int(rate * duration)
        t = np.arange(n) / rate
        f = 46.0 * np.exp(-t * 0.3)
        phase = 2.0 * np.pi * np.cumsum(f) / rate
        sub = np.sin(phase) + 0.45 * np.sin(phase * 2.0) + 0.22 * np.sin(phase * 3.0)
        noise = np.random.uniform(-0.15, 0.15, n) * np.exp(-t * 4.0)
        sub = sub + noise
        env = np.clip(t / 0.04, 0.0, 1.0) * np.exp(-t * 0.75)
        sig = np.tanh(sub * 2.4) * env * 0.90
        stereo = np.column_stack([sig, sig]).astype(np.float32)
        stereo = np.clip(stereo, -1.0, 1.0)
        i16 = (stereo * 32767).astype(np.int16)
        return pygame.mixer.Sound(buffer=i16.tobytes())
    except Exception:
        return None


def _synthesize_drone(rate: int = 44100, duration: float = 16.0) -> Optional[pygame.mixer.Sound]:
    """Synthesize a seamless low forest drone for the whole sequence.

    The pitched layers complete a whole number of cycles over ``duration``
    and the tail is cross-faded into the head, so the loop has no seam.
    """
    try:
        n = int(rate * duration)
        t = np.arange(n, dtype=np.float64) / rate
        # 55 Hz / 82.5 Hz / 110 Hz: each is an integer number of cycles over
        # the loop length, which keeps the fundamental phase continuous.
        root = 880.0 / duration
        fifth = 1320.0 / duration
        octave = 1760.0 / duration
        body = (0.55 * np.sin(2.0 * np.pi * root * t)
                + 0.30 * np.sin(2.0 * np.pi * fifth * t + 0.8)
                + 0.15 * np.sin(2.0 * np.pi * octave * t + 1.7))
        # Slow breathing swell; two whole cycles across the loop.
        swell = 0.62 + 0.38 * np.sin(2.0 * np.pi * 2.0 * t / duration
                                      - 0.5 * np.pi)
        body *= swell

        # Airy noise bed, smoothed with a centred moving average.
        noise = np.random.uniform(-1.0, 1.0, n)
        width = 512
        kernel = np.ones(width, dtype=np.float64) / width
        air = np.convolve(noise, kernel, mode="same") * 0.55

        # Cross-fade the tail over the head so playback loops invisibly.
        fade = int(rate * 0.75)
        w = np.linspace(0.0, 1.0, fade)
        body[:fade] = body[:fade] * w + body[-fade:] * (1.0 - w)
        air[:fade] = air[:fade] * w + air[-fade:] * (1.0 - w)

        sig = np.tanh((body + air) * 1.25) * 0.55
        stereo = np.column_stack([sig, sig]).astype(np.float32)
        stereo = np.clip(stereo, -1.0, 1.0)
        i16 = (stereo * 32767).astype(np.int16)
        return pygame.mixer.Sound(buffer=i16.tobytes())
    except Exception:
        return None



class OpeningCinematic:
    """Real-time 60 FPS in-engine opening cinematic state."""

    TOTAL_DURATION = 41.5  # seconds

    def __init__(self,
                 screen: pygame.Surface,
                 assets: AssetManager,
                 audio: AudioManager,
                 fonts=None,
                 quality: int = 2,
                 menu_renderer: Optional[Callable[[], None]] = None) -> None:
        self.screen = screen
        self.assets = assets
        self.audio = audio
        self.fonts = fonts
        self.quality = quality
        self.menu_renderer = menu_renderer

        self.w, self.h = screen.get_size()
        self.time: float = 0.0
        self.finished: bool = False
        self._skipped: bool = False
        self._render_dt: float = 1.0 / 60.0
        # Remember the gameplay atmosphere so the cinematic can restore it.
        self._saved_darkness = float(getattr(config, "NIGHT_DARKNESS", 0.80))

        # World, camera & renderer initialization
        self.world: World = build_world(seed=1234)
        self.cam = Camera(self.w, self.h, zoom=1.0)
        self.particles = ParticleSystem()
        self.particles.spawn_ambient(self.world, scale=1.5)
        self.particles.spawn_fireflies(self.world)

        self.renderer = Renderer(self.screen, self.cam, self.assets, self.particles)
        self.renderer._apply_quality(self.quality)
        self.renderer.W, self.renderer.H = self.w, self.h
        self.renderer._prep_fog()
        self.renderer.show_debug = False
        self.renderer.set_battery(100.0)
        self.renderer.weather.set_audio(self.audio)

        # Base lights for restoration
        self._base_lights = list(self.world.lights)

        # Actors
        self.player = Player(59.5, 59.8)
        self.player.flashlight_on = False
        self.player.aim = (0.2, -0.98)
        self.show_player: bool = False

        # Monster actors
        self.stalker_zombie = Zombie(33.5, 50.5, "stalker")
        self.stalker_zombie.facing = -1.0
        self.stalker_zombie.anim_state = "walk"

        self.monster_zombie = Zombie(61.8, 57.6, "tank")
        self.monster_zombie.facing = -1.0
        self.monster_zombie.anim_state = "idle"

        self.active_zombies: List[Zombie] = []

        # Sound effects and channels
        self._sounds: Dict[str, Optional[pygame.mixer.Sound]] = {}
        self._active_channels: List[pygame.mixer.Channel] = []
        self._audio_triggers_fired: set[str] = set()
        self._ambient_channel: Optional[pygame.mixer.Channel] = None
        self._ambient_level: float = 0.0
        self._title_frame: Optional[pygame.Surface] = None
        self._menu_music_ramp: Optional[float] = None

        self._load_sounds()
        self._init_ambient_bed()
        self._init_title_typography()

    def _load_sounds(self) -> None:
        """Preload audio assets with graceful fallback."""
        audio_dir = os.path.join(config.PROJECT_ROOT, "assets", "audio")

        sound_files = {
            "thunder_far": "thunder_far.ogg",
            "thunder_near": "thunder_near.ogg",
            "zombie_groan": "zombie_groan_custom.ogg",
            "zombie_scream": "zombie_scream_custom.ogg",
        }

        for key, fname in sound_files.items():
            path = os.path.join(audio_dir, fname)
            if os.path.isfile(path):
                try:
                    self._sounds[key] = pygame.mixer.Sound(path)
                except Exception:
                    self._sounds[key] = None
            else:
                self._sounds[key] = None

        # Synthesize the deep cinematic BRAAM impact
        self._sounds["title_impact"] = _synthesize_impact_sound()

    def _init_ambient_bed(self) -> None:
        """Start a quiet synthesized drone on a reserved channel."""
        if not pygame.mixer.get_init():
            return
        drone = _synthesize_drone()
        if drone is None:
            return
        try:
            # Channel 0 belongs to thunder; reserve channel 1 for the bed so
            # one-shot effects can never steal the drone mid-sequence.
            pygame.mixer.set_reserved(2)
            channel = pygame.mixer.Channel(1)
            channel.set_volume(0.0)
            channel.play(drone, loops=-1)
            self._ambient_channel = channel
        except Exception:
            self._ambient_channel = None

    def _update_ambient_bed(self, dt: float, target: float) -> None:
        target = max(0.0, min(1.0, float(target)))
        self._ambient_level += (target - self._ambient_level) * min(
            1.0, dt * 1.3)
        channel = self._ambient_channel
        if channel is None:
            return
        if self._ambient_level <= 0.005:
            try:
                channel.stop()
            except Exception:
                pass
            self._ambient_channel = None
            return
        volume = self._ambient_level * 0.20 * self.audio.sfx_vol * self.audio.master
        try:
            channel.set_volume(max(0.0, min(1.0, volume)))
        except Exception:
            pass

    def _play_sound(self, key: str, volume: float = 1.0, loop: int = 0) -> None:
        """Safely play a sound effect or fallback to AudioManager."""
        if not pygame.mixer.get_init():
            return
        snd = self._sounds.get(key)
        if snd is not None:
            try:
                ch = pygame.mixer.find_channel(False)
                if ch:
                    ch.set_volume(volume * self.audio.sfx_vol * self.audio.master)
                    ch.play(snd, loops=loop)
                    self._active_channels.append(ch)
            except Exception:
                pass
        else:
            # Procedural fallbacks from audio manager
            if key in ("thunder_far", "thunder_near"):
                self.audio.play("thunder")
            elif key == "zombie_groan":
                self.audio.play("zombie_groan", volume=volume)
            elif key == "zombie_scream":
                self.audio.play("zombie_scream", volume=volume)

    def _init_title_typography(self) -> None:
        """Pre-render crisp horror title typography surfaces."""
        title_font = None
        tag_font = None

        # Try high quality project serifs first
        font_dir = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
        cinzel_path = os.path.join(font_dir, "Cinzel-Black.ttf")
        goudy_path = os.path.join(font_dir, "SortsMillGoudy-Regular.ttf")
        georgia_path = os.path.join(font_dir, "georgia.ttf")

        title_size = max(44, int(self.w * 0.056))
        tag_size = max(20, int(self.w * 0.022))

        for candidate in (cinzel_path, georgia_path):
            if os.path.isfile(candidate):
                try:
                    title_font = pygame.font.Font(candidate, title_size)
                    break
                except Exception:
                    continue

        for candidate in (goudy_path, georgia_path):
            if os.path.isfile(candidate):
                try:
                    tag_font = pygame.font.Font(candidate, tag_size)
                    break
                except Exception:
                    continue

        if title_font is None:
            title_font = pygame.font.SysFont("georgia,timesnewroman,serif", title_size, bold=True)
        if tag_font is None:
            tag_font = pygame.font.SysFont("georgia,timesnewroman,serif", tag_size, bold=False)

        # Letterspaced rendering for "WHEN THE WOODS BLEED"
        main_text = "WHEN THE WOODS BLEED"
        tracking = max(5, int(self.w * 0.008))
        glyphs = [title_font.render(c, True, (238, 232, 218)) for c in main_text]
        total_w = sum(g.get_width() for g in glyphs) + tracking * (len(glyphs) - 1)
        max_h = max(g.get_height() for g in glyphs)

        title_surf = pygame.Surface((total_w, max_h + 8), pygame.SRCALPHA)
        cur_x = 0
        for g in glyphs:
            title_surf.blit(g, (cur_x, 4))
            cur_x += g.get_width() + tracking

        # Deep crimson drop-shadow / underglow for contrast
        glow_surf = pygame.Surface((total_w + 32, max_h + 32), pygame.SRCALPHA)
        shadow_glyphs = [title_font.render(c, True, (92, 14, 12)) for c in main_text]
        cur_x = 16
        for sg in shadow_glyphs:
            glow_surf.blit(sg, (cur_x, 16))
            cur_x += sg.get_width() + tracking

        self._title_surface = title_surf
        self._title_glow = glow_surf

        # Tagline: "THE FOREST REMEMBERS."
        tag_text = "THE FOREST REMEMBERS."
        tag_tracking = max(3, int(self.w * 0.005))
        t_glyphs = [tag_font.render(c, True, (188, 182, 168)) for c in tag_text]
        t_total_w = sum(tg.get_width() for tg in t_glyphs) + tag_tracking * (len(t_glyphs) - 1)
        t_max_h = max(tg.get_height() for tg in t_glyphs)

        rule_w = max(55, int(self.w * 0.09))
        rule_gap = max(18, int(self.w * 0.018))
        tag_full_w = t_total_w + (rule_w + rule_gap) * 2

        tag_canvas = pygame.Surface((tag_full_w, t_max_h + 12), pygame.SRCALPHA)
        cy = (t_max_h + 12) // 2

        # Rules
        rule_color = (136, 130, 116, 175)
        pygame.draw.line(tag_canvas, rule_color, (0, cy), (rule_w, cy), 1)
        pygame.draw.line(tag_canvas, rule_color, (tag_full_w - rule_w, cy), (tag_full_w, cy), 1)

        # Tagline glyphs
        tx = rule_w + rule_gap
        for tg in t_glyphs:
            tag_canvas.blit(tg, (tx, 6))
            tx += tg.get_width() + tag_tracking

        self._tagline_surface = tag_canvas

        # Vignette overlay
        self._vignette = pygame.Surface((self.w, self.h), pygame.SRCALPHA)
        hw, hh = self.w // 2, self.h // 2
        for r in range(0, max(hw, hh), 24):
            alpha = int(min(220, (r / max(hw, hh)) ** 2.2 * 220))
            pygame.draw.rect(self._vignette, (4, 6, 8, alpha), (0, 0, self.w, self.h), 24)

    def handle_event(self, event: pygame.event.Event) -> bool:
        """Handle ESC or SPACE to skip the cinematic."""
        if event.type == pygame.KEYDOWN:
            if event.key in (pygame.K_ESCAPE, pygame.K_SPACE):
                self.skip()
                return True
        return False

    @property
    def skipped(self) -> bool:
        """True when the sequence was skipped or aborted early."""
        return self._skipped

    def skip(self) -> None:
        """Immediately abort cinematic and transition to menu."""
        if self._skipped or self.finished:
            return
        self._skipped = True
        self.finished = True
        self.cleanup()

    def cleanup(self) -> None:
        """Stop all cinematic sounds, loops, and reset lighting."""
        for ch in self._active_channels:
            try:
                ch.stop()
            except Exception:
                pass
        self._active_channels.clear()
        if self._ambient_channel is not None:
            try:
                self._ambient_channel.fadeout(350)
            except Exception:
                pass
            self._ambient_channel = None
        self._ambient_level = 0.0
        if pygame.mixer.get_init():
            try:
                # Hand the extra channel back to normal playback.
                pygame.mixer.set_reserved(1)
            except Exception:
                pass
        self.audio.stop_weather()
        if self._menu_music_ramp is not None:
            # Hand the menu score over at its normal level even if the fade was
            # interrupted by a skip.
            track = self.audio.music.get("menu")
            if track is not None:
                try:
                    track.set_volume(self.audio.music_vol * self.audio.master)
                except Exception:
                    pass
            self._menu_music_ramp = None
        config.NIGHT_DARKNESS = self._saved_darkness
        self.world.lights = list(self._base_lights)

    def update(self, dt: float) -> bool:
        """Advance cinematic timeline by dt. Returns True if playing, False if done."""
        if self.finished or self._skipped:
            return False

        dt = max(0.0, min(0.1, float(dt)))
        self._render_dt = dt if dt > 0.0 else 1.0 / 60.0
        self.time += dt
        t = self.time

        # Continuous audio bed: a low drone that breathes under the picture and
        # drops away on the title hit. Rain/wind follow the on-screen weather.
        if t < 4.5:
            bed = 0.22 + 0.30 * _smoothstep(t / 4.5)
            rain, wind = 0.10, 0.35
        elif t < 11.5:
            bed, rain, wind = 0.55, 0.38, 0.45
        elif t < 18.5:
            bed, rain, wind = 0.68, 0.46, 0.55
        elif t < 25.5:
            bed, rain, wind = 0.56, 0.30, 0.35
        elif t < 32.5:
            bed = 0.48 + 0.50 * _smoothstep((t - 25.5) / 7.0)
            rain, wind = 0.52, 0.60
        else:
            bed, rain, wind = 0.0, 0.0, 0.0
        self._update_ambient_bed(dt, bed)
        self.audio.set_rain(rain)
        self.audio.set_wind(wind)

        # Update ambient particles and shake
        self.particles.update(dt, self.world,
                              wind=self.renderer.weather.wind
                              * self.renderer.weather.wind_dir)
        self.renderer.shake.update(dt)

        # -------------------------------------------------------------
        # SCENE 1: THE DARKNESS (0.0s -> 4.5s)
        # -------------------------------------------------------------
        if t < 4.5:
            u = t / 4.5
            config.NIGHT_DARKNESS = 0.98
            self.show_player = False
            self.active_zombies = []
            self.cam.zoom = 0.82
            # Slow elevated pan across forest
            self.cam.fx = _lerp(49.5, 47.5, _smoothstep(u))
            self.cam.fy = _lerp(47.0, 48.5, _smoothstep(u))
            self.renderer.weather.rain_amount = 0.15
            self.renderer.weather.fog_density = 0.55
            self.renderer.weather.wind = 0.35

            if "scene1_thunder" not in self._audio_triggers_fired and t >= 1.6:
                self._audio_triggers_fired.add("scene1_thunder")
                self._play_sound("thunder_far", volume=0.85)

        # -------------------------------------------------------------
        # SCENE 2: THE FORGOTTEN FOREST (4.5s -> 11.5s)
        # -------------------------------------------------------------
        elif t < 11.5:
            u = (t - 4.5) / 7.0
            k = _ease_in_out(u)
            config.NIGHT_DARKNESS = 0.85
            self.show_player = False
            self.active_zombies = []
            # Tracking shot through woods past Ranger Cabin (18, 18)
            self.cam.fx = _lerp(21.5, 17.8, k)
            self.cam.fy = _lerp(22.0, 18.2, k)
            self.cam.zoom = _lerp(1.52, 1.78, k)
            self.renderer.weather.rain_amount = 0.38
            self.renderer.weather.fog_density = 0.42
            self.renderer.weather.wind = 0.45

            if "scene2_whisper" not in self._audio_triggers_fired and t >= 6.5:
                self._audio_triggers_fired.add("scene2_whisper")
                self.audio.play("forest_whisper")

            if "scene2_snap" not in self._audio_triggers_fired and t >= 9.2:
                self._audio_triggers_fired.add("scene2_snap")
                self.audio.play("branch_snap")

        # -------------------------------------------------------------
        # SCENE 3: SOMETHING IS WRONG (11.5s -> 18.5s)
        # -------------------------------------------------------------
        elif t < 18.5:
            u = (t - 11.5) / 7.0
            k = _ease_in_out(u)
            config.NIGHT_DARKNESS = 0.86
            self.show_player = False
            # Camera glides deeper into shadowed pine grove
            self.cam.fx = _lerp(35.5, 33.8, k)
            self.cam.fy = _lerp(52.2, 50.4, k)
            self.cam.zoom = _lerp(2.05, 2.25, k)
            self.renderer.weather.rain_amount = 0.45
            self.renderer.weather.fog_density = 0.50
            self.renderer.weather.wind = 0.55

            # Subtle moonlight pool revealing the forest floor and tree silhouettes
            self.world.lights = [(33.5, 50.5, 5.0, 0.18)]

            # Stalker zombie moves in background shadows between trees
            self.active_zombies = [self.stalker_zombie]
            self.stalker_zombie.x = _lerp(34.4, 32.2, u)
            self.stalker_zombie.y = _lerp(51.0, 48.8, u)
            self.stalker_zombie.facing = -1.0
            self.stalker_zombie.moving = True
            self.stalker_zombie.anim_state = "walk"
            self.stalker_zombie.frame_index = int(t * 5.0) % 8

            if "scene3_groan" not in self._audio_triggers_fired and t >= 13.0:
                self._audio_triggers_fired.add("scene3_groan")
                self._play_sound("zombie_groan", volume=0.8)

            if "scene3_heartbeat" not in self._audio_triggers_fired and t >= 15.2:
                self._audio_triggers_fired.add("scene3_heartbeat")
                self.audio.play("heartbeat")

        # -------------------------------------------------------------
        # SCENE 4: THE SHRINE (18.5s -> 25.5s)
        # -------------------------------------------------------------
        elif t < 25.5:
            k = _ease_in_out((t - 18.5) / 7.0)
            config.NIGHT_DARKNESS = 0.88
            self.show_player = False
            self.active_zombies = []
            self.world.lights = list(self._base_lights)
            # Approach the ancient lantern-lit shrine (48, 48)
            self.cam.fx = _lerp(51.0, 48.2, k)
            self.cam.fy = _lerp(51.2, 48.2, k)
            self.cam.zoom = _lerp(1.15, 1.60, k)
            self.renderer.weather.rain_amount = 0.28
            self.renderer.weather.fog_density = 0.58
            self.renderer.weather.wind = 0.35

            if "scene4_thunder" not in self._audio_triggers_fired and t >= 20.8:
                self._audio_triggers_fired.add("scene4_thunder")
                self._play_sound("thunder_near", volume=0.9)
                self.renderer.shake.add(2.8, 0.4)

            if "scene4_heartbeat2" not in self._audio_triggers_fired and t >= 23.5:
                self._audio_triggers_fired.add("scene4_heartbeat2")
                self.audio.play("heartbeat")

        # -------------------------------------------------------------
        # SCENE 5: THE MONSTER (25.5s -> 32.5s)
        # -------------------------------------------------------------
        elif t < 32.5:
            u = (t - 25.5) / 7.0
            config.NIGHT_DARKNESS = 0.88
            self.show_player = True
            self.cam.fx = 60.8
            self.cam.fy = 58.6
            self.cam.zoom = _lerp(2.55, 2.80, _smoothstep(u))
            self.renderer.weather.rain_amount = 0.50
            self.renderer.weather.fog_density = 0.45
            self.renderer.weather.wind = 0.60

            # Subtle rim light on the dock
            self.world.lights = [(61.8, 57.6, 2.6, 0.16)]

            self.active_zombies = [self.monster_zombie]

            # Survivor with flashlight sweeps the clearing
            self.player.x, self.player.y = 59.8, 59.6
            self.player.anim_state = "idle"
            self.player.facing = 1.0

            # Flashlight turns on and sweeps onto the monster
            if t < 26.2:
                self.player.flashlight_on = False
            else:
                self.player.flashlight_on = True
                sweep_u = min(1.0, (t - 26.2) / 2.6)
                # Sweep from deep left across the dock right onto the monster
                aim_x = _lerp(0.12, 0.707, _smoothstep(sweep_u))
                aim_y = _lerp(-0.99, -0.707, _smoothstep(sweep_u))
                self.player.aim = (aim_x, aim_y)

            # Monster reaction
            if t < 28.5:
                self.monster_zombie.anim_state = "idle"
                self.monster_zombie.facing = -1.0
            elif t < 30.8:
                # Discovered in beam: alert posture
                self.monster_zombie.anim_state = "idle"
                self.monster_zombie.facing = -1.0
                if "monster_growl" not in self._audio_triggers_fired:
                    self._audio_triggers_fired.add("monster_growl")
                    self._play_sound("zombie_groan", volume=0.95)
            else:
                # Sudden aggressive lunge toward camera/player!
                self.monster_zombie.anim_state = "attack"
                self.monster_zombie.frame_index = int((t - 30.8) * 10.0) % 8
                self.monster_zombie.x -= dt * 1.5
                self.monster_zombie.y += dt * 1.5

                if "monster_scream" not in self._audio_triggers_fired:
                    self._audio_triggers_fired.add("monster_scream")
                    # Keep the opening jump-scare impactful without blasting
                    # the player: 35% of the previous cinematic SFX level.
                    self._play_sound("zombie_scream", volume=0.35)

            # Sudden camera impact & cut
            if t >= 32.0 and "camera_impact" not in self._audio_triggers_fired:
                self._audio_triggers_fired.add("camera_impact")
                self.renderer.shake.add(10.0, 0.45)

        # -------------------------------------------------------------
        # SCENE 6: TITLE REVEAL (32.5s -> 38.5s)
        # -------------------------------------------------------------
        elif t < 38.5:
            self.show_player = False
            self.active_zombies = []
            self.player.flashlight_on = False

            if "title_impact" not in self._audio_triggers_fired and t >= 33.3:
                self._audio_triggers_fired.add("title_impact")
                self._play_sound("title_impact", volume=1.0)

        # -------------------------------------------------------------
        # SCENE 7: MAIN MENU TRANSITION (38.5s -> 41.5s)
        # -------------------------------------------------------------
        else:
            # Bring in the menu score with the picture so the reveal is not
            # silent and the hand-off to the live menu never restarts it.
            if "menu_music" not in self._audio_triggers_fired:
                self._audio_triggers_fired.add("menu_music")
                self._menu_music_ramp = 0.0
                self.audio.play_music("menu")
            if self._menu_music_ramp is not None and self._menu_music_ramp < 1.0:
                self._menu_music_ramp = min(1.0, self._menu_music_ramp + dt / 1.6)
                track = self.audio.music.get("menu")
                if track is not None:
                    try:
                        track.set_volume(self.audio.music_vol * self.audio.master
                                         * self._menu_music_ramp)
                    except Exception:
                        pass
            if t >= self.TOTAL_DURATION:
                self.finished = True
                self.cleanup()
                return False

        return True

    def _base_title_frame(self) -> pygame.Surface:
        """Full-opacity title card used as the start of the menu dissolve."""
        frame = pygame.Surface((self.w, self.h)).convert()
        frame.fill((4, 6, 7))
        frame.blit(self._vignette, (0, 0))
        cx = self.w // 2
        cy = int(self.h * 0.44)
        glow = self._title_glow
        frame.blit(glow, (cx - glow.get_width() // 2,
                          cy - glow.get_height() // 2 + 3))
        title = self._title_surface
        frame.blit(title, (cx - title.get_width() // 2,
                           cy - title.get_height() // 2))
        tag = self._tagline_surface
        frame.blit(tag, (cx - tag.get_width() // 2, int(self.h * 0.62)))
        return frame

    def render(self, screen: pygame.Surface) -> None:
        """Render the current cinematic frame directly to Pygame screen."""
        t = self.time

        # -------------------------------------------------------------
        # SCENE 1 - 5: 3D WORLD RENDERING
        # -------------------------------------------------------------
        if t < 32.5:
            player_obj = self.player if self.show_player else None
            self.renderer.render_frame(
                self.world, player_obj, self.active_zombies,
                [], [], self._render_dt
            )

            # Apply cinematic vignette overlay
            screen.blit(self._vignette, (0, 0))

            # Scene 1: Fade in from black
            if t < 3.2:
                alpha = int(max(0.0, min(255.0, (1.0 - t / 3.2) * 255.0)))
                if alpha > 0:
                    fade_s = pygame.Surface((self.w, self.h), pygame.SRCALPHA)
                    fade_s.fill((0, 0, 0, alpha))
                    screen.blit(fade_s, (0, 0))

            # Scene 5 end: Camera impact flash & sudden cut
            if 32.0 <= t < 32.5:
                flash_u = (t - 32.0) / 0.5
                f_alpha = int(max(0.0, min(180.0, (1.0 - flash_u) * 180.0)))
                flash_s = pygame.Surface((self.w, self.h), pygame.SRCALPHA)
                flash_s.fill((160, 24, 18, f_alpha))
                screen.blit(flash_s, (0, 0))

        # -------------------------------------------------------------
        # SCENE 6: TITLE REVEAL (32.5s -> 38.5s)
        # -------------------------------------------------------------
        elif t < 38.5:
            screen.fill((4, 6, 7))

            # Draw subtle atmospheric backdrop
            screen.blit(self._vignette, (0, 0))

            # Title fade in
            title_t = t - 33.3
            if title_t > 0:
                title_alpha = min(255, int(_smoothstep(min(1.0, title_t / 1.4)) * 255))

                cx = self.w // 2
                cy = int(self.h * 0.44)

                # Underglow
                glow = self._title_glow.copy()
                glow.set_alpha(int(title_alpha * 0.55))
                screen.blit(glow, (cx - glow.get_width() // 2, cy - glow.get_height() // 2 + 3))

                # Main Title
                title = self._title_surface.copy()
                title.set_alpha(title_alpha)
                screen.blit(title, (cx - title.get_width() // 2, cy - title.get_height() // 2))

                # Tagline fade in
                tag_t = t - 35.2
                if tag_t > 0:
                    tag_alpha = min(255, int(_smoothstep(min(1.0, tag_t / 1.2)) * 255))
                    tag_y = int(self.h * 0.62)
                    tag = self._tagline_surface.copy()
                    tag.set_alpha(tag_alpha)
                    screen.blit(tag, (cx - tag.get_width() // 2, tag_y))

        # -------------------------------------------------------------
        # SCENE 7: MAIN MENU TRANSITION (38.5s -> 41.5s)
        # -------------------------------------------------------------
        else:
            # Hold the title, dip through black, then rise into the live menu.
            # Sequencing it this way keeps the big title type from ever being
            # superimposed on the menu's own heading and buttons.
            if self._title_frame is None:
                self._title_frame = self._base_title_frame()
            reveal = t - 38.5
            hold, fade_out, fade_in = 0.45, 0.4, 0.9
            if reveal < hold:
                screen.blit(self._title_frame, (0, 0))
            elif reveal < hold + fade_out:
                u = (reveal - hold) / fade_out
                screen.fill((0, 0, 0))
                self._title_frame.set_alpha(int(255 * (1.0 - u)))
                screen.blit(self._title_frame, (0, 0))
                self._title_frame.set_alpha(255)
            else:
                if self.menu_renderer is not None:
                    self.menu_renderer()
                else:
                    screen.fill((5, 10, 11))
                u = min(1.0, (reveal - hold - fade_out) / fade_in)
                if u < 1.0:
                    veil = pygame.Surface((self.w, self.h))
                    veil.fill((0, 0, 0))
                    veil.set_alpha(int(255 * (1.0 - u)))
                    screen.blit(veil, (0, 0))

        # Skip prompt in bottom corner (subtle, non-intrusive)
        if t < 38.5 and t >= 1.5:
            prompt_alpha = min(160, int(min(1.0, (t - 1.5) / 1.0) * 160))
            if prompt_alpha > 0 and self.fonts is not None:
                p_font = self.fonts.get(max(12, int(self.w * 0.012)))
                p_surf = p_font.render("[ESC / SPACE] Skip", True, (160, 165, 160))
                p_surf.set_alpha(prompt_alpha)
                screen.blit(p_surf, (self.w - p_surf.get_width() - 24, self.h - p_surf.get_height() - 18))
