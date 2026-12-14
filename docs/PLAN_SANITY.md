# SANITY & PSYCHOLOGICAL HORROR SYSTEM PLANNING

## Overview
We will expand and polish the existing sanity system in **WHEN THE WOODS BLEED** to create a complete psychological horror gameplay mechanic while preserving all existing working mechanics, architecture, assets, controls, and tests.

## Planned Improvements & Components

1. **Sanity Bar & Mechanics (`systems/survival.py`)**
   - Start at 100% (already initialized).
   - Decrease gradually when flashlight is off or battery is empty.
   - Recover slowly when flashlight is on AND battery > 0% (`self.flashlight_battery > 0.0`).
   - Clamped strictly between 0% and 100% (`max(0.0, min(100.0, ...))`).
   - Smooth animated bar transitions in HUD (`ui/hud.py`).
   - Color-coded mental condition states:
     - 70–100%: Stable (normal/calm color, e.g. soft teal/grey-green).
     - 40–69%: Unsettled (slightly purple/magenta tint).
     - 20–39%: Dangerous (red warning tint).
     - 0–19%: Critical / Berserk (flashing red warning tint, BERSERK warning for monsters).

2. **Monster Aggression System (`systems/enemy_ai.py`)**
   - Built on existing `sanity_pressure = 1.0 - max(0.0, min(100.0, self.sanity)) / 100.0`.
   - High sanity (70-100%): Normal movement, standard perception range, standard attack cooldown.
   - Medium sanity (40-69%): Faster zombies (`spd_mult = 1.0 + 0.35 * sanity_pressure`), more persistent pursuit, increased detection range.
   - Low sanity (20-39%): Extremely aggressive, shorter attack cooldowns (`z.attack_cd * (1.0 - 0.20 * sanity_pressure)`), unpredictable weave movement (`sanity_pressure > 0.25`).
   - Critical sanity (0-19%): Berserk state (`BERSERK` warning in HUD, maximum aggression, speed multiplier boost, reduced attack cooldown, increased damage intensity).

3. **Psychological Horror Effects & Visuals (`ui/hud.py`, `engine/renderer.py`, `systems/horror_director.py` or runtime in game)**
   - Screen-edge darkness / vignette scaling with low sanity (`sanity_pressure`).
   - Subtle camera distortion / subtle periodic camera pulse or heartbeat audio cues / low-sanity visual flickers / edge vignette darkening.
   - Environmental whispers / distant silhouettes / audio tension cues when sanity < 30%.
   - Non-intrusive: never obscure entire screen, no continuous blinding blur, fully readable and performance-friendly (60+ FPS).

4. **Flashlight Importance**
   - Darkness drains sanity.
   - Flashlight ON restores sanity IF battery > 0%. If battery is 0%, flashlight is forced off and sanity drains in darkness.
   - Existing battery replacement (`B` key / spare cells) and toggle (`F` key) fully preserved.

5. **HUD Improvements (`ui/hud.py`)**
   - SANITY percentage and animated bar.
   - Mental condition label (STABLE / UNSETTLED / DANGEROUS / CRITICAL).
   - Critical sanity warnings & BERSERK warning when monsters become agitated.

6. **Save & Load Integration (`systems/save_manager.py`, `engine/game.py`)**
   - Save current sanity in `survival` dict.
   - Restore sanity when loading saved game.
   - Compatible with older saves without sanity data (defaults to 100%).
   - Sanity preserved across scene transitions.

7. **Unit Tests & Validation (`tests/test_horror_systems.py`)**
   - Add comprehensive tests covering all sanity rules:
     - Decreases when flashlight is off.
     - Recovers when flashlight is on and has battery.
     - Never exceeds 100% or drops below 0%.
     - Zombie aggression increases as sanity decreases.
     - Critical sanity activates berserk behavior.
     - Save/load preserves sanity correctly with legacy compatibility.
   - Run `python -m unittest discover -v` and `python -m compileall -q .`.

8. **Git & Documentation**
   - Work on `fix/pond-water-rendering` branch.
   - Update `README.md` with new sanity mechanics, monster aggression levels, and psychological horror effects.
