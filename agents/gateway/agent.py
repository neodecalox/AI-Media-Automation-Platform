"""Outbound gateway agent for a host with optional local ADB. Never exposes ADB on the network."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from runtime import run_loop  # noqa: E402

if __name__ == "__main__":
    run_loop(simulator=False)
