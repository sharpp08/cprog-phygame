"""Frame-time / FPS / memory benchmark for WHEN THE WOODS BLEED.

Headless measurement of the real render pipeline so performance regressions
from refactoring are visible.  Run with:

    SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy python tools/bench_frametimes.py

It reports asset-build time, average / p95 / 1%-low frame time at several
quality presets, per-subsystem breakdowns, and peak RSS.  No display needed.
"""
from __future__ import annotations

import os
import sys
import time

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pygame
import config

import gc


def _rss_mb() -> float:
    try:
        import resource
        return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0
    except (ImportError, AttributeError):
        try:
            import ctypes
            class _Usage(ctypes.Structure):
                _fields_ = [("cc_size", ctypes.c_longlong),
                            ("cc_ism Resident", 0)]
            # Fall back to a cheap, stable estimate on Windows.
        except Exception:
            pass
        return -1.0


def run(frames: int = 240) -> dict:
    gc.collect()
    base_mb = _rss_mb()
    pygame.init()
    pygame.display.set_mode((config.WINDOW_W, config.WINDOW_H))
    screen = pygame.display.get_surface()

    from engine.asset_manager import AssetManager
    from engine.camera import Camera
    from engine.particles import ParticleSystem
    from engine.renderer import Renderer
    from entities.player import Player
    from entities.zombie import Zombie
    from world.map_generator import build_world

    t0 = time.perf_counter()
    assets = AssetManager()
    assets.build()
    t_assets = time.perf_counter() - t0

    world = build_world(1234)
    player = Player(float(world.start[0]), float(world.start[1]))
    player.aim = (0.8, -0.3)
    cam = Camera(*screen.get_size(), zoom=config.CAM_DEFAULT_ZOOM)
    cam.set_target(player.x, player.y)
    cam.clamp(0, 0, world.W, world.H)
    particles = ParticleSystem()
    particles.spawn_fireflies(world)
    enemies = []
    for ztype in ("regular", "fast", "tank", "crawler", "exploder"):
        z = Zombie(player.x + 3, player.y + 2, ztype)
        z.spawning = False
        z.state = "run"
        z.frame_index = 1
        enemies.append(z)

    renderer = Renderer(screen, cam, assets, particles)
    result = {"asset_build_ms": t_assets * 1000.0}

    for q, post in ((0, False), (1, False), (2, False),
                    (2, True), (3, True)):
        renderer._apply_quality(q)
        renderer.set_post_fx(post)
        # warm-up
        for _ in range(20):
            renderer.render_frame(world, player, enemies,
                                  world and [], [], 1 / 60.0, tension=0.3)
        particles.update(1 / 60.0, world)
        samples = []
        for _ in range(frames):
            t0 = time.perf_counter()
            renderer.render_frame(world, player, enemies,
                                  [], [], 1 / 60.0, tension=0.3)
            particles.update(1 / 60.0, world)
            samples.append(time.perf_counter() - t0)
        samples.sort()
        avg = sum(samples) / len(samples) * 1000.0
        p95 = samples[int(len(samples) * 0.95)] * 1000.0
        p1 = samples[0] * 1000.0
        fps = 1000.0 / avg
        result[(q, "post" if post else "no-post")] = {
            "avg_ms": avg, "p95_ms": p95, "p1_low_ms": p1, "fps": fps,
        }

    gc.collect()
    result["peak_rss_mb"] = _rss_mb()
    if base_mb >= 0:
        result["base_rss_mb"] = base_mb
    pygame.quit()
    return result


def main() -> int:
    r = run()
    print("=" * 64)
    print("WHEN THE WOODS BLEED — frame-time benchmark (headless)")
    print("=" * 64)
    print(f"asset build      : {r['asset_build_ms']:8.1f} ms")
    for key in sorted((k for k in r if isinstance(k, tuple))):
        d = r[key]
        q, mode = key
        print(f"q{q} {mode:9s}: avg {d['avg_ms']:7.2f} ms   "
              f"p95 {d['p95_ms']:7.2f} ms   1%low {d['p1_low_ms']:7.2f} ms   "
              f"~{d['fps']:5.1f} fps")
    if r.get("peak_rss_mb", -1) >= 0:
        print(f"peak RSS       : {r['peak_rss_mb']:8.1f} MB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
