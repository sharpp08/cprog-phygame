"""Microbenchmark of current software-rendering hot spots at 1280x720.

Measures the CPU/Pygame work that dominates a frame: flashlight ray casting,
full-screen scaling, smooth scaling and blitting. Run headlessly with:

    python tools/bench_micro.py
"""
import os
import sys
import time

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pygame

from engine.flashlight import trace_flashlight_beam
from world.map_generator import build_world

pygame.init()
screen = pygame.display.set_mode((1280, 720))
surface = pygame.Surface((1280, 720), pygame.SRCALPHA)
surface.fill((40, 50, 45, 180))
small = pygame.Surface((320, 180), pygame.SRCALPHA)
world = build_world(1234)
origin = (float(world.start[0]), float(world.start[1]))
aim = (1.0, 0.35)


def bench(fn, n=120):
    for _ in range(20):  # warm-up
        fn()
    start = time.perf_counter()
    for _ in range(n):
        fn()
    return (time.perf_counter() - start) / n * 1000.0


print("flashlight 177 rays   : %.2f ms"
      % bench(lambda: trace_flashlight_beam(
          world, origin, aim, max_range=40.0, ray_count=177,
          half_spread=0.42)))
print("flashlight  81 rays   : %.2f ms"
      % bench(lambda: trace_flashlight_beam(
          world, origin, aim, max_range=40.0, ray_count=81,
          half_spread=0.42)))
print("transform.scale 1/4   : %.2f ms"
      % bench(lambda: pygame.transform.scale(surface, (320, 180))))
print("smoothscale 4x        : %.2f ms"
      % bench(lambda: pygame.transform.smoothscale(small, (1280, 720))))
print("full-screen blit      : %.2f ms"
      % bench(lambda: screen.blit(surface, (0, 0))))
