import json
import sqlite3

import pytest
from aiohttp import web
from roxy_app.ai import ANY_FREE, Ai, AiError, check_model, contradicts, describe, parse_answer
from roxy_app.hub import Hub
from roxy_app.store import Invalid, Store
from roxy_app.web import create_app

SUMMARY = {"started_at": 1000.0, "kind": "espresso", "complete": True, "duration": 20.0,
           "weight": 36.0, "weight_target": 36.0, "max_pressure": 9.0, "avg_temp": 92.0,
           "first_drip": 6.0}  # fmt: skip
SAMPLES = [[t * 0.4, 8.5, 10, 2, 2, 91, 92, t * 0.7, 0] for t in range(52)]
ANSWER = {"tipp": "Mahle etwas feiner.", "warum": "36 g nach 20 s sind schnell.",
          "hebel": "mahlgrad", "richtung": "feiner"}  # fmt: skip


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
    assert (tip["text"], tip["why"], tip["model"]) == (ANSWER["tipp"], ANSWER["warum"], "a/b:free")
    auth, body = requests[0]
    assert auth == "Bearer geheim"
    assert body["models"][-1] == ANY_FREE and all(check_model(m) for m in body["models"])
    sent = body["messages"][1]["content"]
    for part in (
        "Geschmack: sauer",
        "1 : 2.0",
        "Testbohne",
        "17.5 s",
        "Mahlgrad: 12",
        "1. Etwas feiner mahlen",
    ):
        assert part in sent
    assert "geheim" not in json.dumps(body) + "".join(hub.log.lines)


WRONG_WAY = {"tipp": "Nimm 36 g.", "warum": "", "hebel": "Zielgewicht", "richtung": "weniger"}


async def test_tip_against_the_taste_is_asked_again(setup, openrouter):
    hub, client = setup
    _, replies, requests = openrouter
    shot = add(hub)
    await client.patch(f"/api/shots/{shot}", json={"taste": "sauer"})
    replies += [(200, completion(json.dumps(a))) for a in (WRONG_WAY, ANSWER)]
    response = await client.post(f"/api/shots/{shot}/tip", json={})
    assert (await response.json())["tip"]["text"] == ANSWER["tipp"]
    assert "Nimm 36 g." in requests[1][1]["messages"][1]["content"]

    replies += [(200, completion(json.dumps(WRONG_WAY)))] * 2
    response = await client.post(f"/api/shots/{shot}/tip", json={})
    assert response.status == 502
    assert hub.store.shot(shot)["tip"]["text"] == ANSWER["tipp"]  # der gute bleibt


def test_tip_must_be_in_the_tree(setup):
    hub, _ = setup
    shot = add(hub)
    for taste, lever, direction, wrong in (
        ("sauer", "Mahlgrad", "feiner", False),
        ("sauer", "zielgewicht", "weniger", True),
        ("sauer", "dosis", "weniger", True),
        ("bitter", "verteilen", "", False),
        ("bitter", "mahlgrad", "feiner", True),
        ("ausgewogen", "nichts", "gleich", False),
        ("ausgewogen", "temperatur", "mehr", True),
        (None, "dosis", "mehr", False),
    ):
        advice = hub.store.update_shot(shot, {"taste": taste})["advice"]
        text = json.dumps({"tipp": "x", "hebel": lever, "richtung": direction})
        assert contradicts(text, advice) is wrong, (taste, lever, direction)
    advice = hub.store.update_shot(shot, {"taste": "sauer"})["advice"]
    assert contradicts("Nur Text", advice) and not contradicts("Nur Text", None)


async def test_profile_keeps_to_the_tree(setup, openrouter):
    hub, client = setup
    recipe = hub.store.save_recipe({"name": "Riva", "stages": STAGES, "duration": 20})
    for start in (900.0, 1000.0):
        shot = add(hub, started_at=start)
        hub.store.update_shot(shot, {"recipe_id": recipe["id"], "taste": "bitter"})
    openrouter[1].extend((200, completion(profile_answer(temp=t))) for t in (93, 91))
    url = f"/api/recipes/{recipe['id']}/profile-tip"
    response = await client.post(url, json={})
    assert response.status == 502 and "Temperatur" in (await response.json())["error"]
    assert (await client.post(url, json={})).status == 200
    assert "Entscheidungsbaum der App" in openrouter[2][0][1]["messages"][1]["content"]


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
    db.execute("ALTER TABLE shots DROP COLUMN uneven")
    db.execute("ALTER TABLE recipes DROP COLUMN roast")
    db.execute("ALTER TABLE recipes DROP COLUMN stages")
    db.execute("ALTER TABLE recipes DROP COLUMN profile_tip")
    db.close()
    store = Store(path)
    assert store.update_shot(shot, {"taste": "bitter"})["taste"] == "bitter"
    assert store.save_recipe({"name": "x", "stages": STAGES})["stages"] == STAGES
    store.close()


STAGES = [
    {"mode": "flow", "temp": 92, "start": 4.5, "end": 4.5, "time": 25, "advance": 4},
    {"mode": "druck", "temp": 92, "start": 4, "end": 4, "time": 4, "advance": None},
    {"mode": "flow", "temp": 92, "start": 2.3, "end": 2.3, "time": None, "advance": None},
]


def profile_answer(**last):
    """STAGES in der Form, in der das Modell antwortet, mit geänderter letzter Stufe."""
    names = {"mode": "art", "temp": "temp", "start": "von", "end": "bis", "time": "zeit",
             "advance": "weiter"}  # fmt: skip
    stages = [*STAGES[:-1], STAGES[-1] | last]
    stages = [{names[key]: value for key, value in s.items()} for s in stages]
    return json.dumps({"stufen": stages, "tipp": "Weniger Flow.", "warum": "Zu schnell."})


async def test_profile_proposal(setup, openrouter):
    hub, client = setup
    _, replies, requests = openrouter
    data = {"name": "Riva", "dose": 18, "stages": STAGES}
    recipe = await (await client.post("/api/recipes", json=data)).json()
    assert recipe["stages"] == STAGES
    url = f"/api/recipes/{recipe['id']}"
    for start in (900.0, 1000.0):
        response = await client.post(f"{url}/profile-tip", json={})
        assert response.status == 400 and "mindestens 2" in (await response.json())["error"]
        hub.store.update_shot(add(hub, started_at=start), {"recipe_id": recipe["id"]})

    replies += [(200, completion(text)) for text in (profile_answer(end=1.8), "kein JSON")]
    tip = (await (await client.post(f"{url}/profile-tip", json={})).json())["profile_tip"]
    assert tip["stages"] == [*STAGES[:-1], STAGES[-1] | {"end": 1.8}]
    sent = requests[0][1]["messages"][1]["content"]
    for part in ("Flow 4.5 ml/s, 92 °C, 25 s, Weiterschaltdruck 4 bar", "bis zum Zielgewicht",
                 "Bezug 2:", "Gefahrene Stufen"):  # fmt: skip
        assert part in sent
    assert "anderes Profil" not in sent
    assert (await client.post(f"{url}/profile-tip", json={})).status == 502

    # Speichern ohne Änderung behält den Vorschlag, Übernehmen räumt ihn weg.
    same = await (await client.patch(url, json={"name": "Riva", "stages": STAGES})).json()
    assert same["profile_tip"] == tip
    taken = await (await client.patch(url, json={"stages": tip["stages"]})).json()
    assert (taken["stages"], taken["profile_tip"]) == (tip["stages"], None)
    replies.append((200, completion(profile_answer())))
    await client.post(f"{url}/profile-tip", json={})
    assert "Damals anderes Profil" in requests[-1][1]["messages"][1]["content"]


@pytest.mark.parametrize(
    "change", [{"mode": "x"}, {"temp": None}, {"start": 99}, {"time": None}, {"advance": "4"}]
)
async def test_bad_stages_are_refused(setup, change):
    _, client = setup
    stages = [STAGES[0] | change, STAGES[2]]
    response = await client.post("/api/recipes", json={"name": "x", "stages": stages})
    assert response.status == 400 and "Stufe 1" in (await response.json())["error"]
    assert (await client.post("/api/recipes", json={"name": "x", "stages": 5})).status == 400


async def test_profile_needs_stages(setup):
    hub, client = setup
    recipe = hub.store.save_recipe({"name": "x"})
    assert recipe["stages"] == []
    response = await client.post(f"/api/recipes/{recipe['id']}/profile-tip", json={})
    assert "Stufen" in (await response.json())["error"]
    assert (await client.post("/api/recipes/99/profile-tip", json={})).status == 404
