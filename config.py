"""CPROG PHYGAME - Global configuration and tuning constants.

Central place for all adjustable values. Modules import from here so the
game's balance, resolution and behaviour can be tuned in one location.
"""
from __future__ import annotations

import os

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))

def _user_data_dir() -> str:
    """Return a writable per-user data directory (safe for packaged builds)."""
    override = os.environ.get("CPROG_PHYGAME_DATA_DIR")
    if override:
        return os.path.abspath(os.path.expanduser(override))
    if os.name == "nt":
        base = os.environ.get("APPDATA") or os.path.join(
            os.path.expanduser("~"), "AppData", "Roaming")
    else:
        base = os.environ.get("XDG_DATA_HOME") or os.path.join(
            os.path.expanduser("~"), ".local", "share")
    return os.path.join(base, "CPROG-PhyGame")

DATA_DIR = _user_data_dir()
SAVE_DIR = DATA_DIR
ASSET_DIR = os.path.join(PROJECT_ROOT, "assets")

# ---------------------------------------------------------------------------
# Window / display
# ---------------------------------------------------------------------------
DEFAULT_RES = (1280, 720)
MIN_RES = (960, 540)
MAX_RES = (1920, 1080)
RESDIC = {
    "800x450": (800, 450),
    "960x540": (960, 540),
    "1280x720": DEFAULT_RES,
    "1600x900": (1600, 900),
    "1920x1080": (1920, 1080),
}
FPS = 60
MAX_RENDER_FPS = 120  # render cap; simulation remains fixed at 60 Hz
WINDOW_TITLE = "CPROG PHYGAME - Isometric Zombie Survival"

# Graphics quality levels (direct Pygame rendering; no post-processing):
#   low      - minimal particles, no fireflies/mist/sway, coarse flashlight
#   medium   - fireflies, water animation, mist and foliage sway
#   high     - full particle density and a finer flashlight beam
#   ultra    - densest particles and the finest flashlight beam
QUALITY = ("low", "medium", "high", "ultra")

# ---------------------------------------------------------------------------
# Isometric projection (2:1 diamond tiles)
#   screen_x = (world_x - world_y) * SCALE_X
#   screen_y = (world_x + world_y) * SCALE_Y - world_z * HEIGHT_SCALE
# ---------------------------------------------------------------------------
TILE_W = 64          # full diamond width in pixels
TILE_H = 32         # full diamond height in pixels
SCALE_X = TILE_W / 2.0    # 32
SCALE_Y = TILE_H / 2.0    # 16
HEIGHT_SCALE = 1.0       # world Z -> pixels
SCALE_Z = HEIGHT_SCALE    # obstacle Z offset used by the renderer

# ---------------------------------------------------------------------------
# Map / world
# ---------------------------------------------------------------------------
MAP_W = 96         # expanded forest width in tiles
MAP_H = 96         # expanded forest height in tiles

# Tile / surface kinds
T_GRASS = 0
T_DIRT = 1
T_PATH = 2
T_WATER = 3
T_BRIDGE = 4
T_LILY = 5
T_ROCK = 6         # water edge / rock ledge

# Pond surface palette. The water body is drawn as one flat-coloured,
# seam-free isometric surface by the environment renderer.
WATER_COLOR = (52, 120, 132)
WATER_EDGE_COLOR = (44, 96, 110)
WATER_RAIN_RIPPLE = (176, 212, 228)
WATER_LIGHTNING_SHEEN = (210, 234, 252)

# Thunderstorm event. The storm is guaranteed while the player is near the
# pond, then eases away naturally as they leave (existing weather continues
# everywhere else). Distances are in tile units.
STORM_POND_RADIUS = 9.0       # extra tiles around the pond that hold the storm
STORM_FLASH_MIN_GAP = 4.5     # seconds between lightning strikes (min)
STORM_FLASH_MAX_GAP = 11.0    # seconds between lightning strikes (max)
STORM_THUNDER_TILE_DELAY = 0.032  # stylised sound travel per tile
STORM_THUNDER_MAX_DELAY = 2.8     # clamp so thunder never feels disconnected

# Obstacle classes (grid collision)
BLOCK_NONE = 0
BLOCK_SOLID = 1
BLOCK_WATER = 2    # water is solid for ground movement (can't wade)
BLOCK_TREE = 3     # tree trunks use circular collision but remain nav blockers
TERRAIN_HEIGHT_SCALE = 3.2

# ---------------------------------------------------------------------------
# Camera
# ---------------------------------------------------------------------------
CAM_MIN_ZOOM = 0.6
CAM_MAX_ZOOM = 1.8
CAM_DEFAULT_ZOOM = 1.15
CAM_FOLLOW_SMOOTH = 4.0      # higher = snappier follow
CAM_MARGIN = 4.0            # world-space clamp margin around the map


# ---------------------------------------------------------------------------
# Player
# ---------------------------------------------------------------------------
PLAYER_WALK_SPEED = 3.2     # world tiles / second
PLAYER_RUN_SPEED = 5.6
PLAYER_TURN_SMOOTH = 20.0   # direction smoothing
PLAYER_MAX_HP = 100
PLAYER_INVULN = 0.6        # seconds of i-frames after being hit
PLAYER_RADIUS = 0.42      # collision radius in tiles

# ---------------------------------------------------------------------------
# Weapons  (tunable stats, referenced by entities.weapon)
# ---------------------------------------------------------------------------
WEAPONS = {
    "pistol": {
        "name": "Pistol", "fire_mode": "semi", "damage": 24,
        "fire_rate": 3.0,           # shots / second
        "range": 16.0,              # tiles
        "mag_size": 12, "reserve_max": 60,
        "reload_time": 1.1, "spread": 0.02, "pellets": 1,
        "bullet_speed": 26.0, "recoil": 0.10, "ammo_type": "pistol",
        "color": (210, 190, 150),
    },
    "shotgun": {
        "name": "Shotgun", "fire_mode": "semi", "damage": 14,
        "fire_rate": 1.4,
        "range": 8.0,
        "mag_size": 6, "reserve_max": 24,
        "reload_time": 1.9, "spread": 0.34, "pellets": 7,
        "bullet_speed": 22.0, "recoil": 0.5, "ammo_type": "shotgun",
        "color": (230, 170, 110),
    },
    "rifle": {
        "name": "Assault Rifle", "fire_mode": "auto", "damage": 16,
        "fire_rate": 9.0,
        "range": 20.0,
        "mag_size": 30, "reserve_max": 120,
        "reload_time": 2.2, "spread": 0.05, "pellets": 1,
        "bullet_speed": 34.0, "recoil": 0.07, "ammo_type": "rifle",
        "color": (190, 200, 220),
    },
}
WEAPON_ORDER = ("pistol", "shotgun", "rifle")

# ---------------------------------------------------------------------------
# Zombies
# ---------------------------------------------------------------------------
ZOMBIE_TYPES = {
    "regular": {
        "hp": 60, "speed": 1.6, "damage": 10, "attack_cd": 0.9,
        "range": 1.0, "color": (110, 140, 90), "score": 10,
        "radius": 0.42, "detect": 11.0, "label": "Regular Infected",
        "attack_kind": "melee", "preferred_range": 0.9, "projectile_speed": 0.0, "projectile_damage": 0,
        "windup": 0.2, "hitbox": 0.42, "water_speed_mult": 1.0, "stagger_immune": False,
    },
    "ranger": {
        "hp": 45, "speed": 1.5, "damage": 12, "attack_cd": 1.4,
        "range": 7.0, "color": (120, 145, 130), "score": 25,
        "radius": 0.38, "detect": 14.0, "label": "Ranger Cabin",
        "attack_kind": "ranged_hitscan", "preferred_range": 6.5, "projectile_speed": 28.0, "projectile_damage": 12,
        "windup": 0.5, "hitbox": 0.38, "water_speed_mult": 1.0, "stagger_immune": False,
    },
    "survey": {
        "hp": 50, "speed": 3.2, "damage": 9, "attack_cd": 0.5,
        "range": 1.0, "color": (190, 150, 80), "score": 20,
        "radius": 0.35, "detect": 16.0, "label": "Survey Camp",
        "attack_kind": "melee", "preferred_range": 0.8, "projectile_speed": 0.0, "projectile_damage": 0,
        "windup": 0.15, "hitbox": 0.35, "water_speed_mult": 1.0, "stagger_immune": False,
    },
    "relay": {
        "hp": 55, "speed": 2.4, "damage": 11, "attack_cd": 0.8,
        "range": 1.1, "color": (95, 115, 130), "score": 28,
        "radius": 0.38, "detect": 12.0, "label": "Relay Station",
        "attack_kind": "melee", "preferred_range": 0.9, "projectile_speed": 0.0, "projectile_damage": 0,
        "windup": 0.2, "hitbox": 0.38, "water_speed_mult": 1.0, "stagger_immune": False,
    },
    "bunker": {
        "hp": 260, "speed": 0.85, "damage": 28, "attack_cd": 1.6,
        "range": 1.4, "color": (70, 85, 80), "score": 55,
        "radius": 0.65, "detect": 11.0, "label": "Flooded Bunker",
        "attack_kind": "melee", "preferred_range": 1.2, "projectile_speed": 0.0, "projectile_damage": 0,
        "windup": 0.4, "hitbox": 0.65, "water_speed_mult": 1.0, "stagger_immune": True,
    },
    "shrine": {
        "hp": 75, "speed": 1.3, "damage": 15, "attack_cd": 1.5,
        "range": 5.5, "color": (165, 85, 95), "score": 45,
        "radius": 0.4, "detect": 15.0, "label": "Sacred Pond and Shrine",
        "attack_kind": "projectile_slash", "preferred_range": 4.5, "projectile_speed": 12.0, "projectile_damage": 15,
        "windup": 0.4, "hitbox": 0.4, "water_speed_mult": 1.0, "stagger_immune": False,
    },
    "stone": {
        "hp": 150, "speed": 1.1, "damage": 20, "attack_cd": 1.8,
        "range": 6.0, "color": (110, 110, 115), "score": 40,
        "radius": 0.52, "detect": 13.0, "label": "Stone Routes",
        "attack_kind": "projectile_lob", "preferred_range": 5.0, "projectile_speed": 10.0, "projectile_damage": 20,
        "windup": 0.45, "hitbox": 0.52, "water_speed_mult": 1.0, "stagger_immune": False,
    },
    "waterfall": {
        "hp": 65, "speed": 2.2, "damage": 14, "attack_cd": 0.7,
        "range": 1.8, "color": (80, 130, 160), "score": 32,
        "radius": 0.38, "detect": 14.0, "label": "Waterfall",
        "attack_kind": "wave_cone", "preferred_range": 1.2, "projectile_speed": 16.0, "projectile_damage": 14,
        "windup": 0.25, "hitbox": 0.38, "water_speed_mult": 1.25, "stagger_immune": False,
    },
    "fast": {
        "hp": 38, "speed": 4.5, "damage": 13, "attack_cd": 0.48,
        "range": 1.0, "color": (175, 125, 75), "score": 24,
        "radius": 0.32, "detect": 19.0, "label": "Runner",
        "attack_kind": "melee", "preferred_range": 0.75, "projectile_speed": 0.0, "projectile_damage": 0,
        "windup": 0.10, "hitbox": 0.32, "water_speed_mult": 1.0, "stagger_immune": False,
    },
    "tank": {
        "hp": 360, "speed": 0.72, "damage": 34, "attack_cd": 1.8,
        "range": 1.55, "color": (65, 78, 72), "score": 85,
        "radius": 0.72, "detect": 12.0, "label": "Brute Tank",
        "attack_kind": "melee", "preferred_range": 1.35, "projectile_speed": 0.0, "projectile_damage": 0,
        "windup": 0.55, "hitbox": 0.72, "water_speed_mult": 0.8, "stagger_immune": True,
    },
    "crawler": {
        "hp": 48, "speed": 1.9, "damage": 12, "attack_cd": 0.72,
        "range": 0.9, "color": (125, 105, 80), "score": 18,
        "radius": 0.30, "detect": 10.0, "label": "Crawler",
        "attack_kind": "melee", "preferred_range": 0.7, "projectile_speed": 0.0, "projectile_damage": 0,
        "windup": 0.16, "hitbox": 0.30, "water_speed_mult": 1.0, "stagger_immune": False,
    },
    "exploder": {
        "hp": 72, "speed": 2.0, "damage": 38, "attack_cd": 1.2,
        "range": 1.45, "color": (190, 105, 55), "score": 35,
        "radius": 0.46, "detect": 13.0, "label": "Exploder",
        "attack_kind": "melee", "preferred_range": 1.0, "projectile_speed": 0.0, "projectile_damage": 0,
        "windup": 0.65, "hitbox": 0.46, "water_speed_mult": 1.0, "stagger_immune": False,
    },
    "screamer": {
        "hp": 58, "speed": 1.45, "damage": 8, "attack_cd": 1.0,
        "range": 1.0, "color": (155, 75, 105), "score": 42,
        "radius": 0.36, "detect": 22.0, "label": "Screamer",
        "attack_kind": "melee", "preferred_range": 0.9, "projectile_speed": 0.0, "projectile_damage": 0,
        "windup": 0.2, "hitbox": 0.36, "water_speed_mult": 1.0, "stagger_immune": False,
    },
    "armored": {
        "hp": 220, "speed": 1.0, "damage": 24, "attack_cd": 1.5,
        "range": 1.25, "color": (90, 100, 105), "score": 60,
        "radius": 0.58, "detect": 13.0, "label": "Armored Infected",
        "attack_kind": "melee", "preferred_range": 1.1, "projectile_speed": 0.0, "projectile_damage": 0,
        "windup": 0.35, "hitbox": 0.58, "water_speed_mult": 0.9, "stagger_immune": True,
    },
    "stalker": {
        "hp": 62, "speed": 2.75, "damage": 18, "attack_cd": 0.82,
        "range": 1.0, "color": (75, 90, 105), "score": 48,
        "radius": 0.34, "detect": 17.0, "label": "Stalker",
        "attack_kind": "melee", "preferred_range": 0.85, "projectile_speed": 0.0, "projectile_damage": 0,
        "windup": 0.18, "hitbox": 0.34, "water_speed_mult": 1.0, "stagger_immune": False,
    },
}
ZOMBIE_LEGACY_MAP = {}

# Archetypes without dedicated sprite folders reuse the closest authored
# infected animation set. Their gameplay identity/stats remain independent.
ZOMBIE_SPRITE_FALLBACKS = {
    "fast": "survey",
    "tank": "bunker",
    "crawler": "regular",
    "exploder": "waterfall",
    "screamer": "shrine",
    "armored": "stone",
    "stalker": "relay",
}
# Every configured infected archetype is present from the beginning.
# Seven specialist variants intentionally reuse their documented closest-match
# animation family while retaining their own AI, stats and combat behavior.
ZOMBIE_OPENING_ROSTER = (
    "regular", "ranger", "survey", "relay",
    "bunker", "shrine", "stone", "waterfall",
    "fast", "tank", "crawler", "exploder",
    "screamer", "armored", "stalker",
)
ZOMBIE_START_COUNT = len(ZOMBIE_OPENING_ROSTER)
ZOMBIE_MAX_ACTIVE = 42

# ---------------------------------------------------------------------------
# Pickups
# ---------------------------------------------------------------------------
PICKUP_TYPES = {
    "ammo_pistol": {"color": (150, 140, 90), "value": 36},
    "ammo_shotgun": {"color": (170, 130, 90), "value": 12},
    "ammo_rifle": {"color": (150, 160, 190), "value": 48},
    "medkit": {"color": (230, 70, 70), "value": 1},
    "grenade": {"color": (105, 125, 85), "value": 1},
    "battery": {"color": (175, 190, 105), "value": 1},
    "food": {"color": (185, 145, 85), "value": 1},
    "water": {"color": (95, 155, 195), "value": 1},
    "weapon_shotgun": {"color": (210, 180, 120), "value": 1},
    "weapon_rifle": {"color": (200, 210, 230), "value": 1},
    # Field weapon upgrades are collected as rare scavenge crates.
    "attachment_scope": {"color": (150, 180, 205), "value": 1},
    "attachment_suppressor": {"color": (120, 135, 125), "value": 1},
    "attachment_extended_mag": {"color": (195, 160, 95), "value": 1},
    "attachment_reinforced_spring": {"color": (175, 130, 110), "value": 1},
}

# ---------------------------------------------------------------------------
# Weapon attachments (installed from the field inventory onto any weapon)
# ---------------------------------------------------------------------------
ATTACHMENT_TYPES = {
    "scope": {
        "name": "Field Scope",
        "short": "SCOPE",
        "detail": "Tightens shot spread by 32 percent for precise long shots.",
    },
    "suppressor": {
        "name": "Improvised Suppressor",
        "short": "SUPPRESSOR",
        "detail": "Cuts the gunshot noise radius to 42 percent.",
    },
    "extended_mag": {
        "name": "Extended Magazine",
        "short": "EXT. MAG",
        "detail": "Increases magazine capacity by 50 percent and tops it up.",
    },
    "reinforced_spring": {
        "name": "Reinforced Spring",
        "short": "HEAVY SPRING",
        "detail": "Faster cycling, 22 percent quicker reloads and less recoil.",
    },
}
ATTACHMENT_ORDER = ("scope", "suppressor", "extended_mag",
                    "reinforced_spring")

# ---------------------------------------------------------------------------
# Forest landmarks
# ---------------------------------------------------------------------------
SHRINE_POS = (48, 48)        # visual landmark; never a survival objective

# ---------------------------------------------------------------------------
# Lighting / atmosphere
# ---------------------------------------------------------------------------
SUN_DIR = (0.55, 0.35)       # shadow direction (world offset per height)
SHADOW_LENGTH = 0.55
NIGHT_DARKNESS = 0.80        # approximately 80% environmental darkness with gradual fade
LIGHT_RADIUS_PLAYER = 7.5
LIGHT_RADIUS_SHRINE = 10.0
PARTICLE_LIMIT = 520

# Flashlight behaviour (survival battery mechanics unchanged)
FLASHLIGHT_SMOOTH = 3.0      # how fast the beam fades in/out
FLASHLIGHT_LOW_BATTERY = 25.0   # % below which the beam starts to flicker
FLASHLIGHT_FOG_BEAM = 4.0      # extra beam strength when weather is rainy/foggy

# ---------------------------------------------------------------------------
# Audio
# ---------------------------------------------------------------------------
MASTER_VOL = 0.9
MUSIC_VOL = 0.55
SFX_VOL = 0.9

# ---------------------------------------------------------------------------
# Compat aliases used by the engine / UI (kept in one place)
# ---------------------------------------------------------------------------
WINDOW_W, WINDOW_H = DEFAULT_RES
TARGET_FPS = FPS
MIN_FPS = 5
RESOLUTIONS = [v for v in RESDIC.values()]        # list of (w, h) tuples
DEFAULT_RESOLUTION = RESOLUTIONS.index(DEFAULT_RES)
FULLSCREEN = True
DEFAULT_ZOOM = CAM_DEFAULT_ZOOM
ZOOM_MIN = CAM_MIN_ZOOM
ZOOM_MAX = CAM_MAX_ZOOM
WINDOW_CAPTION = WINDOW_TITLE

