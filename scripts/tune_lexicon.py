"""Try respellings for hard words in several sentences and keep the one both recognizers understand best.
Edit CAND, then: python scripts/tune_lexicon.py ur|en voice"""
import sys, os, yaml
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, R)
import transcribe_cpp as T
from voiceagent.tts import TTS
from voiceagent.audio import phone
from voiceagent.text import norm, speakable
from rapidfuzz.fuzz import partial_ratio
lang, voice = sys.argv[1], sys.argv[2]
CAND = {"ur": {"معائنے": ["مُعائِنے", "مُعاینے", "مُعا اِنے", "مُعائنے"], "معائنہ": ["مُعائِنہ", "مُعاینہ", "مُعا اِنہ"], "واقعی": ["واقِعی", "واقئی", "واقَعی"],
    "الٹراساؤنڈ": ["الٹرا ساؤنڈ", "اَلٹرا ساؤنڈ", "الٹرا ساونڈ"], "رپورٹ": ["رِپورٹ", "رِپوٹ", "ریپورٹ"], "کلینک": ["کلِینِک", "کِلینِک", "کلینِک"], "جلد": ["جِلد"], "علی": ["عَلی", "عَلِی"],
    "ماہر": ["ماہِر"], "پتہ": ["پَتا", "پتا"], "ٹیسٹ": ["ٹَیسٹ", "ٹیسْٹ"], "ثنا": ["ثَنا", "سَنا"], "بکنگ": ["بُکِنگ"], "انشورنس": ["اِنشورَنس", "اِنشورینس"], "منسوخ": ["مَنسُوخ"], "نقد": ["نَقد"], "رقم": ["رَقَم"],
    "سہولت": ["سَہُولَت"], "ایکسرے": ["ایکس رے"], "طے": ["طَے"], "بدھ": ["بُدھ"], "منگل": ["مَنگَل"]},
 "en": {"Fatima": ["Fatimah", "Faateema", "Fah teema", "Fathima"], "Ahmed": ["Ahmad", "Ahh med"], "Mall": ["Mawl", "Maul"], "Sana": ["Sanah", "Sunna"], "Lahore": ["Lahoar", "La hore"], "Ayesha": ["Aisha", "Aayesha"], "ultrasound": ["ultra sound"], "p m": ["pee em"], "rupees": ["roopees"]}}[lang]
CAR = {"ur": ["جی، {} کے بارے میں بتاتی ہوں۔", "آپ نے {} کا پوچھا تھا۔", "یہ {} آج کے لیے ہے۔", "ہمارے پاس {} موجود ہے۔"], "en": ["This is about {} today.", "I can tell you about {}.", "You asked for {}, right?", "We have {} here."]}[lang]
t = TTS(R + "/models", voice if lang == "ur" else "aegis_female", voice if lang == "en" else "kristin")
S = [T.Model(f"{R}/models/{k}.gguf").session(n_threads=2) for k in (("ggm", "gg") if lang == "ur" else ("p600", "p110"))]
def score(word, spell):
    w = norm(word).replace(" ", ""); r = []
    for c in CAR:
        x = phone(t.voices[lang].say(speakable(c.format(spell), lang)) if 0 else t._say(c.format(spell), lang))
        r += [partial_ratio(w, norm(s.run(x).text).replace(" ", "")) for s in S]
    return sum(r) / len(r)
out = {}
for w, cs in CAND.items():
    base = score(w, w); sc = sorted(((score(w, c), c) for c in cs), reverse=True)
    if sc[0][0] > base + 2: out[w] = sc[0][1]
    print(f"{w}: {base:.0f} -> {sc[0][0]:.0f} {sc[0][1]} {'KEEP' if w in out else ''}", flush=True)
p = f"{R}/config/lexicon_{voice}.yaml"; yaml.safe_dump({lang: out}, open(p, "w"), allow_unicode=True)
