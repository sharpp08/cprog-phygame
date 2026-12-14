"""Cinematic Trailer Master Renderer for WHEN THE WOODS BLEED.

Drives the project's actual engine renderer, assets, and world layout, applies
film-grade color grading and post-processing, composes cinematic typography,
mixes an authentic synchronized audio track, and encodes the final 1080p 24fps
H.264/AAC MP4 video to WTWB_CINEMATIC_TRAILER.mp4.

Run via:
    python -m cinematic.make_trailer
"""
from __future__ import annotations

import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import replace

import numpy as np

from cinematic.audio import export_trailer_audio
from cinematic.director import DT, FPS, Trailer
from cinematic.look import Post

# Map shot index (0..15) to trailer scene (1..6)
SCENE_MAP = [
    (1, "The Forest"),           # 0: Aerial
    (2, "Something Is Wrong"),   # 1: Ranger Cabin
    (2, "Something Is Wrong"),   # 2: Survey Camp
    (2, "Something Is Wrong"),   # 3: Relay Station
    (2, "Something Is Wrong"),   # 4: Flooded Bunker
    (3, "The Survivor"),         # 5: Run
    (3, "The Survivor"),         # 6: Scan
    (3, "The Survivor"),         # 7: Flashlight
    (4, "The Infected"),         # 8: Distant silhouettes
    (4, "The Infected"),         # 9: Emergence
    (4, "The Infected"),         # 10: Close encounter
    (5, "The Encounter"),        # 11: Chase
    (5, "The Encounter"),        # 12: Firefight
    (5, "The Encounter"),        # 13: Reload
    (5, "The Encounter"),        # 14: Retreat
    (6, "Title Reveal"),         # 15: Title & Tagline
]


def format_time(seconds: float) -> str:
    """Format seconds into MM:SS."""
    m = int(seconds) // 60
    s = int(seconds) % 60
    return f"{m:02d}:{s:02d}"


def render_trailer(output_path: str = "WTWB_CINEMATIC_TRAILER.mp4",
                   preset: str = "fast",
                   crf: int = 17) -> str:
    """Render and encode the full cinematic trailer."""
    abs_output = os.path.abspath(output_path)
    print("=" * 76)
    print("  WHEN THE WOODS BLEED - CINEMATIC TRAILER GENERATOR")
    print("=" * 76)
    print(f" Target Output: {abs_output}")
    print(f" Master Format: 1920x1080 @ 24 FPS (2.39:1 Letterbox), H.264 / AAC")
    print()

    # Step 1: Temporary Workspace
    temp_dir = os.path.join(tempfile.gettempdir(), "wtwb_trailer_temp")
    os.makedirs(temp_dir, exist_ok=True)
    audio_wav = os.path.join(temp_dir, "soundtrack.wav")

    # Step 2: Audio Synthesis & Mixing
    print("[1/3] Generating synchronized soundtrack & cinematic audio...")
    t_audio_start = time.time()
    export_trailer_audio(audio_wav)
    print(f"      Audio mixed successfully in {time.time() - t_audio_start:.2f}s ({audio_wav})")
    print()

    # Step 3: Initialize Director & Pipeline
    print("[2/3] Initializing engine renderer, assets, and cinematic timeline...")
    trailer = Trailer()
    post = trailer.post
    total_frames = sum(s["frames"] for s in trailer.shots)
    total_duration = trailer.total
    print(f"      Timeline ready: {len(trailer.shots)} shots, {total_frames} frames ({total_duration:.2f}s)")
    print()

    # Step 4: Launch FFmpeg Encoder Subprocess
    ffmpeg_cmd = [
        "ffmpeg", "-y", "-v", "warning",
        "-f", "rawvideo",
        "-vcodec", "rawvideo",
        "-s", "1920x1080",
        "-pix_fmt", "rgb24",
        "-r", str(FPS),
        "-i", "-",               # Input 0: Raw video stream from Python
        "-i", audio_wav,         # Input 1: Mixed 44.1kHz stereo WAV
        "-c:v", "libx264",
        "-preset", preset,
        "-crf", str(crf),
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "256k",
        "-shortest",
        abs_output
    ]

    print(f"[3/3] Rendering frames and encoding video to MP4...")
    print("      Encoding pipeline: Raw RGB24 -> FFmpeg libx264 (CRF 17, YUV420p)")
    print("-" * 76)

    encoder_proc = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.PIPE)

    t_render_start = time.time()
    last_print_time = 0.0
    current_scene_num = -1

    try:
        for idx, total, shot, f, t, frame, dyn in trailer.iter_frames():
            # 1. Shot index & scene description
            shot_idx = trailer._shot_index
            scene_num, scene_title = SCENE_MAP[min(shot_idx, len(SCENE_MAP) - 1)]

            if scene_num != current_scene_num:
                current_scene_num = scene_num
                # Clear line and print scene banner
                sys.stdout.write("\n")
                sys.stdout.write(f" >>> [Scene {scene_num}/6: {scene_title}] - {shot['name']}\n")
                sys.stdout.flush()

            # 2. Dynamic exposure adjustments (lightning / muzzle flashes)
            look = shot["look"]
            if dyn and "exposure" in dyn:
                look = replace(look, exposure=look.exposure * dyn["exposure"])

            # 3. Compute frame fades
            fade = 1.0
            if t < 0.9:
                fade *= min(1.0, t / 0.9)
            if t > total_duration - 1.0:
                fade *= max(0.0, (total_duration - t) / 1.0)
            f_in = shot.get("fade_in", 0)
            f_out = shot.get("fade_out", 0)
            if f_in > 0 and f < f_in:
                fade *= f / float(f_in)
            if f_out > 0 and (shot["frames"] - 1 - f) < f_out:
                fade *= (shot["frames"] - 1 - f) / float(f_out)

            # 4. Color grade, volumetric fog, bloom, DOF, grain, letterboxing
            out_frame = post.apply(frame, look, t, fade)

            # 5. Composite typography overlays
            overlay, alpha = trailer._overlay_for(t)
            if overlay is not None and alpha > 0.002:
                Post.composite_overlay(out_frame, overlay, alpha)

            tag_alpha = trailer._title_tag_alpha(t)
            if tag_alpha > 0.002:
                Post.composite_overlay(out_frame, trailer.tag_layer, tag_alpha)

            # 6. Pipe frame directly to FFmpeg
            encoder_proc.stdin.write(out_frame.tobytes())

            # 7. Progress reporting
            now = time.time()
            if now - last_print_time >= 0.25 or idx == total_frames - 1:
                elapsed = now - t_render_start
                done = idx + 1
                fps = done / max(1e-4, elapsed)
                pct = (done / total_frames) * 100.0
                eta = (total_frames - done) / max(1e-4, fps)

                bar_len = 22
                filled = int(bar_len * (done / total_frames))
                bar = "#" * filled + "-" * (bar_len - filled)

                status = (
                    f"\r [{bar}] {pct:5.1f}% | "
                    f"Frame {done:4d}/{total_frames} | "
                    f"{fps:4.2f} FPS | "
                    f"Elapsed: {format_time(elapsed)} | "
                    f"ETA: {format_time(eta)}"
                )
                sys.stdout.write(status)
                sys.stdout.flush()
                last_print_time = now

    finally:
        trailer.close()
        encoder_proc.stdin.close()
        encoder_proc.wait()

    sys.stdout.write("\n")
    print("-" * 76)
    render_total_time = time.time() - t_render_start
    print(f" Rendering and encoding finished in {format_time(render_total_time)} ({render_total_time:.1f}s)")
    print()

    # Step 5: Verification & Quality Assurance
    print("Verifying final MP4 video integrity...")
    probe_cmd = [
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration,size,bit_rate:stream=codec_name,width,height,r_frame_rate,channels,sample_rate",
        "-of", "json",
        abs_output
    ]
    probe_proc = subprocess.run(probe_cmd, capture_output=True, text=True)
    if probe_proc.returncode != 0:
        raise RuntimeError(f"FFprobe failed on output file: {probe_proc.stderr}")

    meta = json.loads(probe_proc.stdout)
    streams = meta.get("streams", [])
    format_info = meta.get("format", {})

    v_stream = next((s for s in streams if s.get("codec_name") == "h264"), None)
    a_stream = next((s for s in streams if s.get("codec_name") == "aac"), None)

    dur = float(format_info.get("duration", 0.0))
    size_mb = float(format_info.get("size", 0)) / (1024 * 1024)

    print(f" File:       {abs_output}")
    print(f" File Size:  {size_mb:.2f} MB")
    print(f" Duration:   {dur:.2f} seconds")
    if v_stream:
        print(f" Video:      {v_stream.get('codec_name')} | {v_stream.get('width')}x{v_stream.get('height')} | {v_stream.get('r_frame_rate')} FPS")
    if a_stream:
        print(f" Audio:      {a_stream.get('codec_name')} | {a_stream.get('channels')} channels | {a_stream.get('sample_rate')} Hz")

    if not v_stream or not a_stream or dur < 50.0:
        raise ValueError("Rendered video does not meet quality requirements!")

    print()
    print(" Cleaning up temporary build artifacts...")
    try:
        shutil.rmtree(temp_dir)
        print(" Temporary directory cleaned successfully.")
    except Exception as e:
        print(f" Warning: could not clean temp dir: {e}")

    print()
    print("=" * 76)
    print(" CINEMATIC TRAILER GENERATION COMPLETE:")
    print(f" >> {abs_output}")
    print("=" * 76)
    return abs_output


if __name__ == "__main__":
    out_file = sys.argv[1] if len(sys.argv) > 1 else "WTWB_CINEMATIC_TRAILER.mp4"
    render_trailer(out_file)
