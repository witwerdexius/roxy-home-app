"""Liest Mahlgrad und Dosis der letzten Mahlungen aus einer Mahlkönig E64 WS im Heimnetz.

Nur lesend: anmelden, Datenbank laden, `grind_log` auswerten. Die Datenbank enthält auch das
WLAN-Passwort. Sie bleibt deshalb im Arbeitsspeicher und wird nie gespeichert oder gezeigt.

Ablauf und Tabellen nach https://github.com/Tobias712/ha-mahlkoenig-e64ws (MIT), siehe
THIRD_PARTY.md. Beobachtet mit Firmware V01.16.
"""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import json
import logging
import re
import sqlite3
import ssl
from collections.abc import Callable
from datetime import UTC, datetime

import aiohttp

_LOG = logging.getLogger(__name__)

TIMEOUT_S = 30
MAX_BYTES = 20 * 1024 * 1024
MAGIC = b"SQLite format 3\x00"
MAX_GRINDS = 200
MIN_DOSE_G = 5  # darunter ist es ein Spülstoß oder Nachmahlen
BEFORE_S = 30 * 60  # so lange vor dem Bezug darf gemahlen worden sein
AFTER_S = 10  # Toleranz, falls die Uhren etwas auseinandergehen


class GrinderError(Exception):
    """Die Mühle ließ sich nicht lesen. Der Text geht an die Oberfläche."""

    retry = True


class LoginError(GrinderError):
    retry = False  # mit demselben Passwort hilft kein neuer Versuch


class CertificateChanged(GrinderError):
    retry = False


def clean_host(value: str) -> str:
    return re.sub(r"^https?://", "", value.strip()).split("/")[0]


def _query(raw: bytes, sql: str, *values) -> list[tuple]:
    """Die Datenbank im Arbeitsspeicher befragen."""
    if len(raw) < 100 or not raw.startswith(MAGIC):
        raise GrinderError("Die Mühle hat keine lesbare Datenbank geliefert.")
    data = bytearray(raw)
    if data[18] == 2:  # WAL-Modus, den eine Datenbank im Arbeitsspeicher nicht öffnen kann
        data[18] = data[19] = 1
    db = sqlite3.connect(":memory:")
    try:
        db.deserialize(bytes(data))
        return db.execute(sql, values).fetchall()
    except sqlite3.Error as err:
        _LOG.warning("Datenbank der Mühle nicht lesbar: %s", err)
        raise GrinderError(
            "Die Daten der Mühle sind nicht lesbar. Vielleicht hat ein Update sie verändert."
        ) from None
    finally:
        db.close()


def parse_setting(raw: bytes) -> dict:
    """Letzte Mahlung und worauf ihr Rezeptplatz jetzt steht.

    grind: Nummer der Mahlung, gbs: mit Grind-by-Sync, um: eingestellter Mahlgrad, seconds und
    weight: Ziele des Rezepts.
    """
    rows = _query(
        raw,
        "SELECT g.grind_id, g.recipe_gbs_enabled, d.recipe_brew_time, d.recipe_brew_weight, "
        "d.recipe_coarseness, e.recipe_gbs_data FROM grind_log g "
        "LEFT JOIN recipe_entries e ON e.recipe_index = g.recipe_index "
        "LEFT JOIN recipe_data d ON d.recipe_data_id = e.recipe_data_id "
        "WHERE g.grind_successfull AND g.grind_weight >= ? ORDER BY g.grind_id DESC LIMIT 1",
        MIN_DOSE_G * 1000,
    )
    if not rows:
        raise GrinderError("In der Mühle steht noch keine Mahlung.")
    grind_id, gbs, duration, weight, um, state = rows[0]
    try:  # Grind-by-Sync führt den Mahlgrad getrennt vom Rezept, in Zehntel-µm
        um = json.loads(state)["coursenessDeciMym"] / 10
    except (KeyError, TypeError, ValueError):
        pass
    return {
        "grind": grind_id,
        "gbs": bool(gbs),
        "um": um,
        "seconds": duration / 1000 if duration else None,
        "weight": weight / 1000 if weight else None,
    }


def parse_grinds(raw: bytes) -> list[dict]:
    """Erfolgreiche Mahlungen, die neueste zuerst: id, at (Unixzeit), um, g."""
    rows = _query(
        raw,
        "SELECT grind_id, grind_date_time, grind_ddd, grind_weight FROM grind_log "
        "WHERE grind_successfull ORDER BY grind_id DESC LIMIT ?",
        MAX_GRINDS,
    )
    grinds = []
    for grind_id, when, distance, weight in rows:
        try:
            at = datetime.fromisoformat(when)
            at = at if at.tzinfo else at.replace(tzinfo=UTC)
            grind = {"id": grind_id, "at": at.timestamp(), "um": distance / 10, "g": weight / 1000}
        except (TypeError, ValueError):
            continue
        if grind["um"] > 0 and grind["g"] > 0:
            grinds.append(grind)
    return grinds


def match(grinds: list[dict], started_at: float, used: set[int]) -> dict | None:
    """Die letzte Mahlung vor dem Bezug, die noch zu keinem anderen gehört."""
    for grind in grinds:
        if (
            grind["g"] >= MIN_DOSE_G
            and grind["id"] not in used
            and started_at - BEFORE_S <= grind["at"] <= started_at + AFTER_S
        ):
            return grind
    return None


class Grinder:
    """Eine Mühle. `load_pin` und `save_pin` merken sich ihr Zertifikat über Neustarts."""

    def __init__(
        self,
        host: str = "",
        password: str = "",
        *,
        load_pin: Callable[[], str | None] = lambda: None,
        save_pin: Callable[[str | None], None] = lambda _pin: None,
    ) -> None:
        self.host = clean_host(host)
        self._password = password
        self._load_pin = load_pin
        self._save_pin = save_pin
        self._busy = asyncio.Lock()
        self.last: dict | None = None
        self.error: str | None = None
        self.untrusted = False

    @property
    def ready(self) -> bool:
        return bool(self.host)

    def state(self) -> dict:
        return {
            "ready": self.ready,
            "last": self.last,
            "error": self.error,
            "untrusted": self.untrusted,
        }

    def forget_certificate(self) -> None:
        self._save_pin(None)

    async def grinds(self) -> list[dict]:
        found = await self._read(parse_grinds)
        self.last = found[0] if found else None
        return found

    async def setting(self) -> dict:
        return await self._read(parse_setting)

    async def _read(self, parse: Callable):
        if not self.ready:
            raise GrinderError("Es ist keine Mühle eingerichtet.")
        async with self._busy:
            self.error, self.untrusted = None, False
            try:
                async with asyncio.timeout(TIMEOUT_S):
                    return parse(await self._download())
            except GrinderError as err:
                self.error, self.untrusted = str(err), isinstance(err, CertificateChanged)
                raise
            except (aiohttp.ClientError, OSError, TimeoutError) as err:
                _LOG.warning("Mühle nicht erreichbar: %r", err)
                self.error = (
                    "Die Mühle ist nicht erreichbar. Ist sie eingeschaltet, im WLAN und stimmt "
                    "die Adresse?"
                )
                raise GrinderError(self.error) from None

    async def _fingerprint(self) -> str:
        """Die Mühle hat ein selbst ausgestelltes Zertifikat. Wir merken uns das erste."""
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE
        host, _, port = self.host.partition(":")
        _, writer = await asyncio.open_connection(host, int(port or 443), ssl=context)
        try:
            der = writer.get_extra_info("ssl_object").getpeercert(binary_form=True)
        finally:
            writer.close()
            with contextlib.suppress(OSError, ssl.SSLError):
                await writer.wait_closed()
        return hashlib.sha256(der).hexdigest()

    async def _download(self) -> bytes:
        pin = self._load_pin()
        if not pin:
            pin = await self._fingerprint()
            self._save_pin(pin)
        # Das Passwort geht nur an das gemerkte Zertifikat. `unsafe`: Cookies auch bei IP-Adressen
        async with aiohttp.ClientSession(
            connector=aiohttp.TCPConnector(ssl=aiohttp.Fingerprint(bytes.fromhex(pin))),
            cookie_jar=aiohttp.CookieJar(unsafe=True),
        ) as session:
            try:
                await self._request(session, "GET", "/login.php")
                if self._password:
                    form = {"userRole": "Owner", "password": self._password, "login": ""}
                    await self._request(session, "POST", "/login.php", data=form)
                _, body = await self._request(session, "POST", "/rest_api/check_session", json={})
                if body.strip() != b"session_valid":
                    raise LoginError(
                        "Die Mühle lehnt die Anmeldung ab. Prüfe ihr Besitzer-Passwort in der "
                        "Konfiguration des Add-ons."
                    )
                status, body = await self._request(session, "GET", "/rest_api/download_database")
            except aiohttp.ServerFingerprintMismatch:
                raise CertificateChanged(
                    "Die Mühle zeigt ein anderes Zertifikat als bisher. Nach einem Update oder "
                    "Zurücksetzen der Mühle ist das normal."
                ) from None
        if status != 200:
            raise GrinderError(f"Die Mühle gibt ihre Daten nicht heraus (Fehler {status}).")
        return body

    async def _request(self, session, method: str, path: str, **kwargs) -> tuple[int, bytes]:
        async with session.request(
            method, f"https://{self.host}{path}", allow_redirects=False, **kwargs
        ) as response:
            body = bytearray()
            async for chunk in response.content.iter_chunked(65536):
                body += chunk
                if len(body) > MAX_BYTES:
                    raise GrinderError("Die Antwort der Mühle ist zu groß.")
            if response.status >= 500:
                raise GrinderError(f"Die Mühle meldet Fehler {response.status}.")
            return response.status, bytes(body)
