"""Isolated cinematic trailer pipeline for WHEN THE WOODS BLEED.

This package drives the *real* game renderer, entities and world at a fixed
1080p output size and adds film-style post processing.  It never mutates
gameplay code or assets: everything lives under ``cinematic/`` and the only
runtime changes are local variables (camera, weather, entity animation fields).
"""

__all__ = ["stage", "look", "typography", "audio", "director"]
