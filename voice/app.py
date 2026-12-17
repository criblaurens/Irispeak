#!/usr/bin/env python3
"""Irispeak — talk to Nora.

  mind  = IrisesWeb's pipeline (persona, affect, clock, directives, envelope, LLM client)
  mouth = Caramel-2 (MLX, 48 kHz, streaming)
  ears  = mlx-whisper (base by default)

Modes:
  .venv/bin/python voice/app.py                     live mic conversation (hands-free, barge-in)
  .venv/bin/python voice/app.py --text              typed conversation (no mic needed)
  .venv/bin/python voice/app.py --say "hello"       one line of TTS only
  .venv/bin/python voice/app.py --hear in.wav --out reply.wav    recorded utterance in, reply out
"""

from __future__ import annotations

import argparse
import os
import queue
import random
import signal
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT))

from caramel_tts import SAMPLE_RATE, Voice, load_wav, prompt_for, tone_for  # noqa: E402
from sayify import join_bubbles, sayify  # noqa: E402

BACKCHANNEL_DIR = ROOT / "assets" / "backchannels"

# Every terminal line is also pushed to the sidecar, so the dashboard's Logs panel is the whole log.
_log_q: queue.Queue = queue.Queue()


def log(msg: str = "") -> None:
    line = str(msg)
    print(line, flush=True)
    try:
        _log_q.put_nowait(line)
    except Exception:
        pass



# ── TTS worker: one thread owns the MLX mouth; bubbles are jobs tagged by turn ──

class TtsWorker(threading.Thread):
    """Owns the MLX mouth. The engine is loaded inside this thread because MLX streams
    and compiled graphs belong to the thread that created them."""

    def __init__(self, voice_name: str, steps: int, player, verbose: bool = False, on_prompt=None,
                 tone_prefix: bool = False):
        super().__init__(daemon=True)
        self.voice_name = voice_name
        self.steps = steps
        self.verbose = verbose
        self.on_prompt = on_prompt
        self.tone_prefix = tone_prefix
        self.voice: Voice | None = None
        self.player = player
        self.jobs: queue.Queue = queue.Queue()
        self.cancel = threading.Event()
        self.current_turn = -1
        self.busy = False
        self.cv = threading.Condition()
        self.ready = threading.Event()
        self.error: Exception | None = None
        self.finished = False

    def start(self):
        super().start()
        return self

    def _drain(self):
        while True:
            try:
                self.jobs.get_nowait()
            except queue.Empty:
                return

    def new_turn(self, tid: int):
        with self.cv:
            self._drain()
            self.cancel.clear()
            self.current_turn = tid
            self.cv.notify_all()

    def cancel_current(self):
        self.cancel.set()
        with self.cv:
            self._drain()
            self.cv.notify_all()

    def submit(self, tid: int, text: str, tone: str):
        self.jobs.put((tid, text, tone))
        with self.cv:
            self.cv.notify_all()

    def is_idle(self) -> bool:
        with self.cv:
            return not self.busy and self.jobs.empty()

    def wait_idle(self, timeout: float | None = None) -> bool:
        deadline = time.time() + timeout if timeout else None
        with self.cv:
            while self.busy or not self.jobs.empty():
                if deadline is not None:
                    rem = deadline - time.time()
                    if rem <= 0:
                        return False
                    self.cv.wait(min(0.1, rem))
                else:
                    self.cv.wait(0.1)
        return True

    def run(self):
        try:
            self.voice = Voice(voice=self.voice_name, steps=self.steps, tone_prefix=self.tone_prefix)
        except Exception as e:
            self.error = e
            self.ready.set()
            return
        self.ready.set()
        while True:
            job = self.jobs.get()
            with self.cv:
                tid, text, tone = job
                if self.finished:
                    return
                if self.cancel.is_set() or tid != self.current_turn:
                    self.cv.notify_all()
                    continue
                self.busy = True
            cancelled = False
            try:
                assert self.voice is not None
                shown_tone = tone if self.tone_prefix else "normal"
                shown_prompt = prompt_for(text, tone, with_tone=self.tone_prefix)
                log(f"  [caramel] {shown_prompt}")
                if self.on_prompt is not None:
                    try:
                        self.on_prompt(shown_tone, shown_prompt)
                    except Exception:
                        pass
                for chunk in self.voice.stream(text, tone=tone):
                    if self.cancel.is_set() or tid != self.current_turn:
                        cancelled = True
                        break
                    self.player.enqueue(chunk, "speech")
            except Exception as e:  # keep the loop alive even if one line fails
                log(f"  [tts error] {e}")
            if not cancelled and not self.cancel.is_set() and tid == self.current_turn:
                # a small breath between bubbles
                self.player.enqueue(np.zeros(int(0.14 * SAMPLE_RATE), dtype=np.float32), "speech")
            with self.cv:
                self.busy = False
                self.cv.notify_all()


class CapturePlayer:
    """Stand-in for Player that just collects audio (offline tools and tests)."""

    sr = SAMPLE_RATE

    def __init__(self):
        self.items: list[tuple[np.ndarray, str]] = []
        self.current_tag = ""

    def start(self):
        pass

    def stop(self, fade_ms: float = 0.0):
        pass

    def enqueue(self, audio, tag: str = "speech"):
        a = np.asarray(audio, dtype=np.float32).flatten()
        if a.size:
            self.items.append((a, tag))
            self.current_tag = tag

    def wait_idle(self, timeout=None):
        return True

    def is_playing(self) -> bool:
        return False

    def take(self) -> np.ndarray:
        if not self.items:
            return np.zeros(0, dtype=np.float32)
        out = np.concatenate([a for a, _ in self.items])
        self.items = []
        return out


@dataclass
class Turn:
    id: int
    text: str
    bubbles: list[str] = field(default_factory=list)
    done: threading.Event = field(default_factory=threading.Event)
    meta: dict | None = None
    final: dict | None = None
    cancelled: bool = False
    audio_started: bool = False
    spoken: bool = False
    tone: str = "normal"
    started: float = field(default_factory=time.time)


class NoraApp:
    def __init__(self, args, need_stt: bool = True):
        from mind_client import Mind

        self.args = args
        self.session = args.session
        self.current_turn: Turn | None = None
        self.turn_seq = 0
        self.pre_tone = "normal"
        self.mind_thread: threading.Thread | None = None
        self.backchannels: list[np.ndarray] = []

        log("starting the Irises mind...")
        self.mind = Mind(port=args.port, model=args.model)
        h = self.mind.health()
        model_note = args.model or h.get("model") or "—"
        log(f"  mind ready · model {model_note} · tz {h.get('tz')} · system {h.get('systemChars')} chars")
        log(f"  dashboard → http://127.0.0.1:{args.port}/")
        self._log_stop = threading.Event()
        self._log_thread = threading.Thread(target=self._pump_logs, daemon=True)
        self._log_thread.start()
        if args.reset:
            self.mind.reset(self.session)

        if args.no_play:
            self.player = CapturePlayer()
        else:
            from audio import Player
            self.player = Player()
            self.player.start()

        log("loading mouth (Caramel-2)...")
        self.tts = TtsWorker(args.voice, args.steps, self.player, verbose=args.verbose,
                             on_prompt=self.announce_mouth, tone_prefix=args.tone_prefix).start()
        self.tts.ready.wait(timeout=120)
        if self.tts.error is not None:
            raise RuntimeError(f"Caramel-2 failed to load: {self.tts.error}")

        self.stt = None
        if need_stt:
            log(f"warming ears (whisper-{args.stt})...")
            from stt import Stt
            self.stt = Stt(args.stt)

        for p in sorted(BACKCHANNEL_DIR.glob("*.wav")):
            try:
                self.backchannels.append(load_wav(p))
            except Exception:
                pass
        # if the assets are missing, run voice/make_backchannels.py; no backchannel is fine too

    def _pump_logs(self) -> None:
        while not self._log_stop.is_set():
            try:
                line = _log_q.get(timeout=0.15)
            except queue.Empty:
                continue
            try:
                self.mind.push_log(line)
            except Exception:
                pass

    def announce_mouth(self, tone: str, prompt: str) -> None:
        """Show the console (and dashboard) exactly what Caramel was handed."""
        try:
            self.mind.announce_mouth(tone, prompt)
        except Exception:
            pass

    # ── one conversational turn ──────────────────────────────────────────────
    def begin_turn(self, text: str, play_backchannel: bool = False) -> Turn:
        self.turn_seq += 1
        turn = Turn(self.turn_seq, text)
        self.current_turn = turn
        self.tts.new_turn(turn.id)

        if play_backchannel and self.backchannels and not self.args.no_play and self.args.barge_in:
            self.player.enqueue(random.choice(self.backchannels), "backchannel")

        def runner():
            try:
                for ev, data in self.mind.stream_turn(text, session=self.session):
                    if ev == "turn":
                        st = data.get("state") or {}
                        turn.tone = tone_for(
                            data.get("mood_core", "peaceful"),
                            st.get("moodLabel", ""), st.get("moodShift", "steady"),
                        )
                        self.pre_tone = turn.tone
                    elif ev == "bubble":
                        b = data.get("text", "")
                        if b:
                            turn.bubbles.append(b)
                            if not turn.cancelled:
                                log(f"  nora > {b}")
                    elif ev == "bubblesdone":
                        # the whole reply is known; ONE Caramel request from here
                        self.speak_turn(turn, data.get("bubbles") or turn.bubbles)
                    elif ev == "meta":
                        turn.meta = data
                    elif ev == "done":
                        turn.final = data
                        self.speak_turn(turn, data.get("bubbles") or turn.bubbles)
                        if not turn.cancelled:
                            self.print_status(data, turn)
            except Exception as e:
                log(f"  [mind error] {e}")
            finally:
                turn.done.set()

        self.mind_thread = threading.Thread(target=runner, daemon=True)
        self.mind_thread.start()
        return turn

    def speak_turn(self, turn: Turn, bubbles) -> None:
        """One Caramel request for the whole reply: bubbles joined with . ... ? ! punctuation."""
        if turn.spoken or turn.cancelled:
            return
        texts = [str(b) for b in (bubbles or []) if str(b).strip()]
        if not texts:
            return
        joined = join_bubbles([sayify(b) for b in texts])
        turn.spoken = True
        self.tts.submit(turn.id, joined, turn.tone)

    def print_status(self, data: dict, turn: Turn):
        g = (data.get("state") or {}).get("gauges") or {}
        meta = turn.meta or {}
        mood = data.get("mood_word") or "?"
        core = data.get("mood_core") or "?"
        shape = data.get("turn_shape") or "-"
        intent = data.get("intent") or "-"
        lat = ""
        if meta:
            lat = f" · heard {meta.get('firstBubbleMs', 0) / 1000:.2f}s"
        gtxt = f"warmth {g.get('warmth', '?')} · battery {g.get('social_battery', '?')} · rapport {g.get('rapport', '?')}"
        log(f"  [{mood} ({core}), {shape}/{intent} · {gtxt}{lat}]")

    def await_turn(self, turn: Turn, timeout: float = 60.0) -> None:
        deadline = time.time() + timeout
        while time.time() < deadline:
            if (turn.done.is_set() and self.tts.is_idle()
                    and not self.player.is_playing()):
                break
            time.sleep(0.02)
        if self.mind_thread is not None:
            self.mind_thread.join(timeout=1.0)

    # ── typed mode ───────────────────────────────────────────────────────────
    def run_text(self):
        log("\n  typed mode. /reset clears the conversation, /quit exits.\n")
        while True:
            try:
                line = input("you  > ").strip()
            except (EOFError, KeyboardInterrupt):
                log()
                break
            if not line:
                continue
            if line in ("/quit", "/exit", "quit", "exit"):
                break
            if line == "/reset":
                self.mind.reset(self.session)
                log("  (conversation reset)")
                continue
            turn = self.begin_turn(line)
            self.await_turn(turn)

    # ── recorded utterance in, reply wav out ─────────────────────────────────
    def run_hear(self):
        if self.stt is None:
            raise RuntimeError("ears not loaded")
        import soundfile as sf
        a, sr = sf.read(str(self.args.hear), dtype="float32", always_2d=False)
        if a.ndim > 1:
            a = a.mean(axis=1)
        text = self.stt.transcribe(a, sr=sr)
        log(f"  heard: {text}")
        if not text:
            log("  [nothing recognised]")
            return
        turn = self.begin_turn(text)
        self.await_turn(turn)
        if self.args.out:
            audio = self.player.take()
            sf.write(str(self.args.out), audio, SAMPLE_RATE, subtype="PCM_24")
            log(f"  wrote {self.args.out} ({len(audio) / SAMPLE_RATE:.2f}s)")

    # ── live microphone conversation ─────────────────────────────────────────
    def run_live(self):
        from audio import Mic, Ear, Segmenter, BargeDetector, Player, calibrate, db, rms
        from audio import FRAME_MS

        if self.args.no_play:
            raise SystemExit("--no-play needs --text or --hear; a live conversation has to speak")
        if not isinstance(self.player, Player):
            raise SystemExit("live mode needs the real speaker output")

        mic = Mic()
        mic.start()

        if self.args.no_calibrate:
            cal = {"floor": 0.0015, "leak_mean": 0.0, "leak_p95": 0.0, "threshold": 0.02}
        else:
            cal_path = ROOT / "assets" / "calibration.wav"
            cal_audio = load_wav(cal_path) if cal_path.exists() else np.zeros(int(0.3 * SAMPLE_RATE), dtype=np.float32)
            log("calibrating microphone and speaker...")
            cal = calibrate(mic, self.player, cal_audio)
        floor = cal["floor"]
        barge_thresh = cal["threshold"]
        leak_gap = db(cal["leak_p95"]) - db(floor)
        mode_note = "headphones or a quiet room" if leak_gap < 14 else "built-in speakers: talk close and a bit louder to interrupt"
        log(f"  floor {db(floor):.0f} dBFS · her voice leaks at p95 {db(cal['leak_p95']):.0f} dBFS · "
            f"barge threshold {db(barge_thresh):.0f} dBFS ({mode_note})")

        ear = Ear(floor)
        barge_ear = Ear(floor)
        seg = Segmenter(ear, end_silence_ms=self.args.end_silence)
        barge = BargeDetector(barge_ear, barge_thresh)

        log("\n  listening. just talk; say nothing and she waits. "
            + ("ctrl-c to stop.\n" if self.args.barge_in else "(barge-in off) ctrl-c to stop.\n"))
        log("  (the dashboard has a stop listening / start listening button)")

        listening = True
        last_control_check = 0.0
        try:
            while True:
                now = time.time()
                if now - last_control_check >= 0.15:
                    last_control_check = now
                    try:
                        want = self.mind.get_control()
                    except Exception:
                        want = listening
                    if want != listening:
                        listening = want
                        if listening:
                            mic.resume()
                            mic.drain()
                            seg = Segmenter(ear, end_silence_ms=self.args.end_silence)
                            barge = BargeDetector(barge_ear, barge_thresh)
                            log("  (dashboard) listening resumed")
                        else:
                            mic.pause()
                            mic.drain()
                            seg = Segmenter(ear, end_silence_ms=self.args.end_silence)
                            barge = BargeDetector(barge_ear, barge_thresh)
                            log("  (dashboard) listening stopped")

                if not listening:
                    # mic is paused; still let any reply that is already under way finish and clear
                    turn = self.current_turn
                    if (turn is not None and not turn.cancelled and turn.done.is_set()
                            and self.tts.is_idle() and not self.player.is_playing()):
                        self.current_turn = None
                    time.sleep(0.04)
                    continue

                frame = mic.read(0.15)
                if frame is None:
                    continue
                turn = self.current_turn

                if turn is not None and not turn.cancelled:
                    # Nora's turn is under way (thinking, speaking, or both)
                    # barge-in arms only once her actual speech is playing, never during her
                    # own holding backchannel (whose echo would otherwise cut the turn)
                    if (not turn.audio_started and self.player.is_playing()
                            and getattr(self.player, "current_tag", "") == "speech"):
                        turn.audio_started = True
                    if self.args.barge_in and turn.audio_started and barge.feed(frame):
                        turn.cancelled = True
                        self.tts.cancel_current()
                        self.player.stop(fade_ms=40)
                        self.current_turn = None
                        log("\n  [you cut in]")
                        seg = Segmenter(ear, end_silence_ms=self.args.end_silence)
                        seg.prime(list(barge.frames))
                        barge = BargeDetector(barge_ear, barge_thresh)
                    elif (turn.done.is_set() and self.tts.is_idle()
                          and not self.player.is_playing()):
                        self.current_turn = None
                        mic.drain()
                        seg = Segmenter(ear, end_silence_ms=self.args.end_silence)
                        barge = BargeDetector(barge_ear, barge_thresh)
                    continue

                ev = seg.feed(frame)
                if ev == "end":
                    utt = seg.last_utterance
                    seg = Segmenter(ear, end_silence_ms=self.args.end_silence)
                    if utt is None:
                        continue
                    # optional holding sound while ears and mind work (off by default: they read as glitches)
                    if self.args.backchannels and self.backchannels:
                        self.player.enqueue(random.choice(self.backchannels), "backchannel")
                    t0 = time.time()
                    text = self.stt.transcribe(utt)
                    if not text.strip():
                        log("  [did not catch that]")
                        continue
                    log(f"  you  > {text}")
                    if self.args.verbose:
                        log(f"  (stt {time.time() - t0:.2f}s, {len(utt) / 16000:.2f}s audio)")
                    self.begin_turn(text, play_backchannel=False)
        except KeyboardInterrupt:
            log("\n  bye.")
        finally:
            mic.stop()

    def close(self):
        try:
            self._log_stop.set()
        except Exception:
            pass
        self.tts.finished = True
        self.tts.cancel.set()
        try:
            self.tts.jobs.put((-1, "", ""))
        except Exception:
            pass
        try:
            if hasattr(self.player, "stream"):
                self.player.stop()
                self.player.stream.stop()
                self.player.stream.close()
        except Exception:
            pass
        try:
            self.mind.stop()
        except Exception:
            pass


def run_say(args) -> None:
    """TTS only, no mind, no ears."""
    print("loading mouth (Caramel-2)...", flush=True)
    v = Voice(voice=args.voice, steps=args.steps, tone_prefix=args.tone_prefix)
    cleaned = sayify(args.say)
    print(f"  [caramel] {prompt_for(cleaned, args.tone, with_tone=args.tone_prefix)}", flush=True)
    t0 = time.time()
    first = None
    chunks = []
    for c in v.stream(cleaned, tone=args.tone):
        if first is None:
            first = time.time() - t0
        chunks.append(c)
    a = np.concatenate(chunks) if chunks else np.zeros(0, dtype=np.float32)
    out = Path(args.out) if args.out else ROOT / "generations" / f"say-{time.strftime('%Y%m%d-%H%M%S')}.wav"
    out.parent.mkdir(parents=True, exist_ok=True)
    import soundfile as sf
    sf.write(str(out), a, SAMPLE_RATE, subtype="PCM_24")
    print(f"wrote {out}  {len(a) / SAMPLE_RATE:.2f}s  first sound {first * 1000:.0f}ms")
    if not args.no_play:
        import subprocess
        subprocess.run(["afplay", str(out)], check=False)


def main():
    ap = argparse.ArgumentParser(description="Irispeak: Irises mind, Caramel-2 mouth.")
    ap.add_argument("--text", action="store_true", help="typed conversation instead of the microphone")
    ap.add_argument("--hear", type=Path, help="one wav to transcribe as the user's line (no playback)")
    ap.add_argument("--out", type=Path, help="where --hear / --say writes audio")
    ap.add_argument("--say", help="TTS only for this text (no mind, no ears)")
    ap.add_argument("--tone", default="normal", choices=["normal", "thinking", "happy", "excited", "serious", "shout"])
    ap.add_argument("--tone-prefix", dest="tone_prefix", action="store_true",
                    help="send one of Caramel's six native tone markers before the text (default, like caramel.py --tone)")
    ap.add_argument("--no-tone-prefix", dest="tone_prefix", action="store_false",
                    help="strip the emotion marker; send raw text only")
    ap.set_defaults(tone_prefix=True)
    ap.add_argument("--voice", default="caramel-2-female", choices=["caramel-2-female", "caramel-2-male"])
    ap.add_argument("--stt", default="base", choices=["tiny", "base", "small"])
    ap.add_argument("--steps", type=int, default=10, help="Caramel flow steps (10 default; 7 fast, 16 max)")
    ap.add_argument("--model", help="OpenRouter model override (default: IrisesWeb's deepseek/deepseek-v4-flash)")
    ap.add_argument("--port", type=int, default=int(os.environ.get("NORA_PORT", "8765")))
    ap.add_argument("--session", default=None, help="session id (default: a fresh one per run)")
    ap.add_argument("--reset", action="store_true", help="clear the conversation before starting")
    ap.add_argument("--no-play", action="store_true", help="capture audio instead of playing it (with --text/--hear)")
    ap.add_argument("--no-barge-in", dest="barge_in", action="store_false", help="do not listen while Nora speaks")
    ap.add_argument("--backchannels", action="store_true", help="play a short 'mm-hmm' while she thinks (off by default)")
    ap.add_argument("--no-calibrate", action="store_true", help="skip speaker-leak calibration")
    ap.add_argument("--end-silence", type=int, default=420, help="ms of quiet before your turn is taken")
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args()

    def _on_term(signum, frame):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, _on_term)

    if args.say is not None:
        run_say(args)
        return

    if args.session is None:
        args.session = f"run-{os.getpid()}-{int(time.time())}"

    if args.hear:
        args.no_play = True  # offline tool: capture to --out, do not disturb the room

    app = NoraApp(args, need_stt=bool(args.hear or not args.text and not args.say))
    try:
        if args.hear:
            app.run_hear()
        elif args.text:
            app.run_text()
        else:
            app.run_live()
            # run_live returns only on KeyboardInterrupt
    finally:
        app.close()


if __name__ == "__main__":
    main()
