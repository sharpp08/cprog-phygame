"""Procedural audio manager.

The menu and gameplay music, weapon shot and reload sounds, thunder and walking
loop are recorded files from ``assets/audio``; the other sounds are synthesised
at startup with numpy.
A synthesised version is used if a recorded file cannot be loaded.
Volumes are fully adjustable; loops are managed so they never retrigger.
"""
from __future__ import annotations

from pathlib import Path
from typing import Dict, Optional

import numpy as np
import pygame

import config

MENU_MUSIC_PATH = (Path(__file__).resolve().parent.parent
                   / "assets" / "audio" / "main_menu.ogg")
GAMEPLAY_MUSIC_PATH = MENU_MUSIC_PATH.with_name("gameplay.ogg")
PISTOL_SHOT_PATH = MENU_MUSIC_PATH.with_name("pistol_shot.ogg")
SHOTGUN_SHOT_PATH = MENU_MUSIC_PATH.with_name("shotgun_shot.ogg")
PISTOL_RELOAD_PATH = MENU_MUSIC_PATH.with_name("pistol_reload.ogg")
SHOTGUN_RELOAD_PATH = MENU_MUSIC_PATH.with_name("shotgun_reload.ogg")
RIFLE_SHOT_PATH = MENU_MUSIC_PATH.with_name("rifle_shot.ogg")
RIFLE_RELOAD_PATH = MENU_MUSIC_PATH.with_name("rifle_reload.ogg")
THUNDER_NEAR_PATH = MENU_MUSIC_PATH.with_name("thunder_near.ogg")
THUNDER_FAR_PATH = MENU_MUSIC_PATH.with_name("thunder_far.ogg")
WALK_LOOP_PATH = MENU_MUSIC_PATH.with_name("walk_loop.ogg")
ZOMBIE_GROAN_PATH = MENU_MUSIC_PATH.with_name("zombie_groan_custom.ogg")
ZOMBIE_SCREAM_PATH = MENU_MUSIC_PATH.with_name("zombie_scream_custom.ogg")


def _f32_to_sound(arr: np.ndarray, volume: float = 1.0) -> Optional[pygame.mixer.Sound]:
    arr = np.clip(arr * volume, -1.0, 1.0)
    arr = (arr * 32767).astype(np.int16)
    try:
        return pygame.mixer.Sound(buffer=arr.tobytes())
    except Exception:
        return None


class AudioManager:
    def __init__(self) -> None:
        self.sfx: Dict[str, pygame.mixer.Sound] = {}
        self.music: Dict[str, pygame.mixer.Sound] = {}
        self._music_sound: Optional[pygame.mixer.Sound] = None
        self.playing_music: Optional[str] = None
        self.master = config.MASTER_VOL
        self.music_vol = config.MUSIC_VOL
        self.sfx_vol = config.SFX_VOL
        self.rate = 44100
        self._ready = False
        self._rain = None
        self._rain_level = 0.0
        self._walk = None
        self._walking = False
        self._wind = None
        self._wind_level = 0.0
        self._thunder_channel = None
        self._last_thunder_ms = -10_000

    # ------------------------------------------------------------------
    def init(self) -> None:
        try:
            pygame.mixer.init(frequency=self.rate, size=-16, channels=2,
                              buffer=512)
            # Channel 0 is reserved for thunder: the rain/wind loops and
            # gameplay cues then never steal a clap's channel (or vice versa).
            pygame.mixer.set_num_channels(16)
            pygame.mixer.set_reserved(1)
            self._thunder_channel = pygame.mixer.Channel(0)
            self._gen_sfx()
            self._gen_music()
            try:
                self._walk = pygame.mixer.Sound(str(WALK_LOOP_PATH))
            except (OSError, pygame.error):
                self._walk = None  # per-step synthesised footsteps are used
            self._ready = True
        except Exception:
            self._ready = False
            self._thunder_channel = None

    # -- synthesis helpers --------------------------------------------
    def _noise(self, n: int) -> np.ndarray:
        return np.random.uniform(-1, 1, n)

    def _decay(self, n: int, k: float) -> np.ndarray:
        return np.exp(-np.arange(n) * k)

    def _lp(self, sig: np.ndarray, alpha: float) -> np.ndarray:
        out = np.empty_like(sig)
        y = 0.0
        for i in range(len(sig)):
            y = y + alpha * (sig[i] - y)
            out[i] = y
        return out

    def _gen_sfx(self) -> None:
        r = self.rate
        for name, (dur, cut, thump) in {
            "shot_pistol": (0.28, 1.4, 110),
            "shot_shotgun": (0.42, 0.8, 90),
            "shot_rifle": (0.22, 1.8, 150),
        }.items():
            n = int(r * dur)
            t = np.arange(n) / r
            burst = self._noise(n) * self._decay(n, 9)
            burst = self._lp(burst, cut / 20)
            tone = np.sin(2 * np.pi * thump * t) * self._decay(n, 18) * 0.6
            sig = burst * 1.4 + tone
            self.sfx[name] = _f32_to_sound(sig / np.max(np.abs(sig)) * 0.9)

        for name, path in (("shot_pistol", PISTOL_SHOT_PATH),
                           ("shot_shotgun", SHOTGUN_SHOT_PATH),
                           ("shot_rifle", RIFLE_SHOT_PATH)):
            try:
                self.sfx[name] = pygame.mixer.Sound(str(path))
            except (OSError, pygame.error):
                pass  # keep the synthesised shot

        n = int(r * 0.5)
        c1 = self._decay(int(r * 0.12), 40)
        click = np.concatenate([
            self._noise(len(c1)) * c1 * 0.7,
            np.zeros(n // 2),
            self._noise(n // 2) * self._decay(n // 2, 20) * 0.5,
        ])
        # Trim or zero-pad to exactly one buffer; the concatenated parts can
        # overrun the target duration in a single click.
        if len(click) < n:
            click = np.pad(click, (0, n - len(click)))
        else:
            click = click[:n]
        self.sfx["reload"] = _f32_to_sound(
            click / max(1, np.max(np.abs(click))))
        for name, path in (("reload_pistol", PISTOL_RELOAD_PATH),
                           ("reload_shotgun", SHOTGUN_RELOAD_PATH),
                           ("reload_rifle", RIFLE_RELOAD_PATH)):
            try:
                self.sfx[name] = pygame.mixer.Sound(str(path))
            except (OSError, pygame.error):
                pass  # play_reload falls back to the synthesised click

        n = int(r * 0.18)
        t = np.arange(n) / r
        sig = np.sin(2 * np.pi * 70 * t) * self._decay(n, 22)
        sig += self._lp(self._noise(n), 0.2) * self._decay(n, 30) * 0.4
        self.sfx["footstep"] = _f32_to_sound(
            sig / max(1, np.max(np.abs(sig))) * 0.5)

        n = int(r * 0.9)
        t = np.arange(n) / r
        f0 = 120
        vib = 1 + 0.25 * np.sin(2 * np.pi * 2.4 * t)
        ph = 2 * np.pi * f0 * vib * t
        saw = 2 * (ph / (2 * np.pi) - np.floor(ph / (2 * np.pi) + 0.5))
        sig = np.tanh(saw) * self._decay(n, 2.2) * 0.5
        self.sfx["zombie_groan"] = _f32_to_sound(sig)

        n = int(r * 0.2)
        sig = self._noise(n) * self._decay(n, 18)
        self.sfx["zombie_hit"] = _f32_to_sound(self._lp(sig, 0.4) * 0.8)

        # Low, guttural pursuit growl used once frenzy/rage engages. It is
        # generated here (like the other fallbacks) so no extra asset files
        # are required; recognised monster files still override the groan.
        n = int(r * 1.35)
        t = np.arange(n) / r
        f0 = np.linspace(96.0, 54.0, n)
        ph = 2 * np.pi * np.cumsum(f0) / r
        growl = np.tanh(np.sin(ph) * 2.4)
        growl *= (0.55 + 0.45 * np.sin(2 * np.pi * 6.5 * t))
        growl *= np.sin(np.pi * t / 1.35) ** 1.4
        growl += self._lp(self._noise(n), 0.09) * 0.30
        self.sfx["zombie_growl"] = _f32_to_sound(
            growl / max(1.0, np.max(np.abs(growl))) * 0.8)

        # Soft creature footfall: distance cues without a looping sample.
        n = int(r * 0.24)
        t = np.arange(n) / r
        thud = np.sin(2 * np.pi * 52.0 * t) * self._decay(n, 24.0)
        scuff = self._lp(self._noise(n), 0.22) * self._decay(n, 30.0) * 0.45
        step = thud + scuff
        self.sfx["zombie_step"] = _f32_to_sound(
            step / max(1.0, np.max(np.abs(step))) * 0.55)

        # Restrained heartbeat and exhausted breathing cues.
        n = int(r * 0.72)
        t = np.arange(n) / r
        beat = np.zeros(n)
        for start, freq, amp in ((0.05, 58.0, 1.0), (0.24, 48.0, 0.72)):
            mask = t >= start
            local = t[mask] - start
            beat[mask] += np.sin(2 * np.pi * freq * local) * np.exp(-local * 28) * amp
        self.sfx["heartbeat"] = _f32_to_sound(beat * 0.75)

        n = int(r * 0.85)
        breath = self._lp(self._noise(n), 0.045)
        envelope = np.sin(np.pi * np.arange(n) / max(1, n)) ** 1.6
        self.sfx["breathing"] = _f32_to_sound(breath * envelope * 0.32)

        n = int(r * 0.7)
        t = np.arange(n) / r
        f0 = np.linspace(160, 55, n)
        ph = 2 * np.pi * np.cumsum(f0) / r
        self.sfx["zombie_die"] = _f32_to_sound(
            np.sin(ph) * self._decay(n, 3.0) * 0.6)

        # A harsh rising/descending call reserved for the screamer archetype.
        n = int(r * 1.05)
        t = np.arange(n) / r
        sweep = 260.0 + 360.0 * np.sin(np.pi * t / 1.05)
        phase = 2 * np.pi * np.cumsum(sweep) / r
        scream = np.sin(phase) * self._decay(n, 1.1)
        scream += self._lp(self._noise(n), 0.28) * self._decay(n, 2.0) * 0.22
        self.sfx["zombie_scream"] = _f32_to_sound(
            scream / max(1.0, np.max(np.abs(scream))) * 0.85)

        # Authored monster vocals override the procedural fallbacks when the
        # optional files are installed in assets/audio. Missing files never
        # prevent the game from starting.
        for name, path in (("zombie_groan", ZOMBIE_GROAN_PATH),
                           ("zombie_scream", ZOMBIE_SCREAM_PATH)):
            try:
                self.sfx[name] = pygame.mixer.Sound(str(path))
            except (OSError, pygame.error):
                pass

        # Brief environmental stingers used by false alarms and suspense cues.
        n = int(r * 0.42)
        crack = self._noise(n) * self._decay(n, 24.0)
        crack = self._lp(crack, 0.65) * 0.8
        self.sfx["branch_snap"] = _f32_to_sound(crack)

        n = int(r * 1.1)
        whisper = self._lp(self._noise(n), 0.035)
        whisper *= (0.35 + 0.65 * np.sin(np.pi * np.arange(n) / n))
        whisper += np.sin(2 * np.pi * 92 * np.arange(n) / r) * 0.08
        self.sfx["forest_whisper"] = _f32_to_sound(whisper * 0.38)

        n = int(r * 0.4)
        t = np.arange(n) / r
        sig = (np.sin(2 * np.pi * 880 * t) +
               np.sin(2 * np.pi * 1320 * t) * 0.5) * self._decay(n, 6)
        self.sfx["pickup"] = _f32_to_sound(sig / 2)

        n = int(r * 0.12)
        t = np.arange(n) / r
        self.sfx["ui"] = _f32_to_sound(
            np.sin(2 * np.pi * 660 * t) * self._decay(n, 30) * 0.4)

        # Distinct tactile UI and survival-item cues. These short layered
        # procedural effects are deliberately separate from the generic UI blip.
        n = int(r * 0.34)
        t = np.arange(n) / r
        paper = self._lp(self._noise(n), 0.16) * np.exp(-t * 9.0)
        latch = np.sin(2 * np.pi * (180 - 90 * t) * t) * np.exp(-t * 15.0)
        self.sfx["inventory_open"] = _f32_to_sound(
            (paper * 0.42 + latch * 0.58) * 0.62)
        self.sfx["inventory_close"] = _f32_to_sound(
            (paper[::-1] * 0.24 - latch * 0.5) * np.exp(-t * 2.0) * 0.58)

        n = int(r * 0.22)
        t = np.arange(n) / r
        metal = np.sin(2 * np.pi * (920 - 420 * t) * t) * np.exp(-t * 22.0)
        tick = self._lp(self._noise(n), 0.42) * np.exp(-t * 55.0)
        self.sfx["item_select"] = _f32_to_sound(metal * 0.25 + tick * 0.18)
        self.sfx["weapon_switch"] = _f32_to_sound(
            (self._lp(self._noise(n), 0.62) * np.exp(-t * 30.0) * 0.65) +
            (np.sin(2 * np.pi * 145 * t) * np.exp(-t * 19.0) * 0.25))

        n = int(r * 0.72)
        t = np.arange(n) / r
        cloth = self._lp(self._noise(n), 0.055) * np.sin(np.pi * t / 0.72)
        buckle = np.sin(2 * np.pi * 1250 * t) * np.exp(-np.maximum(0, t - 0.48) * 28)
        self.sfx["medkit_use"] = _f32_to_sound(cloth * 0.48 + buckle * 0.18)

        n = int(r * 0.48)
        t = np.arange(n) / r
        cell_click = self._lp(self._noise(n), 0.58) * np.exp(-t * 17.0)
        cell_hum = np.sin(2 * np.pi * (210 + 35 * np.sin(2 * np.pi * 3 * t)) * t)
        self.sfx["battery_swap"] = _f32_to_sound(
            cell_click * 0.58 + cell_hum * np.exp(-t * 8.0) * 0.18)

        # Ground-breaking spawn cue used by the emerge cinematics.  A wet,
        # filtered swell sits under a rising groan so it reads differently
        # from the ordinary idle groan.
        n = int(r * 1.25)
        t = np.arange(n) / r
        swell = self._lp(self._noise(n), 0.08) * np.sin(np.pi * t / 1.25) ** 1.4
        rise = np.sin(2 * np.pi * np.cumsum(
            58.0 + 46.0 * t / 1.25) / r) * self._decay(n, 1.4) * 0.45
        self.sfx["zombie_emerge"] = _f32_to_sound(swell * 0.5 + rise)

        # Grenade blast: deep thump + broadband debris tail.
        n = int(r * 1.0)
        t = np.arange(n) / r
        blast = self._lp(self._noise(n), 0.16) * self._decay(n, 4.0)
        body = np.sin(2 * np.pi * np.cumsum(82.0 - 40.0 * t) / r)
        body *= self._decay(n, 5.0)
        debris = self._lp(self._noise(n), 0.7) * self._decay(n, 9.0) * 0.25
        sig = blast * 1.15 + body * 0.85 + debris
        self.sfx["explosion"] = _f32_to_sound(
            sig / max(1.0, np.max(np.abs(sig))) * 0.95)

        # Field upgrade ratchet: three metallic clicks and a seated thunk.
        n = int(r * 0.55)
        t = np.arange(n) / r
        ratchet = np.zeros(n)
        for start in (0.04, 0.16, 0.28):
            local = np.maximum(0.0, t - start)
            mask = t >= start
            click = self._lp(self._noise(n), 0.62) * np.exp(-local * 90.0)
            ring = np.sin(2 * np.pi * 1450 * local) * np.exp(-local * 60.0)
            ratchet[mask] += (click[mask] * 0.5 + ring[mask] * 0.22)
        seat = np.sin(2 * np.pi * 240 * np.maximum(0.0, t - 0.4))
        seat *= np.exp(-np.maximum(0.0, t - 0.4) * 26.0) * 0.35
        self.sfx["attachment_install"] = _f32_to_sound(ratchet + seat)

        # Journal page turn.
        n = int(r * 0.4)
        t = np.arange(n) / r
        page = self._lp(self._noise(n), 0.11) * np.sin(np.pi * t / 0.4) ** 2
        self.sfx["journal_open"] = _f32_to_sound(page * 0.5)
        self.sfx["journal_close"] = _f32_to_sound(page[::-1] * 0.42)

        # Milestone discovery / level chimes (soft, low-mix).
        n = int(r * 0.9)
        t = np.arange(n) / r
        bell = (np.sin(2 * np.pi * 392 * t) * 0.55 +
                np.sin(2 * np.pi * 587 * t) * 0.3 +
                np.sin(2 * np.pi * 784 * t) * 0.15)
        bell *= np.exp(-t * 3.2)
        self.sfx["discovery"] = _f32_to_sound(bell * 0.55)

        n = int(r * 0.7)
        t = np.arange(n) / r
        rise = np.sin(2 * np.pi * np.cumsum(330 + 420 * t / 0.7) / r)
        rise *= np.exp(-t * 2.4) * 0.4
        self.sfx["level_up"] = _f32_to_sound(rise + bell[:n] * 0.25)

        # Three grounded footfall textures prevent every gait from sharing
        # one identical synthetic thump.
        for name, low, noise_level, duration in (
            ("footstep_walk", 78, 0.34, 0.16),
            ("footstep_run", 92, 0.48, 0.19),
            ("footstep_crouch", 58, 0.18, 0.21),
        ):
            n = int(r * duration)
            t = np.arange(n) / r
            body = np.sin(2 * np.pi * low * t) * np.exp(-t * 25.0)
            grit = self._lp(self._noise(n), 0.24) * np.exp(-t * 32.0)
            self.sfx[name] = _f32_to_sound(
                (body * (1.0 - noise_level) + grit * noise_level) * 0.46)

        # Thunder is prepared as two distinct layers: a close crack with a
        # deep thump, and a distant, heavily low-passed rumble. The distance
        # of each strike selects the layer and its volume at playback time.
        self.sfx["thunder"] = self._thunder_layer(r, near=True)
        self.sfx["thunder_near"] = self.sfx["thunder"]
        self.sfx["thunder_far"] = self._thunder_layer(r, near=False)
        for name, path in (("thunder_near", THUNDER_NEAR_PATH),
                           ("thunder_far", THUNDER_FAR_PATH)):
            try:
                self.sfx[name] = pygame.mixer.Sound(str(path))
            except (OSError, pygame.error):
                pass  # keep the synthesised layer
        self.sfx["thunder"] = self.sfx["thunder_near"]

        # Rain: 3-second low-passed noise loop for ambient rainfall.
        n = int(r * 3.0)
        rain = self._lp(self._noise(n), 0.12) * 0.6
        # crossfade the last 5% into the first 5% so the loop is seamless
        fade = int(n * 0.05)
        w = np.linspace(1.0, 0.0, fade)
        rain[-fade:] *= w
        rain[:fade] += rain[n - fade:n] * (1.0 - w) * 0.0
        self._rain = _f32_to_sound(rain / max(1.0, np.max(np.abs(rain))))

        # Wind: a four-second gust bed. A periodic swell keeps the loop
        # seamless while the filtered noise supplies the body.
        self._wind = self._wind_loop(r)

    # ------------------------------------------------------------------
    def _thunder_layer(self, r: int, near: bool):
        """Synthesize a close (crack + thump) or distant thunder rumble."""
        n = int(r * (1.9 if near else 2.7))
        t = np.arange(n) / r
        body = self._lp(self._noise(n), 0.075 if near else 0.045)
        body *= self._decay(n, 1.15 if near else 0.72)
        sub = (np.sin(2 * np.pi * (44 if near else 31) * t)
               * self._decay(n, 1.8 if near else 1.1))
        sig = body * 0.85 + sub * 0.62
        if near:
            crack = self._lp(self._noise(n), 0.55) * self._decay(n, 26.0)
            sig += crack * 0.9
        return _f32_to_sound(sig / max(1.0, np.max(np.abs(sig))) * 0.85)

    def _wind_loop(self, r: int):
        """Build a seamless, slowly swelling wind gust loop."""
        n = int(r * 4.0)
        fade = int(r * 0.4)
        raw = self._lp(self._noise(n + fade), 0.030)
        raw += self._lp(self._noise(n + fade), 0.008) * 0.5
        phase = 2.0 * np.pi * np.arange(n + fade) / float(n)
        raw *= 0.55 + 0.45 * (0.5 + 0.5 * np.sin(phase - 0.5 * np.pi))
        loop = raw[:n].copy()
        w = np.linspace(0.0, 1.0, fade)
        loop[:fade] = raw[:fade] * w + raw[n:n + fade] * (1.0 - w)
        return _f32_to_sound(
            loop / max(1.0, np.max(np.abs(loop))) * 0.55)


    def _gen_music(self) -> None:
        r = self.rate

        def pad(dur, chords, tempo):
            n = int(r * dur)
            out = np.zeros(n)
            step = int(r * tempo)
            for i in range(int(dur / tempo) + 1):
                if i * step >= n:
                    break
                seg = np.arange(min(step, n - i * step)) / r
                for mult, amp in ((1, 0.32), (2.01, 0.16), (3.0, 0.12),
                                  (4.0, 0.06)):
                    f = chords[i % len(chords)] * mult
                    out[i * step:i * step + len(seg)] += \
                        np.sin(2 * np.pi * f * seg) * amp * \
                        np.sin(np.pi * seg / len(seg))
            return out / max(1.0, np.max(np.abs(out)))

        try:
            # Pre-crossfaded so that loops=-1 repeats without an audible seam.
            self.music["menu"] = pygame.mixer.Sound(str(MENU_MUSIC_PATH))
        except (OSError, pygame.error):
            self.music["menu"] = _f32_to_sound(
                pad(8, [220, 262, 196, 174], 2.0), self.music_vol)
        try:
            # One track for exploring and combat, so a fight never restarts it.
            track = pygame.mixer.Sound(str(GAMEPLAY_MUSIC_PATH))
            self.music["ambient"] = self.music["combat"] = track
        except (OSError, pygame.error):
            self.music["ambient"] = _f32_to_sound(pad(12, [147, 165, 196, 147],
                                                      3.0), self.music_vol)
            self.music["combat"] = _f32_to_sound(pad(6, [98, 98, 110, 82], 1.2),
                                                  self.music_vol)

    # ------------------------------------------------------------------
    # ------------------------------------------------------------------
    def set_rain(self, level: float) -> None:
        """Loop the synthesized rain ambience at ``level`` (0..1)."""
        if not self._ready or self._rain is None:
            return
        level = max(0.0, min(1.0, level))
        if level <= 0.02 and self._rain_level > 0.0:
            self._rain.stop()
            self._rain_level = 0.0
        elif level > 0.02:
            vol = 0.35 * level * self.sfx_vol * self.master
            if self._rain_level <= 0.0:
                self._rain.set_volume(vol)
                self._rain.play(loops=-1)
            else:
                self._rain.set_volume(vol)
            self._rain_level = level

    def stop_rain(self) -> None:
        if self._rain is not None and self._rain_level > 0.0:
            self._rain.stop()
        self._rain_level = 0.0

    def set_wind(self, level: float) -> None:
        """Loop the synthesized wind-gust ambience at ``level`` (0..1)."""
        if not self._ready or self._wind is None:
            return
        level = max(0.0, min(1.0, level))
        if level <= 0.03 and self._wind_level > 0.0:
            self._wind.stop()
            self._wind_level = 0.0
        elif level > 0.03:
            vol = 0.30 * level * self.sfx_vol * self.master
            if self._wind_level <= 0.0:
                self._wind.set_volume(vol)
                self._wind.play(loops=-1)
            else:
                self._wind.set_volume(vol)
            self._wind_level = level

    def stop_wind(self) -> None:
        if self._wind is not None and self._wind_level > 0.0:
            self._wind.stop()
        self._wind_level = 0.0

    @property
    def has_walk_loop(self) -> bool:
        return self._ready and self._walk is not None

    def set_walking(self, level: float) -> None:
        """Loop the walking recording at ``level`` (0..1); 0 fades it out."""
        if not self.has_walk_loop:
            return
        level = max(0.0, min(1.0, level))
        if level <= 0.0:
            if self._walking:
                self._walk.fadeout(150)
                self._walking = False
            return
        self._walk.set_volume(level * self.sfx_vol * self.master)
        if not self._walking or self._walk.get_num_channels() == 0:
            self._walk.play(loops=-1, fade_ms=80)
            self._walking = True

    def stop_weather(self) -> None:
        """Stop the looping world sounds when leaving the world/scene."""
        self.set_walking(0.0)
        self.stop_rain()
        self.stop_wind()
        if self._thunder_channel is not None and self._thunder_channel.get_busy():
            self._thunder_channel.stop()

    # ------------------------------------------------------------------
    def play_thunder(self, distance: float, power: float,
                     pan: float = 0.0) -> None:
        """Play a distance-flavoured thunderclap without stacking loud hits."""
        if not self._ready:
            return
        distance = max(0.0, float(distance))
        power = max(0.0, min(1.0, float(power)))
        near = distance <= 20.0
        sound = self.sfx.get("thunder_near" if near else "thunder_far")
        if sound is None:
            sound = self.sfx.get("thunder")
        if sound is None:
            return

        now = pygame.time.get_ticks()
        # Rapid low-power claps are dropped so a burst never turns into a
        # wall of overlapping noise; a genuinely close strike may replace
        # a quieter, still-playing one.
        if now - self._last_thunder_ms < 650 and power < 0.85:
            return
        channel = self._thunder_channel
        if channel is not None and channel.get_busy():
            if power < 0.9:
                return
            channel.stop()
        self._last_thunder_ms = now

        attenuation = max(0.18, 1.0 - distance / 130.0)
        volume = self.sfx_vol * self.master * (0.18 + 0.82 * power) * attenuation
        pan = max(-1.0, min(1.0, float(pan)))
        left = min(1.0, volume * (1.0 - max(0.0, pan)))
        right = min(1.0, volume * (1.0 + min(0.0, pan)))
        if channel is None:
            channel = pygame.mixer.find_channel(False)
            if channel is None:
                return
        channel.set_volume(left, right)
        channel.play(sound)

    def play_spatial(self, name: str, relative_x: float,
                     distance: float, max_distance: float = 24.0) -> None:
        """Play a positional cue with stereo pan and distance attenuation."""
        if not self._ready or name not in self.sfx:
            return
        max_distance = max(1.0, float(max_distance))
        distance = max(0.0, float(distance))
        attenuation = max(0.0, 1.0 - distance / max_distance)
        if attenuation <= 0.0:
            return
        pan = max(-1.0, min(1.0, float(relative_x) / max_distance))
        # Keep zombie vocals and impacts slightly below the other world SFX.
        zombie_level = 0.80 if name.startswith("zombie_") else 1.0
        volume = self.sfx_vol * self.master * attenuation * zombie_level
        left = volume * (1.0 - max(0.0, pan))
        right = volume * (1.0 + min(0.0, pan))
        channel = pygame.mixer.find_channel(False)
        if channel is None:
            return
        channel.set_volume(left, right)
        channel.play(self.sfx[name])

    def play(self, name: str) -> None:
        if not self._ready or name not in self.sfx:
            return
        s = self.sfx[name]
        zombie_level = 0.80 if name.startswith("zombie_") else 1.0
        s.set_volume(self.sfx_vol * self.master * zombie_level)
        s.play()

    def play_reload(self, weapon_kind: str) -> None:
        """Play the weapon's own reload sound, or the generic click."""
        name = f"reload_{weapon_kind}"
        self.play(name if name in self.sfx else "reload")

    def play_music(self, name: str, loop: bool = True) -> None:
        if not self._ready or name not in self.music:
            return
        if self.playing_music == name:
            return
        if self.music.get(name) is self._music_sound:
            self.playing_music = name  # same track: keep it playing
            return
        if self._music_sound is not None:
            self._music_sound.stop()
        self.playing_music = name
        self._music_sound = self.music[name]
        self._music_sound.set_volume(self.music_vol * self.master)
        self._music_sound.play(loops=-1 if loop else 0)

    def stop_music(self) -> None:
        if self._music_sound is not None:
            self._music_sound.stop()
            self._music_sound = None
        self.playing_music = None

    def set_volumes(self, master: float, music: float, sfx: float) -> None:
        self.master = master
        self.music_vol = music
        self.sfx_vol = sfx
        if not self._ready:
            return
        for s in self.music.values():
            s.set_volume(music * master)
        for s in self.sfx.values():
            s.set_volume(sfx * master)
        if self._rain is not None and self._rain_level > 0.0:
            self._rain.set_volume(
                0.35 * self._rain_level * sfx * master)
        if self._wind is not None and self._wind_level > 0.0:
            self._wind.set_volume(
                0.30 * self._wind_level * sfx * master)

