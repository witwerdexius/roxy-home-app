from roxy_app.demo import RECORDING
from roxy_app.protocol import Shot, parse
from roxy_app.recorder import Recorder


class Clock:
    now = 1000.0

    def __call__(self):
        return self.now


def shot(t, pump=True, weight=0.0, pressure=6.0):
    return Shot(t, pressure, 10, 2, 2, 92, 92, weight, 36, pump, 1)


def play(recorder, clock, shots, step=0.4):
    events = []
    for s in shots:
        clock.now += step
        events += recorder.feed(s, "raw")
    return events


def kinds(events):
    return [kind for kind, _ in events if kind != "sample"]


def make():
    clock = Clock()
    return Recorder(clock, lambda: 5000.0), clock


def brew(start, count, **kw):
    return [shot(start + i * 0.4, **kw) for i in range(count)]


def test_recorded_shot():
    """Die echte Aufzeichnung: Werte wie im Protokoll beschrieben."""
    recorder, clock = make()
    lines = [x for x in RECORDING.read_text("ascii").splitlines() if x.startswith("SHOT:")]
    events = play(recorder, clock, [parse(x) for x in lines])
    assert kinds(events) == ["start", "end"]
    clock.now += 6
    ((kind, rec),) = recorder.tick()
    assert kind == "final"
    summary = rec.summary()
    first_off = next(parse(x) for x in lines if not parse(x).pump)
    assert summary["duration"] == round(first_off.t, 1)
    assert summary["weight"] == 28.7
    assert summary["weight_target"] == 30.5
    assert summary["kind"] == "espresso"
    assert summary["complete"]
    assert len(rec.samples) == len(lines)


def test_drip_counts_but_moved_cup_does_not():
    recorder, clock = make()
    play(recorder, clock, brew(0.4, 50, weight=35))
    play(recorder, clock, [shot(20.4, False, 35), shot(20.8, False, 36.5), shot(21.2, False, 250)])
    assert recorder.current.weight == 36.5
    assert recorder.current.duration == 20.4


def test_resumes_after_short_disconnect():
    recorder, clock = make()
    play(recorder, clock, brew(0.4, 20, weight=10))
    clock.now += 8
    assert recorder.tick() == []
    events = play(recorder, clock, brew(16.4, 20, weight=30))
    assert "start" not in kinds(events)
    assert recorder.current.complete is False


def test_lost_connection_ends_shot():
    recorder, clock = make()
    play(recorder, clock, brew(0.4, 20, weight=10))
    clock.now += 61
    ((kind, rec),) = recorder.tick()
    assert kind == "final"
    assert rec.complete is False
    assert rec.duration == 8.0


def test_new_shot_right_after_the_last():
    recorder, clock = make()
    play(recorder, clock, [*brew(0.4, 50, weight=35), shot(20.4, False, 35)])
    assert kinds(play(recorder, clock, brew(0.4, 3))) == ["final", "start"]


def test_pump_pause_in_profile():
    recorder, clock = make()
    play(recorder, clock, [*brew(0.4, 10), shot(4.4, False), shot(4.8, False)])
    events = play(recorder, clock, brew(5.2, 40, weight=30))
    assert "start" not in kinds(events)
    assert recorder.current.running
    assert recorder.current.complete


def test_joined_late():
    recorder, clock = make()
    play(recorder, clock, brew(12, 5))
    assert recorder.current.complete is False


def test_trailing_packets_alone_are_ignored():
    recorder, clock = make()
    assert play(recorder, clock, [shot(26, False, 30)]) == []


def test_flush():
    recorder, clock = make()
    play(recorder, clock, [*brew(0.4, 20, pressure=0.2, weight=40), shot(8.4, False, 40, 0)])
    assert recorder.current.summary()["kind"] == "spuelen"
