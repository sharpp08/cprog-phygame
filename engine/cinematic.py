"""One-shot startup cinematic playback using ffpyplayer.

The video is kept as a local game asset rather than embedded in Python.
Playback is optional at runtime: if the file or decoder is unavailable, the
normal loading/menu startup proceeds without blocking the game.
"""
from __future__ import annotations

from pathlib import Path

import pygame


VIDEO_NAME = "WTWB_CINEMATIC_TRAILER.mp4"


def _find_video() -> Path | None:
    project_root = Path(__file__).resolve().parent.parent
    candidates = (
        project_root / "assets" / "videos" / VIDEO_NAME,
        project_root / VIDEO_NAME,
    )
    return next((path for path in candidates if path.is_file()), None)


def play_intro_cinematic(screen: pygame.Surface, running: bool = True) -> bool:
    """Play the trailer once, preserving its aspect ratio; any key skips it.

    Returns True when the video reached its end, False when skipped/unavailable.
    """
    video_path = _find_video()
    if video_path is None:
        print(f"[Cinematic] Video not found: {VIDEO_NAME}; skipping intro")
        return False

    try:
        from ffpyplayer.player import MediaPlayer
    except Exception as exc:
        print(f"[Cinematic] ffpyplayer unavailable ({exc}); skipping intro")
        return False

    player = None
    clock = pygame.time.Clock()
    try:
        player = MediaPlayer(str(video_path), ff_opts={"sync": "audio"})
        frame_surface = None
        finished = False
        while running and not finished:
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    pygame.event.post(event)
                    return False
                if event.type == pygame.KEYDOWN or event.type == pygame.MOUSEBUTTONDOWN:
                    return False

            frame, delay = player.get_frame()
            if frame is None:
                if delay == "eof":
                    finished = True
                    break
                clock.tick(60)
                continue

            image, _pts = frame
            width, height = image.get_size()
            pixels = image.to_bytearray("rgb24")[0]
            frame_surface = pygame.image.frombuffer(
                pixels, (width, height), "RGB"
            )

            screen.fill((0, 0, 0))
            sw, sh = screen.get_size()
            scale = min(sw / width, sh / height)
            draw_w = max(1, int(width * scale))
            draw_h = max(1, int(height * scale))
            scaled = pygame.transform.smoothscale(
                frame_surface, (draw_w, draw_h)
            )
            screen.blit(scaled, ((sw - draw_w) // 2, (sh - draw_h) // 2))
            pygame.display.flip()

            if isinstance(delay, (int, float)) and delay > 0:
                clock.tick(max(1, min(120, round(1.0 / delay))))
            else:
                clock.tick(60)

        return finished
    except Exception as exc:
        print(f"[Cinematic] Playback failed ({exc}); continuing to menu")
        return False
    finally:
        if player is not None:
            try:
                player.close_player()
            except Exception:
                pass
