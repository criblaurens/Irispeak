<div align="center">

<h1 align="center">Irispeak</h1>

<b>Talk to Irises out loud.</b><br>
Her mood, her directives and her prompt pipeline, spoken through Caramel-2.

<a href="https://irises.criblaurens.com"><b>Try Irises at irises.criblaurens.com →</b></a><br>
<a href="https://github.com/criblaurens/Irises"><b>Irises on GitHub →</b></a>

<a href="https://www.apple.com/mac/"><img alt="macOS Apple Silicon" src="https://img.shields.io/badge/macOS-Apple%20Silicon-000000?style=flat-square&logo=apple&logoColor=white"></a>
<a href="https://www.python.org/"><img alt="Python 3.12" src="https://img.shields.io/badge/python-3.12-000000?style=flat-square&logo=python&logoColor=white"></a>
<a href="https://github.com/naklecha/caramel-2"><img alt="Mouth Caramel-2" src="https://img.shields.io/badge/mouth-Caramel--2-000000?style=flat-square"></a>
<a href="https://github.com/criblaurens/Irises"><img alt="Mind Irises" src="https://img.shields.io/badge/mind-Irises-000000?style=flat-square"></a>

<a href="#what-it-is">What it is</a> &nbsp;·&nbsp;
<a href="#how-it-works">How it works</a> &nbsp;·&nbsp;
<a href="#what-caramel-hears">What Caramel hears</a> &nbsp;·&nbsp;
<a href="#the-dashboard">Dashboard</a> &nbsp;·&nbsp;
<a href="#install">Install</a> &nbsp;·&nbsp;
<a href="#settings">Settings</a> &nbsp;·&nbsp;
<a href="#limits">Limits</a>

</div>

<br>

## What it is

Irispeak lets you talk to [Irises](https://github.com/criblaurens/Irises) out loud. Irises is a
personality layer for AI agents. It keeps a mood, a feeling wheel, a circadian clock and a set of
rules that turn the model's status into short directives for each reply. Irispeak puts the same
pipeline in front of [Caramel-2](https://github.com/naklecha/caramel-2), an open-source
text-to-speech model, and `mlx-whisper`, which transcribes your speech. You speak, she answers in a
human-sounding voice, and both speech models run on your Mac.

Irispeak adapts the Irises pipeline for speech and uses the released Caramel-2 and Whisper weights. The persona, affect engine,
prompt assembly, envelope reader, safety lexicon and tone mapping come from
[IrisesWeb](https://github.com/criblaurens/IrisesWeb) and sit unmodified in `mind/pipeline/`.
`mind/bridge.ts` holds the spoken adaptation. The persona is named Nora here because the voice is
hers. She runs on your own machine, so her full weather shows and the public demo mask is off.

The speech parts are local and offline. The mind needs an LLM provider. By default it calls
OpenRouter with a key already on the machine, or with one you paste into the dashboard. A local
Ollama or LM Studio endpoint also works, and then the whole loop runs offline.

Irises itself texts. You can meet her in that form at
[irises.criblaurens.com](https://irises.criblaurens.com). Irispeak is what she sounds like when she
gets a voice.

## How it works

A reply goes through four parts.

```text
you -> mic -> VAD endpoint -> Whisper -> mind sidecar -> LLM provider
                                            |
                                            |  Irises pipeline: persona, affect, clock,
                                            |  directives, status -> state
                                            v
                 one reply = one text, bubbles joined with . ... ? !
                                            |
                    strict gate, one tone name from her mood
                                            v
                     Caramel-2 (MLX, 48 kHz, streaming 320 ms chunks)
                     Master: EQ, speech-only gain, soft-knee limiter
                                            v
                    speakers  <-- Player     (barge-in watches the mic)
```

### The mind

`mind/bridge.ts` runs as a small HTTP and SSE sidecar on `127.0.0.1:8765`. It imports the Irises
pipeline from `mind/pipeline/` and changes only what the spoken setting needs. The persona keeps her
IELTS band five English and grammar slips. Typing habits are dropped: no shorthand, emoji, typos,
caps, stretched letters or digits. Numbers are written as words. The hermes tool, visitor budget
and install pitch from the demo are removed.

The bridge serves `/turn` and streams the reply envelope back as server-sent events. The envelope
has four keys: `confidence_level`, `tool_calls`, `bubbles` and `status`. Bubbles are read as they
complete with IrisesWeb's own `readPartial`. When the `bubbles` array closes, the bridge emits
`bubblesdone` before the status object has finished streaming. Her state is updated after each
turn with IrisesWeb's rules: `advanceAffect`, `pushHook`, the `meta_prompt` note, intent and turns.
The state lives in memory for one run, with no database.

Her weather picks one tone name for the reply through `tone_for()`. Joyful maps to happy or
excited, thoughtful or pensive to thinking, sad or mad to serious, scared to thinking or serious,
and everything else to normal. The name goes to Caramel's engine as its `style` argument, which is
the same parameter `caramel.py --tone happy` passes. Caramel's own table turns that name into its
conditioning. Irispeak does not write or print the tone text.

### One reply, one request

Caramel receives the whole reply as a single request. It does not receive one request per bubble.
`sayify()` cleans each bubble, then `join_bubbles()` closes each bubble boundary with punctuation
chosen from what the bubble does. A question ends with `?`, an interjection or exclamation with
`!`, a soft sound or trailing off with `...`, and a plain statement with `.` Marks already present
are kept. The joined text is one utterance.

```text
bubbles:  "oh hey"  "you found me"  "so what you doing up this late?"
joined:   oh hey! you found me. so what you doing up this late?
```

One request avoids repeated start and stop seams and repeated artefacts. It costs about 0.3 to
0.8 s more before the first sound, because the request waits for the bubbles array to close.

### The mouth

`voice/caramel_tts.py` drives Caramel-2 through MLX. `Voice.stream()` generates audio in 320 ms
chunks. Chunked vocoder decoding with state is bit-identical to a full decode in our test, with a
maximum difference of 2e-6. Caramel's `stream()` path skips the mastering that `generate()` does, so
`Master` rebuilds it for streaming. It carries the same 72 Hz highpass and +1 dB 2.7 kHz presence
biquad across chunks, feeds the loudness gain only from speech chunks, and uses a soft-knee limiter
that is linear below 0.78 and approaches 0.93. A quiet chunk keeps the current gain, so hiss is not
amplified. Output lands at -16.0 to -16.3 LUFS, which matches mastered `generate()` at -16.0.

### Ears and interruption

`webrtcvad` with an energy floor finds speech, and 420 ms of quiet ends your turn. The app keeps
240 ms of pre-roll so a first syllable is not clipped. Whisper runs on a normalised copy of the
utterance. Base is the default model, and `--stt tiny` is about twice as fast.

Barge-in needs a threshold, because on built-in speakers the microphone hears her as well as you.
At start-up the app records the room, plays `assets/calibration.wav` once and measures how loud
her voice leaks into the mic. The threshold sits 6 dB above the 95th percentile of that leak and is
capped at -18 dBFS, so a knock during calibration cannot disable the feature. When her speech is
playing, 150 ms of sustained speech above the threshold fades her out over 40 ms, drops queued
audio and turns the onset frames into your next utterance. Headphones make this reliable. On
speakers you need to talk close and a little louder. `--no-barge-in` turns the feature off.

The dashboard button `stop listening` pauses the input stream itself, so the macOS microphone
indicator goes off. It also drops the current utterance and disarms barge-in, and any reply already
playing finishes. `start listening` resumes the stream and resets the segmenter.

### The input gate

Every text sent to Caramel passes `caramel_safe()` and then `assert_caramel_supported()`. The gate
keeps ASCII letters, spaces, the marks `. , ' ? !`, numbers written as words, and the three native
pause tags `<p:200>`, `<p:500>` and `<p:900>`. It removes quotes, brackets, markdown, colons,
semicolons, hyphens, digits, emoji and every other tag and symbol. Runs of `??` or `!!` collapse to
one mark, and an ellipsis is capped at three dots. The validator runs on the final string and raises
instead of sending something outside the list.

Written laughs such as `haha` and `hehe` are removed, because Caramel adds real laughs and breaths
itself when a line calls for them. Some filler sounds make Caramel say a stray syllable at the start
of a line. In our tests `hmm,` came out as "E-phome.", `ugh,` as "Ika" and `haha,` as "I have a".
The gate maps those sounds to `um`, which Caramel handles cleanly, or drops them. The Irises prompt
uses the same rules. It offers only the safe sound words (`um, uh, oh, well, wait, ah, eh`), lists
the punctuation allowed, and tells her never to write a laugh, breath or stage direction.

## What Caramel hears

Caramel-2 supports a small set of syntax. This is what the release and the model page state, and
what Irispeak uses.

| Input | Caramel-2 support | Irispeak handling |
| --- | --- | --- |
| Tone | six names: normal, thinking, happy, excited, serious, shout | one name per reply, passed as the engine `style` argument; `--tone` picks it for `--say`, mood picks it live |
| Pause inside a bubble | `<p:200>`, `<p:500>`, `<p:900>` only, as hints | allowed by the gate and taught in the prompt; a trailing tag on a bubble is dropped so the joined punctuation carries the beat |
| Hesitation | no markup: `um`, `uh`, trailing `...`, repeated words | kept as written |
| Laughs and breaths | not written; the model adds them itself | prompt forbids writing them; written laughs are stripped at the gate |
| Punctuation | comma, period, question mark, exclamation mark, apostrophe, ellipsis | the only marks the gate lets through |
| Numbers and letters | weakest area, about 1 in 10 wrong | digits become words before the gate, for example `3:30` becomes `three thirty` |
| Long replies | most word errors come from them | replies are one to three short bubbles, joined into one compact request |
| Voices | `caramel-2-female`, `caramel-2-male` | `--voice`, default female |

Caramel's six tones are rows in its own `STYLES` table. The CLI name `--tone happy` selects one row.
Irispeak hands over the name, and Caramel applies that row internally, just as `caramel.py` does.
The command line shows the tone name and the gated text, for example
`[caramel · happy] I like this song.` It does not print the tone text.

## The dashboard

![Irispeak dashboard](docs/assets/dashboard.jpg)

The dashboard is one page with no page scroll, styled after IrisesWeb: cream paper, warm ink, one
blue accent, glass panes with sharp corners, and local DM Sans, Inter and Geist Mono fonts in
`assets/fonts`. It fits at 1440x900, 1512x982 and 1280x800 in our checks. Below 1020 px wide it
becomes a scrollable stack.

- Her weather shows the mood word, the coloured core, the shift, six gauges, the compiled directive
  and a mono readout.
- This turn shows the confidence number and label, intent, turn shape, hook, epistemic trigger,
  looseness, bubble cap and her note.
- To the mouth shows the exact gated text Caramel receives for recent replies, with tone name and
  length.
- Logs shows every line the app prints, forwarded over `POST /log`, plus the mind's own lines:
  timings, provider errors, settings saves and listening changes. It keeps 700 lines and streams
  live.
- The machine shows clock, cycle, familiarity, turns, model, first-bubble time, total time, tokens
  and cost.
- The conversation card holds her bubbles in grey on the left and yours in blue on the right. The
  voice pill at the bottom draws a live audio wave: calm while listening, more active while thinking
  and widest while she speaks.
- The header has the status pill, clock, live indicator, `stop listening` or `start listening`, and
  `settings`. Settings opens as a glass modal that closes with Escape or the close button.

Dashboard data such as gauges and mood stays on the dashboard. It does not go to Caramel.

## Install

Requirements: an Apple Silicon Mac, about 5 GB free, `uv`, `ffmpeg` and Node 20 or newer. Built and
measured on an M2 with 16 GB.

```bash
# 1. Irispeak
git clone https://github.com/criblaurens/Irispeak.git
cd Irispeak
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements.txt

# 2. Caramel-2, once. Its weights are about 2.2 GB and are not bundled here.
git clone https://github.com/naklecha/caramel-2.git ../caramel-2
cd ../caramel-2
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements.txt
.venv/bin/hf download naklecha/caramel-2 config.json tokenizer.json model.safetensors vocoder.safetensors voices.safetensors --local-dir weights
cd ../Irispeak

# 3. Run
./run.sh
```

`mind/bundle.mjs` is committed, so the first run needs no build step. Set `CARAMEL_ROOT` if
Caramel-2 lives elsewhere. Whisper downloads its model once at first warm-up, about 150 MB for
`base`.

The first start takes about 8 to 10 s. Open [http://127.0.0.1:8765/](http://127.0.0.1:8765/) for
the dashboard. It stops when the app stops.

### Flags

| Flag | Effect |
| --- | --- |
| `--say "text"` | Speak only, with no mind or ears. Writes to `generations/` or `--out`. |
| `--hear in.wav --out out.wav` | Transcribe a recorded file, run one turn, write her reply audio. |
| `--text` | Type instead of using the microphone. |
| `--voice caramel-2-female` or `caramel-2-male` | Voice. Default is female. |
| `--tone normal, thinking, happy, excited, serious, shout` | Tone for `--say`. Live turns take the tone from her mood. |
| `--stt tiny`, `base` or `small` | Whisper model. Default is base. |
| `--steps N` | Caramel flow steps. Default 10. Seven is faster, 16 is slower and slightly better. |
| `--model ID` | Sets the default model when `state/settings.json` does not exist yet. |
| `--no-barge-in` | Do not listen while she speaks. |
| `--no-calibrate` | Skip the speaker leak calibration. |
| `--end-silence MS` | Quiet in ms before your turn ends. Default 420. |
| `--backchannels` | Play a short sound while she thinks. Off by default. |
| `--verbose` | Add speech-to-text timing lines to the logs. |
| `--port N` | Sidecar port. Default 8765. |
| `--reset` | Clear the conversation before starting. |

## Settings

The settings window talks to the local sidecar. Provider presets fill the base URL for OpenRouter,
DeepSeek, OpenAI, Groq, Together, Fireworks, Ollama, LM Studio or a custom OpenAI compatible
endpoint. The API key is saved to `state/settings.json` with mode `0600`. It is not returned by
`/settings`, not shown again and not logged. It goes only to the base URL you chose. Leave the key
field blank to keep the saved key, or tick clear to remove it.

A key typed into the dashboard is optional. Without one the bridge falls back to environment
variables such as `OPENROUTER_API_KEY` or `DEEPSEEK_API_KEY`, or to a sibling
`../IrisesWeb/.dev.vars` file. The form shows which source is in use, and local endpoints need no
key. The model field accepts typed text, or `load models` fetches `{baseUrl}/models` with your key.
Temperature and max tokens are sent each turn. Saved settings apply on the next turn. The default
is OpenRouter `deepseek/deepseek-v4.1-flash-1017`, temperature 1.0 and max 500 tokens. Voice
settings stay on the command line.

## Latency

Measured on an M2 with 16 GB.

| Part | Measured |
| --- | --- |
| Caramel load | 1.3 to 1.9 s, once per process |
| Caramel stream, first sound | about 0.3 to 0.5 s at 10 steps |
| Caramel speed and memory | about 0.8x realtime streaming, 1.54 GB peak |
| Whisper base per utterance | 0.11 to 0.83 s, usually 0.15 to 0.3 s |
| Mind first token | 0.9 to 1.9 s on the default model |
| Mind total per turn | 1.9 to 3.0 s, about $0.0002 to $0.001 on OpenRouter |
| End of your speech to her first sound | about 2.0 to 3.2 s |
| Barge-in fade | 40 ms |
| Output loudness | -16.0 to -16.3 LUFS at peak -0.6 dBFS |
| Steps, DNSMOS on three lines | 7: OVRL 2.03, BAK 2.87. 10: 2.39, 3.58. 16: 2.18, 3.45 |

The reply waits for the bubbles array to close, so the first sound comes later than a per-bubble
stream would. A faster model such as `qwen/qwen3.7-flash` reaches first token in 0.5 to 0.9 s in our
test, but its replies read plainer.

## Limits

- Speech runs offline. The mind does not, unless you point settings at a local endpoint. A local
  model that rejects `response_format` gets one retry without the optional fields, and the envelope
  parser then depends on the model still returning JSON.
- Most of the delay comes from the provider's first token. The local mouth is faster than the mind.
- Barge-in on built-in speakers is less reliable than on headphones, because her own voice leaks
  into the microphone. The app has no echo cancellation. It calibrates a threshold instead.
- A 420 ms pause ends your turn. A long pause mid-sentence splits the thought into two turns.
- There is no memory across runs. State and history live in memory in the sidecar, and a restart
  starts a fresh conversation.
- Caramel-2 speaks English only. The voice sounds best on short lines. In its own evaluation, long
  replies cause 59% of word errors and numbers and letters are wrong about 10% of the time.
- Whisper can mishear a quiet or clipped start. The app sends a "did not catch that" line to the
  logs and keeps listening.
- The syntax gate normalises some fillers. `hmm`, `ugh`, `mhm`, `umm`, `err` and similar become
  `um`, and written laughs are removed. An unsupported tag never reaches Caramel, but a normalised
  word may sound different from the original line.
- Only macOS on Apple Silicon is tested. The speech stack depends on MLX, and a port to CUDA or
  PyTorch has not been tried.
- A hard kill with `-9` can leave the sidecar running. `pkill -f mind/bundle.mjs` stops it. Logs are
  in `state/mind.log`.

## FAQ

### How is this different from Irises?

Irises makes an agent text like a person. Irispeak gives the same Irises mind a spoken voice,
through Whisper and Caramel-2, with a local dashboard, interruption and a microphone button. The
Irises engine stays as it is. Irispeak is a separate voice companion.

### Why does the command line print only a tone name?

The line `[caramel · happy] I remembered our walk.` shows the tone name Caramel was given
and the gated text it received. Irispeak passes that name as Caramel's `style` argument, exactly as
`caramel.py --tone happy` does. Caramel's own code builds its tone conditioning from the name. No
tone text is written or sent by Irispeak.

### Can I type or send a file instead of talking?

Yes. `./run.sh --text` runs a typed loop through the same mind, gate and voice. `./run.sh --hear
in.wav --out out.wav` transcribes one recorded line and writes her reply audio without playback.

### Can I run it without network?

The ears and mouth run offline. For the mind, choose a local OpenAI compatible endpoint such as
Ollama or LM Studio in settings. If the provider needs no key, the key field can stay empty.

### Where is my data?

Speech stays on the Mac. Conversation text goes to the provider base URL in settings. The API key
lives only in `state/settings.json` if you save one there. Logs are local, in `state/live.log` and
`state/mind.log`. Conversation state is kept in memory for the run. `state/`, `generations/` and
the virtual environment are git-ignored.

## Files

```text
Irispeak/
  README.md
  NOTICE                credits for Irises and Caramel-2
  run.sh                ./run.sh with flags
  build.sh              rebuilds mind/bundle.mjs
  package.json          esbuild for the build
  requirements.txt      Python pins for the voice layer
  docs/assets/          dashboard screenshot
  mind/
    bridge.ts           spoken adaptation, settings, logs, SSE server
    bundle.mjs          built sidecar, committed
    dashboard.html      one-screen console at port 8765
    pipeline/           IrisesWeb pipeline modules, unmodified
  voice/
    app.py              modes, turn loop, voice worker, log pump
    audio.py            mic, VAD, segmenter, barge detector, player, calibration
    caramel_tts.py      Voice.stream, Master, prompt_for, tone_for, safe_tone
    sayify.py           sayify, join_bubbles, caramel_safe, assert_caramel_supported
    stt.py              mlx-whisper wrapper
    mind_client.py      spawns the sidecar, SSE client, log and mouth events
    make_backchannels.py
    selftest.py         checks without mic or model
  assets/
    calibration.wav     sample for speaker leak calibration
    backchannels/       short sounds for --backchannels
    fonts/              DM Sans, Inter, Geist Mono from IrisesWeb
  state/                git-ignored logs and settings
```

## Contributing

Issues and pull requests are welcome. If a document confused you, that is a bug too. Before a pull
request, run the self test and rebuild if you changed the bridge.

```bash
.venv/bin/python voice/selftest.py
./build.sh
```

Keep `mind/pipeline/` identical to IrisesWeb. Put voice changes in `mind/bridge.ts`. If a text
reaches Caramel with unsupported syntax, that is a bug in `caramel_safe` or
`assert_caramel_supported`. Include the exact string.

## Credits

- [Irises](https://github.com/criblaurens/Irises) and IrisesWeb by Lauren's Crib. Try Irises at
  [irises.criblaurens.com](https://irises.criblaurens.com). The persona, feeling wheel, affect
  engine, prompt pipeline, envelope reader and safety lexicon in `mind/pipeline/` come from
  IrisesWeb. Irises is MIT licensed.
- [Caramel-2](https://github.com/naklecha/caramel-2) by Cloudy ([cloudy.so/caramel](https://cloudy.so/caramel)),
  Apache 2.0. It is not bundled. Install it from its repository and Hugging Face, and keep its
  NOTICE and credit to Cloudy.
- `mlx-whisper` with OpenAI Whisper checkpoints.
- DM Sans, Inter and Geist Mono, copied from IrisesWeb, under the SIL Open Font License 1.1.

The attribution text is in [NOTICE](NOTICE).

<div align="center">

Irispeak · the voice distillation of [Irises](https://github.com/criblaurens/Irises) ·
[irises.criblaurens.com](https://irises.criblaurens.com)

2026 © Lauren's Crib

</div>
