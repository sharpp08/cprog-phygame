"""Character renderer: the player and every zombie archetype.

Owns pose selection, weapon-action overlays, animation blending, shadows,
hit-flashes and HP bars for all characters.  Reads only entity state and
cached frames from the AssetManager; it never mutates gameplay.
"""
from __future__ import annotations

import pygame

import config
from render.flashlight_hand import FlashlightHand
from render.renderers import flip_frame, scale_sprite, shadow_blit, white_flash


class CharacterRenderer:
    """Draws the player and zombies with cached frames and ground anchors."""

    def __init__(self, renderer) -> None:
        self.r = renderer
        self.flashlight_hand = FlashlightHand()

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

        hand = self.flashlight_hand
        hand.update(r.time, bool(getattr(p, "flashlight_on", True)),
                    weapon_action or p.anim_state == "dead")

        def frame_for(state, frame_index):
            if weapon_action or state in ("shoot", "reload"):
                state = "idle"
                frame_index = 0
            frames = r.assets.player_frames(state)
            if not weapon_action:
                lit = hand.frame(frames, state, frame_index, p.aim,
                                 p.facing, cam.zoom)
                if lit is not None:
                    return lit
            frame = scale_sprite(frames[frame_index % len(frames)],
                                 r._scaled_cache, cam.zoom)
            if p.facing < 0:
                frame = flip_frame(frame, r._flip_cache)
            return frame

        blend = max(0.0, min(1.0, float(getattr(p, "anim_blend", 1.0))))
        eased = blend * blend * (3.0 - 2.0 * blend)
        if weapon_action:
            eased = 1.0
        anchor_y = cy - 0 + 10 * cam.zoom
        if (not weapon_action and eased < 1.0
                and p.prev_anim_state != p.anim_state
                and p.anim_state not in ("shoot", "reload")):
            previous = frame_for(p.prev_anim_state, p.prev_frame_index).copy()
            previous.set_alpha(int(255 * (1.0 - eased)))
            px = cx - (previous.get_width() // 2)
            py = anchor_y - previous.get_height()
            r.screen.blit(previous, (px, py))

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

        if action_frames is not None:
            spr = scale_sprite(action_frames[action_index],
                              r._scaled_cache, cam.zoom)
            if p.facing < 0:
                spr = flip_frame(spr, r._flip_cache)
            eased = 1.0
        else:
            spr = frame_for(p.anim_state, p.frame_index)

        if eased < 1.0:
            spr = spr.copy()
            spr.set_alpha(int(255 * eased))
        if p.invuln > 0 and int(p.invuln * 20) % 2 == 0:
            spr = spr.copy()
            spr.set_alpha(120 if eased >= 1.0 else int(120 * eased))
        r.screen.blit(spr, (cx - spr.get_width() // 2,
                             anchor_y - spr.get_height()))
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
        frames = r.assets.frames[key]
        cam = r.cam
        cx, cy = cam.iso_to_screen(z.x, z.y, z.z)
        shadow_blit(r, z.x, z.y, 34, 80, z.z)

        def zombie_frame(state, index):
            choices = frames.get(state, frames["idle"])
            frame = scale_sprite(choices[index % len(choices)],
                                 r._scaled_cache, cam.zoom)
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
            pygame.draw.rect(r.screen, (40, 40, 40),
                             (bx, by, bw, max(2, int(3 * cam.zoom))))
            pygame.draw.rect(r.screen, (200, 50, 40),
                             (bx, by, int(bw * ratio),
                              max(2, int(3 * cam.zoom))))

