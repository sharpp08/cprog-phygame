"""Cinematic audio mixer and sound designer for WHEN THE WOODS BLEED trailer.

Loads authentic game audio assets if present on disk, OR procedurally synthesizes
them using the engine's exact procedural audio algorithms from engine/audio_manager.py.
Blends them with synthesized cinematic sound design (sub-bass braams, heartbeats,
tension risers, atmospheric drones, impacts) precisely synchronized to the 77.4s trailer timeline.
"""
from __future__ import annotations

import math
import os
import subprocess
import wave
from typing import Dict, List, Optional, Tuple

import numpy as np

SAMPLE_RATE = 44100
TOTAL_DUR = 77.40
TOTAL_SAMPLES = int(math.ceil(TOTAL_DUR * SAMPLE_RATE))
AUDIO_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "assets", "audio")


# ----------------------------------------------------------------------
# Low-level DSP helpers matching engine/audio_manager.py
# ----------------------------------------------------------------------
def _lp(sig: np.ndarray, alpha: float) -> np.ndarray:
    """One-pole lowpass filter matching engine/audio_manager.py."""
    out = np.empty_like(sig)
    y = 0.0
    for i in range(len(sig)):
        y = y + alpha * (sig[i] - y)
        out[i] = y
    return out


def _stereo(mono: np.ndarray) -> np.ndarray:
    """Duplicate mono to 2-channel float32."""
    mono = mono.astype(np.float32)
    return np.column_stack([mono, mono])


def _load_or_synth(name: str) -> np.ndarray:
    """Load an audio asset via ffmpeg if it exists, or procedurally synthesize it."""
    path = os.path.join(AUDIO_DIR, name)
    if os.path.exists(path):
        try:
            cmd = [
                "ffmpeg", "-v", "error", "-i", path,
                "-f", "f32le", "-ac", "2", "-ar", str(SAMPLE_RATE), "-"
            ]
            p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            raw, _ = p.communicate()
            if raw:
                return np.frombuffer(raw, dtype=np.float32).reshape(-1, 2).copy()
        except Exception:
            pass

    # Procedural fallback matching engine/audio_manager.py
    r = SAMPLE_RATE
    rng = np.random.default_rng(hash(name) % 10000)

    if "pistol_shot" in name or "shot_pistol" in name:
        n = int(r * 0.35)
        t = np.arange(n, dtype=np.float32) / r
        noise = rng.uniform(-1, 1, n).astype(np.float32)
        burst = _lp(noise, 0.07) * np.exp(-t * 12.0)
        tone = np.sin(2.0 * np.pi * 110.0 * t) * np.exp(-t * 20.0) * 0.6
        sig = burst * 1.4 + tone
        return _stereo(sig / max(1e-4, np.max(np.abs(sig))) * 0.90)

    elif "shotgun_shot" in name or "shot_shotgun" in name:
        n = int(r * 0.50)
        t = np.arange(n, dtype=np.float32) / r
        noise = rng.uniform(-1, 1, n).astype(np.float32)
        burst = _lp(noise, 0.045) * np.exp(-t * 8.0)
        sub = np.sin(2.0 * np.pi * 80.0 * t) * np.exp(-t * 14.0) * 0.8
        sig = burst * 1.5 + sub
        return _stereo(sig / max(1e-4, np.max(np.abs(sig))) * 0.95)

    elif "reload" in name:
        n = int(r * 0.60)
        t = np.arange(n, dtype=np.float32) / r
        noise = rng.uniform(-1, 1, n).astype(np.float32)
        c1 = np.exp(-t[:int(r * 0.12)] * 40.0)
        click1 = noise[:len(c1)] * c1 * 0.75
        c2 = np.exp(-t[:int(r * 0.20)] * 30.0)
        click2 = noise[:len(c2)] * c2 * 0.85
        sig = np.zeros(n, dtype=np.float32)
        sig[:len(click1)] += click1
        idx2 = int(r * 0.25)
        sig[idx2:idx2 + len(click2)] += click2
        return _stereo(sig / max(1e-4, np.max(np.abs(sig))) * 0.85)

    elif "thunder_near" in name:
        n = int(r * 4.2)
        t = np.arange(n, dtype=np.float32) / r
        noise = rng.uniform(-1, 1, n).astype(np.float32)
        crack = _lp(noise[:int(r * 0.15)], 0.55) * np.exp(-t[:int(r * 0.15)] * 25.0) * 1.5
        rumble = _lp(noise, 0.065) * np.exp(-t * 0.75) * 1.1
        sub = np.sin(2.0 * np.pi * 42.0 * t) * np.exp(-t * 1.6) * 0.9
        sig = rumble + sub
        sig[:len(crack)] += crack
        return _stereo(sig / max(1e-4, np.max(np.abs(sig))) * 0.95)

    elif "thunder_far" in name or "thunder" in name:
        n = int(r * 4.5)
        t = np.arange(n, dtype=np.float32) / r
        noise = rng.uniform(-1, 1, n).astype(np.float32)
        rumble = _lp(noise, 0.035) * np.exp(-t * 0.6) * 0.9
        sub = np.sin(2.0 * np.pi * 36.0 * t) * np.exp(-t * 1.2) * 0.6
        sig = rumble + sub
        return _stereo(sig / max(1e-4, np.max(np.abs(sig))) * 0.80)

    elif "walk" in name or "footstep" in name:
        # Loop of wet mud / leaf footsteps (run cadence: 2.8 steps/sec)
        n = int(r * 4.0)
        t = np.arange(n, dtype=np.float32) / r
        sig = np.zeros(n, dtype=np.float32)
        step_len = int(r * 0.16)
        st = np.arange(step_len, dtype=np.float32) / r
        step_env = np.sin(np.pi * st / 0.16) ** 2
        step_noise = _lp(rng.uniform(-1, 1, step_len).astype(np.float32), 0.22) * step_env
        step_thump = np.sin(2 * np.pi * 85.0 * st) * np.exp(-st * 24.0) * 0.7
        one_step = step_noise * 0.6 + step_thump

        interval = int(r * 0.35)
        for pos in range(0, n - len(one_step), interval):
            sig[pos:pos + len(one_step)] += one_step * (0.85 + 0.15 * rng.uniform(-1, 1))
        return _stereo(sig / max(1e-4, np.max(np.abs(sig))) * 0.75)

    elif "main_menu" in name or "menu" in name:
        # 56s dark ambient chord sequence matching engine/audio_manager.py menu pad
        dur = 56.0
        n = int(r * dur)
        out_l = np.zeros(n, dtype=np.float32)
        out_r = np.zeros(n, dtype=np.float32)
        tempo = 3.2
        chords = [220.0, 262.0, 196.0, 174.0, 164.8, 220.0]  # A minor dark motif
        step = int(r * tempo)
        for i in range(int(dur / tempo) + 1):
            if i * step >= n:
                break
            seg_len = min(step, n - i * step)
            seg = np.arange(seg_len, dtype=np.float32) / r
            f = chords[i % len(chords)]
            win = np.sin(np.pi * seg / (seg_len / r)) ** 1.5
            for mult, amp in ((1.0, 0.35), (2.003, 0.18), (3.0, 0.12), (4.004, 0.05)):
                out_l[i * step:i * step + seg_len] += np.sin(2 * np.pi * (f * mult) * seg) * amp * win
                out_r[i * step:i * step + seg_len] += np.sin(2 * np.pi * (f * mult * 1.002) * seg) * amp * win
        sig_l = out_l / max(1e-4, np.max(np.abs(out_l))) * 0.75
        sig_r = out_r / max(1e-4, np.max(np.abs(out_r))) * 0.75
        return np.column_stack([sig_l, sig_r])

    elif "gameplay" in name or "combat" in name:
        # Driving combat sequence matching engine/audio_manager.py combat pad
        dur = 54.0
        n = int(r * dur)
        out_l = np.zeros(n, dtype=np.float32)
        out_r = np.zeros(n, dtype=np.float32)
        tempo = 1.2
        chords = [98.0, 98.0, 110.0, 82.4, 98.0, 82.4]  # heavy low tension
        step = int(r * tempo)
        for i in range(int(dur / tempo) + 1):
            if i * step >= n:
                break
            seg_len = min(step, n - i * step)
            seg = np.arange(seg_len, dtype=np.float32) / r
            f = chords[i % len(chords)]
            win = np.sin(np.pi * seg / (seg_len / r))
            # Heavy saw harmonics
            pulse = np.sin(2 * np.pi * f * seg) * 0.5 + np.sin(4 * np.pi * f * seg) * 0.3
            # Low drum kick at start of step
            kick = np.sin(2 * np.pi * 55.0 * seg) * np.exp(-seg * 12.0) * 0.8
            out_l[i * step:i * step + seg_len] += (pulse * win * 0.6 + kick)
            out_r[i * step:i * step + seg_len] += (pulse * win * 0.6 + kick)
        sig_l = np.tanh(out_l * 1.5) * 0.85
        sig_r = np.tanh(out_r * 1.5) * 0.85
        return np.column_stack([sig_l, sig_r])

    return np.zeros((r, 2), dtype=np.float32)


# ----------------------------------------------------------------------
# Procedural cinematic sound design generators
# ----------------------------------------------------------------------
def synth_sub_boom(dur: float = 3.5, f0: float = 65.0, f1: float = 28.0,
                   decay: float = 1.1) -> np.ndarray:
    """A deep cinematic trailer impact with sub-bass drop and harmonic saturation."""
    n = int(dur * SAMPLE_RATE)
    t = np.linspace(0, dur, n, endpoint=False, dtype=np.float32)
    freq = (f0 - f1) * np.exp(-t * 2.2) + f1
    phase = 2.0 * np.pi * np.cumsum(freq) / SAMPLE_RATE
    env = np.exp(-t * decay)
    sig = (np.sin(phase) * 0.70 +
           np.sin(phase * 0.5) * 0.25 +
           np.sin(phase * 2.0) * 0.15) * env
    sig = np.tanh(sig * 2.2) * 0.85
    return np.column_stack([sig, sig]).astype(np.float32)


def synth_braam(dur: float = 4.0, base_freq: float = 46.25) -> np.ndarray:
    """Massive trailer brass / BRAAM impact (f#1) with metallic edge and stereo detune."""
    n = int(dur * SAMPLE_RATE)
    t = np.linspace(0, dur, n, endpoint=False, dtype=np.float32)
    env = np.clip(t / 0.04, 0.0, 1.0) * np.exp(-t * 0.75)

    f_l = base_freq * (1.0 - 0.004)
    f_r = base_freq * (1.0 + 0.004)
    f_sub = base_freq * 0.5

    wave_l = np.zeros(n, dtype=np.float32)
    wave_r = np.zeros(n, dtype=np.float32)

    for h in range(1, 12):
        amp = (1.0 / (h ** 0.85)) * (0.8 + 0.2 * math.sin(h * 1.5))
        cutoff = np.exp(-t * (1.2 + h * 0.25))
        wave_l += amp * cutoff * np.sin(2.0 * np.pi * (f_l * h) * t)
        wave_r += amp * cutoff * np.sin(2.0 * np.pi * (f_r * h) * t)

    sub = np.sin(2.0 * np.pi * f_sub * t) * np.exp(-t * 0.6) * 0.8
    wave_l += sub
    wave_r += sub

    sig_l = np.tanh(wave_l * 1.6) * env * 0.90
    sig_r = np.tanh(wave_r * 1.6) * env * 0.90
    return np.column_stack([sig_l, sig_r]).astype(np.float32)


def synth_heartbeat(rate_bpm: float = 54.0, count: int = 6,
                    intensity: float = 0.7) -> np.ndarray:
    """Muffled, organic lub-dub heartbeat pulses."""
    period = 60.0 / rate_bpm
    dur = period * count + 0.5
    n = int(dur * SAMPLE_RATE)
    sig = np.zeros(n, dtype=np.float32)

    def pulse(start_t: float, amp: float, f: float):
        p_dur = 0.22
        pn = int(p_dur * SAMPLE_RATE)
        idx0 = int(start_t * SAMPLE_RATE)
        if idx0 >= n:
            return
        idx1 = min(n, idx0 + pn)
        pt = np.linspace(0, (idx1 - idx0) / SAMPLE_RATE, idx1 - idx0, endpoint=False)
        p_env = np.sin(np.pi * pt / p_dur) ** 2
        p_wave = np.sin(2.0 * np.pi * f * pt) * p_env * amp
        sig[idx0:idx1] += p_wave

    for c in range(count):
        t0 = c * period
        pulse(t0, intensity, 52.0)
        pulse(t0 + 0.16, intensity * 0.65, 46.0)

    sig = np.tanh(sig * 1.8) * 0.8
    return np.column_stack([sig, sig]).astype(np.float32)


def synth_tension_riser(dur: float = 7.0, f_start: float = 90.0,
                        f_end: float = 1200.0) -> np.ndarray:
    """Exponentially accelerating dissonant pitch riser with fluttering horror texture."""
    n = int(dur * SAMPLE_RATE)
    t = np.linspace(0, dur, n, endpoint=False, dtype=np.float32)
    u = t / dur

    freq = f_start * (f_end / f_start) ** (u ** 1.8)
    phase = 2.0 * np.pi * np.cumsum(freq) / SAMPLE_RATE

    freq2 = freq * 1.414
    phase2 = 2.0 * np.pi * np.cumsum(freq2) / SAMPLE_RATE

    tremolo_rate = 3.0 + 22.0 * (u ** 2)
    trem = 0.65 + 0.35 * np.sin(2.0 * np.pi * tremolo_rate * t)

    env = (u ** 1.5) * trem
    sig_l = (np.sin(phase) * 0.6 + np.sin(phase2) * 0.4) * env
    sig_r = (np.sin(phase + 0.5) * 0.6 + np.sin(phase2 - 0.5) * 0.4) * env

    rng = np.random.default_rng(42)
    noise = rng.normal(0.0, 0.08, n).astype(np.float32) * (u ** 2.2)
    sig_l += noise
    sig_r += noise

    return np.column_stack([np.clip(sig_l, -1, 1), np.clip(sig_r, -1, 1)]).astype(np.float32)


def synth_metallic_click() -> np.ndarray:
    """Short mechanical dry click / flashlight toggle."""
    n = int(0.08 * SAMPLE_RATE)
    t = np.linspace(0, 0.08, n, endpoint=False, dtype=np.float32)
    env = np.exp(-t * 85.0)
    sig = (np.sin(2 * np.pi * 3200 * t) * 0.6 +
           np.sin(2 * np.pi * 1800 * t) * 0.4) * env
    return np.column_stack([sig, sig]).astype(np.float32)


def synth_zombie_snarl(dur: float = 1.4) -> np.ndarray:
    """Deep guttural zombie growl with amplitude flutter."""
    n = int(dur * SAMPLE_RATE)
    t = np.linspace(0, dur, n, endpoint=False, dtype=np.float32)
    env = np.sin(np.pi * np.clip(t / dur, 0, 1)) ** 1.3

    f0 = 85.0 + 20.0 * np.sin(2 * np.pi * 3.5 * t)
    phase = 2.0 * np.pi * np.cumsum(f0) / SAMPLE_RATE

    rng = np.random.default_rng(101)
    noise = rng.normal(0.0, 0.25, n).astype(np.float32)
    growl = (np.sin(phase) * 0.6 + np.sin(phase * 1.5) * 0.4 + noise) * env
    growl = np.tanh(growl * 2.2) * 0.75
    return np.column_stack([growl, growl]).astype(np.float32)


# ----------------------------------------------------------------------
# Mixer engine
# ----------------------------------------------------------------------
class TrackMixer:
    """Multi-channel stereo audio mixer with sample-accurate placement."""

    def __init__(self, total_samples: int = TOTAL_SAMPLES) -> None:
        self.total = total_samples
        self.master = np.zeros((total_samples, 2), dtype=np.float32)

    def add(self, clip: np.ndarray, start_sec: float, vol: float = 1.0,
            pan: float = 0.0, fade_in: float = 0.0, fade_out: float = 0.0) -> None:
        """Add an audio clip at ``start_sec`` with volume, panning, and fades."""
        if clip is None or len(clip) == 0:
            return
        idx0 = int(start_sec * SAMPLE_RATE)
        if idx0 >= self.total:
            return
        clip_len = len(clip)
        idx1 = min(self.total, idx0 + clip_len)
        chunk = clip[:idx1 - idx0].copy()

        actual_len = len(chunk)
        if fade_in > 0:
            fin_n = min(actual_len, int(fade_in * SAMPLE_RATE))
            fin_curve = np.linspace(0.0, 1.0, fin_n, dtype=np.float32)[:, None]
            chunk[:fin_n] *= fin_curve
        if fade_out > 0:
            fout_n = min(actual_len, int(fade_out * SAMPLE_RATE))
            fout_curve = np.linspace(1.0, 0.0, fout_n, dtype=np.float32)[:, None]
            chunk[-fout_n:] *= fout_curve

        pan = max(-1.0, min(1.0, pan))
        gain_l = math.cos((pan + 1.0) * math.pi / 4.0) * vol
        gain_r = math.sin((pan + 1.0) * math.pi / 4.0) * vol

        chunk[:, 0] *= gain_l
        chunk[:, 1] *= gain_r

        self.master[idx0:idx1] += chunk

    def loop(self, clip: np.ndarray, start_sec: float, dur: float,
             vol: float = 1.0, fade_in: float = 0.5, fade_out: float = 0.5) -> None:
        """Loop a clip over a duration with smooth in/out fades."""
        total_n = int(dur * SAMPLE_RATE)
        t_arr = np.zeros((total_n, 2), dtype=np.float32)
        pos = 0
        clen = len(clip)
        while pos < total_n:
            take = min(clen, total_n - pos)
            t_arr[pos:pos + take] = clip[:take]
            pos += take
        self.add(t_arr, start_sec, vol=vol, fade_in=fade_in, fade_out=fade_out)


def build_trailer_audio() -> np.ndarray:
    """Compose and mix the complete 77.4-second cinematic soundtrack."""
    mixer = TrackMixer(TOTAL_SAMPLES)

    # 1. Load or synthesize audio components
    gameplay_music = _load_or_synth("gameplay.ogg")
    menu_music = _load_or_synth("main_menu.ogg")
    thunder_far = _load_or_synth("thunder_far.ogg")
    thunder_near = _load_or_synth("thunder_near.ogg")
    pistol_shot = _load_or_synth("pistol_shot.ogg")
    pistol_reload = _load_or_synth("pistol_reload.ogg")
    shotgun_shot = _load_or_synth("shotgun_shot.ogg")
    shotgun_reload = _load_or_synth("shotgun_reload.ogg")
    walk_loop = _load_or_synth("walk_loop.ogg")

    # ------------------------------------------------------------------
    # SCENE 1: THE FOREST (0.00s - 12.50s)
    # Ambient dread, distant thunder, eerie main menu melody, card 1 hit
    # ------------------------------------------------------------------
    mixer.add(menu_music, start_sec=0.0, vol=0.68, fade_in=3.5, fade_out=2.0)
    mixer.add(thunder_far, start_sec=4.20, vol=0.85, pan=-0.2)

    boom1 = synth_sub_boom(dur=4.2, f0=60.0, f1=26.0, decay=0.85)
    mixer.add(boom1, start_sec=8.15, vol=0.78)

    # ------------------------------------------------------------------
    # SCENE 2: SOMETHING IS WRONG (12.50s - 26.90s)
    # Panning abandoned cabin, survey, relay tower, bunker
    # ------------------------------------------------------------------
    mixer.add(thunder_near, start_sec=21.88, vol=1.05, pan=0.1)
    bunker_rumble = synth_sub_boom(dur=3.5, f0=48.0, f1=22.0, decay=0.7)
    mixer.add(bunker_rumble, start_sec=23.30, vol=0.55, pan=-0.3)

    # ------------------------------------------------------------------
    # SCENE 3: THE SURVIVOR (26.90s - 40.90s)
    # Running through woods, flashlight scan, breathing, heartbeat begins
    # ------------------------------------------------------------------
    mixer.loop(walk_loop, start_sec=26.90, dur=5.70, vol=0.62, fade_in=0.6, fade_out=0.5)
    mixer.add(synth_metallic_click(), start_sec=32.60, vol=0.70)
    mixer.add(synth_metallic_click(), start_sec=36.40, vol=0.65)
    mixer.loop(walk_loop, start_sec=36.50, dur=4.40, vol=0.45, fade_in=0.4, fade_out=0.6)

    hb_slow = synth_heartbeat(rate_bpm=52.0, count=7, intensity=0.58)
    mixer.add(hb_slow, start_sec=32.00, vol=0.75)

    # ------------------------------------------------------------------
    # SCENE 4: THE INFECTED (40.90s - 53.90s)
    # Pond dock, zombies emerging, tension climbs, card 2
    # ------------------------------------------------------------------
    riser = synth_tension_riser(dur=10.5, f_start=70.0, f_end=950.0)
    mixer.add(riser, start_sec=43.20, vol=0.88)

    mixer.add(synth_zombie_snarl(dur=1.8), start_sec=41.40, vol=0.65, pan=0.3)
    mixer.add(synth_zombie_snarl(dur=2.2), start_sec=44.60, vol=0.75, pan=0.2)
    mixer.add(synth_zombie_snarl(dur=2.0), start_sec=48.90, vol=0.85, pan=0.4)

    hb_fast = synth_heartbeat(rate_bpm=78.0, count=8, intensity=0.72)
    mixer.add(hb_fast, start_sec=41.50, vol=0.85)
    hb_fast2 = synth_heartbeat(rate_bpm=106.0, count=9, intensity=0.85)
    mixer.add(hb_fast2, start_sec=47.50, vol=0.92)

    mixer.add(thunder_near, start_sec=50.95, vol=0.88, pan=-0.1)

    boom2 = synth_sub_boom(dur=3.2, f0=75.0, f1=24.0, decay=1.1)
    mixer.add(boom2, start_sec=51.95, vol=0.82)

    # ------------------------------------------------------------------
    # SCENE 5: THE ENCOUNTER (53.90s - 66.40s)
    # High-tempo chase, firefight, frantic reload, retreat sprint
    # ------------------------------------------------------------------
    mixer.add(gameplay_music, start_sec=53.90, vol=0.95, fade_in=0.1, fade_out=0.0)
    mixer.loop(walk_loop, start_sec=53.90, dur=3.70, vol=0.80, fade_in=0.2, fade_out=0.2)

    # Firefight shots precisely synced to director:
    # Shot 1 at 57.60 + 0.30 = 57.90s (Shotgun)
    mixer.add(shotgun_shot, start_sec=57.90, vol=1.05, pan=-0.1)
    # Shot 2 at 57.60 + 0.72 = 58.32s (Shotgun)
    mixer.add(shotgun_shot, start_sec=58.32, vol=1.05, pan=0.1)
    # Shot 3 at 57.60 + 1.14 = 58.74s (Pistol)
    mixer.add(pistol_shot, start_sec=58.74, vol=0.95, pan=-0.05)
    # Shot 4 at 57.60 + 1.56 = 59.16s (Shotgun)
    mixer.add(shotgun_shot, start_sec=59.16, vol=1.10, pan=0.15)

    # Reload sequence at 61.00s: frantic mechanical clicks
    mixer.add(shotgun_reload, start_sec=61.05, vol=0.90, pan=-0.1)
    mixer.add(pistol_reload, start_sec=62.10, vol=0.85, pan=0.1)

    mixer.add(thunder_near, start_sec=62.45, vol=0.92)

    mixer.loop(walk_loop, start_sec=64.00, dur=2.40, vol=0.85, fade_in=0.1, fade_out=0.0)
    mixer.add(synth_zombie_snarl(dur=1.8), start_sec=64.50, vol=0.95, pan=0.3)

    # HARD CUT TO BLACK AT 66.40s!
    cut_idx = int(66.40 * SAMPLE_RATE)
    pop_n = int(0.015 * SAMPLE_RATE)
    pop_curve = np.linspace(1.0, 0.0, pop_n, dtype=np.float32)[:, None]
    mixer.master[cut_idx - pop_n:cut_idx] *= pop_curve
    mixer.master[cut_idx:int(67.90 * SAMPLE_RATE)] = 0.0

    # ------------------------------------------------------------------
    # SCENE 6: TITLE REVEAL (66.40s - 77.40s)
    # Massive horror trailer BRAAM / impact at 68.00s, tagline hit at 72.15s
    # ------------------------------------------------------------------
    braam = synth_braam(dur=7.5, base_freq=46.25)
    mixer.add(braam, start_sec=68.00, vol=1.00)

    title_boom = synth_sub_boom(dur=6.0, f0=65.0, f1=24.0, decay=0.65)
    mixer.add(title_boom, start_sec=68.00, vol=0.95)

    tag_boom = synth_sub_boom(dur=4.5, f0=52.0, f1=22.0, decay=0.8)
    mixer.add(tag_boom, start_sec=72.15, vol=0.72)

    mixer.add(thunder_far, start_sec=71.50, vol=0.45, fade_out=4.0)

    tail_start = int(76.20 * SAMPLE_RATE)
    tail_n = TOTAL_SAMPLES - tail_start
    if tail_n > 0:
        tail_curve = np.linspace(1.0, 0.0, tail_n, dtype=np.float32)[:, None]
        mixer.master[tail_start:] *= tail_curve

    # ------------------------------------------------------------------
    # Mastering / Limiter
    # ------------------------------------------------------------------
    audio = mixer.master
    peak = np.max(np.abs(audio))
    if peak > 0.001:
        audio = np.tanh(audio * 1.15) * 0.96
    return audio


def export_trailer_audio(output_wav: str) -> str:
    """Render and write the finished 16-bit 44.1kHz stereo soundtrack to ``output_wav``."""
    audio = build_trailer_audio()
    pcm = np.clip(audio * 32767.0, -32767.0, 32767.0).astype(np.int16)
    os.makedirs(os.path.dirname(os.path.abspath(output_wav)), exist_ok=True)
    with wave.open(output_wav, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(pcm.tobytes())
    return output_wav


if __name__ == "__main__":
    out = os.path.join(os.environ.get("TEMP", "."), "wtwb_audio_test.wav")
    export_trailer_audio(out)
    print("Exported test audio to:", out)
