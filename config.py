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
        "radius": 0.42, "detect": 11.0, "label": "Standard Zombie",
        # Personality: a relentless, simple melee hunter.
        "attack_style": "swipe", "chase": 1.18, "windup": 0.36,
        "recover": 0.42, "flank": 0.55, "search_radius": 2.6,
        "hearing": 1.00,
    },
    "fast": {
        "hp": 34, "speed": 3.3, "damage": 8, "attack_cd": 0.6,
        "range": 1.0, "color": (150, 120, 80), "score": 18,
        "radius": 0.38, "detect": 15.0, "label": "Runner Zombie",
        # Personality: closes distance immediately and lunges.
        "attack_style": "lunge", "chase": 1.32, "windup": 0.22,
        "recover": 0.30, "flank": 0.75, "search_radius": 3.4,
        "hearing": 1.15,
    },
    "tank": {
        "hp": 240, "speed": 0.9, "damage": 26, "attack_cd": 1.4,
        "range": 1.25, "color": (70, 95, 70), "score": 45,
        "radius": 0.6, "detect": 12.0, "label": "Tank Zombie",
        # Personality: slow pressure and a heavy, heavily telegraphed blow.
        "attack_style": "heavy", "chase": 1.05, "windup": 0.68,
        "recover": 0.85, "flank": 0.25, "search_radius": 2.0,
        "hearing": 0.90,
    },
    "crawler": {
        "hp": 45, "speed": 1.2, "damage": 12, "attack_cd": 0.8,
        "range": 0.95, "color": (120, 105, 70), "score": 22,
        "radius": 0.36, "detect": 9.0, "label": "Crawler Zombie",
        # Personality: low, erratic approach with a short scraping lunge.
        "attack_style": "crawl", "chase": 1.20, "windup": 0.26,
        "recover": 0.40, "flank": 1.00, "search_radius": 3.0,
        "hearing": 1.05,
    },
    "exploder": {
        "hp": 50, "speed": 1.9, "damage": 18, "attack_cd": 1.1,
        "range": 1.15, "color": (130, 150, 70), "score": 30,
        "radius": 0.4, "detect": 10.5, "label": "Exploder Zombie",
        # Personality: rushes in, telegraphs a swelling hiss, then detonates.
        "attack_style": "burst", "chase": 1.38, "windup": 0.55,
        "recover": 0.20, "flank": 0.85, "search_radius": 2.6,
        "hearing": 1.10,
    },
    "screamer": {
        "hp": 72, "speed": 1.25, "damage": 7, "attack_cd": 1.2,
        "range": 0.95, "color": (185, 175, 85), "score": 42,
        "radius": 0.4, "detect": 16.0, "label": "Screamer",
        # Personality: pack lookout; dangerous once the survivor is isolated.
        "attack_style": "call", "chase": 1.12, "windup": 0.30,
        "recover": 0.55, "flank": 0.45, "search_radius": 3.2,
        "hearing": 1.30,
    },
    "armored": {
        "hp": 165, "speed": 1.05, "damage": 18, "attack_cd": 1.25,
        "range": 1.1, "color": (85, 105, 125), "score": 38,
        "radius": 0.55, "detect": 10.5, "label": "Armored Zombie",
        # Personality: plated bruiser; long wind-up leaves a real opening.
        "attack_style": "cleave", "chase": 1.10, "windup": 0.58,
        "recover": 0.75, "flank": 0.35, "search_radius": 2.4,
        "hearing": 0.95,
    },
    "stalker": {
        "hp": 52, "speed": 2.0, "damage": 13, "attack_cd": 0.85,
        "range": 0.95, "color": (72, 88, 72), "score": 34,
        "radius": 0.38, "detect": 8.0, "label": "Stalker",
        # Personality: keeps its distance, circles, then ambushes the weak.
        "attack_style": "ambush", "chase": 1.30, "windup": 0.24,
        "recover": 0.38, "flank": 1.35, "search_radius": 4.2,
        "hearing": 1.20,
    },
}
ZOMBIE_START_COUNT = 12
ZOMBIE_MAX_ACTIVE = 42

# ---------------------------------------------------------------------------
# Monster aggression (hunting intensity scales with the survivor's sanity)
# ---------------------------------------------------------------------------
# The first tier whose ``min_sanity`` is satisfied is active (highest first).
# Multipliers never touch base damage or HP, so the combat/health systems stay
# intact; only speed, senses, hesitation and pursuit memory escalate.
AGGRESSION_TIERS = (
    {"name": "calm", "min_sanity": 70.0, "speed": 1.00, "detect": 1.00,
     "attack_cd": 1.00, "windup": 1.00, "search": 1.00, "hearing": 1.00,
     "flank": 0.55, "growl_min": 2.6, "growl_max": 4.6},
    {"name": "alert", "min_sanity": 40.0, "speed": 1.08, "detect": 1.12,
     "attack_cd": 0.94, "windup": 0.92, "search": 1.35, "hearing": 1.22,
     "flank": 0.80, "growl_min": 2.0, "growl_max": 3.7},
    {"name": "hunting", "min_sanity": 20.0, "speed": 1.18, "detect": 1.28,
     "attack_cd": 0.85, "windup": 0.82, "search": 1.75, "hearing": 1.40,
     "flank": 1.05, "growl_min": 1.5, "growl_max": 2.9},
    {"name": "frenzy", "min_sanity": 0.0, "speed": 1.30, "detect": 1.45,
     "attack_cd": 0.74, "windup": 0.72, "search": 2.20, "hearing": 1.60,
     "flank": 1.30, "growl_min": 1.0, "growl_max": 2.1},
)
# RAGE is a per-monster overdrive layered on the frenzy tier.
MONSTER_RAGE_SANITY = 15.0
MONSTER_RAGE_DISTANCE = 6.0
MONSTER_RAGE_HP = 35.0
# Low-sanity pressure: occasional reinforcements from a distant spawn lane.
MONSTER_PRESSURE_MIN_SANITY = 45.0
MONSTER_PRESSURE_INTERVAL = (28.0, 46.0)
MONSTER_PRESSURE_MIN_DISTANCE = 22.0
MONSTER_PRESSURE_COUNT_CAP = 0.6   # fraction of ZOMBIE_MAX_ACTIVE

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

