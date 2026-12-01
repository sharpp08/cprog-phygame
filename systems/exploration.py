"""Discoverable forest locations, gated access and paced world events."""
from __future__ import annotations

import math
import random


class ExplorationSystem:
    """Small exploration layer that reuses the generated world and grid.

    Locations are anchored to existing landmarks, then nudged to nearby clear
    ground. Rewards are deterministic and discovered state is save-friendly.
    """

    def __init__(self, world, grid, seed: int = 8128) -> None:
        self.world = world
        self.grid = grid
        self.rng = random.Random(seed)
        self.keys: set[str] = set()
        self.discovered: set[str] = set()
        self.event_timer = self.rng.uniform(55.0, 85.0)
        self.event_cooldown = 0.0
        self.events_seen = 0
        self.sites = self._build_sites()

    def _clear_position(self, anchor, offsets):
        ax, ay = anchor
        for dx, dy in offsets:
            x, y = int(round(ax + dx)), int(round(ay + dy))
            if 1 <= x < self.world.W - 1 and 1 <= y < self.world.H - 1:
                if not self.grid.is_blocked(x, y):
                    return (float(x) + 0.5, float(y) + 0.5)
        x, y = self.grid.find_clear_tile(anchor)
        return float(x) + 0.5, float(y) + 0.5

    def _build_sites(self):
        offsets = [(0, 0), (2, 0), (-2, 0), (0, 2), (0, -2),
                   (3, 2), (-3, 2), (3, -2), (-3, -2),
                   (4, 0), (0, 4), (-4, 0), (0, -4)]
        specs = [
            ("survivor_camp", "Abandoned Survivor Camp", self.world.start,
             "A cold campfire and a weatherproof supply case. You find a bunker access key.",
             "key"),
            ("abandoned_cabin", "Abandoned Cabin", self.world.ruin,
             "The cabin has been ransacked, but a medical cache remains beneath the floorboards.",
             "medkit"),
            ("underground_bunker", "Underground Bunker",
             self.world.waterfall,
             "The bunker door unlocks. Inside, sealed stores contain ammunition and emergency supplies.",
             "bunker"),
            ("ritual_site", "Ritual Site", self.world.shrine,
             "The stones vibrate beneath your hand. A hidden field recording describes the shrine seal.",
             "ritual"),
        ]
        sites = []
        used = []
        for site_id, name, anchor, description, reward in specs:
            candidates = offsets + [(6, 3), (-6, 3), (6, -3), (-6, -3)]
            pos = self._clear_position(anchor, candidates)
            if any(math.hypot(pos[0] - x, pos[1] - y) < 3.0
                   for x, y in used):
                pos = self._clear_position((anchor[0] + 5, anchor[1] + 5),
                                           candidates)
            used.append(pos)
            sites.append({"id": site_id, "name": name, "pos": pos,
                          "description": description, "reward": reward})
        return sites

    def nearest_site(self, x: float, y: float, radius: float = 2.2):
        candidates = []
        for site in self.sites:
            if site["id"] in self.discovered:
                continue
            distance = math.hypot(x - site["pos"][0], y - site["pos"][1])
            if distance <= radius:
                candidates.append((distance, site))
        return min(candidates, key=lambda item: item[0])[1] if candidates else None

    def interact(self, x: float, y: float, survival=None, player=None):
        site = self.nearest_site(x, y)
        if site is None:
            return None
        site_id = site["id"]
        if site_id == "underground_bunker" and "bunker_key" not in self.keys:
            return "BUNKER LOCKED — FIND THE ACCESS KEY AT THE ABANDONED CAMP"
        self.discovered.add(site_id)
        reward = site["reward"]
        if reward == "key":
            self.keys.add("bunker_key")
            return site["description"]
        if survival is not None:
            if reward == "medkit":
                survival.medkits = min(9, survival.medkits + 1)
                if hasattr(survival, "add_food"):
                    survival.add_food(1)
                if hasattr(survival, "add_water"):
                    survival.add_water(1)
            elif reward == "bunker":
                survival.add_grenades(1)
                survival.add_scrap(4)
                survival.add_battery_cells(1)
                if hasattr(survival, "add_food"):
                    survival.add_food(2)
                if hasattr(survival, "add_water"):
                    survival.add_water(2)
                if player is not None:
                    player.weapon.install_attachment("scope")
                    player.weapon.install_attachment("suppressor")
            elif reward == "ritual":
                survival.add_scrap(2)
        return site["description"]

    def update(self, dt: float, player, progression, controller=None):
        dt = max(0.0, min(float(dt), 0.25))
        self.event_timer -= dt
        self.event_cooldown = max(0.0, self.event_cooldown - dt)
        if self.event_timer > 0 or self.event_cooldown > 0:
            return None
        self.event_timer = self.rng.uniform(65.0, 105.0)
        self.event_cooldown = 30.0
        self.events_seen += 1
        events = [
            "A weak distress signal crackles somewhere beyond the trees.",
            "A pale light moves between the trunks, then vanishes.",
            "You find fresh footprints leading away from the path.",
            "An abandoned campfire is still warm.",
        ]
        if controller is not None and getattr(controller, "noise_timer", 0) > 0:
            events.append("Something answers the sound you made from far away.")
        message = self.rng.choice(events)
        progression.notify(message, 4.0)
        return message

    def visible_sites(self, player, reveal_radius: float = 12.0):
        visible = []
        for site in self.sites:
            distance = math.hypot(player.x - site["pos"][0],
                                  player.y - site["pos"][1])
            if site["id"] in self.discovered or distance <= reveal_radius:
                visible.append(site)
        return visible

    def to_dict(self):
        return {"keys": sorted(self.keys),
                "discovered": sorted(self.discovered),
                "events_seen": int(self.events_seen)}

    def restore(self, data):
        if not isinstance(data, dict):
            return
        valid = {site["id"] for site in self.sites}
        self.keys = {str(key) for key in data.get("keys", [])
                     if str(key) in ("bunker_key",)}
        self.discovered = {str(site_id) for site_id in data.get("discovered", [])
                           if str(site_id) in valid}
        self.events_seen = max(0, int(data.get("events_seen", 0)))
