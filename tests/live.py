"""Phone calls in real time through the open WebSocket API. The caller is a different synthetic voice at 8 kHz mu-law with line noise.
Timing is measured on the caller's side from the audio itself. python tests/live.py [--sip] [names...]
--sip places a real SIP call through Asterisk (mu-law RTP) instead; needs the test Asterisk described in README."""
import warnings; warnings.simplefilter('ignore')
import sys, os, asyncio, json, re, time, numpy as np, aiohttp
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, R)
from voiceagent.tts import TTS; from voiceagent.audio import *; from voiceagent.text import is_urdu
tts = TTS(R + "/models", "fasih", "norman", [R + "/config/lexicon.yaml"]); rng = np.random.default_rng(1); CACHE = {}
def speech(t):
    if t not in CACHE:
        x = tts(t, "ur" if is_urdu(t) else "en"); x = resample(x, 16000, 8000); i = np.flatnonzero(np.abs(x) > .02); x = x[max(0, i[0] - 400):i[-1]]; CACHE[t] = x / np.abs(x).max() * .5
    return CACHE[t]
S = {  # caller number, steps: (say, expected) | ("INT", say, expected): interrupt the agent while it talks | ("NOISE",): cough while agent talks
 "hours": ("", [("کلینک کتنے بجے کھلتا ہے", "9|نو"), ("ڈاکٹر کی فیس کتنی ہے", "2000"), ("گاڑی کہاں کھڑی کریں", "پارکنگ"), ("شکریہ خدا حافظ", "حافظ")]),
 "book": ("0311", [("مجھے جلد کے ڈاکٹر کو دکھانا ہے", "کس دن"), ("جمعہ کو", "کس وقت"), ("صبح گیارہ بجے", "نام"), ("میرا نام علی خان ہے", "کر دوں"), ("جی ہاں", "ہو گئی"), ("نہیں شکریہ خدا حافظ", "حافظ")]),
 "book2": ("0312", [("مجھے اپائنٹمنٹ چاہیے", "کس ڈاکٹر"), ("اسکن کے ڈاکٹر", "فاطمہ"), ("جمعہ کو", "جمعہ"), ("صبح گیارہ بجے", "نام"), ("میرا نام علی خان ہے", "کر دوں"), ("جی ہاں", "ہو گئی"), ("نہیں شکریہ خدا حافظ", "حافظ")]),
 "back": ("0312", [("میری اپائنٹمنٹ کب ہے", "فاطمہ.*جمعہ"), ("اسے کینسل کر دیں", "کر دوں"), ("جی ہاں", "کینسل ہو گئی"), ("بہت شکریہ اللہ حافظ", "حافظ")]),
 "mini": ("", [("کلینک کتنے بجے کھلتا ہے", "9|نو")]),
 "barge": ("", [("INT", "ڈاکٹر کی فیس کتنی ہے", "2000"), ("INT", "خون کے ٹیسٹ کی رپورٹ کب ملے گی", "24"), ("NOISE",), ("INT", "کلینک کا پتہ کیا ہے", "مال روڈ")]),
 "english": ("", [("What are your opening hours", "9"), ("INT", "How much is the consultation fee", "2000"), ("Do you do dental work", "don't (actually |)(have|know)"), ("Yes please", "transfer")]),
}
class Sip:
    """A SIP call through Asterisk that behaves like the WebSocket client below. The caller's audio also travels over RTP."""
    closed = False
    async def open(self, h, who, to="1000"):
        import uuid, struct; self.st = struct; self.id = str(uuid.uuid4()); got = asyncio.get_running_loop().create_future()
        async def on(r, w): got.set_result((r, w)); await asyncio.sleep(3600)
        self.srv = await asyncio.start_server(on, "127.0.0.1", 9193); self.h = h; self.f = open(R + "/data/server.log", errors="ignore"); self.f.seek(0, 2)
        async with h.post("http://127.0.0.1:8088/ari/channels", params=dict(endpoint=f"PJSIP/{to}@loop", context="caller", extension="500", priority="1", callerId=who or "anonymous"), json={"variables": {"CALLUUID": self.id}}, auth=aiohttp.BasicAuth("voiceagent", "testpass")) as r: self.chan = (await r.json())["id"]
        self.r, self.w = await asyncio.wait_for(got, 10); return self
    async def send_bytes(self, u): b = pcm16(from_ulaw(u)); self.w.write(self.st.pack(">BH", 0x10, len(b)) + b); await self.w.drain()
    async def events(self, put):
        while not self.closed:
            for l in self.f.readlines():
                i = l.find('{"type"')
                if i > 0:
                    try: put(json.loads(l[i:]))
                    except ValueError: pass
            await asyncio.sleep(.05)
    async def audio(self):
        try:
            while True:
                k, n = self.st.unpack(">BH", await self.r.readexactly(3)); d = await self.r.readexactly(n)
                if k == 0x10: yield from_pcm16(d)
                elif k == 0: return
        except (asyncio.IncompleteReadError, ConnectionError): return
    async def close(self):
        self.closed = True; self.w.close(); self.srv.close()
        async with self.h.delete(f"http://127.0.0.1:8088/ari/channels/{self.chan}", auth=aiohttp.BasicAuth("voiceagent", "testpass")): pass

SIP = "--sip" in sys.argv
async def call(name, url="ws://127.0.0.1:8080/v1/stream"):
    who, steps = S[name]; out = []; ev = []; st = {"last": 0.0, "end": False}; res = dict(ok=0, n=0, resp=[], ans=[], stop=[], false=0)
    async with aiohttp.ClientSession() as h:
        ws = await (Sip().open(h, who) if SIP else h.ws_connect(url)); q = []
        if not SIP: await ws.send_json({"agent": "clinic", "caller": who, "encoding": "ulaw", "rate": 8000})
        def hear(x):
            if len(x) and np.abs(x).max() > .01: out.append(time.monotonic()); st["last"] = out[-1]
        async def rx():
            if SIP:
                e = asyncio.create_task(ws.events(lambda e: ev.append((time.monotonic(), e))))
                async for x in ws.audio(): hear(x)
                await asyncio.sleep(.2); e.cancel()
            else:
                async for m in ws:
                    if m.type == aiohttp.WSMsgType.BINARY: hear(from_ulaw(m.data))
                    elif m.type == aiohttp.WSMsgType.TEXT: ev.append((time.monotonic(), json.loads(m.data)))
            st["end"] = True
        def died(t):
            if not t.cancelled() and t.exception(): print('  TEST CLIENT ERROR', repr(t.exception()))
        async def tx():
            n = time.monotonic()
            while not st["end"]:
                f = q.pop(0) if q else np.zeros(160); f = f + rng.normal(0, .003, 160)
                try: await ws.send_bytes(ulaw(f))
                except Exception as e: print('  TEST CLIENT stopped sending', repr(e)) if not st['end'] else None; return
                n += .02; await asyncio.sleep(max(0, n - time.monotonic()))
        a, b = asyncio.create_task(rx()), asyncio.create_task(tx()); a.add_done_callback(died); b.add_done_callback(died)
        def put(x): x = np.pad(x, (0, -len(x) % 160)); q.extend(x.reshape(-1, 160)); return len(x) / 8000
        async def talking(t=15):
            e = time.monotonic() + t
            while time.monotonic() - st["last"] > .1 and time.monotonic() < e and not st["end"]: await asyncio.sleep(.01)
        async def quiet():
            while time.monotonic() - st["last"] < .6 and not st["end"]: await asyncio.sleep(.02)
        for step in steps:
            await talking(6)
            if step[0] == "NOISE":
                await asyncio.sleep(.6); k = len(ev); put(np.concatenate([rng.normal(0, .25, 900) * np.hanning(900)])); await asyncio.sleep(1.2); cut = any(e["type"] == "interrupted" for _, e in ev[k:]); res["false"] += cut; continue
            inter = step[0] == "INT"; say, want = step[-2:]
            if inter: await asyncio.sleep(1.0)
            else: await quiet(); await asyncio.sleep(.3)
            k = len(ev); x = speech(say); t0 = time.monotonic(); d = put(x); end = t0 + d
            if inter:
                await asyncio.sleep(d + .02); g = [t for t in out if t0 < t < end]; res["stop"].append(round((max(g) - t0) * 1000) if g else 0)
            while time.monotonic() < end: await asyncio.sleep(.01)
            while not any(t > end for t in out[-400:]) and time.monotonic() < end + 14 and not st["end"]: await asyncio.sleep(.01)
            f = [t for t in out if t > end]; res["resp"].append(round(f[0] - end, 2) if f else 99)
            while not any(e["type"] == "agent" for _, e in ev[k:]) and time.monotonic() < end + 14 and not st["end"]: await asyncio.sleep(.02)
            for _ in range(80):  # "one moment, let me check" is not the answer yet: keep listening for it
                await asyncio.sleep(.1); said = [e["text"] for _, e in ev[k:] if e["type"] == "agent"]
                if st["end"] or not said or not re.search(r"check that for you|me just check|دیکھ کے بتاتی|چیک کر لوں", said[-1]): break
            await asyncio.sleep(.3); await quiet(); res["ans"] += [e["response_ms"] / 1000 for _, e in ev[k:] if e["type"] == "caller"]; r = " ".join(e["text"] for _, e in ev[k:] if e["type"] == "agent"); heard = " / ".join(e["text"] for _, e in ev[k:] if e["type"] == "caller")
            ok = bool(re.search(want, r)); res["ok"] += ok; res["n"] += 1
            if not ok or "-v" in sys.argv: print(f"  {'ok' if ok else 'X '} [{name}] said: {say} | heard: {heard} | reply: {r[:110]}")
        await ws.close(); a.cancel(); b.cancel()
    return res
async def main():
    names = [x for x in sys.argv[1:] if x in S] or list(S); [speech(s[-2]) for n in names for s in S[n][1] if len(s) > 1]; allr = []
    for n in names: r = await call(n); print(n, r); allr.append(r)
    ans = sorted(x for r in allr for x in r["ans"]) or [0]; resp = sorted(x for r in allr for x in r["resp"]); stop = [x for r in allr for x in r["stop"]]
    print(f"LIVE {sum(r['ok'] for r in allr)}/{sum(r['n'] for r in allr)} right | silence before reply median {resp[len(resp)//2]} p95 {resp[min(len(resp)-1,int(len(resp)*.95))]} s; full answer median {ans[len(ans)//2]:.2f} p95 {ans[int(len(ans)*.95)]:.2f} s | stops after {stop} ms | false stops {sum(r['false'] for r in allr)}")
asyncio.run(main())
