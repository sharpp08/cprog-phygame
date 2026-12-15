# 🌲 WHEN THE WOODS BLEED
### Isometric 2.5D Zombie Survival Horror

> No rescue is coming. The horde never ends. How long will you survive?

**WHEN THE WOODS BLEED** is an in-development, single-player isometric survival-horror shooter built with Python and Pygame-ce. Explore a hostile forest, scavenge supplies, fight increasingly dangerous infected, and survive endless waves. The run ends only when the player dies.

> **Development status:** Active development. Features documented here reflect the current project implementation; balance, assets, and controls may change as development continues.
>
> **Latest documented update:** December 15, 2026 — real-time in-engine opening cinematic, plus sanity and infected aggression, weighted zombie loot, custom gameplay cursor, and monster audio. See [Latest Update and Known Issues](#latest-update-and-known-issues).

---

## Table of Contents

- [Game Overview](#game-overview)
- [World and Visual Design](#world-and-visual-design)
- [Gameplay Features](#gameplay-features)
- [Controls](#controls)
- [Weapons, Equipment, and Survival](#weapons-equipment-and-survival)
- [Character Animations](#character-animations)
- [Menus and Settings](#menus-and-settings)
- [Atmosphere and Rendering](#atmosphere-and-rendering)
- [Technology and Project Structure](#technology-and-project-structure)
- [Setup and Installation](#setup-and-installation)
- [Testing and Development](#testing-and-development)
- [Assets and Licensing](#assets-and-licensing)

## Game Overview

| Category | Details |
|---|---|
| Title | WHEN THE WOODS BLEED |
| Genre | Survival horror / zombie action shooter |
| Perspective | Isometric 2.5D |
| Language | Python |
| Framework | Pygame-ce |
| Rendering | Direct Pygame software rendering (no shaders or OpenGL dependency) |
| Target platform | Windows 10/11 |
| Game mode | Single-player endless survival |
| Simulation target | 60 updates per second; rendering is capped separately |
| Status | In development |

## World and Visual Design

The game takes place in a vast overgrown forest. Its visual identity uses a dark, moonlit palette with muted greens, deep blue-green shadows, weathered earth, and restrained amber light. Landmarks are environmental set dressing and navigation references, never story objectives.

### Endless forest environment
- **Expanded playable world:** A seeded 96 × 96 tile forest with interconnected trails, remote clearings, multiple ruined sites, and exploration routes.
- **Physical woodland:** Tree trunks use circular collision, with solid rocks and fallen logs; dense vegetation and roots add traversable ground detail.
- **Rolling terrain:** A smooth elevation field subtly offsets the ground, characters, and environmental objects.

The environment is built from procedural and cached game assets rather than using a static screenshot as the playable background. Its landmarks and visual elements include:

- **Four explorable landmark sites:** Ranger Cabin, Survey Camp, Relay Station, and Flooded Bunker. Each has a solid clearing footprint, a connecting spur trail, a unique weapon-attachment cache, and a journal entry.
- **Ancient wooden shrine:** A small shrine with a distinctive red roof, serving as a focal point in the forest.
- **Forest clearing:** An open, overgrown space framed by dense trees and vegetation.
- **Sacred pond:** Green water, lily pads, reflective highlights, and a surrounding natural edge.
- **Stone routes and bridge areas:** Paths that connect the forest spaces and landmarks.
- **Waterfall and water features:** Animated water details, ripples, and mist.
- **Dense woodland:** Layered trees, rocks, bushes, roots, grass, and natural obstacles.

### Main menu atmosphere

The main menu uses a moonlit clearing, layered tree silhouettes, a pond, worn trails, drifting ground fog, and subtle cloud movement. Its status panel presents the endless survival directive. The menu retains **New Game**, **Continue**, **Settings**, and **Exit**.

## Gameplay Features

### Movement and combat

- Isometric player movement using WASD or the arrow keys.
- Mouse-directed aiming and left-click shooting.
- Walking, sprinting, and crouching, with movement easing and collision-aware animation.
- Weapon selection, ammunition management, and reloading.
- Projectile collision with enemies and solid world obstacles.
- Melee attacks and throwable grenades.
- Health, damage feedback, and survival resources.
- Flashlight-driven sanity: darkness steadily lowers sanity; keeping a working flashlight on slowly restores it.
- A custom in-game aiming reticle replaces the operating-system pointer during active gameplay.

### Sanity & Psychological Horror System

- **Sanity Bar & Mechanics:** Starts at 100%. Darkness and unlit survival steadily erode sanity (down to 0%), while a working flashlight with battery power slowly steadies and restores sanity. Sanity never exceeds 100% or falls below 0%.
- **Mental Condition States & HUD:** Integrated into the survival HUD with animated bar eases and condition color coding:
  - **70–100% (Stable):** Normal calm mental condition.
  - **40–69% (Unsettled):** Slight purple tint and mind-fracturing warnings.
  - **20–39% (Dangerous):** Red warning indication and agitated infected aggression.
  - **0–19% (Critical):** Flashing critical warning and BERSERK state for relentless hords.
- **Monster Aggression System:** As sanity collapses (`sanity_pressure = 1.0 - sanity / 100.0`), monsters become significantly more dangerous and unpredictable:
  - **Medium Sanity:** Faster movement speeds and more persistent pursuit.
  - **Low Sanity:** Shorter attack cooldowns, increased damage intensity, and unpredictable weaving/wobbling movement during pursuit.
  - **Critical Sanity:** Relentless berserk state with maximum aggression and attack intensity.
- **Flashlight Importance:** Essential for psychological survival. Depleted batteries cannot restore sanity, forcing strategic resource management and battery replacements (**B** key).
- **Save & Load Integration:** Fully persists sanity across save games with automatic migration and backward compatibility for older save files (defaulting to 100% sanity).

The game includes multiple infected archetypes with different movement and combat characteristics, including regular infected, Runners, Brutes/Tanks, Crawlers, Exploders, Stalkers, Screamers, and Armored infected.

Current enemy and horror behaviors include:

- Detection and pursuit, with solid geometry blocking line of sight.
- Player visibility and noise affected by crouching, flashlight use, and weather.
- Sound tracking and alerts shared between nearby infected (enemy AI only; there is no player investigation mechanic).
- Gunfire-attracted horde pressure and managed spawn pacing.
- Different enemy durability, speed, and special behaviors.
- Low sanity increases infected pursuit speed, attack frequency and damage, and detection range; their pursuit movement also becomes less predictable.
- An adaptive horror director that responds to nearby threats, player condition, ammunition pressure, noise, and survival time.
- Environmental audio cues and tension/recovery pacing.

### Endless survival loop

- **Infinite waves:** The opening infected are wave 1. Once the active horde is cleared, a short recovery window begins before the next wave.
- **Escalating pressure:** Wave size and per-enemy health, damage, and movement speed increase progressively. The game has no maximum wave.
- **Enemy variety:** Faster and specialist infected are introduced as the run progresses, with heavy and armored types appearing later.
- **Noise attracts hordes:** Sustained gunfire can draw additional infected from safe spawn lanes. Crouching and careful movement remain useful.
- **Zombie scavenging:** defeated infected can drop supplies, including ammunition for the currently equipped weapon, flashlight cells, or medkits. Drops are chance-based.
- **Scavenge and craft:** Collect ammunition, food, water, medical supplies, flashlight cells, grenades, and scrap. Use scrap to craft medkits (**C**), reserve ammunition (**N**), or a grenade; supply drops replenish the forest during long runs.
- **Random survival events:** Distress signals can draw infected, strange lights can signal a Stalker, supply drops scatter caches, and a hunting pack can pick up the survivor's scent.
- **Field weapon upgrades:** Four landmark caches hold one unique attachment each — scope, suppressor, extended magazine, and reinforced spring. Install them from the inventory onto the equipped weapon.
- **Survivor levels:** Kills award XP. Each level grants a permanent perk (Vitality, Marksman, Fleet Footed, or Field Medic) that persists in the save.
- **Run records:** The game tracks wave, kills, score, survival time, level, and perks, and saves personal bests between runs.
- **Death ends the run:** There is no campaign objective, final boss, victory screen, or final wave.

### Exploration and progression

- **Four explorable landmark sites:** Ranger Cabin, Survey Camp, Relay Station, and Flooded Bunker. Each occupies a solid clearing, connects to the trail network, carries its own cached loot, and is rendered with procedural art.
- **Survivor journal:** Walking within a few tiles of a landmark records it automatically. Press **J** to browse landmark lore, the infected bestiary, field notes, and remaining sites. The journal is saved with the run.
- **Field weapon upgrades:** Carry attachments in the pack and install them from the field inventory (**I** / **Tab**) onto the equipped weapon. A suppressor also reduces the noise radius of each shot; the extended magazine enlarges capacity; the scope tightens spread; the reinforced spring shortens reloads.
- **Survivor levels and perks:** Experience from kills raises the survivor level. Perks apply automatically and permanently for the run: Vitality (+12 max health), Marksman (+8% damage), Fleet Footed (+5% movement speed), and Field Medic (+18% medkit healing).
- Collect scrap from defeated enemies to craft medkits, ammunition, and grenades.
- Maintain flashlight charge and replace depleted cells.
- Save/load supports player progress, survival resources, attachments, journal discoveries, level, XP, and perks.
- Endless, progressively harder infected waves with short recovery windows between hordes.
- Enemy archetypes enter the spawn pool as survival time and wave count increase.
- Run statistics and persistent personal bests for highest wave, score, survival time, and total kills.
- Death is the only run-ending condition; there is no final wave, campaign ending, or victory state.

## Controls

The following are the current keyboard and mouse controls.

| Input | Action |
|---|---|
| **W / A / S / D** or **Arrow keys** | Move |
| **Mouse movement** | Aim |
| **Left mouse button** | Fire current weapon |
| **Left Shift / Right Shift** | Sprint (consumes stamina) |
| **Left Ctrl / Right Ctrl** | Crouch (slower movement, reduced noise and visibility) |
| **1 / 2 / 3** | Select weapon slot |
| **R** | Reload |
| **F** | Toggle flashlight |
| **B** | Replace flashlight cell |
| **Q** | Melee attack |
| **G** | Throw grenade |
| **H** | Use a medkit (restores up to 40 HP) |
| **X** | Eat a carried ration (restores hunger) |
| **V** | Drink carried water (restores thirst) |
| **C** | Craft a medkit (costs 3 scrap) |
| **N** | Craft reserve ammunition for the equipped weapon (costs 4 scrap) |
| **I / Tab** | Open the field inventory; install attachments and craft there |
| **J** | Open the survivor journal |
| **M** | Show or hide the field radar |
| **Esc / P** | Pause or open the pause menu |
| **F1** | Toggle debug display |
| **F2** | Toggle subsystem profiler and print frame-time diagnostics |
| **F3** | Toggle automatic graphics quality |

Some actions require the relevant item or resource. For example, battery replacement requires a spare cell, grenade throwing requires a grenade, and medkit use requires a stored medkit and missing health.

## Weapons, Equipment, and Survival

### Weapons

The player can switch between available weapon slots with **1**, **2**, and **3**. The weapon set includes a pistol, shotgun, and assault rifle. Each weapon has its own firing characteristics, ammunition, reload behavior, and audio feedback.

### Equipment

| Equipment | Key | Current behavior |
|---|---|---|
| Knife / melee | **Q** | Close-range directional strike with a cooldown; the equipped firearm remains selected |
| Grenade | **G** | Throws toward the current aim direction; detonates after a short fuse and damages nearby infected |
| Medkit | **H** | Consumes a stored medkit to restore up to 40 HP |
| Craft medkit | **C** | Uses 3 scrap to craft and store a medkit |
| Craft ammunition | **N** | Uses 4 scrap for reserve rounds for the equipped weapon |
| Craft grenade | Inventory | Uses 5 scrap to assemble a grenade from the field inventory |
| Flashlight | **F** | Illuminates the surroundings and consumes battery charge while active |
| Spare flashlight cell | **B** | Replaces the depleted/low cell when a spare is available |

Equipment counts and survival information are shown in the HUD. Pickups and saved game data preserve supported inventory and resource state.

### Weapon attachments

Each of the four landmark caches contains one unique attachment. Pick it up, then open the field inventory and install it on the currently equipped weapon. Only one of each attachment type can be fitted to a given weapon.

| Attachment | Effect |
|---|---|
| Scope | Tightens bullet spread |
| Suppressor | Reduces the gunshot noise radius and duration |
| Extended magazine | Increases magazine capacity by 50% (once) |
| Reinforced spring | Shortens reload time and quickens cycling |

### Journal and survivor progression

- The journal records landmarks, bestiary kills, and short field notes; it is read-only and pauses gameplay while open.
- Killing infected awards XP. Level thresholds increase each level, and every level grants one permanent run perk.
- Perks modify the player automatically: **Vitality** adds 12 maximum health, **Marksman** raises weapon damage by 8%, **Fleet Footed** raises movement speed by 5%, and **Field Medic** increases medkit healing by 18% per stack.
- Journal discoveries, level, XP, and perk counts are stored in the save file.

### Survival mechanics

- **Health:** Damage reduces player health; temporary invulnerability prevents consecutive hits from registering instantly.
- **Stamina:** Sprinting consumes stamina. Resting allows it to recover; sprinting is restricted when exhausted.
- **Stealth:** Crouching slows movement, reduces footstep noise, and makes the player harder for infected to detect.
- **Flashlight battery:** The flashlight drains while active. Turning it off conserves charge; spare cells can be collected and installed.
- **Sanity:** Sanity starts at 100. With the flashlight off, it decreases by 1.6 points per second; with the flashlight on, it recovers by 1 point per second, up to 100. When sanity is low, the HUD warns that the survivor's mind is fracturing; at critical sanity it warns that infected are agitated. The infected become more aggressive as sanity falls.
- **Zombie loot:** Each defeated infected has a 58% chance to drop one item. The current weighted selection is 55% weapon-matched ammunition, 25% flashlight battery cells, or 20% medkit. These weights apply when a drop occurs.
- **Scrap and crafting:** Scrap collected from defeated enemies can be spent on medkits, reserve ammunition, or grenades.
- **Noise signature:** Gunfire emits a real noise event; a suppressor shrinks both its radius and duration, so stealth builds are meaningfully quieter.

## Character Animations

Player animation states are separated so actions do not incorrectly reuse locomotion frames:

- **Idle:** Dedicated idle animation.
- **Walking:** Dedicated movement cycle.
- **Running:** Dedicated sprint cycle.
- **Crouching:** Separate crouch-down transition, crouch-idle loop, and crouch-up transition.
- **Firing:** Dedicated firing sprite animation while shooting.
- **Reloading:** Dedicated reload sprite animation while reloading.
- **Damage and death:** Separate reaction states.

The player animation system blends between states and uses actual collision-resolved movement to drive locomotion, helping prevent foot sliding when blocked by obstacles. Crouch animation uses a smaller fitted sprite scale so it remains visually consistent with the other player poses.

The infected also have distinct movement cycles and animation styles suited to their archetypes.

## Menus and Settings

### Main menu

- **New Game** starts a new run.
- **Continue** loads an available save; it is disabled when no save is present.
- **Settings** opens the configuration screen.
- **Exit** closes the game.

The game opens with a real-time, in-engine cinematic rendered with the same forest, renderer, lighting, weather, and audio used in gameplay. It plays once per launch and fades directly into the main menu. Press **Esc** or **Space** to skip it. The sequence is assembled from project assets, so it also continues to the menu when optional audio or sprite files are missing.

A loading screen is shown while startup assets are prepared, followed by the opening cinematic and the main menu presentation.

### Settings

The settings interface is organized into **Sound & Camera** and **Display & Graphics** sections.

| Setting | Behavior |
|---|---|
| Master volume | Adjusts overall audio level |
| Music volume | Adjusts music independently |
| SFX volume | Adjusts sound effects independently |
| Camera zoom | Changes camera zoom within the supported range |
| Resolution | Cycles through supported display resolutions |
| Fullscreen | Toggles fullscreen mode |
| Graphics quality | Selects Low, Medium, High, Ultra, or Auto (adaptive) |

Settings are saved separately from the game save in `saves/settings.json` and loaded on startup. Audio and camera changes apply as they are adjusted; display and graphics changes are applied through the settings workflow.

## Atmosphere and Rendering

The renderer combines cached procedural assets with atmospheric effects designed for the forest setting.

- Layered forest silhouettes and detailed environmental objects.
- Isometric terrain, depth sorting, and camera-aware visibility.
- Nighttime color grading, ambient darkness, and a directional flashlight.
- Cached fog and ground mist, fireflies, rain, lightning, and lightweight Pygame overlays.
- Animated water ripples, waterfall mist, leaves, dust, embers, and foliage movement.
- Dynamic weather including mist, rain, wind gusts, lightning, and synthesized thunder.
- A pond thunderstorm that layers heavier, varied rain, gusting foliage, rain-impact rings and lightning sheen on the water, distance-delayed near/far thunder, and clap-synchronised camera shake applied as one rigid, whole-pixel translation to the composed world frame; world coordinates and screen-space HUD placement are not modified.
- Quality presets that scale visual effects for different hardware.
- Direct software rendering without GLSL, OpenGL, ModernGL, or full-screen post-processing.

The HUD is rendered after the atmospheric scene effects so that gameplay information remains readable.

## Latest Update and Known Issues

### December 15, 2026 — real-time opening cinematic

- Replaced the optional pre-rendered MP4 startup trailer with a real-time, in-engine opening cinematic. It reuses the playable forest world, renderer, dynamic lighting, weather, character and infected sprites, and audio manager.
- The sequence runs for about 41 seconds across seven scenes: darkness and forest reveal, the forgotten forest, an infected silhouette, the shrine, a flashlight reveal and monster impact, the title reveal, and a cross-fade into the main menu.
- **Esc** or **Space** skips the sequence immediately. The cinematic plays once per launch and does not replay when returning to the menu from a run.
- Removed the obsolete trailer pipeline (`cinematic/`, `make_cinematic.py`, and `WTWB_CINEMATIC_TRAILER.mp4`) and the optional `ffpyplayer` playback dependency.

### December 14, 2026 — gameplay and presentation updates

- Added a sanity meter to the gameplay HUD. Sanity drains while the flashlight is off and recovers while it is on; the value is included in run saves and restored when continuing a run. Older saves without a sanity field start at full sanity.
- Connected sanity to infected behavior. As sanity falls, infected pursue faster, move less predictably, detect the survivor from farther away, and attack more frequently and forcefully. The HUD displays escalating warnings at low and critical sanity.
- Added chance-based loot to defeated infected: a 58% drop chance, with weapon-matched ammunition, flashlight cells, and medkits selected using the configured weights.
- Added a custom aiming cursor while playing; the normal operating-system pointer is retained in menus.
- Added custom zombie groan and Screamer vocal assets with synthesized fallback sounds. Zombie sound playback is reduced relative to the other sound effects.

These are source-level implementation notes. Automated tests and in-game visual/audio behavior still need to be checked on the target machine after pulling the branch.

### Thunderclap camera-shake correction

The December 12, 2026 update (`a289567`) corrected the camera-shake composition:

- The renderer applies shake once to the completed world image, after world-anchored layers (including lightning) have been drawn and before screen-space UI.
- The translation uses whole-pixel offsets so the world moves together rather than individual world objects being displaced independently.
- Exposed edge strips are filled per axis to avoid covering valid rows or columns.
- The shake envelope respects its configured duration, returns exactly to zero at rest, and resets when gameplay is not active.
- Camera projection, object renderers, world positions, and collision data are not changed by the shake effect.
- The HUD and menus remain in screen space and do not shake.

### Current validation

On December 13, 2026, the local test run reported **222 passed**. The run also emitted 72 deprecation warnings from the use of `pygame.image.tostring` in graphics tests; these were warnings, not test failures.

### Known visual regressions

The following issues were reported after the latest update and are **not yet confirmed fixed**:

- Pond/water rendering is not displaying correctly.
- The intended dark environmental lighting/ambient forest brightness effect is missing.

Do not treat either issue as resolved based only on passing automated tests. Both require a visual in-game verification after their fixes.

## Technology and Project Structure

### Technology stack

| Technology | Purpose |
|---|---|
| Python 3.12 | Primary language used for development |
| Pygame-ce | Window, input, rendering, and audio |
| NumPy | Numerical and image-processing operations |
| Git / GitHub | Version control and source hosting |

### Main directories

```text
cprog-phygame/
├── main.py                 # Application entry point
├── config.py               # Shared configuration and tuning
├── engine/                 # Game loop, camera, renderer, assets, audio, input
├── entities/               # Player, enemies, weapons, bullets, pickups
├── systems/                # Combat, AI, inventory, survival, progression, saves
├── world/                  # Map, terrain, environment, obstacles
├── ui/                     # Menus, HUD, settings, loading screen
├── graphics/               # Lightweight quality and render support
├── assets/                 # Sprites, references, audio, and other assets
├── tests/                  # Automated tests
└── .github/workflows/      # CI workflows
```

The codebase is organized by responsibility so that gameplay systems, world simulation, rendering, and interface code can be maintained independently.

## Setup and Installation

### Requirements

- Windows 10 or Windows 11.
- Python 3.12 (recommended for the current development environment).
- Git.
- pip.

### 1. Clone the repository

```bash
git clone https://github.com/sharpp08/cprog-phygame.git
cd cprog-phygame
```

### 2. Create and activate a virtual environment

PowerShell:

```powershell
python -m venv .venv
.venv\\Scripts\\Activate.ps1
```

Command Prompt:

```cmd
python -m venv .venv
.venv\\Scripts\\activate.bat
```

### 3. Install dependencies

```bash
python -m pip install --upgrade pip
pip install -e .
```

The authoritative dependency list is `pyproject.toml` (Python 3.12, pygame-ce 2.5.8, NumPy 2.5.4). There is no `requirements.txt`.

### 4. Launch the game

```bash
python main.py
```

If PowerShell blocks virtual-environment activation, use the appropriate execution policy for your machine or activate the environment through Command Prompt.

## Testing and Development

Run the automated test suite from the repository root:

```bash
python -m pytest -q
```

`python -m unittest discover -v` also works for the `unittest`-based modules. The suite runs headlessly; set `SDL_VIDEODRIVER=dummy` and `SDL_AUDIODRIVER=dummy` if your environment needs it.

Compile-check the Python source files:

```bash
python -m compileall -q .
```

Use **F1** to inspect the live renderer counters and **F2** to print subsystem timings, frame-time percentiles, estimated 1%-low FPS, and process memory (where available). The game prebuilds Python bytecode and procedural assets during startup; no graphics context or shader compilation is performed.

Two headless diagnostics are available:

```bash
python tools_smoke_test.py
python -m tools.bench_frametimes
```

`tools_smoke_test.py` drives the real `Game` through menu, gameplay, journal, crafting, settings, and save. `tools/bench_frametimes.py` reports average/p95 frame times at each quality preset. Recent profiling found flashlight beam tracing dominated frame cost; the spatial hash now registers blockers in every overlapped cell, rays walk cells with a DDA traversal instead of fixed-distance point samples, and per-tile normals are cached. That cut the measured high-quality headless frame cost from about 68 ms to about 19 ms at 1280 × 720. Frame rate still depends on hardware: verify on the target machine rather than treating headless numbers as a guarantee.

**Automatic graphics quality** is enabled by default. It lowers the active
quality only after sustained frame-work pressure and restores it gradually
when there is sustained headroom; the selected graphics preset remains the
maximum quality it may restore to. Press **F3** to toggle Auto mode. Press
**F2** to print subsystem timings, frame-time percentiles, estimated 1%-low
FPS, and process memory (where the operating system exposes it).

The repository includes a GitHub Actions workflow for automated checks. A successful code update should still be tested in the actual game, particularly for rendering, animation transitions, settings changes, and combat interactions. Performance depends on the user's hardware and scene complexity; no universal FPS guarantee is made.

### Development guidelines

1. Keep gameplay calculations in world space and rendering/UI placement in the appropriate coordinate space.
2. Keep systems modular and avoid unnecessary dependencies.
3. Preserve the separation between idle, locomotion, firing, and reload animations.
4. Profile performance before removing visual features or adding costly effects.
5. Verify third-party asset licenses before redistribution.
6. Update this README when controls or implemented features change.
7. Do not describe planned or untested behavior as verified.

## Assets and Licensing

Use original, properly licensed, or public-domain assets. Verify redistribution rights for sprites, textures, audio, fonts, and other third-party resources before including them in public releases. Keep source references and license information with the project where appropriate.

The forest-shrine reference is a visual guide. The playable world is assembled from game terrain, objects, and procedural assets rather than using the reference image as a flat background.

## Repository

**GitHub:** https://github.com/sharpp08/cprog-phygame

---

<p align="center">
<strong>WHEN THE WOODS BLEED</strong><br>
<em>No rescue is coming. The horde never ends. How long will you survive?</em>
</p>
