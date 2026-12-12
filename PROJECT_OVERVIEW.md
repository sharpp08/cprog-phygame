# WHEN THE WOODS BLEED: Project Overview

*Repository: `sharpp08/cprog-phygame` · Current codebase review, 11 Dec 2026*

> **How to read this document.** This overview describes the code as it exists now.
> The test suite and headless smoke test were run while preparing it. Frame rates
> are hardware-dependent and are reported only as headless measurements; they are
> not a guarantee for any particular machine.

---

## 1. Summary

**WHEN THE WOODS BLEED** (internally "CPROG PHYGAME") is a single-player,
isometric 2.5D zombie survival-horror shooter written in Python with pygame-ce
and NumPy. The survivor starts at a forest camp, scavenges supplies, finds four
optional landmark sites, fights eight infected archetypes, and survives endless
waves. The run ends only on death.

The project is fully playable with menus, save/load, enemy AI, weather,
procedural art and audio, a journal, weapon attachments, crafting, survivor
levels/perks, and direct Pygame software rendering. Shaders, ModernGL, and
full-screen post-processing were removed and are not part of the runtime.

### Snapshot [verified by running the current tree]

| Item | Value |
|---|---|
| Language / runtime | Python 3.12.x |
| Dependencies | `pygame-ce==2.5.8`, `numpy==2.5.4` |
| Entry point | `python main.py`; console script `phygame` |
| Map | Seeded 96 × 96-tile forest, 96 × 96 tiles |
| Rendering | Direct Pygame software rendering; no shader/GL dependency |
| Game mode | Single-player endless survival |
| Tests | `226 passed, 771 subtests passed` with `pytest -q` |
| Art / audio | 100% procedural, generated at startup |

---

## 2. Gameplay

### 2.1 Endless survival loop

1. **Survive.** The opening infected are wave 1. Once the active horde is
   cleared, a short recovery window begins before the next wave.
2. **Escalate.** Wave size and per-enemy health, damage, and speed rise
   progressively. There is no maximum wave.
3. **Explore.** Four landmark sites hold unique weapon attachments and themed
   supplies. They are optional; the run never requires a story objective.
4. **Die or keep going.** Death is the only run-ending condition.

### 2.2 Player

- WASD or arrow-key movement, mouse aim, sprint, crouch.
- 100 base HP, brief invulnerability after a hit.
- Stamina, hunger, thirst, flashlight charge, scrap, medkits, and grenades.
- Starts with a pistol; shotgun and rifle are found as pickups.

### 2.3 Weapons

| Weapon | Mode | Damage | Mag / reserve | Notes |
|---|---|---|---|---|
| Pistol | Semi | 24 | 12 / 60 | Starting weapon |
| Shotgun | Semi | 14 × 7 pellets | 6 / 24 | Wide spread, heavy recoil |
| Assault rifle | Auto | 16 | 30 / 120 | Fastest bullets |

Gunfire emits a real noise event only when a shot is actually fired. Noise
radius and duration scale with the weapon's `noise_multiplier`; a suppressor
reduces both.

### 2.4 Enemies

Eight archetypes: regular, fast, tank, crawler, exploder, screamer, armored,
and stalker. AI uses A* navigation on the tile grid, line-of-sight blocked by
solid geometry, noise investigation, last-known-position memory, and group
alerts.

Refinements in the current tree:

- Golden-angle flank slots spread groups around the survivor.
- Stalkers resist crouch concealment better than other types.
- Screamers detect movement at a longer range and alert a wide radius.
- Distance-based level of detail defers decisions for infected beyond 38 tiles,
  making a decision every third frame while preserving effective speed.

### 2.5 Exploration, journal, and attachments

Four landmark sites:

| Site | Kind | Unique cache |
|---|---|---|
| Ranger Cabin | cabin | Scope |
| Survey Camp | tent | Reinforced spring |
| Relay Station | relay | Suppressor |
| Flooded Bunker | bunker | Extended magazine |

Walking within 3.4 tiles records a site in the survivor journal. Press **J** to
read landmark lore, the bestiary, and field notes. The journal persists in the
save file.

Attachments are carried in the pack and installed from the field inventory
(**I** / **Tab**) onto the equipped weapon. One of each type can be fitted per
weapon. Effects: tighter spread (scope), lower shot noise (suppressor), +50%
magazine capacity (extended magazine), and faster reload/cycling (reinforced
spring).

### 2.6 Progression and crafting

- Kills award XP. Level thresholds rise each level.
- Every level grants one permanent perk: **Vitality** (+12 max health),
  **Marksman** (+8% damage), **Fleet Footed** (+5% speed), or **Field Medic**
  (+18% medkit healing).
- Scrap crafts medkits (**C**, 3 scrap), reserve ammunition (**N**, 4 scrap),
  or a grenade (5 scrap from the inventory).
- Level, XP, perk counts, attachments, journal, and survival resources are all
  saved.

### 2.7 Dynamic events

The survival event director weights five optional events: distress signals,
strange lights (stalker), survivor caches, supply drops, and hunting packs.
Events use remote clear positions and never create story objectives.

---

## 3. Architecture

### 3.1 Layers

```
main.py ─► engine.Window ─► engine.Game  (menu / playing / inventory / journal / pause / settings / game over)
                                │
     ┌───────────┬──────────────┼───────────────┬─────────────┐
   systems/    entities/      world/          engine/        ui/
 (rules, AI)  (data + state) (map, terrain)  (render, input,  (menus, HUD)
                                               audio, camera)
                                │
                            graphics/  (quality and render-pass support)
```

`config.py` is the single source of truth for tuning constants.

### 3.2 Module map

| Package | Responsibility | Key files |
|---|---|---|
| `engine/` | Game loop, rendering, camera, input, audio, collision, lighting, particles, procedural assets | `game.py`, `renderer.py`, `asset_manager.py`, `audio_manager.py`, `camera.py`, `iso.py`, `flashlight.py`, `visual_enhancement.py` |
| `entities/` | Game objects | `player.py`, `zombie.py`, `weapon.py`, `bullet.py`, `pickup.py` |
| `systems/` | Rules and behaviour | `enemy_ai.py`, `navigation.py`, `combat.py`, `progression.py`, `journal.py`, `survival.py`, `survival_events.py`, `horror_director.py`, `horde_director.py`, `weather.py`, `inventory.py`, `save_manager.py`, `world_manager.py` |
| `world/` | Map generation and world data | `map_generator.py`, `map_data.py`, `terrain.py`, `environment.py`, `obstacles.py` |
| `graphics/` | Quality presets and ordered render passes | `quality_settings.py`, `render_pipeline.py` |
| `ui/` | Screens and widgets | `main_menu.py`, `hud.py`, `inventory_menu.py`, `journal_menu.py`, `pause_menu.py`, `settings_menu.py`, `game_over.py`, `radar.py` |
| `tools/` | Developer diagnostics | smoke test, frame-time benchmark |
| `tests/` | Headless regression suites | journal, landmarks, progression, attachments, save, AI, radar, rendering |

### 3.3 Design rules

- **World space and screen space are separate.** Collision, AI, and gameplay
  use world coordinates; `engine/iso.py` and `Camera` convert only at the render
  boundary.
- **Direct rendering.** No GLSL, OpenGL context, ModernGL executor, or
  full-screen post-processing pipeline.
- **Bounded cost.** Cached sprites, bounded transform caches, particle caps,
  cached HUD plates, and distance-based AI level of detail.
- **Defensive saves.** Loading rejects malformed or wrong-version files and
  sanitizes optional journal/progression fields.

---

## 4. Rendering and atmosphere

- Procedural, cached sprites: tree variants, ground tiles, rocks, bushes, the
  shrine, pond/lily pads, bridge, waterfall, and the four landmark structures.
- Depth-sorted isometric rendering with zoom-consistent scaling.
- Night lighting: near-total darkness, radial player light, directional
  flashlight beam, environmental lights, fireflies and embers.
- Weather: clear → mist → light rain → heavy rain with wind, lightning, thunder,
  and camera shake. Around the pond the cycle escalates into a thunderstorm:
  heavy varied rain, gust-driven foliage, pond impact rings and lightning
  reflections, distance-delayed thunderclaps, and clap-synchronised render-only shake.
- Quality presets: Low, Medium, High, Ultra, plus adaptive Auto mode.
- Animation: gait-driven walk/run/idle/attack/reload/death states with
  cross-fades.

### Performance note

Profiling showed flashlight beam tracing dominated render cost because every
ray sample probed a 3 × 3 neighbourhood and evaluated obstacle distances at a
fixed step. The beam now registers each blocker in every tile cell its circle
overlaps, walks rays cell-by-cell with a DDA traversal, performs exact
segment/circle intersection only in traversed cells, and caches per-tile height
normals. In the headless benchmark this reduced high-quality frame cost from
roughly 68 ms to roughly 19 ms on the development machine (about 15 FPS to
about 53 FPS headless at 1280 × 720). Medium measured roughly 18 ms and Low
roughly 9 ms. These are headless software-surface numbers and must be
re-measured on the target hardware; the 50–60 FPS target is not claimed as
universally achieved.

---

## 5. Controls

| Input | Action |
|---|---|
| W A S D / arrow keys | Move |
| Mouse | Aim |
| Left mouse button | Fire |
| Left Shift | Sprint |
| Left Ctrl | Crouch |
| R | Reload |
| 1 / 2 / 3 | Select weapon |
| F | Toggle flashlight |
| B | Install spare flashlight cell |
| Q | Melee |
| G | Throw grenade |
| H | Use medkit |
| X / V | Eat food / drink water |
| C | Craft medkit (3 scrap) |
| N | Craft ammunition (4 scrap) |
| I / Tab | Field inventory |
| J | Survivor journal |
| M | Toggle radar |
| Esc / P | Pause |
| F1 | Debug overlay |
| F2 | Subsystem/frame-time diagnostics |
| F3 | Toggle adaptive quality |

---

## 6. Testing and diagnostics

```bash
python -m pytest -q
python tools_smoke_test.py
python -m tools.bench_frametimes
```

The current suite covers journal discovery/persistence, landmark reachability
and loot, attachment pickup/install, crafting, survivor levels/perks, save
sanitization, event variants, radar drawing, audio synthesis, AI perception,
rendering, animation, and existing gameplay systems.

`tools_smoke_test.py` drives the real `Game` through menu, gameplay, low HP,
journal, crafting, settings, and save. `tools/bench_frametimes.py` reports
asset-build time and average/p95/1%-low frame times per quality preset.

CI runs on Ubuntu with headless SDL. The game itself targets Windows 10/11 and
has been exercised in the development environment on Windows 11.

---

## 7. Known limitations

- Frame-rate targets depend on hardware; only headless measurements are
  recorded, and the game should be profiled on the target i5-1235U / Intel UHD
  machine before making release claims.
- The AI level-of-detail step intentionally trades distant update frequency for
  cost; distant infected still move at the correct average speed.
- The journal is read-only. There is no quest or ending system.
- There is no packaged Windows executable or release pipeline.
- Large modules (`asset_manager.py`, `renderer.py`, `game.py`) remain the main
  maintainability cost.

---

## 8. Development guidelines

1. Keep gameplay, AI, and collision in world space.
2. Put tunables in `config.py`; avoid hidden constants.
3. Ship a headless test with every new system.
4. Keep the game launchable at every commit.
5. Optimise from measurements and record them; never claim an unmeasured frame
   rate.
6. Update the README and this overview when controls, features, or architecture
   change.
7. Never commit generated files (`__pycache__`, screenshots, saves).

---

*Verification note: the 226-test result and smoke test were produced from the
current working tree on 12 Dec 2026. Hardware-specific FPS remains a target,
not a guarantee.*
