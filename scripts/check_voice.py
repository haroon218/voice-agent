"""Pronunciation check: speak each line, send it down a simulated phone line, and list words that two recognizers both mishear.
python scripts/check_voice.py [ur_voice] [en_voice] [length_scale noise_scale noise_w]"""
import sys, os, json, difflib, collections, time
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, R)
import transcribe_cpp as T
from voiceagent.tts import TTS
from voiceagent.audio import phone
from voiceagent.text import norm, speakable, numbers
from rapidfuzz.distance import Levenshtein as L
a = sys.argv[1:]; ur, en = (a + ["aegis_female", "kristin"][len(a):])[:2]
syn = dict(length_scale=float(a[2]), noise_scale=float(a[3]), noise_w_scale=float(a[4])) if len(a) > 4 else None
t = TTS(R + "/models", ur, en, [R + "/config/lexicon.yaml", f"{R}/config/lexicon_{ur}.yaml", f"{R}/config/lexicon_{en}.yaml"], syn, syn)
S = {k: T.Model(f"{R}/models/{k}.gguf").session(n_threads=2) for k in ("ggm", "gg", "p600", "p110")}
def key(s): return norm(s).replace("آ", "ا").replace("ں", "ن").replace(" ", "")
tot = collections.Counter(); bad = collections.defaultdict(list)
for line in open(R + "/tests/voice_lines.txt", encoding="utf8"):
    line = line.strip()
    if not line or line[0] == "#": continue
    lang = "ur" if any("\u0600" <= c <= "\u06ff" for c in line) else "en"
    x = phone(t(line, lang)); ref = norm(speakable(line, lang)); W = ref.split(); miss = []
    for m in (("ggm", "gg") if lang == "ur" else ("p600", "p110")):
        h = norm(S[m].run(x).text)
        if lang == "en": h = norm(speakable(h, "en")); ref = norm(speakable(ref, "en"))
        H = h.split(); hk = key(h); ms = set()
        for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, W, H, autojunk=False).get_opcodes():
            if op in ("replace", "delete"):
                A, B = key(" ".join(W[i1:i2])), key(" ".join(H[j1:j2]))
                if A != B and L.normalized_distance(A, B) > 0.2: ms |= {(i, W[i], " ".join(H[j1:j2])) for i in range(i1, i2)}
        miss.append(ms); tot[lang, m] += len(ms)
    both = {i for i, *_ in miss[0]} & {i for i, *_ in miss[1]}
    tot[lang, "both"] += len(both); tot[lang, "n"] += len(W)
    for i, w, h in miss[0]:
        if i in both: bad[lang].append(f"{w}→{h or '∅'}")
for l in ("ur", "en"):
    if tot[l, "n"]: print(l, ur if l == "ur" else en, f"words {tot[l,'n']} | misheard by both {tot[l,'both']/tot[l,'n']:.1%} |", {m: f"{v/tot[l,'n']:.1%}" for (k, m), v in tot.items() if k == l and m not in ("n", "both")}, "\n  ", "  ".join(bad[l]))
