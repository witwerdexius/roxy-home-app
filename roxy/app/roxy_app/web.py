"""HTTP-Schnittstelle und Oberfläche. Alle Pfade sind relativ, damit Ingress funktioniert."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from pathlib import Path

from aiohttp import WSMsgType, web

from .ai import ANY_FREE, AiError, check_model
from .grinder import GrinderError
from .hub import Hub
from .store import Invalid
from .tree import STARTS

STATIC = Path(__file__).with_name("static")
HUB = web.AppKey("hub", Hub)
INGRESS_IP = "172.30.32.2"
QUEUE_SIZE = 200

CSP = (
    "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
    "connect-src 'self' ws: wss:; base-uri 'none'; form-action 'none'"
)


def _access(ingress_only: bool):
    @web.middleware
    async def middleware(request: web.Request, handler):
        if ingress_only and request.remote != INGRESS_IP:
            raise web.HTTPForbidden(
                text="Direkter Zugriff ist aus. Öffne die App in Home Assistant oder schalte "
                "in ihrer Konfiguration „direktzugriff“ ein."
            )
        # JSON verlangt im Browser eine Freigabe für fremde Seiten, die es hier nicht gibt.
        if request.method in ("POST", "PUT", "PATCH") and request.content_type != (
            "application/json"
        ):
            raise web.HTTPUnsupportedMediaType(text="JSON erwartet")
        try:
            response = await handler(request)
        except Invalid as err:
            return web.json_response({"error": str(err)}, status=400)
        except (AiError, GrinderError) as err:
            return web.json_response({"error": str(err)}, status=502)
        if not response.prepared:
            response.headers["Content-Security-Policy"] = CSP
            response.headers["X-Content-Type-Options"] = "nosniff"
            response.headers["Cache-Control"] = "no-cache"
        return response

    return middleware


async def _body(request: web.Request) -> dict:
    try:
        data = await request.json()
    except ValueError:
        raise Invalid("Ungültiges JSON") from None
    if not isinstance(data, dict):
        raise Invalid("Objekt erwartet")
    return data


def _id(request: web.Request) -> int:
    return int(request.match_info["id"])


def _found(item):
    if item is None or item is False:
        raise web.HTTPNotFound(text="Nicht gefunden")
    return web.json_response({"ok": True} if item is True else item)


async def index(_request: web.Request) -> web.FileResponse:
    return web.FileResponse(STATIC / "index.html")


async def websocket(request: web.Request) -> web.WebSocketResponse:
    hub = request.app[HUB]
    ws = web.WebSocketResponse(heartbeat=20)
    await ws.prepare(request)
    queue: asyncio.Queue = asyncio.Queue(QUEUE_SIZE)
    queue.put_nowait(hub.snapshot())
    hub.clients.add(queue)

    async def send() -> None:
        while (message := await queue.get()) is not None:
            await ws.send_json(message)
        await ws.close()

    sender = asyncio.create_task(send())
    try:
        async for message in ws:  # die Seite sendet nichts, wir warten nur auf das Ende
            if message.type == WSMsgType.ERROR:
                break
    finally:
        hub.clients.discard(queue)
        sender.cancel()
        await asyncio.gather(sender, return_exceptions=True)
    return ws


async def list_shots(request: web.Request) -> web.Response:
    try:
        before = float(request.query["before"]) if "before" in request.query else None
        limit = min(max(int(request.query.get("limit", 50)), 1), 200)
    except ValueError:
        raise Invalid("Ungültige Zahl") from None
    flushes = request.query.get("flushes") == "1"
    return web.json_response(request.app[HUB].store.shots(limit, before, flushes))


async def get_shot(request: web.Request) -> web.Response:
    return _found(request.app[HUB].store.shot(_id(request)))


async def patch_shot(request: web.Request) -> web.Response:
    return _found(request.app[HUB].store.update_shot(_id(request), await _body(request)))


async def delete_shot(request: web.Request) -> web.Response:
    return _found(request.app[HUB].store.delete_shot(_id(request)))


async def shot_tip(request: web.Request) -> web.Response:
    return _found(await request.app[HUB].tip(_id(request)))


async def shot_grind(request: web.Request) -> web.Response:
    return _found(await request.app[HUB].grind(_id(request)))


async def send_grind(request: web.Request) -> web.Response:
    return _found(await request.app[HUB].send_grind(_id(request)))


async def cancel_send(request: web.Request) -> web.Response:
    hub = request.app[HUB]
    if hub.xenia:
        hub.xenia.cancel()
    return web.json_response(hub.state())


def _grinder(hub: Hub) -> web.Response:
    polling = hub.xenia.connected if hub.xenia else None
    return web.json_response(hub.grinder.state() | {"polling": polling})


async def get_grinder(request: web.Request) -> web.Response:
    return _grinder(request.app[HUB])


async def check_grinder(request: web.Request) -> web.Response:
    """Mühle jetzt lesen. Mit `trust` gilt ab jetzt ihr neues Zertifikat."""
    hub = request.app[HUB]
    if (await _body(request)).get("trust") is True:
        hub.grinder.forget_certificate()
    await hub.grinder.grinds()
    return _grinder(hub)


async def get_ai(request: web.Request) -> web.Response:
    hub = request.app[HUB]
    model = hub.ai_model()
    models = [{"id": ANY_FREE, "name": "Automatisch (irgendein kostenloses)"}]
    models += await hub.ai.models()
    if model not in (m["id"] for m in models):
        models.append({"id": model, "name": model})
    return web.json_response({"ready": hub.ai.ready, "model": model, "models": models})


async def put_ai(request: web.Request) -> web.Response:
    hub = request.app[HUB]
    hub.store.set("ai_model", check_model((await _body(request)).get("model")))
    return web.json_response({"model": hub.ai_model()})


async def shot_raw(request: web.Request) -> web.Response:
    raw = request.app[HUB].store.raw(_id(request))
    if raw is None:
        raise web.HTTPNotFound(text="Nicht gefunden")
    return web.Response(text=raw)


async def list_recipes(request: web.Request) -> web.Response:
    return web.json_response(request.app[HUB].store.recipes())


async def create_recipe(request: web.Request) -> web.Response:
    return _found(request.app[HUB].store.save_recipe(await _body(request)))


async def patch_recipe(request: web.Request) -> web.Response:
    hub = request.app[HUB]
    recipe = hub.store.save_recipe(await _body(request), _id(request))
    hub.broadcast(hub.state())
    return _found(recipe)


async def profile_tip(request: web.Request) -> web.Response:
    return _found(await request.app[HUB].profile_tip(_id(request)))


async def get_starts(_request: web.Request) -> web.Response:
    """Startwerte je Röstung."""
    return web.json_response(STARTS)


async def delete_recipe(request: web.Request) -> web.Response:
    hub = request.app[HUB]
    deleted = hub.store.delete_recipe(_id(request))
    hub.broadcast(hub.state())
    return _found(deleted)


async def put_active_recipe(request: web.Request) -> web.Response:
    hub = request.app[HUB]
    recipe_id = (await _body(request)).get("id")
    if recipe_id is not None and (
        not isinstance(recipe_id, int) or hub.store.recipe(recipe_id) is None
    ):
        raise Invalid("Das Rezept gibt es nicht mehr")
    hub.set_active_recipe(recipe_id)
    return web.json_response(hub.state())


async def put_link(request: web.Request) -> web.Response:
    hub = request.app[HUB]
    released = (await _body(request)).get("released")
    if not isinstance(released, bool):
        raise Invalid("released: true oder false erwartet")
    hub.set_released(released)
    return web.json_response(hub.state())


async def raw(request: web.Request) -> web.Response:
    """Die letzten Nachrichten der Maschine, um das Protokoll zu prüfen."""
    lines = (
        f"{datetime.fromtimestamp(at, UTC):%H:%M:%S.%f} UTC  {text}"
        for at, text in request.app[HUB].raw
    )
    return web.Response(text="\n".join(lines))


async def log(request: web.Request) -> web.Response:
    return web.Response(text="\n".join(request.app[HUB].log.lines))


def create_app(hub: Hub, *, ingress_only: bool = False) -> web.Application:
    app = web.Application(middlewares=[_access(ingress_only)], client_max_size=64 * 1024)
    app[HUB] = hub
    app.add_routes(
        [
            web.get("/", index),
            web.get("/api/ws", websocket),
            web.get("/api/raw", raw),
            web.get("/api/log", log),
            web.put("/api/link", put_link),
            web.put("/api/active-recipe", put_active_recipe),
            web.get("/api/shots", list_shots),
            web.get(r"/api/shots/{id:\d{1,15}}", get_shot),
            web.patch(r"/api/shots/{id:\d{1,15}}", patch_shot),
            web.delete(r"/api/shots/{id:\d{1,15}}", delete_shot),
            web.get(r"/api/shots/{id:\d{1,15}}/raw", shot_raw),
            web.post(r"/api/shots/{id:\d{1,15}}/tip", shot_tip),
            web.post(r"/api/shots/{id:\d{1,15}}/grind", shot_grind),
            web.post(r"/api/shots/{id:\d{1,15}}/send", send_grind),
            web.post("/api/grinder/cancel", cancel_send),
            web.get("/api/grinder", get_grinder),
            web.post("/api/grinder/check", check_grinder),
            web.get("/api/ai", get_ai),
            web.put("/api/ai", put_ai),
            web.get("/api/starts", get_starts),
            web.get("/api/recipes", list_recipes),
            web.post("/api/recipes", create_recipe),
            web.patch(r"/api/recipes/{id:\d{1,15}}", patch_recipe),
            web.post(r"/api/recipes/{id:\d{1,15}}/profile-tip", profile_tip),
            web.delete(r"/api/recipes/{id:\d{1,15}}", delete_recipe),
            web.static("/static", STATIC),
        ]
    )
    return app
