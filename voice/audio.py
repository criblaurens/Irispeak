"""Ears and speakers: microphone capture, VAD segmentation, barge-in, playback."""

from __future__ import annotations

import queue
import threading
import time
from collections import deque

import numpy as np
import sounddevice as sd
import webrtcvad

SR_IN = 16000
SR_OUT = 48000
FRAME_MS = 30
FRAME_LEN = SR_IN * FRAME_MS // 1000  # 480 samples


def rms(x: np.ndarray) -> float:
    return float(np.sqrt(np.mean(np.square(x, dtype=np.float64))) + 1e-12)


def db(x: float) -> float:
    return 20.0 * np.log10(max(x, 1e-9))


class Mic:
    """16 kHz mono input stream. Frames land in a small queue for the main loop."""

    def __init__(self, device=None):
        self.q: queue.Queue[np.ndarray] = queue.Queue(maxsize=600)
        self.stream = sd.InputStream(
            samplerate=SR_IN, channels=1, dtype="float32", blocksize=FRAME_LEN,
            device=device, callback=self._cb,
        )

    def _cb(self, indata, frames, time_info, status):
        try:
            self.q.put_nowait(indata[:, 0].copy())
        except queue.Full:
            pass

    def start(self):
        self.stream.start()

    def stop(self):
        try:
            self.stream.stop()
            self.stream.close()
        except Exception:
            pass

    def pause(self):
        """Actually stop the input stream (macOS mic indicator goes off)."""
        try:
            if self.stream.active:
                self.stream.stop()
        except Exception:
            pass

    def resume(self):
        try:
            if not self.stream.active:
                self.stream.start()
        except Exception:
            pass

    def read(self, timeout: float = 0.25):
        try:
            return self.q.get(timeout=timeout)
        except queue.Empty:
            return None

    def drain(self):
        """Throw away every queued frame."""
        while True:
            try:
                self.q.get_nowait()
            except queue.Empty:
                return

    def drain_frames(self, seconds: float) -> np.ndarray:
        """Collect audio for `seconds`, returning it as one float32 array."""
        frames = []
        deadline = time.time() + seconds
        while time.time() < deadline:
            f = self.read(min(0.1, max(0.001, deadline - time.time())))
            if f is not None:
                frames.append(f)
        return np.concatenate(frames) if frames else np.zeros(0, dtype=np.float32)


class Ear:
    """WebRTC VAD on a gain-normalised frame, gated by a raw-energy floor."""

    def __init__(self, floor_rms: float, vad_level: int = 2) -> None:
        self.floor = max(floor_rms, 1e-5)
        self.thresh = max(self.floor * 3.0, 0.0035)
        self.gain = float(np.clip(0.02 / self.floor, 1.0, 20.0))
        self.vad = webrtcvad.Vad(vad_level)

    def is_speech(self, frame: np.ndarray) -> bool:
        if rms(frame) < self.thresh:
            return False
        pcm = np.clip(frame * self.gain * 32767.0, -32768, 32767).astype(np.int16).tobytes()
        return self.vad.is_speech(pcm, SR_IN)


class Segmenter:
    """Accumulates speech frames into one utterance, ending on a quiet gap."""

    def __init__(self, ear: Ear, end_silence_ms: int = 420, min_speech_ms: int = 150,
                 preroll_ms: int = 240, start_ms: int = 90) -> None:
        self.ear = ear
        self.end_frames = max(1, end_silence_ms // FRAME_MS)
        self.min_frames = max(1, min_speech_ms // FRAME_MS)
        self.start_frames = max(1, start_ms // FRAME_MS)
        self.preroll: deque[np.ndarray] = deque(maxlen=max(1, preroll_ms // FRAME_MS))
        self.frames: list[np.ndarray] = []
        self.active = False
        self.voiced_run = 0
        self.silence_run = 0
        self.last_utterance: np.ndarray | None = None

    def feed(self, frame: np.ndarray) -> str:
        """Returns 'idle', 'speech_start', 'speech' or 'end'."""
        sp = self.ear.is_speech(frame)
        if not self.active:
            self.preroll.append(frame)
            if sp:
                self.voiced_run += 1
                if self.voiced_run >= self.start_frames:
                    self.active = True
                    self.frames = list(self.preroll)
                    self.silence_run = 0
                    return "speech_start"
            else:
                self.voiced_run = 0
            return "idle"
        self.frames.append(frame)
        if sp:
            self.silence_run = 0
        else:
            self.silence_run += 1
        if self.silence_run >= self.end_frames and len(self.frames) >= self.min_frames:
            self.last_utterance = np.concatenate(self.frames).astype(np.float32)
            self.frames = []
            self.voiced_run = 0
            self.silence_run = 0
            self.preroll.clear()
            self.active = False
            return "end"
        return "speech"

    def prime(self, frames: list[np.ndarray]) -> None:
        """Start a fresh utterance from frames captured during a barge-in."""
        for f in frames:
            self.feed(f)


class BargeDetector:
    """Sustained loud-enough speech from the user while Nora is talking."""

    def __init__(self, ear: Ear, threshold: float, hold_ms: int = 150, preroll_ms: int = 210) -> None:
        self.ear = ear
        self.threshold = threshold
        self.hold_frames = max(1, hold_ms // FRAME_MS)
        self.run = 0
        self.recent: deque[np.ndarray] = deque(maxlen=max(1, preroll_ms // FRAME_MS))
        self.frames: list[np.ndarray] = []

    def feed(self, frame: np.ndarray) -> bool:
        """True at the moment a barge-in is confirmed; .frames holds the user's onset."""
        self.recent.append(frame)
        loud = rms(frame) >= self.threshold
        sp = loud and self.ear.is_speech(frame)
        if sp:
            self.run += 1
            if self.run >= self.hold_frames:
                self.frames = list(self.recent)
                self.run = 0
                self.recent.clear()
                return True
        else:
            self.run = 0
        return False


class Player:
    """48 kHz mono output with a small queue, so TTS chunks can start before the line ends.

    Items are (audio, tag). A speech item cuts any backchannel that is still playing;
    a stop() fades the current sound over a few tens of milliseconds.
    """

    def __init__(self, sr: int = SR_OUT, blocksize: int = 480, device=None):
        self.sr = sr
        self.q: queue.Queue[tuple[np.ndarray, str]] = queue.Queue()
        self.buf = np.zeros(0, dtype=np.float32)
        self.buf_tag = ""
        self.lock = threading.Lock()
        self.stop_flag = False
        self.fade_left = 0
        self.fade_total = 1
        self.idle = threading.Event()
        self.idle.set()
        self.current_tag = ""
        self.played_rms = 0.0
        self.status_counts = {
            "input_overflow": 0, "input_underflow": 0,
            "output_overflow": 0, "output_underflow": 0, "priming_output": 0,
        }
        self.stream = sd.OutputStream(
            samplerate=sr, channels=1, dtype="float32", blocksize=blocksize,
            device=device, callback=self._cb,
        )

    def start(self):
        self.stream.start()

    def stop(self, fade_ms: float = 40.0):
        """Silence everything now, fading the currently buffered sound."""
        with self.lock:
            while True:
                try:
                    self.q.get_nowait()
                except queue.Empty:
                    break
            self.fade_total = max(1, int(fade_ms * self.sr / 1000))
            self.fade_left = self.fade_total
            self.stop_flag = True
            self.idle.clear()

    def enqueue(self, audio: np.ndarray, tag: str = "speech"):
        a = np.asarray(audio, dtype=np.float32)
        if a.ndim > 1:
            a = a.mean(axis=1)
        if a.size == 0:
            return
        if tag == "speech" and self.current_tag == "backchannel":
            self.stop(fade_ms=40.0)
        with self.lock:
            self.q.put((a, tag))
        self.idle.clear()

    def wait_idle(self, timeout: float | None = None) -> bool:
        return self.idle.wait(timeout)

    def is_playing(self) -> bool:
        return not self.idle.is_set()

    def _cb(self, outdata, frames, time_info, status):
        if status:
            for key in self.status_counts:
                if getattr(status, key, False):
                    self.status_counts[key] += 1
        out = np.zeros(frames, dtype=np.float32)
        with self.lock:
            if self.stop_flag:
                if self.fade_left > 0 and self.buf.size:
                    n = min(frames, self.buf.size, self.fade_left)
                    frac = np.linspace(self.fade_left / self.fade_total, 0.0, n, dtype=np.float32,
                                       endpoint=False)
                    out[:n] = self.buf[:n] * frac
                    self.buf = self.buf[n:]
                    self.fade_left -= n
                else:
                    self.buf = self.buf[:0]
                    self.stop_flag = False
                    self.current_tag = ""
            else:
                pos = 0
                while pos < frames:
                    if self.buf.size == 0:
                        try:
                            self.buf, self.buf_tag = self.q.get_nowait()
                        except queue.Empty:
                            break
                        self.current_tag = self.buf_tag
                    take = min(frames - pos, self.buf.size)
                    out[pos:pos + take] = self.buf[:take]
                    self.buf = self.buf[take:]
                    pos += take
                if pos < frames:
                    self.current_tag = ""
            # idle when there is nothing playing and nothing queued
            if not self.stop_flag and self.buf.size == 0 and self.q.empty():
                self.idle.set()
        outdata[:, 0] = out
        if out.any():
            self.played_rms = rms(out)


def calibrate(mic: Mic, player: Player, speech: np.ndarray) -> dict:
    """Measure the room's floor and how loud Nora's own voice leaks into the mic.

    Plays one full spoken sentence while recording. The barge threshold sits above
    the loudest frames of that leak, so her own voice can never cut itself off, and
    a user has to speak above her echo to interrupt (easy on headphones, harder on
    the built-in speakers).
    """
    mic.drain_frames(0.15)                       # let the queue settle
    quiet = mic.drain_frames(0.7)
    floor = rms(quiet) if quiet.size else 1e-4

    player.enqueue(speech, tag="backchannel")
    t0 = time.time()
    total = len(speech) / player.sr + 0.12
    leak_frames = []
    while time.time() - t0 < total:
        f = mic.read(0.1)
        if f is not None:
            leak_frames.append(f)
    player.wait_idle(1.0)
    # skip the first and last 60 ms, where the fade and the room tail sit
    n = len(leak_frames)
    lead = 60 // FRAME_MS
    body = leak_frames[lead:n - lead] if n > 2 * lead + 2 else leak_frames
    leak_mean = rms(np.concatenate(body)) if body else 0.0
    frame_rms = [rms(f) for f in body]
    leak_p95 = float(np.percentile(frame_rms, 95)) if frame_rms else 0.0
    # an outlier during calibration (a knock, a shout) must not disable barge-in forever
    leak_p95 = min(leak_p95, 0.125)   # -18 dBFS cap
    # +6 dB above the peak echo, at minimum a soft voice from across the room
    threshold = max(floor * 4.0, leak_p95 * 2.0, 0.008)
    mic.drain_frames(0.1)
    return {"floor": floor, "leak_mean": leak_mean, "leak_p95": leak_p95, "threshold": threshold}
