import pytest

from vtuber.lang import has_japanese


@pytest.mark.parametrize("text", ["これ見て", "Unityのエラー", "ほまれ", "カタカナ", "漢字"])
def test_japanese_text(text):
    assert has_japanese(text)


@pytest.mark.parametrize("text", ["Hey, what's up?", "RTX 5080!", "", "！？。"])
def test_not_japanese(text):
    assert not has_japanese(text)
