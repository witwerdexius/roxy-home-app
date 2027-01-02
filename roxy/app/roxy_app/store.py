"""Bezüge, Rezepte und Einstellungen in SQLite."""

from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path

from .tree import STARTS, TASTES, advise

SCHEMA = """
CREATE TABLE IF NOT EXISTS recipes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    bean TEXT NOT NULL DEFAULT '',
    roast TEXT,
    grind TEXT NOT NULL DEFAULT '',
    dose REAL,
    weight REAL,
    duration REAL,
    temp REAL,
    profile TEXT NOT NULL DEFAULT '',
    notes TEXT NOT NULL DEFAULT '',
    stages TEXT,
    profile_tip TEXT,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS shots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at REAL NOT NULL,
    kind TEXT NOT NULL,
    complete INTEGER NOT NULL,
    duration REAL NOT NULL,
    weight REAL NOT NULL,
    weight_target REAL NOT NULL,
    max_pressure REAL NOT NULL,
    avg_temp REAL,
    first_drip REAL,
    recipe_id INTEGER REFERENCES recipes(id) ON DELETE SET NULL,
    recipe TEXT,
    dose REAL,
    grind TEXT NOT NULL DEFAULT '',
    rating INTEGER,
    notes TEXT NOT NULL DEFAULT '',
    taste TEXT,
    uneven TEXT,
    tip TEXT,
    grinder TEXT,
    samples TEXT NOT NULL,
    raw TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS shots_started ON shots(started_at DESC);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""

LIST_COLUMNS = (
    "id, started_at, kind, complete, duration, weight, weight_target, max_pressure, avg_temp, "
    "first_drip, recipe_id, recipe, dose, grind, rating, notes, taste, uneven, tip, grinder"
)

# Feld: (kleinster, größter Wert) für Zahlen, Höchstlänge für Texte
RECIPE_FIELDS = {
    "name": 80,
    "bean": 120,
    "grind": 40,
    "dose": (1, 50),
    "weight": (1, 500),
    "duration": (1, 300),
    "temp": (20, 110),
    "profile": 120,
    "notes": 2000,
}
# Stufen eines Profils, wie sie die Roxy-App zeigt. Die Grenzen sind von uns und großzügig.
MAX_STAGES = 10
STAGE_TEMP = (20, 110)
STAGE_TARGET = {"flow": (0, 15), "druck": (0, 12)}  # ml/s oder bar
STAGE_TIME = (0.1, 300)
STAGE_ADVANCE = (0.1, 12)
SHOT_FIELDS = {"dose": (1, 50), "grind": 40, "notes": 2000}


class Invalid(ValueError):
    """Eingabe, die wir nicht speichern. Der Text geht an die Oberfläche."""


def _clean(data: dict, fields: dict) -> dict:
    """Nur bekannte Felder übernehmen und prüfen."""
    out = {}
    for key, rule in fields.items():
        if key not in data:
            continue
        value = data[key]
        if isinstance(rule, int):
            if not isinstance(value, str) or len(value) > rule:
                raise Invalid(f"{key}: Text mit höchstens {rule} Zeichen erwartet")
            out[key] = value.strip()
        elif value is None:
            out[key] = None
        else:
            low, high = rule
            number = isinstance(value, (int, float)) and not isinstance(value, bool)
            if not number or not low <= value <= high:
                raise Invalid(f"{key}: Zahl von {low} bis {high} erwartet")
            out[key] = value
    return out


def clean_stages(stages) -> list[dict]:
    """Profil-Stufen prüfen, egal ob von dir oder von der KI.

    mode: Flow oder Druck geregelt, start und end: Sollwert am Anfang und Ende, time: Dauer in s
    (leer: bis zum Zielgewicht), advance: Weiterschaltdruck in bar (leer: aus).
    """
    if not isinstance(stages, list) or len(stages) > MAX_STAGES:
        raise Invalid(f"Ein Profil hat höchstens {MAX_STAGES} Stufen")
    out = []
    for number, stage in enumerate(stages, 1):
        mode = stage.get("mode") if isinstance(stage, dict) else None
        if mode not in ("flow", "druck"):
            raise Invalid(f"Stufe {number}: Flow oder Druck erwartet")
        target = STAGE_TARGET[mode]
        rules = {"temp": STAGE_TEMP, "start": target, "end": target}
        rules |= {"time": STAGE_TIME, "advance": STAGE_ADVANCE}
        try:
            values = _clean({key: stage.get(key) for key in rules}, rules)
        except Invalid as err:
            raise Invalid(f"Stufe {number}, {err}") from None
        for key, name in (("temp", "Temperatur"), ("start", "Sollwert")):
            if values[key] is None:
                raise Invalid(f"Stufe {number}: {name} fehlt")
        if values["end"] is None:
            values["end"] = values["start"]
        if values["time"] is None and number < len(stages):
            raise Invalid(f"Stufe {number}: Zeit fehlt, nur die letzte Stufe kommt ohne aus")
        out.append({"mode": mode, **values})
    return out


class Store:
    def __init__(self, path: Path | str) -> None:
        self._db = sqlite3.connect(path, isolation_level=None)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("PRAGMA foreign_keys=ON")
        self._db.executescript(SCHEMA)
        # Spalten, die ältere Datenbanken noch nicht haben (0.4.0, 0.5.0, 0.6.0 und 0.8.0)
        for table, columns in (
            ("shots", ("taste", "tip", "grinder", "uneven")),
            ("recipes", ("stages", "profile_tip", "roast")),
        ):
            known = {row["name"] for row in self._db.execute(f"PRAGMA table_info({table})")}
            for column in columns:
                if column not in known:
                    self._db.execute(f"ALTER TABLE {table} ADD COLUMN {column} TEXT")

    def close(self) -> None:
        self._db.close()

    # Einstellungen

    def get(self, key: str, default=None):
        row = self._db.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return json.loads(row[0]) if row else default

    def set(self, key: str, value) -> None:
        self._db.execute(
            "INSERT INTO settings VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, json.dumps(value)),
        )

    # Rezepte

    def recipes(self) -> list[dict]:
        rows = self._db.execute("SELECT * FROM recipes ORDER BY name COLLATE NOCASE, id")
        return [self._recipe(row) for row in rows]

    def recipe(self, recipe_id: int | None) -> dict | None:
        row = self._db.execute("SELECT * FROM recipes WHERE id=?", (recipe_id,)).fetchone()
        return self._recipe(row) if row else None

    @staticmethod
    def _recipe(row: sqlite3.Row) -> dict:
        recipe = dict(row)
        recipe["stages"] = json.loads(recipe["stages"]) if recipe["stages"] else []
        recipe["roast"] = recipe["roast"] or ""
        tip = recipe["profile_tip"]
        recipe["profile_tip"] = json.loads(tip) if tip else None
        return recipe

    def save_recipe(self, data: dict, recipe_id: int | None = None) -> dict | None:
        values = _clean(data, RECIPE_FIELDS)
        if (recipe_id is None or "name" in values) and not values.get("name"):
            raise Invalid("Das Rezept braucht einen Namen")
        if "roast" in data:
            if data["roast"] not in ("", *STARTS):
                raise Invalid(f"roast: {', '.join(STARTS)} oder leer erwartet")
            values["roast"] = data["roast"]
        if "stages" in data:
            stages = clean_stages(data["stages"])
            before = self.recipe(recipe_id)
            if before is None or before["stages"] != stages:  # sonst bliebe ein alter Vorschlag
                values |= {"stages": json.dumps(stages), "profile_tip": None}
        if recipe_id is None:
            values["created_at"] = time.time()
            recipe_id = self._insert("recipes", values)
        else:
            self._update("recipes", recipe_id, values)
        return self.recipe(recipe_id)

    def save_profile_tip(self, recipe_id: int, tip: dict) -> dict | None:
        self._update("recipes", recipe_id, {"profile_tip": json.dumps(tip)})
        return self.recipe(recipe_id)

    def delete_recipe(self, recipe_id: int) -> bool:
        return self._delete("recipes", recipe_id)

    # Bezüge

    def save_shot(self, summary: dict, samples: list, raw: list[str], shot_id: int | None) -> int:
        """Aufzeichnung speichern; mit `shot_id` nur die Messwerte erneuern."""
        values = {
            **summary,
            "complete": int(summary["complete"]),
            "samples": json.dumps(samples, separators=(",", ":")),
            "raw": "\n".join(raw),
        }
        if shot_id is None:
            return self._insert("shots", values)
        self._update("shots", shot_id, values)
        return shot_id

    def shots(self, limit: int = 100, before: float | None = None, flushes: bool = False) -> list:
        rows = self._db.execute(
            f"SELECT {LIST_COLUMNS} FROM shots WHERE started_at < ? AND (? OR kind='espresso') "
            "ORDER BY started_at DESC LIMIT ?",
            (before if before is not None else 1e12, flushes, limit),
        )
        return [self._shot(row) for row in rows]

    def shot(self, shot_id: int) -> dict | None:
        row = self._db.execute(
            f"SELECT {LIST_COLUMNS}, samples FROM shots WHERE id=?", (shot_id,)
        ).fetchone()
        return self._advised(row) if row else None

    def update_shot(self, shot_id: int, data: dict) -> dict | None:
        values = _clean(data, SHOT_FIELDS)
        if "rating" in data:
            if data["rating"] is not None and data["rating"] not in (1, 2, 3, 4, 5):
                raise Invalid("rating: 1 bis 5 erwartet")
            values["rating"] = data["rating"]
        if "taste" in data:
            if data["taste"] is not None and data["taste"] not in TASTES:
                raise Invalid(f"taste: {', '.join(TASTES)} erwartet")
            values["taste"] = data["taste"]
        if "uneven" in data:
            if not isinstance(data["uneven"], bool):
                raise Invalid("uneven: true oder false erwartet")
            values["uneven"] = "1" if data["uneven"] else None
        if "kind" in data:
            if data["kind"] not in ("espresso", "spuelen"):
                raise Invalid("kind: espresso oder spuelen erwartet")
            values["kind"] = data["kind"]
        if "recipe_id" in data:
            assigned = self._assignment(data["recipe_id"])
            shot = self.shot(shot_id)
            if shot and shot["grinder"]:  # Gemessenes geht vor den Zielen des Rezepts
                assigned.pop("dose", None)
                assigned.pop("grind", None)
            values = {**assigned, **values}
        self._update("shots", shot_id, values)
        return self.shot(shot_id)

    def save_tip(self, shot_id: int, tip: dict) -> dict | None:
        self._update("shots", shot_id, {"tip": json.dumps(tip)})
        return self.shot(shot_id)

    def save_grind(self, shot_id: int, grind: dict, *, force: bool = False) -> dict | None:
        """Mahlung der Mühle zum Bezug. Von Hand Eingetragenes bleibt, außer mit `force`."""
        shot = self.shot(shot_id)
        if shot is None:
            return None
        values = {"grinder": json.dumps(grind)}
        recipe = shot["recipe"] or {}
        if force or shot["dose"] in (None, recipe.get("dose")):
            values["dose"] = round(grind["g"], 1)
        if force or shot["grind"] in ("", recipe.get("grind")):
            values["grind"] = f"{round(grind['um'])} µm"
        self._update("shots", shot_id, values)
        return self.shot(shot_id)

    def used_grinds(self, shot_id: int) -> set[int]:
        """Mahlungen, die schon zu einem anderen Bezug gehören."""
        rows = self._db.execute(
            "SELECT grinder FROM shots WHERE grinder IS NOT NULL AND id != ? "
            "ORDER BY started_at DESC LIMIT 200",
            (shot_id,),
        )
        return {json.loads(row[0])["id"] for row in rows}

    def earlier(self, shot: dict, limit: int = 5) -> list[dict]:
        """Frühere Bezüge mit demselben Rezept, der neueste zuerst."""
        rows = self._db.execute(
            f"SELECT {LIST_COLUMNS} FROM shots WHERE recipe_id=? AND started_at < ? "
            "AND kind='espresso' ORDER BY started_at DESC LIMIT ?",
            (shot["recipe_id"], shot["started_at"], limit),
        )
        return [self._shot(row) for row in rows]

    def recent(self, recipe_id: int, limit: int = 5) -> list[dict]:
        """Die letzten Bezüge eines Rezepts mit Messwerten, der neueste zuerst."""
        rows = self._db.execute(
            f"SELECT {LIST_COLUMNS}, samples FROM shots WHERE recipe_id=? AND kind='espresso' "
            "ORDER BY started_at DESC LIMIT ?",
            (recipe_id, limit),
        )
        return [self._advised(row) for row in rows]

    def _assignment(self, recipe_id: int | None) -> dict:
        """Rezept als Kopie am Bezug, damit spätere Änderungen alte Bezüge nicht umdeuten."""
        if recipe_id is None:
            return {"recipe_id": None, "recipe": None}
        recipe = self.recipe(recipe_id) if isinstance(recipe_id, int) else None
        if recipe is None:
            raise Invalid("Das Rezept gibt es nicht mehr")
        del recipe["profile_tip"]
        return {
            "recipe_id": recipe_id,
            "recipe": json.dumps(recipe),
            "dose": recipe["dose"],
            "grind": recipe["grind"],
        }

    def delete_shot(self, shot_id: int) -> bool:
        return self._delete("shots", shot_id)

    def raw(self, shot_id: int) -> str | None:
        row = self._db.execute("SELECT raw FROM shots WHERE id=?", (shot_id,)).fetchone()
        return row[0] if row else None

    def _advised(self, row: sqlite3.Row) -> dict:
        shot = self._shot(row)
        return shot | {"advice": advise(shot)}

    @staticmethod
    def _shot(row: sqlite3.Row) -> dict:
        shot = dict(row)
        shot["complete"] = bool(shot["complete"])
        shot["uneven"] = bool(shot["uneven"])
        shot["recipe"] = json.loads(shot["recipe"]) if shot["recipe"] else None
        shot["tip"] = json.loads(shot["tip"]) if shot["tip"] else None
        shot["grinder"] = json.loads(shot["grinder"]) if shot["grinder"] else None
        if "samples" in shot:
            shot["samples"] = json.loads(shot["samples"])
        return shot

    # Die Spaltennamen kommen immer aus dem Code, nie aus einer Anfrage.

    def _insert(self, table: str, values: dict) -> int:
        marks = ", ".join("?" * len(values))
        return self._db.execute(
            f"INSERT INTO {table} ({', '.join(values)}) VALUES ({marks})", tuple(values.values())
        ).lastrowid

    def _update(self, table: str, row_id: int, values: dict) -> None:
        if values:
            marks = ", ".join(f"{key}=?" for key in values)
            self._db.execute(f"UPDATE {table} SET {marks} WHERE id=?", (*values.values(), row_id))

    def _delete(self, table: str, row_id: int) -> bool:
        return self._db.execute(f"DELETE FROM {table} WHERE id=?", (row_id,)).rowcount > 0
