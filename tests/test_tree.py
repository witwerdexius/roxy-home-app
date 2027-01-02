import itertools

import pytest
from roxy_app.store import Invalid, Store
from roxy_app.tree import ANY_TIME, BY_TIME, STARTS, STEPS, TASTES, UNEVEN, advise

SHOT = {"kind": "espresso", "complete": True, "duration": 27.0, "weight": 36.0,
        "weight_target": 36.0, "avg_temp": 92.1, "grind": "63 µm", "taste": None,
        "uneven": False, "recipe": None}  # fmt: skip


def ids(**values):
    return [s["id"] for s in advise(SHOT | values)["steps"]]


def test_every_taste_has_a_way():
    assert set(TASTES) == {*BY_TIME, *ANY_TIME}
    paths = [*itertools.chain(*BY_TIME.values()), *ANY_TIME.values(), UNEVEN]
    assert set(itertools.chain(*paths)) <= set(STEPS)
    for taste, duration, roast in itertools.product(TASTES, (10, 27, 50), ("", *STARTS)):
        steps = ids(taste=taste, duration=duration, recipe={"roast": roast})
        assert bool(steps) is (taste != "ausgewogen")
        assert len(steps) == len(set(steps))


def test_time_decides():
    assert [ids(taste="sauer", duration=d)[0] for d in (20, 27, 35)] == ["fein", "mehr", "puck"]
    assert [ids(taste="bitter", duration=d)[0] for d in (20, 27, 35)] == ["puck", "wenig", "grob"]
    # Das Ziel aus dem Rezept geht vor, mit 3 s Spielraum.
    recipe = {"duration": 38}
    assert [ids(taste="sauer", duration=d, recipe=recipe)[0] for d in (34.9, 35, 41, 41.1)] == [
        "fein", "mehr", "mehr", "puck"
    ]  # fmt: skip
    assert ids(taste="sauer", duration=20, complete=False)[0] == "mehr"


def test_numbers():
    steps = {s["id"]: s["text"] for s in advise(SHOT | {"taste": "sauer"})["steps"]}
    assert steps["mehr"].startswith("36 → 39 g")
    assert steps["fein"].startswith("Jetzt 63 µm, geh 2–4 µm tiefer")
    assert steps["heiss"].startswith("92 → 93 °C")


def test_roast_limits_the_temperature():
    for roast, temp, taste, step, offered in (
        ("dunkel", 92, "sauer", "heiss", False),
        ("hell", 92, "sauer", "heiss", True),
        ("hell", 93, "bitter", "kuehl", False),
        ("robusta", 92, "bitter", "kuehl", True),
    ):
        assert (step in ids(taste=taste, recipe={"roast": roast, "temp": temp})) is offered


def test_flow_profile():
    stage = {"mode": "flow", "temp": 92}
    recipe = {"stages": [stage], "duration": 27}
    assert ids(taste="sauer", duration=20, recipe=recipe)[:2] == ["flow_ab", "fein"]
    assert ids(taste="bitter", duration=35, recipe=recipe)[:2] == ["flow_auf", "grob"]
    assert ids(taste="wässrig", duration=20, recipe=recipe) == ["flow_ab", "fein", "wenig"]
    advice = advise(SHOT | {"taste": "sauer", "duration": 45, "recipe": {"stages": [stage]}})
    assert advice["steps"][0]["id"] == "mehr" and advice["hint"]


def test_uneven_goes_first_and_nothing_without_taste():
    assert ids(taste="sauer", uneven=True) == ids(uneven=True) == list(UNEVEN)
    assert advise(SHOT) is None
    assert advise(SHOT | {"taste": "sauer", "kind": "spuelen"}) is None


def test_store_keeps_the_answers(tmp_path):
    store = Store(tmp_path / "a.db")
    summary = {k: SHOT[k] for k in ("kind", "complete", "duration", "weight", "weight_target")}
    summary |= {"started_at": 1.0, "max_pressure": 9, "avg_temp": 92, "first_drip": 6}
    shot = store.save_shot(summary, [], [], None)
    assert store.shot(shot)["advice"] is None and store.shot(shot)["uneven"] is False
    assert store.update_shot(shot, {"uneven": True})["advice"]["steps"][0]["id"] == "puck"
    changed = store.update_shot(shot, {"uneven": False, "taste": "wässrig"})
    assert (changed["uneven"], changed["advice"]["steps"][0]["id"]) == (False, "wenig")
    for bad in ({"uneven": 1}, {"taste": "salzig"}):
        with pytest.raises(Invalid):
            store.update_shot(shot, bad)
    recipe = store.save_recipe({"name": "x"})
    assert recipe["roast"] == ""
    assert store.save_recipe({"roast": "hell"}, recipe["id"])["roast"] == "hell"
    with pytest.raises(Invalid):
        store.save_recipe({"roast": "blau"}, recipe["id"])
    store.close()
