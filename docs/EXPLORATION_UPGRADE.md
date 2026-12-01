# Exploration upgrade

The exploration layer adds four interactable locations anchored to the generated
forest's existing landmarks:

- Abandoned survivor camp: grants the underground bunker access key.
- Abandoned cabin: contains a medical cache.
- Underground bunker: locked until the camp key is found; grants grenades,
  scrap and a flashlight cell.
- Ritual site: provides environmental story text and a small scrap reward.

Press **E** near a site. If no site is in range, the existing clue interaction
continues to work. Sites are shown on the field radar when discovered or when
the survivor is within 12 world tiles. They are not rendered as new 3D buildings;
the current implementation uses world-position interactions and radar markers
so it does not disturb the existing art, collision, or navigation systems.

The exploration director also schedules occasional distress signals, distant
lights, footprints and other forest events. The event timer is deliberately
slow and has a cooldown to avoid stacking scares during combat.

Discovered sites, keys and event count are included in save data. Existing
version-1 saves remain valid because the exploration block is optional.
