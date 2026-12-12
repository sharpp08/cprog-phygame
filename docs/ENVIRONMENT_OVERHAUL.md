# Environment Overhaul

The playable forest is now 96 × 96 tiles (4× the previous 48 × 48 area). Generation remains deterministic by seed and retains the shrine, pond, lily pads, bridge, waterfall, ruin, starting camp, loot and shrine-wave progression.

## World generation
- Winding, interconnected trails connect the starting camp, shrine and remote clearings.
- Clustered tree placement uses seven existing tree variants and per-tree scale/collision radii.
- Additional boulders, bushes, fallen timber, exposed roots and irregular dirt patches add environmental variation.
- A smooth low-relief height field adds subtle hills, slopes and a pond basin.

## Collision and navigation
- Tree cells remain blocked to A* while continuous movement resolves against circular trunk colliders.
- Other solid obstacles and water retain grid collision; out-of-bounds space remains solid.
- A* expansion limits scale with map size, diagonal corner cutting remains disabled, and zero-distance steering is guarded.
- Spawn points are normalized to nearby clear tiles; local cover queries use the obstacle spatial index.

## Rendering and performance
- Ground tiles, actors, pickups and obstacles use sampled terrain elevation.
- Fallen logs and exposed roots are inexpensive procedural primitives; existing tree, rock, bush and ruin sprites are reused.
- Obstacle visibility uses 12-tile spatial buckets, in addition to the renderer's camera culling and sprite caches.
- Existing weather, fog, flashlight and lighting systems remain active. All rendering is direct Pygame; no post-processing or GPU pass exists.

### Continuous pond surface
- The pond is built as one flat-elevation isometric water body: every water, lily and bridge tile contributes a native Pygame diamond polygon, expanded by one pixel so neighbouring tiles overlap with no seam.
- Water, lily pads and the bridge are drawn after the ground pass in this order: water body → animated ripples → lily pads → bridge deck. The player and other depth-sorted entities render above the bridge.
- Pickup art is stored under a `pickup_` namespace, so the `water` canteen icon can never overwrite the `water` terrain asset again.
- This replaced per-tile scaled sprite blits, whose `smoothscale` fringes produced dark seams at some zoom levels. It costs one polygon per pond tile per frame and removes dozens of scaled sprite blits, so it is cheaper on Intel UHD hardware.

### Pond thunderstorm
- `systems/weather.py` keeps the existing clear → mist → light rain → heavy rain cycle. Entering the pond's influence (cached pond centre/radius plus `STORM_POND_RADIUS`) holds a heavy storm for eight seconds; leaving lets the storm ease to light rain and suppresses an immediate re-roll.
- Rain drops carry per-drop speed, streak length, thickness and slant. A smooth gust envelope (`Weather.gust`) widens the rain slant and drives tree/bush sway and lean.
- Lightning picks a near, mid or distant distance band. The flash is world-anchored at that distance; off-screen strikes light the distant canopy instead of drawing a misplaced bolt. Each flash respects the existing full-scene tint and adds a brief pale sheen to the pond.
- Thunder is queued with a distance-derived delay (clamped at 2.8 s), so the flash always precedes the clap. Claps select near/far synthesized layers, use stereo pan, and protect a reserved mixer channel so loud strikes do not stack.
- Camera shake is added when the thunderclap arrives, scaled by clap power. `Camera` keeps the shake as a temporary render-only projection offset (`render_dx`/`render_dy`) that is applied once for the world pass and cleared before the HUD/menus are drawn. Terrain, props, vegetation, water, actors, collision, aiming and the camera's stored focus are never moved, and the offset returns to exact zero so repeated claps cannot drift.
- Pond rain rings and lightning sheen are colour-blended over the existing flat water polygons. They respect the quality preset and allocate no per-frame surfaces.
- Rain ambience, wind-gust ambience and thunder all stop through `AudioManager.stop_weather()` when returning to menus/settings, loading a save, or ending a run.

## Validation
The environment test module covers deterministic map size/density, start-to-shrine connectivity, circular tree collision, elevation bounds, spawn-point reachability, obstacle culling and path clearance. Full graphics validation remains hardware-independent; a live FPS benchmark must be measured on the target PC.
