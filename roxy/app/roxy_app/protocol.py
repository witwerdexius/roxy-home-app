"""Nachrichten der Roxy lesen.

Grundlage ist die inoffizielle Beschreibung https://github.com/jeurgen/roxy-display
(docs/PROTOCOL.md). Die Maschine sendet ASCII-Text mit Feldern, die ";" trennt.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite

DEVICE_NAME = "ROXY"
SERVICE_UUID = "3f9a5dd1-37be-4822-a1f0-0f4e5d71176d"
SHOT_UUID = "a85d53b6-73ff-464c-bd19-7e3882fc87bd"  # beim Bezug etwa alle 0,4 s
TEMP_UUID = "e0da30a1-7e0d-4a1e-8a08-cd4bb5dc8d83"  # alle 1 bis 2 s

SHOT_FIELDS = 15
TEMP_FIELDS = 4


@dataclass(frozen=True)
class Shot:
    """Eine SHOT-Nachricht."""

    t: float  # Bezugszeit in s
    pressure: float  # bar
    pressure_target: float  # bar, Ziel oder Grenze
    flow: float  # ml/s
    flow_target: float  # ml/s, Ziel oder Grenze
    temp: float  # °C, Brühtemperatur
    temp_target: float  # °C
    weight: float  # g
    weight_target: float  # g
    pump: bool
    step: int  # Profilstufe, ab 0

    def sample(self) -> list[float]:
        """Messpunkt als Liste; static/chart.js liest dieselbe Reihenfolge."""
        return [
            round(self.t, 2),
            self.pressure,
            self.pressure_target,
            self.flow,
            self.flow_target,
            self.temp,
            self.temp_target,
            self.weight,
            self.step,
        ]


@dataclass(frozen=True)
class Temp:
    """Eine TEMP-Nachricht."""

    temp: float  # °C, Brühtemperatur
    temp_target: float  # °C
    heater: float  # °C


def decode(data: bytes | bytearray) -> str:
    """Rohdaten einer Benachrichtigung in Text umwandeln."""
    return bytes(data).decode("ascii", "replace").strip("\x00\r\n ")


def _floats(payload: str, count: int) -> list[float] | None:
    """Die ersten `count` Felder als Zahlen. None, wenn eines fehlt oder keine Zahl ist."""
    parts = payload.split(";")
    if len(parts) < count:
        return None
    try:
        values = [float(part) for part in parts[:count]]
    except ValueError:
        return None
    return values if all(map(isfinite, values)) else None


def parse(message: str) -> Shot | Temp | None:
    """Nachricht auswerten. None, wenn sie unbekannt oder unvollständig ist."""
    kind, _, payload = message.partition(":")
    if kind == "SHOT" and (f := _floats(payload, SHOT_FIELDS)):
        return Shot(
            t=f[10] / 1000,
            pressure=f[1],
            pressure_target=f[0],
            flow=f[3],
            flow_target=f[2],
            temp=f[7],
            temp_target=f[4],
            weight=f[9],
            weight_target=f[8],
            pump=f[12] > 0.5,
            step=int(f[14]),
        )
    if kind == "TEMP" and (f := _floats(payload, TEMP_FIELDS)):
        return Temp(temp=f[3], temp_target=f[0], heater=f[1])
    return None
