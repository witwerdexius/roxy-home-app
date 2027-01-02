import asyncio
import datetime
import sqlite3
import ssl

import pytest
from aiohttp import web
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from roxy_app.ai import flaw, new_grind
from roxy_app.grinder import CertificateChanged, Grinder, GrinderError, LoginError, match
from roxy_app.hub import Hub
from roxy_app.protocol import Shot
from roxy_app.recorder import Recorder
from roxy_app.store import Store
from roxy_app.web import create_app

START = datetime.datetime(2027, 1, 2, 6, 9, tzinfo=datetime.UTC).timestamp()
SUMMARY = {"started_at": START, "kind": "espresso", "complete": True, "duration": 27.0,
           "weight": 41.0, "weight_target": 41.4, "max_pressure": 9.0, "avg_temp": 92.0,
           "first_drip": 6.0}  # fmt: skip
GRINDS = [
    (1, "2027-01-02T05:00:00Z", 850, 18000, 1),  # zu lange her
    (2, "2027-01-02T06:05:00Z", 630, 18040, 1),
    (3, "2027-01-02T06:06:00Z", 630, 900, 1),  # nur ein Spülstoß
    (4, "2027-01-02T06:07:00Z", 630, 0, 0),  # abgebrochen
    (5, "2027-01-02T07:00:00Z", 600, 18000, 1),  # erst danach
]


def database(tmp_path):
    path = tmp_path / "muehle.db"
    db = sqlite3.connect(path)
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("CREATE TABLE grind_log (grind_id INTEGER PRIMARY KEY, grind_date_time TEXT, "
               "grind_ddd INTEGER, grind_weight INTEGER, grind_successfull INTEGER)")  # fmt: skip
    db.executemany("INSERT INTO grind_log VALUES (?, ?, ?, ?, ?)", GRINDS)
    db.commit()
    db.close()
    raw = path.read_bytes()
    assert raw[18] == 2  # wie bei der echten Mühle
    return raw


def certificate(tmp_path):
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "muehle")])
    now = datetime.datetime.now(datetime.UTC)
    day = datetime.timedelta(days=1)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
            .public_key(key.public_key()).serial_number(1)
            .not_valid_before(now - day).not_valid_after(now + day)
            .sign(key, hashes.SHA256()))  # fmt: skip
    file = tmp_path / "cert.pem"
    file.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
        + cert.public_bytes(serialization.Encoding.PEM)
    )
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(file)
    return context


@pytest.fixture
async def machine(tmp_path, aiohttp_server):
    """Falsche Mühle mit Anmeldung. Merkt sich jede Anfrage."""
    raw, seen = database(tmp_path), []

    @web.middleware
    async def remember(request, handler):
        seen.append(f"{request.method} {request.path}")
        return await handler(request)

    async def login_page(_request):
        response = web.Response(text="login")
        response.set_cookie("PHPSESSID", "fremd")
        return response

    async def login(request):
        response = web.Response(status=302, headers={"Location": "/index.php"})
        if (await request.post())["password"] == "richtig":
            response.set_cookie("PHPSESSID", "drin")
        return response

    def inside(request):
        return request.cookies.get("PHPSESSID") == "drin"

    async def check(request):
        return web.Response(text="session_valid" if inside(request) else "session_invalid")

    async def download(request):
        return web.Response(body=raw) if inside(request) else web.Response(status=400)

    app = web.Application(middlewares=[remember])
    app.add_routes(
        [
            web.get("/login.php", login_page),
            web.post("/login.php", login),
            web.post("/rest_api/check_session", check),
            web.get("/rest_api/download_database", download),
        ]
    )
    server = await aiohttp_server(app, ssl=certificate(tmp_path))
    return f"127.0.0.1:{server.port}", seen


@pytest.fixture
def pins():
    return {}


def grinder(host, pins, password="richtig"):
    return Grinder(host, password, load_pin=lambda: pins.get("x"),
                   save_pin=lambda value: pins.update(x=value))  # fmt: skip


async def test_reads_and_only_reads(machine, pins):
    host, seen = machine
    g = grinder(f"https://{host}/", pins)
    found = await g.grinds()
    assert [x["id"] for x in found] == [5, 3, 2, 1]
    assert (found[2]["um"], found[2]["g"]) == (63.0, 18.04)
    assert g.state()["last"]["id"] == 5
    # Feste Regel: außer der Anmeldung wird nur gelesen.
    assert set(seen) == {"GET /login.php", "POST /login.php", "POST /rest_api/check_session",
                         "GET /rest_api/download_database"}  # fmt: skip


async def test_wrong_password(machine, pins):
    with pytest.raises(LoginError, match="Passwort"):
        await grinder(machine[0], pins, "falsch").grinds()


async def test_password_never_goes_to_another_certificate(machine, pins):
    host, seen = machine
    pins["x"] = "00" * 32
    g = grinder(host, pins)
    with pytest.raises(CertificateChanged):
        await g.grinds()
    assert seen == []
    assert g.state()["untrusted"]
    g.forget_certificate()
    assert await g.grinds()
    assert not g.state()["untrusted"]


async def test_unreachable(pins, unused_tcp_port):
    g = grinder(f"127.0.0.1:{unused_tcp_port}", pins)
    with pytest.raises(GrinderError, match="nicht erreichbar"):
        await g.grinds()


def test_match():
    grinds = [{"id": 2, "at": 1000, "g": 18}, {"id": 1, "at": 900, "g": 18}]
    assert match(grinds, 1100, set())["id"] == 2
    assert match(grinds, 1100, {2})["id"] == 1
    assert match(grinds, 950, set())["id"] == 1
    assert match(grinds, 5000, set()) is None


@pytest.fixture
def hub(tmp_path, machine, pins):
    hub = Hub(Store(tmp_path / "roxy.db"), grinder=grinder(machine[0], pins))
    yield hub
    hub.store.close()


async def test_shot_gets_its_grind_by_itself(hub):
    recipe = hub.store.save_recipe({"name": "Haus", "grind": "grob", "dose": 17})
    hub.set_active_recipe(recipe["id"])
    now = [0.0]
    hub.recorder = Recorder(clock=lambda: now[0], wall=lambda: START + now[0])
    queue = asyncio.Queue()
    hub.clients.add(queue)

    def feed(t, pump):
        now[0] = t
        shot = Shot(t=t, pressure=9, pressure_target=9, flow=2, flow_target=2, temp=92,
                    temp_target=92, weight=t, weight_target=40, pump=pump, step=0)  # fmt: skip
        hub._handle(hub.recorder.feed(shot, "x"))

    for step in range(60):
        feed(step * 0.5, True)
    feed(30, False)
    now[0] = 100
    hub._handle(hub.recorder.tick())
    async with asyncio.timeout(5):
        while (message := await queue.get())["type"] != "grind":
            pass
    shot = message["shot"]
    assert (shot["grind"], shot["dose"], shot["grinder"]["id"]) == ("63 µm", 18.0, 2)
    # Ein anderes Rezept überschreibt Gemessenes nicht.
    other = hub.store.save_recipe({"name": "Anders", "grind": "fein", "dose": 20})
    shot = hub.store.update_shot(shot["id"], {"recipe_id": other["id"]})
    assert (shot["grind"], shot["dose"], shot["recipe"]["name"]) == ("63 µm", 18.0, "Anders")


async def test_typed_values_stay_unless_asked(hub, aiohttp_client):
    client = await aiohttp_client(create_app(hub))
    shot_id = hub.store.save_shot(SUMMARY, [], [], None)
    hub.store.update_shot(shot_id, {"grind": "selbst", "dose": 17.5})
    shot = await hub.grind(shot_id, force=False)
    assert (shot["grind"], shot["dose"], shot["grinder"]["um"]) == ("selbst", 17.5, 63.0)
    shot = await (await client.post(f"/api/shots/{shot_id}/grind", json={})).json()
    assert (shot["grind"], shot["dose"]) == ("63 µm", 18.0)
    # Dieselbe Mahlung gehört nicht zu zwei Bezügen.
    again = hub.store.save_shot(SUMMARY | {"started_at": START + 60}, [], [], None)
    response = await client.post(f"/api/shots/{again}/grind", json={})
    assert response.status == 502
    assert "keine passende Mahlung" in (await response.json())["error"]


async def test_check_in_settings(hub, aiohttp_client):
    client = await aiohttp_client(create_app(hub))
    assert (await (await client.get("/api/grinder")).json())["last"] is None
    state = await (await client.post("/api/grinder/check", json={})).json()
    assert state["last"]["um"] == 60.0


def test_ai_grind_is_checked():
    shot = {"grind": "63 µm", "advice": {"steps": [{"id": "fein"}, {"id": "mehr"}]}}

    def answer(um, direction="feiner", lever="mahlgrad"):
        return f'{{"tipp":"x","hebel":"{lever}","richtung":"{direction}","mahlgrad_um":{um}}}'

    assert new_grind(answer(60), shot) == ({"from": 63, "to": 60}, None)
    assert flaw(answer(60), shot) is None
    assert "zu viel" in flaw(answer(40), shot)
    assert "Richtung" in flaw(answer(66), shot)
    assert "schon" in flaw(answer(63), shot)
    assert "Entscheidungsbaum" in flaw(answer(66, "gröber"), shot)
    assert new_grind(answer("null"), shot) == (None, None)
    assert new_grind(answer(60, lever="dosis"), shot) == (None, None)
    assert new_grind(answer(60), {"grind": "12", "taste": None}) == (None, None)
