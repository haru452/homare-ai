"""config.yaml を読み込んで、型付きの設定オブジェクトにする。"""

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml


@dataclass(frozen=True)
class CharacterConfig:
    name: str
    persona: str
    speaker_id: int
    user_name: str = ""  # ほまれがユーザーを呼ぶ名前。空なら「きみ」


@dataclass(frozen=True)
class LlmConfig:
    host: str
    model: str
    max_history_turns: int
    num_predict: int
    keep_alive: str


@dataclass(frozen=True)
class TtsConfig:
    host: str
    speed_scale: float


@dataclass(frozen=True)
class AudioConfig:
    output_device: str | None


@dataclass(frozen=True)
class UnityConfig:
    log_path: str | None  # None = Editor.log の既定の場所


@dataclass(frozen=True)
class VoiceConfig:
    enabled: bool
    stt_model: str
    compute_type: str
    end_silence_ms: int
    min_speech_ms: int
    mute_hotkey: str
    mic: str = "pc"  # "pc" = PCのマイク、"phone" = スマホのブラウザをマイクにする
    phone_port: int = 8443
    listen_while_speaking: bool = False  # True: ほまれが話している最中も聞く（イヤホンのとき。話しかけて止められる）
    wake_word: str = ""  # 空でなければ、この名前が入った文にだけ返事する（音楽を流しているとき用）


DEFAULT_VOICE = VoiceConfig(
    enabled=False,
    stt_model="large-v3-turbo",
    compute_type="int8_float16",
    end_silence_ms=700,
    min_speech_ms=300,
    mute_hotkey="alt+v",
)


@dataclass(frozen=True)
class AvatarConfig:
    enabled: bool
    vrm_path: str | None
    width: int
    height: int
    camera: str | None = None  # 配信モードで顔を読むカメラの名前の一部。None なら最初に見つかったカメラ


DEFAULT_AVATAR = AvatarConfig(enabled=False, vrm_path=None, width=360, height=600)


@dataclass(frozen=True)
class LookConfig:
    enabled: bool
    interval_sec: int
    quiet_after_sec: int


DEFAULT_LOOK = LookConfig(enabled=False, interval_sec=60, quiet_after_sec=20)


@dataclass(frozen=True)
class VrcConfig:
    output_device: str  # VRChat のマイクにつなぐ仮想ケーブルの名前の一部
    monitor: bool  # 自分のヘッドホンにも同じ声を流すか


DEFAULT_VRC = VrcConfig(output_device="CABLE Input", monitor=True)


@dataclass(frozen=True)
class EnglishConfig:
    """英語モード（--lang en）のときの設定。"""

    name: str  # 英語のときの名前
    voice: str  # Kokoro の話者（af_heart など）
    speed: float
    model_dir: str  # Kokoro のモデルを置くフォルダ（config.yaml から見た場所）


DEFAULT_ENGLISH = EnglishConfig(name="Homare", voice="af_heart", speed=1.0, model_dir="models/kokoro")


@dataclass(frozen=True)
class Config:
    character: CharacterConfig
    llm: LlmConfig
    tts: TtsConfig
    audio: AudioConfig
    unity: UnityConfig = UnityConfig(log_path=None)
    voice: VoiceConfig = DEFAULT_VOICE
    avatar: AvatarConfig = DEFAULT_AVATAR
    look: LookConfig = DEFAULT_LOOK
    vrc: VrcConfig = DEFAULT_VRC
    english: EnglishConfig = DEFAULT_ENGLISH
    language: str = "ja"  # 起動したときの言葉。"ja" = 日本語、"en" = 英語（--lang で上書き）


def _ipv4_localhost(url: str) -> str:
    """localhost → 127.0.0.1。Windows では localhost がまず IPv6 を試すため、つなぐたびに約2秒待たされる。"""
    return url.replace("://localhost", "://127.0.0.1", 1)


def _get(data: dict[str, Any], dotted: str) -> Any:
    node: Any = data
    for key in dotted.split("."):
        if not isinstance(node, dict) or key not in node:
            raise ValueError(f"config.yaml に {dotted} がありません")
        node = node[key]
    return node


def load_config(path: Path) -> Config:
    try:
        with open(path, encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
    except FileNotFoundError as e:
        raise ValueError(f"設定ファイル {path} が見つかりません") from e
    except yaml.YAMLError as e:
        raise ValueError(f"設定ファイル {path} が読めません（書き方の誤り）: {e}") from e
    return Config(
        character=CharacterConfig(
            name=str(_get(data, "character.name")),
            persona=str(_get(data, "character.persona")),
            speaker_id=int(_get(data, "character.speaker_id")),
            user_name=str((data.get("character") or {}).get("user_name") or ""),
        ),
        llm=LlmConfig(
            host=_ipv4_localhost(str(_get(data, "llm.host"))),
            model=str(_get(data, "llm.model")),
            max_history_turns=int(_get(data, "llm.max_history_turns")),
            num_predict=int(_get(data, "llm.num_predict")),
            keep_alive=str(_get(data, "llm.keep_alive")),
        ),
        tts=TtsConfig(
            host=_ipv4_localhost(str(_get(data, "tts.host"))),
            speed_scale=float(_get(data, "tts.speed_scale")),
        ),
        audio=AudioConfig(output_device=_get(data, "audio.output_device")),
        unity=UnityConfig(log_path=(data.get("unity") or {}).get("log_path")),
        voice=_load_voice(data.get("voice") or {}),
        avatar=_load_avatar(data.get("avatar") or {}, Path(path).parent),
        look=_load_look(data.get("look") or {}),
        vrc=_load_vrc(data.get("vrc") or {}),
        english=_load_english(data.get("english") or {}, Path(path).parent),
        language=language_code(data.get("language", "ja")),
    )


def language_code(value: Any) -> str:
    code = str(value or "ja").lower()
    if code not in ("ja", "en"):
        raise ValueError(f"config.yaml の language は ja か en にしてください（今: {value}）")
    return code


def _load_english(e: dict[str, Any], base: Path) -> EnglishConfig:
    d = DEFAULT_ENGLISH
    return EnglishConfig(
        name=str(e.get("name") or d.name),
        voice=str(e.get("voice") or d.voice),
        speed=float(e.get("speed", d.speed)),
        model_dir=str(base / (e.get("model_dir") or d.model_dir)),
    )


def _load_vrc(v: dict[str, Any]) -> VrcConfig:
    d = DEFAULT_VRC
    return VrcConfig(
        output_device=str(v.get("output_device") or d.output_device),
        monitor=bool(v.get("monitor", d.monitor)),
    )


def _load_look(v: dict[str, Any]) -> LookConfig:
    d = DEFAULT_LOOK
    return LookConfig(
        enabled=bool(v.get("enabled", d.enabled)),
        interval_sec=int(v.get("interval_sec", d.interval_sec)),
        quiet_after_sec=int(v.get("quiet_after_sec", d.quiet_after_sec)),
    )


def _load_avatar(a: dict[str, Any], base: Path) -> AvatarConfig:
    """vrm_path が相対パスなら、config.yaml のあるフォルダから数える。"""
    d = DEFAULT_AVATAR
    path = a.get("vrm_path", d.vrm_path)
    return AvatarConfig(
        enabled=bool(a.get("enabled", d.enabled)),
        vrm_path=str(base / path) if path else None,
        width=int(a.get("width", d.width)),
        height=int(a.get("height", d.height)),
        camera=str(a["camera"]) if a.get("camera") else None,
    )


def _load_voice(v: dict[str, Any]) -> VoiceConfig:
    d = DEFAULT_VOICE
    return VoiceConfig(
        enabled=bool(v.get("enabled", d.enabled)),
        stt_model=str(v.get("stt_model", d.stt_model)),
        compute_type=str(v.get("compute_type", d.compute_type)),
        end_silence_ms=int(v.get("end_silence_ms", d.end_silence_ms)),
        min_speech_ms=int(v.get("min_speech_ms", d.min_speech_ms)),
        mute_hotkey=str(v.get("mute_hotkey", d.mute_hotkey)),
        mic=_mic_kind(v.get("mic", d.mic)),
        phone_port=int(v.get("phone_port", d.phone_port)),
        listen_while_speaking=bool(v.get("listen_while_speaking", d.listen_while_speaking)),
        wake_word=str(v.get("wake_word") or ""),
    )


def _mic_kind(value: Any) -> str:
    kind = str(value or "pc").lower()
    if kind not in ("pc", "phone"):
        raise ValueError(f"config.yaml の voice.mic は pc か phone にしてください（今: {value}）")
    return kind
