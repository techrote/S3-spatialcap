import numpy as np
import pytest

from spatialcap.instruments import INSTRUMENTS, InstrumentEngine, render_session


def control(t_us=0, channels=7, **kwargs):
    result = dict(t_us=t_us, active=True, strength=1500, proportions=np.linspace(1, 2, channels) / (channels * 1.5),
                  centroid=[20, 30, 0], spread=45, velocity=[100, 50, 0], confidence=0.6, entropy=0.8, gesture="sweep")
    result.update(kwargs)
    return result


@pytest.mark.parametrize("name", INSTRUMENTS)
def test_each_instrument_is_deterministic_finite_and_audible(name):
    a, b = InstrumentEngine(name, 8000), InstrumentEngine(name, 8000)
    a.update(control())
    b.update(control())
    left, right = a.render(1600), b.render(1600)
    assert np.array_equal(left, right)
    assert left.shape == (1600, 2) and left.dtype == np.float32
    assert np.isfinite(left).all() and np.max(np.abs(left)) <= 0.65
    assert np.sqrt(np.mean(left * left)) > 1e-4


@pytest.mark.parametrize("name", INSTRUMENTS)
def test_transport_stale_releases_and_panic_clears(name):
    engine = InstrumentEngine(name, 8000)
    engine.update(control())
    first = engine.render(1600)
    tail = engine.render(6400)
    assert np.max(np.abs(tail[-400:])) < 1e-7
    assert engine.stale_count == 1
    engine.update(control(1_000_000))
    engine.render(400)
    engine.panic()
    assert np.max(np.abs(engine.render(4000)[-200:])) < 1e-7


def test_direct_electrode_ignores_centroid_and_confidence():
    a, b = InstrumentEngine("direct-electrode", 8000), InstrumentEngine("direct-electrode", 8000)
    a.update(control(centroid=[-60, 70, 0], confidence=1))
    b.update(control(centroid=[60, -70, 90], confidence=0))
    assert np.array_equal(a.render(1000), b.render(1000))


def test_instruments_have_distinct_signatures():
    clips = []
    for name in INSTRUMENTS:
        engine = InstrumentEngine(name, 8000)
        engine.update(control())
        clips.append(engine.render(1600))
    for i in range(len(clips)):
        for j in range(i):
            assert np.sqrt(np.mean((clips[i] - clips[j]) ** 2)) > 0.005


def test_memory_bound_replay_and_layering():
    engine = InstrumentEngine("gesture-memory", 8000)
    for index in range(600):
        engine.update(control(index * 10_000, centroid=[30 * np.sin(index / 20), 10, 0]))
    assert len(engine.memory) == 512
    engine.memory_command("play")
    assert not engine.memory_recording and len(engine.memory_play) == 512
    engine.memory_command("layer")
    assert engine.memory_recording
    assert np.max(np.abs(engine.render(400))) > 0
    engine.memory_command("clear")
    assert not engine.memory and not engine.memory_play


def test_irregular_replay_preserves_sample_duration():
    rows = [control(10_000), control(20_000), control(47_000)]
    audio = render_session(rows, sample_rate=8000, tail_s=0.1)
    assert audio.shape == (round((0.037 + 0.01 + 0.1) * 8000), 2)


def test_invalid_input_is_rejected_without_nan_audio():
    engine = InstrumentEngine("direct-electrode", 8000)
    engine.update(control())
    with pytest.raises(ValueError):
        engine.update(control(100, proportions=[float("nan")] * 7))
    assert np.isfinite(engine.render(200)).all()
    with pytest.raises(ValueError):
        engine.render(10000)
    with pytest.raises(ValueError):
        engine.update(control(-1))


def test_thirteen_channel_and_no_hand_control():
    engine = InstrumentEngine("direct-electrode", 8000, channels=13)
    engine.update(control(channels=13, strength=0, active=False))
    assert not engine.render(400).any()
    engine.update(control(100_000, channels=13))
    assert engine.render(400).any()


def test_render_bounds_are_checked_before_audio_work():
    from itertools import repeat

    with pytest.raises(ValueError, match="control count"):
        render_session(repeat(control()))
    with pytest.raises(ValueError, match="ten minutes"):
        render_session([control(), control(1_000_000_000), control(10_000)])
    with pytest.raises(ValueError, match="increase"):
        render_session([control(), control()])
    with pytest.raises(ValueError, match="integer timestamps"):
        render_session([control(t_us=True)])


@pytest.mark.parametrize("name", ("field-resonator", "orbital-hand", "gesture-memory"))
def test_explicit_stale_heartbeats_cannot_sustain_persistent_modes(name):
    engine = InstrumentEngine(name, 8000)
    engine.update(control())
    engine.render(800)
    engine.update(control(100_000))
    if name == "gesture-memory":
        engine.memory_command("play")
    for index in range(60):
        engine.update(control(110_000 + index * 10_000, stale=True))
        tail = engine.render(80)
    assert np.max(np.abs(tail)) < 1e-7
    assert not engine.memory_play
    assert not engine.orbit_energy.any()
    assert not engine.resonators.any()
