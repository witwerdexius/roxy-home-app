"""Erkennt Beginn und Ende eines Bezugs und sammelt seine Messpunkte."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field

from .protocol import Shot

RESUME_TOLERANCE_S = 3.0  # so genau muss die Bezugszeit nach einer Lücke zur Uhr passen
SETTLE_S = 5.0  # so lange nach dem letzten Paket gilt der Bezug als fertig
LOST_S = 60.0  # so lange darf die Verbindung im Bezug fehlen
GAP_S = 2.0  # ab hier hat die Kurve eine Lücke
MAX_DRIP_G = 5.0  # mehr tropft nicht nach: dann wurde die Tasse bewegt
DRIP_G = 0.5  # ab hier läuft es in die Tasse
MAX_SAMPLES = 3000  # 20 Minuten

# Spülen und Heißwasser laufen fast ohne Druck, beim Rückspülen kommt nichts in die Tasse.
COFFEE_MIN_BAR = 1.0
COFFEE_MIN_G = 5.0
CHOKED_MIN_S = 20.0  # so lange Druck und kaum Gewicht: viel zu fein gemahlen


@dataclass
class Recording:
    """Ein laufender oder gerade beendeter Bezug."""

    started_at: float  # Unix-Zeit
    complete: bool = True  # False: Anfang, Ende oder ein Stück dazwischen fehlt
    running: bool = True
    duration: float = 0.0  # s bis zum Pumpenstopp
    weight: float = 0.0
    weight_target: float = 0.0
    samples: list[list[float]] = field(default_factory=list)
    raw: list[str] = field(default_factory=list)
    id: int | None = None  # Nummer in der Datenbank

    def summary(self) -> dict:
        """Kennzahlen für die Datenbank."""
        brewing = [s for s in self.samples if s[0] <= self.duration]
        poured = [s for s in brewing if s[7] >= DRIP_G]
        max_pressure = max((s[1] for s in brewing), default=0.0)
        coffee = max_pressure >= COFFEE_MIN_BAR and (
            self.weight >= COFFEE_MIN_G or self.duration >= CHOKED_MIN_S or not self.complete
        )
        return {
            "started_at": self.started_at,
            "kind": "espresso" if coffee else "spuelen",
            "complete": self.complete,
            "duration": round(self.duration, 1),
            "weight": round(self.weight, 1),
            "weight_target": round(self.weight_target, 1),
            "max_pressure": round(max_pressure, 1),
            "avg_temp": round(sum(s[5] for s in poured) / len(poured), 1) if poured else None,
            "first_drip": poured[0][0] if poured else None,
        }


class Recorder:
    """Zustandsautomat über den SHOT-Nachrichten.

    `feed` und `tick` liefern, was passiert ist: "start", "sample", "end" (Pumpe aus, das
    Gewicht läuft noch nach) und "final" (Bezug abgeschlossen), jeweils mit dem Bezug.
    """

    def __init__(
        self,
        clock: Callable[[], float] = time.monotonic,
        wall: Callable[[], float] = time.time,
    ) -> None:
        self._clock = clock
        self._wall = wall
        self.current: Recording | None = None
        self._last_t = 0.0
        self._last_at = 0.0

    def feed(self, shot: Shot, raw: str) -> list[tuple[str, Recording]]:
        events: list[tuple[str, Recording]] = []
        now = self._clock()
        rec = self.current

        if rec and shot.pump and not self._continues(shot.t, now):
            events += self._finish()
            rec = None
        if rec is None:
            if not shot.pump:
                return events  # Nachlauf eines Bezugs, den wir nicht gesehen haben
            rec = self.current = Recording(
                started_at=self._wall() - shot.t, complete=shot.t <= RESUME_TOLERANCE_S
            )
            events.append(("start", rec))
        elif now - self._last_at > GAP_S and rec.running:
            rec.complete = False

        self._last_t, self._last_at = shot.t, now
        if len(rec.samples) < MAX_SAMPLES:
            rec.samples.append(shot.sample())
            rec.raw.append(raw)

        if shot.pump:
            rec.running = True  # auch nach einer kurzen Pumpenpause im Profil
            rec.duration, rec.weight = shot.t, shot.weight
            rec.weight_target = shot.weight_target
            events.append(("sample", rec))
        elif rec.running:
            rec.running = False
            rec.duration, rec.weight = shot.t, shot.weight
            events += [("sample", rec), ("end", rec)]
        else:
            if 0 < shot.weight - rec.weight <= MAX_DRIP_G:
                rec.weight = shot.weight
            events.append(("sample", rec))
        return events

    def tick(self) -> list[tuple[str, Recording]]:
        """Regelmäßig aufrufen: schließt Bezüge ab, zu denen nichts mehr kommt."""
        if self.current is None:
            return []
        limit = LOST_S if self.current.running else SETTLE_S
        return self._finish() if self._clock() - self._last_at > limit else []

    def close(self) -> list[tuple[str, Recording]]:
        """Beim Beenden: einen offenen Bezug so sichern, wie er ist."""
        return self._finish() if self.current else []

    def _finish(self) -> list[tuple[str, Recording]]:
        rec, self.current = self.current, None
        if rec.running:  # das Ende haben wir nicht gesehen
            rec.running = False
            rec.complete = False
        return [("final", rec)]

    def _continues(self, t: float, now: float) -> bool:
        """Derselbe Bezug? Dann ist seine Zeit so weit gelaufen wie die Uhr."""
        expected = self._last_t + now - self._last_at
        return t >= self._last_t and abs(t - expected) <= RESUME_TOLERANCE_S
