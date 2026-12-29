import json
import struct

import pytest

from vtuber.assistant import Assistant
from vtuber.wardrobe import Outfit, outfit_request, read_wardrobe

OUTFITS = [
    Outfit("いつもの服", ("いつもの服", "いつもの")),
    Outfit("袴", ("袴", "着物", "hakama")),
    Outfit("パイロット", ("パイロット", "pilot")),
    Outfit("地雷系", ("地雷系", "地雷")),
]


def write_vrm(path, data):
    body = json.dumps(data, ensure_ascii=False).encode()
    body += b" " * (-len(body) % 4)
    path.write_bytes(struct.pack("<4sIIII", b"glTF", 2, 20 + len(body), len(body), 0x4E4F534A) + body)
    return str(path)


def test_read_wardrobe(tmp_path):
    vrm = write_vrm(tmp_path / "a.vrm", {"extras": {"wardrobe": {"outfits": [{"name": "袴", "words": ["Hakama"], "show": []}]}}})
    assert read_wardrobe(vrm) == [Outfit("袴", ("袴", "hakama"))]


def test_no_wardrobe(tmp_path):
    assert read_wardrobe(write_vrm(tmp_path / "a.vrm", {"asset": {}})) == []
    (tmp_path / "b.vrm").write_bytes(b"broken")
    assert read_wardrobe(str(tmp_path / "b.vrm")) == []
    assert read_wardrobe(str(tmp_path / "none.vrm")) == []
    assert read_wardrobe(None) == []


@pytest.mark.parametrize(
    "text,name",
    [
        ("袴に着替えて", "袴"),
        ("ほまれ、着物着てみて！", "袴"),
        ("パイロットの服を着て", "パイロット"),
        ("地雷系にして", "地雷系"),
        ("地雷系の服着てほしいな", "地雷系"),
        ("いつもの服に戻って", "いつもの服"),
        ("Can you change into your pilot outfit?", "パイロット"),
        ("着替えて", "袴"),
        ("ほかの服に着替えて。", "袴"),
        ("change your outfit", "袴"),
    ],
)
def test_request(text, name):
    assert outfit_request(text, OUTFITS, "いつもの服").name == name


@pytest.mark.parametrize(
    "text",
    ["さっき着替えてきた", "袴を着てる人がいる", "着替えてくるね", "いつもの感じで話して", "パイロットって大変？", "地雷を踏んだ", "この服どう？"],
)
def test_not_request(text):
    assert outfit_request(text, OUTFITS, "いつもの服") is None


def test_next_wraps_around():
    assert outfit_request("着替えて", OUTFITS, "地雷系").name == "いつもの服"


def test_assistant_changes(tmp_path):
    worn = []
    a = Assistant(None, None, tmp_path / "log", lambda line: None, outfits=OUTFITS, on_outfit=worn.append)
    assert list(a.respond("袴に着替えて")) == ["じゃーん、袴に着替えたよ！"]
    assert list(a.respond("袴に着替えて")) == ["もう着てるよ。"]
    assert list(a.respond("いつもの服に戻って")) == ["じゃーん、いつもの服に着替えたよ！"]
    assert worn == ["袴", "いつもの服"]
