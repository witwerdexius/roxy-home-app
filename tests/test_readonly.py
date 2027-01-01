"""Feste Regel: Die App schreibt nie an die Maschine und startet nie einen Bezug."""

from pathlib import Path

APP = Path(__file__).parents[1] / "roxy" / "app"
COMMAND_UUID = "a61b4645"


def test_no_write_to_the_machine():
    sources = list(APP.rglob("*.py"))
    assert sources
    for path in sources:
        text = path.read_text("utf-8").lower()
        assert "write_gatt" not in text, path
        assert COMMAND_UUID not in text, path
