"""Paths are stored relative to their source, with '/', exactly as found on disk.

They are compared through rel_key(): Unicode NFC + casefold. macOS often writes NFD,
Windows ignores case, network shares may convert either way.
"""

from __future__ import annotations

import os
import sys
import unicodedata
from pathlib import Path, PurePath


def clean_rel(value: str) -> str:
    return value.strip().replace("\\", "/").strip("/")


def rel_key(rel_path: str) -> str:
    return unicodedata.normalize("NFC", rel_path).casefold()


def to_rel(root: Path, path: Path) -> str:
    return "/".join(PurePath(os.path.relpath(path, root)).parts)


def os_path(root: Path, rel: str) -> Path:
    return Path(root, *rel.split("/")) if rel else Path(root)


def fs_path(path: Path) -> str:
    """String for OS calls. On Windows, long paths get the \\\\?\\ prefix."""
    text = str(path)
    if sys.platform == "win32":
        text = os.path.abspath(text)
        if len(text) >= 240 and not text.startswith("\\\\?\\"):
            text = "\\\\?\\UNC\\" + text[2:] if text.startswith("\\\\") else "\\\\?\\" + text
    return text


def is_under(key: str, root_key: str) -> bool:
    """True if key lies in root_key (both rel_key values). Empty root = whole source."""
    return not root_key or key == root_key or key.startswith(root_key + "/")
