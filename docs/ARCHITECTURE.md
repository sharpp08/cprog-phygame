# Runtime Architecture and Performance Boundaries

## Runtime ownership

| Area | Current owner | Responsibility |
|---|---|---|
| Game lifecycle and simulation | `engine/game.py` | Input, state transitions and simulation orchestration |
| Procedural art and sprite frames | `engine/asset_manager.py` | One-time generation and resource lookup |
| Bounded transformed-surface cache | `engine/resource_cache.py` | LRU reuse with a hard entry cap |
| World drawing | `engine/renderer.py`, `graphics/render_pipeline.py` | Ordered, independently timed render passes |
| Screen shake | `engine/screen_shake.py` + `Camera.render_dx/dy` | Render-only view offset (never moves world data) |

| Weather simulation | `systems/weather.py` | Headless weather state and events |
| World creation/navigation | `world/`, `systems/world_manager.py` | Map data, landmarks, obstacles, collision and live world |
| Gameplay rules | `systems/`, `entities/` | Combat, AI, survival, progression, journal and entities |
| Presentation UI | `ui/` | HUD, menus, inventory, journal, radar and prompts |

## Implemented foundations

- Rendering is an ordered pipeline: ground, water, depth-sorted entities,
  projectiles, particles, and lighting.
- Pass timing is opt-in and visible in the existing renderer debug overlay.
- Renderer transformation caches and the asset zoom cache are bounded LRU
  caches, preventing unlimited growth as zoom and animation variants change.
- Procedural asset generation remains startup-only and records per-category
  timing for tiles, lily pads, environment, characters, pickups and effects.
- Existing renderer and asset-manager entry points remain compatible.
- Thunderclap/impact camera shake is a render-only, whole-pixel translation of
  the composed world frame, applied exactly once by
  `Renderer._apply_world_shake` after every world-anchored layer (terrain,
  pond, props, actors, particles, lighting, rain, lightning bolt) and before
  screen-space UI. It never touches `Camera` focus/zoom, world, collision or
  object positions, and object renderers must not add their own shake offsets
  (`tests/test_camera_shake.py` enforces this). `ScreenShake.enabled` switches
  the effect off; the game resets it while paused so a menu never sits over a
  displaced world.
- Rendering is direct Pygame only. There is no OpenGL context, ModernGL
  executor, GLSL shader, or full-screen post-processing pass.
- Enemy AI uses distance-based level of detail: infected beyond 38 tiles
  accumulate elapsed time and make a decision every third frame, preserving
  their effective speed while reducing distant pathfinding/steering work.
- The flashlight beam uses a cached obstacle hash (blockers are registered in
  every overlapping tile) plus cached per-tile height normals, keeping beam
  tracing independent of total map obstacle count.

## Next safe refactor stages

1. Extract ground, water, entity, lighting and weather drawing implementations
   into focused modules while retaining the pass interfaces.
2. Separate procedural generators from asset lookup without changing sprite
   names or generated art.
3. Add world-chunk preparation and visibility-driven resource lifetime.
4. Move only CPU-only preprocessing to workers; keep Pygame display, surface
   conversion and drawing on the main thread.
5. Split game-loop orchestration into input, simulation, world, audio and
   presentation coordinators after dependency tests exist.
6. Add profiling for simulation, AI, world updates, audio and UI.

## Compatibility and threading rules

- Pygame display and rendering operations stay on the main thread.
- Workers may prepare CPU-only data; Pygame surfaces are created or converted
  on the main thread.
- Gameplay logic must not depend on renderer state.
- A graphics setting should invalidate only resources owned by its subsystem.
- Do not remove legacy interfaces until replacements are covered by tests.
