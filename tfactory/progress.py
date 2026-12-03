"""Human-readable progress lines on stderr: which stage is running and how long each one took.

Progress output never goes into prompts, evidence files or task folders, so it cannot affect replay or the results.
Set TFACTORY_QUIET=1 to silence it.
"""

from __future__ import annotations

import contextlib
import os
import sys
import time

_START = time.time()


def log(message: str) -> None:
    if os.environ.get("TFACTORY_QUIET") == "1":
        return
    elapsed = int(time.time() - _START)
    print(f"[tfactory {elapsed // 60:3d}:{elapsed % 60:02d}] {message}", file=sys.stderr, flush=True)


@contextlib.contextmanager
def stage(name: str, detail: str = ""):
    started = time.time()
    log(f"{name}{': ' + detail if detail else ''} ...")
    try:
        yield
    except BaseException as exc:
        log(f"{name} stopped after {time.time() - started:.0f}s ({type(exc).__name__})")
        raise
    log(f"{name} done in {time.time() - started:.0f}s")
