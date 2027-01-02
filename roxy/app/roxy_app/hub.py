"""Verbindet Maschine, Aufzeichnung, Datenbank und Oberfläche."""

from __future__ import annotations

import asyncio
import logging
import time
from collections import deque
from collections.abc import Coroutine

from .ai import DEFAULT_MODEL, MAX_STEP_UM, Ai
from .grinder import Grinder, GrinderError, match
from .protocol import Shot, parse
from .recorder import Recorder, Recording
from .store import Invalid, Store
from .xenia import Xenia, brew_time

_LOG = logging.getLogger(__name__)

RAW_LINES = 300
LOG_LINES = 200
ADJUST_S = 10  # so lange hat die Mühle Zeit, sich zu verstellen
GRINDER_DELAYS_S = (0, 20, 120)  # Versuche, die Mühle nach einem Bezug zu lesen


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
        grinder: Grinder | None = None,
        xenia: Xenia | None = None,
    ):
        self.store = store
        self.demo = demo
        self.recorder = recorder or Recorder()
        self.ai = ai or Ai("")
        self.grinder = grinder or Grinder()
        self.xenia = xenia  # nur, wenn „An Mühle senden“ eingeschaltet ist
        if xenia:
            xenia.on_change = lambda: self.broadcast(self.state())
            xenia.on_done = self._sent
        self._tasks: set[asyncio.Task] = set()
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
            if self.xenia:
                self.xenia.tick()

    def close(self) -> None:
        for task in self._tasks:
            task.cancel()
        self._handle(self.recorder.close(), closing=True)

    def _handle(self, events: list[tuple[str, Recording]], *, closing: bool = False) -> None:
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
                if kind == "final" and shot and shot["kind"] == "espresso" and not closing:
                    self._read_grinder(shot)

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

    def _read_grinder(self, shot: dict) -> None:
        if not self.grinder.ready or shot["grinder"]:
            return
        self._start(self._grind_after(shot["id"]))

    def _start(self, work: Coroutine) -> None:
        task = asyncio.create_task(work)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def _grind_after(self, shot_id: int) -> None:
        """Nach einem Bezug: Mahlgrad und Dosis nachtragen, ohne dass jemand etwas tut."""
        for delay in GRINDER_DELAYS_S:
            await asyncio.sleep(delay)
            try:
                shot = await self.grind(shot_id, force=False)
            except GrinderError as err:
                _LOG.warning("Mühle: %s", err)
                if not err.retry:
                    return
            except Exception:
                _LOG.exception("Mahlung konnte nicht gespeichert werden")
                return
            else:
                if shot:
                    self.broadcast({"type": "grind", "shot": shot})
                return

    # Für die Oberfläche

    async def grind(self, shot_id: int, *, force: bool = True) -> dict | None:
        """Die Mahlung zu einem Bezug aus der Mühle holen und speichern."""
        shot = self.store.shot(shot_id)
        if shot is None:
            return None
        grinds = await self.grinder.grinds()
        found = match(grinds, shot["started_at"], self.store.used_grinds(shot_id))
        if found is None:
            error = GrinderError(
                "In der halben Stunde vor diesem Bezug steht in der Mühle keine passende Mahlung."
            )
            error.retry = False
            raise error
        _LOG.info("Mahlung zum Bezug: %.1f µm, %.1f g", found["um"], found["g"])
        return self.store.save_grind(shot_id, found, force=force)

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
        if self.xenia and (self.xenia.state or {}).get("shot") == shot_id:
            self.xenia.cancel()  # der alte Vorschlag gilt nicht mehr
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

    async def send_grind(self, shot_id: int) -> dict | None:
        """Den Mahlgrad aus dem Tipp bereitlegen. Die Mühle holt ihn beim Druck auf den Knopf."""
        shot = self.store.shot(shot_id)
        if shot is None:
            return None
        if self.xenia is None:
            raise Invalid("„An Mühle senden“ ist in der Konfiguration des Add-ons ausgeschaltet.")
        target = ((shot["tip"] or {}).get("grind") or {}).get("to")
        if not target:
            raise Invalid("Dieser Tipp enthält keinen neuen Mahlgrad.")
        if self.xenia.state:
            raise Invalid("Es läuft schon ein Auftrag an die Mühle.")
        if not self.xenia.connected:
            raise GrinderError(
                "Die Mühle fragt die App nicht ab. Ist an der Mühle „Enable Xenia“ an, stimmt dort "
                "die IP-Adresse des Raspberry Pi und ist beim Add-on Port 80 eingetragen?"
            )
        now = await self.grinder.setting()
        if not shot["grinder"] or shot["grinder"]["id"] != now["grind"]:
            raise Invalid("Dieser Bezug gehört nicht zur letzten Mahlung der Mühle.")
        if not now["gbs"] or not now["um"] or not now["seconds"] or not now["weight"]:
            raise Invalid(
                "Das Rezept an der Mühle braucht Grind-by-Sync mit Brew Time und Brew Weight. "
                "Schalte es dort ein und mahle neu."
            )
        if round(now["um"]) == target:
            raise Invalid(f"Die Mühle steht schon auf {target} µm.")
        seconds = brew_time(now["um"], target, now["seconds"])
        if seconds is None or abs(now["um"] - target) > MAX_STEP_UM + 0.5:
            raise Invalid(f"Von {now['um']:.0f} auf {target} µm ist zu viel auf einmal.")
        if self.xenia.state:  # inzwischen von einem anderen Gerät aus
            raise Invalid("Es läuft schon ein Auftrag an die Mühle.")
        _LOG.info(
            "An die Mühle: %.1f auf %s µm, Zielzeit %.1f s, gemeldet werden %.1f s",
            now["um"], target, now["seconds"], seconds,
        )  # fmt: skip
        self.xenia.arm(
            {"shot": shot_id, "seconds": seconds, "weight": now["weight"],
             "from": now["um"], "to": target, "tip": shot["tip"]["at"]}
        )  # fmt: skip
        return self.state()

    def _sent(self, job: dict) -> None:
        self._start(self._check_sent(job))

    async def _check_sent(self, job: dict) -> None:
        """Ablesen, worauf die Mühle jetzt wirklich steht, und beim Tipp vermerken."""
        await asyncio.sleep(ADJUST_S)
        got = None
        try:
            got = (await self.grinder.setting())["um"]
        except GrinderError as err:
            _LOG.warning("Mühle nach dem Senden nicht lesbar: %s", err)
        _LOG.info("Mühle: vorher %.1f, gewünscht %s, jetzt %s µm", job["from"], job["to"], got)
        shot = self.store.shot(job["shot"])
        if shot and shot["tip"] and shot["tip"]["at"] == job["tip"]:
            sent = {"from": job["from"], "got": got, "seconds": job["seconds"], "at": time.time()}
            shot = self.store.save_tip(shot["id"], shot["tip"] | {"sent": sent})
            self.broadcast({"type": "grind", "shot": shot})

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
            "grinder": self.grinder.ready,
            "can_send": self.xenia is not None,
            "sending": self.xenia.state if self.xenia else None,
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
