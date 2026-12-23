"""Speech to text. The Urdu model also writes English in Latin letters, so it picks the language; clear English is redone by an English model."""
from concurrent.futures import ThreadPoolExecutor, wait
import threading, time, json, os, ctypes, numpy as np
from dataclasses import dataclass
_L = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "lib")
if os.path.exists(_L + "/libtranscribe.so"):  # our build also reports sound scores (patches/transcribe-ctc-scores.patch)
    for _x in ("libggml-base.so.1", "libggml-cpu.so.1", "libggml.so.1"): ctypes.CDLL(f"{_L}/{_x}", ctypes.RTLD_GLOBAL)
    os.environ["TRANSCRIBE_LIBRARY"] = _L + "/libtranscribe.so"
import transcribe_cpp as T
from .text import latin_share, norm
from .expect import Scorer, phrases, decide

UR_F = set("ہے ہیں کا کی کے کو میں سے نے پر اور یہ وہ کیا آپ مجھے تھا تھی ہوں ہو کر نہیں ایک اس ان جی بھی تو گا گی گے چاہیے رہا رہی اپنا میرا میری کب کہاں کتنی کتنے ہم کچھ".split())
EN_F = set("the a an is are i you my me to of and in on what when where how can do does for it with your have want need please yes no at be this that will would which was".split())


def features(u, e):
    """Evidence for English from the Urdu result and a small English recognizer."""
    a, b = norm(u.text).split(), norm(e.text).split()
    p = float(np.mean([k.p for k in e.tokens])) if e.tokens else 0.5
    lo = float(np.min([k.p for k in e.tokens])) if e.tokens else 0.3
    return [latin_share(u.text), p, lo, sum(w in UR_F for w in a) / max(1, len(a)), sum(w in EN_F for w in b) / max(1, len(b))]


@dataclass
class Heard:
    text: str; lang: str; conf: float; ms: float; raw_ur: str = ""


class STT:
    def __init__(self, models, urdu="ggm.gguf", english="p600.gguf", detect="p110.gguf", workers=2, threads=2):
        self.mu, self.me = T.Model(f"{models}/{urdu}"), T.Model(f"{models}/{english}")
        self.md = T.Model(f"{models}/{detect}"); self.w = json.load(open(f"{models}/langid.json"))
        self.scorer = Scorer(ctypes.CDLL(_L + "/libtranscribe.so"), f"{models}/{urdu}") if os.path.exists(_L + "/libtranscribe.so") else None; self.exp = {}
        self.pool = [(self.mu.session(n_threads=threads), self.me.session(n_threads=threads), self.md.session(n_threads=threads)) for _ in range(workers)]
        self.side = ThreadPoolExecutor(2 * workers); self.free = threading.Semaphore(workers); self.lock = threading.Lock()

    def __call__(self, wav16, prev_lang=None, allowed=("ur", "en"), expect=()) -> Heard:
        """expect: [(kind, options)] answers the conversation is waiting for, see expect.py"""
        t = time.perf_counter()
        x = np.asarray(wav16, "f4"); peak = float(np.abs(x).max()) if len(x) else 0
        if len(x) < 1600 or peak < 1e-3: return Heard("", prev_lang or allowed[0], 0, 0)
        x = np.concatenate([np.zeros(1600, "f4"), x * min(8.0, 0.6 / peak), np.zeros(3200, "f4")])
        with self.free:
            with self.lock: su, se, sd = self.pool.pop()
            try:
                en = pd = None
                if prev_lang == "en" and "ur" in allowed and "en" in allowed: pd, en = self.side.submit(sd.run, x), self.side.submit(se.run, x)  # probably English again: all three at once, or the caller waits for each in turn
                if "ur" not in allowed: score = 9.0; u = ""
                else:
                    ru = su.run(x); u = ru.text.strip(); score = -9.0; sure = None; lp = self.scorer.scores() if expect and self.scorer else None
                    w = norm(u).split(); clear = prev_lang != "en" and len(w) > 2 and latin_share(u) == 0 and sum(k in UR_F for k in w) >= max(2, len(w) / 4)
                    if clear: pass  # plainly Urdu: no need to ask the language detector
                    elif "en" in allowed:
                        if not en: en = self.side.submit(se.run, x)
                        f = features(ru, pd.result() if pd else sd.run(x)); score = float(np.dot(f, self.w[:-1]) + self.w[-1]) + {"en": 0.7, "ur": -0.7}.get(prev_lang, 0) - (1.2 if prev_lang != "en" and latin_share(u) == 0 and any(k in UR_F for k in w) else 0)  # real English comes out of the Urdu model in Latin letters
                lang, text, conf = "ur", u, 1 / (1 + float(np.exp(score)))
                r = (en.result() if en else se.run(x)) if score > -1.5 and "en" in allowed else None
                if r and abs(score) < 1.5 and u: score += 12 * ((float(np.mean([k.p for k in r.tokens])) if r.tokens else .5) - 0.88); conf = 1 / (1 + float(np.exp(score)))
                if score > 0 and r: lang, text, conf = "en", r.text.strip(), 1 - conf
                if "ur" in allowed and lp is not None and len(lp) < 75 and not (lang == "en" and conf > 0.9):
                    for kind, o in expect:
                        k = (kind, str(o)[:200]); P = self.exp.setdefault(k, None) or self.exp.__setitem__(k, phrases(kind, o)) or self.exp[k]
                        sure = decide(self.scorer.rank(lp, P), *{"choice": (13.0, 5.0), "yes_no": (8.0, 6.0)}.get(kind, (13.0, 3.0)))
                        if sure: lang, text = "ur", sure; break
                        if sure == "": text = ""
            finally:
                wait([z for z in (pd, en) if z])  # the sessions are used again by the next sentence
                with self.lock: self.pool.append((su, se, sd))
        return Heard(text, lang, conf, (time.perf_counter() - t) * 1000, u)
