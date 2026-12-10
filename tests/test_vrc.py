import pytest

from vtuber.vrc import find_output_device, play_on_all

DEVICES = [
    {"name": "マイク (Realtek)", "max_output_channels": 0, "hostapi": 0},
    {"name": "CABLE Input (VB-Audio Virtual C", "max_output_channels": 2, "hostapi": 0},
    {"name": "CABLE Output (VB-Audio Virtual Cable)", "max_output_channels": 0, "hostapi": 0},
    {"name": "CABLE Input (VB-Audio Virtual Cable)", "max_output_channels": 2, "hostapi": 2},
    {"name": "CABLE Input (VB-Audio Virtual Cable)", "max_output_channels": 2, "hostapi": 3},
]
APIS = ["MME", "Windows DirectSound", "Windows WASAPI", "Windows WDM-KS"]


def test_find_output_device_prefers_mme():
    assert find_output_device("CABLE Input", DEVICES, APIS) == 1


def test_find_output_device_ignores_case_and_inputs():
    assert find_output_device("cable output", DEVICES, APIS) is None


def test_find_output_device_falls_back_to_other_hostapi():
    assert find_output_device("CABLE Input", DEVICES[3:], APIS) == 0


def test_find_output_device_skips_wdm_ks():
    assert find_output_device("CABLE Input", DEVICES[4:], APIS) is None


def test_find_output_device_missing():
    assert find_output_device("Voicemeeter", DEVICES, APIS) is None


def test_play_on_all_plays_every_output():
    a, b = [], []
    play_on_all([a.append, b.append])(b"wav")
    assert a == [b"wav"] and b == [b"wav"]


def test_play_on_all_finishes_other_output_then_raises():
    played = []

    def broken(_wav):
        raise OSError("抜けた")

    with pytest.raises(OSError):
        play_on_all([broken, played.append])(b"wav")
    assert played == [b"wav"]
