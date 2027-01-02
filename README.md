# Roxy Home App

App für die Espressomaschine „Roxy“: Kurven live beim Bezug, Aufzeichnung und Rezepte. Sie läuft
als Home-Assistant-Add-on auf dem Raspberry Pi und ist für iPhone und iPad gemacht.

**Feste Regel:** Die App liest an der Roxy nur. Sie sendet keine Befehle an die Maschine und startet nie einen
Bezug. `tests/test_readonly.py` prüft das.

## Installieren

Du brauchst einen Raspberry Pi mit Home Assistant OS und Bluetooth in Reichweite der Roxy. Alle Schritte
machst du **in Home Assistant**, angemeldet als Administrator. Die Menünamen stammen aus Version 2026.11, in
älteren heißen „Apps“ noch „Add-ons“.

1. Öffne **Einstellungen → Apps** und tippe auf **App installieren**. Der App-Store öffnet sich.
2. Tippe oben rechts auf **⋮** und dann auf **Repositorys**.
3. Füge `https://github.com/witwerdexius/roxy-home-app` ein und tippe auf **Hinzufügen**. Schließe das Fenster.
4. Such im App-Store nach **Roxy Home App** und öffne sie. Fehlt sie, tippe auf **⋮** → **Nach Updates
   suchen** und lade die Seite neu.
5. Tippe auf **Installieren**. Der Raspberry Pi baut die App dabei selbst, das kann einige Minuten dauern.
6. Tippe im Reiter **Info** auf **Starten** und schalte **In Seitenleiste anzeigen** ein.
7. Tippe in der Seitenleiste auf **Roxy**.

Weiter geht es mit dem [ersten Start](roxy/DOCS.md#erster-start). Dieselbe Anleitung steht in Home Assistant
im Reiter **Dokumentation** der App, auch für KI-Tipps, Mühle und das Symbol auf dem Home-Bildschirm.

## Entwickeln

```sh
pip install -r requirements-dev.txt
ruff check && pytest
cd roxy/app && ROXY_DEMO=1 python -m roxy_app   # http://localhost:8099, ohne Maschine
```

Alte Browser (ab iOS 9) bekommen `static/legacy.js` und `static/legacy.css`. Nach jeder Änderung an
`app.js` oder `chart.js` neu erzeugen und mit einchecken:

```sh
cd legacy && npm ci && npm run build
```

Die App braucht kein Home Assistant: Ohne `options.json` im Datenordner gelten die Umgebungsvariablen
`ROXY_DATA`, `ROXY_PORT`, `ROXY_ADDRESS`, `ROXY_DEMO`, `ROXY_OPENROUTER_KEY`, `ROXY_GRINDER`,
`ROXY_GRINDER_PASSWORD` und `ROXY_XENIA_PORT`.

| Datei in `roxy/app/roxy_app` | Aufgabe |
|---|---|
| `link.py` | Bluetooth-Verbindung |
| `protocol.py` | Nachrichten der Maschine lesen |
| `recorder.py` | Beginn und Ende eines Bezugs erkennen |
| `tree.py` | Entscheidungsbaum für die nächste Änderung |
| `ai.py` | KI-Tipps über OpenRouter |
| `grinder.py` | Mahlgrad und Dosis aus der Mahlkönig E64 WS (nur lesend) |
| `xenia.py` | Gibt der Mühle einen Mahlgrad vor, indem sie sich als Xenia ausgibt |
| `store.py` | SQLite-Datenbank |
| `hub.py`, `web.py` | Verteilung an die Oberfläche, HTTP und WebSocket |
| `static/` | Oberfläche |

Das Bluetooth-Protokoll ist inoffiziell, siehe [THIRD_PARTY.md](THIRD_PARTY.md).

## Hinweis

- Dies ist ein unabhängiges Hobbyprojekt. Es ist mit dem Hersteller der Roxy weder verbunden noch von
  ihm geprüft oder unterstützt. „Roxy“ beschreibt nur, wozu die App passt.
- Das Bluetooth-Protokoll stammt aus [roxy-display](https://github.com/jeurgen/roxy-display). Dessen
  Autor hat dafür nach eigener Angabe den Bluetooth-Verkehr der eigenen Maschine beobachtet und weder
  Firmware noch App dekompiliert oder verändert.
- An die Roxy schreibt die App nichts. Sie ist keine Sicherheitseinrichtung.
- Nutzung auf eigene Gefahr. Ein Firmware-Update der Maschine kann die Verbindung jederzeit unbrauchbar
  machen.
