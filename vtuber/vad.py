"""faster-whisper に同梱の silero-vad（ONNX）で、32msごとに「話し声らしさ」を出す。"""

import os

import numpy as np

FRAME_SAMPLES = 512
SAMPLE_RATE = 16000
CONTEXT_SAMPLES = 64  # silero-vad v6 は直前フレームの末尾64サンプルを一緒に受け取る


def _model_path() -> str:
    from faster_whisper.utils import get_assets_path

    return os.path.join(get_assets_path(), "silero_vad_v6.onnx")


class SileroVad:
    def __init__(self):
        import onnxruntime as ort

        opts = ort.SessionOptions()
        opts.inter_op_num_threads = 1
        opts.intra_op_num_threads = 1
        self.session = ort.InferenceSession(_model_path(), sess_options=opts, providers=["CPUExecutionProvider"])
        self.reset()

    def reset(self) -> None:
        self.h = np.zeros((1, 1, 128), np.float32)
        self.c = np.zeros((1, 1, 128), np.float32)
        self.context = np.zeros(CONTEXT_SAMPLES, np.float32)

    def prob(self, frame: np.ndarray) -> float:
        if frame.shape != (FRAME_SAMPLES,):
            raise ValueError(f"フレームは {FRAME_SAMPLES} サンプルである必要があります: {frame.shape}")
        frame = frame.astype(np.float32, copy=False)
        x = np.concatenate([self.context, frame])[None, :]
        out, self.h, self.c = self.session.run(None, {"input": x, "h": self.h, "c": self.c})
        self.context = frame[-CONTEXT_SAMPLES:]
        return float(np.asarray(out).reshape(-1)[0])
