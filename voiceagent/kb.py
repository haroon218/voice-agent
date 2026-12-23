"""Company knowledge: one fact per line. Small sets go to the model whole; large sets are searched by meaning and by words."""
import re, os, json, collections, math, numpy as np
from .text import norm, numbers, is_urdu


COMMON = set("کیا کی کے کا کو میں سے ہے ہیں ہو تو اور یہ وہ آپ ہم مجھے جی ہاں نہیں کب کتنے کتنی کتنا کون کہاں کیسے پر تک بھی نے ایک اگر لیے گا گی گے رہا رہی ہوں ہوتا ہوتی ہوتے کر کریں سکتا سکتی سکتے جائے جاتا جاتی چاہیے the and you your can how what when does is are for with".split())
KINDS = [re.compile(x, re.I) for x in (  # what a question asks for; a fact about a price does not answer "which papers"
    "قیمت|پیسے|روپے|چارج|فیس|ریٹ|خرچ|(کتنے|کتنی|کتنا) (کا|کی|کے|میں) |(کتنے|کتنا) لگ|مہنگ|سست|price|cost|how much|fee|rupee|charge",
    "کتنی دیر|کتنے (دن|گھنٹ|منٹ|ہفت|مہین|ٹائم|بجے)|کتنی مدت|کب |ٹائم|بجے|وقت|how long|when|what time|hours|day|week|month|minute| [ap]m",
    "کاغذ|دستاویز|ڈاکومنٹ|ڈاکیومنٹ|شناختی|document|paper|cnic|passport|licen",
    "کہاں|پتہ |ایڈریس|لوکیشن|where|address|located|near|road|branch",
    "(کتنی|کتنے) (بار|دفعہ|مرتبہ)|how many times|how often|twice|times|visits|sittings|sessions",
    "خرید(تے|تی|یں|و گے)|لے لیتے|buy|second hand|used")]


def kinds(t): return {k for k, r in enumerate(KINDS) if r.search(norm(t) + " ")}


_W = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "config/match.json")


class Knowledge:
    w = json.load(open(_W)) if os.path.exists(_W) else None
    FULL = 450  # facts; up to here the model keeps all of them ready, above this we search

    def __init__(self, paths, embed=None):
        self.facts, head = [], ""
        for p in paths:
            for l in open(p, encoding="utf8"):
                l = l.strip()
                if l.startswith("#"): head = l.strip("# ")
                elif l: self.facts.append((head, re.sub(r"^[-*]\s+", "", l)))
        self.nums = [set(numbers(f)) | {int(x) for x in re.findall(r"\d+", f)} for _, f in self.facts]
        self.big = len(self.facts) > self.FULL; self.embed = embed; self.vec = None
        self.add_answers([{} for _ in self.facts])

    def add_answers(self, cards):
        """Prepared answers are searched too: an Urdu question matches the Urdu sentence better than the English fact."""
        self.cards = cards; self.docs = [(i, t) for i, (h, f) in enumerate(self.facts) for t in [f"{h}. {f}", *(cards[i].get(l) for l in ("ur",) if cards[i].get(l)), *cards[i].get("questions", [])]]
        self.isq = [k for i, (h, f) in enumerate(self.facts) for k in [False, *([False] if cards[i].get("ur") else []), *(True for _ in cards[i].get("questions", []))]]
        self.own = np.array([i for i, _ in self.docs]); self.vec = None; self.__dict__.pop("qvec", None); self.grams = [self._g(t) for _, t in self.docs]
        df = collections.Counter(g for s in self.grams for g in s); self.idf = {g: math.log(1 + len(self.docs) / c) for g, c in df.items()}; self.top = max(self.idf.values(), default=1); self.allg = [set() for _ in self.facts]; self.allw = [set() for _ in self.facts]
        self.full = [bool(c.get("questions")) for c in cards]; self.kind = [kinds(f) for _, f in self.facts]
        for (i, t), k in zip(self.docs, self.isq): self.kind[i] = self.kind[i] | (kinds(t) if k else set())
        for (i, t), g in zip(self.docs, self.grams): self.allg[i] |= g; self.allw[i] |= set(norm(t).split())

    @staticmethod
    def _g(s): s = f" {norm(s)} "; return {s[i:i + 4] for i in range(len(s) - 3)}

    def _best(self, x):
        o = np.full(len(self.facts), -9.0); np.maximum.at(o, self.own, x); return np.argsort(np.argsort(-o))

    def search(self, q, k=8):
        if self.embed and self.vec is None: self.vec = self.embed(["passage: " + t for _, t in self.docs])
        g = self._g(q); lex = np.array([sum(self.idf[x] for x in g & s) / math.sqrt(len(s) + 1) for s in self.grams]); score = 1 / (20 + self._best(lex))
        if self.embed: score = score + 2 / (20 + self._best(self.vec @ self.embed(["query: " + q])[0]))
        return [int(i) for i in np.argsort(-score)[:k]]

    def traits(self, q):
        """Best fact for a question, with the evidence that it really answers it."""
        if self.vec is None: self.vec = self.embed(["passage: " + t for _, t in self.docs])
        if not hasattr(self, "qvec"):  # callers' questions are compared with prepared questions as question to question
            self.qi = [k for k, (i, t) in enumerate(self.docs) if self.isq[k]]; self.qvec = self.embed(["query: " + self.docs[k][1] for k in self.qi]) if self.qi else np.zeros((0, self.vec.shape[1])); self.qown = self.own[self.qi]
        v = self.embed(["query: " + q])[0]; n = len(self.facts); a = np.full(n, 0.0); np.maximum.at(a, self.own, self.vec @ v); b = np.full(n, 0.0)
        if self.qi: np.maximum.at(b, self.qown, self.qvec @ v)
        g = self._g(q); tot = sum(self.idf.get(x, self.top) for x in g) or 1; c = np.zeros(n)
        for i in range(n): c[i] = sum(self.idf.get(x, self.top) for x in g & self.allg[i]) / tot
        s = a + b + 0.25 * c; o = np.argsort(-s); i = int(o[0]); j = int(o[1]) if n > 1 else i
        words = [w for w in norm(q).split() if len(w) > 2 and w not in COMMON]; have = self.allw[i]
        new = sum(not any(w[:4] == h[:4] or w in h for h in have) for w in words) / max(1, len(words))  # words this fact never mentions
        return i, [a[i], a[i] - a[j], b[i], b[i] - b[j], c[i], c[i] - c[j], new, len(norm(q).split()) / 10, float(bool(kinds(q) - self.kind[i]) or not (self.full[i] and self.full[j]))]  # last: held back, when it asks for something else or a close fact has no prepared answer

    def fits(self, q, i):
        """Is it beyond doubt that fact i answers q? If not, the language model checks once more."""
        if self.w is None or len(self.facts) < 2: return False
        k, x = self.traits(q); return k == i and not x[8] and float(np.dot(self.w["w"], x[:8]) + self.w["b"]) > 1.5

    def sure(self, q):
        """The fact that surely answers q, or None. Weights come from scripts/train_match.py."""
        if self.w is None or len(self.facts) < 2: return None
        i, x = self.traits(q)
        if len(self.facts) > 60 and max(x[1], x[3]) < 0.015: return None  # a large company has many similar facts: let the model choose between close ones
        return i if not x[8] and float(np.dot(self.w["w"], x[:8]) + self.w["b"]) > self.w["at"] else None

    def ranked(self, q, k=6, near=10):
        """The closest facts, the score of the best one; and the fact on which two independent searches clearly agree (or None)."""
        c = self.search(q, near); rank = getattr(self.embed, "rank", None)
        if not rank: return c[:k], None, None
        l = "ur" if is_urdu(q) else "en"; s = rank(q, [f"{self.facts[i][1]} {self.cards[i].get(l, '')}" for i in c]); o = np.argsort(-s); i, x = self.traits(q)
        lead = s[o[0]] - s[o[1]] if len(c) > 1 else 9; same = c[o[0]] == i and not x[8]
        sure = i if not x[8] and x[2] > 0.97 or same and (s[o[0]] > self.CLEAR[0] and lead > self.CLEAR[1] or s[o[0]] > 0 and x[2] > 0.91) else None  # nearly word for word a prepared question; or a clear lead; or a strong match where two facts say the same
        keep = {c[j] for j in o[:k] if s[j] > s[o[0]] - 3}; return [i for i in c if i in keep], float(s[o[0]]), sure
    CLEAR = (-3.0, 1.0)  # score of the best fact, and its lead over the next one

    def block(self, ids):
        if len(self.facts) > 60 and len(ids) == len(self.facts):  # many facts: each heading once, so that everything fits in the model's memory
            out, h = [], None
            for i in ids:
                if self.facts[i][0] != h: h = self.facts[i][0]; out.append(f"# {h}")
                out.append(f"[{i + 1}] {self.facts[i][1]}")
            return "\n".join(out)
        return "\n".join(f"[{i + 1}] {self.facts[i][0]}: {self.facts[i][1]}" for i in ids)


class Ranker:
    """Reads the question together with each fact and scores how well it answers (mMiniLM, Apache 2.0). About 0.15 s for ten facts."""
    def __init__(self, d, threads=2):
        import onnxruntime as ort; from tokenizers import Tokenizer
        self.t = Tokenizer.from_file(d + "/tokenizer.json"); self.t.enable_truncation(160); self.t.enable_padding(pad_id=1, pad_token="<pad>")
        o = ort.SessionOptions(); o.intra_op_num_threads = threads; self.s = ort.InferenceSession(d + "/model.onnx", o, providers=["CPUExecutionProvider"]); self.names = {i.name for i in self.s.get_inputs()}

    def __call__(self, q, texts):
        e = self.t.encode_batch([(q, t) for t in texts]); ids = np.array([x.ids for x in e], "i8")
        f = {"input_ids": ids, "attention_mask": np.array([x.attention_mask for x in e], "i8"), "token_type_ids": np.zeros_like(ids)}
        return self.s.run(None, {k: v for k, v in f.items() if k in self.names})[0][:, 0]


class Embedder:
    def __init__(self, d, threads=2):
        import onnxruntime as ort; from tokenizers import Tokenizer
        self.t = Tokenizer.from_file(d + "/tokenizer.json"); self.t.enable_truncation(256); self.t.enable_padding(pad_id=1, pad_token="<pad>")
        o = ort.SessionOptions(); o.intra_op_num_threads = threads; self.s = ort.InferenceSession(d + "/model.onnx", o, providers=["CPUExecutionProvider"])
        self.names = {i.name for i in self.s.get_inputs()}; r = os.path.join(os.path.dirname(d.rstrip("/")), "rank"); self.rank = Ranker(r, threads) if os.path.exists(r + "/model.onnx") else None

    def __call__(self, texts):
        out = []
        for i in range(0, len(texts), 16):
            e = self.t.encode_batch(texts[i:i + 16]); ids = np.array([x.ids for x in e], "i8"); m = np.array([x.attention_mask for x in e], "i8")
            f = {"input_ids": ids, "attention_mask": m, "token_type_ids": np.zeros_like(ids)}
            h = self.s.run(None, {k: v for k, v in f.items() if k in self.names})[0]; v = (h * m[..., None]).sum(1) / m.sum(1, keepdims=True); out.append(v / np.linalg.norm(v, axis=1, keepdims=True))
        return np.concatenate(out)
