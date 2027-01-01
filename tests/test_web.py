import asyncio
import json
import logging

import pytest
from roxy_app.__main__ import settings
from roxy_app.demo import DemoLink
from roxy_app.hub import Hub
from roxy_app.recorder import Recorder
from roxy_app.store import Store
from roxy_app.web import create_app

RECIPE = {"name": "Haus", "bean": "Test", "grind": "12", "dose": 18, "weight": 30.5,
          "duration": 27, "temp": 92, "profile": "P1", "notes": ""}  # fmt: skip
SAMPLES = [[0.4, 1, 10, 2, 2, 90, 92, 0, 0]]
SUMMARY = {"started_at": 1000.0, "kind": "espresso", "complete": True, "duration": 27.0,
           "weight": 36.0, "weight_target": 36.0, "max_pressure": 9.0, "avg_temp": 92.0,
           "first_drip": 6.0}  # fmt: skip


@pytest.fixture
def hub(tmp_path):
    hub = Hub(Store(tmp_path / "roxy.db"))
    yield hub
    hub.store.close()


@pytest.fixture
async def client(hub, aiohttp_client):
    return await aiohttp_client(create_app(hub))


async def test_shot_from_machine_to_page(hub, client):
    """Demo-Bezug im Schnelldurchlauf: live im WebSocket, danach gespeichert."""
    recipe = await (await client.post("/api/recipes", json=RECIPE)).json()
    await client.put("/api/active-recipe", json={"id": recipe["id"]})
    clock = iter(x * 0.4 for x in range(10**6))
    hub.recorder = Recorder(clock=lambda: next(clock))
    ws = await client.ws_connect("/api/ws")
    assert (await ws.receive_json())["type"] == "snapshot"

    task = asyncio.create_task(DemoLink(hub.on_message, hub.on_status, speed=200).run())
    seen = []
    async with asyncio.timeout(10):
        while "end" not in seen:
            message = await ws.receive_json()
            seen.append(message["type"])
    task.cancel()
    await ws.close()
    assert seen.count("start") == 1
    assert seen.count("sample") > 50
    assert message["shot"]["recipe"]["name"] == "Haus"
    assert message["shot"]["dose"] == 18

    hub.close()
    (shot,) = await (await client.get("/api/shots")).json()
    assert shot["weight"] == 28.7
    assert "SHOT:" in await (await client.get(f"/api/shots/{shot['id']}/raw")).text()
    assert "TEMP:" in await (await client.get("/api/raw")).text()


async def test_rate_and_assign(hub, client):
    shot_id = hub.store.save_shot(SUMMARY, SAMPLES, ["x"], None)
    recipe = await (await client.post("/api/recipes", json=RECIPE)).json()
    url = f"/api/shots/{shot_id}"
    shot = await (
        await client.patch(url, json={"recipe_id": recipe["id"], "rating": 4, "dose": 18.2})
    ).json()
    assert (shot["rating"], shot["dose"], shot["grind"]) == (4, 18.2, "12")

    # Der Bezug behält sein Rezept, auch wenn es geändert und gelöscht wird.
    await client.patch(f"/api/recipes/{recipe['id']}", json={"grind": "9"})
    await client.delete(f"/api/recipes/{recipe['id']}")
    shot = await (await client.get(url)).json()
    assert shot["recipe_id"] is None
    assert shot["recipe"]["grind"] == "12"

    assert (await client.delete(url)).status == 200
    assert (await client.get(url)).status == 404


@pytest.mark.parametrize(
    "data", [{}, {"name": " "}, {"name": "a", "dose": "18"}, {"name": "a", "temp": 400}, [1]]
)
async def test_bad_recipe(client, data):
    response = await client.post("/api/recipes", json=data)
    assert response.status == 400
    assert (await response.json())["error"]


async def test_bad_shot_changes(hub, client):
    shot_id = hub.store.save_shot(SUMMARY, SAMPLES, ["x"], None)
    for data in (
        {"rating": 9},
        {"rating": []},
        {"recipe_id": 77},
        {"recipe_id": "1"},
        {"kind": "x"},
    ):
        assert (await client.patch(f"/api/shots/{shot_id}", json=data)).status == 400
    await client.patch(f"/api/shots/{shot_id}", json={"weight": 1, "id": 5})
    assert hub.store.shot(shot_id)["weight"] == 36


async def test_reopened_page_shows_last_shot_without_coffee(hub, client):
    shot_id = hub.store.save_shot(SUMMARY | {"kind": "spuelen"}, SAMPLES, ["x"], None)
    ws = await client.ws_connect("/api/ws")
    assert (await ws.receive_json())["shot"]["id"] == shot_id
    await ws.close()


async def test_release_is_remembered(hub, client):
    await client.put("/api/link", json={"released": True})
    assert hub.store.get("released") is True


async def test_log_is_visible(hub, client):
    logger = logging.getLogger("roxy_app.test")
    logger.addHandler(hub.log)
    logger.warning("Funkstille")
    logger.removeHandler(hub.log)
    assert "Funkstille" in await (await client.get("/api/log")).text()


async def test_foreign_sites_cannot_write(client):
    assert (await client.post("/api/recipes", data='{"name":"x"}')).status == 415


async def test_only_through_home_assistant(hub, aiohttp_client):
    client = await aiohttp_client(create_app(hub, ingress_only=True))
    for path in ("/", "/api/shots", "/api/ws", "/static/app.js"):
        assert (await client.get(path)).status == 403


async def test_page_works_below_a_path(client):
    html = await (await client.get("/")).text()
    assert 'src="/' not in html
    assert 'href="/' not in html


def test_addon_options(tmp_path):
    env = {"ROXY_DATA": str(tmp_path)}
    assert settings(env)["ingress_only"] is False
    (tmp_path / "options.json").write_text(json.dumps({"direktzugriff": False, "demo": True}))
    conf = settings(env)
    assert conf["ingress_only"] is True
    assert conf["demo"] is True
