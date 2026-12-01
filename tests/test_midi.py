import struct
import pytest

from spatialcap.midi import MPEController, MidiEvent, write_midi


def voice(t, identity="left", note=60.0, pressure=0.7):
    return {"t_us": t, "active": True, "voices": [{"id": identity, "note": note, "pressure": pressure, "timbre": 0.4}]}


def test_mpe_configuration_and_expression_precedes_note():
    controller = MPEController(member_channels=(1, 2))
    events = controller.update(voice(0, note=60.5))
    data = [e.data for e in events]
    assert (0xB0, 100, 6) in data and (0xB0, 6, 2) in data
    assert (0xB1, 6, 48) in data and (0xB2, 6, 48) in data
    on = next(i for i, d in enumerate(data) if d[0] == 0x91)
    assert any(d[0] == 0xE1 for d in data[:on])
    assert any(d[0] == 0xD1 for d in data[:on])
    assert all(0 <= b <= 127 for e in events for b in e.data[1:])


def test_coalesce_keeps_latest_and_release_bypasses_throttle():
    controller = MPEController(rate_hz=50)
    controller.update(voice(0))
    assert controller.update(voice(1000, pressure=0.1)) == []
    assert controller.update(voice(2000, pressure=0.9)) == []
    assert any(e.data == (0xD1, 114) for e in controller.tick(20_000))
    off = controller.update({"t_us": 20_001, "active": False})
    assert any(e.data[0] == 0x81 for e in off)
    assert not controller.voices


def test_member_reuse_has_note_off_before_note_on():
    controller = MPEController(member_channels=(1,))
    controller.update(voice(0, identity="a"))
    events = controller.update(voice(20_000, identity="b", note=72))
    off = next(i for i, e in enumerate(events) if e.data[0] == 0x81)
    on = next(i for i, e in enumerate(events) if e.data[0] == 0x91)
    assert off < on
    assert len(controller.voices) == 1


def test_stale_timeout_and_reconnect_never_replay_old_notes():
    controller = MPEController(stale_us=100_000)
    controller.update(voice(0))
    assert any(e.data[0] == 0x81 for e in controller.tick(100_000))
    assert controller.stale_releases == 1 and not controller.voices
    assert controller.tick(200_000) == []
    assert not any(e.data[0] & 0xF0 == 0x90 for e in controller.reconnect(200_001))


def test_reconfiguring_a_zone_clears_local_voice_lifecycle():
    controller = MPEController()
    controller.update(voice(0))
    events = controller.configure(10_000)
    assert any(e.data[0] == 0x81 for e in events)
    assert not controller.voices
    events = controller.update(voice(20_000))
    assert any(e.data[0] == 0x91 for e in events)


def test_vector_has_no_position_dependency_and_bounded_channels():
    controller = MPEController(member_channels=(1, 2, 3))
    events = controller.update({"t_us": 0, "active": True, "strength": 1000, "proportions": [1 / 13] * 13})
    assert sum(e.data[0] & 0xF0 == 0x90 for e in events) == 3
    assert len(controller.voices) == 3


def test_invalid_controls_cannot_poison_active_voices():
    controller = MPEController()
    controller.update(voice(0))
    with pytest.raises(ValueError):
        controller.update(voice(1, note=float("nan")))
    assert len(controller.voices) == 1
    assert controller.tick(250_000)
    with pytest.raises(ValueError):
        controller.tick(100)


def test_usb_packets_and_smf(tmp_path):
    assert MidiEvent(0, (0x91, 60, 100)).usb_packet() == bytes([9, 0x91, 60, 100])
    assert MidiEvent(0, (0xD1, 60)).usb_packet(2) == bytes([0x2D, 0xD1, 60, 0])
    path = tmp_path / "take.mid"
    write_midi(path, [MidiEvent(0, (0x91, 60, 100)), MidiEvent(1_000_000, (0x81, 60, 0))])
    blob = path.read_bytes()
    assert blob[:4] == b"MThd" and blob[14:18] == b"MTrk"
    assert struct.unpack(">I", blob[18:22])[0] == len(blob) - 22
    assert blob.endswith(b"\x00\xff\x2f\x00")
    with pytest.raises(FileExistsError):
        write_midi(path, [])
    with pytest.raises(ValueError):
        MidiEvent(0, (0x90, 128, 2))


def test_channel_and_rate_guards():
    for channels in ((0,), (2, 3), (1, 3), ()):
        with pytest.raises(ValueError):
            MPEController(member_channels=channels)
    with pytest.raises(ValueError):
        MPEController(rate_hz=1000)
