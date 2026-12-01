# Real-time field radar

The gameplay HUD includes a compact cached overview of the 96 × 96 forest. It shows
terrain, paths, water, the starting camp, known major landmarks and the player's
live position. Nearby active infected that are already pursuing, investigating,
searching or attacking are shown as threat pips; distant or idle infected are not
revealed, preserving the survival-horror stealth loop.

Press **M** during gameplay to show or hide the radar. The terrain texture is
rebuilt only when a new world is loaded, not every frame.
