import { DEEPSEEK_PEAK, usdOf } from '../shared/limits';
import type { Usage } from '../shared/types';
import type { LlmMessage } from './prompt/messages';

export interface LlmEnv {
  DEEPSEEK_API_KEY?: string;
  OPENROUTER_API_KEY?: string;
  DEEPSEEK_MODEL?: string;
  OPENROUTER_MODEL?: string;
  LLM_MOCK?: string;
}

export interface LlmOptions { maxTokens: number; ttfbMs?: number; temperature?: number }

export interface LlmStream {
  provider: 'deepseek' | 'openrouter' | 'mock';
  model: string;
  deltas: AsyncIterable<string>;
  usage(): Usage;
}

export class LlmUnavailable extends Error {
  override name = 'LlmUnavailable';
}

const TTFB_MS = 12_000;
const HARD_MS = 30_000;

export function normalizeUsage(u: unknown): Usage {
  const o = (u ?? {}) as Record<string, any>;
  const n = (v: unknown) => (typeof v === 'number' && Number.isFinite(v) ? v : 0);
  const tokens = {
    prompt: n(o.prompt_tokens),
    cached: n(o.prompt_cache_hit_tokens ?? o.prompt_tokens_details?.cached_tokens),
    completion: n(o.completion_tokens),
  };
  // OpenRouter reports what it charged (usage.cost, USD); DeepSeek direct reports tokens only.
  const usd = typeof o.cost === 'number' && Number.isFinite(o.cost) && o.cost >= 0 ? o.cost : usdOf(tokens, DEEPSEEK_PEAK);
  return { ...tokens, usd };
}

interface Provider {
  name: 'deepseek' | 'openrouter';
  url: string;
  key: string;
  model: string;
  extra: Record<string, unknown>;
  headers: Record<string, string>;
}

function providers(env: LlmEnv): Provider[] {
  // OpenRouter is the main provider; DeepSeek direct is the fallback.
  const out: Provider[] = [];
  if (env.OPENROUTER_API_KEY) {
    out.push({
      name: 'openrouter',
      url: 'https://openrouter.ai/api/v1/chat/completions',
      key: env.OPENROUTER_API_KEY,
      model: env.OPENROUTER_MODEL || 'deepseek/deepseek-v4.1-flash-1017',
      // Thinking counts against max_tokens on OpenRouter: left on, it can eat the whole budget and the reply comes back empty.
      // No upstream pin: an order with allow_fallbacks false strands every turn on that one provider
      // when it is unhealthy (StreamLake did this: HTTP 200, keep-alive comments only, until the TTFB
      // abort, then the floor line when no DeepSeek key is set). OpenRouter's default routing picks a
      // healthy provider in about a second; DeepSeek direct below is still the fallback if it cannot.
      extra: { reasoning: { enabled: false } },
      headers: { 'X-Title': 'Irises web demo' },
    });
  }
  if (env.DEEPSEEK_API_KEY) {
    out.push({
      name: 'deepseek',
      url: 'https://api.deepseek.com/chat/completions',
      key: env.DEEPSEEK_API_KEY,
      model: env.DEEPSEEK_MODEL || 'deepseek-flash',
      extra: { thinking: { type: 'disabled' } },
      headers: {},
    });
  }
  return out;
}

async function tryProvider(p: Provider, messages: LlmMessage[], opts: LlmOptions, fetchImpl: typeof fetch): Promise<LlmStream> {
  const ctrl = new AbortController();
  // The first-byte clock covers the first real content delta, not just the first byte:
  // both providers send keep-alive comments while a request queues, and those must not stop the fallback.
  const ttfb = setTimeout(() => ctrl.abort(), opts.ttfbMs ?? TTFB_MS);
  try {
    const res = await fetchImpl(p.url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${p.key}`, ...p.headers },
      body: JSON.stringify({
        model: p.model,
        messages,
        stream: true,
        stream_options: { include_usage: true },
        temperature: opts.temperature ?? 1.0,
        max_tokens: opts.maxTokens,
        response_format: { type: 'json_object' },
        ...p.extra,
      }),
      signal: ctrl.signal,
    });
    if (!res.ok || !res.body) throw new Error(`${p.name} ${res.status}`);
    const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
    let usage: Usage = { prompt: 0, cached: 0, completion: 0, usd: 0 };
    let buf = '';
    let ended = false;
    let finish: string | null = null;

    /** The next content delta, or null once the stream is over. Throws on an upstream error object. */
    const nextDelta = async (): Promise<string | null> => {
      for (; ;) {
        let nl: number;
        while ((nl = buf.indexOf('\n')) >= 0) {
          const line = buf.slice(0, nl).trim();
          buf = buf.slice(nl + 1);
          if (!line.startsWith('data:')) continue;
          const data = line.slice(5).trim();
          if (data === '[DONE]') { ended = true; buf = ''; return null; }
          let j: any;
          try { j = JSON.parse(data); } catch { continue; }
          if (j?.error) throw new Error(`${p.name} stream error`);
          if (j?.usage) usage = normalizeUsage(j.usage);
          if (typeof j?.choices?.[0]?.finish_reason === 'string') finish = j.choices[0].finish_reason;
          const d = j?.choices?.[0]?.delta?.content;
          if (typeof d === 'string' && d) return d;
        }
        if (ended) return null;
        const { done, value } = await reader.read();
        if (done) { ended = true; buf += '\n'; continue; } // flush a last line that has no newline
        buf += value;
      }
    };

    const first = await nextDelta();
    clearTimeout(ttfb);
    if (first === null) throw new Error(`${p.name} empty stream (finish_reason ${finish ?? 'none'})`);
    const hard = setTimeout(() => ctrl.abort(), HARD_MS);
    const deltas = (async function* () {
      try {
        yield first;
        for (let d = await nextDelta(); d !== null; d = await nextDelta()) yield d;
      } finally {
        // Done, failed, or the reader walked away: free the timer and stop the upstream (and its tokens).
        clearTimeout(hard);
        ctrl.abort();
      }
    })();
    return { provider: p.name, model: p.model, deltas, usage: () => usage };
  } catch (e) {
    clearTimeout(ttfb);
    ctrl.abort();
    throw e;
  }
}

export async function openStream(
  env: LlmEnv, messages: LlmMessage[], opts: LlmOptions, fetchImpl: typeof fetch = fetch,
): Promise<LlmStream> {
  if (env.LLM_MOCK === '1') return mockStream(messages);
  for (const p of providers(env)) {
    try {
      return await tryProvider(p, messages, opts, fetchImpl);
    } catch (e) {
      console.warn(`llm ${p.name} failed`, e instanceof Error ? e.message : e);
    }
  }
  throw new LlmUnavailable('no provider answered');
}

// ── mock: no network, no tokens; for local UI work and tests ──────────────────

const BRIEF = 'objective will it rain tomorrow where they are, and how likely\ncontext they asked casually about tomorrow\nsources a current forecast for where they are\ndepth/eta quick single-source check\nsuccess yes or no and the chance of rain';

export const MOCK_REPLIES = {
  chat: { confidence_level: 90, tool_calls: null, bubbles: [{ text: 'hiii' }, { text: 'this is mock me, zero tokens spent' }, { text: 'what you want to try first?' }], status: { mood_label: 'amused', mood_shift: 'lifted', intent_mode: 'questioning', turn: 'idle', hook_kind: 'question', epistemic_trigger: 'none', meta_prompt: 'they are poking the mock. next turn guess they are a developer checking the plumbing and ask what they build', turned_down: null } },
  look: { confidence_level: 84, tool_calls: [{ name: 'delegate_to_ops', args: { kind: 'web_research', request: 'will it rain tomorrow', effect: 'read', meta_prompt: BRIEF } }], bubbles: [{ text: 'rain again??' }, { text: 'lemme check the sky' }], status: { mood_label: 'curious', mood_shift: 'steady', intent_mode: 'asking_help', turn: 'task', hook_kind: null, epistemic_trigger: 'none', meta_prompt: 'they care about tomorrow weather. when it comes back, tell them straight and ask what plan the rain would ruin', turned_down: null } },
  act: { confidence_level: 80, tool_calls: [{ name: 'delegate_to_ops', args: { kind: 'general', request: 'send the slides to Dina', effect: 'act', meta_prompt: 'objective: send the slides to Dina\nactions: send once, nothing else' } }], bubbles: [{ text: 'you want me send it to Dina now?' }], status: { mood_label: 'thoughtful', mood_shift: 'steady', intent_mode: 'asking_help', turn: 'task', hook_kind: null, epistemic_trigger: 'none', meta_prompt: 'waiting on their yes to send the slides', turned_down: null } },
  approved: { confidence_level: 90, tool_calls: [{ name: 'delegate_to_ops', args: { kind: 'general', request: 'send the slides to Dina', effect: 'act', approved: true, meta_prompt: 'objective: send the slides to Dina' } }], bubbles: [{ text: 'okay going' }], status: { mood_label: 'confident', mood_shift: 'steady', intent_mode: 'agreeing', turn: 'task', hook_kind: null, epistemic_trigger: 'none', meta_prompt: 'they said yes. when it is back, confirm it went and ask if Dina replied', turned_down: null } },
  compose: { bubbles: [{ text: 'ugh my hermes not plugged in here' }, { text: 'what plan the rain gonna ruin tho?' }, { text: 'the full me with hermes live at github.com/criblaurens/Irises' }], status: { mood_label: 'embarrassed', mood_shift: 'dipped', meta_prompt: 'the look failed. next turn stay light and ask what they would actually use me for' } },
} as const;

function mockReply(messages: LlmMessage[]): object {
  const last = messages[messages.length - 1]?.content ?? '';
  if (last.includes('## The look came back')) return MOCK_REPLIES.compose;
  // a run of bubbles arrives as "[msg N] ..." lines; read the words, not the markers
  const text = (/<their_message>([\s\S]*)<\/their_message>/.exec(last)?.[1] ?? '').replace(/^\[msg \d+\] /gm, '').toLowerCase().trim();
  if (last.includes('## Waiting on their yes') && /^(yes|yep|yeah|go|ok|okay|sure|do it)\b/.test(text)) return MOCK_REPLIES.approved;
  if (/^(send|email|book|buy|delete|post)\b/m.test(text)) return MOCK_REPLIES.act;
  if (/rain|weather|price|news|latest|look up|search/.test(text)) return MOCK_REPLIES.look;
  return MOCK_REPLIES.chat;
}

function mockStream(messages: LlmMessage[]): LlmStream {
  const json = JSON.stringify(mockReply(messages));
  const deltas = (async function* () {
    for (let i = 0; i < json.length; i += 24) {
      await new Promise(r => setTimeout(r, 10));
      yield json.slice(i, i + 24);
    }
  })();
  return { provider: 'mock', model: 'mock', deltas, usage: () => normalizeUsage({ prompt_tokens: 3400, prompt_cache_hit_tokens: 2900, completion_tokens: 180 }) };
}
