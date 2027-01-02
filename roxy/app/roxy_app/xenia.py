"""Spielt für die Mühle eine Xenia-Maschine, damit sie ihren Mahlgrad ändert (Grind-by-Sync).

Die E64 WS lässt sich keinen Mahlgrad schicken. Sie fragt aber alle 2 s eine „Xenia“ nach dem
letzten Bezug und rechnet aus dessen Zeit den nächsten Mahlgrad aus. Wir melden ihr deshalb die
Zeit, die zum gewünschten Mahlgrad führen soll. Ob das gestimmt hat, liest `grinder.py` danach ab.

Die Mühle wertet einen Bezug nur nach einem Druck auf ihren Drehknopf. Bei einer echten Xenia
startet der den Bezug. Hier löst er an der Roxy nichts aus und wird auch nie weitergegeben.

Pfade, Felder und Werte nach https://github.com/Tobias712/ha-mahlkoenig-e64ws und
https://github.com/ressl/mahlkoenig-e64-ws (beide MIT), siehe THIRD_PARTY.md.
"""

from __future__ import annotations

import asyncio
import logging
import socket
import time
from collections.abc import Callable
from datetime import UTC, datetime

from aiohttp import web

_LOG = logging.getLogger(__name__)

POLLED_S = 10  # so lange nach der letzten Abfrage gilt die Mühle als verbunden
ARMED_S = 10 * 60  # so lange wartet ein Auftrag auf den Drehknopf
DECLINE_S = 5  # Knopf ohne Auftrag: kurz „läuft“, dann abgebrochen
FINISHED_S = 6  # so lange ist das Ergebnis zu sehen
MIN_S, MAX_S = 11, 79  # außerhalb von 10 bis 80 s ignoriert die Mühle den Bezug
RATIO = (0.75, 1.33)  # mehr Änderung auf einmal melden wir nie
RESOLVE_S = 60


def brew_time(now_um: float, target_um: float, recipe_s: float) -> float | None:
    """Die Zeit, aus der die Mühle `target_um` errechnen soll, oder None.

    Annahme: neuer Mahlgrad = alter x gemeldete Zeit / Zielzeit. Lief der Bezug zu schnell, mahlt
    sie also feiner. Ältere Bezüge fließen bei ihr mit ein, deshalb ist das nur eine Näherung.
    """
    if now_um <= 0 or not RATIO[0] <= target_um / now_um <= RATIO[1]:
        return None
    seconds = round(recipe_s * target_um / now_um, 1)
    return seconds if MIN_S <= seconds <= MAX_S else None


class Xenia:
    """Bereit, läuft, fertig, bereit. Ein Auftrag wartet auf den Drehknopf."""

    def __init__(
        self,
        on_change: Callable[[], None] = lambda: None,
        on_done: Callable[[dict], None] = lambda _job: None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.on_change = on_change
        self.on_done = on_done
        self._clock = clock
        self._polled: float | None = None
        self._phase = "idle"
        self._since = 0.0
        self._armed_at = 0.0
        self.job: dict | None = None  # {"shot", "seconds", "weight", ...}

    @property
    def connected(self) -> bool:
        return self._polled is not None and self._clock() - self._polled <= POLLED_S

    @property
    def state(self) -> dict | None:
        """Für die Oberfläche: Auftrag und ob er auf den Knopf wartet."""
        if self.job is None:
            return None
        return {"shot": self.job["shot"], "phase": "armed" if self._phase == "idle" else "running"}

    def arm(self, job: dict) -> None:
        self.job, self._armed_at = job, self._clock()
        self.on_change()

    def cancel(self) -> None:
        if self.job and self._phase == "idle":
            self.job = None
            self.on_change()

    def tick(self) -> None:
        now = self._clock()
        if self._phase == "running":
            if now - self._since >= (self.job["seconds"] if self.job else DECLINE_S):
                self._phase, self._since = "finished", now
        elif self._phase == "finished":
            if now - self._since >= FINISHED_S:
                self._phase = "idle"
                job, self.job = self.job, None
                if job:
                    self.on_change()
                    self.on_done(job)
        elif self.job and now - self._armed_at > ARMED_S:
            _LOG.info("Auftrag an die Mühle verfallen, der Drehknopf wurde nicht gedrückt")
            self.cancel()

    # Anfragen der Mühle

    def handle(self, method: str, path: str) -> dict:
        self._polled = self._clock()
        self.tick()
        if (method, path) == ("GET", "/api/v2/machine"):
            return self._identity()
        if (method, path) == ("GET", "/api/v2/mako"):
            return self._status()
        if (method, path) == ("POST", "/api/v2/brewratio"):
            self.cancel()  # neu gemahlen: der Auftrag gehörte zur vorigen Mahlung
        elif (method, path) == ("POST", "/api/v2/scripts/execute") and self._phase == "idle":
            _LOG.info("Drehknopf gedrückt%s", "" if self.job else ", aber es gibt keinen Auftrag")
            self._phase, self._since = "running", self._clock()
            self.on_change()
        return {}

    @staticmethod
    def _identity() -> dict:
        return {
            "MA_TYPE": 1,
            "MA_SUBTYPE": 0,
            "MA_SN": "0000000000",
            "FW_VERSION_MAJOR": 4,
            "FW_VERSION_MINOR": 226,
            "ESP_FW_MAJOR": 3,
            "ESP_FW_MINOR": 87,
            "MA_MAX_AMPERE": 13,
            "MA_FIX_WATER_SUPPLY": 0,
            "BLE": 0,
            "MA_DELAY": -1,
        }

    def _status(self) -> dict:
        status, extraction, seconds, weight = 1, 0, 0.0, 0.0  # an und bereit
        if self._phase == "running":
            status, extraction, seconds = 3, 1, self._clock() - self._since
        elif self._phase == "finished":
            status, extraction = 4, 2  # 2: abgebrochen, die Mühle ändert nichts
            if self.job:
                extraction, seconds, weight = 1, self.job["seconds"], self.job["weight"]
        return {
            "REAL_EXTRACTION_TIME_MS": round(seconds * 1000),
            "PU_SENS_FLOW_METER_VOLUME": weight,
            "PU_SENS_FLOW_METER_FLOWRATE": 0.0,
            "BG_SET_TEMP": 93.0,  # immer warm und Wasser da, sonst mahlt die Mühle nicht
            "BG_SENS_TEMP": 93.0,
            "TANK_LEVEL": 1,
            "script": "",
            "TIMESTAMP": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "MA_EXTRACTION_STATUS": extraction,
            "MA_STATUS": status,
        }


def create_xenia_app(xenia: Xenia, grinder_host: str) -> web.Application:
    """Eigener Server nur für die Mühle. Andere Geräte bekommen keine Antwort."""
    host = grinder_host.partition(":")[0]
    allowed: set[str] = set()
    resolved_at = -RESOLVE_S
    refused: set[str] = set()

    async def handle(request: web.Request) -> web.Response:
        nonlocal allowed, resolved_at
        if request.remote not in allowed and time.monotonic() - resolved_at >= RESOLVE_S:
            resolved_at = time.monotonic()
            try:
                found = await asyncio.get_running_loop().getaddrinfo(host, None)
                allowed = {address[4][0] for address in found}
            except socket.gaierror:
                _LOG.warning("Adresse der Mühle nicht gefunden")
        if request.remote not in allowed:
            if request.remote not in refused and len(refused) < 20:
                refused.add(request.remote)
                _LOG.warning("Abfrage von %s abgelehnt, das ist nicht die Mühle", request.remote)
            return web.Response(status=403)
        if not xenia.connected:
            _LOG.info("Die Mühle fragt die App ab")
        return web.json_response(xenia.handle(request.method, request.path.rstrip("/")))

    app = web.Application(client_max_size=4096)
    app.router.add_route("*", "/{path:.*}", handle)
    return app
