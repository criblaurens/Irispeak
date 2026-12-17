# Irispeak

**The voice distillation of Irises.** Talk to Nora out loud — she hears you, thinks with the Irises
pipeline, and answers in Caramel-2's voice, all from your own Mac.

Irispeak takes [Irises](https://github.com/criblaurens/Irises) /
[IrisesWeb](https://github.com/criblaurens/IrisesWeb) — the personality layer with a mood that moves,
gauges, a feeling wheel, clock-driven directives and a hidden status that keeps her consistent — and
distills it into a real-time voice companion. This is a distillation of the *pipeline*, not of model
weights: the same persona, affect engine, prompt assembly, envelope contract and safety lexicon drive a
spoken conversation instead of a chat page. The mouth is [Caramel-2](https://github.com/naklecha/caramel-2),
the ears are `mlx-whisper`, and everything runs locally on Apple Silicon.

```
you ──▶ mic (VAD) ──▶ whisper ──▶ mind (Irises pipeline) ──▶ sayify ──▶ Caramel-2 ──▶ speakers
                                     ▲                                              │
                                     └──── affect state ← status ← her reply ──────┘
```

## What's in it

- **Mind** — the Irises pipeline, vendored unmodified in `mind/pipeline/` from IrisesWeb: persona and
  status contract, the affect engine (six gauges, feeling wheel, mood shift, directives), circadian
  clock, familiarity band, hook kill switch, streaming envelope reader (`readPartial`), crisis lexicon,
  and the usage normaliser. `mind/bridge.ts` adds only the spoken adaptation (her name is Nora, she is on
  your own machine so her weather is real and unmasked, the typing rules become speaking rules).
- **Mouth** — Caramel-2 via MLX: 48 kHz, streaming in 320 ms chunks, six tones, two voices, a streaming
  conditioner (`Master`) that mirrors Caramel's own mastering (72 Hz highpass, +1 dB 2.7 kHz presence,
  speech-only loudness gain, soft-knee limiter), and `sayify()` to turn Irises's written bubbles into
  words a mouth can say. **One Caramel request per reply**: her bubbles are joined into a single
  utterance, each boundary closed with `?`, `!`, `...` or `.`.
- **Ears** — mlx-whisper (`base` by default), VAD endpoint detection, barge-in, crisis-aware turn plan.
- **Dashboard** — one local page at `http://127.0.0.1:8765/`: the conversation, her weather (mood word,
  core, shift, all six gauges, directive), this turn (intent, shape, hook, confidence, looseness, her
  note), **to the mouth** (the exact text Caramel tokenises), the machine (clock, cycle, model, tokens,
  cost), **settings**, and **all the logs**.

## Quick start

Requirements: Apple Silicon Mac, ~5 GB free, `uv`, `ffmpeg`, Node 20+ (only to run the small sidecar and
rebuild it), and Caramel-2 installed beside this repo (its weights are ~2.2 GB, not committed here).

```bash
# 1. this repo
git clone https://github.com/criblaurens/Irispeak.git
cd Irispeak
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements.txt

# 2. Caramel-2 once (if you don't have it): ../caramel-2 with weights/
git clone https://github.com/naklecha/caramel-2.git ../caramel-2
cd ../caramel-2
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements.txt
.venv/bin/hf download naklecha/caramel-2 config.json tokenizer.json model.safetensors vocoder.safetensors voices.safetensors --local-dir weights
cd ../Irispeak

# 3. run
./run.sh
```

`./run.sh` starts the mind sidecar, loads Caramel-2, warms Whisper, calibrates the mic/speaker, and
listens. First start takes ~8–10 s. Caramel-2 can live anywhere via `CARAMEL_ROOT=/path/to/caramel-2`.
`mind/bundle.mjs` is committed, so Node only needs to be present to run it; after editing
`mind/bridge.ts` run `./build.sh` (uses `node_modules/.bin/esbuild`, or `npm install` to get it, or a
global `esbuild`). Whisper's model downloads once on first warm-up (~150 MB for `base`).

## Run it

```bash
./run.sh                       # live: just talk; she answers; you can cut in
./run.sh --text                # type instead of talk (no microphone needed)
./run.sh --say "hey, it is on" # mouth only, writes generations/
./run.sh --hear you.wav --out reply.wav   # recorded utterance in, her reply wav out (no playback)
./run.sh --model qwen/qwen3.7-flash       # faster mind, less of her character
```

While the app runs, open **http://127.0.0.1:8765/** (or `open http://127.0.0.1:8765/`) for the
dashboard. It is served by the mind sidecar and updates live over SSE; it goes away when the app stops.

Other flags: `--voice caramel-2-female|male`, `--tone normal|thinking|happy|excited|serious|shout` (for `--say`), `--stt tiny|base|small`, `--steps`
(10 default; 7 fast, 16 max quality), `--no-barge-in`, `--no-calibrate`, `--backchannels`, `--verbose`,
`--end-silence ms`, `--port`, `--session`, `--reset`.

## Dashboard

One screen, no page scrolling, styled after IrisesWeb: creme paper, warm ink, one blue accent, the same
liquid-glass windows (sharp corners, specular rim, sheen) and the local DM Sans / Inter / Geist Mono fonts
(vendored in `assets/fonts`). Columns adapt down to ~1280x800; below 1020px width it falls back to a
scrollable stack for phones.

- **her weather** (glass) — mood word, coloured wheel core, shift, the six gauges (mood, anxiety, warmth,
  social battery, patience, rapport), and the compiled directive truncated to two lines, with the
  IrisesWeb-style green mono readout `>> mood: word / core / shift`.
- **this turn** (glass) — big confidence number with its readout label and GSM-green meter, intent, turn
  shape, hook, epistemic trigger, looseness, bubble cap, and her note to herself.
- **to the mouth** (glass, scrolls inside) — the exact prompt string Caramel tokenises for the last four
  replies (one joined prompt per reply), latest first, with its tone and length.
- **logs** (glass, fills the middle) — **all the logs**: every line the app prints, forwarded over
  `POST /log`, plus the mind's own lines (per-turn timings, provider errors, settings saves, listening
  control). Ring buffer of 700 lines, live over SSE, and included in a page's initial snapshot.
- **the machine** (glass) — clock, cycle, familiarity, model, first-bubble / full-reply times, tokens, cost.
- **nora chat card** (the round card on the right) — the conversation with iMessage-like bubbles:
  you in blue on the right, her in grey on the left, three-dot thinking bubble. At the bottom sits the
  voice pill: a **live audio-wave canvas** (calm while listening, livelier while thinking, full while she
  speaks) plus a status dot.
- **header controls** — `stop listening` / `start listening` (see below), status pills (listening /
  thinking / speaking / paused, clock, live), and `settings` which opens the settings window as a glass
  modal (backdrop blur; Esc or × closes).
- **stop listening** — the header button calls `POST /control`. The bridge holds the desired state and
  pushes `control` events; the app polls it every 150 ms, and on stop it actually pauses the microphone
  input stream (`Mic.pause()`, the macOS mic indicator goes off), drops the current utterance, disarms
  barge-in and lets any reply already in flight finish. On start it resumes the stream, resets the
  segmenter and logs the change to the logs panel. It starts enabled each run.

## Settings (provider, model, key)

Open **settings** on the dashboard. It talks only to `127.0.0.1:8765`.

- **provider** presets fill the base URL: OpenRouter, DeepSeek, OpenAI, Groq, Together, Fireworks,
  Ollama (local), LM Studio (local), or any custom OpenAI-compatible endpoint.
- **api key** — typed into the password field and saved to `state/settings.json` with mode `0600`.
  It is **never** returned by `/settings`, never shown again, never logged, and never sent anywhere
  except the provider base URL you chose. Leave the field blank to keep the saved key; tick *clear
  saved key* to remove it. Without a key saved here, `effectiveKey()` falls back to env vars
  (`OPENROUTER_API_KEY`, `DEEPSEEK_API_KEY`, `OPENAI_API_KEY`, `GROQ_API_KEY`, `TOGETHER_API_KEY`) or a
  sibling `../IrisesWeb/.dev.vars` / `.env` if present; the dashboard shows which source is in use.
- **base url + model** — any OpenAI-compatible `/chat/completions` streaming endpoint. *load models*
  fetches `{baseUrl}/models` with your key and populates the picker.
- **temperature / max tokens** — sent on each turn. Saved settings apply to the **next turn**; no
  restart needed.

Only the mind's provider calls use these settings. Voice flags (`--steps`, `--voice`, `--stt`, mic and
barge options) stay on the command line. `--model` seeds the model when `state/settings.json` does not
exist yet; after that the settings file is authoritative.

## What Caramel actually receives

**One request per reply**: `text = join_bubbles([sayify(b) for b in bubbles])`, then
`prompt_for(text, tone)`. Each bubble boundary becomes punctuation (`.`, `...`, `?`, `!`), so Caramel
sees something like `oh hey! you found me. so what you doing up this late?` as one utterance instead of
three separate requests.

- **Tone is passed as a tone name, never as prompt text** — we hand Caramel's own engine one of its six
  tone names (`normal`, `thinking`, `happy`, `excited`, `serious`, `shout`) through the same `style`
  parameter `caramel.py --tone happy` uses. Irispeak never writes, prepends, prints or validates any
  tone text; whatever tone conditioning Caramel does internally is Caramel's own code path. The CLI
  prints only the gated text (`[caramel] …`), and live turns pick the tone name from her mood via
  `tone_for`; `safe_tone` enforces the six.
- **Native syntax** in Caramel-2 (per https://cloudy.so/caramel and its README): six tone prefixes, two
  voices, natural punctuation, hesitations with no markup ("um", ellipsis, repeated words / stutters),
  the three pause tags `<p:200>`, `<p:500>`, `<p:900>` only, and laughs/breaths that the model adds
  itself with nothing in the text asking for them. Anything else (`<p:300>`, digits, emoji, markdown,
  shorthand, colons, `*laughs*`) is not native.
- **The Irises prompt teaches her that syntax** (`HOW_YOU_SPEAK` in `mind/bridge.ts`): pause tags inside a
  bubble are allowed and explained (only those three), hesitations are written as said, she is told
  never to write a laugh, breath or stage direction, and digits remain words except inside a tag.
- **Strict last-mile gate (`caramel_safe`)** — the text part of every request is re-checked right before
  it reaches Caramel (in `prompt_for` and again at the top of `Voice.stream`), so only supported syntax
  can pass: ASCII letters, spaces, `. , ' ? !`, numbers written as words, and exactly the three pause
  tags `<p:200>`, `<p:500>`, `<p:900>`; hyphens, doubled `??`/`!!`, quotes, brackets, markdown, colons,
  digits and every other symbol are removed. Filler sounds Caramel garbles (`hmm`, `mhm`, `umm`, `ugh`,
  `ha ha`) are normalised to the supported `um` or dropped, and the Irises prompt only offers safe sound
  words (`um, uh, oh, well, wait, ah, eh`). `assert_caramel_supported()` then validates the **complete**
  string handed to the model — an optional single prefix that must be one of caramel.py's own `STYLES`
  entries, plus text from that allowlist — and raises if anything else is present. The only thing added
  after the gate is that one native tone prefix. Other tags, brackets, markdown, quotes, colons, digits and all
  other symbols are stripped there. The dashboard still shows her true mood/weather and per-turn
  readouts; that data never goes into Caramel's input beyond the one tone marker.
- **sayify** removes what is not native: digits become words, shorthand/typos/stretched letters expand,
  emoji/markdown disappear, parentheses and colons become commas; the three pause tags are protected
  and normalised (`<P: 500>` → `<p:500>`), every other `<...>` is stripped, and a final pass keeps only
  `A-Za-z0-9 , . ' ? !` and spaces. A pause tag trailing a bubble is dropped so the joined boundary
  punctuation carries the beat.
- **Unknown emotions** — Caramel has six native tones and nothing else. IrisesWeb first collapses any
  unknown feeling word to one of its six cores; `tone_for` maps every core to a native tone, and an
  unrecognised core or tone falls through `safe_tone` to `normal`. A custom descriptor in parentheses
  would technically be read as text (not native), so it is not used by default.
- **Everything else** is fixed per bubble: voice `caramel-2-female`, seed 697, steps 10 (7 was the
  repo's fast-stream default; 10 scored better on DNSMOS, 16 available via `--steps 16`), schedule
  `cosine125_180`, plus the baked voice reference in `weights/voices.safetensors`.

A real example: LLM bubble `"omggg sooo happy for u, 20 minutes?!"` → `sayify` →
`"oh my god so happy for you, twenty minutes?!"` → mood joyful → `happy` →
`(warm, smiling, cheerful tone)oh my god so happy for you, twenty minutes?!`.

## How a live turn runs

```
mic ──▶ VAD (webrtcvad + energy floor) ──▶ 420 ms silence (--end-silence) ──▶ whisper-base
                                                                                  │
              POST /turn ──▶ mind sidecar (Node, 127.0.0.1:8765) ──▶ Irises prompt ──▶ provider
                              │  SSE: turn → bubble(s) as the JSON completes → meta → done
                              ▼
            sayify(bubble) → TTS worker thread (Caramel-2 streaming) → Master → 48 kHz chunks
                              │
                              ▼
            Player (10 ms blocks) ──▶ speakers; barge-in watches every mic frame meanwhile
```

- **Backchannels** (off by default): five short sounds in `assets/backchannels/` ("yeah?", "right",
  "really?", "okay", "oh wow"). They were originally played the moment your sentence ended, but short
  TTS fragments read as glitches and got cut off when her first word arrived. Pass `--backchannels` to
  re-enable.
- **One request per reply**: `readPartial` reads the bubbles out of the JSON as they arrive; the moment
  the `bubbles` array closes (the bridge emits a `bubblesdone` event, before the status object has
  finished streaming) the whole reply is sent to Caramel **once**. No per-bubble requests any more.
  `join_bubbles()` closes each bubble with punctuation chosen from what it is doing — `?` for a
  question, `!` for an exclamation or interjection, `...` for a soft sound like "hmm" or trailing off,
  `.` for a plain statement — keeping any mark the bubble already has. Caramel then handles the pauses
  and intonation in one continuous take. Caramel streams 320 ms chunks; chunked decoding with state is
  bit-identical to a full decode (max diff 2e-6).
- **Tone**: `tone_for(mood_core, mood_word, mood_shift)` maps her mood onto exactly one of Caramel's six
  tone names (joyful → happy/excited, thoughtful/pensive → thinking, sad/mad → serious, scared →
  thinking/serious, else normal), and that name is passed to Caramel's engine. The dashboard shows the
  name; no tone text is written by Irispeak.
- **Loudness**: Caramel's `stream()` bypasses the mastering `generate()` does, so `voice/caramel_tts.py`
  re-creates it in streaming form (`Master`): the same highpass and presence biquads with their state
  carried across chunks, a loudness gain that learns only from speech-bearing chunks (quiet chunks keep
  the gain, so hiss is never amplified), and a soft-knee limiter (linear below 0.78, approaching 0.93).
  Output lands at −16.0 to −16.3 LUFS, matching mastered `generate()`.
- **Barge-in**: at startup the app records the room, plays `assets/calibration.wav` and measures how
  loud her voice leaks into the mic. The threshold is 6 dB above the p95 leak. While her speech plays,
  150 ms of sustained user speech above the threshold cuts her off with a 40 ms fade, drops queued
  bubbles, and the onset frames become the next utterance. Her backchannel is tagged separately so its
  echo never cuts a turn. There is no real echo cancellation: **headphones** make interruption reliable;
  on built-in speakers talk close and a little louder, or use `--no-barge-in`.
- **State**: `POST /turn` JSON + SSE from the sidecar. No database; one in-memory `AffectState` per
  session id (fresh each run unless `--session`). `finishTurn` mirrors IrisesWeb's `finishChatTurn`:
  `advanceAffect`, `pushHook`, `meta_prompt` carried as note, intent, turns.

## What is Irises's and what was adapted

`mind/pipeline/` is a verbatim copy of the following IrisesWeb modules (commit `edfbf83`, verified
byte-identical; see `mind/pipeline/README.md`):

| from IrisesWeb | used for |
| --- | --- |
| `worker/prompt/persona.ts` | `PERSONA`, the character and her instincts |
| `worker/prompt/system.ts` | `STATUS_CONTRACT`, `SAFETY`, `TURN_FRAME` |
| `shared/{affect,compile,clock,familiarity,hooks,wheel}.ts` | gauges, mood shift, directives, clock, familiarity, hook kill switch, feeling vocabulary |
| `shared/envelope.ts` | `readPartial` + `parseEnvelope` |
| `shared/canned.ts` | floor line when the model fails |
| `shared/limits.ts`, `worker/llm.ts` | usage types and `normalizeUsage` |
| `worker/safety.ts` | crisis check (adds the Careful block and kills jokes) |

The voice adaptation lives only in `mind/bridge.ts`:

- **Name and mask** — she is Nora, and on her own machine her full weather shows (`compileAffect` with
  the `close` band; no `demoFace` mask).
- **How she talks** — `HOW_YOU_SPEAK` replaces `HOW_YOU_WRITE`: no shorthand, typos, emoji, caps,
  stretched letters, colons or digits. Numbers and dates are written as words because Caramel misreads
  digits. Bubbles stay short.
- **Where she is** — `DEMO_CONTEXT` and `TOOL_DOC` are dropped; no hermes, no install pitch, no visitor
  budget. `REPLY_FORMAT` keeps all four keys; `tool_calls` is always `null`.
- **Tail** — same shape as `buildTail` (`## Right now`, weather, first-turn note, quiet, Careful, drift
  anchor, last-step reread, `<their_message>` fence, JSON anchor) with spoken wording.
- **Transport** — a generic OpenAI-compatible streaming client in the bridge replaces the fixed
  OpenRouter/DeepSeek client, so any provider/model/key chosen on the dashboard works.

## Measured on this M2 / 16 GB (2026-12-17)

| piece | measured |
| --- | --- |
| Caramel-2 load | 1.3–1.9 s, once per process |
| Caramel stream first sound | ~0.3–0.5 s at 10 steps |
| Caramel speed | ~0.8× realtime streaming; no simulated playback starvation at 7 or 10 steps |
| Caramel memory | 1.54 GB peak |
| whisper-base on an utterance | 0.11–0.83 s (usually ~0.15–0.3 s), `tiny` ~2× faster |
| mind first bubble (`meta.firstBubbleMs`) | 0.99–1.46 s on default `deepseek/deepseek-v4.1-flash-1017`; 1.4–2.0 s on deepseek-v4-flash (cached) |
| mind total | 2.0–3.0 s; ≈$0.0002–$0.0007/turn on OpenRouter |
| endpoint wait | 420 ms of quiet (`--end-silence`) |
| **end of your speech → her first sound** | **≈ 2.0–3.2 s** (single request waits for the bubbles array to close) |
| barge-in fade | 40 ms |
| streaming steps (DNSMOS, 3 lines) | 7: OVRL 2.03 / BAK 2.87 · **10: 2.39 / 3.58** · 16: 2.18 / 3.45 · mastered generate 16: 2.02 / 3.41 |
| streamed loudness | −16.0 to −16.3 LUFS, peak −0.6 dBFS (matches mastered −16.0) |

Provider latency varies by model; OpenRouter's streamlake route for old deepseek-v4-flash once timed
out during a long chat, which is why the bridge now talks straight to the configured endpoint with a
20 s first-byte timeout. `--model qwen/qwen3.7-flash` is faster (~0.5–0.9 s first token) but noticeably
plainer; `deepseek-v4.1-flash-1017` is the default.

## Limits and known rough edges

- **Not offline overall.** Ears and mouth are local; the mind needs network and a provider key unless
  you point it at a local endpoint (Ollama / LM Studio — base url `http://127.0.0.1:11434/v1` or
  `:1234/v1`, key not needed). A model that does not support JSON mode will have `response_format`
  dropped once automatically, but the envelope parser then depends on the model returning JSON anyway.
- **Latency is dominated by the provider's time-to-first-token.** Backchannels are off, so the gap is
  silent; lower `--end-silence` or `--stt tiny` to shave a little.
- **Echo / barge-in** — as above, headphones recommended; `--no-barge-in` is the fallback.
- **Your turn ends at a 420 ms pause.** Natural pauses mid-thought may split a sentence; say "no, wait"
  and she takes the rest as a new turn.
- **No memory across runs.** State lives in memory in the sidecar; restart starts a fresh conversation.
- **English only**, like Caramel-2.
- **Sidecar lifecycle**: spawned and stopped by the app; logs in `state/mind.log`. If killed with
  `-9`, the sidecar can linger — `pkill -f mind/bundle.mjs`.
- The "distillation" is of the Irises *pipeline and persona*, not a model-weights distillation.

## Files

```
Irispeak/
  README.md
  NOTICE                  credits: Irises / Lauren's Crib, Caramel-2 / Cloudy
  run.sh                  ./run.sh [flags]
  build.sh                rebuild mind/bundle.mjs from the vendored pipeline
  package.json            esbuild dev dependency for ./build.sh
  requirements.txt        voice-layer pins
  mind/
    bridge.ts             spoken adaptation + settings + logs + SSE server
    bundle.mjs            built sidecar (committed)
    dashboard.html        the console served at http://127.0.0.1:8765/
    pipeline/             vendored unmodified IrisesWeb pipeline modules (+ README)
  voice/
    app.py                modes, turn orchestration, TtsWorker, log pump
    audio.py              Mic, Ear (VAD), Segmenter, BargeDetector, Player, calibrate
    caramel_tts.py        Voice.stream (tone-aware), Master, prompt_for, tone_for, safe_tone
    sayify.py             written bubbles → speakable words
    stt.py                mlx-whisper wrapper
    mind_client.py        spawns sidecar, SSE client, push_log, announce_mouth
    make_backchannels.py  regenerate assets/backchannels/*.wav
    selftest.py           sayify + tone-map checks (no mic, no model)
  assets/
    calibration.wav       spoken sentence used to measure speaker leakage
    backchannels/*.wav    5 mastered little sounds (opt-in with --backchannels)
    fonts/                DM Sans, Inter 400/600, Geist Mono (copied from IrisesWeb, OFL)
  state/                  git-ignored: live.log, mind.log, settings.json (0600, may hold your API key)
  .venv/                  Python 3.12
```

## Changing her

- **Prompt, persona name, speech rules, tail blocks, safety wording** — `mind/bridge.ts` (labelled
  `voicePersona`, `HOW_YOU_SPEAK`, `buildVoiceTail`, …), then `./build.sh`.
- **Provider, model, key, temperature, max tokens** — dashboard → settings (saved to `state/settings.json`).
- **Tone mapping, streamer steps, limiter/EQ** — `voice/caramel_tts.py` + `--steps`.
- **Backchannels** — `voice/make_backchannels.py`; **calibration sentence** — `./run.sh --say "<sentence>"
  --no-play --out assets/calibration.wav`.
- **Pipeline modules** — refresh `mind/pipeline/` from IrisesWeb and rebuild if its data shapes change.

## Credits

- **Irises** and **IrisesWeb** — Lauren's Crib (criblaurens@gmail.com); pipeline modules vendored from
  IrisesWeb, credit in `NOTICE`.
- **Caramel-2** — Cloudy / naklecha; Apache 2.0. Not bundled; install from
  [github.com/naklecha/caramel-2](https://github.com/naklecha/caramel-2) and keep its NOTICE and credit
  Cloudy.
- **mlx-whisper** — MLX Whisper and OpenAI Whisper checkpoints.

Your chats and state are not stored beyond the running sidecar's memory; the logs on disk (`state/*.log`)
contain transcripts, and `state/settings.json` may hold your provider API key — both are git-ignored.
