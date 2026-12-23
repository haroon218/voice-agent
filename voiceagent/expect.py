"""Weigh the answers we expect (days, yes/no, doctors...) directly against the sound. Used for short replies, where free recognition is weakest."""
import ctypes, numpy as np
from .text import norm

DAY = [["پیر", "پیر کو", "پیر کے دن", "سوموار", "سوموار کو", "منڈے"], ["منگل", "منگل کو", "منگل کے دن", "ٹیوزڈے"], ["بدھ", "بدھ کو", "بدھ کے دن", "وینزڈے"], ["جمعرات", "جمعرات کو", "جمعرات کے دن", "تھرسڈے"],
       ["جمعہ", "جمعہ کو", "جمعے کو", "جمعہ کے دن", "جمعے کے دن", "فرائیڈے"], ["ہفتہ", "ہفتے کو", "ہفتہ کو", "ہفتے کے دن", "سیٹرڈے"], ["اتوار", "اتوار کو", "اتوار کے دن", "سنڈے"]]
DAY_V = ["پیر", "منگل", "بدھ", "جمعرات", "جمعہ", "ہفتہ", "اتوار"]
HOURS = "ایک دو تین چار پانچ چھ سات آٹھ نو دس گیارہ بارہ".split()


def phrases(kind, options=()):
    """(spoken form, meaning) pairs. The meaning is what the rest of the system receives as text."""
    out = []
    if kind == "yes_no":
        out += [(p, "جی ہاں") for p in ("جی", "جی ہاں", "ہاں", "ہاں جی", "جی جی", "جی بالکل", "بالکل", "ٹھیک ہے", "جی ٹھیک ہے", "ہاں ٹھیک ہے", "جی کر دیں", "ہاں کر دیں", "کر دیں", "yes", "ok", "yes please", "اوکے", "یس", "درست ہے", "صحیح ہے")]
        out += [(p, "جی نہیں") for p in ("نہیں", "جی نہیں", "نہیں نہیں", "نہ", "نہیں شکریہ", "no", "نو", "no thank you", "رہنے دیں", "غلط ہے")]
    if kind == "date":
        for d, v in zip(DAY, DAY_V): out += [(p, v) for p in d]
        out += [(p, "کل") for p in ("کل", "کل کا", "کل کے لیے", "tomorrow", "ٹومارو")] + [(p, "پرسوں") for p in ("پرسوں", "پرسوں کا")] + [(p, "آج") for p in ("آج", "آج ہی", "آج کا", "today", "ٹوڈے")]
    if kind == "time":
        for part, words in (("", [""]), ("صبح", ["صبح"]), ("دوپہر", ["دوپہر"]), ("شام", ["شام"]), ("رات", ["رات"])):
            for h in HOURS:
                for a, b in (("", "بجے"), ("ساڑھے", "بجے"), ("سوا", "بجے"), ("پونے", "بجے")):
                    if a == "ساڑھے" and h in ("ایک", "دو"): continue
                    p = " ".join(x for x in (words[0], a, h, b) if x); out.append((p, p))
            if part: out += [(f"{part} {x} بجے", f"{part} {x} بجے") for x in ("ڈیڑھ", "ڈھائی")]
        out += [(f"{x} بجے", f"{x} بجے") for x in ("ڈیڑھ", "ڈھائی")]
    if kind == "choice":
        for o in options:
            for m in o.get("match", []): 
                for f in ("{}", "ڈاکٹر {}", "{} کے ڈاکٹر", "{} کی ڈاکٹر", "{} والے"): out.append((f.format(m), o["say"]["ur"]))
    return out


def decide(ranked, limit=13.0, margin=3.0):
    """A meaning, "" when two answers sound alike (ask again rather than guess), or None when it is something else entirely."""
    if not ranked or ranked[0][0] > limit: return None
    if len(ranked) > 1 and ranked[1][0] - ranked[0][0] < margin: return ""
    return ranked[0][2]


class Scorer:
    def __init__(self, lib, path):
        from gguf import GGUFReader
        self.f = lib.voiceagent_ctc_scores; self.f.restype = ctypes.POINTER(ctypes.c_float); f = GGUFReader(path).fields["tokenizer.ggml.tokens"]
        self.vocab = [bytes(f.parts[i]).decode() for i in f.data]; self.id = {c: i for i, c in enumerate(self.vocab)}

    def scores(self):
        t, c = ctypes.c_int(), ctypes.c_int(); p = self.f(ctypes.byref(t), ctypes.byref(c)); return np.ctypeslib.as_array(p, (t.value, c.value)).copy()

    def _ids(self, s): return [self.id[c] for c in s if c in self.id] if sum(c in self.id for c in s) >= len(s) - 1 else []

    def greedy(self, lp):
        o, prev = "", -1
        for k in lp.argmax(1):
            if k != prev and k < len(self.vocab) - 1: o += self.vocab[k]
            prev = k
        return o

    def rank(self, lp, pairs):
        """[(mean score below the unconstrained best, phrase, meaning)], best first, one per meaning."""
        P = [(self._ids(p), p, v) for p, v in pairs]; P = [x for x in P if x[0] and 2 * len(x[0]) <= 2 * len(lp)]
        if not P: return []
        blank = lp.shape[1] - 1; L = max(len(i) for i, _, _ in P); N = len(P); S = 2 * L + 1
        lab = np.full((N, S), blank); 
        for n, (i, _, _) in enumerate(P): lab[n, 1:2 * len(i):2] = i
        end = np.array([2 * len(i) for i, _, _ in P]); a = np.full((N, S), -1e9, "f4"); a[:, 0] = lp[0, blank]; a[:, 1] = lp[0, lab[:, 1]]
        skip = np.zeros((N, S), bool); skip[:, 3::2] = lab[:, 3::2] != lab[:, 1:-2:2]
        for t in range(1, len(lp)):
            b = a.copy(); b[:, 1:] = np.logaddexp(b[:, 1:], a[:, :-1]); c = np.full_like(a, -1e9); c[:, 2:] = np.where(skip[:, 2:], a[:, :-2], -1e9); a = np.logaddexp(b, c) + lp[t, lab]
        r = np.arange(N); tot = np.logaddexp(a[r, end], a[r, end - 1]); free = lp.max(1).sum(); best = {}
        for n, (_, p, v) in enumerate(P):
            if v not in best or tot[n] > best[v][0]: best[v] = (float(tot[n]), p, v)
        return sorted(((free - s, p, v) for s, p, v in best.values()))
