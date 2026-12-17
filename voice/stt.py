"""Ears: transcribe a 16 kHz utterance with mlx-whisper, offline."""

from __future__ import annotations

import numpy as np
import mlx_whisper

SR = 16000
REPOS = {
    "tiny": "mlx-community/whisper-tiny-mlx",
    "base": "mlx-community/whisper-base-mlx",
    "small": "mlx-community/whisper-small-mlx",
}


class Stt:
    def __init__(self, size: str = "base", repo: str | None = None):
        self.repo = repo or REPOS.get(size, REPOS["base"])
        # warm the model so the first real utterance is not slower
        self.transcribe(np.zeros(int(0.4 * SR), dtype=np.float32))

    def transcribe(self, audio: np.ndarray, sr: int = SR) -> str:
        a = np.asarray(audio, dtype=np.float32).flatten()
        if sr != SR:
            from math import gcd
            from scipy.signal import resample_poly
            g = gcd(SR, sr)
            a = resample_poly(a, SR // g, sr // g).astype(np.float32)
        r = float(np.sqrt(np.mean(a * a)) + 1e-12)
        if r < 2e-4:
            return ""
        # whisper is trained around ordinary speech levels; the mic here is quiet
        a = a * (0.06 / r)
        a = np.clip(a, -1.0, 1.0)
        res = mlx_whisper.transcribe(
            a, path_or_hf_repo=self.repo, language="en",
            condition_on_previous_text=False, temperature=0.0,
        )
        return " ".join(res.get("text", "").split())
