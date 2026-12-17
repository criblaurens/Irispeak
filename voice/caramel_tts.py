"""The mouth: Caramel-2 streaming text-to-speech, conditioned for speech.

CaramelEngine.stream() in caramel.py hardcodes seed 697, 7 steps, tone "normal" and
bypasses the mastering pass that generate() applies. This module gives us a stream
that honours the tone, then adds a simple loudness + soft-limiter stage so streamed
audio sits near the mastered level without clipping.
"""

from __future__ import annotations

import math
import os
import sys
from pathlib import Path
from typing import Iterator

import numpy as np
from scipy import signal as _signal

CARAMEL_ROOT = Path(os.environ.get("CARAMEL_ROOT", Path.home() / "Documents" / "caramel-2"))
if str(CARAMEL_ROOT) not in sys.path:
    sys.path.insert(0, str(CARAMEL_ROOT))

SAMPLE_RATE = 48000


def _presence_coeffs(rate: int = SAMPLE_RATE):
    """Caramel's +1 dB presence biquad at 2.7 kHz (Q 0.8), copied from caramel.py."""
    w = 2.0 * math.pi * 2700.0 / rate
    a = 10.0 ** (1.0 / 40.0)
    alpha = math.sin(w) / 1.6
    mid = -2.0 * math.cos(w)
    return ([1.0 + alpha * a, mid, 1.0 - alpha * a],
            [1.0 + alpha / a, mid, 1.0 - alpha / a])


class Master:
    """Streaming version of Caramel's _master_audio.

    generate() runs a 72 Hz highpass, a +1 dB presence lift, Opus VOIP conditioning and
    -16 LUFS normalisation over the whole file. Streaming cannot do that per file, so
    this keeps the two stateful filters across chunks, steers gain ONLY from speech
    chunks (a quiet chunk keeps the previous gain, so noise is never amplified), and
    uses a soft-knee limiter that is linear below the ceiling instead of a global tanh.
    """

    def __init__(self, rate: int = SAMPLE_RATE, target_rms: float = 0.17,
                 knee: float = 0.78, ceiling: float = 0.93):
        self.rate = rate
        self.target_rms = target_rms
        self.knee = knee
        self.ceiling = ceiling
        self.hp_sos = _signal.butter(2, 72, btype="highpass", fs=rate, output="sos")
        self.hp_zi = np.zeros((self.hp_sos.shape[0], 2), dtype=np.float64)
        self.pb, self.pa = _presence_coeffs(rate)
        self.p_zi = np.zeros(2, dtype=np.float64)
        self.gain = 2.0
        self.speech_energy = 0.0
        self.speech_samples = 0

    def process(self, raw: np.ndarray) -> np.ndarray:
        x = np.asarray(raw, dtype=np.float64)
        if x.size == 0:
            return x.astype(np.float32)
        y, self.hp_zi = _signal.sosfilt(self.hp_sos, x, zi=self.hp_zi)
        y, self.p_zi = _signal.lfilter(self.pb, self.pa, y, zi=self.p_zi)
        rms = float(np.sqrt(np.mean(y * y)) + 1e-12)
        # Only speech-bearing chunks feed the loudness estimate. A quiet chunk keeps the
        # gain it has, so hiss and room tone between words are never amplified.
        if rms > 0.008:  # -42 dBFS
            self.speech_energy += float(np.sum(y * y))
            self.speech_samples += y.size
            rms_all = math.sqrt(self.speech_energy / self.speech_samples)
            self.gain = float(np.clip(self.target_rms / rms_all, 1.0, 6.0))
        y = y * self.gain
        k, c = self.knee, self.ceiling
        a = np.abs(y)
        over = a > k
        if np.any(over):
            # linear below the knee, smoothly approaching the ceiling above it
            y[over] = np.sign(y[over]) * (k + (c - k) * np.tanh((a[over] - k) / (c - k)))
        return y.astype(np.float32)


def prompt_for(text: str, tone: str = "normal", with_tone: bool = False) -> str:
    """The exact text string Caramel tokenises: `(style description)text`, as caramel.py --tone builds it.

    Only the six native tones are allowed and only one tone is ever used for the whole request.
    Any other tone falls back to normal, which is plain text with no marker. with_tone=False strips
    the emotion marker entirely.
    """
    if not with_tone:
        return text               # raw output into Caramel: plain text, no marker
    t = safe_tone(tone)          # opt-in only: exactly one of the six native tones
    if t == "normal":
        return text
    from caramel import STYLES
    desc = STYLES[t]
    return f"({desc}){text}"


CARAMEL_TONES = ("normal", "thinking", "happy", "excited", "serious", "shout")


def safe_tone(tone: str) -> str:
    """Caramel only has these six tones. Anything else falls back to normal, never an error."""
    return tone if tone in CARAMEL_TONES else "normal"


def tone_for(mood_core: str, mood_word: str = "", mood_shift: str = "steady") -> str:
    """Map IrisesWeb's feeling (wheel core + word + shift) to a Caramel-2 delivery tone."""
    word = (mood_word or "").lower()
    if mood_core == "joyful":
        if mood_shift == "lifted" or word in {
            "excited", "energetic", "playful", "amused", "daring", "delightful",
            "stimulating", "fascinating",
        }:
            return "excited"
        return "happy"
    if mood_core == "powerful":
        return "happy" if word in {"cheerful", "satisfied", "delighted", "proud"} else "normal"
    if mood_core == "peaceful":
        return "thinking" if word in {"thoughtful", "pensive", "curious", "tender"} else "normal"
    if mood_core == "sad":
        return "serious"
    if mood_core == "scared":
        return "serious" if word in {"anxious", "overwhelmed", "helpless", "insecure"} else "thinking"
    if mood_core == "mad":
        return "serious"
    return "normal"


class Voice:
    """One CaramelEngine, streaming audio with a tone and a loudness stage."""

    def __init__(self, voice: str = "caramel-2-female", steps: int = 10,
                 schedule: str = "cosine125_180", target_rms: float = 0.17,
                 tone_prefix: bool = False):
        from caramel import CaramelEngine  # lazy, slow
        self.engine = CaramelEngine()
        self.voice = voice
        self.steps = steps
        self.schedule = schedule
        self.target_rms = target_rms
        # raw text into Caramel by default; True opts into one native tone marker
        self.tone_prefix = tone_prefix

    def stream(self, text: str, tone: str = "normal", voice: str | None = None,
               seed: int = 697) -> Iterator[np.ndarray]:
        import mlx.core as mx
        tone = safe_tone(tone)
        engine = self.engine
        state: dict = {}
        pending: list = []
        master = Master(SAMPLE_RATE, self.target_rms)

        style = safe_tone(tone) if self.tone_prefix else "normal"
        for patch in engine._patches(text, voice or self.voice, seed, self.steps, style, self.schedule):
            pending.append(patch)
            if len(pending) == 2:           # two patches are ~320 ms of audio
                chunk = engine.vocoder.decode(mx.concatenate(pending, axis=1), state)
                pending.clear()
                yield master.process(chunk)
        if pending:
            chunk = engine.vocoder.decode(pending[0], state)
            yield master.process(chunk)
        mx.clear_cache()

    def collect(self, text: str, tone: str = "normal", voice: str | None = None,
                seed: int = 697) -> np.ndarray:
        chunks = list(self.stream(text, tone=tone, voice=voice, seed=seed))
        return np.concatenate(chunks) if chunks else np.zeros(0, dtype=np.float32)

    def to_wav(self, text: str, out_path: str | Path, tone: str = "normal",
               voice: str | None = None, seed: int = 697) -> Path:
        import soundfile as sf
        audio = self.collect(text, tone=tone, voice=voice, seed=seed)
        out_path = Path(out_path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        sf.write(str(out_path), audio, SAMPLE_RATE, subtype="PCM_24")
        return out_path


def load_wav(path: str | Path) -> np.ndarray:
    """Read a 48 kHz mono wav as float32, whatever its subtype."""
    import soundfile as sf
    audio, sr = sf.read(str(path), dtype="float32", always_2d=False)
    if audio.ndim > 1:
        audio = audio.mean(axis=1)
    if sr != SAMPLE_RATE:
        from scipy.signal import resample_poly
        from math import gcd
        g = gcd(SAMPLE_RATE, sr)
        audio = resample_poly(audio, SAMPLE_RATE // g, sr // g).astype(np.float32)
    return audio.astype(np.float32)
