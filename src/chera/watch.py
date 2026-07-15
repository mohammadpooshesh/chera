"""Keep the twin in sync while the project evolves (living twin)."""

from __future__ import annotations

import time
from pathlib import Path

from chera.core.store import needs_rescan, scan

DEFAULT_INTERVAL = 30.0


def check_once(root: Path, narrate: bool = False, llm=None) -> bool:
    """Rescan when evidence changed. Returns True when the twin was updated."""
    if not needs_rescan(root):
        return False
    scan(root, narrate=narrate, llm=llm)
    return True


def watch(
    root: Path,
    interval: float = DEFAULT_INTERVAL,
    iterations: int | None = None,
    narrate: bool = False,
    llm=None,
    on_update=None,
) -> int:
    """Poll for new commits/sessions. ``iterations=None`` means run forever.

    Returns the number of updates performed (useful for tests).
    """
    updates = 0
    count = 0
    while iterations is None or count < iterations:
        count += 1
        if check_once(root, narrate=narrate, llm=llm):
            updates += 1
            if on_update is not None:
                on_update()
        if iterations is None or count < iterations:
            time.sleep(interval)
    return updates
