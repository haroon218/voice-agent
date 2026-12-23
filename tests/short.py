"""Short answers are the hardest thing for a recognizer. Two synthetic callers at phone quality; checks the understood value, not the spelling."""
import sys, os, numpy as np, datetime as dt, zoneinfo
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, R)
from voiceagent.stt import STT; from voiceagent.tts import TTS; from voiceagent.audio import *; from voiceagent.text import is_urdu; from voiceagent import slots as S; import yaml
T0 = dt.date(2026, 12, 22); D = yaml.safe_load(open(R + "/config/agents/clinic.yaml", encoding="utf8"))["tools"][0]["slots"][0]["options"]
f = {"d": lambda t: (lambda x: x and x.isoformat()[8:])(S.date(t, T0, True)), "t": lambda t: S.time_(t, bare=True), "y": lambda t: S.yes_no(t), "c": lambda t: S.choice(t, D), "n": lambda t: S.name(t, True)}
Q = [("d", "جمعہ کو", "25"), ("d", "پیر", "28"), ("d", "منگل کو", "29"), ("d", "بدھ کو", "23"), ("d", "جمعرات", "24"), ("d", "ہفتے کو", "26"), ("d", "کل", "23"), ("d", "پرسوں", "24"), ("d", "آج", "22"), ("d", "پچیس دسمبر", "25"), ("d", "Friday", "25"), ("d", "tomorrow", "23"), ("d", "on Monday", "28"),
 ("t", "صبح گیارہ بجے", "11:00"), ("t", "شام پانچ بجے", "17:00"), ("t", "ساڑھے دس بجے", "10:30"), ("t", "دوپہر دو بجے", "14:00"), ("t", "سوا بارہ بجے", "12:15"), ("t", "five pm", "17:00"), ("t", "ten thirty in the morning", "10:30"),
 ("y", "جی ہاں", True), ("y", "جی", True), ("y", "ہاں", True), ("y", "ہاں ٹھیک ہے", True), ("y", "نہیں", False), ("y", "جی نہیں", False), ("y", "yes", True), ("y", "no", False), ("y", "yes please", True), ("y", "بالکل", True),
 ("c", "دل کے ڈاکٹر", "Dr Ahmed"), ("c", "ڈاکٹر فاطمہ", "Dr Fatima"), ("c", "بچوں کی ڈاکٹر", "Dr Ayesha"), ("c", "جلد", "Dr Fatima"), ("c", "the skin doctor", "Dr Fatima"), ("c", "doctor Ayesha", "Dr Ayesha")]
stt = STT(R + "/models"); ok = n = wrong = 0; rng = np.random.default_rng(0)
for ur, en in (("fasih", "norman"), ("aegis_female", "kristin")):
    tts = TTS(R + "/models", ur, en, [R + "/config/lexicon.yaml"])
    for k, say, want in Q:
        l = "ur" if is_urdu(say) else "en"; x = phone(np.pad(tts(say, l), (3000, 3000))); x = x / np.abs(x).max() * .5 + rng.normal(0, .003, len(x))
        h = stt(x.astype("f4"), "ur", ("ur", "en"), [({"d": "date", "t": "time", "y": "yes_no", "c": "choice"}[k], D)]); got = f[k](h.text); good = got == want; ok += good; n += 1; wrong += (got is not None and not good)
        if not good: print("X", ur, say, "| heard", repr(h.text), h.lang, repr(h.raw_ur), "| got", got, "want", want)
print(f"SHORT {ok}/{n} = {ok/n:.1%} | understood wrongly {wrong} (the rest ask again)")
