"""Character renderer: the player and every zombie archetype.

Owns pose selection, weapon-action overlays, animation blending, shadows,
hit-flashes and HP bars for all characters.  Reads only entity state and
cached frames from the AssetManager; it never mutates gameplay.
"""
from __future__ import annotations

import pygame

import config
from render.flashlight_arm import SUPPORTED_STATES, aim_facing, aim_pitch
from render.renderers import flip_frame, scale_sprite, shadow_blit, white_flash


class CharacterRenderer:
    """Draws the player and zombies with cached frames and ground anchors."""

    def __init__(self, renderer) -> None:
        self.r = renderer

    # ------------------------------------------------------------------
    def draw_player(self, p) -> None:
        r = self.r
        cam = r.cam
        cx, cy = cam.iso_to_screen(p.x, p.y, p.z)
        shadow_blit(r, p.x, p.y, 34, 90, p.z)

        weapon_action = (
            not p.crouching and
            (bool(getattr(p.weapon, "reloading", False)) or
             float(getattr(p, "_shoot_flash", 0.0)) > 0.0)
        )

        flashlight = bool(getattr(p, "flashlight_on", False))
        facing = p.facing
        pitch = 0
        if flashlight:
            # Mirror toward the beam, which follows the aim in screen space.
            aim = getattr(p, "aim", (0.0, 0.0))
            facing = aim_facing(aim, facing)
            pitch = aim_pitch(aim)

        def prepare(surface):
            surface = scale_sprite(surface, r._scaled_cache, cam.zoom)
            if facing < 0:
                surface = flip_frame(surface, r._flip_cache)
            return surface

        def frame_for(state, frame_index):
            """``(arm or None, body)`` layers for a locomotion pose."""
            if weapon_action or state in ("shoot", "reload"):
                state = "idle"
                frame_index = 0
            # Firing and reload art has its own arms: never overlay those.
            if flashlight and not weapon_action and state in SUPPORTED_STATES:
                body, arm = r.assets.flashlight_layers(state, frame_index, pitch)
                return prepare(arm), prepare(body)
            frames = r.assets.player_frames(state)
            return None, prepare(frames[frame_index % len(frames)])

        def blit_layer(surface, alpha):
            if alpha is not None:
                surface = surface.copy()
                surface.set_alpha(alpha)
            r.screen.blit(surface, (cx - surface.get_width() // 2,
                                    anchor_y - surface.get_height()))

        blend = max(0.0, min(1.0, float(getattr(p, "anim_blend", 1.0))))
        eased = blend * blend * (3.0 - 2.0 * blend)
        if weapon_action:
            eased = 1.0
        anchor_y = cy - 0 + 10 * cam.zoom
        if (not weapon_action and eased < 1.0
                and p.prev_anim_state != p.anim_state
                and p.anim_state not in ("shoot", "reload")):
            for layer in frame_for(p.prev_anim_state, p.prev_frame_index):
                if layer is not None:
                    blit_layer(layer, int(255 * (1.0 - eased)))

        action_frames = None
        action_index = 0
        if not p.crouching and bool(getattr(p.weapon, "reloading", False)):
            reload_frames = r.assets.player_frames("reload_action")
            if len(reload_frames) >= 9:
                action_frames = reload_frames
                progress = max(0.0, min(1.0, float(
                    getattr(p.weapon, "reload_progress", 0.0))))
                action_index = min(8, int(progress * 9.0))
        elif not p.crouching and float(getattr(p, "_shoot_flash", 0.0)) > 0.0:
            fire_frames = r.assets.player_frames("fire_action")
            if len(fire_frames) >= 8:
                action_frames = fire_frames
                elapsed = max(0.0, 0.24 - float(p._shoot_flash))
                action_index = min(7, int(elapsed / 0.03))

        arm = None
        if action_frames is not None:
            spr = prepare(action_frames[action_index])
            eased = 1.0
        else:
            arm, spr = frame_for(p.anim_state, p.frame_index)

        alpha = int(255 * eased) if eased < 1.0 else None
        if p.invuln > 0 and int(p.invuln * 20) % 2 == 0:
            alpha = 120 if eased >= 1.0 else int(120 * eased)
        if arm is not None:
            blit_layer(arm, alpha)
        blit_layer(spr, alpha)
        if p.dmg_flash > 0:
            white_flash(r, 30, 40, int(cx), int(cy - 22),
                       int(200 * p.dmg_flash))
        if p._shoot_flash > 0:
            mx, my = cam.iso_to_screen(p.x + p.aim[0] * 0.7,
                                       p.y + p.aim[1] * 0.7, p.z + 0.3)
            m = scale_sprite(r.assets.spr["muzzle"], r._scaled_cache, cam.zoom)
            r.screen.blit(m, (mx - m.get_width() / 2,
                              my - m.get_height() / 2 - 4 * cam.zoom))

    # ------------------------------------------------------------------
    def draw_zombie(self, z) -> None:
        r = self.r
        key = f"zombie_{z.ztype}"
        # Be defensive if a modded/older save references an archetype whose
        # sprite entry was not loaded; never crash the whole render frame.
        frames = r.assets.frames.get(key) or r.assets.frames.get("zombie_regular")
        if not frames:
            return
        cam = r.cam
        cx, cy = cam.iso_to_screen(z.x, z.y, z.z)
        shadow_blit(r, z.x, z.y, 34, 80, z.z)
        if z.ztype in ("shrine", "waterfall"):
            # Signature infected receive high-contrast ground markers so
            # they remain identifiable against the dense forest landmarks.
            ring_w = max(28, int(54 * cam.zoom))
            ring_h = max(10, int(21 * cam.zoom))
            ring_rect = (int(cx - ring_w / 2),
                         int(cy - ring_h / 2 + 3 * cam.zoom),
                         ring_w, ring_h)
            outer_color = ((48, 176, 205) if z.ztype == "waterfall"
                           else (190, 72, 104))
            inner_color = ((120, 224, 230) if z.ztype == "waterfall"
                           else (255, 174, 112))
            pygame.draw.ellipse(r.screen, outer_color, ring_rect,
                                max(2, int(2 * cam.zoom)))
            inner = (ring_rect[0] + 5, ring_rect[1] + 2,
                     max(4, ring_rect[2] - 10),
                     max(3, ring_rect[3] - 4))
            pygame.draw.ellipse(r.screen, inner_color, inner, 1)

        def zombie_frame(state, index):
            choices = frames.get(state) or frames["idle"]
            # Entity animation values are normalized phases, not hard-coded
            # frame numbers. This guarantees every authored frame is reached
            # even when archetypes have different frame counts.
            phase = max(0.0, min(0.999999, float(index)))
            frame_index = min(len(choices) - 1, int(phase * len(choices)))
            # Signature infected receive a larger silhouette for quick
            # recognition in the opening encounter.
            sprite_zoom = cam.zoom * (1.20 if z.ztype in
                                      ("shrine", "waterfall") else 1.0)
            frame = scale_sprite(choices[frame_index],
                                 r._scaled_cache, sprite_zoom)
            if z.facing < 0:
                frame = flip_frame(frame, r._flip_cache)
            return frame

        blend = max(0.0, min(1.0, float(getattr(z, "anim_blend", 1.0))))
        base_y = cy
        if blend < 1.0 and z.prev_anim_state != z.anim_state:
            previous = zombie_frame(z.prev_anim_state, z.prev_frame_index).copy()
            previous.set_alpha(int(255 * (1.0 - blend)))
            r.screen.blit(previous, (cx - previous.get_width() / 2,
                                     base_y - previous.get_height()
                                     + 10 * cam.zoom))
        spr = zombie_frame(z.anim_state, z.frame_index)
        if blend < 1.0:
            spr = spr.copy()
            spr.set_alpha(int(255 * blend))
        r.screen.blit(spr, (cx - spr.get_width() / 2,
                            base_y - spr.get_height() + 10 * cam.zoom))
        if z.hit_flash > 0:
            white_flash(r, 30, 40, int(cx), int(cy - 22),
                       int(180 * z.hit_flash / 0.12))
        if z.hp < z.max_hp:
            bw = int(26 * cam.zoom)
            ratio = max(0.0, z.hp / z.max_hp)
            bx = cx - bw / 2
            by = cy - spr.get_height() - 6
            # Show the matching authored infected portrait beside its health
            # bar. Archetypes sharing an animation source share that source's
            # portrait too, so all eight portrait assets are used in combat.
            portrait_source = config.ZOMBIE_SPRITE_FALLBACKS.get(
                z.ztype, z.ztype)
            portrait = r.assets.spr.get(
                f"infected_portrait_{portrait_source}")
            if portrait is not None:
                portrait_size = max(12, int(20 * cam.zoom))
                portrait = scale_sprite(
                    portrait, r._scaled_cache,
                    portrait_size / max(1, portrait.get_width()))
                r.screen.blit(portrait, (bx - portrait.get_width() - 4,
                                         by - portrait.get_height() // 2))
            pygame.draw.rect(r.screen, (40, 40, 40),
                             (bx, by, bw, max(2, int(3 * cam.zoom))))
            pygame.draw.rect(r.screen, (200, 50, 40),
                             (bx, by, int(bw * ratio),
                              max(2, int(3 * cam.zoom))))

