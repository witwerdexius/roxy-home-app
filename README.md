# Roxy Home App

App für die Espressomaschine „Roxy“: Kurven live beim Bezug, Aufzeichnung und Rezepte. Sie läuft
als Home-Assistant-Add-on auf dem Raspberry Pi und ist für iPhone und iPad gemacht.

**Feste Regel:** Die App liest an der Roxy nur. Sie sendet keine Befehle an die Maschine und startet nie einen
Bezug. `tests/test_readonly.py` prüft das.

## Installieren

1. In Home Assistant unter Einstellungen → Add-ons (neuer: Apps) den Store öffnen.
2. Oben rechts im Menü „Repositories“ wählen und `https://github.com/witwerdexius/roxy-home-app`
   hinzufügen.
3. „Roxy Home App“ installieren und starten, dann „In der Seitenleiste anzeigen“ einschalten.

Der Raspberry Pi baut die App beim Installieren selbst. Bedienung: [roxy/DOCS.md](roxy/DOCS.md).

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
