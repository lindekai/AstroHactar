"""Paths found in logs: keep only the file name and at most four folders below the image folder."""

from __future__ import annotations

import re

_PREFIX = re.compile(r"^(?:\\\\\?\\)?(?:[A-Za-z]:|\\\\[^\\/]+[\\/][^\\/]+)")
_USER_DIRS = {"users", "home", "documents and settings"}
MAX_DIRS = 4


def split_saved_path(text: str) -> tuple[str, str]:
    """(folders with '/', file name). Drive, network share and everything up to the user folder are dropped."""
    text = _PREFIX.sub("", text.strip().strip('"'))
    parts = [p for p in re.split(r"[\\/]+", text) if p]
    if not parts:
        return "", ""
    dirs = parts[:-1]
    cut = max((i + 2 for i, p in enumerate(dirs) if p.casefold() in _USER_DIRS), default=0)
    return "/".join(dirs[cut:][-MAX_DIRS:]), parts[-1]
