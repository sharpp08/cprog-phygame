# Runtime Architecture and Performance Boundaries

## Runtime ownership

| Area | Current owner | Responsibility |
|---|---|---|
| Game lifecycle and simulation | `engine/game.py` | Input, state transitions and simulation orchestration |
| Procedural art and sprite frames | `engine/asset_manager.py` | One-time generation and resource lookup |
| Bounded transformed-surface cache | `engine/resource_cache.py` | LRU reuse with a hard entry cap |
| World drawing | `engine/renderer.py`, `graphics/render_pipeline.py` | Ordered, independently timed render passes |
| Post-processing and screen shake | `graphics/post_processing.py` | Cinematic frame treatment |
| Shader setup | `graphics/shader_manager.py`, `shaders/` | Optional GPU path and fallback |
| Weather simulation | `systems/weather.py` | Headless weather state and events |
| World creation/navigation | `world/`, `systems/world_manager.py` | Map data, obstacles, collision and live world |
| Gameplay rules | `systems/`, `entities/` | Combat, AI, survival, progression and entities |
| Presentation UI | `ui/` | HUD, menus, inventory, radar and prompts |

## Implemented foundations

- Rendering is an ordered pipeline: ground, water, depth-sorted entities,
  projectiles, particles, lighting and film grain.
- Pass timing is opt-in and visible in the existing renderer debug overlay.
- Renderer transformation caches and the asset zoom cache are bounded LRU
  caches, preventing unlimited growth as zoom and animation variants change.
- Procedural asset generation remains startup-only and records per-category
  timing for tiles, lily pads, environment, characters, pickups and effects.
- Existing renderer and asset-manager entry points remain compatible.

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
6. Add profiling for simulation, AI, world updates, audio, UI and post-FX.

## Compatibility and threading rules

- Pygame display and rendering operations stay on the main thread.
- Workers may prepare CPU-only data; Pygame surfaces are created or converted
  on the main thread.
- Gameplay logic must not depend on renderer state.
- A graphics setting should invalidate only resources owned by its subsystem.
- Do not remove legacy interfaces until replacements are covered by tests.
