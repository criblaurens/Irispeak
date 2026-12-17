"""One-time: pre-render the little sounds Nora makes while she is thinking.

Run:  .venv/bin/python voice/make_backchannels.py
Writes assets/backchannels/<name>.wav (48 kHz mono, mastered by Caramel's generate()).
"""
from pathlib import Path
import sys
import numpy as np
import soundfile as sf

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / ".venv"))
sys.path.insert(0, str(Path.home() / "Documents" / "caramel-2"))

from caramel import CaramelEngine, SAMPLE_RATE  # noqa: E402

OUT = ROOT / "assets" / "backchannels"
OUT.mkdir(parents=True, exist_ok=True)

LINES = [
    ("yeah", "yeah?", "normal"),
    ("right", "right", "normal"),
    ("really", "really?", "happy"),
    ("okay", "okay", "normal"),
    ("oh_wow", "oh wow", "happy"),
]


def trim(audio: np.ndarray, sr: int) -> np.ndarray:
    peak = float(np.max(np.abs(audio)) + 1e-9)
    idx = np.where(np.abs(audio) > peak * 0.02)[0]
    if idx.size == 0:
        return audio
    a = max(0, idx[0] - int(0.03 * sr))
    b = min(len(audio), idx[-1] + int(0.10 * sr))
    out = audio[a:b].copy()
    n = min(len(out), int(0.01 * sr))
    if n > 1:
        ramp = np.linspace(0.0, 1.0, n, dtype=np.float32)
        out[:n] *= ramp
        out[-n:] *= ramp[::-1]
    return out


def main():
    engine = CaramelEngine()
    for i, (name, text, tone) in enumerate(LINES):
        tmp = OUT / f"{name}.wav"
        path, dur, took = engine.generate(text, voice="caramel-2-female", style=tone,
                                          seed=697 + i, best_of=2, output=tmp)
        a, sr = sf.read(str(path), dtype="float32")
        a = trim(a, sr)
        sf.write(str(path), a, sr, subtype="PCM_24")
        print(f"{name:8s} {text:10s} {tone:8s} {len(a)/sr:4.2f}s -> {path.name}", flush=True)


if __name__ == "__main__":
    main()
