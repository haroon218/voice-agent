"""One real-time phone call to each of the 200 businesses, by voice: python tests/niches/live_calls.py [url] [calls at once] [how many]
Every caller has one of 10 synthetic voices (never the agent's own), 8 kHz mu-law sound and line noise. In each call the caller
 1 talks over the greeting with a known question, 2 talks over that answer with a second known question, 3 waits, then asks something the company never told us.
Timing comes from the sound itself, as the caller would hear it. Results: data/live_calls.jsonl"""
import sys, os; os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
import json, asyncio, time, random, hashlib, numpy as np
R = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); sys.path[:0] = [R, os.path.dirname(os.path.abspath(__file__))]
import run_niches as N; from voiceagent.call import Call, Engine; from voiceagent.stt import STT; from voiceagent.tts import TTS, Blend; from voiceagent.audio import *; from voiceagent.text import is_urdu
OUT = R + "/data/live_calls.jsonl"; rng = np.random.default_rng(5)


class Callers:
    """Caller voices: Piper male and female, and stock and mixed styles at different speeds and pitches."""
    def __init__(self):
        self.p = [TTS(R + "/models", u, e) for u, e in (("fasih", "norman"), ("aegis_female", "kristin"))]; self.b = []
        for nm, sp, pitch in (("omar", 1.0, 1.0), ("omar", 1.25, 1.06), ("omar", 1.1, .93), ("hina", 1.0, 1.0), ("hina", 1.25, 1.07), ("hina", .95, .94), ("omar", 1.35, 1.0), ("hina", 1.35, .97)): self.b.append((nm, sp, pitch))
        self.n = 2 + len(self.b); self.v = {}
    def __call__(self, k, text):
        l = "ur" if is_urdu(text) else "en"
        if k < 2: x = resample(self.p[k](text, l), 16000, 8000)
        else:
            nm, sp, pitch = self.b[k - 2]; v = self.v.setdefault((nm, l), Blend(R + "/models", nm, l)); v.speed = sp; from voiceagent.text import speakable
            x = v.say(speakable(text, l, {})); x = np.interp(np.arange(0, len(x), pitch), np.arange(len(x)), x); x = resample(x, 44100, 8000)
        i = np.flatnonzero(np.abs(x) > .02); x = x[max(0, i[0] - 80):i[-1] + 80]; return x / np.abs(x).max() * .5


class Line:
    def __init__(self): self.t = []; self.end = ""
    async def send(self, pcm):
        if np.abs(from_pcm16(pcm)).max() > .01: self.t.append(time.monotonic())
    async def clear(self): pass
    async def transfer(self, to): self.end = "transfer"
    async def hangup(self): self.end = "hangup"


async def one(n, g, eng, who, voice):
    L = Line(); ev = []; r = dict(id=n["id"], voice=who, turns=[])
    async def on(e): ev.append((time.monotonic(), e))
    c = Call(eng, g, L, 8000, on_event=on); q = []; done = False
    async def feed():
        t = time.monotonic()
        while not done:
            f = q.pop(0) if q else np.zeros(160); c.feed(pcm16(from_ulaw(ulaw(f + rng.normal(0, .003, 160))))); t += .02; await asyncio.sleep(max(0, t - time.monotonic()))
    a, b = asyncio.create_task(c.run()), asyncio.create_task(feed()); heard = lambda s=.1: L.t and time.monotonic() - L.t[-1] < s
    async def until(f, s):
        e = time.monotonic() + s
        while not f() and time.monotonic() < e and not L.end: await asyncio.sleep(.01)
    Q = [(*n["known"][0], 1.2), (*n["known"][1], 0.9), (-1, n["unknown"], 0)]
    for (want, say, cut), x in zip(Q, voice):
        await until(heard, 12)
        if cut: await asyncio.sleep(cut)
        else: await until(lambda: not heard(.7), 25)
        k = len(ev); over = bool(heard()); x = np.pad(x, (0, -len(x) % 160)); t0 = time.monotonic(); q.extend(x.reshape(-1, 160)); end = t0 + len(x) / 8000
        await asyncio.sleep(end - t0); st = [t for t in L.t if t0 < t < end]; await until(lambda: L.t and L.t[-1] > end, 15); f = next((t for t in L.t if t > end), None)
        real = lambda: [e for _, e in ev[k:] if e["type"] == "agent" and e["text"] not in LOOK]
        await until(real, 15); say_ = [e for _, e in ev[k:] if e["type"] == "caller"]; ans = next((t for t, e in ev[k:] if e["type"] == "agent" and e["text"] not in LOOK), None)
        if not cut: await until(lambda: not heard(.7), 20)
        m = [int(i) for e in real() for i in range(5) if e["text"] == g.cards[i].get("ur") or e["text"] == g.cards[i].get("en")]; un = any(e["text"] in UNK for e in real())
        s = c.s.raw; import re; z = re.search(r"\[([\d,]+)\]", s or ""); m = m or ([int(i) - 1 for i in z[1].split(",")] if z else [])
        r["turns"].append(dict(want=want, said=say, heard=" / ".join(e["text"] for e in say_), ok=un if want < 0 else want in m, declined=un, over=over, stop=round((max(st) - t0) * 1000) if over and st else 0 if over else None, cut_missed=over and not any(e["type"] == "interrupted" for _, e in ev[k:]), first=round((f - end) * 1000) if f else None, answer=round((ans - end) * 1000) if ans else None, reply=" ".join(e["text"] for e in real())))
        if L.end: break
    done = True; c.closed.set(); await asyncio.gather(a, b, return_exceptions=True); return r


async def main(url, par, many):
    global LOOK, UNK
    from voiceagent.brain import P; LOOK = {t for k in ("look",) for v in P[k] for t in v} | {t for v in Call.FILL.values() for t in v}; UNK = {t for v in P["unknown"] for t in v}
    D = json.load(open(R + "/data/niches.json")); llm = N.LLM(url); emb = N.Embedder(R + "/models/e5"); store = N.Store(N.T + "/t.db"); stt = STT(R + "/models", workers=par, threads=2); tts = TTS(R + "/models", keep=N.T + "/speech"); C = Callers(); eng = []
    emb(["query: a"]); [tts.record(t, "ur") for v in P.values() for t, _ in v] + [tts.record(t, l) for l, v in Call.FILL.items() for t in v] + [tts.record(P[k][i][1], "en") for k in P for i in range(len(P[k]))]
    for k in range(par): e = Engine(stt, tts); e.slots.append(k); eng.append(e)
    for l in ("en", "ur", "en", "ur"): stt(tts(P["there"][0][l != "ur"], l), None)
    seen = {json.loads(l)["id"] for l in open(OUT)} if os.path.exists(OUT) else set(); T = list(N.niches()); T = [n for i in range(4) for n in T[i::4]][:many]; T = [(i, n) for i, n in enumerate(T) if n["id"] not in seen and n["id"] in D]
    ready = asyncio.Queue(); left = iter(T); loop = asyncio.get_running_loop()
    async def worker(k):
        for i, n in left:
            g = N.build(n, D[n["id"]], store, llm, emb); g.c["greeting"]["ur"] = f"السلام علیکم، {'کلینک' if 0 else 'جی'} ثنا بات کر رہی ہوں۔ بتائیں، میں آپ کی کیا مدد کر سکتی ہوں؟"
            def prep():  # what a running server has ready before a call
                tts.record(g.c["greeting"]["ur"], "ur"); [tts.record(c[l], l) for c in g.cards for l in ("ur", "en") if c.get(l) and (l == "ur" or any(not is_urdu(q) for _, q in n["known"]))]; g.kb.traits("test"); return [C(i % C.n, q) for q in (n["known"][0][1], n["known"][1][1], n["unknown"])]
            v = await loop.run_in_executor(None, prep); await llm.text([{"role": "system", "content": g.system}, {"role": "user", "content": "["}], slot=k, max_tokens=1, wait=180); g.saved = f"test{k}.bin"; await llm.slot(k, "save", g.saved)
            try: r = await one(n, g, eng[k], i % C.n, v)
            except Exception as e: r = dict(id=n["id"], error=repr(e), turns=[])
            open(OUT, "a").write(json.dumps(r, ensure_ascii=False) + "\n")
    await asyncio.gather(*(worker(k) for k in range(par))); await llm.close()


def report(show=True):
    X = [json.loads(l) for l in open(OUT)]; t = [x for r in X for x in r["turns"]]; K = [x for x in t if x["want"] >= 0]; U = [x for x in t if x["want"] < 0]; p = lambda v, q: sorted(v)[int(q * (len(v) - 1))] if v else None
    if show:
        for r in X:
            for x in r["turns"]:
                if not x["ok"]: print("X", r["id"], f"voice {r['voice']} | said: {x['said']} | heard: {x['heard']} | {x['reply'][:90]}")
    O = [x for x in t if x["over"]]; f = [x["first"] for x in t if x["first"] is not None]; a = [x["answer"] for x in t if x["answer"] is not None]
    print(f"calls {len(X)} (errors {sum('error' in r for r in X)}) | known {sum(x['ok'] for x in K)}/{len(K)} | unknown declined {sum(x['ok'] for x in U)}/{len(U)}\nfirst sound: median {p(f, .5)} p95 {p(f, .95)} ms | real answer: median {p(a, .5)} p90 {p(a, .9)} p95 {p(a, .95)} ms | no reply {len(t) - len(f)}\ntalked over the agent {len(O)} times: stopped {sum(not x['cut_missed'] for x in O)}, median {p([x['stop'] for x in O if not x['cut_missed']], .5)} ms, p95 {p([x['stop'] for x in O if not x['cut_missed']], .95)} ms")
if __name__ == "__main__":
    if sys.argv[1:] != ["report"]: asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8090", int(sys.argv[2]) if len(sys.argv) > 2 else 2, int(sys.argv[3]) if len(sys.argv) > 3 else 200))
    report()
