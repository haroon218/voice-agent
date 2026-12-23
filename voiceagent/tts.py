"""Text to speech. Our own voices (config/voices: sana, hina, omar) speak Urdu and English through Supertonic 3; Piper voices still work as a lighter choice."""
import json, unicodedata, re, threading, functools, numpy as np, onnxruntime as ort, yaml, os
from piper_tts import PiperVoice, SynthesisConfig
from .text import speakable
from .audio import resample
from .urdu import to_hindi

EN2UR = [("ɚ", "ər"), ("ɝ", "ər"), ("ɜː", "əː"), ("ɜ", "ə"), ("θ", "t̪"), ("ð", "d̪"), ("w", "ʋ"), ("ɹ", "r"), ("ʌ", "ə"), ("ɾ", "t"), ("ᵻ", "ɪ"), ("ɐ", "ə"), ("ɔː", "ɔː"), ("ɡ", "ɡ"), ("æ", "ɛ")]


SYN = dict(length_scale=1.08, noise_scale=0.5, noise_w_scale=0.6)  # chosen by scripts/check_voice.py


class Voice:
    def __init__(self, models, name, lang, threads=1, **syn):
        self.v = PiperVoice.load(f"{models}/{name}.onnx"); self.lang, self.name = lang, name
        o = ort.SessionOptions(); o.intra_op_num_threads = threads
        self.v.session = ort.InferenceSession(f"{models}/{name}.onnx", o, providers=["CPUExecutionProvider"])
        self.rate = self.v.config.sample_rate; self.cfg = SynthesisConfig(**syn) if syn else None
        self.map = self.v.config.phoneme_id_map; self.lock = threading.Lock()

    def phonemes(self, text):
        """Phonemes per sentence. Latin words inside Urdu get English pronunciation mapped to sounds this voice was trained on."""
        if self.lang != "ur" or not re.search("[A-Za-z]", text): return self.v.phonemize(text)
        from piper_tts.phonemize_espeak import EspeakPhonemizer
        en = EspeakPhonemizer(); out = []
        for part in re.split(r"([A-Za-z][A-Za-z' ]*)", text):
            if not part.strip(): continue
            if re.match("[A-Za-z]", part):
                s = "".join("".join(p) for p in en.phonemize("en-us", part))
                for a, b in EN2UR: s = s.replace(a, b)
                p = [c for c in s if c in self.map]
            else: p = [c for sent in self.v.phonemize(part) for c in [*sent, " "]]
            out += p + [" "]
        return [out]

    def say(self, text):
        a = []
        with self.lock: ph = self.phonemes(text)
        for p in ph:
            if p: a += [self.v.phoneme_ids_to_audio(self.v.phonemes_to_ids(p), self.cfg)]
        a = [x[0] if isinstance(x, tuple) else x for x in a]
        return np.concatenate(a).astype("f4") if a else np.zeros(1, "f4")


VOICES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "config/voices")


class Blend:
    """One of our own voices: a mix of the model's stock styles, so it copies no real person. The same voice speaks both languages; Urdu goes in as Hindi letters."""
    core = {}; rate = 44100

    def __init__(self, models, name, lang, threads=2, steps=6, speed=1.1, **_):
        d = f"{models}/supertonic/"; self.lang, self.name, self.steps, self.speed = lang, name, steps, speed; self.cfg = f"{speed}"
        if not self.core:
            def ses(f): o = ort.SessionOptions(); o.intra_op_num_threads = threads; return ort.InferenceSession(f"{d}{f}.onnx", o, providers=["CPUExecutionProvider"])
            self.core.update({f: ses(f) for f in ("duration_predictor", "text_encoder", "vector_estimator", "vocoder")}, idx=json.load(open(d + "unicode_indexer.json")), c=json.load(open(d + "tts.json")))
        z = np.load(f"{VOICES}/{name}.npz"); self.ttl, self.dp = z["ttl"].astype("f4"), z["dp"].astype("f4")

    def say(self, text, steps=None):
        K = self.core; n = steps or self.steps; tag = "hi" if self.lang == "ur" else "en"; t = unicodedata.normalize("NFKD", to_hindi(text) if self.lang == "ur" else text)
        if not re.search(r"[.!?,]$", t): t += "."
        ids = np.array([[i for c in f"<{tag}>{t}</{tag}>" if (i := K["idx"][ord(c)] if ord(c) < len(K["idx"]) else -1) >= 0]], "i8"); m = np.ones((1, 1, ids.shape[1]), "f4")
        d = float(K["duration_predictor"].run(None, {"text_ids": ids, "style_dp": self.dp, "text_mask": m})[0].max()) / self.speed; e = K["text_encoder"].run(None, {"text_ids": ids, "style_ttl": self.ttl, "text_mask": m})[0]
        c = K["c"]; q = c["ttl"]["chunk_compress_factor"]; L = int(np.ceil(d * self.rate / (c["ae"]["base_chunk_size"] * q)))
        x = np.random.default_rng(0).standard_normal((1, c["ttl"]["latent_dim"] * q, L)).astype("f4"); lm = np.ones((1, 1, L), "f4")
        for k in range(n): x = K["vector_estimator"].run(None, {"noisy_latent": x, "text_emb": e, "style_ttl": self.ttl, "text_mask": m, "latent_mask": lm, "current_step": np.array([k], "f4"), "total_step": np.array([n], "f4")})[0]
        y = K["vocoder"].run(None, {"latent": x})[0].reshape(-1)[:int(d * self.rate)]; loud = np.flatnonzero(np.abs(y) > 0.01)
        return y[max(0, loud[0] - 900):loud[-1] + 3000] if len(loud) else y  # no silence before the first word


def make_voice(models, name, lang, **syn): return Blend(models, name, lang) if os.path.exists(f"{VOICES}/{name}.npz") else Voice(models, name, lang, **{**SYN, **syn})


class TTS:
    def __init__(self, models, ur="sana", en="sana", lexicon=None, ur_syn=None, en_syn=None, keep=None):
        self.keep = keep; self.voices = {"ur": make_voice(models, ur, "ur", **(ur_syn or {})), "en": make_voice(models, en, "en", **(en_syn or {}))}
        self.lex = {"ur": {}, "en": {}}
        for p in [*(lexicon or []), *(f"{os.path.dirname(models)}/config/lexicon_{v}.yaml" for v in (ur, en))]:
            if os.path.exists(p):
                for k, d in (yaml.safe_load(open(p)) or {}).items(): self.lex[k].update(d or {})
        self.cached = functools.lru_cache(512)(self._say)

    def _file(self, text, lang):
        import hashlib; v = self.voices[lang]; t = speakable(text, lang, self.lex[lang]); k = f"{v.name}|{v.cfg}|{to_hindi(t) if lang == 'ur' else t}"; return f"{self.keep}/{hashlib.sha1(k.encode()).hexdigest()}.npy"

    def record(self, text, lang):
        """Keep a fixed sentence on disk, so a restart does not speak it all again."""
        f = self._file(text, lang)
        if not os.path.exists(f): os.makedirs(self.keep, exist_ok=True); np.save(f + ".tmp.npy", (self._make(text, lang, 8) * 32767).astype("i2")); os.replace(f + ".tmp.npy", f)

    def _say(self, text, lang):
        f = self.keep and self._file(text, lang)
        return np.load(f).astype("f4") / 32767 if f and os.path.exists(f) else self._make(text, lang)

    def _make(self, text, lang, steps=None):
        v = self.voices[lang]; t = speakable(text, lang, self.lex[lang]); x = v.say(t, steps) if isinstance(v, Blend) else v.say(t)
        p = np.abs(x).max(); return resample(x * (0.7 / p if p > 0 else 1), v.rate, 16000)

    def __call__(self, text, lang): return self.cached(text, lang)
