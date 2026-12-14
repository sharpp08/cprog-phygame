"""In-game HUD for endless survival: vitals, equipment, wave and records."""
from __future__ import annotations

import math

import pygame

from ui.widgets import FontSet, text
from ui.radar import Radar

# Bar plates are identical every frame, so cache them by size instead of
# allocating a new translucent surface per bar (3+ allocations per frame).
_BAR_BACKGROUNDS = {}


def _bar_background(w: int, h: int) -> pygame.Surface:
    key = (int(w), int(h))
    surface = _BAR_BACKGROUNDS.get(key)
    if surface is None:
        surface = pygame.Surface((w, h), pygame.SRCALPHA)
        surface.fill((12, 10, 8, 150))
        _BAR_BACKGROUNDS[key] = surface
    return surface


class HUD:
    """Survival-horror HUD: animated bars, subtle warning pulses.

    All bars ease toward their target value each frame (no snapping),
    the health bar pulses red under 30% HP and the damage vignette is a
    restrained edge glow rather than a full-screen red flash.
    """

    def __init__(self, screen_w: int, screen_h: int) -> None:
        self.W = screen_w
        self.H = screen_h
        self.fonts = FontSet()
        self.dmg_vignette = 0.0
        # eased display values (start at full so the first frame is sane)
        self._hp_r = 1.0
        self._st_r = 1.0
        self._bat_r = 1.0
        self._sanity_r = 1.0
        self._beat = 0.0
        # Cached bar backgrounds: one surface per distinct (w, h) instead of
        # allocating a fresh surface for every bar on every frame.
        self._bar_bg_cache = {}
        # Reusable panel / vignette surfaces (allocated once, no per-frame
        # allocation) keep the HUD allocation-free during combat.
        self._objective_panel = pygame.Surface(
            (min(520, int(self.W * 0.48)), 42), pygame.SRCALPHA)
        self._objective_panel.fill((7, 13, 12, 174))
        self._stats_panel = pygame.Surface((222, 136), pygame.SRCALPHA)
        self._stats_panel.fill((7, 13, 12, 150))
        self._weapon_panel = pygame.Surface((310, 56), pygame.SRCALPHA)
        self._weapon_panel.fill((8, 15, 14, 205))
        self._weapon_panel_border = pygame.Surface(
            (310, 56), pygame.SRCALPHA)
        self._vignette = pygame.Surface((self.W, self.H), pygame.SRCALPHA)
        self.radar = Radar(screen_w, screen_h)
        self.radar_enabled = True

    def set_size(self, w: int, h: int) -> None:
        """Rebuild resolution-bound cached surfaces after a display change."""
        self.W, self.H = w, h
        self._objective_panel = pygame.Surface(
            (min(520, int(w * 0.48)), 42), pygame.SRCALPHA)
        self._objective_panel.fill((7, 13, 12, 174))
        self._vignette = pygame.Surface((w, h), pygame.SRCALPHA)
        self.radar = Radar(w, h)

    # ------------------------------------------------------------------
    def damage_pulse(self, amount: float) -> None:
        self.dmg_vignette = max(self.dmg_vignette, amount)

    # ------------------------------------------------------------------
    def _ease(self, cur: float, target: float, dt: float, rate: float):
        return cur + (target - cur) * min(1.0, dt * rate)

    @staticmethod
    def _bar(screen, x, y, w, h, ratio, color, label, fonts, flash=False):
        ratio = max(0.0, min(1.0, ratio))
        screen.blit(_bar_background(w + 8, h + 8), (x - 4, y - 4))
        pygame.draw.rect(screen, (40, 36, 30), (x, y, w, h),
                         border_radius=4)
        pw = int(w * ratio)
        if pw > 0:
            if flash:
                pulse = 0.75 + 0.25 * abs(math.sin(pygame.time.get_ticks()
                                                   * 0.0045))
                col = tuple(int(c * pulse) for c in color)
            else:
                col = color
            pygame.draw.rect(screen, col, (x, y, pw, h), border_radius=4)
        text(screen, fonts, label, x + 8, y + h // 2 + 1, 18,
             (235, 228, 214), "left", True)


    # ------------------------------------------------------------------
    def draw(self, screen, player, progression, survival=None,
             dt: float = 0.016, horror=None, world=None, zombies=(),
             journal=None) -> None:
        f = self.fonts
        dt = max(0.001, min(0.1, float(dt)))
        ratio = max(0.0, player.hp / max(1.0, player.max_hp))
        self._hp_r = self._ease(self._hp_r, ratio, dt, 5.0)
        low = ratio < 0.3
        # health bar (pulses while critical)
        bw, bh = 220, 22
        bx, by = 24, 24
        col = (170, 40, 34) if low else (190, 80, 50)
        self._bar(screen, bx, by, bw, bh, self._hp_r, col,
                  f"HP {int(player.hp)}/{int(player.max_hp)}", f,
                  flash=low)
        if low:
            text(screen, f, "VITALS CRITICAL", bx + 2, by + bh + 6, 14,
                 (200, 60, 50) if int(pygame.time.get_ticks() * 0.003)
                 % 2 else (120, 40, 36), "left")
        # weapon + ammo (bottom-left)
        w = player.weapon
        wx, wy = 24, self.H - 64
        screen.blit(self._weapon_panel, (wx - 8, wy - 8))
        pygame.draw.rect(self._weapon_panel_border, (68, 83, 68),
                         self._weapon_panel_border.get_rect(), 1,
                         border_radius=6)
        screen.blit(self._weapon_panel_border, (wx - 8, wy - 8))
        text(screen, f, w.name, wx, wy + 6, 24, (240, 230, 210), "left",
             True)
        col = (240, 200, 120) if w.mag > 0 else (200, 90, 70)
        if w.reloading:
            col = (150, 150, 120)
            text(screen, f, "RELOADING", wx + 130, wy + 6, 20, col)
        text(screen, f, f"{w.mag} / {w.reserve}", wx + 130, wy + 6, 24,
             col, "left", True)
        if getattr(w, "attachments", None):
            fitted = "  ".join(a.replace("_", " ").upper()
                               for a in sorted(w.attachments))
            text(screen, f, fitted, wx, wy + 49, 11,
                 (155, 170, 145), "left")
        # weapon slots
        for i, ww in enumerate(player.weapons):
            sel = i == player.current
            rx = wx + 120 + i * 58
            pygame.draw.rect(
                screen, (60, 56, 48) if sel else (38, 35, 30),
                (rx, wy + 30, 50, 20), border_radius=4)
            text(screen, f, str(i + 1), rx + 10, wy + 40, 18,
                 (220, 210, 180) if sel else (120, 110, 90), "left",
                 True)
        # survival resource bars: eased stamina + flashlight battery
        if survival is not None:
            self._st_r = self._ease(self._st_r,
                                    survival.stamina /
                                    survival.max_stamina,
                                    dt, 6.0)
            self._bat_r = self._ease(self._bat_r,
                                     survival.flashlight_battery / 100.0,
                                     dt, 6.0)
            self._bar(screen, 24, 74, 150, 12, self._st_r,
                      (120, 140, 90), "STAMINA", f)
            bat_col = (225, 205, 145)
            if survival.flashlight_battery < 25:
                bat_col = (210, 120, 80)
            self._bar(screen, 24, 94, 150, 12, self._bat_r, bat_col,
                      "LANTERN " +
                      ("ON" if survival.flashlight_on else "OFF"), f,
                      flash=survival.flashlight_battery < 25)
            s = survival.sanity
            if s >= 70.0:
                sanity_col = (115, 150, 130)
            elif s >= 40.0:
                sanity_col = (145, 115, 155)
            elif s >= 20.0:
                sanity_col = (195, 110, 75)
            else:
                sanity_col = (220, 60, 65)
            critical_flash = s <= 20.0

            self._sanity_r = self._ease(
                self._sanity_r,
                survival.sanity / max(1.0, survival.max_sanity), dt, 3.5)
            self._bar(screen, 24, 114, 150, 12, self._sanity_r,
                      sanity_col, "SANITY", f, flash=critical_flash or s < 40.0)
            if s < 70.0:
                if s <= 20.0:
                    warning = "BERSERK: RELENTLESS HORDES"
                    warn_col = (240, 65, 65)
                elif s < 40.0:
                    warning = "DANGEROUS: AGITATED INFECTED"
                    warn_col = (225, 115, 85)
                else:
                    warning = "UNSETTLED: MIND FRACTURING"
                    warn_col = (205, 135, 160)
                text(screen, f, warning, 180, 120, 13, warn_col, "left", True)
            text(screen, f, f"SCRAP {survival.scrap}  [C] CRAFT MEDKIT",
                 24, 144, 16, (190, 170, 135), "left")
            text(screen, f, f"MEDKITS {survival.medkits} [H] USE  |  GRENADES {survival.grenades} [G]",
                 24, 186, 14, (205, 165, 125), "left")
            text(screen, f, f"CELLS {survival.battery_cells}  [B] REPLACE BATTERY",
                 24, 166, 14, (175, 185, 135), "left")
            text(screen, f, f"HUNGER {survival.hunger_percent}% [X] EAT ({survival.food})  |  THIRST {survival.thirst_percent}% [V] DRINK ({survival.water})",
                 24, 208, 13, (190, 165, 125) if min(survival.hunger, survival.thirst) < 25 else (155, 165, 140), "left")
            text(screen, f, "[Q] MELEE  |  [N] CRAFT AMMO  |  [J] JOURNAL",
                 24, 228, 14, (145, 155, 135), "left")

        # Endless survival status sits in a restrained translucent field plate.
        ox = (self.W - self._objective_panel.get_width()) // 2
        screen.blit(self._objective_panel, (ox, 8))
        pygame.draw.line(screen, (116, 103, 72), (ox + 14, 9), (ox + self._objective_panel.get_width() - 14, 9), 1)
        text(screen, f, "ENDLESS SURVIVAL  /  " + progression.objective, self.W // 2, 29, 19,
             (224, 218, 190), "center", True)

        # score / wave / time (top-right)
        rx = self.W - 24
        panel_left = self.W - 234
        screen.blit(self._stats_panel, (panel_left, 8))
        text(screen, f, f"WAVE {progression.wave}", rx, 28, 20,
             (240, 210, 120), "right", True)
        text(screen, f, f"KILLS {progression.kills}  |  SCORE {progression.score}",
             rx, 52, 15, (210, 200, 180), "right")
        elapsed = int(progression.time)
        text(screen, f, f"SURVIVED {elapsed // 3600:02d}:{(elapsed // 60) % 60:02d}:{elapsed % 60:02d}",
             rx, 74, 13, (165, 180, 155), "right")
        level = int(getattr(progression, "level", 1))
        xp_ratio = float(getattr(progression, "xp_ratio", 0.0))
        text(screen, f, f"LVL {level}  |  {int(getattr(progression, 'xp', 0))}/"
             f"{int(getattr(progression, 'xp_to_next', 30))} XP",
             rx, 94, 13, (205, 190, 140), "right", True)
        bar_w = 150
        bar_x = self.W - 24 - bar_w
        pygame.draw.rect(screen, (43, 40, 33), (bar_x, 102, bar_w, 5),
                         border_radius=2)
        filled = int(bar_w * max(0.0, min(1.0, xp_ratio)))
        if filled:
            pygame.draw.rect(screen, (196, 166, 96),
                             (bar_x, 102, filled, 5), border_radius=2)
        if horror is not None:
            threat_colors = {"quiet": (125, 145, 125),
                             "uneasy": (190, 175, 110),
                             "danger": (220, 130, 75),
                             "critical": (225, 75, 65)}
            level_name = getattr(horror, "level", "quiet")
            text(screen, f, f"THREAT  {level_name.upper()}", rx, 122, 13,
                 threat_colors.get(level_name, (180, 170, 150)), "right", True)

        # temporary message
        if progression.message_timer > 0:
            a = min(1.0, progression.message_timer)
            text(screen, f, progression.message, self.W // 2, 90, 26,
                 (255, 240, 200), "center", True)

        # Real-time world radar; the static terrain layer is cached by Radar.
        if self.radar_enabled and world is not None:
            self.radar.draw(screen, world, player, zombies, journal=journal)

        # damage vignette
        if self.dmg_vignette > 0:
            a = int(140 * self.dmg_vignette)
            v = self._vignette
            v.fill((0, 0, 0, 0))
            pygame.draw.rect(v, (160, 20, 10, a), (0, 0, self.W, 40))
            pygame.draw.rect(v, (160, 20, 10, a),
                             (0, self.H - 40, self.W, 40))
            screen.blit(v, (0, 0))
            self.dmg_vignette = max(0.0, self.dmg_vignette - 0.02)
