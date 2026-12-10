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
             survival=None) -> bool:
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
            },
            "survival": {
                "stamina": survival.stamina if survival else 100.0,
                "scrap": survival.scrap if survival else 0,
                "flashlight_battery": survival.flashlight_battery if survival else 100.0,
                "flashlight_on": survival.flashlight_on if survival else True,
                "battery_cells": survival.battery_cells if survival else 2,
                "medkits": survival.medkits if survival else 1,
                "grenades": survival.grenades if survival else 2,
                "hunger": survival.hunger if survival else 100.0,
                "thirst": survival.thirst if survival else 100.0,
                "food": survival.food if survival else 2,
                "water": survival.water if survival else 2,
            },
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
        # Legacy clue, shrine, phase and exploration data are intentionally
        # ignored. A loaded run resumes as an ordinary endless survival run.
        data["progression"] = {
            "score": max(0, int(progression.get("score", 0))),
            "kills": max(0, int(progression.get("kills", 0))),
            "time": max(0.0, float(progression.get("time", 0.0))),
            "wave": max(1, int(progression.get("wave", 1))),
        }
        return data
