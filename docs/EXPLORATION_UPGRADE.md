# Exploration upgrade

The exploration layer adds four optional landmark sites to the seeded 96 × 96
forest. They are places to find, not story objectives: the run remains endless
survival, and death is still the only ending.

| Site | Kind | Unique cache |
|---|---|---|
| Ranger Cabin | `cabin` | Scope attachment |
| Survey Camp | `tent` | Reinforced spring attachment |
| Relay Station | `relay` | Suppressor attachment |
| Flooded Bunker | `bunker` | Extended magazine attachment |

Each site:

- Sits in an authored clearing with a small solid 2 × 2 footprint.
- Connects to the trail network with a carved spur, verified reachable from the
  starting camp for the seeded world.
- Carries a unique attachment plus a few themed supplies.
- Has a journal record with lore and a radar marker.

## Discovery

Walk within `Journal.DISCOVERY_RADIUS` (3.4 tiles) of a site and it is recorded
automatically. Discovery plays a chime and shows a short notification. The
journal scan runs on a 0.28 s interval so it costs almost nothing per frame.

Press **J** to open the survivor journal. The overlay lists every landmark
(discovered sites show their name and lore; unknown sites are marked
`UNCHARTED SITE`), the infected bestiary, and recent field notes. It pauses the
world while open and is read-only.

## Persistence

`journal.to_dict()` stores discovered IDs, bestiary kill counts, and notes. The
save manager writes it alongside player, survival, and progression data.
`Journal.from_dict()` rejects malformed entries and keeps older saves without a
journal block valid.

## Relationship to the old exploration director

The earlier key/bunker interaction and clue-hunt code has been removed. The
current event director schedules only ambient survival events (distress, lights,
caches, supply drops, and hunting packs) and never advances a story objective.
