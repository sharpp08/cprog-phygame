"""World-aware flashlight ray casting for the isometric tile world.

The renderer consumes a small fan of rays and rasterizes adjacent wedges into
its cached darkness mask. Rays stop at solid obstacles, accumulate distance
and material absorption, and use a height-derived ground normal for diffuse
response. This remains a CPU/Pygame path and does not require a GL context.
"""
from __future__ import annotations

import math
from typing import List, Tuple

import config


# World geometry is static during a run. Build the obstacle spatial hash once
# instead of rebuilding it for every flashlight ray fan on every frame.
def _blockers_for(world):
    obstacles = getattr(world, "obstacles", ())
    signature = (id(obstacles), len(obstacles))
    if getattr(world, "_flashlight_blocker_signature", None) != signature:
        blocker_cells = {}
        for obstacle in obstacles:
            if not bool(getattr(obstacle, "solid", True)):
                continue
            kind = getattr(obstacle, "kind", "")
            radius = {
                "shrine": 0.78, "waterfall": 0.68,
                "ruin": 0.70, "rock": 0.52, "bush": 0.30,
            }.get(kind, 0.64)
            if kind == "tree":
                # Match the actual variable trunk collider, not the much
                # wider decorative canopy, so flashlight shadows align
                # with physical tree barriers.
                radius = float(getattr(obstacle, "collision_radius", 0.34)) + 0.07
            bx, by = float(obstacle.x), float(obstacle.y)
            # Register the circle in every tile cell it can overlap, not just
            # its centre cell. Ray samples then only need one spatial lookup
            # per step instead of probing a 3x3 neighbourhood.
            min_cx = int(math.floor(bx - radius))
            max_cx = int(math.floor(bx + radius))
            min_cy = int(math.floor(by - radius))
            max_cy = int(math.floor(by + radius))
            entry = (bx, by, radius)
            for cell_y in range(min_cy, max_cy + 1):
                for cell_x in range(min_cx, max_cx + 1):
                    blocker_cells.setdefault((cell_x, cell_y), []).append(entry)
        world._flashlight_blocker_cells = blocker_cells
        world._flashlight_blocker_signature = signature
    return world._flashlight_blocker_cells


_SURFACE_RESPONSE = {
    config.T_GRASS: 0.78, config.T_DIRT: 0.73, config.T_PATH: 0.88,
    config.T_WATER: 1.08, config.T_BRIDGE: 0.91,
    config.T_LILY: 0.98, config.T_ROCK: 0.62,
}
_SURFACE_ABSORPTION = {
    config.T_GRASS: 0.006, config.T_DIRT: 0.010, config.T_PATH: 0.004,
    config.T_WATER: 0.002, config.T_BRIDGE: 0.003,
    config.T_LILY: 0.003, config.T_ROCK: 0.016,
}
# Small height offsets approximate local surface slopes at material boundaries.
_SURFACE_HEIGHT = {
    config.T_GRASS: 0.015, config.T_DIRT: 0.0, config.T_PATH: -0.008,
    config.T_WATER: -0.12, config.T_BRIDGE: 0.025,
    config.T_LILY: -0.09, config.T_ROCK: 0.12,
}


def _tile(world, x: int, y: int) -> int:
    if x < 0 or y < 0 or x >= world.W or y >= world.H:
        return config.T_ROCK
    return world.tiles[y][x]


def _height(world, x: int, y: int) -> float:
    height_at = getattr(world, "height_at", None)
    terrain = (height_at(x + 0.5, y + 0.5) * 0.35
               if callable(height_at) else 0.0)
    return terrain + _SURFACE_HEIGHT.get(_tile(world, x, y), 0.0)


def _tile_normal(world, tx: int, ty: int):
    """Cached per-tile height gradient used by the diffuse beam term."""
    cache = getattr(world, "_flashlight_normals", None)
    if cache is None:
        cache = {}
        try:
            world._flashlight_normals = cache
        except AttributeError:
            cache = None
    if cache is not None:
        entry = cache.get((tx, ty))
        if entry is not None:
            return entry
    gx = (_height(world, tx + 1, ty) - _height(world, tx - 1, ty)) * 0.5
    gy = (_height(world, tx, ty + 1) - _height(world, tx, ty - 1)) * 0.5
    entry = (gx, gy, 0.32 * math.sqrt(1.0 + gx * gx + gy * gy))
    if cache is not None:
        cache[(tx, ty)] = entry
    return entry


def _normal_response(world, x: float, y: float,
                     ray_dx: float, ray_dy: float) -> float:
    """Lambert-like diffuse term from the local tile-height gradient."""
    tx, ty = int(math.floor(x)), int(math.floor(y))
    gx, gy, denominator = _tile_normal(world, tx, ty)
    incidence = (0.32 + gx * ray_dx + gy * ray_dy) / denominator
    return max(0.55, min(1.12, incidence))


def _cast_ray(world, ox: float, oy: float, rdx: float, rdy: float,
              max_range: float, blocker_cells: dict):
    """Walk one ray cell-by-cell until it leaves the map or hits a blocker.

    The obstacle hash stores each blocker in every cell its circle overlaps, so
    the ray only has to test the circles registered in the cells it actually
    crosses. This is both more accurate and cheaper than fixed-distance point
    sampling: a thin trunk can never slip between two samples, and cost scales
    with traversed cells rather than with fixed samples per unit distance.
    """
    tx = int(math.floor(ox))
    ty = int(math.floor(oy))
    step_x = 1 if rdx > 0.0 else -1
    step_y = 1 if rdy > 0.0 else -1
    inf = float("inf")
    if rdx != 0.0:
        t_delta_x = abs(1.0 / rdx)
        boundary_x = tx + (1 if step_x > 0 else 0)
        t_max_x = (boundary_x - ox) / rdx
    else:
        t_delta_x = inf
        t_max_x = inf
    if rdy != 0.0:
        t_delta_y = abs(1.0 / rdy)
        boundary_y = ty + (1 if step_y > 0 else 0)
        t_max_y = (boundary_y - oy) / rdy
    else:
        t_delta_y = inf
        t_max_y = inf

    distance = 0.0
    absorption = 0.0
    last_surface = _tile(world, tx, ty)
    while True:
        next_distance = t_max_x if t_max_x < t_max_y else t_max_y
        if next_distance > max_range:
            next_distance = max_range
        for bx, by, radius in blocker_cells.get((tx, ty), ()):
            # Segment/circle intersection for the part of the ray in this cell.
            fx = ox - bx
            fy = oy - by
            b = 2.0 * (fx * rdx + fy * rdy)
            c = fx * fx + fy * fy - radius * radius
            disc = b * b - 4.0 * c
            if disc < 0.0:
                continue
            root = math.sqrt(disc)
            t_enter = (-b - root) * 0.5
            t_exit = (-b + root) * 0.5
            if t_exit < distance or t_enter > next_distance:
                continue
            hit = t_enter if t_enter > distance else distance
            # Back up slightly from the contact point so the visible beam
            # terminates at the near face of the obstacle.
            if hit > 0.056:
                hit -= 0.056
            end_x = ox + rdx * hit
            end_y = oy + rdy * hit
            return end_x, end_y, last_surface, absorption, hit

        segment = next_distance - distance
        if segment > 0.0:
            absorption += _SURFACE_ABSORPTION.get(
                last_surface, 0.008) * segment
        distance = next_distance
        if distance >= max_range:
            return (ox + rdx * distance, oy + rdy * distance,
                    last_surface, absorption, distance)
        # Advance into the neighbouring cell, crossing a corner if needed.
        if t_max_x < t_max_y:
            tx += step_x
            t_max_x += t_delta_x
        elif t_max_y < t_max_x:
            ty += step_y
            t_max_y += t_delta_y
        else:
            tx += step_x
            ty += step_y
            t_max_x += t_delta_x
            t_max_y += t_delta_y
        last_surface = _tile(world, tx, ty)


def trace_flashlight_beam(
    world,
    origin: Tuple[float, float],
    aim: Tuple[float, float],
    max_range: float = 19.5,
    ray_count: int = 37,
    half_spread: float = 0.52,
) -> List[Tuple[float, float, float, int]]:
    """Return ordered (end_x, end_y, energy, surface_type) beam rays.

    Solid obstacles terminate rays. Distance attenuation, traversed material
    absorption, surface reflectance, incidence and angular feathering all
    contribute to energy in the range 0..1.
    """
    ox, oy = float(origin[0]), float(origin[1])
    dx, dy = float(aim[0]), float(aim[1])
    aim_len = math.hypot(dx, dy)
    if aim_len <= 1e-8:
        dx, dy, aim_len = 1.0, 0.0, 1.0
    dx, dy = dx / aim_len, dy / aim_len

    # Reuse the map's cached spatial hash; rebuilding it every frame
    # made flashlight cost scale with every obstacle in the entire forest.
    blocker_cells = _blockers_for(world)
    count = max(3, int(ray_count))
    if count % 2 == 0:
        count += 1
    max_range = max(0.5, float(max_range))
    half_spread = max(0.05, min(1.1, float(half_spread)))
    rays: List[Tuple[float, float, float, int]] = []

    for index in range(count):
        t = index / (count - 1)
        angle = (t * 2.0 - 1.0) * half_spread
        ca, sa = math.cos(angle), math.sin(angle)
        rdx = dx * ca - dy * sa
        rdy = dx * sa + dy * ca
        edge = max(0.0, math.cos(
            angle / half_spread * math.pi * 0.5)) ** 1.8

        end_x, end_y, last_surface, absorption, distance = _cast_ray(
            world, ox, oy, rdx, rdy, max_range, blocker_cells)

        material = _SURFACE_RESPONSE.get(last_surface, 0.76)
        normal = _normal_response(world, end_x, end_y, rdx, rdy)
        # Physically-inspired distance falloff: exponential medium loss
        # combined with a softened inverse-square term to retain useful range.
        attenuation = math.exp(-0.010 * distance - absorption)
        inverse_square = 1.0 / (1.0 + 0.012 * distance +
                                0.0007 * distance * distance)
        energy = max(0.0, min(1.0,
            attenuation * inverse_square * material * normal * edge))
        rays.append((end_x, end_y, energy, last_surface))
    return rays
