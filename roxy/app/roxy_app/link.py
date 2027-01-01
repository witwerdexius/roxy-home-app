"""Verbindung zur Roxy per Bluetooth LE.

Hier wird nur gelesen: Die App meldet sich für Benachrichtigungen an und schreibt nie in die
Befehls-Characteristic der Maschine. Ein Bezug lässt sich damit nicht starten.
tests/test_readonly.py prüft das.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Callable

from bleak import BleakClient, BleakScanner
from bleak.exc import BleakError
from bleak_retry_connector import (
    close_stale_connections_by_address,
    establish_connection,
    get_device,
)

from .protocol import DEVICE_NAME, SERVICE_UUID, SHOT_UUID, TEMP_UUID, decode

_LOG = logging.getLogger(__name__)

SCAN_S = 15.0
RETRY_S = 5.0
SILENCE_S = 20.0  # die Maschine sendet sonst alle 1 bis 2 s
DISCONNECT_S = 10.0

# EOFError: D-Bus-Verbindung abgebrochen
ERRORS = (BleakError, OSError, TimeoutError, EOFError)


class NoBluetooth(Exception):
    """Der Bluetooth-Dienst des Geräts ist nicht erreichbar."""


class BluetoothLink:
    """Hält die Verbindung, solange sie nicht für die Roxy-App freigegeben ist.

    on_message(text) bekommt jede Nachricht, on_status(status, detail) jeden Wechsel:
    searching, connecting, connected, released, silent oder error.
    """

    def __init__(
        self,
        on_message: Callable[[str], None],
        on_status: Callable[[str, str | None], None],
        *,
        address: str | None = None,
        released: bool = False,
        unclean: str | None = None,
        on_open: Callable[[str | None], None] = lambda address: None,
    ) -> None:
        self._on_message = on_message
        self._on_status = on_status
        self._address = address.upper() if address else None
        self._released = released
        self._unclean = unclean  # Adresse, deren Verbindung beim letzten Mal offen blieb
        self._on_open = on_open
        self._changed = asyncio.Event()
        self._last_message = 0.0
        self._seen: str | None = None  # Adresse der zuletzt gefundenen Maschine
        self._error: str | None = None  # bleibt sichtbar, bis eine Verbindung steht

    def _fail(self, text: str) -> None:
        self._error = text
        self._on_status("error", text)

    def release(self, released: bool) -> None:
        """Verbindung freigeben oder wieder aufnehmen."""
        self._released = released
        self._changed.set()

    async def run(self) -> None:
        if self._unclean:
            await self._close_stale(self._unclean)
        while True:
            self._changed.clear()
            if self._released:
                self._on_status("released", None)
                await self._changed.wait()
                continue
            session = asyncio.create_task(self._session())
            changed = asyncio.create_task(self._changed.wait())
            try:
                await asyncio.wait({session, changed}, return_when=asyncio.FIRST_COMPLETED)
            finally:
                changed.cancel()
                session.cancel()
                await asyncio.gather(session, changed, return_exceptions=True)

    async def _session(self) -> None:
        """Suchen, verbinden, lesen. Endet mit der Verbindung oder nach einem Fehler."""
        try:
            self._on_status("searching", self._error)
            device = await self._find()
            if device is None:
                return
            self._on_status("connecting", None)
            await self._read(device)
        except NoBluetooth as err:
            _LOG.warning("Bluetooth nicht erreichbar: %s", err)
            self._fail(f"Bluetooth ist nicht erreichbar: {err}")
            await asyncio.sleep(RETRY_S)
        except ERRORS as err:
            _LOG.warning("Verbindung fehlgeschlagen: %r", err)
            self._fail(f"Verbindung fehlgeschlagen: {err or type(err).__name__}")
            await asyncio.sleep(RETRY_S)
        except Exception as err:
            _LOG.exception("Unerwarteter Fehler")
            self._fail(f"Unerwarteter Fehler: {err or type(err).__name__}")
            await asyncio.sleep(RETRY_S)

    async def _find(self):
        def matches(device, advertisement) -> bool:
            if self._address:
                return device.address.upper() == self._address
            return (
                DEVICE_NAME in (advertisement.local_name, device.name)
                or SERVICE_UUID in advertisement.service_uuids
            )

        try:
            device = await BleakScanner.find_device_by_filter(matches, timeout=SCAN_S)
            if device:
                self._seen = device.address
            return device
        except ERRORS as err:
            # Home Assistant nutzt denselben Adapter. Kennt BlueZ die Maschine schon, geht es
            # auch ohne eigene Suche.
            known = self._address or self._seen
            if known and (device := await get_device(known)):
                return device
            raise NoBluetooth(err or type(err).__name__) from err

    async def _read(self, device) -> None:
        loop = asyncio.get_running_loop()
        gone = asyncio.Event()

        def on_data(_characteristic, data: bytearray) -> None:
            self._last_message = time.monotonic()
            self._on_message(decode(data))

        self._on_open(device.address)
        client = None
        try:
            client = await establish_connection(
                BleakClient,
                device,
                DEVICE_NAME,
                disconnected_callback=lambda _client: loop.call_soon_threadsafe(gone.set),
                max_attempts=3,
            )
            await client.start_notify(SHOT_UUID, on_data)
            await client.start_notify(TEMP_UUID, on_data)
            _LOG.info("Verbunden mit %s", device.address)
            self._last_message = time.monotonic()
            self._error = None
            self._on_status("connected", None)
            while not gone.is_set():
                try:
                    await asyncio.wait_for(gone.wait(), 1)
                except TimeoutError:
                    if time.monotonic() - self._last_message > SILENCE_S:
                        _LOG.warning("Verbunden, aber es kommen keine Daten")
                        self._on_status("silent", None)
                        await asyncio.sleep(RETRY_S)
                        return
            _LOG.info("Verbindung beendet")
        finally:
            # Ohne sauberes Trennen bliebe die Maschine für die Roxy-App belegt.
            if await self._disconnect(client, device.address):
                self._on_open(None)

    async def _disconnect(self, client, address: str) -> bool:
        if client is not None:
            try:
                async with asyncio.timeout(DISCONNECT_S):
                    await client.disconnect()
                return True
            except ERRORS as err:
                _LOG.warning("Trennen fehlgeschlagen: %r", err)
        return await self._close_stale(address)

    async def _close_stale(self, address: str) -> bool:
        try:
            async with asyncio.timeout(DISCONNECT_S):
                await close_stale_connections_by_address(address)
            return True
        except ERRORS as err:
            _LOG.warning("Aufräumen fehlgeschlagen: %r", err)
            return False
