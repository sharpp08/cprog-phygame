"""Compare CPU/NumPy and ModernGL post-processing costs.

Run from the repository root:
    python tools/benchmark_graphics.py

This measures the post-processing stage only, not full-game FPS. Run on the
same display resolution and machine when comparing graphics changes.
"""
from __future__ import annotations

import os
import statistics
import time

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame

import config
from entities.player import Player
from graphics.post_processing import PostPipeline
from graphics.shader_manager import build_manager


def benchmark(pipeline: PostPipeline, screen, player: Player,
              frames: int = 90) -> dict:
    for _ in range(10):
        pipeline.update(1.0 / 60.0, tension=0.35)
        pipeline.present(screen, player, dt=1.0 / 60.0, tension=0.35)
    samples = []
    for _ in range(frames):
        started = time.perf_counter()
        pipeline.update(1.0 / 60.0, tension=0.35)
        pipeline.present(screen, player, dt=1.0 / 60.0, tension=0.35)
        samples.append((time.perf_counter() - started) * 1000.0)
    ordered = sorted(samples)
    return {
        "avg_ms": statistics.fmean(samples),
        "median_ms": statistics.median(samples),
        "p95_ms": ordered[min(len(ordered) - 1,
                              int((len(ordered) - 1) * 0.95))],
    }


def main() -> None:
    pygame.init()
    screen = pygame.display.set_mode((config.WINDOW_W, config.WINDOW_H))
    player = Player(1.0, 1.0)
    manager = build_manager(live=True)
    info = pygame.display.Info()
    print(f"Display: {info.current_w}x{info.current_h}")
    print(f"SDL video driver: {pygame.display.get_driver()}")
    print("ModernGL:", "available" if manager.gl_available else "unavailable")
    if manager.errors:
        for error in manager.errors:
            print("  shader:", error)

    try:
        for quality in (1, 2, 3):
            cpu = PostPipeline(*screen.get_size(), quality=quality)
            cpu_result = benchmark(cpu, screen, player)
            print(f"Q{quality} CPU/NumPy: {cpu_result}")

            if manager.gl_available:
                gpu = PostPipeline(*screen.get_size(), quality=quality)
                attached = gpu.attach_gl(manager)
                if attached:
                    gpu_result = benchmark(gpu, screen, player)
                    speedup = (cpu_result["avg_ms"] /
                               max(0.001, gpu_result["avg_ms"]))
                    print(f"Q{quality} ModernGL: {gpu_result} "
                          f"({speedup:.2f}x CPU throughput)")
                else:
                    print(f"Q{quality} ModernGL: attach failed; CPU fallback")
    finally:
        manager.release()
        pygame.quit()


if __name__ == "__main__":
    main()
