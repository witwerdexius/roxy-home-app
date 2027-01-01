"""Verbindet Maschine, Aufzeichnung, Datenbank und Oberfläche."""

from __future__ import annotations

import asyncio
import logging
import time
from collections import deque

from .ai import DEFAULT_MODEL, Ai
from .protocol import Shot, parse
from .recorder import Recorder, Recording
from .store import Invalid, Store

_LOG = logging.getLogger(__name__)

RAW_LINES = 300
LOG_LINES = 200


class LogBuffer(logging.Handler):
    """Die letzten Zeilen des Protokolls, damit sie sich am iPhone ansehen lassen."""

    def __init__(self) -> None:
        super().__init__(logging.INFO)
        self.lines: deque[str] = deque(maxlen=LOG_LINES)
        self.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))

    def emit(self, record: logging.LogRecord) -> None:
        self.lines.append(self.format(record))


class Hub:
    def __init__(
        self,
        store: Store,
        *,
        demo: bool = False,
        recorder: Recorder | None = None,
        ai: Ai | None = None,
    ):
        self.store = store
        self.demo = demo
        self.recorder = recorder or Recorder()
        self.ai = ai or Ai("")
        self.link = None  # setzt __main__
        self.status = "searching"
        self.detail: str | None = None
        self.live: dict = {}
        self.raw: deque[tuple[float, str]] = deque(maxlen=RAW_LINES)
        self.log = LogBuffer()
        self.clients: set[asyncio.Queue] = set()

    # Von der Maschine

    def on_status(self, status: str, detail: str | None) -> None:
        if (status, detail) == (self.status, self.detail):
            return
        self.status, self.detail = status, detail
        if status != "connected":
            self.live = {}
        self.broadcast(self.state())

    def on_message(self, text: str) -> None:
        self.raw.append((time.time(), text))
        message = parse(text)
        if message is None:
            _LOG.debug("Unbekannte Nachricht: %r", text)
            return
        if isinstance(message, Shot):
            self.live = {
                "pressure": message.pressure,
                "pressure_target": message.pressure_target,
                "flow": message.flow,
                "flow_target": message.flow_target,
                "temp": message.temp,
                "temp_target": message.temp_target,
                "weight": message.weight,
                "weight_target": message.weight_target,
                "t": message.t,
                "brewing": message.pump,
            }
            self._handle(self.recorder.feed(message, text))
        else:
            self.live |= {"temp": message.temp, "temp_target": message.temp_target}
            self.broadcast(self.state())

    async def run(self) -> None:
        """Schließt Bezüge ab, nach denen nichts mehr kommt."""
        while True:
            await asyncio.sleep(1)
            self._handle(self.recorder.tick())

    def close(self) -> None:
        self._handle(self.recorder.close())

    def _handle(self, events: list[tuple[str, Recording]]) -> None:
        for kind, rec in events:
            if kind in ("end", "final"):
                self._save(rec)
            if kind == "sample":
                self.broadcast({"type": "sample", "sample": rec.samples[-1], "live": self.live})
            elif kind == "start":
                self.broadcast({"type": "start", "recipe": self.active_recipe()})
            else:
                shot = self.store.shot(rec.id) if rec.id else None
                self.broadcast({"type": kind, "shot": shot})

    def _save(self, rec: Recording) -> None:
        if rec.id is not None and self.store.shot(rec.id) is None:
            return  # inzwischen gelöscht
        new = rec.id is None
        try:
            rec.id = self.store.save_shot(rec.summary(), rec.samples, rec.raw, rec.id)
            recipe = self.active_recipe()
            if new and recipe and self.store.shot(rec.id)["kind"] == "espresso":
                self.store.update_shot(rec.id, {"recipe_id": recipe["id"]})
        except Exception:  # ein voller Speicher darf die Live-Ansicht nicht anhalten
            _LOG.exception("Bezug konnte nicht gespeichert werden")

    # Für die Oberfläche

    def active_recipe(self) -> dict | None:
        return self.store.recipe(self.store.get("active_recipe"))

    def set_active_recipe(self, recipe_id: int | None) -> None:
        self.store.set("active_recipe", recipe_id)
        self.broadcast(self.state())

    def ai_model(self) -> str:
        return self.store.get("ai_model", DEFAULT_MODEL)

    async def tip(self, shot_id: int) -> dict | None:
        """KI-Tipp holen und beim Bezug speichern."""
        shot = self.store.shot(shot_id)
        if shot is None:
            return None
        tip = await self.ai.tip(shot, self.store.earlier(shot), self.ai_model())
        return self.store.save_tip(shot_id, tip)

    async def profile_tip(self, recipe_id: int) -> dict | None:
        """Vorschlag holen und beim Rezept speichern. An die Maschine geht nichts."""
        recipe = self.store.recipe(recipe_id)
        if recipe is None:
            return None
        tip = await self.ai.profile(recipe, self.store.recent(recipe_id), self.ai_model())
        now = self.store.recipe(recipe_id)
        if now and now["stages"] != recipe["stages"]:
            raise Invalid("Das Profil hat sich inzwischen geändert. Hole den Vorschlag nochmal.")
        return self.store.save_profile_tip(recipe_id, tip)

    def set_released(self, released: bool) -> None:
        self.store.set("released", released)
        if self.link:
            self.link.release(released)

    def state(self) -> dict:
        return {
            "type": "state",
            "status": self.status,
            "detail": self.detail,
            "demo": self.demo,
            "released": self.store.get("released", False),
            "live": self.live,
            "recipe": self.active_recipe(),
            "ai": self.ai.ready,
        }

    def snapshot(self) -> dict:
        """Alles, was eine neu geöffnete Seite braucht."""
        rec = self.recorder.current
        if rec:
            shot = {
                "id": rec.id,
                "running": rec.running,
                "samples": rec.samples,
                "started_at": rec.started_at,
                "duration": rec.duration,
                "weight": rec.weight,
                "weight_target": rec.weight_target,
            }
        else:
            last = self.store.shots(limit=1, flushes=True)
            shot = self.store.shot(last[0]["id"]) if last else None
        return self.state() | {"type": "snapshot", "shot": shot}

    def broadcast(self, message: dict) -> None:
        for queue in list(self.clients):
            try:
                queue.put_nowait(message)
            except asyncio.QueueFull:  # hängende Seite: sie verbindet sich neu
                self.clients.discard(queue)
                while not queue.empty():
                    queue.get_nowait()
                queue.put_nowait(None)
