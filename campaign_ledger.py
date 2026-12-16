"""Campaign memory (the "ledger"), Phase A, report-only.

This module only observes and reports. It never decides, holds, blocks or changes a setting. SpamGuard loads it
through a guarded loader and keeps working, with Health saying the memory is unavailable, if it is missing,
incompatible or fails. Standard library only: the allowlist is checked by a test (tests/testledgerboundary.py).
"""
from __future__ import annotations

import collections
import hashlib
import time

FORMAT_VERSION = 1


class Ledger:
    """Work package 1: the shell only. Observation, records and storage arrive in later work packages."""

    available = True

    def __init__(self, data_dir: str = "") -> None:
        self.data_dir = data_dir
        self.started = time.time()
        self.calls = collections.Counter()

    def observe(self, copy: dict, outcome: object) -> None:
        self.calls["observe"] += 1

    def record_answer(self, kind: str, info: dict) -> None:
        self.calls["answer"] += 1

    def health(self) -> dict:
        return {"state": "ready", "format": FORMAT_VERSION}


def digest(text: str) -> str:
    """A small stable hash, here so the allowlist test has a real use of hashlib."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]
