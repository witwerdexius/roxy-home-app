import pytest
from roxy_app.protocol import Shot, Temp, decode, parse

LINE = "SHOT:10.00;6.31;1.60;1.70;92.00;90.84;91.53;92.01;30.50;20.80;20852;16.69;1;0;1"


def test_shot():
    assert parse(LINE) == Shot(
        t=20.852, pressure=6.31, pressure_target=10, flow=1.7, flow_target=1.6, temp=92.01,
        temp_target=92, weight=20.8, weight_target=30.5, pump=True, step=1,
    )  # fmt: skip


def test_temp():
    assert parse("TEMP:92.00;91.34;37.23;78.81;0") == Temp(temp=78.81, temp_target=92, heater=91.34)


@pytest.mark.parametrize("text", ["", "1", "SHOT:", "SHOT:1;2", LINE.replace("6.31", "nan"), "TEMP:a;b;c;d", "P1:3"])  # fmt: skip # noqa: E501
def test_unreadable(text):
    assert parse(text) is None


def test_decode():
    assert decode(b"TEMP:1\x00\r\n") == "TEMP:1"
