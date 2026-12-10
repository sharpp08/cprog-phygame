"""Endless-survival defeat screen with run statistics and personal bests."""
from __future__ import annotations

from typing import Optional

import pygame

from ui.widgets import Button, FontSet, text


class GameOver:
    def __init__(self, w: int, h: int) -> None:
        self.W = w
        self.H = h
        self.fonts = FontSet()
        cx = w // 2
        y0 = h // 2 + 100
        self.buttons = [
            ("Play Again", Button("Play Again", cx - 260, y0, 240, 54, lambda: None)),
            ("Main Menu", Button("Main Menu", cx + 20, y0, 240, 54, lambda: None)),
        ]

    def handle(self, event, audio=None) -> Optional[str]:
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            for name, button in self.buttons:
                if button.rect.collidepoint(event.pos):
                    if audio:
                        audio.play("ui")
                    return "restart" if name == "Play Again" else "main_menu"
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            return "main_menu"
        return None

    def draw(self, screen, fonts: FontSet, wave: int, score: int,
             kills: int, time_s: float, records: dict | None = None) -> None:
        records = records or {}
        overlay = pygame.Surface((self.W, self.H), pygame.SRCALPHA)
        overlay.fill((3, 7, 7, 224))
        screen.blit(overlay, (0, 0))
        panel = pygame.Rect(self.W // 2 - 330, self.H // 2 - 245, 660, 500)
        pygame.draw.rect(screen, (8, 17, 15), panel, border_radius=8)
        pygame.draw.rect(screen, (83, 102, 80), panel, 1, border_radius=8)
        pygame.draw.line(screen, (177, 145, 91),
                         (panel.x + 36, panel.y + 82),
                         (panel.right - 36, panel.y + 82), 2)
        f = self.fonts
        text(screen, f, "YOU DIED", self.W // 2, panel.y + 48, 58,
             (200, 83, 62), "center", True)
        text(screen, f, "Your run has ended. The forest is still hungry.",
             self.W // 2, panel.y + 112, 19, (200, 190, 170), "center")
        survived = max(0, int(time_s))
        duration = f"{survived // 3600:02d}:{(survived // 60) % 60:02d}:{survived % 60:02d}"
        stats = [
            ("FINAL WAVE", str(wave)),
            ("TOTAL KILLS", str(kills)),
            ("FINAL SCORE", f"{score:,}"),
            ("SURVIVAL TIME", duration),
        ]
        start_y = panel.y + 168
        for index, (label, value) in enumerate(stats):
            col = index % 2
            row = index // 2
            x = panel.x + 70 + col * 300
            y = start_y + row * 76
            text(screen, f, label, x, y, 13, (143, 160, 140), "left", True)
            text(screen, f, value, x, y + 30, 27, (232, 219, 185), "left", True)
        best_y = panel.y + 330
        text(screen, f,
             f"PERSONAL BEST  •  WAVE {int(records.get('best_wave', 0))}  •  "
             f"SCORE {int(records.get('best_score', 0)):,}",
             self.W // 2, best_y, 16, (192, 166, 112), "center", True)
        best_time = max(0, int(float(records.get("best_time", 0))))
        text(screen, f,
             f"LONGEST SURVIVAL  {best_time // 3600:02d}:{(best_time // 60) % 60:02d}:{best_time % 60:02d}",
             self.W // 2, best_y + 27, 14, (151, 169, 148), "center")
        for _, button in self.buttons:
            button.draw(screen, fonts)
