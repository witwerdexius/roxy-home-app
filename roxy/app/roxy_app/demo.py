"""Ersatz für die Maschine: spielt einen aufgezeichneten Bezug in Schleife ab.

Aufzeichnung: pi-matrix/roxy_replay.txt aus https://github.com/jeurgen/roxy-display
(MIT, Copyright (c) 2026 roxy-display contributors), siehe THIRD_PARTY.md.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from pathlib import Path

RECORDING = Path(__file__).with_name("demo_bezug.txt")
PAUSE_S = 20.0


class DemoLink:
    """Gleiche Schnittstelle wie BluetoothLink."""

    def __init__(
        self,
        on_message: Callable[[str], None],
        on_status: Callable[[str, str | None], None],
        *,
        released: bool = False,
        speed: float = 1.0,
    ) -> None:
        self._on_message = on_message
        self._on_status = on_status
        self._released = released
        self._speed = speed
        self._changed = asyncio.Event()

    def release(self, released: bool) -> None:
        self._released = released
        self._changed.set()

    async def run(self) -> None:
        lines = RECORDING.read_text("ascii").split("\n")
        while True:
            self._changed.clear()
            if self._released:
                self._on_status("released", None)
                await self._changed.wait()
                continue
            self._on_status("connected", None)
            for line in filter(None, lines):
                self._on_message(line)
                if await self._wait(0.4 if line.startswith("SHOT:") else 0.05):
                    break
            else:
                await self._wait(PAUSE_S)

    async def _wait(self, seconds: float) -> bool:
        """True, wenn zwischendurch umgeschaltet wurde."""
        try:
            await asyncio.wait_for(self._changed.wait(), seconds / self._speed)
            return True
        except TimeoutError:
            return False
