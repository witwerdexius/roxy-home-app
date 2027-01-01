import asyncio

import pytest
from bleak.exc import BleakCharacteristicNotFoundError, BleakError
from roxy_app import link as module
from roxy_app.link import BluetoothLink
from roxy_app.protocol import SHOT_UUID, TEMP_UUID


class Device:
    address = "AA:BB:CC:DD:EE:FF"
    name = "ROXY"


class Client:
    def __init__(self, gone):
        self.gone = gone
        self.notify = {}
        self.disconnected = False
        self.is_connected = True
        self.services = []
        self.outdated = False

    async def start_notify(self, uuid, callback):
        if self.outdated:
            raise BleakCharacteristicNotFoundError(uuid)
        self.notify[uuid] = callback

    async def disconnect(self):
        self.disconnected = True


class Radio:
    """Ersetzt Bluetooth: merkt sich Verbindungen und Aufräumversuche."""

    def __init__(self):
        self.clients, self.closed, self.found, self.fail = [], [], Device(), None
        self.failed_attempts = 0
        self.outdated, self.forgotten = False, []

    async def find(self, _filter, timeout):
        await asyncio.sleep(0.01)
        if isinstance(self.found, Exception):
            raise self.found
        return self.found

    async def establish(self, _cls, _device, _name, disconnected_callback, max_attempts):
        if self.fail:
            raise self.fail
        for _ in range(self.failed_attempts):
            disconnected_callback(None)
        self.clients.append(Client(disconnected_callback))
        self.clients[-1].outdated = self.outdated
        return self.clients[-1]

    async def close(self, address):
        self.closed.append(address)

    async def forget(self, address):
        assert self.clients[-1].disconnected  # erst trennen, dann vergessen
        self.forgotten.append(address)
        self.outdated = False
        return True


@pytest.fixture
def radio(monkeypatch):
    radio = Radio()
    monkeypatch.setattr(module.BleakScanner, "find_device_by_filter", radio.find)
    monkeypatch.setattr(module, "establish_connection", radio.establish)
    monkeypatch.setattr(module, "close_stale_connections_by_address", radio.close)
    monkeypatch.setattr(module, "clear_cache", radio.forget)
    monkeypatch.setattr(module, "RETRY_S", 0.01)
    return radio


@pytest.fixture
async def start():
    tasks = []

    def run(**kw):
        seen = {"messages": [], "status": [], "open": []}
        link = BluetoothLink(
            seen["messages"].append,
            lambda status, detail: seen["status"].append(status),
            on_open=seen["open"].append,
            **kw,
        )
        tasks.append(asyncio.create_task(link.run()))
        return link, seen

    yield run
    for task in tasks:
        task.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)


async def until(condition):
    async with asyncio.timeout(2):
        while not condition():
            await asyncio.sleep(0.005)


async def test_reads_and_releases(radio, start):
    link, seen = start()
    await until(lambda: "connected" in seen["status"])
    client = radio.clients[0]
    assert set(client.notify) == {SHOT_UUID, TEMP_UUID}
    client.notify[TEMP_UUID](None, bytearray(b"TEMP:1;2;3;4;0\x00"))
    assert seen["messages"] == ["TEMP:1;2;3;4;0"]

    link.release(True)
    await until(lambda: seen["status"][-1] == "released")
    assert client.disconnected
    assert seen["open"] == [Device.address, None]
    await asyncio.sleep(0.05)
    assert len(radio.clients) == 1

    link.release(False)
    await until(lambda: len(radio.clients) == 2)


async def test_reconnects_after_loss(radio, start):
    start()
    await until(lambda: radio.clients)
    await asyncio.sleep(0.02)
    radio.clients[0].gone(None)
    await until(lambda: len(radio.clients) == 2)
    assert radio.clients[0].disconnected


async def test_failed_attempt_before_success_does_not_end_the_connection(radio, start):
    """establish_connection meldet auch das Ende gescheiterter Versuche."""
    radio.failed_attempts = 1
    _, seen = start()
    await until(lambda: "connected" in seen["status"])
    await asyncio.sleep(0.05)
    assert len(radio.clients) == 1
    assert not radio.clients[0].disconnected


async def test_silence_is_shown_but_keeps_the_connection(radio, start, monkeypatch):
    monkeypatch.setattr(module, "SILENCE_S", 0.01)
    monkeypatch.setattr(module, "POLL_S", 0.01)
    _, seen = start()
    await until(lambda: seen["status"][-1:] == ["silent"])
    radio.clients[0].notify[TEMP_UUID](None, bytearray(b"TEMP:1;2;3;4;0"))
    monkeypatch.setattr(module, "SILENCE_S", 10)
    await until(lambda: seen["status"][-1] == "connected")
    assert len(radio.clients) == 1


async def test_notices_loss_without_a_callback(radio, start, monkeypatch):
    monkeypatch.setattr(module, "POLL_S", 0.01)
    start()
    await until(lambda: radio.clients)
    radio.clients[0].is_connected = False
    await until(lambda: len(radio.clients) == 2)


async def test_failed_connection_is_cleaned_up_and_retried(radio, start):
    radio.fail = BleakError("nein")
    _, seen = start()
    await until(lambda: seen["status"].count("error") >= 2)
    assert radio.closed[0] == Device.address


async def test_no_bluetooth(radio, start):
    radio.found = OSError("kein Dienst")
    _, seen = start()
    await until(lambda: "error" in seen["status"])


async def test_cleans_up_after_crash(radio, start):
    start(unclean=Device.address)
    await until(lambda: radio.clients)
    assert radio.closed == [Device.address]


async def test_starts_released(radio, start):
    _, seen = start(released=True)
    await until(lambda: seen["status"] == ["released"])
    assert not radio.clients


async def test_outdated_service_list_is_dropped(radio, start):
    """Fehlt der Messwert-Kanal, wird die gemerkte Liste verworfen und neu eingelesen."""
    radio.outdated = True
    _, seen = start()
    await until(lambda: "connected" in seen["status"])
    assert radio.forgotten == [Device.address]
    assert len(radio.clients) == 2
    assert seen["status"].count("error") == 1


async def test_other_errors_keep_the_service_list(radio, start):
    radio.fail = BleakError("nein")
    _, seen = start()
    await until(lambda: "error" in seen["status"])
    assert not radio.forgotten
