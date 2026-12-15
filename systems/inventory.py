"""Item / pickup application: turning ground loot into player changes."""
from __future__ import annotations

from entities.pickup import Pickup
from entities.player import Player
from entities.weapon import Weapon
import random


def roll_zombie_loot(weapon_kind: str = "pistol", rng=random,
                     drop_chance: float = 0.58):
    """Return one zombie loot id, or None when the corpse drops nothing.

    Ammo matches the player's currently equipped weapon. The injected RNG
    keeps drop behavior deterministic in tests.
    """
    if rng.random() >= max(0.0, min(1.0, float(drop_chance))):
        return None
    return rng.choices(
        (f"ammo_{weapon_kind}", "battery", "medkit"),
        weights=(0.55, 0.25, 0.20),
        k=1,
    )[0]


def apply_pickup(player: Player, pickup: Pickup, audio=None, survival=None) -> None:
    ptype = pickup.ptype
    spec = pickup.spec
    if ptype.startswith("ammo"):
        kind = ptype.split("_", 1)[1]
        target = None
        for w in player.weapons:
            if w.kind == kind:
                target = w
                break
        if target is None:
            target = Weapon(kind)
            player.add_weapon(target)
        target.add_reserve(pickup.value)
    elif ptype == "battery" and survival is not None:
        survival.add_battery_cells(pickup.value)
    elif ptype == "medkit" and survival is not None:
        survival.medkits = min(9, survival.medkits + 1)
    elif ptype == "grenade" and survival is not None:
        survival.add_grenades(pickup.value)
    elif ptype == "food" and survival is not None:
        survival.add_food(pickup.value)
    elif ptype == "water" and survival is not None:
        survival.add_water(pickup.value)
    elif ptype.startswith("attachment_"):
        player.add_attachment(ptype.split("_", 1)[1])
    elif ptype.startswith("weapon"):
        kind = ptype.split("_", 1)[1]
        if not player.has_weapon(kind):
            player.add_weapon(Weapon(kind))
    if audio:
        audio.play("pickup")
    pickup.taken = True
