"""Independent graphics subsystems for WHEN THE WOODS BLEED.

Each module owns one visual responsibility and is driven by the
:class:`engine.renderer.Renderer` facade.  The renderers only ever read
``self.screen`` / ``self.cam`` / assets and never mutate gameplay state,
which keeps the graphics pipeline cleanly separated from simulation.
"""
from __future__ import annotations
