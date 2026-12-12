"""Pause-on-open survivor journal: discoveries, bestiary and notes."""
from __future__ import annotations

import pygame

from ui.widgets import FontSet, text


def _wrap(line: str, width: int) -> list:
    words, lines, current = line.split(" "), [], ""
    for word in words:
        candidate = (current + " " + word).strip()
        if len(candidate) > width and current:
            lines.append(current)
            current = word
        else:
            current = candidate
    if current:
        lines.append(current)
    return lines


class JournalMenu:
    """Read-only field journal backed by :class:`systems.journal.Journal`."""

    def __init__(self, width: int, height: int) -> None:
        self.W, self.H = width, height
        self.fonts = FontSet()
        self.selected = 0
        self._close_rect = pygame.Rect(0, 0, 0, 0)

    def handle(self, event, audio=None) -> str | None:
        records = getattr(self, "_records", [])
        if event.type == pygame.KEYDOWN:
            if event.key in (pygame.K_ESCAPE, pygame.K_j, pygame.K_TAB):
                if audio:
                    audio.play("journal_close")
                return "close"
            if event.key in (pygame.K_UP, pygame.K_w):
                self.selected = (self.selected - 1) % max(1, len(records))
                if audio:
                    audio.play("item_select")
            elif event.key in (pygame.K_DOWN, pygame.K_s):
                self.selected = (self.selected + 1) % max(1, len(records))
                if audio:
                    audio.play("item_select")
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self._close_rect.collidepoint(event.pos):
                if audio:
                    audio.play("journal_close")
                return "close"
        return None

    # ------------------------------------------------------------------
    def draw(self, screen, journal, player) -> None:
        overlay = pygame.Surface((self.W, self.H), pygame.SRCALPHA)
        overlay.fill((3, 6, 6, 222))
        screen.blit(overlay, (0, 0))

        panel_w = min(980, self.W - 40)
        panel_h = min(650, self.H - 34)
        panel = pygame.Rect((self.W - panel_w) // 2,
                            (self.H - panel_h) // 2, panel_w, panel_h)
        pygame.draw.rect(screen, (12, 17, 15), panel, border_radius=10)
        pygame.draw.rect(screen, (104, 98, 70), panel, 1, border_radius=10)

        f = self.fonts
        text(screen, f, "SURVIVOR JOURNAL", panel.x + 28, panel.y + 34, 30,
             (232, 220, 188), "left", True)
        text(screen, f, "LANDMARKS  /  BESTIARY  /  FIELD NOTES",
             panel.x + 30, panel.y + 62, 13, (138, 150, 128), "left")
        text(screen, f,
             f"DISCOVERED {journal.discovery_count} / "
             f"{max(1, journal.total_landmarks)}",
             panel.right - 30, panel.y + 36, 15, (196, 176, 124), "right", True)
        pygame.draw.line(screen, (84, 91, 72),
                         (panel.x + 24, panel.y + 80),
                         (panel.right - 24, panel.y + 80), 1)

        records = journal.landmark_records()
        self._records = records
        if records:
            self.selected = max(0, min(self.selected, len(records) - 1))

        col_w = int(panel_w * 0.43)
        list_rect = pygame.Rect(panel.x + 26, panel.y + 98, col_w,
                                panel_h - 196)
        row_h = 40
        visible = max(1, list_rect.height // row_h)
        first = max(0, min(self.selected - visible + 1,
                           max(0, len(records) - visible)))
        for index in range(first, min(len(records), first + visible)):
            record = records[index]
            discovered = record.get("id") in journal.discovered
            rect = pygame.Rect(list_rect.x, list_rect.y + (index - first) * row_h,
                               list_rect.width, row_h - 5)
            selected = index == self.selected
            pygame.draw.rect(screen, (46, 57, 48) if selected else (19, 27, 24),
                             rect, border_radius=5)
            if selected:
                pygame.draw.rect(screen, (176, 148, 92), rect, 1, border_radius=5)
            label = record.get("name", "Unknown").upper() if discovered \
                else "UNCHARTED SITE"
            color = (236, 226, 196) if discovered else (120, 132, 118)
            text(screen, f, label, rect.x + 12, rect.centery, 17, color,
                 "left", True)
            mark = "RECORDED" if discovered else "UNMAPPED"
            text(screen, f, mark, rect.right - 10, rect.centery, 12,
                 (191, 167, 112) if discovered else (92, 104, 92), "right")

        detail_x = panel.x + 26 + col_w + 24
        detail_w = panel.right - 26 - detail_x
        detail = pygame.Rect(detail_x, list_rect.y, detail_w,
                             max(150, list_rect.height // 2))
        pygame.draw.rect(screen, (15, 22, 19), detail, border_radius=6)
        pygame.draw.rect(screen, (60, 74, 62), detail, 1, border_radius=6)
        if records:
            record = records[self.selected]
            discovered = record.get("id") in journal.discovered
            title = record.get("name", "Unknown").upper() if discovered \
                else "UNMAPPED LANDMARK"
            text(screen, f, title, detail.x + 16, detail.y + 26, 20,
                 (228, 216, 182), "left", True)
            if discovered:
                lines = []
                for chunk in _wrap(str(record.get("lore", "")), 42):
                    lines.extend(chunk.splitlines())
                for i, line in enumerate(_wrap(" ".join(lines), 42)[:5]):
                    text(screen, f, line, detail.x + 16, detail.y + 58 + i * 20,
                         14, (163, 174, 154), "left")
                dx = float(record.get("x", 0.0)) - player.x
                dy = float(record.get("y", 0.0)) - player.y
                distance = (dx * dx + dy * dy) ** 0.5
                text(screen, f, f"DISTANCE {distance:.0f} M",
                     detail.x + 16, detail.bottom - 22, 13,
                     (176, 156, 112), "left", True)
            else:
                text(screen, f, "GET CLOSER TO RECORD THIS SITE.",
                     detail.x + 16, detail.y + 62, 14,
                     (120, 132, 118), "left")

        # Bestiary sits beneath the landmark detail, above the notes strip.
        bestiary = pygame.Rect(detail_x, detail.bottom + 12, detail_w,
                               max(90, panel.bottom - 176 - detail.bottom - 12))
        pygame.draw.rect(screen, (13, 20, 17), bestiary, border_radius=6)
        pygame.draw.rect(screen, (54, 68, 57), bestiary, 1, border_radius=6)
        text(screen, f, "BESTIARY", bestiary.x + 14, bestiary.y + 18, 15,
             (201, 184, 138), "left", True)
        y = bestiary.y + 38
        for title, description, count in journal.bestiary_records():
            if count:
                text(screen, f, f"{title.upper()}  x{count}",
                     bestiary.x + 14, y, 13, (206, 198, 172), "left", True)
                note = _wrap(description, 44)[:1]
                if note:
                    text(screen, f, note[0], bestiary.x + 14, y + 13, 11,
                         (128, 142, 126), "left")
                y += 30
                if y > bestiary.bottom - 22:
                    break
        if y == bestiary.y + 38:
            text(screen, f, "NO INFECTED RECORDED YET.",
                 bestiary.x + 14, y, 12, (110, 124, 110), "left")

        # Latest notes, right aligned bottom of the panel.
        note_y = panel.bottom - 166
        text(screen, f, "FIELD NOTES", panel.x + 28, note_y, 13,
             (156, 166, 140), "left", True)
        for i, note in enumerate(journal.notes[-4:]):
            line = _wrap(note, 74)[0]
            text(screen, f, "• " + line, panel.x + 28, note_y + 20 + i * 17,
                 12, (132, 145, 128), "left")

        self._close_rect = pygame.Rect(panel.right - 166,
                                       panel.bottom - 56, 140, 34)
        pygame.draw.rect(screen, (40, 51, 45), self._close_rect,
                         border_radius=5)
        pygame.draw.rect(screen, (111, 126, 98), self._close_rect, 1,
                         border_radius=5)
        text(screen, f, "CLOSE  [J]", self._close_rect.centerx,
             self._close_rect.centery, 14, (230, 222, 196), "center", True)
        text(screen, f, "UP / DOWN BROWSE  •  J OR ESC CLOSE",
             panel.x + 28, panel.bottom - 38, 12, (99, 114, 100), "left")
