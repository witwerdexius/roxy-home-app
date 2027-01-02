"""Start: python -m roxy_app

Einstellungen kommen aus Umgebungsvariablen. Läuft die App als Home-Assistant-Add-on, liegen
sie in /data/options.json und haben Vorrang. Sonst weiß der Code nichts von Home Assistant.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import signal
from pathlib import Path

from aiohttp import web

from .ai import Ai
from .grinder import Grinder
from .hub import Hub
from .store import Store
from .web import create_app
from .xenia import Xenia, create_xenia_app

XENIA_PORT = 8080  # im Container, nach außen muss es Port 80 sein

_LOG = logging.getLogger("roxy_app")


def settings(env=os.environ) -> dict:
    data = Path(env.get("ROXY_DATA", "data"))
    values = {
        "data": data,
        "port": int(env.get("ROXY_PORT", "8099")),
        "address": env.get("ROXY_ADDRESS", ""),
        "demo": env.get("ROXY_DEMO") == "1",
        "ingress_only": False,
        "ai_key": env.get("ROXY_OPENROUTER_KEY", "").strip(),
        "grinder": env.get("ROXY_GRINDER", "").strip(),
        "grinder_password": env.get("ROXY_GRINDER_PASSWORD", ""),
        "xenia_port": int(env.get("ROXY_XENIA_PORT", "0")),
    }
    options_file = data / "options.json"  # legt der Supervisor für jedes Add-on an
    if options_file.exists():
        options = json.loads(options_file.read_text("utf-8"))
        values["address"] = options.get("adresse") or ""
        values["demo"] = bool(options.get("demo"))
        values["ai_key"] = (options.get("openrouter_schluessel") or "").strip()
        values["grinder"] = (options.get("muehle_adresse") or "").strip()
        values["grinder_password"] = options.get("muehle_passwort") or ""
        values["xenia_port"] = XENIA_PORT if options.get("muehle_senden") else 0
        values["ingress_only"] = not options.get("direktzugriff")
    return values


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    logging.getLogger("aiohttp.access").setLevel(logging.WARNING)
    conf = settings()
    conf["data"].mkdir(parents=True, exist_ok=True)
    demo = conf["demo"]
    # Demo-Bezüge bleiben getrennt von den echten.
    store = Store(conf["data"] / ("demo.db" if demo else "roxy.db"))
    pin = f"grinder_certificate {conf['grinder']}"  # eine neue Adresse fängt von vorn an
    grinder = Grinder(
        "" if demo else conf["grinder"],  # zu Demo-Bezügen gehört keine echte Mahlung
        conf["grinder_password"],
        load_pin=lambda: store.get(pin),
        save_pin=lambda value: store.set(pin, value),
    )
    xenia = Xenia() if conf["xenia_port"] and grinder.ready else None
    hub = Hub(store, demo=demo, ai=Ai(conf["ai_key"]), grinder=grinder, xenia=xenia)
    logging.getLogger().addHandler(hub.log)
    released = store.get("released", False)
    if demo:
        from .demo import DemoLink

        hub.link = DemoLink(hub.on_message, hub.on_status, released=released)
    else:
        from .link import BluetoothLink

        def on_open(address: str | None) -> None:
            store.set("open_connection", address)

        hub.link = BluetoothLink(
            hub.on_message,
            hub.on_status,
            address=conf["address"] or None,
            released=released,
            unclean=store.get("open_connection"),
            on_open=on_open,
        )

    runner = web.AppRunner(create_app(hub, ingress_only=conf["ingress_only"]), shutdown_timeout=3)
    await runner.setup()
    await web.TCPSite(runner, port=conf["port"]).start()
    _LOG.info("Roxy Home App läuft auf Port %s%s", conf["port"], " (Demo)" if demo else "")

    xenia_runner = None
    if xenia:
        xenia_runner = web.AppRunner(create_xenia_app(xenia, grinder.host))
        await xenia_runner.setup()
        await web.TCPSite(xenia_runner, port=conf["xenia_port"]).start()

    stop = asyncio.Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        asyncio.get_running_loop().add_signal_handler(sig, stop.set)
    tasks = [asyncio.create_task(hub.link.run()), asyncio.create_task(hub.run())]
    stopped = asyncio.create_task(stop.wait())
    done, _ = await asyncio.wait({*tasks, stopped}, return_when=asyncio.FIRST_COMPLETED)

    for task in (*tasks, stopped):
        task.cancel()
    await asyncio.gather(*tasks, stopped, return_exceptions=True)  # trennt auch Bluetooth
    hub.close()
    if xenia_runner:
        await xenia_runner.cleanup()
    await runner.cleanup()
    store.close()
    for task in done - {stopped}:
        task.result()  # ein Absturz soll als Absturz enden, damit die App neu startet


if __name__ == "__main__":
    asyncio.run(main())
