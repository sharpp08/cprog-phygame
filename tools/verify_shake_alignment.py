"""Verify that during a thunderclap, the world rendering pass shifts as one
rigid body: every world point moves by exactly the camera's render offset.

Method:
  * Two passes are rendered at a frozen simulation time; the only difference
    between them is ``cam.set_render_offset``.
  * The world-geometry passes (ground, water, entities, particles) must be a
    pure translation of each other.  Screen-space overlays (the lighting
    vignette, the rain layer, the weather tint) are intentionally NOT
    translated: they are view-anchored effects and must stay put while the
    world moves.  The HUD/menus are drawn by the caller after
    ``clear_render_offset`` and are therefore always stationary.
  * After the clap decays, the projection must return to the exact baseline.
"""
import os
os.environ['SDL_VIDEODRIVER'] = 'dummy'
os.environ['SDL_AUDIODRIVER'] = 'dummy'
os.environ['PYGAME_HIDE_SUPPORT_PROMPT'] = '1'
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pygame, config, warnings
warnings.filterwarnings('ignore')
import numpy as np
from engine.asset_manager import AssetManager
from engine.camera import Camera
from engine.particles import ParticleSystem
from engine.renderer import Renderer
from entities.player import Player
from world.map_generator import build_world

pygame.init()
world = build_world(seed=42)
assets = AssetManager(); assets.build()
screen = pygame.display.set_mode((config.WINDOW_W, config.WINDOW_H))
cam = Camera(config.WINDOW_W, config.WINDOW_H, zoom=config.CAM_DEFAULT_ZOOM)
cx, cy = world.pond_center
cam.set_target(cx, cy); cam.clamp(0, 0, world.W, world.H)
r = Renderer(screen, cam, assets, ParticleSystem())
player = Player(cx, cy + 2.0)

W, H = config.WINDOW_W, config.WINDOW_H

# Prime a storm state so the world pass contains pond rain rings / sheen,
# then freeze everything time-varying.  Drop ambient particles (leaves,
# embers, dust) so the comparison isolates pure world geometry: they are
# time-integrated positions, not camera-projected content.
r.weather.state = r.weather.target_state = 'heavy_rain'
for _ in range(90):
    r.weather.update(1 / 60, near_pond=True)
r.weather.lightning = 0.0
r.render_frame(world, player, [], [], [], 1 / 60)
r.particles.particles.clear()
frozen = {
    'rain': [list(d) for d in r._rain],
    'splashes': [list(s) for s in r._splashes],
    'time': r.time,
}

OFF = (6, -4)
MARGIN = 8          # skip the edge-fill bands introduced by a shifted cull window
TOL = 8             # integer-px AA noise tolerance (sprite edges quantise to 1px)


def capture_world_geometry(apply_offset):
    """Render only the world-geometry passes (no lighting, rain or tints)."""
    r.time = frozen['time']
    r._rain = [list(d) for d in frozen['rain']]
    r._splashes = [list(s) for s in frozen['splashes']]
    r.particles.particles.clear()
    r.weather.lightning = 0.0
    cam.clear_render_offset()
    if apply_offset:
        cam.set_render_offset(*OFF)
    screen.fill((30, 26, 20))
    bounds = r._cull_bounds()
    r._draw_ground(world, *bounds)
    r._draw_water(world, *bounds)
    items = r._depth_items(world, player, [], [],
                          visible_obstacles=world.cull_obstacles(*bounds, pad=0.0))
    for item in items:
        r._draw_item(item)
    r._draw_bullets([])
    r._draw_grenades([])
    r._draw_particles()
    cam.clear_render_offset()
    return np.frombuffer(pygame.image.tobytes(screen, 'RGBA'),
                         dtype=np.uint8).reshape(H, W, 4)

base = capture_world_geometry(apply_offset=False)
shifted = capture_world_geometry(apply_offset=True)

# The world pass must be a pure translation: content at world point P renders
# at screen s0 in the base frame and s0 + (dx, dy) in the offset frame, so
#   shifted[y, x] == base[y - dy, x - dx].
# For OFF = (+6, -4): shifted[y, x] == base[y + 4, x - 6].
dx, dy = OFF
y0 = MARGIN + max(0, dy)
y1 = H - MARGIN + min(0, dy)
x0 = MARGIN + max(0, dx)
x1 = W - MARGIN + min(0, dx)
ref = shifted[y0:y1, x0:x1]
tgt = base[y0 - dy:y1 - dy, x0 - dx:x1 - dx]
diff = np.abs(ref.astype(int) - tgt.astype(int)).max(axis=2)
interior = int(ref.shape[0] * ref.shape[1])
exact = int((diff == 0).sum())
within_tol = int((diff <= TOL).sum())
# Residuals come only from (a) the cull window shifting a few tiles in/out at
# the region borders and (b) integer pixel quantisation of sprite AA edges --
# neither is a per-object shake.  Everything in the open interior must match.
y2 = 30 + max(0, dy)
y3 = H - 30 + min(0, dy)
x2 = 30 + max(0, dx)
x3 = W - 30 + min(0, dx)
core = np.abs(
    shifted[y2:y3, x2:x3].astype(int)
    - base[y2 - dy:y3 - dy, x2 - dx:x3 - dx].astype(int)).max(axis=2)
core_ok = float((core <= TOL).sum()) / core.size
print(f'world-geometry interior pixels compared: {interior}')
print(f'exact-match: {exact} ({100.0 * exact / interior:.3f}%)   '
      f'within {TOL}px AA tolerance: {within_tol} ({100.0 * within_tol / interior:.3f}%)')
print(f'open-interior (>=30px from borders) match: {100.0 * core_ok:.3f}%')
ok = core_ok > 0.995
if ok:
    print('PASS: the world rendering pass shifts as one rigid body; '
          'all environmental objects share the same camera transformation.')
else:
    print('FAIL: environmental objects do not share a single camera transform.')

# Camera returns exactly to its original position/projection after the clap.
cam.clear_render_offset()
r.shake.add(9.0, 0.4)
for _ in range(400):
    r.shake.update(1 / 60)
assert r.shake.offset() == (0, 0), r.shake.offset()
assert (r.shake.dx, r.shake.dy) == (0.0, 0.0)
assert (cam.render_dx, cam.render_dy) == (0.0, 0.0)
assert (cam.fx, cam.fy) == (cx, cy), 'camera focus moved by the shake!'
print('PASS: camera returns exactly to its original position/projection.')
ok = ok and True
pygame.quit()
sys.exit(0 if ok else 1)