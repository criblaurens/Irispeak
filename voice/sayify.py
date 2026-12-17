"""Turn IrisesWeb's written bubbles into words a mouth can say.

IrisesWeb's writing rules were made for a thumb: shorthand (u, rn, idk), stretched
words (sooo), stretched caps, emoji, digits. Caramel-2 reads what it gets, so this
layer expands or drops the typing artefacts before the mouth sees them. It is a
safety net, not the main rule: the voice prompt already asks her to speak plainly.
"""

from __future__ import annotations

import re
import unicodedata

from num2words import num2words

# Whole-word texting shorthand. Order matters: longer phrases first.
SHORTHAND: list[tuple[str, str]] = [
    ("w/", "with"), ("w/o", "without"),
    ("rn", "right now"), ("ngl", "not gonna lie"), ("tbh", "to be honest"),
    ("imo", "in my opinion"), ("idk", "I don't know"), ("idc", "I don't care"),
    ("omg", "oh my god"), ("lmao", "haha"), ("lmfao", "haha"), ("lol", "haha"),
    ("sm", "so much"), ("pls", "please"), ("plz", "please"), ("thx", "thanks"),
    ("ty", "thank you"), ("bc", "because"), ("cuz", "because"),
    ("u", "you"), ("ur", "your"), ("ure", "you're"), ("im", "I'm"), ("ive", "I've"),
    ("dont", "don't"), ("cant", "can't"), ("wont", "won't"), ("didnt", "didn't"),
    ("isnt", "isn't"), ("wasnt", "wasn't"), ("arent", "aren't"), ("couldnt", "couldn't"),
    ("wouldnt", "wouldn't"), ("shouldnt", "shouldn't"), ("havent", "haven't"),
    ("hasnt", "hasn't"), ("whats", "what's"), ("thats", "that's"), ("youre", "you're"),
]

_SYMBOLS: list[tuple[str, str]] = [
    ("&", " and "), ("%", " percent"), ("+", " plus "), ("=", " equals "),
    ("@", " at "), ("#", " number "), ("~", " about "), ("*", " "),
    ("/", " "), ("\\", " "), ("|", " "), ("^", " "), ("<", " "), (">", " "),
    ("[", " "), ("]", " "), ("{", " "), ("}", " "), ("_", " "),
    ("`", " "), ("\"", ""), ("(", ", "), (")", ", "),
    ("\u2018", " "), ("\u2019", "'"),
]

EMOJI_RE = re.compile(
    "[" "\U0001F000-\U0001FAFF" "\U00002600-\U000027BF" "\U0001F1E6-\U0001F1FF"
    "\U0000FE0F" "\U000020D0-\U000020E3" "\U00002190-\U000021FF" "\U0000FF00-\U0000FFEF" "]"
)
TAG_RE = re.compile(r"<[^>]{1,40}>")
# Caramel-2 natively understands exactly these three pause tags (dedicated token ids).
PAUSE_TAG_RE = re.compile(r"<\s*p\s*:\s*(200|500|900)\s*>", re.I)
MULTISPACE = re.compile(r"\s+")
STRETCH_RE = re.compile(r"(?<=[A-Za-z])([A-Za-z])\1{2,}")


def _numbers(text: str) -> str:
    """Digits become words. Years, money, percents, ordinals and times first."""
    # money: $5, $20, $3.50
    def money(m: re.Match) -> str:
        n = float(m.group(1).replace(",", ""))
        dollars = int(n)
        cents = round((n - dollars) * 100)
        dword = num2words(dollars, lang="en") + (" dollar" if dollars == 1 else " dollars")
        if cents:
            return dword + " and " + num2words(cents, lang="en") + (" cent" if cents == 1 else " cents")
        return dword

    text = re.sub(r"\$(\d[\d,]*(?:\.\d+)?)", money, text)
    # percent
    text = re.sub(r"(\d[\d,]*(?:\.\d+)?)\s?%", lambda m: _cardinal(m.group(1)) + " percent", text)
    # ordinals: 1st, 2nd, 3rd, 4th...
    def ordinal(m: re.Match) -> str:
        n = int(m.group(1))
        return num2words(n, to="ordinal", lang="en")

    text = re.sub(r"\b(\d{1,4})(?:st|nd|rd|th)\b", ordinal, text)
    # time: 3:30 or 10:05
    def time_(m: re.Match) -> str:
        h, mn = int(m.group(1)), int(m.group(2))
        hw = num2words(h, lang="en")
        mw = num2words(mn, lang="en") if mn else "o'clock"
        return f"{hw} {mw}"

    text = re.sub(r"\b(\d{1,2}):(\d{2})\b", time_, text)
    # plain numbers (including decimals and comma-separated thousands)
    def plain(m: re.Match) -> str:
        return _cardinal(m.group(0))

    text = re.sub(r"\b\d[\d,]*(?:\.\d+)?\b", plain, text)
    return text


def _cardinal(raw: str) -> str:
    s = raw.replace(",", "")
    try:
        if "." in s:
            whole, frac = s.split(".", 1)
            return " ".join([num2words(int(whole), lang="en"), "point", " ".join(num2words(int(d), lang="en") for d in frac)])
        return num2words(int(s), lang="en")
    except Exception:
        return raw


def sayify(text: str) -> str:
    """Make one bubble speakable. Pure, idempotent-ish, and never raises."""
    s = unicodedata.normalize("NFKC", text or "")
    s = s.replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"')
    s = s.replace("\u2026", "...").replace("\u2014", ", ").replace("\u2013", ", ").replace("\u00a0", " ")

    # Caramel's three pause tags survive; every other angle-bracket tag is markup and is stripped.
    protected: list[str] = []

    def _keep_pause(m: re.Match) -> str:
        protected.append(f"<p:{m.group(1)}>")
        return f" zzpause{len(protected) - 1}zz "

    s = PAUSE_TAG_RE.sub(_keep_pause, s)
    s = TAG_RE.sub(" ", s)
    s = s.replace("**", "").replace("__", "").replace("~~", "")
    s = EMOJI_RE.sub("", s)

    # stretched words first (sooo -> so, omggg -> omg), then shorthand expansion
    s = STRETCH_RE.sub(r"\1", s)

    for a, b in _SYMBOLS:
        s = s.replace(a, b)

    shorts = dict(SHORTHAND)
    out: list[str] = []
    for w in s.split(" "):
        m = re.match(r"^([^\w']*)([\w']+)([^\w']*)$", w)
        if not m:
            out.append(w)
            continue
        lead, core, tail = m.group(1), m.group(2), m.group(3)
        low = core.lower()
        if low == "i":
            out.append(lead + "I" + tail)
            continue
        repl = shorts.get(low)
        if repl is None:
            out.append(w)
            continue
        if core[:1].isupper() and repl[:1].islower():
            repl = repl[0].upper() + repl[1:]
        out.append(lead + repl + tail)
    s = " ".join(out)

    s = _numbers(s)

    # Caramel's native input is natural English punctuation only: keep the supported set,
    # drop anything else that could confuse the tokenizer and get read aloud as symbols.
    s = s.replace(":", ", ").replace(";", ", ")   # after numbers, so 3:30 already became words
    s = re.sub(r"[^A-Za-z0-9 ,.'?!\-]", " ", s)
    s = s.replace(" ,", ",").replace(" .", ".").replace(" ?", "?").replace(" !", "!")
    s = re.sub(r",\s*,+", ",", s)
    s = re.sub(r"\s+([,.?!])", r"\1", s)
    s = MULTISPACE.sub(" ", s).strip()
    s = s.strip(", ").strip()
    for i, tag in enumerate(protected):
        s = s.replace(f"zzpause{i}zz", tag)
    s = re.sub(r"\s+", " ", s).strip()
    if not s:
        return "mm"
    return s

# ── bubble → single utterance ────────────────────────────────────────────────
# IrisesWeb bubbles are written without end punctuation ("No period at the end of a bubble").
# Caramel used to get one request per bubble. Now the whole reply goes as ONE request, with each
# bubble boundary closed by a punctuation mark chosen from what the bubble is doing:
#   ?   a question           !   an exclamation or interjection
#   ... a soft sound / trailing off      .   a plain statement
_SOFT = re.compile(r"^(hmm+|hm+|um+|uh+|ah+|oh+|well|eh+|mm+|err+|uhh+|huh)[,.!?\s]*$")
_INTERJ = re.compile(r"^(oh|wow|hey|wait|stop|no|yes|yeah|omg|damn|god|ugh|ha|haha|yay|look|listen|please|sorry|really|what)\b", re.I)
_QUESTION = re.compile(
    r"^(what|why|how|who|where|when|which|whose|do\s|did\s|does\s|are\s|is\s|am\s|was\s|were\s|can\s|could\s|"
    r"would\s|should\s|will\s|have\s|has\s|you\s+want|you\s+gonna|you\s+sure|you\s+okay|you\s+ready|"
    r"you\s+hear|you\s+feel|you\s+just|right\b)", re.I)


def bubble_punct(text: str) -> str:
    """Close one bubble with punctuation that fits what it is doing (never adds one it already has)."""
    t = text.rstrip()
    # a pause tag trailing the bubble is replaced by the boundary punctuation the joiner adds
    t = re.sub(r"(?:\s*<p:(?:200|500|900)>)+\s*$", "", t).rstrip()
    if not t:
        return t
    if t.endswith("...") or t.endswith("…") or t[-1] in ".?!":
        return t
    if t.endswith(","):
        return t[:-1].rstrip() + "..."
    if _SOFT.match(t):
        return t + "..."
    if "?" in t:
        return t + "?"
    if _QUESTION.match(t):
        return t + "?"
    if _INTERJ.match(t) or t.isupper():
        return t + "!"
    if t.endswith(("...", "..")):
        return t
    return t + "."


def join_bubbles(bubbles: list[str]) -> str:
    """One speakable string from IrisesWeb's bubbles: each boundary becomes punctuation."""
    parts = [bubble_punct(str(b).strip()) for b in bubbles if str(b).strip()]
    return " ".join(parts)

# ── last-mile gate: only syntax Caramel-2 natively understands reaches the model ──
_SAFE_CHARS = re.compile(r"[^A-Za-z0-9 ,.'?!]")   # letters, spaces, . , ' ? ! only


def caramel_safe(text: str) -> str:
    """Strict gate applied to EVERYTHING sent to Caramel.

    Allowed: ASCII letters, spaces, `. , ' ? ! -`, numbers written as words, and exactly the three
    native pause tags <p:200>, <p:500>, <p:900>. Tone/emotion markers, other tags, brackets, markdown,
    quotes, colons, digits and every other symbol are stripped here, so nothing unsupported can pass.
    Idempotent: safe text comes out unchanged.
    """
    s = unicodedata.normalize("NFKC", str(text or ""))
    tags: list[str] = []

    def _ph(i: int) -> str:
        return "zzpause" + "a" * (i + 1)

    def _keep(m: re.Match) -> str:
        tags.append(f"<p:{m.group(1)}>")
        return f" {_ph(len(tags) - 1)} "

    s = PAUSE_TAG_RE.sub(_keep, s)                 # canonical pause tags survive
    s = TAG_RE.sub(" ", s)                         # every other angle-bracket tag dies
    s = s.replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"')
    s = s.replace("\u2026", "...").replace("\u2014", ", ").replace("\u2013", ", ").replace("\u00a0", " ")
    # Caramel garbles some standalone filler sounds at the start of a line ("hmm," came out as
    # "E-phome.", "ugh," as "Ika", "haha," as "I have a"). Map them to the supported "um", or drop
    # written laughs (Caramel adds real laughs itself).
    def _filler(m: re.Match) -> str:
        word = m.group(0)
        low = word.lower()
        if low.startswith("ha") or low.startswith("he"):
            return ""                               # written laughs are not supported; remove
        return "Um" if word[:1].isupper() else "um"
    s = re.sub(r"\b(?:mm-hmm|uh-huh|hm+|mhm+|umm+|err+|ugh+|ha(?:ha)+|he(?:he)+|m{2,})\b", _filler, s, flags=re.I)
    s = _numbers(s)                                # digits → words (times, money, ordinals, plain)
    s = re.sub(r"\d+", lambda m: " " + _cardinal(m.group(0)) + " ", s)   # leftovers like mp3 → mp three
    s = s.replace('"', " ")
    s = _SAFE_CHARS.sub(" ", s)                    # strict allowlist
    # tidy
    s = s.replace(" ,", ",").replace(" .", ".").replace(" ?", "?").replace(" !", "!")
    s = re.sub(r",\s*,+", ",", s)
    s = re.sub(r"\s+([,.?!])", r"\1", s)
    s = re.sub(r"\.{4,}", "...", s)            # ellipsis max three dots
    s = re.sub(r"\?{2,}", "?", s)              # one ? and one ! at most per run
    s = re.sub(r"!{2,}", "!", s)
    s = MULTISPACE.sub(" ", s).strip()
    s = s.strip(", ").strip()
    for i, tag in enumerate(tags):
        s = s.replace(_ph(i), f" {tag} ")
    s = re.sub(r"\s+", " ", s).strip()
    s = re.sub(r"\s+([,.?!])", r"\1", s)
    return s or "mm"

_ALLOWED_TEXT = re.compile(r"^[A-Za-z .,'?!]+$")
_PAUSE_ANY = re.compile(r"<p:(?:200|500|900)>")


def assert_caramel_supported(text: str) -> None:
    """Raise if the text handed to Caramel holds anything outside Caramel-2's native text syntax.

    Allowed: ASCII letters, spaces, `. , ' ? !` and the pause tags <p:200>, <p:500>, <p:900>.
    No tone text is ever part of this string; the tone name goes separately to Caramel's engine.
    """
    rest = _PAUSE_ANY.sub(" ", str(text))
    if not _ALLOWED_TEXT.match(rest):
        bad = sorted({c for c in rest if not re.match(r"[A-Za-z .,'?!]", c)})
        raise ValueError(f"unsupported syntax sent to Caramel: {bad!r} in {str(text)[:80]!r}")
    if "<" in rest or ">" in rest:
        raise ValueError("unsupported angle bracket in Caramel input")
