<div align="center">

<a href="https://github.com/criblaurens/Irispeak">
  <img src="docs/assets/irispeak-logo.png" alt="Irispeak" width="360">
</a>

<b>The voice distillation of Irises.</b><br>
Irispeak gives Irises a mouth. Her mood, her directives and her mind, spoken out loud through Caramel-2.

<a href="https://irises.criblaurens.com"><b>Try Irises live at irises.criblaurens.com →</b></a><br>
<a href="https://github.com/criblaurens/Irises"><b>Irises on GitHub →</b></a>

<a href="https://www.apple.com/mac/"><img alt="macOS Apple Silicon" src="https://img.shields.io/badge/macOS-Apple%20Silicon-000000?style=flat-square&logo=apple&logoColor=white"></a>
<a href="https://www.python.org/"><img alt="Python 3.12" src="https://img.shields.io/badge/python-3.12-000000?style=flat-square&logo=python&logoColor=white"></a>
<a href="https://github.com/naklecha/caramel-2"><img alt="Mouth Caramel-2" src="https://img.shields.io/badge/mouth-Caramel--2-000000?style=flat-square"></a>
<a href="https://github.com/criblaurens/Irises"><img alt="Mind Irises" src="https://img.shields.io/badge/mind-Irises-000000?style=flat-square"></a>
<a href="#contributing"><img alt="PRs welcome" src="https://img.shields.io/badge/PRs-welcome-000000?style=flat-square"></a>

<a href="#what-irispeak-is">What Irispeak is</a> &nbsp;·&nbsp;
<a href="#how-it-works">How it works</a> &nbsp;·&nbsp;
<a href="#voice-syntax">Voice syntax</a> &nbsp;·&nbsp;
<a href="#the-dashboard">Dashboard</a> &nbsp;·&nbsp;
<a href="#install">Install</a> &nbsp;·&nbsp;
<a href="#settings">Settings</a> &nbsp;·&nbsp;
<a href="#faq">FAQ</a>

</div>

<br>

## What Irispeak is

**Irispeak is the voice distillation of [Irises](https://github.com/criblaurens/Irises).** Irises is an open-source personality layer that gives an AI agent a real mood, a feeling wheel, clock-driven directives and a voice that stays hers. Irispeak takes that exact pipeline and lets you **talk to her out loud**: you speak, she listens, thinks with Irises and answers in a real, human-sounding voice, entirely on your own Mac.

This is a distillation of the *pipeline*, not of model weights. Her persona, affect engine, prompt assembly, envelope contract, safety lexicon and mood-to-tone mapping are the ones from [IrisesWeb](https://github.com/criblaurens/IrisesWeb), vendored unmodified under `mind/pipeline/`. Her mouth is [Caramel-2](https://github.com/naklecha/caramel-2) by Cloudy, a 1.1B open-source text-to-speech model that laughs, hesitates and breathes like a person. Her ears are `mlx-whisper`. Everything runs locally on Apple Silicon, offline except for the mind's LLM provider.

You can meet Irises first in her own shape at **[irises.criblaurens.com](https://irises.criblaurens.com)**, and read her full story in the **[Irises repository](https://github.com/criblaurens/Irises)**. Irispeak is what she sounds like when she gets a voice.

<table>
<tr>
<td width="33%" valign="top">
<b>A real mind, not a chat wrapper</b><br>
The Irises affect engine runs every turn: six gauges, the Willcox feeling wheel, mood shift, circadian clock, familiarity band, hook kill switch, and code-compiled directives. Her weather is visible in the dashboard and shapes how she talks.
</td>
<td width="33%" valign="top">
<b>A real voice, not a screen reader</b><br>
Caramel-2 on MLX: 48 kHz, streaming, two voices, six tones, native pause tags, hesitations and stutters. Streaming starts speaking in about a third of a second; one request per reply keeps the whole line in one continuous take.
</td>
<td width="33%" valign="top">
<b>One screen, nothing hidden</b><br>
The dashboard is a single IrisesWeb-style glass console: conversation, her weather, this turn, the exact text Caramel receives, every log line, and the machine readouts. No page scrolling, no black boxes.
</td>
</tr>
<tr>
<td width="33%" valign="top">
<b>It hears you, then it interrupts</b><br>
VAD endpointing, Whisper transcription, speaker-leak calibration and barge-in: speak while she talks and she stops on a 40 ms fade. <code>stop listening</code> really pauses the microphone input stream.
</td>
<td width="33%" valign="top">
<b>Any OpenAI-compatible provider</b><br>
OpenRouter, DeepSeek, OpenAI, Groq, Together, Fireworks, a local Ollama or LM Studio endpoint, or any custom base URL. Model, API key, temperature and token cap are editable live from the dashboard; the key is stored locally at 0600 and never logged.
</td>
<td width="33%" valign="top">
<b>Strict about what Caramel hears</b><br>
A last-mile syntax gate allows only what Caramel-2 natively understands: plain words, its supported punctuation, number words and the three native pause tags. Tone is passed as one of its six tone names. No unsupported markup ever reaches the model.
</td>
</tr>
</table>

> [!NOTE]
> **Speech is local, the mind is a call.** Caramel-2 and Whisper run on your Mac with no network. The Irises mind calls the OpenAI-compatible provider you configure (OpenRouter by default, using a key already on the machine or one you paste into the dashboard). Point it at a local endpoint and the whole loop is offline.

## How it works

One reply is a loop through four parts.

```text
you ──▶ mic ──▶ VAD endpoint ──▶ Whisper ──▶ mind sidecar ──▶ OpenAI-compatible provider
                                                │  (Irises pipeline: persona, affect, clock, directives,
                                                │   envelope reader, status → state)
                                                ▼
                       one reply = one text (bubbles joined with . ... ? !)
                                                │
                       strict gate (caramel_safe) + tone name from her mood
                                                ▼
                         Caramel-2 (MLX, 48 kHz, streaming 320 ms chunks)
                              Master EQ + speech-only gain + soft-knee limiter
                                                ▼
                          Player ──▶ speakers  ·  barge-in watches every mic frame
```

### The mind

`mind/bridge.ts` runs as a tiny local HTTP + SSE sidecar on `127.0.0.1:8765`. It imports the Irises pipeline from `mind/pipeline/` (a verbatim copy of the IrisesWeb modules, see [Credits](#credits)) and adapts only the mouth:

- **Persona** — the Irises character, named Nora for the spoken app, with her full weather (no public-demo mask) because this is her own machine.
- **Speaking rules** — Irises' IELTS-band-five English and grammar slips stay; the typing artefacts go. No shorthand, emoji, typos, caps, stretched letters or digits. Numbers are words.
- **Caramel syntax** — she is taught Caramel-2's native habits: `<p:200>`/`<p:500>`/`<p:900>` pause tags, hesitation written as it is said (`um`, `...`, repeated words), never a written laugh or breath (Caramel adds those itself), and never stage directions or tags.
- **Environment** — the public-demo hermes, visitor budget and install pitch are dropped; the tool contract is replaced by plain spoken replies.
- **State** — `POST /turn` streams a JSON envelope (`confidence_level`, `tool_calls`, `bubbles`, `status`). The bridge reads bubbles out as they complete, emits `bubblesdone` the moment the array closes, and updates her affect state from `status` with IrisesWeb's own rules: `advanceAffect`, `pushHook`, `meta_prompt` as note, intent, turns.

The weather she carries into each reply drives `tone_for()` — `joyful → happy/excited`, `thoughtful/pensive → thinking`, `sad/mad → serious`, `scared → thinking/serious`, else `normal` — and the chosen **tone name** is passed to Caramel's own engine as its `style` argument. The exact conditioning for that tone is Caramel's code path, the same one `caramel.py --tone happy` uses.

### The mouth

`voice/caramel_tts.py` drives Caramel-2 through MLX. `Voice.stream()` generates in 320 ms chunks; chunked vocoder decoding is bit-identical to a full-utterance decode (max difference 2e-6). A streaming `Master` recreates what `generate()` does to a finished file:

- the same 72 Hz highpass and +1 dB 2.7 kHz presence biquad, state carried across chunks;
- a loudness gain fed only by speech-bearing chunks, so a quiet pause never raises the hiss;
- a soft-knee limiter (linear below 0.78, ceiling 0.93) instead of a global saturator.

The result lands at −16.0 to −16.3 LUFS, matching mastered `generate()` output.

### One request per reply

The Irises bubbles are **not** sent to Caramel one by one. `readPartial` reads them as they stream in, and when the `bubbles` array closes the bridge emits `bubblesdone`. `sayify()` cleans each bubble, `join_bubbles()` closes every boundary with punctuation chosen from what the bubble is doing (`?` question, `!` exclamation/interjection, `...` soft sound or trailing off, `.` plain statement), and the whole reply goes to Caramel as **one** request.

```text
bubbles:  "oh hey"  "you found me"  "so what you doing up this late?"
joined:   oh hey! you found me. so what you doing up this late?
```

`--say`, `--text`, `--hear` and live conversation all share the same path. `--tone` on the CLI picks one of the six tones for `--say`; live picks it from her mood. The CLI labels it by name only — `[caramel · happy] <text>` — and never prints a tone descriptor.

### The ears

- **Endpointing** — `webrtcvad` plus an energy floor measured at start-up; 420 ms of quiet ends your turn (tunable with `--end-silence`). 240 ms of pre-roll is kept so the first syllable is not clipped.
- **Transcription** — `mlx-whisper` base by default (`--stt tiny|base|small`); quiet mic input is normalised before it is handed to Whisper.
- **Barge-in** — at start-up the app records the room, plays `assets/calibration.wav` once and measures how loud her own voice leaks into the mic. The barge threshold sits 6 dB above the p95 leak (capped so one loud knock cannot disable it). While her speech plays, 150 ms of sustained speech above that threshold fades her out over 40 ms, drops queued audio, and the onset frames become your next utterance. Headphones make interruption effortless; `--no-barge-in` turns it off.
- **Stop listening** — the dashboard button does not just mute a flag: it pauses the input stream (`Mic.pause()`), drops the current utterance and disarms barge-in while any in-flight reply finishes. `start listening` resumes the stream and resets the segmenter.

### Strict syntax gate

Everything handed to Caramel goes through `caramel_safe()` and then `assert_caramel_supported()`:

- allowed text: ASCII letters, spaces, `. , ' ? !`, numbers written as words, and exactly `<p:200>`, `<p:500>`, `<p:900>`;
- everything else — quotes, brackets, markdown, colons, semicolons, hyphens, digits, emoji, other tags — is removed before the gate;
- runs of `??`/`!!` collapse, ellipses cap at `...`, written laughs (`haha`, `hehe`) are dropped;
- filler sounds Caramel garbles (`hmm`, `hm`, `mhm`, `mmm`, `umm`, `err`, `ugh`) are normalised to the supported `um`;
- `assert_caramel_supported()` validates the final text and raises rather than ever sending something unsupported.

The Irises prompt was tightened to the same list: punctuation is exactly the five marks above (plus three-dot ellipsis), numbers are words, pause tags are allowed and only those, and the sound-word list is the safe one (`um, uh, oh, well, wait, ah, eh`).

## Voice syntax

What Caramel-2 natively understands, and what Irispeak uses:

| | what to write | how Irispeak handles it |
|---|---|---|
| **Tone** | the six native tones: `normal`, `thinking`, `happy`, `excited`, `serious`, `shout` | `--tone` on the CLI (`--say`), or `tone_for(mood)` live; passed as the tone name, one per reply |
| **Pause inside a bubble** | `<p:200>`, `<p:500>`, `<p:900>` only | allowed by the gate and taught in the prompt; a trailing tag on a bubble is dropped so the joined boundary punctuation carries the beat |
| **Hesitation** | no markup: `um`, `uh`, a trailing `...`, a repeated word (`I... I think so`) | written naturally, preserved |
| **Laughs and breaths** | never written — Caramel adds them when a line calls for them | prompt forbids `haha`/`*laughs*`/`(sighs)`; written laughs are stripped at the gate |
| **Punctuation** | comma, period, question mark, exclamation mark, apostrophe, three dots | the only marks the gate lets through |
| **Numbers and letters** | weakest spot (about 1 in 10 wrong) | digits are converted to words before the gate (`3:30` → `three thirty`) |
| **Long replies** | source of most word errors | replies are 1–3 short bubbles, joined into one compact request |
| **Voices** | `caramel-2-female` (default), `caramel-2-male` | `--voice` |

Caramel-2's six tones are outcomes of its own `STYLES` table: `--tone happy` is Caramel's name for one row of that table. Irispeak never writes that row's text itself — it hands over the tone **name**, exactly as `caramel.py --tone happy` does.

## The dashboard

![Irispeak dashboard](docs/assets/dashboard.jpg)

One page, no page scroll, in the IrisesWeb language: creme paper, warm ink, one blue accent, liquid-glass windows with sharp corners, specular rims and sheen, and the same local DM Sans, Inter and Geist Mono fonts (vendored in `assets/fonts`).

- **her weather** — mood word, coloured wheel core, shift, six gauges (mood, anxiety, warmth, social battery, patience, rapport), the compiled directive, and the green mono readout `>> mood: word / core / shift`.
- **this turn** — big confidence number with readout label and meter, intent, turn shape, hook, epistemic trigger, looseness, bubble cap, and her note to herself.
- **to the mouth** — the exact gated text Caramel gets for the last replies, with the tone name and length. (Dashboard data like gauges and mood never goes to Caramel.)
- **logs** — every line the app prints forwarded over `POST /log`, plus the mind's own lines: per-turn first-token / first-bubble / total timings, provider errors, settings saves, listening control. Ring buffer of 700 lines, live over SSE, and included in a new page's snapshot.
- **the machine** — clock, cycle day/load, familiarity, turns, model, first-bubble and full-reply times, tokens and cost.
- **conversation** — IrisesWeb's round chat card: your bubbles in blue on the right, hers in grey on the left, a three-dot thinking bubble, and a voice pill with a **live audio-wave canvas** that stays calm while listening, livens while thinking and fills while she speaks.
- **header** — status pill (`listening` / `thinking` / `speaking` / `paused`), clock, live indicator, **stop listening / start listening**, and **settings** (opens as a glass modal; Esc or × closes).

The layout fits without scroll at 1440×900, 1512×982 and 1280×800; below 1020 px wide it falls back to a scrollable stack for phones.

## Install

### Requirements

| | |
|---|---|
| **Mac** | Apple Silicon (M1 and later). Built and measured on an M2, 16 GB. |
| **Disk** | ~5 GB free (Caramel-2 weights are ~2.2 GB). |
| **Tools** | [`uv`](https://docs.astral.sh/uv/), `ffmpeg` (`brew install ffmpeg`), Node 20+ to run the sidecar. |
| **Python** | 3.12, created in `.venv` by `uv`. |
| **Network** | Only for the first install and for the mind's LLM provider. Speech runs offline. |

### 1. Irispeak

```bash
git clone https://github.com/criblaurens/Irispeak.git
cd Irispeak
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements.txt
```

`mind/bundle.mjs` is committed, so no build step is needed to run. After editing `mind/bridge.ts`, run `./build.sh` (uses a local `esbuild`, or `npm install` first; a global `esbuild` works too).

### 2. Caramel-2 (one time)

Irispeak expects Caramel-2 beside it at `../caramel-2` with weights downloaded. The model is not bundled here.

```bash
git clone https://github.com/naklecha/caramel-2.git ../caramel-2
cd ../caramel-2
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements.txt
.venv/bin/hf download naklecha/caramel-2 config.json tokenizer.json model.safetensors vocoder.safetensors voices.safetensors --local-dir weights
cd ../Irispeak
```

Put Caramel-2 anywhere else and point at it with `CARAMEL_ROOT=/path/to/caramel-2`. Whisper's model downloads once on the first warm-up (about 150 MB for `base`).

### 3. Run

```bash
./run.sh
```

The first start takes about 8–10 seconds: sidecar, Caramel-2 load (1.3–1.9 s), Whisper warm-up, and a 1-second microphone/speaker calibration. Then just talk.

Open **http://127.0.0.1:8765/** for the dashboard while the app runs; it disappears when you stop the app. `Ctrl-C` says bye cleanly.

### Flags

| flag | what it does |
|---|---|
| `--say "text"` | TTS only, no mind, no ears. Writes `generations/say-…wav` or `--out`. |
| `--hear in.wav --out out.wav` | Recorded utterance in, her gated reply audio out (no playback). |
| `--text` | Typed conversation instead of the microphone. |
| `--voice caramel-2-female\|caramel-2-male` | Voice. Default female. |
| `--tone normal\|thinking\|happy\|excited\|serious\|shout` | Tone for `--say`; live turns take the tone from her mood. |
| `--stt tiny\|base\|small` | Whisper size. Base is the default. |
| `--steps N` | Caramel flow steps. Default 10; 7 is faster, 16 is max quality. |
| `--model ID` | Seeds the default model when no `state/settings.json` exists yet. |
| `--no-barge-in` | Turn-taking only; do not listen while she speaks. |
| `--no-calibrate` | Skip speaker-leak calibration. |
| `--end-silence MS` | Quiet needed to end your turn. Default 420 ms. |
| `--backchannels` | Play a short "mm-hmm" while she thinks (off by default; read as glitches). |
| `--verbose` | Adds STT timing lines to the logs. |
| `--port N` | Sidecar port. Default 8765. |
| `--reset` | Clear the conversation before starting. |

## Settings

Open **settings** in the dashboard header. It talks only to the local sidecar.

- **provider** presets fill the base URL: OpenRouter (default), DeepSeek, OpenAI, Groq, Together, Fireworks, Ollama (`http://127.0.0.1:11434/v1`), LM Studio (`http://127.0.0.1:1234/v1`), or any custom OpenAI-compatible endpoint.
- **api key** — saved to `state/settings.json` with mode `0600`. It is never returned by `/settings`, never shown again, never logged, and sent only to the base URL you chose. Leave the field blank to keep the saved key; tick *clear saved key* to remove it. Without a saved key, the bridge falls back to environment variables (`OPENROUTER_API_KEY`, `DEEPSEEK_API_KEY`, `OPENAI_API_KEY`, `GROQ_API_KEY`, `TOGETHER_API_KEY`) or a sibling `../IrisesWeb/.dev.vars` / `.env` if present; the form shows which source is in use. Local endpoints need no key.
- **model** — type it or press *load models* to fetch `{baseUrl}/models` with your key.
- **temperature / max tokens** — sent on every turn. Saved settings apply to the **next turn**; no restart.

The default is OpenRouter `deepseek/deepseek-v4.1-flash-1017` at temperature 1.0, max 500 tokens. Voice settings (`--steps`, `--voice`, `--stt`, mic/barge options) stay on the CLI.

## Models and latency

Measured on this M2 / 16 GB:

| piece | measured |
|---|---|
| Caramel-2 load | 1.3–1.9 s, once per process |
| Caramel stream first sound | ~0.3–0.5 s at 10 steps |
| Caramel speed | ~0.8× realtime streaming; no simulated playback starvation at 7 or 10 steps |
| Caramel memory | 1.54 GB peak |
| Whisper-base on an utterance | 0.11–0.83 s (usually ~0.15–0.3 s); `tiny` is ~2× faster |
| Mind first token | 0.9–1.9 s on deepseek-v4.1-flash-1017 |
| Mind total | 1.9–3.0 s; ≈ $0.0002–$0.001 per turn on OpenRouter |
| Endpoint wait | 420 ms of quiet (`--end-silence`) |
| **End of your speech → her first sound** | **≈ 2.0–3.2 s** (one request per reply waits for the bubbles array to close) |
| Barge-in fade | 40 ms |
| Loudness | −16.0 to −16.3 LUFS, peak −0.6 dBFS (matches mastered `generate()` at −16.0) |
| Streaming steps (DNSMOS, three lines) | 7: OVRL 2.03 / BAK 2.87 · **10: 2.39 / 3.58** · 16: 2.18 / 3.45 |

Provider latency varies by model. `--model qwen/qwen3.7-flash` is faster (0.5–0.9 s first token) but noticeably plainer. Long replies are Caramel-2's weakest spot, which is why Irispeak replies stay short and bubble-sized.

## Privacy and security

- **Speech stays on the Mac.** Caramel-2 and Whisper run offline through MLX. No audio leaves the machine.
- **The mind is your provider call.** The conversation text (the Irises prompt tail plus the joined reply) goes to the OpenAI-compatible base URL configured in settings, and nowhere else.
- **The API key** lives only in `state/settings.json` (0600, git-ignored) if you paste one into the dashboard; environment and sibling-file fallbacks are read without being logged. The sidecar binds to `127.0.0.1` only.
- **Logs are local.** `state/live.log` and `state/mind.log` contain transcripts and timings; `state/settings.json`, logs and `generations/` are git-ignored.
- **State is in-memory.** The affect state and conversation history live in the sidecar for the duration of a run; restarting starts a fresh conversation. Nothing is written to a database.

## FAQ

### How is Irispeak different from Irises?

[Irises](https://github.com/criblaurens/Irises) makes an AI agent **text** like a human; you can try her at [irises.criblaurens.com](https://irises.criblaurens.com). Irispeak is her voice distillation: the same persona, affect engine and prompt pipeline, adapted to be **spoken** through Caramel-2, with ears (Whisper), a live dashboard, interruption and one screen of glass. Irispeak is not a chat product and does not replace Irises; it is Irises with a mouth.

### Why is her mind slow compared to her mouth?

Her mouth is local and fast (about 0.3 s to first sound). Her mind calls an LLM provider, and the first token arrives in about 1–2 s. That is why the reply is one request built from short bubbles; when you want snappier turns, choose a faster model or lower `--end-silence` / `--stt tiny`.

### Why does the CLI only show `[caramel · happy] text` and not the tone text?

Because Irispeak passes only the **tone name** to Caramel's engine, on the same `style` parameter `caramel.py --tone happy` uses. Caramel's own `STYLES` table handles the rest internally. The CLI shows the name and the gated text; no tone text is built, printed or injected by Irispeak.

### Why did she say something odd at the start of a reply?

Caramel-2 garbles some standalone filler sounds at the start of a line (`hmm,` came out as "E-phome", `ugh,` as "Ika", `haha,` as "I have a"). The syntax gate now maps those to the supported `um` or drops written laughs, and the Irises prompt only offers safe sound words. If you still hear an artefact, run the same line through `./run.sh --say` to separate a TTS issue from a microphone issue.

### Can I interrupt her?

Yes. With headphones, barge-in is easy: just speak while she is talking. On the built-in speakers the threshold has to sit above her echo, so talk close and a little louder, or use `--no-barge-in` and wait for her to finish. The **stop listening** button pauses the mic entirely (and the macOS mic indicator goes off); **start listening** brings it back.

### Can I type instead of talking?

`./run.sh --text` gives a typed loop through the exact same mind, gate and Caramel path, printing the same logs. It needs no microphone.

### Can I use a local model for the mind?

Yes. Pick Ollama or LM Studio in settings, or any custom base URL. The bridge retries once without `response_format`/`stream_options` if a provider rejects them; the envelope parser then relies on the model returning its JSON object. With a local model endpoint the whole loop can run offline.

### Does Irispeak work on Windows or Linux?

The speech path is built for Apple Silicon (MLX). Caramel-2 can theoretically be ported to NVIDIA/CUDA or PyTorch; only the Mac path is tested here.

### Why one request per reply instead of streaming per bubble?

Caramel-2 speaks a whole utterance more naturally than several separate requests, with fewer seams and no repeated start/stop artefacts. Irispeak still shows bubbles as soon as Irises writes them, but waits for the `bubbles` array to close, joins the bubbles with punctuation, and makes one Caramel request. The cost is about 0.3–0.8 s more before the first sound.

### What if something fails?

The mind logs the provider error to the dashboard's **logs** panel and falls back to a spoken "couldn't get that one just now" floor line when no bubbles arrived. If the sidecar lingers after a hard kill, `pkill -f mind/bundle.mjs` cleans it up; logs are in `state/mind.log`.

## Project layout

```text
Irispeak/
  README.md
  NOTICE                  credits: Irises / Lauren's Crib, Caramel-2 / Cloudy
  run.sh                  ./run.sh [flags]
  build.sh                rebuild mind/bundle.mjs
  package.json            esbuild dev dependency for ./build.sh
  requirements.txt        voice-layer pins
  docs/assets/            logo + dashboard screenshot
  mind/
    bridge.ts             spoken adaptation, settings, logs, SSE server
    bundle.mjs            built sidecar (committed)
    dashboard.html        the one-screen console at 127.0.0.1:8765
    pipeline/             vendored unmodified IrisesWeb pipeline modules
  voice/
    app.py                modes, turn orchestration, TtsWorker, log pump
    audio.py              Mic, Ear (VAD), Segmenter, BargeDetector, Player, calibrate
    caramel_tts.py        Voice.stream, Master, prompt_for, tone_for, safe_tone
    sayify.py             sayify, join_bubbles, caramel_safe, assert_caramel_supported
    stt.py                mlx-whisper wrapper
    mind_client.py        spawns the sidecar, SSE client, push_log, announce_mouth
    make_backchannels.py  regenerate assets/backchannels/*.wav
    selftest.py           sayify, gate, join, tone and validator checks (no mic, no model)
  assets/
    calibration.wav       spoken sentence used to measure speaker leakage
    backchannels/*.wav    five mastered sounds (opt-in with --backchannels)
    fonts/                DM Sans, Inter 400/600, Geist Mono (from IrisesWeb, OFL)
  state/                  git-ignored: live.log, mind.log, settings.json (0600)
```

## Contributing

Issues and pull requests are welcome. If a document confused you, that is a bug too.

Before opening a PR:

```bash
.venv/bin/python voice/selftest.py    # sayify, gate, join, tone, validator
./build.sh                            # if you touched mind/bridge.ts
```

Keep the pipeline modules in `mind/pipeline/` byte-identical to IrisesWeb; put voice adaptations in `mind/bridge.ts`. If you find a text that reaches Caramel and is not native syntax, that is a bug in `caramel_safe` or `assert_caramel_supported` — please include the exact string.

## Credits

- **Irises** and **IrisesWeb** — Lauren's Crib ([github.com/criblaurens/Irises](https://github.com/criblaurens/Irises) · [irises.criblaurens.com](https://irises.criblaurens.com)). The persona, feeling wheel, affect engine, prompt pipeline, envelope reader and safety lexicon under `mind/pipeline/` are vendored from IrisesWeb. Irises is MIT licensed.
- **Caramel-2** — [naklecha/caramel-2](https://github.com/naklecha/caramel-2) by Cloudy ([cloudy.so/caramel](https://cloudy.so/caramel)), Apache License 2.0. Not bundled: install it from the repo and Hugging Face; keep its NOTICE and credit Cloudy.
- **mlx-whisper** — MLX Whisper with OpenAI Whisper checkpoints.
- **Fonts** — DM Sans, Inter and Geist Mono, copied from IrisesWeb for the dashboard; SIL Open Font License 1.1.

See [NOTICE](NOTICE) for the attribution text.

<div align="center">

**Irispeak** · the voice distillation of [Irises](https://github.com/criblaurens/Irises) · [irises.criblaurens.com](https://irises.criblaurens.com)

2026 © Lauren's Crib

</div>
