"""Shared runtime debug flag for planner diagnostics."""
from __future__ import annotations

import os


def debug_enabled() -> bool:
    return os.environ.get("PLANNER_DEBUG") == "1"