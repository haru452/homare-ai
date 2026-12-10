"""VRChat 用: 読み上げの声を仮想ケーブル（VB-CABLE）に流し、VRChat のマイクとして使う。

VRChat 側のマイクを「CABLE Output」にすると、相手にはキャラの声だけが届く。
"""

import threading
from collections.abc import Callable, Sequence

VB_CABLE_HELP = (
    "VRChatに声を送る仮想ケーブルが見つかりません（探した名前: {name}）。\n"
    "1. https://vb-audio.com/Cable/ から VB-CABLE をダウンロードし、管理者として実行してインストール\n"
    "2. PCを再起動\n"
    "3. VRChat の設定 → オーディオ → マイク を「CABLE Output」にする\n"
    "別の仮想ケーブルを使うときは、config.yaml の vrc.output_device を書きかえてください。"
)


# 同じ機器が音の通り道（ホストAPI）ごとに重ねて並ぶ。MME はサンプリングレートを変換してくれるので、
# VOICEVOX の 24kHz をそのまま流せる。WDM-KS は 24kHz で開けないことがあるので使わない。
HOSTAPI_ORDER = ("MME", "Windows DirectSound", "Windows WASAPI")


def find_output_device(name: str, devices: Sequence[dict], hostapi_names: Sequence[str]) -> int | None:
    """名前に name を含む出力デバイスの番号を、HOSTAPI_ORDER の順に探して返す。"""
    key = name.lower()
    found = [
        i for i, d in enumerate(devices) if d["max_output_channels"] > 0 and key in str(d["name"]).lower()
    ]
    for api in HOSTAPI_ORDER:
        for i in found:
            if hostapi_names[devices[i]["hostapi"]] == api:
                return i
    return None


def query_output_device(name: str) -> int | None:
    import sounddevice as sd  # 音声デバイスが無い環境でもテストを動かすため遅延 import

    apis = [str(h["name"]) for h in sd.query_hostapis()]
    return find_output_device(name, list(sd.query_devices()), apis)


def play_on_all(players: Sequence[Callable[[bytes], None]]) -> Callable[[bytes], None]:
    """同じ声を複数の出力先（仮想ケーブルとヘッドホン）で同時に鳴らし、全部終わるまで待つ。"""
    if len(players) == 1:
        return players[0]

    def play(wav: bytes) -> None:
        errors: list[Exception] = []

        def run(p: Callable[[bytes], None]) -> None:
            try:
                p(wav)
            except Exception as e:  # 片方が失敗しても、もう片方は最後まで鳴らす
                errors.append(e)

        threads = [threading.Thread(target=run, args=(p,), daemon=True) for p in players]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        if errors:
            raise errors[0]

    return play
