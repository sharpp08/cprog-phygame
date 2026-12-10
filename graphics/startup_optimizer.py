"""Pre-game Python bytecode preparation and startup diagnostics."""
from __future__ import annotations

import compileall
import os
import re
from typing import Dict


_EXCLUDED = re.compile(
    r"(^|[\\/])(\.git|\.venv|venv|__pycache__|saves|dist|build)([\\/]|$)"
)


def prepare_startup(project_root: str) -> Dict[str, object]:
    """Compile changed Python modules before gameplay; never make it fatal.

    compileall uses Python's normal bytecode cache, so unchanged modules are
    skipped on subsequent launches. Third-party environments and generated
    folders are excluded.
    """
    root = os.path.abspath(project_root)
    result: Dict[str, object] = {
        "python_compiled": False,
        "python_error": "",
        "root": root,
    }
    try:
        result["python_compiled"] = bool(compileall.compile_dir(
            root, quiet=2, force=False, rx=_EXCLUDED, workers=0))
    except Exception as exc:
        result["python_error"] = str(exc)
    return result
