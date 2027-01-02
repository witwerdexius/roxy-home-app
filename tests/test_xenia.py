import json
import sqlite3

import pytest
from roxy_app import hub as hub_module
from roxy_app.grinder import Grinder, parse_setting
from roxy_app.hub import Hub
from roxy_app.store import Store
from roxy_app.web import create_app
from roxy_app.xenia import Xenia, brew_time, create_xenia_app

SUMMARY = {"started_at": 1000.0, "kind": "espresso", "complete": True, "duration": 27.0,
           "weight": 41.0, "weight_target": 41.4, "max_pressure": 9.0, "avg_temp": 92.0,
           "first_drip": 6.0}  # fmt: skip
MAKO, KNOB = "/api/v2/mako", "/api/v2/scripts/execute"


class Clock:
    now = 0.0

    def __call__(self):
        return self.now


def database(tmp_path, *, gbs=1, um=630):
    path = tmp_path / "x.db"
    path.unlink(missing_ok=True)
    db = sqlite3.connect(path)
    db.executescript(
        "CREATE TABLE grind_log (grind_id INTEGER PRIMARY KEY, grind_weight INTEGER, "
        "grind_successfull INTEGER, recipe_index INTEGER, recipe_gbs_enabled INTEGER);"
        "CREATE TABLE recipe_entries (recipe_index INTEGER, recipe_data_id INTEGER, "
        "recipe_gbs_data BLOB);"
        "CREATE TABLE recipe_data (recipe_data_id INTEGER, recipe_brew_time INTEGER, "
        "recipe_brew_weight INTEGER, recipe_coarseness INTEGER);"
    )
    db.execute("INSERT INTO grind_log VALUES (7, 18000, 1, 2, ?)", (gbs,))
    state = json.dumps({"coursenessDeciMym": um}).encode() if um else None
    db.execute("INSERT INTO recipe_entries VALUES (2, 5, ?)", (state,))
    db.execute("INSERT INTO recipe_data VALUES (5, 27000, 41400, 65)")
    db.commit()
    db.close()
    return path.read_bytes()


def test_setting_of_the_grinder(tmp_path):
    assert parse_setting(database(tmp_path)) == {
        "grind": 7, "gbs": True, "um": 63.0, "seconds": 27.0, "weight": 41.4
    }  # fmt: skip
    assert parse_setting(database(tmp_path, um=None))["um"] == 65  # Wert aus dem Rezept


def test_brew_time():
    assert brew_time(63, 60, 27) == 25.7  # schneller gemeldet: feiner
    assert brew_time(63, 66, 27) == 28.3
    assert brew_time(63, 30, 27) is None
    assert brew_time(63, 60, 10) is None  # würde die Mühle ignorieren


def test_shot_is_reported_after_the_knob():
    clock, done = Clock(), []
    xenia = Xenia(on_done=done.append, clock=clock)
    job = {"shot": 1, "seconds": 25.7, "weight": 41.4}
    xenia.arm(job)
    assert xenia.handle("GET", MAKO)["MA_STATUS"] == 1
    xenia.handle("POST", KNOB)
    clock.now = 20
    status = xenia.handle("GET", MAKO)
    assert (status["MA_STATUS"], status["REAL_EXTRACTION_TIME_MS"]) == (3, 20000)
    clock.now = 26
    status = xenia.handle("GET", MAKO)
    assert (status["MA_STATUS"], status["MA_EXTRACTION_STATUS"]) == (4, 1)
    assert status["REAL_EXTRACTION_TIME_MS"] == 25700
    assert status["PU_SENS_FLOW_METER_VOLUME"] == 41.4
    clock.now = 33
    assert xenia.handle("GET", MAKO)["MA_STATUS"] == 1
    assert done == [job]


def test_knob_without_job_changes_nothing():
    clock, done = Clock(), []
    xenia = Xenia(on_done=done.append, clock=clock)
    xenia.handle("POST", KNOB)
    clock.now = 6
    assert xenia.handle("GET", MAKO)["MA_EXTRACTION_STATUS"] == 2  # abgebrochen
    clock.now = 13
    assert xenia.handle("GET", MAKO)["MA_STATUS"] == 1
    assert done == []


def test_job_ends_with_new_grind_or_time():
    clock = Clock()
    xenia = Xenia(clock=clock)
    job = {"shot": 1, "seconds": 25, "weight": 40}
    xenia.arm(job)
    xenia.handle("POST", "/api/v2/brewratio")
    assert xenia.state is None
    xenia.arm(job)
    clock.now = 601
    xenia.tick()
    assert xenia.state is None


async def test_only_the_grinder_gets_answers(aiohttp_client):
    client = await aiohttp_client(create_xenia_app(Xenia(), "127.0.0.1"))
    assert (await (await client.get("/api/v2/machine")).json())["MA_TYPE"] == 1
    other = await aiohttp_client(create_xenia_app(Xenia(), "192.0.2.1"))
    assert (await other.get("/api/v2/machine")).status == 403


@pytest.fixture
def setup(tmp_path, monkeypatch):
    monkeypatch.setattr(hub_module, "ADJUST_S", 0)
    clock = Clock()
    grinder = Grinder("muehle")
    raw = [database(tmp_path)]

    async def download():
        return raw[0]

    grinder._download = download
    hub = Hub(Store(tmp_path / "roxy.db"), grinder=grinder, xenia=Xenia(clock=clock))
    shot_id = hub.store.save_shot(SUMMARY, [], [], None)
    hub.store.save_grind(shot_id, {"id": 7, "at": 900, "um": 63.0, "g": 18.0})
    hub.store.save_tip(shot_id, {"text": "x", "at": 1, "grind": {"from": 63, "to": 60}})
    yield hub, shot_id, clock, raw
    hub.store.close()


async def test_send_from_tip_to_result(setup, aiohttp_client, tmp_path):
    hub, shot_id, clock, raw = setup
    client = await aiohttp_client(create_app(hub))
    url = f"/api/shots/{shot_id}/send"
    response = await client.post(url, json={})
    assert response.status == 502
    assert "fragt die App nicht ab" in (await response.json())["error"]

    hub.xenia.handle("GET", MAKO)
    state = await (await client.post(url, json={})).json()
    assert state["sending"] == {"shot": shot_id, "phase": "armed"}
    assert hub.xenia.job["seconds"] == 25.7
    assert (await client.post(url, json={})).status == 400  # schon einer unterwegs

    hub.xenia.handle("POST", KNOB)
    clock.now = 26
    hub.xenia.tick()
    raw[0] = database(tmp_path, um=604)
    clock.now = 33
    hub.xenia.tick()
    for task in list(hub._tasks):
        await task
    shot = hub.store.shot(shot_id)
    assert (shot["tip"]["sent"]["got"], shot["tip"]["sent"]["from"]) == (60.4, 63.0)
    assert hub.state()["sending"] is None


async def test_send_refuses(setup, aiohttp_client, tmp_path):
    hub, shot_id, _, raw = setup
    client = await aiohttp_client(create_app(hub))
    hub.xenia.handle("GET", MAKO)

    async def refused():
        response = await client.post(f"/api/shots/{shot_id}/send", json={})
        assert response.status == 400
        assert hub.xenia is None or hub.xenia.job is None
        return (await response.json())["error"]

    raw[0] = database(tmp_path, gbs=0)
    assert "Grind-by-Sync" in await refused()
    raw[0] = database(tmp_path, um=600)
    assert "schon" in await refused()
    raw[0] = database(tmp_path, um=800)
    assert "zu viel" in await refused()
    hub.store.save_grind(shot_id, {"id": 6, "at": 900, "um": 63.0, "g": 18.0}, force=True)
    assert "letzten Mahlung" in await refused()
    hub.xenia = None
    assert "ausgeschaltet" in await refused()
