# Real-time field radar

The gameplay HUD includes a compact cached overview of the 96 × 96 forest. It
shows terrain, paths, water, the player's live position, and nearby threats.

Press **M** during gameplay to show or hide the radar. The terrain texture is
rebuilt only when a new world is loaded, not every frame.

## Threat information

- Active infected that are pursuing, investigating, searching, stalking, or
  attacking within 14 world tiles appear as red pips.
- The closest threat projects a dashed ring showing its actual detection range,
  so the survivor can see how much ground still separates them from being seen.
- A closer ping and crosshair appear for threats within 8 tiles.
- The header reports the nearest threat bearing (`THREAT N/NE/E/...`) and the
  number of nearby threats.

Idle, distant, and still-emerging infected are not revealed, preserving the
survival-horror stealth loop.

## Landmarks

Landmark markers come from `world.landmarks`:

- Undiscovered sites are dim, hollow dots.
- Sites recorded in the survivor journal are bright, outlined dots.
- The journal is optional; passing `journal=None` keeps the radar usable.

## Performance

The radar builds its terrain surface once per world key and reuses cached fonts
and its translucent overlay. Per-frame cost is limited to the player marker, a
handful of landmark dots, and nearby threat pips.
