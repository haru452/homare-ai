import shutil
from pathlib import Path

import pytest

from vtuber.config import load_config

ROOT_CONFIG = Path(__file__).resolve().parent.parent / "config.yaml"


def test_load_config_reads_all_sections(tmp_path):
    path = tmp_path / "config.yaml"
    shutil.copy(ROOT_CONFIG, path)
    cfg = load_config(path)
    assert cfg.character.name == "ほまれ"
    assert cfg.character.speaker_id == 14
    assert "話し相手" in cfg.character.persona
    assert cfg.llm.host == "http://127.0.0.1:11434"
    assert cfg.llm.model == "gemma3:12b"
    assert cfg.llm.max_history_turns == 10
    assert cfg.llm.num_predict == 200
    assert cfg.llm.keep_alive == "30m"
    assert cfg.tts.host == "http://127.0.0.1:50021"
    assert cfg.tts.speed_scale == 1.1
    assert cfg.audio.output_device is None


def test_load_config_missing_key_raises_value_error(tmp_path):
    text = ROOT_CONFIG.read_text(encoding="utf-8")
    text = "\n".join(l for l in text.splitlines() if "speaker_id" not in l)
    path = tmp_path / "config.yaml"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(ValueError, match="character.speaker_id"):
        load_config(path)


def test_load_config_missing_file_raises_value_error(tmp_path):
    with pytest.raises(ValueError, match="見つかりません"):
        load_config(tmp_path / "nope.yaml")


def test_load_config_broken_yaml_raises_value_error(tmp_path):
    path = tmp_path / "config.yaml"
    path.write_text("character: [unclosed", encoding="utf-8")
    with pytest.raises(ValueError, match="読めません"):
        load_config(path)


def test_load_config_reads_unity_log_path(tmp_path):
    text = ROOT_CONFIG.read_text(encoding="utf-8")
    text = text.replace("log_path: null", 'log_path: "D:/x/Player.log"')
    path = tmp_path / "config.yaml"
    path.write_text(text, encoding="utf-8")
    assert load_config(path).unity.log_path == "D:/x/Player.log"


def test_load_config_without_unity_section(tmp_path):
    text = ROOT_CONFIG.read_text(encoding="utf-8").split("unity:")[0]
    path = tmp_path / "config.yaml"
    path.write_text(text, encoding="utf-8")
    assert load_config(path).unity.log_path is None


def test_load_config_reads_voice_section(tmp_path):
    path = tmp_path / "config.yaml"
    shutil.copy(ROOT_CONFIG, path)
    v = load_config(path).voice
    assert v.enabled is True
    assert v.stt_model == "large-v3-turbo"
    assert v.compute_type == "int8_float16"
    assert v.end_silence_ms == 700
    assert v.min_speech_ms == 300
    assert v.mute_hotkey == "alt+v"


def test_load_config_without_voice_section_uses_defaults(tmp_path):
    text = ROOT_CONFIG.read_text(encoding="utf-8").split("voice:")[0]
    path = tmp_path / "config.yaml"
    path.write_text(text, encoding="utf-8")
    v = load_config(path).voice
    assert v.enabled is False
    assert v.mute_hotkey == "alt+v"


def test_load_config_reads_avatar_section(tmp_path):
    path = tmp_path / "config.yaml"
    shutil.copy(ROOT_CONFIG, path)
    a = load_config(path).avatar
    assert a.enabled is True
    assert a.vrm_path == str(tmp_path / "avatar" / "vrm" / "model.vrm")
    assert (a.width, a.height) == (270, 450)
    assert a.camera is None


def test_load_config_without_avatar_section(tmp_path):
    text = ROOT_CONFIG.read_text(encoding="utf-8").split("avatar:")[0]
    path = tmp_path / "config.yaml"
    path.write_text(text, encoding="utf-8")
    a = load_config(path).avatar
    assert a.enabled is False and a.vrm_path is None


def test_load_config_reads_look_section(tmp_path):
    path = tmp_path / "config.yaml"
    shutil.copy(ROOT_CONFIG, path)
    look = load_config(path).look
    assert (look.enabled, look.interval_sec, look.quiet_after_sec) == (True, 60, 20)


def test_load_config_without_look_section(tmp_path):
    text = ROOT_CONFIG.read_text(encoding="utf-8").split("look:")[0]
    path = tmp_path / "config.yaml"
    path.write_text(text, encoding="utf-8")
    assert load_config(path).look.enabled is False


def test_load_config_turns_localhost_into_ipv4(tmp_path):
    # Windows では localhost がまず IPv6 を試し、つなぐたびに約2秒待たされるため
    text = ROOT_CONFIG.read_text(encoding="utf-8").replace("127.0.0.1", "localhost")
    path = tmp_path / "config.yaml"
    path.write_text(text, encoding="utf-8")
    cfg = load_config(path)
    assert cfg.llm.host == "http://127.0.0.1:11434"
    assert cfg.tts.host == "http://127.0.0.1:50021"


def test_load_config_reads_vrc_section(tmp_path):
    path = tmp_path / "config.yaml"
    path.write_text(ROOT_CONFIG.read_text(encoding="utf-8"), encoding="utf-8")
    vrc = load_config(path).vrc
    assert (vrc.output_device, vrc.monitor) == ("CABLE Input", True)


def test_load_config_without_vrc_section(tmp_path):
    text = ROOT_CONFIG.read_text(encoding="utf-8").split("vrc:")[0]
    path = tmp_path / "config.yaml"
    path.write_text(text, encoding="utf-8")
    vrc = load_config(path).vrc
    assert (vrc.output_device, vrc.monitor) == ("CABLE Input", True)


def test_avatar_vrm_path_absolute_is_kept(tmp_path):
    path = tmp_path / "config.yaml"
    text = ROOT_CONFIG.read_text(encoding="utf-8").replace("avatar/vrm/model.vrm", "D:/models/a.vrm")
    path.write_text(text, encoding="utf-8")
    assert load_config(path).avatar.vrm_path == str(Path("D:/models/a.vrm"))


def test_voice_mic_defaults_to_pc_and_accepts_phone(tmp_path):
    text = ROOT_CONFIG.read_text(encoding="utf-8")
    path = tmp_path / "config.yaml"
    path.write_text(text, encoding="utf-8")
    cfg = load_config(path)
    assert cfg.voice.mic == "pc"
    assert cfg.voice.phone_port == 8443
    path.write_text(text.replace("mic: pc", "mic: phone"), encoding="utf-8")
    assert load_config(path).voice.mic == "phone"


def test_voice_mic_rejects_unknown_value(tmp_path):
    path = tmp_path / "config.yaml"
    path.write_text(ROOT_CONFIG.read_text(encoding="utf-8").replace("mic: pc", "mic: tablet"), encoding="utf-8")
    with pytest.raises(ValueError, match="voice.mic"):
        load_config(path)


def test_voice_wake_word_default_empty_and_loaded():
    from vtuber.config import _load_voice

    assert _load_voice({}).wake_word == ""
    assert _load_voice({"wake_word": "ほまれ"}).wake_word == "ほまれ"


def test_voice_listen_while_speaking_default_off():
    from vtuber.config import _load_voice

    assert _load_voice({}).listen_while_speaking is False
    assert _load_voice({"listen_while_speaking": True}).listen_while_speaking is True


def test_character_user_name_default_empty():
    from vtuber.config import CharacterConfig

    assert CharacterConfig("ほまれ", "p", 14).user_name == ""


def test_load_config_reads_english_section(tmp_path):
    path = tmp_path / "config.yaml"
    shutil.copy(ROOT_CONFIG, path)
    cfg = load_config(path)
    e = cfg.english
    assert (e.name, e.voice, e.speed) == ("Homare", "af_heart", 1.0)
    assert Path(e.model_dir) == tmp_path / "models" / "kokoro"  # config.yaml から見た場所
    assert cfg.language == "ja"  # 何も付けずに起動したら日本語


def test_load_config_without_language_is_japanese(tmp_path):
    text = ROOT_CONFIG.read_text(encoding="utf-8").replace("language: ja", "", 1)
    path = tmp_path / "config.yaml"
    path.write_text(text, encoding="utf-8")
    assert load_config(path).language == "ja"


def test_load_config_rejects_unknown_language(tmp_path):
    text = ROOT_CONFIG.read_text(encoding="utf-8").replace("language: ja", "language: fr", 1)
    path = tmp_path / "config.yaml"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(ValueError, match="language"):
        load_config(path)
