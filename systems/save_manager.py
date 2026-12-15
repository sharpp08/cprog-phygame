"""Atomic, validated run saves and persistent endless-survival records."""
from __future__ import annotations

import json
import math
import os
import tempfile
from typing import Optional

import config

SAVE_VERSION = 2
SAVE_FILE = "save.json"
RECORDS_FILE = "survival_records.json"
KNOWN_PERKS = {"vitality", "marksman", "fleet", "field_medic"}


def _safe_int(value, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _safe_float(value, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


class SaveManager:
    def __init__(self, save_dir: str = config.SAVE_DIR) -> None:
        self.save_dir = os.path.abspath(os.path.expanduser(save_dir))
        os.makedirs(self.save_dir, exist_ok=True)
        self.path = os.path.join(self.save_dir, SAVE_FILE)
        self.records_path = os.path.join(self.save_dir, RECORDS_FILE)

    @staticmethod
    def _atomic_json(path: str, data: dict) -> bool:
        temp_path = None
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with tempfile.NamedTemporaryFile(
                    "w", encoding="utf-8", dir=os.path.dirname(path),
                    prefix=".save-", suffix=".tmp", delete=False) as handle:
                temp_path = handle.name
                json.dump(data, handle, indent=2, allow_nan=False)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp_path, path)
            return True
        except (OSError, TypeError, ValueError):
            if temp_path and os.path.exists(temp_path):
                try:
                    os.remove(temp_path)
                except OSError:
                    pass
            return False

    def save(self, player, progression, settings: dict,
             survival=None, journal=None) -> bool:
        """Persist a resumable run without any story/clue state."""
        data = {
            "version": SAVE_VERSION,
            "world": {"width": config.MAP_W, "height": config.MAP_H},
            "player": player.to_dict(),
            "progression": {
                "score": int(progression.score),
                "kills": int(progression.kills),
                "time": float(progression.time),
                "wave": max(1, int(progression.wave)),
                "level": max(1, int(getattr(progression, "level", 1))),
                "xp": max(0, int(getattr(progression, "xp", 0))),
                "xp_to_next": max(1, int(getattr(
                    progression, "xp_to_next", 30))),
                "perks": {str(key): max(0, int(value))
                          for key, value in getattr(
                              progression, "perks", {}).items()
                          if key in KNOWN_PERKS
                          and isinstance(value, (int, float))},
            },
            "survival": {
                "stamina": survival.stamina if survival else 100.0,
                "scrap": survival.scrap if survival else 0,
                "flashlight_battery": survival.flashlight_battery if survival else 100.0,
                "flashlight_on": survival.flashlight_on if survival else True,
                "sanity": survival.sanity if survival else 100.0,
                "battery_cells": survival.battery_cells if survival else 2,
                "medkits": survival.medkits if survival else 1,
                "grenades": survival.grenades if survival else 2,
                "hunger": survival.hunger if survival else 100.0,
                "thirst": survival.thirst if survival else 100.0,
                "food": survival.food if survival else 2,
                "water": survival.water if survival else 2,
            },
            "journal": journal.to_dict() if journal is not None else {},
            "settings": settings if isinstance(settings, dict) else {},
        }
        return self._atomic_json(self.path, data)

    def record_run(self, progression) -> dict:
        """Update persistent personal bests after a run ends."""
        records = self.load_records()
        records["best_wave"] = max(int(records.get("best_wave", 0)),
                                   int(progression.wave))
        records["best_score"] = max(int(records.get("best_score", 0)),
                                    int(progression.score))
        records["best_time"] = max(float(records.get("best_time", 0.0)),
                                   float(progression.time))
        records["total_runs"] = max(0, int(records.get("total_runs", 0))) + 1
        records["total_kills"] = max(0, int(records.get("total_kills", 0))) + int(progression.kills)
        self._atomic_json(self.records_path, records)
        return records

    def load_records(self) -> dict:
        defaults = {"best_wave": 0, "best_score": 0, "best_time": 0.0,
                    "total_runs": 0, "total_kills": 0}
        try:
            with open(self.records_path, encoding="utf-8") as handle:
                saved = json.load(handle)
            if not isinstance(saved, dict):
                return defaults
            for key in defaults:
                if key in saved:
                    defaults[key] = saved[key]
        except (OSError, ValueError, TypeError, json.JSONDecodeError):
            pass
        return defaults

    def has_save(self) -> bool:
        return os.path.isfile(self.path)

    def delete(self) -> None:
        try:
            os.remove(self.path)
        except FileNotFoundError:
            pass

    def load(self) -> Optional[dict]:
        """Load current or legacy v1 saves; discard story-only fields."""
        if not os.path.isfile(self.path):
            return None
        try:
            with open(self.path, encoding="utf-8") as handle:
                data = json.load(handle)
        except (json.JSONDecodeError, OSError, UnicodeDecodeError):
            return None
        if not isinstance(data, dict) or data.get("version") not in (1, SAVE_VERSION):
            return None
        player = data.get("player")
        progression = data.get("progression")
        if not isinstance(player, dict) or not isinstance(progression, dict):
            return None
        if not all(key in player for key in ("x", "y", "hp", "weapons")):
            return None
        if not isinstance(player.get("weapons"), list):
            return None
        try:
            x, y, hp = (float(player[key]) for key in ("x", "y", "hp"))
            if not all(math.isfinite(value) for value in (x, y, hp)) or hp <= 0:
                return None
        except (TypeError, ValueError):
            return None
        data["version"] = SAVE_VERSION
        data["settings"] = data.get("settings", {})
        if not isinstance(data["settings"], dict):
            data["settings"] = {}
        data["survival"] = data.get("survival", {})
        if not isinstance(data["survival"], dict):
            data["survival"] = {}
        data["journal"] = data.get("journal", {})
        if not isinstance(data["journal"], dict):
            data["journal"] = {}
        # Optional player progression fields are clamped here so a corrupted
        # save cannot crash world restoration later.
        player["max_hp"] = max(
            config.PLAYER_MAX_HP,
            min(400.0, _safe_float(
                player.get("max_hp", config.PLAYER_MAX_HP),
                config.PLAYER_MAX_HP)))
        player["damage_multiplier"] = max(
            0.5, min(4.0, _safe_float(
                player.get("damage_multiplier", 1.0), 1.0)))
        player["speed_multiplier"] = max(
            0.5, min(2.0, _safe_float(
                player.get("speed_multiplier", 1.0), 1.0)))
        player["heal_multiplier"] = max(
            1.0, min(3.0, _safe_float(
                player.get("heal_multiplier", 1.0), 1.0)))
        attachments = player.get("attachments", {})
        sanitized_attachments = {}
        if isinstance(attachments, dict):
            for key, value in attachments.items():
                key = str(key)
                if key not in config.ATTACHMENT_TYPES:
                    continue
                count = max(0, min(9, _safe_int(value, 0)))
                if count:
                    sanitized_attachments[key] = count
        player["attachments"] = sanitized_attachments
        # Legacy clue, shrine, phase and exploration data are intentionally
        # ignored. A loaded run resumes as an ordinary endless survival run.
        perks = progression.get("perks", {})
        if not isinstance(perks, dict):
            perks = {}
        data["progression"] = {
            "score": max(0, _safe_int(progression.get("score", 0))),
            "kills": max(0, _safe_int(progression.get("kills", 0))),
            "time": max(0.0, _safe_float(progression.get("time", 0.0))),
            "wave": max(1, _safe_int(progression.get("wave", 1), 1)),
            "level": max(1, min(999, _safe_int(
                progression.get("level", 1), 1))),
            "xp": max(0, _safe_int(progression.get("xp", 0))),
            "xp_to_next": max(1, _safe_int(
                progression.get("xp_to_next", 30), 30)),
            "perks": {str(k): max(0, min(99, _safe_int(v, 0)))
                      for k, v in perks.items()
                      if k in KNOWN_PERKS and isinstance(v, (int, float))},
        }
        return data
