import json
import sqlite3

import pytest
from aiohttp import web
from roxy_app.ai import ANY_FREE, Ai, AiError, check_model, describe, parse_answer
from roxy_app.hub import Hub
from roxy_app.store import Invalid, Store
from roxy_app.web import create_app

SUMMARY = {"started_at": 1000.0, "kind": "espresso", "complete": True, "duration": 20.0,
           "weight": 36.0, "weight_target": 36.0, "max_pressure": 9.0, "avg_temp": 92.0,
           "first_drip": 6.0}  # fmt: skip
SAMPLES = [[t * 0.4, 8.5, 10, 2, 2, 91, 92, t * 0.7, 0] for t in range(52)]
ANSWER = {"tipp": "Mahle etwas feiner.", "warum": "36 g nach 20 s sind schnell."}


def completion(content, **extra):
    return {"model": "a/b:free", "choices": [{"message": {"content": content}}], **extra}


@pytest.fixture
async def openrouter(aiohttp_server):
    """Falsches OpenRouter: gibt `replies` der Reihe nach zurück und merkt sich die Anfragen."""
    app = web.Application()
    replies, requests = [], []

    async def chat(request):
        requests.append((request.headers["Authorization"], await request.json()))
        status, data = replies.pop(0)
        return web.json_response(data, status=status)

    async def models(_request):
        def model(name, modalities=("text",), parameters=("response_format",)):
            return {"id": name, "name": name, "architecture": {"output_modalities": modalities},
                    "supported_parameters": parameters}  # fmt: skip

        return web.json_response(
            {"data": [model("x/eins:free"), model("x/bezahlt"), model("x/ton:free", ("audio",))]}
        )

    app.add_routes([web.post("/chat/completions", chat), web.get("/models", models)])
    server = await aiohttp_server(app)
    return str(server.make_url("")).rstrip("/"), replies, requests


@pytest.fixture
async def setup(tmp_path, openrouter, aiohttp_client):
    hub = Hub(Store(tmp_path / "roxy.db"), ai=Ai("geheim", openrouter[0]))
    yield hub, await aiohttp_client(create_app(hub))
    hub.store.close()


def add(hub, **values):
    return hub.store.save_shot(SUMMARY | values, SAMPLES, [], None)


async def test_tip_is_fetched_and_saved(setup, openrouter):
    hub, client = setup
    _, replies, requests = openrouter
    replies.append((200, completion(json.dumps(ANSWER))))
    recipe = hub.store.save_recipe({"name": "Haus", "bean": "Testbohne", "dose": 18, "grind": "12"})
    old, shot = add(hub, started_at=900.0, duration=17.5), add(hub)
    for i in (old, shot):
        hub.store.update_shot(i, {"recipe_id": recipe["id"]})
    await client.patch(f"/api/shots/{shot}", json={"taste": "sauer", "rating": 2})

    response = await client.post(f"/api/shots/{shot}/tip", json={})
    assert response.status == 200
    tip = hub.store.shot(shot)["tip"]
    assert (tip["text"], tip["why"], tip["model"]) == (*ANSWER.values(), "a/b:free")
    auth, body = requests[0]
    assert auth == "Bearer geheim"
    assert body["models"][-1] == ANY_FREE and all(check_model(m) for m in body["models"])
    sent = body["messages"][1]["content"]
    for part in ("Geschmack: sauer", "1 : 2.0", "Testbohne", "17.5 s", "Mahlgrad: 12"):
        assert part in sent
    assert "geheim" not in json.dumps(body) + "".join(hub.log.lines)


async def test_missing_model_falls_back(setup, openrouter):
    hub, client = setup
    _, replies, requests = openrouter
    replies += [(404, {"error": {"message": "weg"}}), (200, completion("Mahle feiner."))]
    response = await client.post(f"/api/shots/{add(hub)}/tip", json={})
    assert (await response.json())["tip"]["text"] == "Mahle feiner."
    assert requests[1][1]["models"] == [ANY_FREE]


@pytest.mark.parametrize(
    ("reply", "text"),
    [
        ((401, {"error": {"message": "User not found.", "code": 401}}), "API-Schlüssel"),
        ((429, {"error": {"message": "zu viel"}}), "Kontingent"),
        ((200, {"error": {"message": "kaputt", "code": 502}}), "502"),
        ((200, completion("", choices=[{"message": {"content": None}}])), "keine Antwort"),
        ((200, []), "unverständlich"),
    ],
)
async def test_errors_are_explained(setup, openrouter, reply, text):
    hub, client = setup
    openrouter[1].append(reply)
    shot = add(hub)
    response = await client.post(f"/api/shots/{shot}/tip", json={})
    assert response.status == 502
    assert text in (await response.json())["error"]
    assert hub.store.shot(shot)["tip"] is None


async def test_no_request_without_key_or_coffee(setup, openrouter):
    hub, client = setup
    response = await client.post(f"/api/shots/{add(hub, kind='spuelen')}/tip", json={})
    assert response.status == 400
    assert (await client.post("/api/shots/99/tip", json={})).status == 404
    with pytest.raises(AiError):
        await Ai("", openrouter[0]).tip(hub.store.shot(add(hub)), [], ANY_FREE)
    assert openrouter[2] == []


async def test_only_free_models(setup):
    _, client = setup
    data = await (await client.get("/api/ai")).json()
    assert data["ready"] and "geheim" not in json.dumps(data)
    assert [m["id"] for m in data["models"]] == [ANY_FREE, "x/eins:free", data["model"]]
    assert (await client.put("/api/ai", json={"model": "x/bezahlt"})).status == 400
    assert (await client.put("/api/ai", json={"model": "x/eins:free"})).status == 200
    assert (await (await client.get("/api/ai")).json())["model"] == "x/eins:free"
    for bad in (None, 5, "", "x/eins:free\n", "x/eins:freely"):
        with pytest.raises(Invalid):
            check_model(bad)


def test_answers():
    assert (
        parse_answer(f"<think>{{}}</think>```json\n{json.dumps(ANSWER)}\n```")["text"]
        == ANSWER["tipp"]
    )
    assert parse_answer("Nur Text")["text"] == "Nur Text"
    assert parse_answer('{"tipp": 5}')["text"] == '{"tipp": 5}'


def test_describe_with_gaps(tmp_path):
    store = Store(tmp_path / "a.db")
    shot = store.shot(
        store.save_shot(SUMMARY | {"first_drip": None, "avg_temp": None}, [], [], None)
    )
    assert "Dosis: unbekannt" in describe(shot, [])
    store.close()


def test_old_database_gets_new_columns(tmp_path):
    path = tmp_path / "alt.db"
    store = Store(path)
    shot = store.save_shot(SUMMARY, SAMPLES, [], None)
    store.close()
    db = sqlite3.connect(path)
    db.execute("ALTER TABLE shots DROP COLUMN taste")
    db.execute("ALTER TABLE shots DROP COLUMN tip")
    db.close()
    store = Store(path)
    assert store.update_shot(shot, {"taste": "bitter"})["taste"] == "bitter"
    store.close()
