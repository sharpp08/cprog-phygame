"""Survivor journal: landmark discovery, bestiary and run notes.

The journal is deliberately headless: it ingests the world and alive entities,
and the UI only renders its state.  Everything persisted is JSON-safe so a
run can be resumed without regenerating discoveries.
"""
from __future__ import annotations

import math
from typing import Dict, List, Optional


class Journal:
    """Tracks explored landmarks, kills per archetype and run notes."""

    DISCOVERY_RADIUS = 3.4
    SCAN_INTERVAL = 0.28
    MAX_NOTES = 40

    # Short field-guide text for every infected archetype. The journal only
    # reveals an entry once that archetype has been encountered.
    BESTIARY = {
        "regular": ("Regular Infected", "Standard melee unit. Baseline speed and hp."),
        "ranger": ("Ranger Cabin", "Keeps distance to fire rifle shots. Low hp, retreats if closed in."),
        "survey": ("Survey Camp", "Aggressive hazmat runner. Rushes straight in with high speed."),
        "relay": ("Relay Station", "Tactical flanker. Circles to the side or back and alerts nearby infected."),
        "bunker": ("Flooded Bunker", "Heavy resilient brute. Slow, high hp, area knock-back and stagger immune."),
        "shrine": ("Sacred Pond and Shrine", "Fanatical caster. Fires piercing red crescent slashes and heals nearby infected."),
        "stone": ("Stone Routes", "Rock-thrower. Throws arcing stones from mid distance using obstacles for cover."),
        "waterfall": ("Waterfall", "Aquatic sprinter. Moves faster on water tiles and attacks with a water-wave lunge."),
    }
    LANDMARK_ORDER = ("ranger_cabin", "survey_camp", "relay_station",
                      "military_bunker")

    def __init__(self, seed: Optional[int] = None) -> None:
        self.discovered: set = set()
        self.kills: Dict[str, int] = {}
        self.notes: List[str] = []
        self.landmarks: Dict[str, dict] = {}
        self._scan_timer = 0.0
        self.notes.append("Day one. The forest swallowed the road behind me.")

    # ------------------------------------------------------------------
    def bind_world(self, world) -> None:
        """Cache landmark records for discovery and UI rendering."""
        self.landmarks = {
            str(record.get("id")): dict(record)
            for record in getattr(world, "landmarks", ()) or ()
        }

    # ------------------------------------------------------------------
    def discover(self, landmark_id: str) -> Optional[dict]:
        landmark_id = str(landmark_id)
        if landmark_id in self.discovered:
            return None
        if landmark_id not in self.landmarks:
            return None
        self.discovered.add(landmark_id)
        record = self.landmarks[landmark_id]
        self.add_note(f"Discovered {record.get('name', landmark_id)}.")
        return record

    def add_note(self, note: str) -> None:
        note = str(note).strip()
        if not note:
            return
        self.notes.append(note)
        if len(self.notes) > self.MAX_NOTES:
            del self.notes[:len(self.notes) - self.MAX_NOTES]

    def record_kill(self, zombie) -> None:
        ztype = str(getattr(zombie, "ztype", "regular"))
        self.kills[ztype] = int(self.kills.get(ztype, 0)) + 1
        if self.kills[ztype] == 1 and ztype in self.BESTIARY:
            title = self.BESTIARY[ztype][0]
            self.add_note(f"Bestiary entry recorded: {title}.")

    def record_wave(self, wave: int) -> None:
        if wave >= 2:
            self.add_note(f"Survived wave {int(wave)}.")

    # ------------------------------------------------------------------
    def update(self, dt: float, player, world=None,
               audio=None) -> List[dict]:
        """Scan for nearby undiscovered landmarks; returns new records."""
        self._scan_timer = max(0.0, self._scan_timer - max(0.0, float(dt)))
        if self._scan_timer > 0.0 or player is None:
            return []
        self._scan_timer = self.SCAN_INTERVAL
        found = []
        r2 = self.DISCOVERY_RADIUS ** 2
        for landmark_id, record in self.landmarks.items():
            if landmark_id in self.discovered:
                continue
            dx = float(record.get("x", 0.0)) - player.x
            dy = float(record.get("y", 0.0)) - player.y
            if dx * dx + dy * dy <= r2:
                discovered = self.discover(landmark_id)
                if discovered is not None:
                    found.append(discovered)
        return found

    # ------------------------------------------------------------------
    @property
    def discovery_count(self) -> int:
        return len(self.discovered)

    @property
    def total_landmarks(self) -> int:
        return len(self.landmarks)

    def landmark_records(self) -> List[dict]:
        """Ordered landmark records: discovered first, then nearby unknowns."""
        known = [self.landmarks[key] for key in self.LANDMARK_ORDER
                 if key in self.landmarks]
        known += [record for key, record in self.landmarks.items()
                  if key not in self.LANDMARK_ORDER]
        return known

    def bestiary_records(self) -> List[tuple]:
        rows = []
        for ztype, (title, text) in self.BESTIARY.items():
            count = int(self.kills.get(ztype, 0))
            rows.append((title, text, count))
        return rows

    # ------------------------------------------------------------------
    def to_dict(self) -> dict:
        return {
            "discovered": sorted(self.discovered),
            "kills": {str(k): int(v) for k, v in sorted(self.kills.items())},
            "notes": list(self.notes[-self.MAX_NOTES:]),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Journal":
        journal = cls()
        if not isinstance(data, dict):
            return journal
        discovered = data.get("discovered", ())
        if isinstance(discovered, (list, tuple, set)):
            journal.discovered = {str(item) for item in discovered}
        kills = data.get("kills", {})
        if isinstance(kills, dict):
            for key, value in kills.items():
                try:
                    journal.kills[str(key)] = max(0, int(value))
                except (TypeError, ValueError):
                    continue
        notes = data.get("notes", ())
        if isinstance(notes, (list, tuple)):
            cleaned = [str(note)[:220] for note in notes
                       if isinstance(note, str) and note.strip()]
            journal.notes = cleaned[-journal.MAX_NOTES:]
        if not journal.notes:
            journal.notes = ["The pages are damp, but still readable."]
        return journal


def landmark_distance(player, record) -> float:
    """Convenience helper used by the compass/HUD."""
    return math.hypot(float(record.get("x", 0.0)) - player.x,
                      float(record.get("y", 0.0)) - player.y)
