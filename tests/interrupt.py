"""Does the agent stop when it should, and only then? python tests/interrupt.py [trials per kind] [calls at once]
The real call engine, voice detector and recognizer; only the answer to the new question is a fixed sentence, so no language model is needed.
While the agent reads out a long sentence, one thing happens:
 must stop:      question (a new question) | short (a quick "no", "stop") | echo+q (a question over the agent's own echo) | tv+q (a question over a television)
 must carry on:  listening ("ji", "acha") | cough (bursts of noise) | tv (another voice, 20 dB quieter than the caller) | echo (speakerphone)
Callers are 10 synthetic voices; coughs are shaped noise, not recordings of people."""
import sys, os; os.environ.setdefault("OPENBLAS_NUM_THREADS", "1"); import asyncio, time, collections, json, numpy as np
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path[:0] = [R, R + "/tests/niches"]
import live_calls as L; from voiceagent.call import Call, Engine; from voiceagent.stt import STT; from voiceagent.tts import TTS; from voiceagent.brain import Agent, Say, P; from voiceagent.audio import *; from voiceagent.store import Store
LONG = "جی، ہم روز صبح نو بجے سے رات دس بجے تک کھلے ہوتے ہیں، اور ڈیلیوری پورے شہر میں کرتے ہیں۔ تین ہزار روپے سے زیادہ کے آرڈر پر ڈیلیوری کا کوئی خرچہ نہیں ہوتا، اور سامان عام طور پر دو دن میں پہنچ جاتا ہے۔"
Q = ["ڈاکٹر کی فیس کتنی ہے", "آپ کا آفس کہاں ہے", "کیا اتوار کو کھلا ہوتا ہے", "How much does it cost?", "مجھے کچھ اور پوچھنا ہے", "Do you deliver to Karachi?", "پیسے کیسے دینے ہیں", "ایک منٹ میری بات سنیں"]
S = ["نہیں", "نہیں نہیں", "رکیں", "no", "stop", "wait", "سنیں", "ہیلو"]; B = ["جی", "اچھا", "جی جی", "okay", "ٹھیک ہے", "ہاں", "اچھا جی", "yes"]
TV = ["آج شہر میں موسم خشک رہے گا جبکہ رات کے وقت ہلکی سردی ہو گی اور صبح دھند پڑنے کا امکان ہے", "The match was stopped because of rain and will start again tomorrow morning at the same ground", "حکومت نے نئے بجٹ کا اعلان کر دیا ہے جس میں تعلیم کے لیے زیادہ رقم رکھی گئی ہے"]
STOP = ("question", "short", "echo+q", "tv+q"); rng = np.random.default_rng(int(os.environ.get("SEED", 11)))


class Line(L.Line):
    def __init__(self): super().__init__(); self.sent = []
    async def send(self, pcm): self.sent.append((time.monotonic(), from_pcm16(pcm))); await super().send(pcm)


def cough():
    y = [np.convolve(rng.normal(0, 1, n := int(rng.uniform(1000, 2000))) * np.exp(-np.arange(n) / rng.uniform(250, 600)), np.hanning(int(rng.integers(4, 12))), "same") for _ in range(rng.integers(1, 4))]
    x = np.concatenate([p for z in y for p in (z, np.zeros(int(rng.uniform(400, 1600))))]); return x / np.abs(x).max() * rng.uniform(.3, .7)


async def trial(kind, a, eng, C, i):
    who = i % C.n; line = Line(); calls = []; ev = []; a_ = a.__class__.__new__(a.__class__); a_.__dict__.update(a.__dict__); done = False; noise = rng.uniform(.001, .004)
    async def turn(s, text, lang, commit=None): calls.append(text); s.n += 1; yield Say("جی، ابھی بتاتی ہوں۔", "ur")
    a_.turn = turn; what = {"question": Q, "echo+q": Q, "tv+q": Q, "short": S, "listening": B}.get(kind); text = what[i % len(what)] if what else kind
    def say(who, text):
        for k in range(C.n):  # some voices say nothing at all for a single short word: take the next one
            try: return C((who + k) % C.n, text)
            except IndexError: pass
    x = await eng.run(say, who, text) if what else cough() if kind == "cough" else np.zeros(0)
    tv = (await eng.run(say, who + 3, TV[i % 3])) * .1 if "tv" in kind else None
    async def on(e): ev.append(e)
    c = Call(eng, a_, line, 8000, on_event=on); q = []; gain, lag = rng.uniform(.25, .6), rng.uniform(.06, .25); room = rng.normal(0, 1, 160) * np.exp(-np.arange(160) / 30); room[0] = 3; room /= np.abs(np.fft.rfft(room, 512)).max()
    async def feed():
        t = time.monotonic(); k = 0; tail = np.zeros(159); j = 0
        while not done:
            f = q.pop(0) if q else np.zeros(160); f = f + rng.normal(0, noise, 160)
            if tv is not None: f = f + np.take(tv, range(k, k + 160), mode="wrap"); k += 160
            if "echo" in kind:
                e = np.zeros(160)
                if j < len(line.sent) and line.sent[j][0] + lag <= time.monotonic(): e = line.sent[j][1]; j += 1
                y = np.convolve(np.concatenate([tail, e]), room, "valid"); tail = np.concatenate([tail, e])[-159:]; f = f + y[:160] * gain
            c.feed(pcm16(from_ulaw(ulaw(np.clip(f, -1, 1))))); t += .02; await asyncio.sleep(max(0, t - time.monotonic()))
    ts = [asyncio.create_task(c.run()), asyncio.create_task(feed())]
    while not line.t: await asyncio.sleep(.01)
    await asyncio.sleep(rng.uniform(1.0, 2.5)); t0 = time.monotonic(); early = sum(e["type"] == "interrupted" for e in ev)
    if len(x): x = np.pad(x, (0, -len(x) % 160)); q.extend(x.reshape(-1, 160))
    await asyncio.sleep(len(x) / 8000 + 3 if len(x) else 5); t = [y for y in line.t if y > t0 - .1]; done = True
    gap = next((u for u, v in zip(t, t[1:] + [time.monotonic()]) if v - u > .35), None)  # the agent fell silent here
    stopped = any(e["type"] == "interrupted" for e in ev); c.closed.set(); await asyncio.gather(*ts, return_exceptions=True)
    return dict(kind=kind, said=text, voice=who, stopped=stopped and not early, early=bool(early), ms=round((gap - t0) * 1000) if gap and stopped and not early else None, heard=calls, back=bool(not calls and t and time.monotonic() - t[-1] < .8 or not calls and not stopped))


async def main(n=15, par=3):
    stt = STT(R + "/models", workers=par, threads=1); tts = TTS(R + "/models", keep=R + "/data/demo/speech"); a = Agent(R + "/config/agents/mobiles.yaml", Store(), None, None, R)
    a.c["greeting"] = {"ur": LONG, "en": LONG}; [tts.record(t, "ur") for t in (LONG, "جی، ابھی بتاتی ہوں۔")]; [tts.record(t[0], "ur") for v in P.values() for t in v]; C = L.Callers(); [stt(tts(LONG, "ur")[:32000], None) for _ in range(3)]
    kinds = ["question", "short", "echo+q", "tv+q", "listening", "cough", "tv", "echo"]; todo = iter([(k, i) for i in range(n) for k in kinds]); out = []; e = Engine(stt, tts, workers=par + 1)
    async def w():
        for k, i in todo: out.append(await trial(k, a, e, C, i))
    await asyncio.gather(*(w() for _ in range(par))); json.dump(out, open(R + "/data/interrupt.json", "w"), ensure_ascii=False)
    for k in kinds:
        r = [x for x in out if x["kind"] == k]; ms = sorted(x["ms"] for x in r if x["ms"] is not None)
        if k in STOP: print(f"{k:10} stopped {sum(x['stopped'] for x in r)}/{len(r)}, too early {sum(x['early'] for x in r)}, heard as a turn {sum(bool(x['heard']) for x in r)} | ms median {ms[len(ms) // 2] if ms else '-'} slowest {ms[-1] if ms else '-'}")
        else: b = [x for x in r if x["heard"]]; print(f"{k:10} never paused {sum(not (x['stopped'] or x['early']) for x in r)}, paused and carried on {sum((x['stopped'] or x['early']) and not x['heard'] for x in r)}, wrongly gave up its answer {len(b)} of {len(r)}")
    for x in out:
        if (x["kind"] in STOP and not (x["stopped"] and x["heard"])) or (x["kind"] not in STOP and x["heard"]): print("  X", x)
asyncio.run(main(*map(int, sys.argv[1:])))
