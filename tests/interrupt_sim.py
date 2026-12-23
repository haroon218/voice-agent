"""The same situations as tests/interrupt.py, for the listening part only, much faster than real time: python tests/interrupt_sim.py [trials per kind] [-v]
Counts pauses of the agent's voice, and whether the caller's words were cut out whole."""
import sys, os, pickle, asyncio, numpy as np, time, collections
sys.argv, argv = sys.argv[:1], sys.argv[1:]
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path[:0] = [R, R + "/tests"]
import types; src = open(R + "/tests/interrupt.py").read().rsplit("asyncio.run(main", 1)[0]; I = types.ModuleType("I"); I.__file__ = R + "/tests/interrupt.py"; exec(compile(src, I.__file__, "exec"), I.__dict__)
from voiceagent.call import Call; from voiceagent.audio import *
LOUD = float(os.environ.get("LOUD", 1))  # 0.2: a very quiet caller


def sounds(n):
    f = R + "/data/interrupt_sounds.pkl"
    if os.path.exists(f): return pickle.load(open(f, "rb"))
    C = I.L.Callers(); d = {}
    def say(who, t):
        for k in range(C.n):
            try: return C((who + k) % C.n, t)
            except IndexError: pass
    for i in range(n):
        for k, L in (("q", I.Q), ("s", I.S), ("b", I.B)): d[k, i] = (L[i % len(L)], say(i % C.n, L[i % len(L)]))
        d["tv", i] = say(i % C.n + 3, I.TV[i % 3])
    d["agent"] = resample(I.TTS(R + "/models", keep=R + "/data/demo/speech")(I.LONG, "ur"), 16000, 8000); pickle.dump(d, open(f, "wb")); return d


async def trial(kind, i, D, rng):
    class E: pass
    class A: pass
    class T:
        async def clear(self): pass
    c = Call(E(), A(), T(), 8000); jobs = []; now = 0
    c.s = types.SimpleNamespace(form=None, log=[], pending=""); c.a.c = {}
    def prepare(): c.sure = False; c.commit = asyncio.Event(); c.job = asyncio.get_running_loop().create_future(); jobs.append((np.concatenate(c.utt), c.commit, now))
    c._prepare = prepare; c._frames(resample(D["agent"], 8000, 16000)); noise = rng.uniform(.001, .004); sent = []; gain = rng.uniform(.25, .6); lag = int(rng.uniform(3, 12)); room = rng.normal(0, 1, 160) * np.exp(-np.arange(160) / 30); room[0] = 3; room /= np.abs(np.fft.rfft(room, 512)).max()
    x = {"question": "q", "echo+q": "q", "tv+q": "q", "short": "s", "listening": "b"}.get(kind); x = D[x, i][1] * LOUD if x else I.cough() if kind == "cough" else np.zeros(0); start = int(rng.uniform(50, 125)); N = start + len(x) // 160 + 100
    mic = np.zeros(N * 160); mic[start * 160:start * 160 + len(x)] = x
    if "tv" in kind: mic += np.resize(D["tv", i], len(mic)) * .1
    mic += rng.normal(0, noise, len(mic)); tail = np.zeros(159); pauses = []; done = None; last = 0
    for now in range(N):
        f = mic[now * 160:now * 160 + 160]
        if "echo" in kind:
            e = sent[now - lag] if now >= lag else np.zeros(160); y = np.concatenate([tail, e]); tail = y[-159:]; f = f + np.convolve(y, room, "valid") * gain
        b = len(c.barge); c.feed(pcm16(from_ulaw(ulaw(np.clip(f, -1, 1)))))
        if len(c.barge) > b: pauses.append((now - start) * 20)
        if c.commit and c.commit.is_set() and c.job and not c.job.done():
            if kind in I.STOP and now * 160 < start * 160 + len(x) or kind not in I.STOP: c.out.extend(c.pause_reply or [])  # carried on
            elif done is None: done = (now - start) * 20 - len(x) // 8
            c.job.cancel(); c.job = None
        g = c.out.popleft() if c.out else np.zeros(160, "f4"); c._play(np.asarray(g, "f4")); sent.append(g)
    await asyncio.sleep(0); return pauses, done, len(x) // 8


async def main(n=30, v=False):
    D = sounds(30); rng = np.random.default_rng(3); I.rng = rng
    for k in ("question", "short", "echo+q", "tv+q", "listening", "cough", "tv", "echo"):
        t = time.time(); r = [await trial(k, i, D, rng) for i in range(n)]; early = sum(any(p < 0 for p in x[0]) for x in r); s = sorted(min([p for p in x[0] if p >= 0], default=9999) for x in r); e = sorted(x[1] if x[1] is not None else 9999 for x in r)
        if k in I.STOP: print(f"{k:9} stopped {sum(y < 700 for y in s)}/{n}, median {s[n // 2]} slowest {s[-1]} ms | paused before it {early} | turn ended {sum(y < 1500 for y in e)}/{n}, median {e[n // 2]} ms after the last word   ({time.time() - t:.0f} s)")
        else: print(f"{k:9} calls with a pause {sum(bool(x[0]) for x in r)}/{n}, pauses {sum(len(x[0]) for x in r)}   ({time.time() - t:.0f} s)")
        if v: print("   ", [(x[0][:3], x[1]) for x in r][:12])
asyncio.run(main(int(argv[0]) if argv and argv[0].isdigit() else 30, "-v" in argv))
