"""SHA-256 while reading, so every file is read only once."""

from __future__ import annotations

import hashlib
from typing import BinaryIO

CHUNK = 1 << 20


class HashingReader:
    """Wraps a binary file; every byte read also goes into a SHA-256."""

    def __init__(self, f: BinaryIO):
        self._f = f
        self._h = hashlib.sha256()
        self.pos = 0

    def read(self, n: int = -1) -> bytes:
        data = self._f.read(n)
        self._h.update(data)
        self.pos += len(data)
        return data

    def drain(self) -> None:
        while self.read(CHUNK):
            pass

    def hexdigest(self) -> str:
        return self._h.hexdigest()
