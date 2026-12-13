"""One writer at a time for Stage 1's ledger.

`RunState` reads `spend.json` and `batches.json` once and rewrites them whole, so two processes that both hold one
would overwrite each other's entries or submit the same batch twice. Every command that can spend or record holds
this lock for its whole life and refuses to start while another holds it.
"""
from __future__ import annotations

import fcntl
import os
from contextlib import contextmanager
from pathlib import Path

LOCK_NAME = ".ledger.lock"


class LedgerBusy(Exception):
    """Another Stage 1 command holds the ledger."""


@contextmanager
def hold(stage1_dir: Path):
    stage1_dir.mkdir(parents=True, exist_ok=True)
    fd = os.open(stage1_dir / LOCK_NAME, os.O_RDWR | os.O_CREAT, 0o644)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise LedgerBusy("another stage 1 command is running; nothing was sent") from None
        yield
    finally:
        os.close(fd)
