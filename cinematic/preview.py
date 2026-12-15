"""Look-dev preview: render single stills from the trailer timeline.

    python -m cinematic.preview 7.0 14.6 29.4 ...

Writes 1920x1080 JPEGs to the temp folder for review.  Not used by the final
render; kept as a small QA tool.
"""
from __future__ import annotations

import os
import sys
import tempfile
import time

import numpy as np
from PIL import Image

from cinematic.director import FPS, Trailer
from cinematic.look import Post


def render_still(t: float) -> np.ndarray:
    trailer = Trailer()
    frame, info = trailer.render_sample(t, with_render=True)
    shot = info["shot"]
    local = info["local"]
    dyn = info["dyn"] or {}
    look = shot["look"]
    if "exposure" in dyn:
        from dataclasses import replace
        look = replace(look, exposure=look.exposure * dyn["exposure"])
    fade = 1.0
    # Global fades mirror the director.
    if t < 0.9:
        fade *= min(1.0, t / 0.9)
    if t > trailer.total - 1.0:
        fade *= max(0.0, (trailer.total - t) / 1.0)
    overlay, alpha = trailer._overlay_for(t)
    out = trailer.post.apply(frame, look, t, fade)
    if overlay is not None:
        Post.composite_overlay(out, overlay, alpha)
    tag = trailer._title_tag_alpha(t)
    if tag > 0.002:
        Post.composite_overlay(out, trailer.tag_layer, tag)
    trailer.close()
    return out


def main(argv: list[str]) -> None:
    times = [float(a) for a in argv[1:]] or [7.0, 14.6, 18.0, 21.7, 25.0,
                                             29.4, 34.4, 38.0, 42.5, 47.0,
                                             51.3, 55.4, 58.75, 62.0, 65.5]
    out_dir = os.path.join(tempfile.gettempdir(), "wtwb_preview")
    os.makedirs(out_dir, exist_ok=True)
    for t in times:
        t0 = time.time()
        img = render_still(t)
        path = os.path.join(out_dir, f"still_{t:05.2f}.jpg")
        Image.fromarray(img).save(path, quality=94)
        print(f"t={t:6.2f}s  {time.time() - t0:5.2f}s  {path}")


if __name__ == "__main__":
    main(sys.argv)
