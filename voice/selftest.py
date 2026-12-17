"""Quick offline checks that need no mic: sayify rules, tone map, streaming TTS."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

from sayify import assert_caramel_supported, caramel_safe, join_bubbles, sayify  # noqa: E402
from caramel_tts import prompt_for, tone_for, safe_tone  # noqa: E402


def check_sayify():
    cases = {
        "hey, it is on, you are loud and clear.": "hey, it is on, you are loud and clear.",
        "omggg sooo happy for u!! 🎉": "oh my god so happy for you!!",
        "i have $5 and 3 cats, 1st one is 2 years old":
            "I have five dollars and three cats, first one is two years old",
        "U said u were coming at 3:30": "You said you were coming at three thirty",
        "wait... what?? <p:300> i cant believe it": "wait... what?? I can't believe it",
        "noooo wayyy, 1,200 people??": "no way, one thousand, two hundred people??",
        "**omg** thats sooo big 😭😭": "oh my god that's so big",
        "lol same. rn im just tired": "haha same. right now I'm just tired",
    }
    for raw, want in cases.items():
        got = sayify(raw)
        assert got == want, f"sayify({raw!r}) = {got!r}, want {want!r}"
    assert sayify("") == "mm"
    # Caramel's three native pause tags pass through; every other tag is stripped
    assert sayify("I have to tell you something. <p:500> I'm moving to Paris.") == "I have to tell you something. <p:500> I'm moving to Paris."
    assert sayify("wait <P:900> what?? <p:300> um... i think so <div>") == "wait <p:900> what?? um... I think so"
    assert sayify("i didnt... i didnt even get to tell him") == "I didn't... I didn't even get to tell him"
    assert join_bubbles([sayify("wait <p:200>"), sayify("what was that?")]) == "wait! what was that?"

    joined = {
        ("hmm", "one of those night", "you winding down or just staring at the ceiling?"):
            "hmm... one of those night. you winding down or just staring at the ceiling?",
        ("oh hey", "you found me", "so what you doing up this late?"):
            "oh hey! you found me. so what you doing up this late?",
        ("excuse me, lapratro?", "i sound like a little rat in a lab coat"):
            "excuse me, lapratro? I sound like a little rat in a lab coat.",
        ("wait...", "you actually got the apartment"):
            "wait... you actually got the apartment.",
        ("good", "thats the right amount", "god, nora"):
            "good. that's the right amount. god, nora!",
    }
    for bubbles, want in joined.items():
        got = join_bubbles([sayify(b) for b in bubbles])
        assert got == want, f"join_bubbles({bubbles!r}) = {got!r}, want {want!r}"
    print(f"sayify: {len(cases)} cases ok; join_bubbles: {len(joined)} cases ok")

    # the strict last-mile gate: only Caramel's native syntax survives
    assert caramel_safe("Hello (warm!) *bold* [link] colon: semi; 😭 3:30 <p:500> wait") == "Hello warm! bold link colon semi three thirty <p:500> wait"
    assert caramel_safe("wait <p:300> what <div> now") == "wait what now"
    assert caramel_safe("I have to tell you something.<p:900> I'm moving to Paris...") == "I have to tell you something. <p:900> I'm moving to Paris..."
    assert caramel_safe("mp3 at 20% off") == "mp three at twenty percent off"
    assert caramel_safe("hey") == caramel_safe(caramel_safe("hey"))   # idempotent
    ok = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ ,.'?!-")
    for raw in ["(warm, smiling, cheerful tone)hi", "a — b; c: d / e * f", "\u201cquoted\u201d \U0001F600"]:
        out = caramel_safe(raw)
        stripped = out.replace("<p:200>", "").replace("<p:500>", "").replace("<p:900>", "")
        assert set(stripped) <= ok, f"unsupported chars leaked: {set(stripped) - ok} from {raw!r}"
        assert "<p:" not in stripped
    assert caramel_safe("mm-hmm, wait??  I can't--maybe!!! 3... 5....") == "um, wait? I can't maybe! three... five..."
    # the complete prompt validator: only STYLES tone prefix + allowed text + 3 pause tags
    assert_caramel_supported("I can't believe you remembered.")
    assert_caramel_supported("hey <p:500> wait... ok? yes!")
    for bad in ["(warm)I can't", "hey: wait", "hi (laughs)", "hey <p:300> wait", "50% off", "hey- wait"]:
        try:
            assert_caramel_supported(bad)
            raise AssertionError(f"validator accepted unsupported prompt: {bad!r}")
        except ValueError:
            pass
    # filler sounds Caramel garbles are normalised before the gate
    assert caramel_safe("hmm, so I am your late night experiment then.") == "um, so I am your late night experiment then."
    assert caramel_safe("Hmm... ok") == "Um... ok"
    assert caramel_safe("ugh, wait") == "um, wait"
    assert caramel_safe("haha, that is funny") == "that is funny"
    assert caramel_safe("mhm, sure") == "um, sure"
    print("caramel_safe gate: ok")


def check_tones():
    assert tone_for("joyful", "cheerful", "steady") == "happy"
    assert tone_for("joyful", "excited", "lifted") == "excited"
    assert tone_for("peaceful", "thoughtful") == "thinking"
    assert tone_for("peaceful", "content") == "normal"
    assert tone_for("sad", "sleepy") == "serious"
    assert tone_for("mad", "frustrated") == "serious"
    assert tone_for("scared", "anxious") == "serious"
    assert tone_for("powerful", "proud") == "happy"
    # an emotion with no Caramel tone (new core, empty, garbage) never errors: it falls back to normal
    assert tone_for("wistful", "wistful") == "normal"
    assert tone_for("", "") == "normal"
    assert tone_for("joyful", "bored", "steady") == "happy"
    assert safe_tone("furious") == "normal" and safe_tone("happy") == "happy"
    # exactly one of the six native tone markers, built like caramel.py --tone
    # the tone is a name handed to Caramel's own engine; our prompt text never contains a tone prefix
    for t in ("normal", "thinking", "happy", "excited", "serious", "shout"):
        assert prompt_for("hey (warm) *there*", t) == "hey warm there"
    assert prompt_for("hey there", "wistful") == "hey there"
    assert "(" not in prompt_for("hey there", "happy")
    print("tone map + prompt_for: ok")


if __name__ == "__main__":
    check_sayify()
    check_tones()
    print("selftest OK")
