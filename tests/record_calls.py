"""Record demo calls through the real call engine: python tests/record_calls.py <company id> <out folder> [a|b|c]
The caller is a synthetic voice; nothing in the agent's part is edited. a: Urdu, Sana. b: Urdu, Omar. c: mixed and English, Hina.
t1, t2: for the company in data/techbridge."""
import sys, os, asyncio, time, wave, yaml, shutil, glob, numpy as np
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path[:0] = [R, R + "/tests/niches"]
import live_calls as L; from voiceagent.call import Call, Engine; from voiceagent.stt import STT; from voiceagent.tts import TTS; from voiceagent.brain import Agent, P, male; from voiceagent.audio import *
from voiceagent.llm import LLM; from voiceagent.kb import Embedder; from voiceagent.store import Store; from voiceagent.text import is_urdu
CALLS = {  # (voice, caller, [(what the caller says, seconds into the agent's reply to cut in; 0 = wait)])
    "a": ("sana", 3, [("السلام علیکم", 0), ("آپ کی دکان کب تک کھلی رہتی ہے", 0), ("پرانے موبائل پر کوئی وارنٹی ملتی ہے", 0), ("موبائل کی بیٹری بدلوانی ہے کتنے پیسے لگیں گے", 0), ("اچھا اور کیا قسطوں پر فون مل جائے گا", 1.6), ("کیا آپ ٹی وی بھی بیچتے ہیں", 0), ("نہیں شکریہ، اللہ حافظ", 0)]),
    "b": ("omar", 5, [("کراچی میں ڈیلیوری کر دیتے ہیں", 0), ("پیسے ایزی پیسہ سے بھیج سکتی ہوں", 0), ("کیا آپ لیپ ٹاپ ٹھیک کرتے ہیں", 0), ("آپ کی دکان کہاں پر ہے", 0), ("آپ کے مالک کا کیا نام ہے", 0), ("نہیں بس ٹھیک ہے، اللہ حافظ", 0)]),
    "c": ("hina", 1, [("Hello, do you speak English?", 0), ("How long does it take to replace a broken screen?", 0), ("Are your new phones PTA approved?", 0), ("Do you sell gaming consoles?", 0), ("No thank you, goodbye", 0)]),
    "t1": ("sana", 3, [("السلام علیکم", 0), ("آپ کی کمپنی کیا کام کرتی ہے", 0), ("لاہور میں آپ کا آفس کہاں ہے", 0), ("مجھے موبائل ایپ بنوانی ہے کتنے پیسے لگیں گے", 0), ("اور پراجیکٹ کے بعد سپورٹ بھی دیتے ہیں", 1.5), ("آپ کے سی ای او کا نام کیا ہے", 0), ("نہیں شکریہ، اللہ حافظ", 0)]),
    "t2": ("omar", 1, [("Hello, what services do you offer?", 0), ("Can you connect AI to our existing software?", 0), ("How long does SEO take to show results?", 0), ("Can you guarantee first page on Google?", 0), ("What is your phone number in Dubai?", 0), ("No thank you, goodbye", 0)]),
    "t3": ("hina", 5, [("السلام علیکم مجھے ایک پروپوزل چاہیے", 0), ("میرا نام احمد علی ہے", 0), ("نیو لائٹ ٹریڈرز", 0), ("پاکستان", 0), ("صفر تین صفر صفر ایک دو تین چار پانچ چھ سات", 0), ("موبائل ایپ", 0), ("گاہک آن لائن آرڈر دے سکیں", 0), ("دو مہینے میں", 0), ("جی ہاں بھیج دیں", 0), ("نہیں شکریہ، اللہ حافظ", 0)])}


async def main(id, out, which):
    os.makedirs(out, exist_ok=True); llm = LLM(); emb = Embedder(R + "/models/e5"); stt = STT(R + "/models", workers=1, threads=2); C = L.Callers(); tmp = R + "/data/demo"
    for k in which:
        v, who, turns = CALLS[k]; man = v == "omar"; c = yaml.safe_load(open(f"{R}/config/agents/{id}.yaml")); ur, en = c["company"]["ur"], c["company"]["en"]; n = {"sana": ("ثنا", "Sana"), "hina": ("حنا", "Hina"), "omar": ("عمر", "Omar")}[v]
        c["persona"] = dict(name=dict(ur=n[0], en=n[1]), gender="male" if man else "female"); c["greeting"]["ur"] = f"السلام علیکم، {ur} سے {n[0]} بات کر {'رہا' if man else 'رہی'} ہوں۔ جی بتائیں، میں آپ کی کیا مدد کر {'سکتا' if man else 'سکتی'} ہوں؟"
        f = f"{tmp}/{id}-{v}.yaml"; yaml.safe_dump(c, open(f, "w"), allow_unicode=True); a = Agent(f, Store(f"{tmp}/{time.time()}.db"), llm, emb, R)
        tts = TTS(R + "/models", ur=v, en=v, keep=f"{tmp}/speech"); [tts.record(t, l) for l in ("ur", "en") for t in [*a.phrases(l), *(male(x) if man and l == "ur" else x for x in Call.FILL[l]), *(x[l] for x in a.cards if x.get(l) and (len(a.cards) < 60 or k != "t3" and l == ("ur" if is_urdu(turns[1][0]) else "en")))]]; tts.record(c["greeting"]["ur"], "ur"); [tts(t, l) for l in ("ur", "en") for t in a.phrases(l)]
        await llm.text([{"role": "system", "content": a.system}, {"role": "user", "content": "["}], slot=0, max_tokens=1, wait=180); a.saved = f"demo-{v}.bin"; await llm.slot(0, "save", a.saved); a.kb.traits("test"); len(a.cards) > 60 and await a.pick("hello there"); stt(tts(a.phrases("ur")[0], "ur"), None)
        X = [C(who, t) for t, _ in turns]; e = Engine(stt, tts); e.slots.append(0); line = L.Line(); rec = f"{tmp}/rec-{v}"; shutil.rmtree(rec, ignore_errors=True)
        spoke = [0, 0]
        async def on(x):
            if x["type"] == "agent": spoke[0] += 1; spoke[1] = time.monotonic()
            if x["type"] in ("caller", "agent", "interrupted", "transfer", "end"): print(f"  {time.monotonic() - t0:5.1f}s {x['type']}: {x.get('text', x.get('latency_ms', ''))} {[x.get(k) for k in ('stt_ms', 'prepare_ms', 'response_ms')] if x['type'] == 'caller' and 'stt_ms' in x else ''}", flush=True)
        t0 = time.monotonic(); call = Call(e, a, line, 8000, record=rec, on_event=on); q = []; done = False; rng = np.random.default_rng(1); print(f"== {k} {v}")
        async def feed():
            t = time.monotonic()
            while not done: call.feed(pcm16(from_ulaw(ulaw((q.pop(0) if q else np.zeros(160)) + rng.normal(0, .001, 160))))); t += .02; await asyncio.sleep(max(0, t - time.monotonic()))
        async def until(g, s):
            z = time.monotonic() + s
            while not g() and time.monotonic() < z and not line.end: await asyncio.sleep(.02)
        ts = [asyncio.create_task(call.run()), asyncio.create_task(feed())]; m = 0; n0 = 0
        for (t, cut), x in zip(turns, X):
            await until(lambda: len(line.t) > m, 15)
            await until(lambda: spoke[0] > n0 and line.t and line.t[-1] > spoke[1] + .3, 15)  # the real answer has begun, not only a "ji"
            if cut: await asyncio.sleep(cut)
            else: await until(lambda: line.t and time.monotonic() - line.t[-1] > 2.2 and not (call.job and not call.job.done()), 25)
            x = np.pad(x, (0, -len(x) % 160)); q.extend(x.reshape(-1, 160)); await asyncio.sleep(len(x) / 8000); m = len(line.t); n0 = spoke[0]
        await until(lambda: False, 10); await asyncio.sleep(.5); done = True; call.closed.set(); await asyncio.gather(*ts, return_exceptions=True)
        w = wave.open(glob.glob(rec + "/*.wav")[0]); y = np.frombuffer(w.readframes(w.getnframes()), "i2").reshape(-1, 2).astype("f4").sum(1); z = np.flatnonzero(np.abs(y) > 900); y = y[max(0, z[0] - 1600):z[-1] + 4000]
        o = wave.open(f"{out}/call_{k}_{v}.wav", "wb"); o.setnchannels(1); o.setsampwidth(2); o.setframerate(8000); o.writeframes(np.clip(y, -32000, 32000).astype("i2").tobytes()); o.close()
    await llm.close()
import logging; os.environ.get("VOICE_DEBUG") and logging.basicConfig(level=logging.INFO, format="%(relativeCreated)d %(name)s %(message)s")
asyncio.run(main(sys.argv[1], sys.argv[2], sys.argv[3:] or list("abc")))
