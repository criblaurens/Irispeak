# Vendored Irises pipeline

These files are copied **unmodified** from `criblaurens/IrisesWeb` at commit `edfbf83` so Irispeak
can run standalone without the web repo. Nothing in this folder was edited; all voice adaptation
lives in `../bridge.ts`.

- `shared/` — `types`, `affect` (gauges, mood drift), `compile` (mood → directives), `clock`,
  `familiarity`, `hooks` (hook kill switch), `envelope` (streaming JSON reader + normalisation),
  `wheel` (feeling wheel), `canned` (floor line), `limits` (types/constants used by `llm.ts`)
- `worker/safety.ts` — crisis lexicon
- `worker/llm.ts` — IrisesWeb's streaming client (here only `normalizeUsage` is used; Irispeak's
  bridge talks to whichever OpenAI-compatible provider you configure)
- `worker/prompt/` — `persona`, `system`, `messages`, `tail`, `voice`

If IrisesWeb changes its data shapes (status fields, gauge keys), refresh these files and rebuild:
`./build.sh`.
