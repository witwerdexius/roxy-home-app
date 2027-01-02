"""Entscheidungsbaum: aus Geschmack, Durchlauf und Bezugszeit wird die nächste Änderung.

Die Regeln sind Faustregeln aus der Barista-Praxis. Der Baum rechnet ohne Internet und bestimmt
die Richtung, ein KI-Tipp muss zu ihm passen.
"""

from __future__ import annotations

TASTES = (
    "sauer",
    "ausgewogen",
    "bitter",
    "sauer und bitter",
    "trocken",
    "wässrig",
    "zu intensiv",
)

# Startwerte je Röstung. Die Temperatur ist zugleich die Grenze für „heißer“ und „kühler“.
STARTS = {
    "hell": {
        "name": "Hell",
        "temp": (93, 96),
        "ratio": "1 : 2,5 bis 1 : 3",
        "profile": "lange, sanfte Präinfusion, dann 6–8 bar",
    },
    "mittel": {
        "name": "Mittel",
        "temp": (92, 94),
        "ratio": "1 : 2 bis 1 : 2,5",
        "profile": "etwa 8 s bei 4–5 bar, dann 7,5–8,5 bar, am Ende abfallend",
    },
    "dunkel": {
        "name": "Dunkel",
        "temp": (90, 92),
        "ratio": "1 : 1,5 bis 1 : 2",
        "profile": "kurze Präinfusion, dann bis 9 bar oder niedriger Flow, am Ende abfallend",
    },
    "robusta": {
        "name": "Viel Robusta",
        "temp": (88, 92),
        "ratio": "1 : 1,5 bis 1 : 2",
        "profile": "kurze Präinfusion, dann bis 9 bar, am Ende abfallend",
    },
}
ANY_TEMP = (88, 96)

TOLERANCE_S = 3  # so nah am Ziel passt die Bezugszeit
USUAL_S = (25, 30)  # ohne Rezept
STEP_G = 3

# Schritt: (Hebel, Richtung) wie in der Antwort der KI, Überschrift, Erklärung
STEPS = {
    "fein": (("mahlgrad", "feiner"), "Etwas feiner mahlen", "Dosis und Zielgewicht bleiben."),
    "grob": (("mahlgrad", "gröber"), "Etwas gröber mahlen", "Dosis und Zielgewicht bleiben."),
    "mehr": (("zielgewicht", "mehr"), "Mehr Zielgewicht", "Die Dosis bleibt."),
    "wenig": (("zielgewicht", "weniger"), "Weniger Zielgewicht", "Die Dosis bleibt."),
    "heiss": (("temperatur", "mehr"), "1 °C heißer", "Mahlgrad und Mengen bleiben."),
    "kuehl": (("temperatur", "weniger"), "1 °C kühler", "Mahlgrad und Mengen bleiben."),
    "flow_ab": (
        ("flow", "weniger"),
        "Weniger Flow",
        "Den Flow in der Hauptstufe leicht senken, damit das Wasser länger Kontakt hat.",
    ),
    "flow_auf": (
        ("flow", "mehr"),
        "Mehr Flow",
        "Den Flow in der Hauptstufe leicht erhöhen, damit der Bezug kürzer wird.",
    ),
    "lang": (
        ("präinfusion", "mehr"),
        "Längere Präinfusion",
        "Die erste, sanfte Stufe um 2–3 s verlängern.",
    ),
    "sanft": (
        ("anfangsdruck", "weniger"),
        "Sanfter anfangen",
        "Die erste Stufe mit 3–4 bar laufen lassen, erst danach den Druck erhöhen.",
    ),
    "spitze": (
        ("spitzendruck", "weniger"),
        "Weniger Spitzendruck",
        "Den höchsten Druck um etwa 1 bar senken. Regelt dort der Flow, senke ihn leicht.",
    ),
    "ende": (
        ("enddruck", "weniger"),
        "Druck zum Ende senken",
        "Im letzten Drittel langsam abfallen lassen. Regelt dort der Flow, senke ihn.",
    ),
    "puck": (
        ("verteilen", "gleich"),
        "Puck gleichmäßiger vorbereiten",
        "Klumpen auflösen, Kaffee eben verteilen und gerade tampern. Sonst nichts ändern.",
    ),
}

UNEVEN = ("puck", "grob", "sanft")
# Geschmack: Schritte bei zu schnellem, passendem und zu langsamem Bezug
BY_TIME = {
    "sauer": (
        ("fein", "mehr", "heiss"),
        ("mehr", "fein", "heiss", "lang"),
        ("puck", "heiss", "grob"),
    ),
    "bitter": (
        ("puck", "kuehl", "wenig"),
        ("wenig", "kuehl", "grob", "ende"),
        ("grob", "wenig", "kuehl", "ende"),
    ),
    "trocken": (
        ("puck", "spitze", "ende"),
        ("wenig", "grob", "spitze", "ende"),
        ("grob", "wenig", "spitze"),
    ),
    "wässrig": (("fein", "wenig", "flow_ab"), ("wenig", "fein", "flow_ab"), ("wenig", "puck")),
}
ANY_TIME = {
    "ausgewogen": (),
    "sauer und bitter": ("puck", "grob", "sanft", "spitze"),
    "zu intensiv": ("mehr", "grob", "spitze"),
}


def _g(value: float) -> str:
    return f"{value:.1f}".removesuffix(".0").replace(".", ",")


def _timing(shot: dict, recipe: dict) -> tuple[int, str, str | None]:
    """0 zu schnell, 1 passt oder unklar, 2 zu langsam, dazu Begründung und Hinweis."""
    took = f"Bezugszeit {_g(shot['duration'])} s"
    if not shot["complete"]:
        return 1, f"{took}, aber unvollständig aufgezeichnet", None
    if target := recipe.get("duration"):
        low, high, goal = target - TOLERANCE_S, target + TOLERANCE_S, f"Ziel {_g(target)} s"
    elif recipe.get("stages"):  # mit Präinfusion sagen die üblichen Zeiten nichts
        return 1, took, "Trag im Rezept eine Bezugszeit ein, dann zählt sie hier mit."
    else:
        low, high = USUAL_S[0] - 1, USUAL_S[1] + 1  # 24,9 s sind noch nicht zu schnell
        goal = f"üblich sind {USUAL_S[0]}–{USUAL_S[1]} s"
    if shot["duration"] < low:
        return 0, f"{took}, zu schnell ({goal})", None
    if shot["duration"] > high:
        return 2, f"{took}, zu langsam ({goal})", None
    return 1, f"{took}, passt ({goal})", None


def _temp(shot: dict, recipe: dict) -> float | None:
    if recipe.get("temp"):
        return recipe["temp"]
    if recipe.get("stages"):
        return recipe["stages"][-1]["temp"]
    return round(shot["avg_temp"]) if shot["avg_temp"] else None


def _numbers(step: str, shot: dict, recipe: dict, temp: float | None) -> str | None:
    """Die Änderung in Zahlen, soweit die jetzigen Werte bekannt sind."""
    if step in ("fein", "grob") and shot["grind"].endswith("µm"):
        return f"Jetzt {shot['grind']}, geh 2–4 µm {'tiefer' if step == 'fein' else 'höher'}."
    if step in ("mehr", "wenig"):
        now = shot["weight_target"] or recipe.get("weight") or shot["weight"]
        new = now + (STEP_G if step == "mehr" else -STEP_G)
        if new > 0:
            return f"{_g(now)} → {_g(new)} g in der Tasse."
    if step in ("heiss", "kuehl") and temp is not None:
        return f"{_g(temp)} → {_g(temp + (1 if step == 'heiss' else -1))} °C."
    return None


def advise(shot: dict) -> dict | None:
    """Die nächste Änderung und was danach kommt. None, solange Angaben fehlen."""
    taste, uneven = shot["taste"], shot["uneven"]
    if shot["kind"] != "espresso" or not (taste or uneven):
        return None
    recipe = shot["recipe"] or {}
    hint = None
    if uneven:
        path, why = UNEVEN, "Ungleichmäßiger Durchlauf geht vor, der Geschmack täuscht dann."
    elif taste in ANY_TIME:
        path, why = ANY_TIME[taste], f"Geschmack {taste}"
    else:
        timing, why, hint = _timing(shot, recipe)
        path = BY_TIME[taste][timing]
        # Regelt die Hauptstufe den Flow, ändert der Mahlgrad kaum die Zeit.
        stages = recipe.get("stages")
        first = {"fein": "flow_ab", "grob": "flow_auf"}.get(path[0])
        if stages and stages[-1]["mode"] == "flow" and timing != 1 and first:
            path = (first, *(s for s in path if s != first))
        why = f"Geschmack {taste}, {why}"

    temp = _temp(shot, recipe)
    low, high = STARTS[recipe["roast"]]["temp"] if recipe.get("roast") else ANY_TEMP
    if temp is not None:
        path = [
            s
            for s in path
            if not (s == "heiss" and temp + 1 > high) and not (s == "kuehl" and temp - 1 < low)
        ]
    steps = []
    for step in path:
        _, title, text = STEPS[step]
        numbers = _numbers(step, shot, recipe, temp)
        steps.append({"id": step, "title": title, "text": f"{numbers} {text}" if numbers else text})
    return {"steps": steps, "why": why, "hint": hint}


def fits(advice: dict, lever: str, direction: str) -> bool:
    """Steht diese Änderung auf dem Weg im Baum?"""
    lever, direction = lever.strip().lower(), direction.strip().lower()
    if not advice["steps"]:
        return lever == "nichts"
    changes = [STEPS[s["id"]][0] for s in advice["steps"]]
    return any(lever == a and (direction == b or a == "verteilen") for a, b in changes)
