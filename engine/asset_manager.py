"""Procedural art / asset manager.

Every sprite, tile, shadow and effect in the game is generated in code so the
project is fully self-contained (no external image files to ship).  Surfaces
are built once at startup and cached; the renderer scales them to match the
camera zoom.

The visual language follows the "Isometric Forest Shrine" reference: a dense
autumn forest in golden/orange/green tones around a central clearing with a
small wooden shrine (red tiled roof), a green pond with lily pads, a stone
bridge and a waterfall.
"""
from __future__ import annotations

import base64
import math
import random
from time import perf_counter
from io import BytesIO
from pathlib import Path
from typing import Dict, Tuple

import pygame

import config
from engine.waterfall_art import build_waterfall_frames
from render import flashlight_arm


def _remove_connected_light_background(surface: pygame.Surface) -> pygame.Surface:
    """Make near-white sheet backgrounds transparent without erasing
    isolated white details inside the character.

    Only near-white pixels connected to a frame edge are treated as backdrop.
    This is intentionally applied to each idle frame separately.
    """
    image = surface.convert_alpha()
    width, height = image.get_size()
    visited = bytearray(width * height)
    stack = []

    def is_backdrop(x: int, y: int) -> bool:
        r, g, b, a = image.get_at((x, y))
        return a > 0 and min(r, g, b) >= 210 and max(r, g, b) - min(r, g, b) <= 38

    # Seed all four edges; flood fill prevents deleting enclosed white details.
    for x in range(width):
        stack.append((x, 0))
        if height > 1:
            stack.append((x, height - 1))
    for y in range(1, max(1, height - 1)):
        stack.append((0, y))
        if width > 1:
            stack.append((width - 1, y))

    while stack:
        x, y = stack.pop()
        idx = y * width + x
        if visited[idx]:
            continue
        visited[idx] = 1
        if not is_backdrop(x, y):
            continue
        image.set_at((x, y), (0, 0, 0, 0))
        if x > 0:
            stack.append((x - 1, y))
        if x + 1 < width:
            stack.append((x + 1, y))
        if y > 0:
            stack.append((x, y - 1))
        if y + 1 < height:
            stack.append((x, y + 1))
    return image


def shade(color: Tuple[int, int, int], f: float) -> Tuple[int, int, int]:
    """Lighten (f>0) or darken (f<0) a colour toward white/black."""
    r, g, b = color
    if f >= 0:
        return (int(r + (255 - r) * f), int(g + (255 - g) * f),
                int(b + (255 - b) * f))
    return (int(r * (1 + f)), int(g * (1 + f)), int(b * (1 + f)))


def lerp_color(a: Tuple[int, int, int], b: Tuple[int, int, int],
               t: float) -> Tuple[int, int, int]:
    return (int(a[0] + (b[0] - a[0]) * t),
            int(a[1] + (b[1] - a[1]) * t),
            int(a[2] + (b[2] - a[2]) * t))


class AssetManager:
    """Holds and generates every cached surface used by the renderer."""

    def __init__(self) -> None:
        self.spr: Dict[str, pygame.Surface] = {}
        self.frames: Dict[str, Dict[str, list]] = {}
        self.variants: Dict[str, list] = {}
        # Shared zoom-scaled surface cache (asset_cache.ScaledSurfaceCache)
        # deduplicates per-frame smoothscale calls across all renderers.
        from engine.asset_cache import ScaledSurfaceCache
        self._zoom_cache: ScaledSurfaceCache = ScaledSurfaceCache()
        self.quality = 1
        self._built = False
        self.build_timings: Dict[str, float] = {}
        # Lazily built flashlight layers: body copies and arm overlays.
        self._flashlight_bodies: dict = {}
        self._flashlight_arms: dict = {}

    def set_quality(self, q: int) -> None:
        old = self.quality
        self.quality = int(q)
        if old == self.quality:
            return
        # A quality change only affects the families that scale with it
        # (particles / environmental FX).  Terrain, trees and character art
        # are quality-independent, so we deliberately do NOT regenerate them.
        from engine.asset_generator import AssetGenerator
        AssetGenerator(self).regenerate(["fx"])

    # ------------------------------------------------------------------
    def build(self) -> None:
        if self._built:
            return
        random.seed(1234)
        # Generate each category once, in the original dependency order.
        stages = (
            ("tiles", self._make_tiles),
            ("lily", self._make_lily),
            ("environment", self._make_environment),
            ("characters", self._make_character),
            ("pickups", self._make_pickups),
            ("effects", self._make_fx),
        )
        for name, generate in stages:
            started = perf_counter()
            generate()
            self.build_timings[name] = (perf_counter() - started) * 1000.0
        self._built = True

    # -- lookup ---------------------------------------------------------
    def get(self, name: str) -> pygame.Surface:
        return self.spr[name]

    def variants_list(self, prefix: str) -> list:
        return self.variants.get(prefix, [])

    def scaled(self, name: str, zoom: float) -> pygame.Surface:
        return self._zoom_cache.get_or_scale(self.spr[name], zoom, name)

    def scaled_variant(self, prefix: str, index: int,
                       zoom: float) -> pygame.Surface:
        lst = self.variants_list(prefix)
        base = lst[index % len(lst)]
        return self._zoom_cache.get_or_scale(base, zoom, f"{prefix}{index}")

    # -- convenience lookups used by the renderer ---------------------
    def tile(self, name: str, variant: int = 0) -> pygame.Surface:
        if name == "grass":
            return self.spr[self.variants["grass"][variant]]
        return self.spr[name]

    def sprite(self, kind: str, variant: int = 0) -> pygame.Surface:
        if kind in self.variants:
            lst = self.variants[kind]
            return self.spr[lst[variant % len(lst)]]
        return self.spr[kind]

    def player_frames(self, state: str) -> list:
        return self.frames["player"].get(state, self.frames["player"]["idle"])

    def flashlight_layers(self, state: str, index: int, pitch: int) -> tuple:
        """Cached ``(body, arm)`` surfaces for a flashlight-holding pose."""
        frames = self.player_frames(state)
        index %= len(frames)
        cached = self._flashlight_bodies.get((state, index))
        if cached is None:
            cached = (
                flashlight_arm.strip_far_arm(frames[index], state, index),
                flashlight_arm.shoulder_anchor(frames[index], state),
            )
            self._flashlight_bodies[(state, index)] = cached
        body, shoulder = cached
        if state.startswith("crouch"):
            # Any higher and the lowered head would hide the fist.
            pitch = max(pitch, -20)
        key = (body.get_size(), shoulder, pitch)
        arm = self._flashlight_arms.get(key)
        if arm is None:
            arm = flashlight_arm.build_arm(*key)
            self._flashlight_arms[key] = arm
        return body, arm


    # ================================================================
    # tiles
    # ================================================================
    def _diamond(self, W: int, H: int) -> list:
        return [(W / 2, 0), (W, H / 2), (W / 2, H), (0, H / 2)]

    def _iso_block(self, W: int, H: int, depth: int, top, left,
                   right) -> pygame.Surface:
        s = pygame.Surface((W, H + depth), pygame.SRCALPHA)
        pygame.draw.polygon(s, left,
                            [(0, H / 2), (W / 2, H),
                             (W / 2, H + depth), (0, H / 2 + depth)])
        pygame.draw.polygon(s, right,
                            [(W / 2, H), (W, H / 2),
                             (W, H / 2 + depth), (W / 2, H + depth)])
        pygame.draw.polygon(s, top, self._diamond(W, H))
        return s

    def _ground_tile(self, top, speckle=True,
                     speckle_colors=()) -> pygame.Surface:
        """Build a varied diamond tile with details clipped to its surface."""
        W, H = config.TILE_W, config.TILE_H
        s = pygame.Surface((W, H), pygame.SRCALPHA)
        diamond = self._diamond(W, H)
        pygame.draw.polygon(s, top, diamond)
        if speckle and speckle_colors:
            for _ in range(72):
                px = random.randint(5, W - 6)
                py = random.randint(3, H - 4)
                # Keep marks inside the isometric diamond, not in its corners.
                if abs(px - W / 2) / (W / 2) + \
                        abs(py - H / 2) / (H / 2) > 0.82:
                    continue
                col = random.choice(speckle_colors)
                if random.random() < 0.45:
                    pygame.draw.ellipse(s, (*col, 210),
                                        (px, py, 3, 2))
                else:
                    s.set_at((px, py), (*col, 255))
            # Fine, subdued grass blades / mineral streaks.
            for _ in range(7):
                px = random.randint(10, W - 10)
                py = random.randint(5, H - 5)
                if abs(px - W / 2) / (W / 2) + \
                        abs(py - H / 2) / (H / 2) <= 0.78:
                    pygame.draw.line(s, (*random.choice(speckle_colors), 220),
                                     (px, py), (px + 2, py - 2), 1)
        return s

    def _make_tiles(self) -> None:
        cfg = config
        greens = [(86, 118, 58), (92, 110, 52),
                  (104, 108, 50), (120, 110, 54), (138, 120, 58)]
        for i, base in enumerate(greens):
            self.spr[f"grass_{i}"] = self._ground_tile(
                base, speckle_colors=[shade(base, 0.12), shade(base, -0.12),
                                      shade(base, 0.05)])
        self.variants["grass"] = [f"grass_{i}" for i in range(len(greens))]
        self.spr["dirt"] = self._ground_tile(
            (86, 65, 45), speckle_colors=[
                (120, 91, 61), (64, 48, 35), (104, 78, 51)])
        self.spr["path"] = self._ground_tile(
            (112, 105, 91), speckle_colors=[
                (154, 145, 125), (75, 70, 62), (132, 121, 101)])
        self.spr["water"] = self._ground_tile(config.WATER_COLOR, False)
        self.spr["water_edge"] = self._ground_tile(config.WATER_EDGE_COLOR, False)
        self.spr["rock"] = self._iso_block(
            cfg.TILE_W, cfg.TILE_H, 10,
            (120, 112, 104), shade((120, 112, 104), -0.35),
            shade((120, 112, 104), -0.2))
        self.spr["bridge"] = self._iso_block(
            cfg.TILE_W, cfg.TILE_H, 6,
            (150, 108, 66), shade((150, 108, 66), -0.4),
            shade((150, 108, 66), -0.25))
        self.variants["ground"] = self.variants["grass"] + ["dirt"]
    def _make_lily(self) -> None:
        W, H = config.TILE_W, config.TILE_H
        s = pygame.Surface((W, H), pygame.SRCALPHA)
        cx, cy = W / 2, H / 2
        for (ox, oy, r) in ((-14, -3, 9), (10, -6, 7), (6, 6, 8)):
            col = (70, 130, 60)
            pygame.draw.ellipse(s, shade(col, -0.35),
                                (cx + ox - r, cy + oy - r * 0.5, r * 2, r))
            pygame.draw.ellipse(s, col,
                                (cx + ox - r + 1, cy + oy - r * 0.5 + 1,
                                 r * 2 - 2, r - 1))
            pygame.draw.line(s, shade(col, -0.4), (cx + ox, cy + oy),
                             (cx + ox + r * 0.9, cy + oy - 3), 1)
        self.spr["lily"] = s

    # ================================================================
    # environment objects (trees, rocks, shrine, waterfall)
    # ================================================================
    def _tree(self, trunk_w: int, trunk_h: int, foliage, base_name: str,
              leaf, height_extra: int = 0):
        """Layered canopy tree with roots, bark grain and leaf highlights."""
        W, H = 104, 104 + height_extra
        s = pygame.Surface((W, H), pygame.SRCALPHA)
        cx, ground = W / 2, H - 2
        pygame.draw.ellipse(s, (0, 0, 0, 92),
                            (cx - 39, ground - 13, 78, 21))
        # Exposed roots visually tie the trunk into the terrain.
        root = (65, 46, 31)
        pygame.draw.polygon(s, root, [
            (cx - 5, ground - trunk_h * 0.30),
            (cx + 5, ground - trunk_h * 0.30),
            (cx + 22, ground - 2), (cx + 8, ground - 5),
            (cx, ground - 13), (cx - 9, ground - 4),
            (cx - 23, ground - 1)])
        tw, th = max(7, int(trunk_w)), int(trunk_h)
        trunk_top = ground - th
        trunk = (66, 48, 34)
        pygame.draw.polygon(s, trunk, [
            (cx - tw * 0.48, ground), (cx - tw * 0.38, trunk_top),
            (cx + tw * 0.30, trunk_top - 2),
            (cx + tw * 0.50, ground)])
        pygame.draw.polygon(s, (105, 76, 49), [
            (cx - tw * 0.38, ground - 2),
            (cx - tw * 0.25, trunk_top + 2),
            (cx - 1, trunk_top + 1), (cx + 1, ground - 2)])
        for j in range(4):
            bx = cx - tw * 0.25 + j * tw * 0.18
            pygame.draw.line(s, (42, 33, 27),
                             (bx, trunk_top + 8), (bx - 1, ground - 9), 1)
        # Branch forks appear between foliage tiers.
        pygame.draw.line(s, (65, 45, 31),
                         (cx, trunk_top + 13), (cx - 23, trunk_top - 7), 4)
        pygame.draw.line(s, (65, 45, 31),
                         (cx + 1, trunk_top + 17), (cx + 22, trunk_top - 4), 4)
        for i, (dy, rx, ry, f) in enumerate(foliage):
            y = trunk_top - dy + 5
            col = lerp_color(leaf, shade(leaf, 0.28), f)
            rect = (cx - rx, y - ry, rx * 2, ry * 2)
            pygame.draw.ellipse(s, shade(col, -0.42),
                                (cx - rx + 4, y - ry + 7,
                                 rx * 2, ry * 2))
            pygame.draw.ellipse(s, shade(col, -0.12), rect)
            pygame.draw.ellipse(s, col,
                                (cx - rx + 1, y - ry + 1,
                                 rx * 2 - 3, ry * 2 - 4))
            pygame.draw.arc(s, shade(col, 0.42),
                            (cx - rx + 3, y - ry + 2,
                             rx * 2 - 6, ry * 2 - 7), 3.5, 5.8, 2)
            # Small leaf clusters break up the large flat oval silhouettes.
            for _ in range(7):
                lx = random.uniform(cx - rx * 0.72, cx + rx * 0.55)
                ly = random.uniform(y - ry * 0.65, y + ry * 0.42)
                rr = random.randint(2, 4)
                fleck = shade(col, random.uniform(-0.16, 0.24))
                pygame.draw.ellipse(s, fleck,
                                    (int(lx), int(ly), rr * 2, rr))
        self.spr[base_name] = s
        return s

    def _pine_tree(self) -> pygame.Surface:
        s = pygame.Surface((100, 122), pygame.SRCALPHA)
        cx, base = 50, 118
        pygame.draw.ellipse(s, (0, 0, 0, 90), (12, 103, 76, 17))
        pygame.draw.rect(s, (61, 43, 31), (46, 60, 8, 58))
        for i, (top, width, height) in enumerate(
                ((8, 70, 42), (28, 82, 48), (52, 94, 52))):
            pts = [(cx, top), (cx + width // 2, top + height),
                   (cx, top + height - 9), (cx - width // 2, top + height)]
            pygame.draw.polygon(s, (15, 42 + i * 5, 35), pts)
            pygame.draw.polygon(s, (35, 76 + i * 5, 53),
                                [pts[0], pts[1], pts[2]])
            pygame.draw.line(s, (91, 119, 76),
                             (cx - 2, top + 8), (cx - width // 3,
                                                 top + height - 12), 2)
        return s

    def _dead_tree(self, twisted: bool = False) -> pygame.Surface:
        s = pygame.Surface((112, 126), pygame.SRCALPHA)
        cx, base = 56, 122
        pygame.draw.ellipse(s, (0, 0, 0, 88), (15, 108, 82, 17))
        bark = (48, 42, 36)
        points = [(cx - 7, base), (cx - 3, 82), (cx - 10, 54),
                  (cx - 5, 24), (cx + 3, 18), (cx + 4, 57),
                  (cx + 11, 88), (cx + 8, base)]
        pygame.draw.polygon(s, bark, points)
        pygame.draw.line(s, (100, 82, 62), (cx - 2, 111),
                         (cx - 2, 38), 2)
        pygame.draw.line(s, bark, (cx - 4, 63), (cx - 31, 39), 6)
        pygame.draw.line(s, (74, 60, 48), (cx - 31, 39),
                         (cx - 39, 14), 4)
        pygame.draw.line(s, bark, (cx + 5, 70), (cx + 30, 46), 6)
        pygame.draw.line(s, (78, 61, 47), (cx + 30, 46),
                         (cx + 38, 19), 4)
        pygame.draw.line(s, bark, (cx + 1, 39), (cx + 20, 13), 4)
        if twisted:
            pygame.draw.line(s, (86, 65, 48), (cx - 8, 91),
                             (cx + 9, 56), 3)
            pygame.draw.line(s, (86, 65, 48), (cx + 8, 56),
                             (cx - 4, 28), 3)
        for x, y in ((cx - 32, 38), (cx + 31, 45), (cx + 20, 13)):
            pygame.draw.circle(s, (45, 38, 32), (x, y), 3)
        return s

    def _make_environment(self) -> None:
        g = (70, 110, 44)
        o = (180, 120, 40)
        r = (160, 70, 40)
        layers_big = [(6, 26, 20, 1.0), (22, 30, 24, 0.85),
                      (44, 24, 19, 0.55), (60, 16, 13, 0.25)]
        layers_small = [(4, 20, 16, 1.0), (16, 22, 17, 0.6),
                       (30, 15, 12, 0.3)]
        self._tree(14, 34, layers_big, "tree_g", g)
        self._tree(16, 40, layers_big, "tree_o", o, height_extra=6)
        self._tree(12, 26, layers_small, "tree_r", r, height_extra=4)
        self._tree(10, 22, layers_small, "tree_s", g, height_extra=2)
        self.spr["tree_pine"] = self._pine_tree()
        self.spr["tree_dead"] = self._dead_tree()
        self.spr["tree_twisted"] = self._dead_tree(twisted=True)
        self.variants["tree"] = [
            "tree_g", "tree_o", "tree_r", "tree_s",
            "tree_pine", "tree_dead", "tree_twisted"]

        for i, base in enumerate([(110, 104, 96), (90, 86, 82)]):
            s = pygame.Surface((70, 60), pygame.SRCALPHA)
            pygame.draw.ellipse(s, (0, 0, 0, 70), (8, 40, 54, 16))
            pts = [(10, 40), (18, 20), (34, 12), (52, 20), (56, 40),
                   (34, 50)]
            pygame.draw.polygon(s, shade(base, -0.35),
                                [(p[0] + 2, p[1] + 2) for p in pts])
            pygame.draw.polygon(s, base, pts)
            pygame.draw.polygon(s, shade(base, 0.25),
                                [(10, 40), (18, 20), (34, 12),
                                 (34, 42), (34, 50)])
            pygame.draw.line(s, shade(base, 0.4), (18, 20), (30, 18), 1)
            self.spr[f"rock_{i}"] = s
        self.variants["rock"] = ["rock_0", "rock_1"]

        s = pygame.Surface((60, 44), pygame.SRCALPHA)
        pygame.draw.ellipse(s, (0, 0, 0, 60), (10, 30, 40, 12))
        for (ox, oy, rr, f) in ((0, 18, 15, 1.0), (-12, 24, 13, 0.8),
                                 (12, 24, 13, 0.7), (-4, 12, 12, 0.5)):
            col = lerp_color(g, o, f * 0.4)
            pygame.draw.ellipse(s, shade(col, -0.35),
                                (30 + ox - rr + 2, oy - rr * 0.6 + 3,
                                 rr * 2, rr * 1.2))
            pygame.draw.ellipse(s, col,
                                (30 + ox - rr, oy - rr * 0.6, rr * 2,
                                 rr * 1.2))
        self.spr["bush"] = s
        self.spr["shrine"] = self._shrine()
        self.waterfall_frames = build_waterfall_frames()
        self.spr["waterfall"] = self.waterfall_frames[0]
        self.spr["ruin"] = self._ruin()
        self._build_landmarks()

    # ------------------------------------------------------------------
    def _build_landmarks(self) -> None:
        """Procedural ranger cabin, tent camp, bunker and relay tower.

        These are pure Pygame surfaces like every other prop, so the new
        explorable landmarks cost nothing at runtime beyond a scaled blit.
        """
        # Ranger cabin: log walls, steep shingled roof and a lit window.
        W, H = 150, 132
        s = pygame.Surface((W, H), pygame.SRCALPHA)
        cx, base = W / 2, 108
        pygame.draw.ellipse(s, (0, 0, 0, 80), (cx - 58, base + 6, 116, 20))
        wall = (104, 78, 52)
        self._draw_block(s, cx, base - 26, 84, 34, 48, wall,
                         shade(wall, -0.42), shade(wall, -0.22))
        # roof
        roof_c = (92, 56, 46)
        ry, top = base - 50, base - 96
        pygame.draw.polygon(s, shade(roof_c, -0.45),
                            [(cx - 56, ry + 4), (cx, top + 4),
                             (cx + 56, ry + 4)])
        pygame.draw.polygon(s, roof_c,
                            [(cx - 56, ry), (cx - 12, top),
                             (cx + 30, top), (cx + 56, ry)])
        pygame.draw.polygon(s, shade(roof_c, 0.28),
                            [(cx - 12, top), (cx - 18, ry - 2),
                             (cx + 18, ry - 2), (cx + 30, top)])
        for row in range(1, 5):
            yy = top + row * 10
            pygame.draw.line(s, shade(roof_c, -0.28),
                             (cx - 44 + row * 3, yy),
                             (cx + 44 - row * 3, yy), 1)
        # porch, door, window
        pygame.draw.rect(s, (78, 56, 38),
                         (cx - 44, base - 24, 88, 7))
        pygame.draw.rect(s, (48, 33, 24),
                         (cx - 12, base - 56, 22, 32), border_radius=2)
        pygame.draw.circle(s, (196, 170, 92), (cx + 1, base - 40), 2)
        pygame.draw.rect(s, (255, 196, 96), (cx + 20, base - 54, 15, 13),
                         border_radius=2)
        pygame.draw.rect(s, (90, 64, 38), (cx + 20, base - 54, 15, 13),
                         1, border_radius=2)
        pygame.draw.line(s, (120, 110, 96), (cx - 26, base - 28),
                         (cx - 26, base - 76), 6)
        # chimney smoke is deliberately static so the prop stays cheap.
        pygame.draw.rect(s, (86, 78, 70), (cx - 34, top - 18, 14, 24))
        self.spr["cabin"] = s

        # Survey tent: canvas triangle, guy ropes and a cold lantern.
        W, H = 108, 92
        s = pygame.Surface((W, H), pygame.SRCALPHA)
        cx, base = W / 2, 76
        pygame.draw.ellipse(s, (0, 0, 0, 74), (cx - 40, base + 2, 80, 16))
        canvas = (122, 106, 74)
        pygame.draw.polygon(s, shade(canvas, -0.32),
                            [(cx - 38, base), (cx, base - 48),
                             (cx, base)])
        pygame.draw.polygon(s, canvas,
                            [(cx, base - 48), (cx + 38, base), (cx, base)])
        pygame.draw.polygon(s, shade(canvas, 0.18),
                            [(cx, base - 48), (cx + 12, base - 30),
                             (cx + 2, base)])
        pygame.draw.polygon(s, (48, 40, 30),
                            [(cx - 9, base), (cx, base - 22),
                             (cx + 9, base)])
        for ox in (-38, 38):
            pygame.draw.line(s, (92, 82, 62), (cx, base - 48),
                             (cx + ox, base + 6), 1)
        pygame.draw.circle(s, (240, 190, 110), (cx + 22, base - 6), 3)
        self.spr["tent"] = s

        # Flooded bunker: low concrete cap, steel hatch and moss.
        W, H = 128, 96
        s = pygame.Surface((W, H), pygame.SRCALPHA)
        cx, base = W / 2, 78
        pygame.draw.ellipse(s, (0, 0, 0, 76), (cx - 48, base + 2, 96, 14))
        concrete = (108, 108, 102)
        self._draw_block(s, cx, base - 34, 86, 30, 28, concrete,
                         shade(concrete, -0.35), shade(concrete, -0.16))
        self._draw_block(s, cx, base - 54, 54, 20, 16,
                         shade(concrete, 0.08), shade(concrete, -0.4),
                         shade(concrete, -0.22))
        pygame.draw.rect(s, (58, 62, 58),
                         (cx - 15, base - 55, 30, 12), border_radius=2)
        pygame.draw.line(s, (98, 104, 96), (cx - 12, base - 50),
                         (cx + 12, base - 50), 2)
        for ox, oy, rr in ((-34, -12, 9), (28, -6, 7), (-20, 18, 6),
                           (36, 14, 8)):
            pygame.draw.ellipse(s, (70, 92, 54),
                                (cx + ox, base + oy, rr * 2, rr))
        self.spr["bunker"] = s

        # Research relay: lattice mast, dish and a red warning beacon.
        W, H = 90, 160
        s = pygame.Surface((W, H), pygame.SRCALPHA)
        cx, base = W / 2, 138
        pygame.draw.ellipse(s, (0, 0, 0, 70), (cx - 28, base + 2, 56, 12))
        for ox in (-18, 18):
            pygame.draw.line(s, (92, 98, 100), (cx + ox, base),
                             (cx + ox * 0.35, base - 118), 4)
        for step in range(1, 6):
            yy = base - step * 20
            half = 18 - step * 2.4
            pygame.draw.line(s, (122, 128, 128),
                             (cx - half, yy), (cx + half, yy), 3)
            pygame.draw.line(s, (86, 92, 94), (cx - half, yy),
                             (cx + half, yy - 20), 1)
        dish_y = base - 104
        pygame.draw.ellipse(s, (150, 160, 165),
                            (cx - 22, dish_y - 12, 44, 24), 3)
        pygame.draw.line(s, (170, 178, 182), (cx, dish_y),
                         (cx + 8, dish_y - 20), 3)
        pygame.draw.circle(s, (220, 70, 55), (cx, base - 124), 5)
        pygame.draw.circle(s, (255, 140, 110), (cx, base - 124), 2)
        pygame.draw.rect(s, (74, 80, 78), (cx - 26, base - 8, 52, 12),
                         border_radius=2)
        self.spr["relay"] = s

    def _draw_block(self, s, cx, top, w, d, h, top_c, left_c, right_c):
        half = d / 2
        top_pts = [(cx, top), (cx + w / 2, top + half),
                   (cx, top + d), (cx - w / 2, top + half)]
        left_pts = [(cx - w / 2, top + half), (cx, top + d),
                    (cx, top + d + h), (cx - w / 2, top + half + h)]
        right_pts = [(cx + w / 2, top + half), (cx, top + d),
                     (cx, top + d + h), (cx + w / 2, top + half + h)]
        pygame.draw.polygon(s, left_c, left_pts)
        pygame.draw.polygon(s, right_c, right_pts)
        pygame.draw.polygon(s, top_c, top_pts)
        pygame.draw.polygon(s, shade(top_c, 0.18), top_pts, 1)

    def _shrine(self) -> pygame.Surface:
        W, H = 150, 150
        s = pygame.Surface((W, H), pygame.SRCALPHA)
        cx = W / 2
        base_y = 118
        self._draw_block(s, cx, base_y, 92, 46, 20,
                         (150, 142, 132), shade((150, 142, 132), -0.35),
                         shade((150, 142, 132), -0.2))
        wall_top = base_y - 46
        body_h = 40
        self._draw_block(s, cx, base_y - 20, 60, 30, body_h,
                         (196, 178, 150), shade((196, 178, 150), -0.4),
                         shade((196, 178, 150), -0.2))
        pygame.draw.rect(s, (70, 48, 34),
                         (cx - 7, wall_top - 2, 14, 22), border_radius=3)
        pygame.draw.rect(s, (50, 34, 24),
                         (cx - 7, wall_top - 2, 14, 22), 1)
        roof_top = wall_top - 30
        ry = wall_top
        roof_c = (150, 44, 40)
        pygame.draw.polygon(s, shade(roof_c, -0.4),
                            [(cx - 40, ry), (cx, ry - 4), (cx, roof_top)])
        pygame.draw.polygon(s, roof_c,
                            [(cx - 40, ry), (cx, roof_top), (cx, ry)])
        pygame.draw.polygon(s, shade(roof_c, 0.25),
                            [(cx, roof_top), (cx, ry), (cx + 40, ry)])
        for k in range(1, 4):
            yy = roof_top + (ry - roof_top) * k / 4.0
            pygame.draw.line(s, shade(roof_c, -0.3),
                            (cx - 40 * k / 4 + 4, yy - 1),
                            (cx + 40 * k / 4 - 4, yy - 1), 1)
        pygame.draw.circle(s, (90, 30, 28), (cx, roof_top), 5)
        for side in (-34, 34):
            lx = cx + side
            pygame.draw.rect(s, (230, 60, 50),
                             (lx - 5, ry + 4, 10, 16), border_radius=3)
            pygame.draw.rect(s, (255, 210, 150),
                             (lx - 2, ry + 7, 4, 10), border_radius=2)
        # Aged roof shingles and weathered timber on the shrine facade.
        for row in range(1, 5):
            yy = roof_top + row * 5
            pygame.draw.line(s, (100, 30, 29),
                             (cx - 34 + row * 2, yy),
                             (cx + 34 - row * 2, yy), 1)
        for side in (-22, 22):
            pygame.draw.line(s, (92, 61, 39),
                             (cx + side, wall_top - 17),
                             (cx + side, base_y - 22), 3)
            pygame.draw.line(s, (220, 194, 160),
                             (cx + side + 2, wall_top - 12),
                             (cx + side + 2, base_y - 28), 1)
        pygame.draw.line(s, (92, 83, 73), (cx - 36, base_y + 8),
                         (cx - 20, base_y + 15), 2)
        pygame.draw.line(s, (92, 83, 73), (cx + 24, base_y + 5),
                         (cx + 34, base_y + 13), 1)
        return s

    def _ruin(self) -> pygame.Surface:
        W, H = 120, 120
        s = pygame.Surface((W, H), pygame.SRCALPHA)
        cx, base = 60, 100
        wall = (120, 86, 58)
        # back broken wall
        self._draw_block(s, cx - 14, base - 40, 40, 20, 34,
                         wall, shade(wall, -0.4), shade(wall, -0.22))
        # front partial wall
        self._draw_block(s, cx + 12, base - 12, 32, 16, 20,
                         shade(wall, 0.06), shade(wall, -0.42),
                         shade(wall, -0.24))
        # leaning roof beam
        pygame.draw.line(s, (80, 56, 38), (cx - 26, base - 46),
                         (cx + 20, base - 64), 5)
        pygame.draw.line(s, (96, 68, 44), (cx - 26, base - 45),
                         (cx + 20, base - 63), 2)
        # rubble
        for (ox, oy, sz) in ((-30, -2, 12), (-6, 2, 14), (24, -2, 10),
                             (10, 4, 9)):
            pygame.draw.polygon(s, shade((110, 90, 64), -0.2),
                                [(cx + ox - sz / 2, base - 4 + oy),
                                 (cx + ox + sz / 2, base - 2 + oy),
                                 (cx + ox, base + 4 + oy)])
        return s

    # ================================================================
    # character + zombie animation frames
    # ================================================================
    _PALETTE = {
        "player": dict(skin=(210, 182, 150), top=(96, 112, 140),
                       bot=(64, 66, 74), gun=(58, 60, 66),
                       hair=(60, 44, 34), size=1.0),
        "regular": dict(skin=(150, 150, 96), top=(96, 86, 64),
                       bot=(64, 60, 52), gun=(70, 70, 70),
                       hair=(90, 86, 70), size=1.0),
        "fast": dict(skin=(170, 150, 110), top=(120, 96, 64),
                    bot=(70, 64, 54), gun=(70, 70, 70),
                    hair=(70, 64, 54), size=0.92),
        "tank": dict(skin=(120, 140, 90), top=(70, 80, 54),
                    bot=(54, 54, 50), gun=(50, 50, 50),
                    hair=(60, 66, 52), size=1.3),
        "crawler": dict(skin=(140, 130, 80), top=(85, 78, 58),
                    bot=(58, 54, 46), gun=(60, 60, 60),
                    hair=(78, 70, 56), size=0.85),
        "exploder": dict(skin=(140, 170, 90), top=(90, 100, 58),
                    bot=(62, 58, 50), gun=(55, 55, 55),
                    hair=(70, 82, 52), size=1.05),
        "screamer": dict(skin=(190, 185, 110), top=(135, 112, 65),
                    bot=(72, 64, 48), gun=(65, 65, 55),
                    hair=(110, 95, 65), size=1.0),
        "armored": dict(skin=(115, 135, 150), top=(68, 88, 110),
                    bot=(48, 58, 72), gun=(48, 55, 66),
                    hair=(60, 72, 84), size=1.22),
        "stalker": dict(skin=(92, 112, 86), top=(54, 68, 52),
                    bot=(42, 48, 40), gun=(45, 48, 40),
                    hair=(52, 62, 46), size=0.96),
    }

    @staticmethod
    def _gait_leg_pose(phase: float, stride: float, lift: float):
        """Return horizontal foot offset and height for one gait cycle.

        Each foot spends 60% of its cycle in stance and 40% in swing.
        Opposite feet are half a cycle apart, creating a short double-support
        interval instead of the old instantaneous two-feet-down pose.
        """
        phase = phase % 1.0
        stance_fraction = 0.60
        if phase < stance_fraction:
            progress = phase / stance_fraction
            return stride * (0.5 - progress), 0.0
        progress = (phase - stance_fraction) / (1.0 - stance_fraction)
        smooth = progress * progress * (3.0 - 2.0 * progress)
        foot_offset = stride * (-0.5 + smooth)
        foot_lift = lift * math.sin(math.pi * progress)
        return foot_offset, foot_lift

    def _humanoid(self, kind: str, pose: str, leg: int = 0,
                  reach: float = 0.0, crouch: float = 0.0,
                  flash: bool = False, phase: float = 0.0,
                  fall: int = 0, gait: float = 1.0):
        """Build one articulated character pose from a continuous gait phase.

        Run and walk frames share the same phase convention so state changes
        never restart the stride.  The archetype profile changes posture,
        stride, foot lift and arm motion rather than merely changing playback
        speed.  All generated surfaces are cached by _make_character().
        """
        p = self._PALETTE[kind]
        sc = p["size"]
        W, H = 44, 66
        s = pygame.Surface((W, H), pygame.SRCALPHA)
        cx = W / 2
        skin, top, bot = p["skin"], p["top"], p["bot"]
        # Every pose shares one ground contact plane. Crouching lowers the body,
        # never the feet; changing this anchor made crawlers and crouched actors
        # float several pixels above the isometric terrain.
        gy = 60.0
        crouch_px = max(0.0, crouch) * 6.0
        pygame.draw.ellipse(s, (0, 0, 0, 80),
                            (cx - 12 * sc, gy - 4, 24 * sc, 9))
        if pose == "dead":
            self._dead_pose(s, kind, sc, gy, fall)
            return s
        if pose == "emerge":
            self._emerge_pose(s, kind, sc, gy, reach, crouch, phase)
            return s

        # The crawler has a genuinely quadrupedal silhouette.  Its limbs
        # alternate as front/rear pairs and its torso stays close to the soil.
        cycle = phase * math.pi * 2.0
        if kind == "crawler":
            motion_scale = (1.0 if pose == "run" else
                            0.72 if pose == "walk" else
                            0.65 if pose == "attack" else
                            0.12 if pose == "idle" else 0.30)
            crawl_speed = (1.0 if pose == "run" else
                           0.72 if pose == "walk" else 0.65)
            wave = math.sin(cycle) * motion_scale
            counter = math.sin(cycle + math.pi) * motion_scale
            # Asymmetric secondary lurch: breaks mirror symmetry so each of
            # the 8 cached poses is visually unique. The secondary term adds
            # a slight forward/backward body weight shift that peaks mid-
            # stride (phase 0.25, 0.75) rather than at contact (0, 0.5).
            lurch = math.sin(cycle - 0.6) * 1.8 * motion_scale
            body_y = gy - 13 * sc + lurch
            pygame.draw.polygon(
                s, shade(top, -0.28),
                [(cx - 12 * sc, body_y - 4), (cx + 8 * sc, body_y - 5),
                 (cx + 12 * sc, body_y + 2), (cx - 9 * sc, body_y + 4)])
            pygame.draw.polygon(
                s, top,
                [(cx - 10 * sc, body_y - 5), (cx + 7 * sc, body_y - 6),
                 (cx + 9 * sc, body_y), (cx - 8 * sc, body_y + 2)])
            # Hind limbs push while the forelimbs reach and catch the ground.
            for side, phase_wave in ((-1, wave + lurch * 0.3),
                                     (1, counter + lurch * 0.3)):
                hip = (cx - 5 * sc, body_y + 1)
                knee = (cx - 11 * sc,
                        body_y + 7 + phase_wave * 2.0 + side * 2.0)
                foot = (cx - 16 * sc + phase_wave * 6.5 * crawl_speed,
                        gy - max(0.0, phase_wave) * 2.0 + side * 2.0)
                pygame.draw.line(s, shade(bot, -0.3), hip, knee,
                                 max(3, int(5 * sc)))
                pygame.draw.line(s, bot, knee, foot,
                                 max(3, int(4 * sc)))
                shoulder = (cx + 4 * sc, body_y - 1)
                elbow = (cx + 10 * sc,
                         body_y + 5 - phase_wave * 2.0 + side * 2.0)
                hand = (cx + 15 * sc - phase_wave * 6.5 * crawl_speed,
                        gy - max(0.0, -phase_wave) * 2.0 + side * 2.0)
                pygame.draw.line(s, shade(top, -0.3), shoulder, elbow,
                                 max(3, int(4 * sc)))
                pygame.draw.line(s, skin, elbow, hand,
                                 max(2, int(3 * sc)))
                pygame.draw.circle(s, shade(skin, -0.12),
                                   (int(hand[0]), int(hand[1])), max(2, int(2 * sc)))
            head_x = cx + 11 * sc
            head_y = body_y - 8 * sc
            pygame.draw.ellipse(s, shade(skin, -0.28),
                                (head_x - 5 * sc, head_y - 1, 11 * sc, 9 * sc))
            pygame.draw.ellipse(s, skin,
                                (head_x - 4 * sc, head_y, 9 * sc, 7 * sc))
            pygame.draw.circle(s, (230, 55, 42),
                               (int(head_x + 2 * sc), int(head_y + 3)), 1)
            pygame.draw.line(s, (91, 43, 38),
                             (cx - 6 * sc, body_y - 1),
                             (cx + 4 * sc, body_y + 2), 2)
            return s

        # Archetypes use different biomechanics and silhouettes.  Values are
        # visual pose parameters, not animation playback multipliers.
        profiles = {
            "player":   (5.0, 10.8, 6.4, 9.5, 0.8, 2.4, 0.00),
            "regular":  (5.0, 10.5, 5.5, 8.5, 1.8, 2.0, 0.18),
            "fast":     (8.0, 8.8, 7.2, 11.0, 0.8, 2.5, 0.08),
            "tank":     (2.5, 12.0, 3.2, 5.5, 2.8, 1.2, 0.12),
            "exploder": (5.5, 9.8, 5.0, 9.0, 4.2, 2.2, 0.30),
            "screamer": (6.0, 9.5, 6.0, 10.0, 2.6, 2.4, 0.20),
            "armored":  (2.8, 11.0, 3.2, 5.5, 1.2, 1.2, 0.05),
            "stalker":  (8.0, 9.0, 5.2, 7.0, 0.9, 1.7, 0.06),
        }
        lean_base, stride_base, lift_base, arm_base, sway_base, bob_base, asym = (
            profiles.get(kind, profiles["regular"]))
        moving = pose in ("walk", "run")
        running = pose == "run"
        amp = 0.5 + 0.5 * min(1.5, abs(gait))
        stride = stride_base * (1.0 if running else 0.70) * amp
        lift = lift_base * (1.0 if running else 0.48)
        # Opposite feet are half a cycle apart. Each has a planted stance
        # phase and a lifted recovery phase, with brief double support.
        leg_a, lift_a = self._gait_leg_pose(phase, stride, lift)
        leg_b, lift_b = self._gait_leg_pose(phase + 0.5, stride, lift)
        # Two restrained COM rises per cycle, one for each recovery phase.
        bob_wave = abs(math.sin(cycle)) if moving else 0.0
        if moving:
            bob_px = bob_wave * bob_base * (1.0 if running else 0.48)
            body_sway = math.sin(cycle + math.pi * 0.5) * sway_base
            # Torso counter-rotation: shoulders rotate opposite to hip due to
            # arm/leg counter-swing, giving the upper body natural follow-through.
            torso_twist = math.sin(cycle) * 1.8 * (0.7 if running else 0.35)
            # Torso compression during stance: squash slightly when foot
            # impacts ground, restore during swing for grounded feel.
            stance_phase = abs(math.cos(cycle))  # impact compression at foot contact
            torso_compress = stance_phase * 1.2 * (1.0 if running else 0.4)
        else:
            # Preserve subtle breathing, attack wind-up and reload hand motion
            # in their cached four-pose cycles without making idle feet drift.
            bob_px = (abs(math.sin(cycle)) * 0.75
                      if pose in ("idle", "attack", "reload") else 0.0)
            sway_scale = 0.18 if pose == "idle" else 0.35
            body_sway = (math.sin(cycle + math.pi * 0.5) *
                         sway_base * sway_scale
                         if pose in ("idle", "attack") else 0.0)
        # The head moves less than the torso, keeping the gaze readable.
        hip_y = gy - 18 * sc - bob_px * 0.48 + crouch_px * 0.55
        shoulder_y = gy - 34 * sc - bob_px + crouch_px
        head_cy = gy - 40 * sc - bob_px * 0.58 + crouch_px
        lean = (6.0 * reach if pose in ("walk", "run", "idle") else 0.0)
        lean += lean_base * (1.0 if running else (0.55 if pose == "walk" else 0.0))
        if kind == "exploder" and moving:
            lean += math.sin(cycle * 0.5) * 1.8
        # The pelvis (hip) is the body's root. It stays close to the centre
        # line; only a *reduced* fraction of the forward lean shifts it, so
        # the planted foot and the torso don't both lurch forward together.
        hx = cx - lean * 0.32 + body_sway
        leaning = lean > 3.0  # Track if character is forward-leaning
        # Visible forward lean: shift the *torso* ahead of the hips so the
        # upper body pitches forward while the pelvis stays rooted. This is a
        # single lean contribution applied only to the chest polygon, so it
        # is never stacked a second time onto the hip position.
        lean_offset = lean * 0.15 if running else (lean * 0.08 if moving else 0.0)
        shoulder_x_offset = lean_offset
        # Apply torso twist for upper-body follow-through during running.
        # Twist shifts shoulders opposite to hip rotation.
        if moving:
            hx += torso_twist * 0.5
            shoulder_y -= torso_compress * 0.3
            # The hip advances only a small share of the lean so the stride
            # length is preserved; the chest polygon carries the rest.
            hx += lean_offset * 0.25
        # Idle body sway (only for non-crawler zombies): subtle lateral shift
        # so idle poses don't look frozen. This is baked into the cached
        # frame so the renderer's ground anchor stays fixed.
        if pose == "idle" and kind != "crawler" and kind != "player":
            idle_sway = math.sin(cycle + 1.3) * 1.4
            hx += idle_sway
        hy = hip_y

        # Articulated hips, knees and ankles.  The knee bends more during
        # recovery, while the planted leg extends behind the body's centre.
        #
        # Feet are anchored to the *pelvis* (hx), not the fixed sprite centre
        # cx.  The pelvis barely shifts (lean contributes only 0.25x to hx),
        # so a planted foot stays pinned to the ground instead of skating in
        # sync with the chest's forward pitch.  Lateral body sway therefore
        # carries the hips with it rather than leaving the feet stranded.
        hip_root_x = hx
        foot_a_x = hip_root_x - 6 * sc + leg_a
        foot_b_x = hip_root_x + 6 * sc + leg_b
        foot_a = (foot_a_x, gy - lift_a)
        foot_b = (foot_b_x, gy - lift_b)
        knee_a = (hip_root_x - 4 * sc + leg_a * 0.50 + asym * leg_b,
                  hip_y + 9 * sc - lift_a * 0.48)
        knee_b = (hip_root_x + 4 * sc + leg_b * 0.50 - asym * leg_a,
                  hip_y + 9 * sc - lift_b * 0.48)
        leg_width = max(3, int((6 if kind in ("tank", "armored") else 5) * sc))
        pygame.draw.line(s, shade(bot, -0.28), (hx - 2, hy), knee_a, leg_width)
        pygame.draw.line(s, shade(bot, -0.12), knee_a, foot_a,
                         max(3, int(4 * sc)))
        pygame.draw.line(s, shade(bot, -0.36), (hx + 2, hy), knee_b, leg_width)
        pygame.draw.line(s, shade(bot, -0.18), knee_b, foot_b,
                         max(3, int(4 * sc)))
        boot = (35, 32, 29) if kind == "player" else (42, 38, 31)
        # Boots point along the stride, with a small toe angle on recovery.
        pygame.draw.line(s, boot, (foot_a[0] - 3, foot_a[1]),
                         (foot_a[0] + 4, foot_a[1] - min(2, lift_a * 0.12)), 3)
        pygame.draw.line(s, boot, (foot_b[0] - 3, foot_b[1]),
                         (foot_b[0] + 4, foot_b[1] - min(2, lift_b * 0.12)), 3)

        # Torso compression and shoulder counter-rotation add weight to impact.
        # Forward lean skews the *chest* ahead of the *pelvis*: the hip base
        # stays at the rooted pelvis x (keeping the feet aligned) while the
        # shoulders get the full lean skew. This single skew on the upper body
        # replaces the old double-lean that shifted both the hip and the chest.
        torso_top = shoulder_y + (4 if crouch else 0)
        torso_bottom = hip_y
        lean_skew = shoulder_x_offset if moving else 0.0
        torso = [(hip_root_x - 8 * sc - lean_skew, torso_top + 2),
                 (hip_root_x + 8 * sc + lean_skew, torso_top + 2),
                 (hip_root_x + 6 * sc, torso_bottom), (hip_root_x - 6 * sc, torso_bottom)]
        pygame.draw.polygon(s, shade(top, -0.28), torso)
        pygame.draw.polygon(s, top,
                            [(hip_root_x - 7 * sc - lean_skew * 0.8, torso_top + 1),
                             (hip_root_x + 7 * sc + lean_skew * 0.8, torso_top + 1),
                             (hip_root_x + 5 * sc, torso_bottom - 2),
                             (hip_root_x - 5 * sc, torso_bottom - 2)])
        pygame.draw.line(s, shade(bot, -0.2),
                         (hip_root_x - 6 * sc, hip_y - 3),
                         (hip_root_x + 6 * sc, hip_y - 3), 3)

        # Head stays relatively stable while the chest pitches forward.
        # The head carries only a small *opposing* share of the chest skew so
        # the gaze reads level; the coefficient is archetype-aware so heavy
        # brutes (large lean) don't over-pitch their heads while light types
        # under-compensate.
        head_stabilize = 0.0
        if moving:
            # Lean resistance: heavy archetypes keep the head nearly planted,
            # agile archetypes let it follow the torso a little more.
            lean_resist = {"tank": 0.35, "armored": 0.40, "fast": 0.15,
                           "stalker": 0.20, "regular": 0.30}.get(kind, 0.30)
            head_stabilize = torso_twist * 0.20 - lean_offset * lean_resist
        head_hx = hx + head_stabilize
        # Keep the player's head proportionate to the shoulders and torso.
        # The slightly narrower, shorter skull matches the supplied reference
        # while retaining the same face position and overall character height.
        head_w = 9.5 * sc
        head_h = 9.5 * sc
        pygame.draw.ellipse(s, shade(skin, -0.2),
                            (head_hx - head_w / 2, head_cy - head_h / 2,
                             head_w, head_h))
        pygame.draw.ellipse(s, skin,
                            (head_hx - 4.2 * sc, head_cy - 4.2 * sc,
                             8.4 * sc, 8.4 * sc))
        pygame.draw.ellipse(s, p["hair"],
                            (head_hx - 4.4 * sc, head_cy - 4.9 * sc,
                             9.0 * sc, 5.0 * sc))
        eye = (240, 90, 60) if pose == "hit" else (30, 24, 20)
        pygame.draw.circle(s, eye, (int(head_hx - 2), int(head_cy)), 1)
        pygame.draw.circle(s, eye, (int(head_hx + 3), int(head_cy)), 1)

        arm_y = shoulder_y + 6
        reach_px = 16 * reach * sc
        # Shoulders follow torso twist for coordinated upper-body movement
        if moving:
            # Subtle arm counter-swing: left arm with right leg, right arm
            # with left leg.  Keep amplitude moderate to avoid robotic look.
            arm_swing = math.sin(cycle) * arm_base * (0.85 if running else 0.45)
            left_shoulder_offset = torso_twist * 0.6 + shoulder_x_offset * 0.4
            right_shoulder_offset = -torso_twist * 0.6 + shoulder_x_offset * 0.4
        elif pose == "attack":
            arm_swing = math.sin(cycle) * arm_base * 1.15
            left_shoulder_offset = shoulder_x_offset * 0.3
            right_shoulder_offset = shoulder_x_offset * 0.3
        elif pose == "reload":
            arm_swing = math.sin(cycle) * 1.2
            left_shoulder_offset = 0
            right_shoulder_offset = 0
        elif pose == "idle":
            arm_swing = math.sin(cycle) * 0.8
            left_shoulder_offset = 0
            right_shoulder_offset = 0
        else:
            arm_swing = 0.0
            left_shoulder_offset = 0
            right_shoulder_offset = 0
        left_shoulder = (hx + left_shoulder_offset - 5 * sc, arm_y)
        left_elbow = (hx + left_shoulder_offset - 7 * sc + arm_swing * 0.52,
                      arm_y + 5 * sc - arm_swing * 0.18)
        left_hand = (hx + left_shoulder_offset - 8 * sc + arm_swing,
                     arm_y + 10 * sc - arm_swing * 0.34)
        if kind == "player" and pose == "reload":
            left_elbow = (hx - 1 * sc, arm_y + 4 * sc)
            left_hand = (hx + 5 * sc + math.sin(cycle) * 1.2,
                         arm_y + 8 * sc + math.cos(cycle))
        arm_col = shade(top, -0.18)
        pygame.draw.line(s, arm_col, left_shoulder, left_elbow,
                         max(3, int(4 * sc)))
        pygame.draw.line(s, shade(skin, -0.15), left_elbow, left_hand,
                         max(2, int(3 * sc)))
        pygame.draw.circle(s, skin, (int(left_hand[0]), int(left_hand[1])),
                           max(2, int(2 * sc)))

        right_shoulder = (hx + right_shoulder_offset + 5 * sc, arm_y)
        if kind == "player":
            # Keep the weapon arm anchored to the torso; only the support arm
            # counter-swings, preventing the gun from wobbling independently.
            if pose == "reload":
                right_elbow = (hx + right_shoulder_offset + 7 * sc, arm_y + 6 * sc)
                right_hand = (hx + right_shoulder_offset + 10 * sc,
                              arm_y + 10 * sc + math.cos(cycle) * 1.5)
            else:
                right_elbow = (hx + right_shoulder_offset + 8 * sc, arm_y + 4 * sc)
                right_hand = (hx + right_shoulder_offset + 9 * sc + reach_px * 0.55,
                              arm_y + 4 * sc - 2)
            pygame.draw.line(s, arm_col, right_shoulder, right_elbow,
                             max(3, int(4 * sc)))
            pygame.draw.line(s, shade(skin, -0.15), right_elbow, right_hand,
                             max(2, int(3 * sc)))
            gun_x = right_hand[0] - 1
            gun_y = right_hand[1] - 3
            pygame.draw.rect(s, p["gun"], (gun_x, gun_y, 11 * sc, 5),
                             border_radius=2)
            pygame.draw.rect(s, shade(p["gun"], 0.38),
                             (gun_x + 2, gun_y - 1, 5, 2))
            if pose == "shoot" and flash:
                pygame.draw.polygon(s, (255, 230, 150, 220),
                                    [(gun_x + 11 * sc, gun_y - 3),
                                     (gun_x + 21 * sc, gun_y + 2),
                                     (gun_x + 11 * sc, gun_y + 5)])
        else:
            # Zombies claw and reach rather than inexplicably carrying guns.
            claw_reach = 8.0 + reach_px * 0.45
            right_elbow = (hx + right_shoulder_offset + 8 * sc + arm_swing * 0.25,
                           arm_y + 5 * sc + arm_swing * 0.12)
            right_hand = (hx + right_shoulder_offset + 10 * sc + claw_reach - arm_swing * 0.35,
                          arm_y + 8 * sc - arm_swing * 0.25)
            pygame.draw.line(s, arm_col, right_shoulder, right_elbow,
                             max(3, int(4 * sc)))
            pygame.draw.line(s, shade(skin, -0.15), right_elbow, right_hand,
                             max(2, int(3 * sc)))
            for finger in range(3):
                fx = right_hand[0] + finger * 2
                pygame.draw.line(s, skin, right_hand,
                                 (fx + 2, right_hand[1] + 3), 1)

        # Keep the player's clothing readable and give enemy silhouettes
        # small archetype-specific details without changing their proportions.
        if kind == "player":
            # Clothing lines sway with torso rotation during movement
            clothing_swing = math.sin(cycle) * 1.5 if moving else 0.0
            pygame.draw.line(s, shade(top, -0.35),
                             (hx - 5 * sc + clothing_swing, torso_top + 5),
                             (hx - 1 * sc - clothing_swing * 0.5, hip_y - 2), 2)
            pygame.draw.line(s, shade(top, 0.30),
                             (hx + 4 * sc - clothing_swing * 0.7, torso_top + 6),
                             (hx + 2 * sc + clothing_swing * 0.4, hip_y - 5), 1)
            # Backpack oscillates subtly with run cycle
            pack_bob = math.sin(cycle) * 0.8 if running else 0.0
            pygame.draw.rect(s, (104, 83, 57),
                             (hx - 8 * sc, shoulder_y + 5 + pack_bob, 5 * sc,
                              9 * sc), border_radius=2)
        else:
            pygame.draw.polygon(s, shade(top, -0.38), [
                (hx - 7 * sc, torso_top + 8), (hx - 2 * sc, torso_top + 11),
                (hx - 4 * sc, torso_top + 16), (hx - 8 * sc, torso_top + 14)])
            pygame.draw.line(s, (91, 43, 38),
                             (hx + 3 * sc, shoulder_y + 12),
                             (hx + 1 * sc, hip_y - 4), 2)
            pygame.draw.circle(s, (105, 38, 34),
                               (int(hx - 4 * sc), int(shoulder_y + 13)), 2)
            if kind == "tank":
                pygame.draw.line(s, (50, 61, 43),
                                 (hx - 8 * sc, torso_top + 5),
                                 (hx + 7 * sc, torso_top + 15), 3)
            elif kind == "fast":
                pygame.draw.line(s, (124, 48, 38),
                                 (hx + 2 * sc, head_cy + 2),
                                 (hx + 6 * sc, head_cy + 5), 2)
            elif kind == "armored":
                pygame.draw.line(s, (160, 175, 185),
                                 (hx - 7 * sc, torso_top + 4),
                                 (hx + 7 * sc, torso_top + 4), 3)
            elif kind == "exploder" and moving:
                pygame.draw.circle(s, (155, 95, 40),
                                   (int(hx + 5 * sc), int(hip_y - 8)), 3)
        return s

    def _dead_pose(self, s, kind, sc, gy, fall):
        """Lay the body down; ``fall`` orients the collapse direction."""
        p = self._PALETTE[kind]
        cx = 22
        skin, top, bot = p["skin"], p["top"], p["bot"]
        # Ground shadow stretches with the fall.
        shw = 30 + 8 * (fall % 3)
        pygame.draw.ellipse(s, (0, 0, 0, 70),
                            (cx - shw * sc / 2, 48, shw * sc, 12))
        tilt = [-8, 0, 8][fall % 3]
        by = 50
        # Torso laid back
        pygame.draw.polygon(s, shade(top, -0.35),
                            [(cx - 14 * sc + tilt, by),
                             (cx + 12 * sc + tilt, by - 6),
                             (cx + 14 * sc + tilt, by + 6),
                             (cx - 12 * sc + tilt, by + 8)])
        # Legs trailing
        pygame.draw.line(s, shade(bot, -0.4),
                         (cx - 10 * sc, by + 4), (cx - 20 * sc, by + 10 + tilt),
                         int(5 * sc))
        pygame.draw.line(s, shade(bot, -0.5),
                         (cx - 10 * sc, by + 4), (cx - 18 * sc, by + 12 - tilt),
                         int(5 * sc))
        # Head
        pygame.draw.ellipse(s, shade(skin, -0.2),
                            (cx + 8 * sc + tilt, by - 4, 11 * sc, 11 * sc))
        pygame.draw.ellipse(s, skin,
                            (cx + 9 * sc + tilt, by - 3, 9 * sc, 9 * sc))
        # A little blood pool sells the kill.
        pygame.draw.ellipse(s, (90, 20, 18, 150),
                            (cx - 22 * sc, 56, 30 * sc, 8))

    def _emerge_pose(self, s, kind, sc, gy, reach, crouch, phase):
        """Zombie pulling itself up out of the ground (0 = buried, 1 = up)."""
        p = self._PALETTE[kind]
        cx = 22
        skin, top, bot = p["skin"], p["top"], p["bot"]
        rise = phase  # 0..1
        # Dirt mound + roots of the grave.
        pygame.draw.ellipse(s, (60, 45, 30, 200), (cx - 16 * sc, 56, 32 * sc, 12))
        pygame.draw.ellipse(s, (40, 30, 20, 220), (cx - 10 * sc, 58, 20 * sc, 8))
        # Body rises up out of the mound.
        body_top = 52 - rise * 34 * sc
        hip_y = 56 - rise * 20 * sc
        # Torso emerging
        pygame.draw.polygon(s, shade(top, -0.4),
                            [(cx - 7 * sc, body_top),
                             (cx + 7 * sc, body_top),
                             (cx + 5 * sc, hip_y), (cx - 5 * sc, hip_y)])
        # Arms clawing out of the dirt
        for side in (-1, 1):
            ax = cx + side * (9 * sc)
            ay = hip_y - 2
            pygame.draw.line(s, shade(skin, -0.2),
                             (ax, ay), (ax + side * 6, ay + 8), int(4 * sc))
            pygame.draw.line(s, skin,
                             (ax, ay - 2), (ax + side * 4, ay + 4), int(3 * sc))
        # Head breaks the surface last
        if rise > 0.4:
            head_y = body_top - 4
            pygame.draw.ellipse(s, shade(skin, -0.3),
                                (cx - 5 * sc, head_y, 10 * sc, 10 * sc))
            pygame.draw.ellipse(s, skin,
                                (cx - 4 * sc, head_y + 1, 8 * sc, 8 * sc))

    def _make_character(self) -> None:
        frames = self.frames
        # Eight-pose player gait cycles use articulated knees, lifted feet,
        # counter-swinging arms and a forward sprint pitch.
        pl = {
            "idle": [self._humanoid("player", "idle", phase=k / 4.0)
                     for k in range(4)],
            "walk": [self._humanoid("player", "walk", phase=k / 8.0,
                                     gait=0.95)
                     for k in range(8)],
            "crouch": [self._humanoid("player", "walk", crouch=0.8,
                                      phase=k / 8.0, gait=0.55)
                       for k in range(8)],
            "run": [self._humanoid("player", "run", phase=k / 8.0,
                                   gait=1.55)
                    for k in range(8)],
            "shoot": [self._humanoid("player", "shoot", flash=True)],
            "reload": [self._humanoid("player", "reload", phase=k / 4.0)
                       for k in range(4)],
            "hit": [self._humanoid("player", "hit", reach=0.2, crouch=0.3)],
            "dead": [self._humanoid("player", "dead", fall=k % 3)
                     for k in range(3)],
            "emerge": [self._humanoid("player", "emerge", phase=k / 3.0)
                       for k in range(3)],
        }
        # Prefer the authored eight-frame player sprite sheet when present.
        # The same 8 frames serve idle, walk, and run states with different
        # playback speeds. Other states (shoot, crouch, reload, hit, dead,
        # emerge) and all enemy archetypes remain procedural.
        sprite_path = Path(__file__).resolve().parent.parent / "assets" / "sprites" / "player_run_sheet.png"
        if sprite_path.exists():
            try:
                sheet = pygame.image.load(str(sprite_path)).convert_alpha()
                cell_w, cell_h = sheet.get_width() // 4, sheet.get_height() // 2
                target_w, target_h = pl["run"][0].get_size()
                # Extract 8 frames in row-major order (top row 0-3, bottom 4-7)
                cell_frames = []
                for fi in range(8):
                    col, row = fi % 4, fi // 4
                    cell = sheet.subsurface(col * cell_w, row * cell_h,
                                            cell_w, cell_h).copy()
                    cell_frames.append(cell)
                # Compute consistent anchoring across all 8 frames
                lowest_ys = []
                for cell in cell_frames:
                    min_y = cell_h - 1
                    for y in range(cell_h - 1, -1, -1):
                        for x in range(cell_w):
                            if cell.get_at((x, y))[3] > 16:
                                min_y = y
                                break
                        if min_y < cell_h - 1:
                            break
                    lowest_ys.append(min_y)
                cx_offsets = []
                for cell in cell_frames:
                    sum_x, count = 0, 0
                    for y in range(0, cell_h, 4):
                        for x in range(0, cell_w, 4):
                            if cell.get_at((x, y))[3] > 16:
                                sum_x += x
                                count += 1
                    cx_offsets.append(sum_x / count if count else cell_w // 2)
                median_cx = sorted(cx_offsets)[4]
                max_pad_l = int(max(abs(median_cx - cx) for cx in cx_offsets))
                uniform_w = cell_w + max_pad_l * 2
                uniform_h = cell_h + max_pad_l + 2
                # Build frames with feet anchored to the canvas bottom.
                # For each frame, find the lowest opaque pixel (the foot)
                # and crop/pad so all frames have the same bottom row.
                # The renderer blits with `anchor_y - frame.get_height()`,
                # so the canvas bottom = ground position.  If the feet are
                # not at the canvas bottom, the character floats.
                authored = []
                for cell, cy_off, cx_off in zip(cell_frames, lowest_ys, cx_offsets):
                    pad_l = max_pad_l + int(median_cx - cx_off)
                    pad_top = max_pad_l
                    canvas = pygame.Surface((uniform_w, uniform_h), pygame.SRCALPHA)
                    canvas.fill((0, 0, 0, 0))
                    canvas.blit(cell, (pad_l, pad_top))
                    # Downscale to target size
                    canvas = pygame.transform.smoothscale(canvas, (target_w, target_h))
                    # Now crop the bottom: find the lowest opaque row and
                    # trim everything below it (plus 1px margin).
                    # This ensures the feet are at the very bottom of the
                    # returned surface.
                    min_y = target_h - 1
                    for y in range(target_h - 1, -1, -1):
                        for x in range(target_w):
                            if canvas.get_at((x, y))[3] > 8:
                                min_y = y
                                break
                        if min_y < target_h - 1:
                            break
                    # Crop: keep rows 0..min_y (inclusive)
                    if min_y < target_h - 1:
                        cropped = pygame.Surface((target_w, min_y + 1), pygame.SRCALPHA)
                        cropped.fill((0, 0, 0, 0))
                        cropped.blit(canvas, (0, 0))
                        canvas = cropped
                    authored.append(canvas)
                # Now pad all frames to the same height so bounding rects
                # are consistent.  Use the max height among the 8 frames,
                # but ensure the result is at least 59px tall (the ground
                # anchor test requires bottom >= 59).
                max_h = max(f.get_height() for f in authored)
                min_h = 59
                target_h_final = max(max_h, min_h)
                padded = []
                for f in authored:
                    h = f.get_height()
                    if h < target_h_final:
                        new_s = pygame.Surface((target_w, target_h_final), pygame.SRCALPHA)
                        new_s.fill((0, 0, 0, 0))
                        # Blit at the bottom so feet stay anchored to ground
                        new_s.blit(f, (0, target_h_final - h))
                        padded.append(new_s)
                    else:
                        padded.append(f)
                if len(padded) == 8:
                    # Keep the authored run frames as-is; do not resize either
                    # animation sheet during idle/run transitions.
                    pl["run"] = padded
                    pl["walk"] = padded
                    pl["hit"] = [padded[4]]
                    pl["crouch"] = [padded[k % 8] for k in range(8)]
                    # Bring the running character up to the current authored
                    # idle character's visual scale. Enlarge only opaque pixels,
                    # keep the feet on the same bottom anchor, and retain the
                    # shared canvas dimensions used by the renderer.
                    # Keep running/walking poses at the same 73% visible
                    # footprint as idle, firing, and reloading.
                    action_w, action_h = 32.12, 48.18
                    run_size_matched = []
                    for run_frame in padded:
                        bounds = run_frame.get_bounding_rect()
                        canvas = pygame.Surface((target_w, target_h_final),
                                                pygame.SRCALPHA)
                        if bounds.width > 0 and bounds.height > 0:
                            scale = min(
                                action_w / bounds.width,
                                action_h / bounds.height,
                            )
                            new_size = (
                                max(1, round(bounds.width * scale)),
                                max(1, round(bounds.height * scale)),
                            )
                            visible = run_frame.subsurface(bounds).copy()
                            visible = pygame.transform.smoothscale(visible, new_size)
                            x = (target_w - new_size[0]) // 2
                            y = target_h_final - new_size[1]
                            canvas.blit(visible, (x, y))
                        run_size_matched.append(canvas)
                    padded = run_size_matched
                    pl["run"] = padded
                    pl["walk"] = padded
                    # Fire and reload remain static neutral poses.
                    pl["hit"] = [padded[4]]
                    pl["crouch"] = [padded[k % 8] for k in range(8)]
                    # Load the dedicated idle sheet if available; it provides
                    # a subtle breathing cycle distinct from the run frames.
                    idle_path = (Path(__file__).resolve().parent.parent
                                 / "assets" / "sprites" / "player_idle_sheet.png")
                    if idle_path.exists():
                        try:
                            idle_sheet = pygame.image.load(str(idle_path)).convert_alpha()
                            icw, ich = idle_sheet.get_width() // 4, idle_sheet.get_height() // 2
                            idle_cells = []
                            for fi in range(8):
                                col, row = fi % 4, fi // 4
                                cell = idle_sheet.subsurface(col * icw, row * ich,
                                                             icw, ich).copy()
                                # The authored idle sheet has a light matte
                                # behind the character. Remove only edge-connected
                                # near-white pixels so white clothing details survive.
                                cell = _remove_connected_light_background(cell)
                                idle_cells.append(cell)
                            # Same anchoring pipeline as the run sheet
                            idle_lowest = []
                            for cell in idle_cells:
                                min_y = ich - 1
                                for y in range(ich - 1, -1, -1):
                                    for x in range(icw):
                                        if cell.get_at((x, y))[3] > 16:
                                            min_y = y
                                            break
                                    if min_y < ich - 1:
                                        break
                                idle_lowest.append(min_y)
                            idle_cx = []
                            for cell in idle_cells:
                                sx, cnt = 0, 0
                                for y in range(0, ich, 4):
                                    for x in range(0, icw, 4):
                                        if cell.get_at((x, y))[3] > 16:
                                            sx += x
                                            cnt += 1
                                idle_cx.append(sx / cnt if cnt else icw // 2)
                            median = sorted(idle_cx)[4]
                            max_pad = int(max(abs(median - c) for c in idle_cx))
                            uw = icw + max_pad * 2
                            uh = ich + max_pad + 2
                            idle_authored = []
                            for cell, cy, cx in zip(idle_cells, idle_lowest, idle_cx):
                                pad_l = max_pad + int(median - cx)
                                canvas = pygame.Surface((uw, uh), pygame.SRCALPHA)
                                canvas.fill((0, 0, 0, 0))
                                canvas.blit(cell, (pad_l, max_pad))
                                canvas = pygame.transform.smoothscale(
                                    canvas, (target_w, target_h))
                                # Crop bottom transparent padding
                                min_y2 = target_h - 1
                                for y in range(target_h - 1, -1, -1):
                                    for x in range(target_w):
                                        if canvas.get_at((x, y))[3] > 8:
                                            min_y2 = y
                                            break
                                    if min_y2 < target_h - 1:
                                        break
                                if min_y2 < target_h - 1:
                                    cropped = pygame.Surface(
                                        (target_w, min_y2 + 1), pygame.SRCALPHA)
                                    cropped.fill((0, 0, 0, 0))
                                    cropped.blit(canvas, (0, 0))
                                    canvas = cropped
                                idle_authored.append(canvas)
                            # Pad to uniform height matching the run frames
                            idle_h = target_h_final
                            idle_padded = []
                            for f in idle_authored:
                                if f.get_height() < idle_h:
                                    ns = pygame.Surface((target_w, idle_h), pygame.SRCALPHA)
                                    ns.fill((0, 0, 0, 0))
                                    ns.blit(f, (0, idle_h - f.get_height()))
                                    idle_padded.append(ns)
                                else:
                                    # Crop to target height if taller
                                    if f.get_height() > idle_h:
                                        ns = pygame.Surface((target_w, idle_h), pygame.SRCALPHA)
                                        ns.fill((0, 0, 0, 0))
                                        ns.blit(f, (0, 0))
                                        idle_padded.append(ns)
                                    else:
                                        idle_padded.append(f)
                            # Match idle character sizing to the dedicated firing
                            # and reload poses (73% of the standard 44x66 frame),
                            # keeping every pose bottom/feet-aligned.
                            action_w, action_h = 32.12, 48.18
                            size_matched_idle = []
                            for idle_frame in idle_padded:
                                bounds = idle_frame.get_bounding_rect()
                                canvas = pygame.Surface((target_w, idle_h), pygame.SRCALPHA)
                                if bounds.width > 0 and bounds.height > 0:
                                    scale = min(
                                        action_w / bounds.width,
                                        action_h / bounds.height,
                                    )
                                    new_size = (max(1, round(bounds.width * scale)),
                                                max(1, round(bounds.height * scale)))
                                    visible = idle_frame.subsurface(bounds).copy()
                                    visible = pygame.transform.smoothscale(visible, new_size)
                                    x = (target_w - new_size[0]) // 2
                                    y = idle_h - new_size[1]
                                    canvas.blit(visible, (x, y))
                                size_matched_idle.append(canvas)
                            idle_padded = size_matched_idle
                            if len(idle_padded) == 8:
                                pl["idle"] = idle_padded
                                print(f"[AssetManager] Loaded authored idle sheet "
                                      f"({idle_sheet.get_width()}x"
                                      f"{idle_sheet.get_height()}, 8 frames)")
                        except (OSError, ValueError, pygame.error) as exc:
                            print(f"[AssetManager] WARNING: idle sheet "
                                  f"failed ({exc}); using run frame 0 for idle")
                            idle_frame = padded[0]
                            breathe = idle_frame.copy()
                            pl["idle"] = [idle_frame, breathe]
                    else:
                        # Fallback: use run frame 0 with breathing variant
                        idle_frame = padded[0]
                        breathe = idle_frame.copy()
                        if idle_frame.get_height() > 2:
                            pygame.draw.rect(breathe, (0, 0, 0, 0),
                                             (0, 0, target_w, 1))
                        pl["idle"] = [idle_frame, breathe]
                    # Keep weapon actions static and neutral. Never source
                    # these states from the authored run sheet.
                    neutral = pl["idle"][0]
                    pl["shoot"] = [neutral]
                    pl["reload"] = [neutral]
                    print(f"[AssetManager] Loaded authored player sheets "
                          f"({sheet.get_width()}x{sheet.get_height()}, "
                          f"8 frames -> all states, "
                          f"foot-anchored height={target_h_final}px)")
                else:
                    print("[AssetManager] WARNING: authored sheet failed; "
                          "using procedural fallback")
            except (OSError, ValueError, pygame.error) as exc:
                print(f"[AssetManager] WARNING: could not load authored "
                      f"player sheet ({exc}); using procedural fallback")
        # Three independently authored crouch sheets. Each contains four
        # transparent character poses arranged horizontally. Keep the poses
        # separate so crouch transitions can never fall through to run frames.
        sprite_dir = (Path(__file__).resolve().parent.parent
                      / "assets" / "sprites")

        def load_crouch_sheet(filename, bounds):
            path = sprite_dir / filename
            if not path.exists():
                return None
            sheet = pygame.image.load(str(path)).convert_alpha()
            frames_out = []
            for x0, y0, x1, y1 in bounds:
                crop = sheet.subsurface(
                    (x0, y0, x1 - x0, y1 - y0)).copy()
                # Match the existing player frame canvas while preserving
                # the authored pose proportions and a common planted-foot anchor.
                scale = min(44.0 / crop.get_width(), 66.0 / crop.get_height())
                size = (max(1, round(crop.get_width() * scale)),
                        max(1, round(crop.get_height() * scale)))
                fitted = pygame.transform.smoothscale(crop, size)
                # Crouch sprites should be about 77% of the standing
                # sprite's visible 32x48 footprint, not 77% of the full canvas.
                # Preserve proportions and keep the feet on the shared ground line.
                crouch_scale = min(24.64 / size[0], 36.96 / size[1])
                crouch_size = (
                    max(1, round(size[0] * crouch_scale)),
                    max(1, round(size[1] * crouch_scale)),
                )
                fitted = pygame.transform.smoothscale(fitted, crouch_size)
                frame = pygame.Surface((44, 66), pygame.SRCALPHA)
                frame.blit(fitted, ((44 - crouch_size[0]) // 2,
                                    66 - crouch_size[1]))
                frames_out.append(frame)
            return frames_out

        # Bounds are the transparent-background character extents in each
        # supplied 1536x246 / 1536x318 / 1212x282 sheet.
        crouch_sheets = {
            "crouch_idle": ("player_crouch_idle_sheet.png",
                            ((426, 22, 585, 210), (703, 25, 870, 207),
                             (984, 25, 1149, 204), (1267, 27, 1434, 213))),
            "crouch_up": ("player_crouch_up_sheet.png",
                          ((427, 30, 588, 248), (710, 23, 869, 243),
                           (994, 13, 1143, 248), (1268, 1, 1423, 248))),
            "crouch_down": ("player_crouch_down_sheet.png",
                            ((108, 12, 263, 257), (385, 38, 549, 248),
                             (671, 60, 827, 248), (937, 74, 1105, 252))),
        }
        for state, (filename, bounds) in crouch_sheets.items():
            try:
                loaded = load_crouch_sheet(filename, bounds)
                if loaded:
                    pl[state] = loaded
                    print(f"[AssetManager] Loaded {filename} ({len(loaded)} frames)")
                else:
                    pl[state] = list(pl["crouch"])
                    print(f"[AssetManager] WARNING: {filename} missing; "
                          "using crouch fallback for this state")
            except (OSError, ValueError, pygame.error) as exc:
                pl[state] = list(pl["crouch"])
                print(f"[AssetManager] WARNING: {filename} failed ({exc}); "
                      "using crouch fallback for this state")
        pl["crouch"] = pl["crouch_idle"]

        # Dedicated weapon-action sheets are stored alongside the other
        # player sprite sheets in assets/sprites.
        # Sheet headings and captions are excluded; only character poses are
        # cropped. Missing files retain the neutral procedural fallback.
        weapon_asset_dirs = (sprite_dir,)

        def load_weapon_action_sheet(filenames, frame_count, crop_top, crop_bottom):
            path = next((folder / filename
                         for folder in weapon_asset_dirs
                         for filename in filenames
                         if (folder / filename).is_file()), None)
            if path is None:
                return None
            sheet = pygame.image.load(str(path)).convert_alpha()
            cell_w = sheet.get_width() / float(frame_count)
            frames_out = []
            for index in range(frame_count):
                x0 = int(round(index * cell_w))
                x1 = int(round((index + 1) * cell_w))
                region = sheet.subsurface((
                    x0, crop_top, max(1, x1 - x0),
                    min(crop_bottom, sheet.get_height()) - crop_top
                )).copy()
                bounds = region.get_bounding_rect(min_alpha=16)
                if bounds.width <= 1 or bounds.height <= 1:
                    raise ValueError(
                        f"{path.name}: frame {index + 1} has no visible character")
                crop = region.subsurface(bounds).copy()
                # Fit weapon-action artwork to 73% of the standard player
                # footprint while preserving the shared 44x66 canvas and
                # bottom/feet anchor for seamless transitions.
                action_w, action_h = 32.12, 48.18
                scale = min(action_w / crop.get_width(),
                            action_h / crop.get_height())
                size = (max(1, round(crop.get_width() * scale)),
                        max(1, round(crop.get_height() * scale)))
                fitted = pygame.transform.smoothscale(crop, size)
                frame = pygame.Surface((44, 66), pygame.SRCALPHA)
                frame.blit(fitted, ((44 - size[0]) // 2, 66 - size[1]))
                frames_out.append(frame)
            print(f"[AssetManager] Loaded {path.name} ({frame_count} action frames)")
            return frames_out

        try:
            pl["reload_action"] = load_weapon_action_sheet(
                ("Reloading Sheet.png", "Reloading Sheet(1).png",
                 "reloading_sheet.png", "player_reload_sheet.png"), 9, 105, 378) or list(pl["idle"])
        except (OSError, ValueError, pygame.error) as exc:
            print(f"[AssetManager] WARNING: reload sheet failed ({exc}); "
                  "using idle fallback")
            pl["reload_action"] = list(pl["idle"])
        try:
            pl["fire_action"] = load_weapon_action_sheet(
                ("Shooter Firing.png", "Shooter Firing(1).png",
                 "shooter_firing.png", "player_firing_sheet.png"), 8, 88, 350) or list(pl["idle"])
        except (OSError, ValueError, pygame.error) as exc:
            print(f"[AssetManager] WARNING: firing sheet failed ({exc}); "
                  "using idle fallback")
            pl["fire_action"] = list(pl["idle"])

        # Normalize every upright player pose after all authored sheets have
        # been loaded.  A common 44x66 canvas alone is not enough: transparent
        # margins inside different sheets can make the visible character jump
        # in size during idle/run/fire transitions.  Scale the opaque artwork
        # to one shared visible height, preserve its aspect ratio, and pin the
        # lowest visible pixel to the same ground row.
        def normalize_upright_frames(frame_list, scale_factor=1.0):
            normalized = []
            for original in frame_list:
                bounds = original.get_bounding_rect(min_alpha=8)
                canvas = pygame.Surface((44, 66), pygame.SRCALPHA)
                if bounds.width <= 0 or bounds.height <= 0:
                    normalized.append(canvas)
                    continue
                crop = original.subsurface(bounds).copy()
                # The visible character (feet to top of head) has one canonical
                # height. Keep a small horizontal safety margin for weapon poses.
                scale = min(48.0 / bounds.height, 42.0 / bounds.width)
                scale *= scale_factor
                size = (max(1, round(bounds.width * scale)),
                        max(1, round(bounds.height * scale)))
                fitted = pygame.transform.smoothscale(crop, size)
                canvas.blit(fitted, ((44 - size[0]) // 2, 66 - size[1]))
                normalized.append(canvas)
            return normalized

        # These are the states that represent the same standing character.
        # Crouch/death/emergence are intentionally excluded because their
        # different silhouettes are part of the animation, not a scale error.
        # Slightly reduce the idle, locomotion and firing poses while keeping
        # reload poses at their established baseline size.
        slightly_smaller_states = {"idle", "walk", "run", "shoot", "fire_action"}
        for state in ("idle", "walk", "run", "shoot", "reload", "hit",
                      "fire_action", "reload_action"):
            if state in pl:
                factor = 0.99 if state in slightly_smaller_states else 1.0
                pl[state] = normalize_upright_frames(pl[state], factor)

        frames["player"] = pl
        infected_dir = Path(__file__).resolve().parent.parent / "assets" / "sprites" / "infected"
        # Build a sprite entry for every configured archetype. Eight types
        # have dedicated artwork; the remaining types use the explicit,
        # documented closest-match mapping in config.py. Never silently fall
        # back to Regular or to Idle: an incomplete asset set must fail loudly.
        state_map = {
            "idle": "Idle",
            "walk": "Walk",
            "run": "Run",
            "attack": "Attack",
            "hit": "Hit",
            "knockback": "Knockback",
            "dead": "Die",
        }
        for zt in config.ZOMBIE_TYPES:
            own_dir = infected_dir / zt
            if own_dir.is_dir():
                zt_dir = own_dir
            else:
                fallback_name = config.ZOMBIE_SPRITE_FALLBACKS.get(zt)
                if not fallback_name:
                    raise FileNotFoundError(
                        f"No dedicated sprite folder or explicit fallback is "
                        f"configured for infected archetype {zt!r}")
                zt_dir = infected_dir / fallback_name
                if not zt_dir.is_dir():
                    raise FileNotFoundError(
                        f"Sprite fallback {fallback_name!r} for infected "
                        f"archetype {zt!r} is missing: {zt_dir}")

            z_states = {}
            for st, prefix in state_map.items():
                files = sorted(zt_dir.glob(f"{prefix}_*.png"))
                if not files:
                    raise FileNotFoundError(
                        f"Infected archetype {zt!r} resolves to {zt_dir}, "
                        f"but required {prefix} animation frames are missing")

                frames_out = []
                for path in files:
                    try:
                        img = pygame.image.load(str(path)).convert_alpha()
                    except (OSError, pygame.error) as exc:
                        raise RuntimeError(
                            f"Could not load infected sprite frame {path}: {exc}") from exc
                    bounds = img.get_bounding_rect(min_alpha=8)
                    if bounds.width <= 0 or bounds.height <= 0:
                        raise ValueError(
                            f"Infected sprite frame contains no visible pixels: {path}")
                    crop = img.subsurface(bounds).copy()
                    scale = min(48.0 / bounds.height, 42.0 / bounds.width)
                    size = (max(1, round(bounds.width * scale)),
                            max(1, round(bounds.height * scale)))
                    fitted = pygame.transform.smoothscale(crop, size)
                    canvas = pygame.Surface((44, 66), pygame.SRCALPHA)
                    canvas.blit(fitted, ((44 - size[0]) // 2, 66 - size[1]))
                    frames_out.append(canvas)

                # A missing/broken state is an asset error, not a reason to
                # display another animation or a grey placeholder monster.
                z_states[st] = frames_out

            z_states["emerge"] = list(reversed(z_states["dead"]))
            frames[f"zombie_{zt}"] = z_states

        # The eight authored portraits are part of the infected asset pack.
        # Load and cache them as gameplay UI assets instead of leaving them
        # unused on disk. They are shown beside damaged enemies' health bars.
        portrait_dir = infected_dir / "portraits"
        portrait_names = sorted(config.ZOMBIE_SPRITE_FALLBACKS.values())
        portrait_names = sorted(set(portrait_names) | {
            p.name for p in infected_dir.iterdir()
            if p.is_dir() and p.name != "portraits"
        })
        for portrait_name in portrait_names:
            portrait_path = portrait_dir / f"{portrait_name}.png"
            if not portrait_path.is_file():
                raise FileNotFoundError(
                    f"Missing infected portrait for {portrait_name!r}: {portrait_path}")
            portrait = pygame.image.load(str(portrait_path)).convert_alpha()
            bounds = portrait.get_bounding_rect(min_alpha=8)
            if bounds.width <= 0 or bounds.height <= 0:
                raise ValueError(
                    f"Infected portrait contains no visible pixels: {portrait_path}")
            crop = portrait.subsurface(bounds).copy()
            scale = min(48.0 / bounds.width, 48.0 / bounds.height)
            size = (max(1, round(bounds.width * scale)),
                    max(1, round(bounds.height * scale)))
            fitted = pygame.transform.smoothscale(crop, size)
            canvas = pygame.Surface((48, 48), pygame.SRCALPHA)
            canvas.blit(fitted, ((48 - size[0]) // 2,
                                 (48 - size[1]) // 2))
            self.spr[f"infected_portrait_{portrait_name}"] = canvas

    # ================================================================
    # pickups
    # ================================================================
    def _make_pickups(self) -> None:
        cfg = config
        for ptype, spec in cfg.PICKUP_TYPES.items():
            # Namespace pickup art so item ids can never collide with tile
            # sprites (``water`` is both a pond tile and a canteen pickup).
            # The previous unnamespaced key made the pond render the canteen
            # icon instead of its isometric water diamond.
            spr_key = f"pickup_{ptype}"
            s = pygame.Surface((40, 44), pygame.SRCALPHA)
            cx, cy = 20, 26
            col = spec["color"]
            pygame.draw.ellipse(s, (0, 0, 0, 70), (cx - 13, cy + 8, 26, 8))
            if ptype.startswith("ammo"):
                pygame.draw.rect(s, shade(col, -0.4), (cx - 8, cy - 8, 16,
                                                        14), border_radius=2)
                pygame.draw.rect(s, col, (cx - 6, cy - 6, 12, 10),
                                 border_radius=2)
                for i in range(3):
                    pygame.draw.rect(s, shade(col, 0.3),
                                     (cx - 4 + i * 3, cy - 5, 2, 8))
            elif ptype == "battery":
                pygame.draw.rect(s, shade(col, -0.4), (cx - 8, cy - 10, 16, 20), border_radius=3)
                pygame.draw.rect(s, col, (cx - 6, cy - 8, 12, 16), border_radius=2)
                pygame.draw.rect(s, (45, 48, 38), (cx - 3, cy - 12, 6, 3))
                pygame.draw.line(s, (235, 235, 180), (cx, cy - 5), (cx, cy + 5), 2)
            elif ptype == "medkit":
                pygame.draw.rect(s, (240, 240, 235), (cx - 9, cy - 6, 18,
                                                        14),
                                 border_radius=2)
                pygame.draw.rect(s, col, (cx - 2, cy - 5, 4, 12))
                pygame.draw.rect(s, col, (cx - 5, cy - 2, 10, 4))
            elif ptype.startswith("attachment_"):
                # Machined upgrade module: dark case, bright rail and lens.
                pygame.draw.rect(s, shade(col, -0.45),
                                 (cx - 10, cy - 7, 20, 15),
                                 border_radius=3)
                pygame.draw.rect(s, col, (cx - 8, cy - 5, 16, 11),
                                 border_radius=2)
                pygame.draw.rect(s, (36, 42, 40),
                                 (cx - 6, cy - 2, 12, 3))
                pygame.draw.circle(s, shade(col, 0.55), (cx + 5, cy - 3), 3)
                pygame.draw.circle(s, (235, 240, 235), (cx + 5, cy - 3), 1)
                pygame.draw.line(s, shade(col, 0.3), (cx - 7, cy + 5),
                                 (cx + 3, cy + 5), 1)
            else:  # weapon crate
                pygame.draw.rect(s, shade(col, -0.4), (cx - 11, cy - 6, 22,
                                                        16),
                                 border_radius=2)
                pygame.draw.rect(s, col, (cx - 9, cy - 4, 18, 12),
                                 border_radius=2)
                pygame.draw.line(s, shade(col, 0.4), (cx - 8, cy - 2),
                                 (cx + 8, cy + 4), 3)
            self.spr[spr_key] = s
        # light beacon for the objective marker
        s = pygame.Surface((24, 60), pygame.SRCALPHA)
        for i, a in enumerate((150, 110, 70)):
            pygame.draw.polygon(s, (255, 220, 120, a),
                                [(12, 0), (3 + i, 40 - i * 2),
                                 (21 - i, 40 - i * 2)])
        pygame.draw.ellipse(s, (255, 230, 150, 220), (4, 46, 16, 8))
        self.spr["beacon"] = s

    # ================================================================
    # effects
    # ================================================================
    def _make_fx(self) -> None:
        # bullet tracer
        s = pygame.Surface((20, 4), pygame.SRCALPHA)
        for x in range(20):
            a = int(255 * (1 - x / 20))
            s.set_at((x, 2), (255, 230, 170, a))
        self.spr["tracer"] = s
        # shotgun pellet
        s = pygame.Surface((6, 6), pygame.SRCALPHA)
        pygame.draw.circle(s, (240, 210, 140), (3, 3), 3)
        self.spr["pellet"] = s
        # muzzle glow
        s = pygame.Surface((28, 28), pygame.SRCALPHA)
        pygame.draw.circle(s, (255, 210, 120, 160), (14, 14), 12)
        pygame.draw.circle(s, (255, 250, 200, 220), (14, 14), 6)
        self.spr["muzzle"] = s
        # water ripple ring
        s = pygame.Surface((40, 24), pygame.SRCALPHA)
        pygame.draw.ellipse(s, (220, 240, 255, 90), (4, 8, 32, 16), 2)
        self.spr["ripple"] = s
        # soft light-ray streak (used sparingly, high quality)
        s = pygame.Surface((70, 150), pygame.SRCALPHA)
        for i, a in enumerate((20, 40, 60)):
            w = 6 + i * 3
            pygame.draw.polygon(s, (255, 240, 190, a),
                                [(35 - w, 0), (35 + w, 0),
                                 (35 + 12, 150), (35 - 12, 150)])
        self.spr["ray"] = s

