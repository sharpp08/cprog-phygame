# WHEN THE WOODS BLEED — Cinematic Trailer System

This module contains the isolated cinematic direction, rendering, post-processing, and audio pipeline used to generate **`WTWB_CINEMATIC_TRAILER.mp4`** (1920×1080 @ 24 FPS, 2.39:1 widescreen letterbox, H.264 / AAC).

It directly drives the game's actual renderer, asset manager, lighting system, and particle engine headlessly without modifying gameplay code or altering the core game systems.

---

## Architecture Overview

```
cinematic/
├── __init__.py           # Package marker
├── stage.py              # Headless Pygame driver for world/renderer/entities/lighting
├── director.py           # Shot list (16 shots across 6 scenes), camera paths, timing
├── look.py               # Post-processing: film grade, volumetric fog, bloom, DOF, grain
├── typography.py         # Interstitial cards, title and tagline compositing
├── audio.py              # Synchronized multi-track audio mixer (game audio + SFX + sub-bass)
├── preview.py            # Look-dev tool to render and review specific timeline stills
├── make_trailer.py       # Master render script with visible real-time progress and FFmpeg pipe
└── README.md             # This documentation
```

### Trailer Scenes (77.40s total runtime)

1. **Scene 1 — The Forest (0.00s – 12.50s)**:
   - Elevated slow-gliding view over the dark forest canopy, pond, and lantern-lit stone shrine.
   - Atmospheric ambient rain, distant rolling thunder, and the first card: *"THE FOREST HAS BEEN WAITING."*
2. **Scene 2 — Something Is Wrong (12.50s – 26.90s)**:
   - Abandoned game landmarks: Ranger Cabin, Survey Camp, Relay Station (with lightning strike), and Flooded Bunker.
3. **Scene 3 — The Survivor (26.90s – 40.90s)**:
   - Close survivor shots at zoom 2.45–2.80× showcasing authentic running, idle, scanning, and flashlight beam exploration.
4. **Scene 4 — The Infected (40.90s – 53.90s)**:
   - Atmospheric encounter on the pond dock: distant silhouettes, infected clawing up from the earth/mist, and a lunging fast zombie in the beam.
   - Second card: *"AND IT KNOWS YOUR NAME."*
5. **Scene 5 — The Encounter (53.90s – 66.40s)**:
   - Panicked pursuit through the woods, close-quarters firefight with shotgun and pistol blasts, frantic reload sequence, and desperate retreat before a hard cut to black.
6. **Scene 6 — Title Reveal (66.40s – 77.40s)**:
   - Hard blackout, followed by a massive cinematic trailer impact as **WHEN THE WOODS BLEED** strikes the screen over the darkened shrine altar.
   - Flanking hairline rules and tagline: *"THE FOREST REMEMBERS."*

---

## How to Regenerate the Trailer

To render and encode the full video from scratch:

```bash
python -m cinematic.make_trailer
```

Or specify a custom output path:

```bash
python -m cinematic.make_trailer output_video.mp4
```

### Rendering Progress

The generator prints real-time progress to the terminal:
- Current scene title & shot name
- Frames rendered and total frame count (`[ 840/1858]`)
- Percentage completed (`45.2%`)
- Instant rendering FPS
- Elapsed time and estimated remaining time (ETA)
- FFmpeg encoding status

Temporary audio files are created in the system temp directory and cleaned up automatically upon completion.

---

## How to Review Specific Stills (Look-Dev)

To render single still frames at specific timeline timestamps for QA:

```bash
python -m cinematic.preview 7.0 14.6 21.9 37.5 42.0 50.5 59.0 72.0
```

Stills are saved as 1920×1080 JPEGs in `%TEMP%\wtwb_preview\still_XX.XX.jpg`.

---

## Audio Design

`cinematic/audio.py` loads the game's authored audio files from `assets/audio/`:
- `main_menu.ogg` (melodic dark ambient piano and strings)
- `gameplay.ogg` (driving combat rhythm and tension)
- `thunder_far.ogg` & `thunder_near.ogg` (lightning impacts)
- `shotgun_shot.ogg`, `pistol_shot.ogg` (combat gunfire)
- `shotgun_reload.ogg`, `pistol_reload.ogg` (mechanical weapon handling)
- `walk_loop.ogg` (footsteps on wet ground)

It combines them with procedurally generated sub-bass BRAAMs, rising tension glides, organic heartbeats, and monster snarls, mastered with soft-knee limiting to 16-bit 44.1 kHz stereo PCM.
