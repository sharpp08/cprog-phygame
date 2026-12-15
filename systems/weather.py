"""Dynamic forest weather: mist, rain, wind, lightning and thunder.

Weather is intentionally slow and atmospheric: it transitions between four
states over tens of seconds.  Near the pond the atmosphere escalates into a
thunderstorm: rain is driven to ``heavy_rain`` for a short hold, lightning
strikes are scheduled at varied distances, and each flash queues a thunderclap
delayed by a distance-derived travel time.  The renderer consumes the
per-frame values (``rain_amount``, ``wind_effect``, ``gust``,
``fog_density``, ``lightning``) and the audio manager owns the sounds, so this
module stays headless and testable.
"""
from __future__ import annotations

import math
import random
from typing import List, NamedTuple, Optional, Tuple

import config


class ThunderEvent(NamedTuple):
    """A thunderclap that has just reached the listener."""

    power: float       # 0..1 loudness / shake strength
    distance: float    # strike distance in tiles
    pan: float         # -1 left .. +1 right (isometric screen space)


class Weather:
    STATES = ("clear", "mist", "light_rain", "heavy_rain")

    def __init__(self, seed: Optional[int] = None) -> None:
        self.rng = random.Random(seed)
        self.state = "clear"
        self.target_state = "clear"
        self._transition_t = 0.0
        self._next_transition = 18.0
        self.wind_dir = 1.0          # screen-space slant direction
        self.wind = 0.15             # 0..1 sustained wind
        self.gust = 0.0              # 0..1 smooth gust envelope
        self._gust_target = 0.0
        self._gust_timer = self.rng.uniform(3.0, 7.0)
        self.rain_amount = 0.0       # eased 0..1
        self.fog_density = 0.0       # eased 0..1 (extra fog)
        self.lightning = 0.0         # decaying flash intensity 0..1
        self._lightning_timer = self.rng.uniform(
            config.STORM_FLASH_MIN_GAP, config.STORM_FLASH_MAX_GAP)
        self._storm_hold = 0.0       # seconds the pond storm keeps forcing rain
        self._audio = None
        self.listener: Tuple[float, float] = (0.0, 0.0)

        # Thunderclaps waiting for their distance-delayed arrival.
        self._thunder_queue: List[List[float]] = []
        self.thunder_trigger: Optional[ThunderEvent] = None
        self.thunder_count = 0

        # Metadata for the most recent flash, used to anchor the visible bolt
        # and its pond reflection at a believable distance/direction.
        self.last_strike_distance = 20.0
        self.last_strike_power = 0.7
        self.last_strike_angle = 0.0

    # ------------------------------------------------------------------
    def set_audio(self, audio) -> None:
        self._audio = audio

    def set_listener(self, x: float, y: float) -> None:
        """World position that hears thunder and sees lightning."""
        self.listener = (float(x), float(y))

    # ------------------------------------------------------------------
    def _targets(self, state: str):
        return {
            "clear":  (0.0, 0.0),
            "mist":   (0.0, 0.35),
            "light_rain": (0.45, 0.55),
            "heavy_rain": (1.0, 0.8),
        }[state]

    # ------------------------------------------------------------------
    @property
    def wind_effect(self) -> float:
        """Combined sustained wind + gust energy (0..1)."""
        return max(0.0, min(1.0, self.wind + self.gust * 0.75))

    @property
    def wind_audio(self) -> float:
        """Audible gust level (0..1): calm baseline wind stays silent."""
        return max(0.0, min(1.0, (self.wind_effect - 0.12) / 0.88))

    @property
    def storm_intensity(self) -> float:
        """0..1 how much of a thunderstorm is currently active."""
        return max(self.rain_amount, self.gust * 0.6)

    # ------------------------------------------------------------------
    def update(self, dt: float, near_pond: bool = False) -> Optional[str]:
        """Advance weather; return ``"lightning"`` when a flash fires.

        ``near_pond`` guarantees a thunderstorm while the player is around the
        pond: rain is pushed to heavy for a short hold, then the storm fades
        back into the normal slow weather cycle when they leave.  Thunder is
        requested through :meth:`consume_thunder` when the delayed sound
        arrives, so the visual flash always precedes the clap.
        """
        event = None

        # --- pond storm hold -----------------------------------------
        if near_pond:
            self._storm_hold = 8.0
        elif self._storm_hold > 0.0:
            self._storm_hold = max(0.0, self._storm_hold - dt)
            if self._storm_hold == 0.0:
                # The storm has passed: ease back to a light rain and hold off
                # any immediate re-roll so the thunderstorm genuinely clears.
                self.target_state = "light_rain"
                self._next_transition = 14.0

        # periodic state transitions (slow, non-alarming)
        self._next_transition -= dt
        if self._next_transition <= 0:
            self._next_transition = self.rng.uniform(24.0, 42.0)
            others = [s for s in self.STATES if s != self.target_state]
            # weighted: clear/mist common, rain rarer
            w = {"clear": 4, "mist": 3, "light_rain": 2, "heavy_rain": 1}
            pool = []
            for s in others:
                pool += [s] * w[s]
            self.target_state = self.rng.choice(pool)

        # --- sustained wind / gust envelope ---------------------------
        self._gust_timer -= dt
        if self._gust_timer <= 0:
            self._gust_timer = self.rng.uniform(3.2, 8.5)
            storming = self.rain_amount > 0.15 or self._storm_hold > 0.0
            self._gust_target = (self.rng.uniform(0.18, 1.0) if storming
                                 else self.rng.uniform(0.0, 0.32))
            if self.rng.random() < 0.34:
                self.wind_dir *= -1.0
        self.gust += (self._gust_target - self.gust) * min(1.0, dt * 1.7)
        base_wind = 0.10 + 0.30 * self.rain_amount
        self.wind += (base_wind - self.wind) * min(1.0, dt * 0.6)

        # --- ease rain / fog toward the target values -----------------
        if self._storm_hold > 0.0:
            self.target_state = "heavy_rain"
            rain_t, fog_t = 1.0, max(0.8, self.fog_density)
            k = min(1.0, dt * (0.9 if near_pond else 0.55))
        else:
            rain_t, fog_t = self._targets(self.target_state)
            k = min(1.0, dt * 0.25)
        self.rain_amount += (rain_t - self.rain_amount) * k
        self.fog_density += (fog_t - self.fog_density) * k

        # Lightning arrives in irregular bursts during heavy rain. A strike
        # picks a distance band and queues its thunder after a travel delay.
        storming = self.state == "heavy_rain" or self._storm_hold > 0.0
        if storming:
            self._lightning_timer -= dt
            if self._lightning_timer <= 0:
                self._lightning_timer = self.rng.uniform(
                    config.STORM_FLASH_MIN_GAP,
                    config.STORM_FLASH_MAX_GAP)
                self._strike()
                event = "lightning"

        self._advance_thunder(dt)

        # double-click flash: a strike flickers then fades smoothly
        if self.lightning > 0.0:
            self.lightning = max(0.0, self.lightning - dt * 2.1)
            if self.lightning > 0.52 and self.rng.random() < dt * 3.4:
                self.lightning = min(1.0, self.lightning * 1.18 + 0.10)

        # settle state name to the reached target when easing is far along
        if self._storm_hold > 0.0:
            self.state = "heavy_rain"
        elif abs(self.rain_amount - rain_t) < 0.06 and \
                abs(self.fog_density - fog_t) < 0.06:
            self.state = self.target_state
        return event

    # ------------------------------------------------------------------
    def _strike(self) -> None:
        """Pick a strike distance, intensity and queued thunder delay."""
        roll = self.rng.random()
        if roll < 0.28:              # close, bright, heavy clap
            distance = self.rng.uniform(5.0, 14.0)
            power = self.rng.uniform(0.80, 1.0)
        elif roll < 0.72:            # mid-distance forest strike
            distance = self.rng.uniform(14.0, 34.0)
            power = self.rng.uniform(0.50, 0.85)
        else:                        # distant sheet lightning
            distance = self.rng.uniform(34.0, 75.0)
            power = self.rng.uniform(0.28, 0.55)

        angle = self.rng.uniform(0.0, math.tau)
        self.last_strike_distance = distance
        self.last_strike_power = power
        self.last_strike_angle = angle
        # Distant flashes still light the sky, just less intensely.
        self.lightning = max(self.lightning, 0.42 + 0.58 * power)

        delay = min(
            config.STORM_THUNDER_MAX_DELAY,
            config.STORM_THUNDER_TILE_DELAY * distance
            + self.rng.uniform(0.18, 0.55))
        # Isometric left/right pan from the strike direction.
        pan = (math.cos(angle) - math.sin(angle)) / math.sqrt(2.0)
        # Keep the queue short: a new clap never stacks many old ones.
        if len(self._thunder_queue) > 2:
            self._thunder_queue.pop(0)
        self._thunder_queue.append([delay, power, distance, pan])

    # ------------------------------------------------------------------
    def _advance_thunder(self, dt: float) -> None:
        if not self._thunder_queue:
            return
        still: List[List[float]] = []
        for item in self._thunder_queue:
            item[0] -= dt
            if item[0] <= 0.0:
                ev = ThunderEvent(item[1], item[2], item[3])
                self._fire_thunder(ev)
            else:
                still.append(item)
        self._thunder_queue = still

    def _fire_thunder(self, ev: ThunderEvent) -> None:
        self.thunder_count += 1
        self.thunder_trigger = ev
        audio = self._audio
        if audio is None:
            return
        play_thunder = getattr(audio, "play_thunder", None)
        if play_thunder is not None:
            play_thunder(ev.distance, ev.power, ev.pan)
        else:
            audio.play("thunder")

    def consume_thunder(self) -> Optional[ThunderEvent]:
        """Return the clap that arrived this frame (for camera shake)."""
        ev = self.thunder_trigger
        self.thunder_trigger = None
        return ev

    # ------------------------------------------------------------------
    @property
    def is_raining(self) -> bool:
        return self.rain_amount > 0.15

    def rain_intensity(self) -> int:
        """0 = none, 1 = light, 2 = heavy (for particle density)."""
        if self.rain_amount < 0.3:
            return 0
        return 1 if self.rain_amount < 0.75 else 2
