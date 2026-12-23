"""One live call: always listening, stops talking the moment the caller speaks, prepares replies during the caller's pause."""
import asyncio, collections, copy, time, uuid, wave, os, logging, numpy as np
from silero_vad_lite import SileroVAD
from .audio import resample, from_pcm16, pcm16
from .brain import Say, Transfer, Hangup, male
from .text import norm
import re
log = logging.getLogger("call")
LISTENING = re.compile(r"((جی|اچھا|ہاں|ہوں|ہمم|ٹھیک ہے|ٹھیک|اوکے|ok|okay|right|yes|yeah|hmm|mm|uh huh|i see|acha|jee|han) ?){1,3}")  # said while listening, not an interruption

STOP = re.compile(r"نہیں|نہی|رک|بس|سن|ہیلو|ایک منٹ|سوری|معاف|کیا|\b(no|nope|stop|wait|hold|hello|sorry|what|excuse|listen|pardon|hang)\b")  # short, but meant to interrupt


class Engine:
    """Models shared by all calls."""
    def __init__(self, stt, tts, workers=4):
        from concurrent.futures import ThreadPoolExecutor
        self.stt, self.tts, self.pool = stt, tts, ThreadPoolExecutor(workers); self.slots = collections.deque()

    async def run(self, f, *a): return await asyncio.get_running_loop().run_in_executor(self.pool, f, *a)


class Call:
    SPEECH, QUIET = 0.5, 0.35
    BARGE_MS = 160          # speech needed to interrupt the agent
    PREPARE_MS = 128        # pause after which a reply is prepared
    END_MS = 520            # pause that ends a turn
    END_SURE_MS = 350       # enough when the question so far is complete and its answer is ready
    END_LONG_MS = 850       # while the caller gives a name, date or number
    NOD_MS = 420            # a single unclear word shorter than this does not end the answer
    IDLE_S = 8
    FILL_MS = 750          # if the answer is not ready by then, say a short "ji" instead of leaving silence
    FILL = {"ur": ("اچھا جی۔", "ایک سیکنڈ۔"), "en": ("Okay.", "Let me see.")}

    def __init__(self, engine, agent, transport, rate=8000, caller="", id=None, record=None, on_event=None):
        self.e, self.a, self.t, self.rate = engine, agent, transport, rate; self.id = id or uuid.uuid4().hex; self.caller = caller
        self.vad = SileroVAD(rate); self.win = self.vad.window_size_samples; self.ms = self.win * 1000 / rate
        self.buf = np.zeros(0, "f4"); self.pre = collections.deque(maxlen=int(450 / self.ms)); self.utt = []; self.talking = False
        self.sure = False; self.voiced = 0.0; self.quiet = 0.0; self.hist = collections.deque(maxlen=int(320 / self.ms) + 1)
        self.out = collections.deque(); self.playing = None; self.ref = np.zeros(rate * 3 // 2, "f4"); self.nref = len(self.ref); self.nmic = 0; self.path = None; self.back = 0.0; self.fit = 9.0  # what we played, for the echo
        self.raws = collections.deque(maxlen=int(320 / self.ms) + 1); self.floor = collections.deque(maxlen=int(3000 / self.ms)); self.loud = []; self.level = 0.0  # loudness of the background, of this turn, and of the caller so far
        self.job = None; self.commit = None; self.closed = asyncio.Event(); self.last = time.monotonic(); self.idle = 0; self.said = []; self.stop_at = None
        self.metrics = []; self.barge = []; self.tasks = []; self.outcome = "ended"; self.on_event = on_event; self.rec = record; self.tape = ([], []); self.t0 = time.monotonic(); self.end_speech = None
        self.speaking_since = None; self.pause_reply = None

    async def event(self, type, **k):
        if self.on_event:
            try: await self.on_event({"type": type, "call": self.id, **k})
            except Exception: log.exception("event handler")

    async def run(self):
        self.slot = self.e.slots.popleft() if self.e.slots else -1
        self.s, g = self.a.start(self.id, self.caller, self.slot)
        self.tasks = [asyncio.create_task(self._pace()), asyncio.create_task(self._idle())]
        await self.event("start", caller=self.caller, agent=self.a.id); r = asyncio.create_task(self._ready()); await self._queue(g); await r
        await self.closed.wait(); await self.close()

    async def close(self):
        self.closed.set()
        if self.job and not self.job.done(): self.job.cancel()
        for t in self.tasks:
            if t is not asyncio.current_task(): t.cancel()
        if self.slot >= 0: self.e.slots.append(self.slot); self.slot = -1
        summ = self.a.finish(self.s, self.outcome)
        if self.rec: self._save()
        await self.event("end", outcome=self.outcome, summary=summ, frames_in=getattr(self, "got", 0), frames_with_sound=getattr(self, "live", 0), latency_ms=self.metrics, barge_ms=self.barge)

    # ---- hearing
    def feed(self, pcm: bytes):
        x = from_pcm16(pcm); self.got = getattr(self, "got", 0) + 1; self.live = getattr(self, "live", 0) + bool(len(x) and np.abs(x).max() > 0.0005)
        if self.rec: self.tape[0].append((time.monotonic() - self.t0, x))
        self.buf = np.concatenate([self.buf, x])
        while len(self.buf) >= self.win:
            c, self.buf = self.buf[:self.win], self.buf[self.win:]; self._window(c)

    @property
    def agent_audible(self): return bool(self.out)

    LEFT = 0.6   # a voice must be this loud compared with our own echo, of which some always remains
    TAPS = 240  # 30 ms of room echo at 8 kHz

    def _fit(self, x, part=1.0):
        """Explain x as the agent's own voice sent through a room. Returns the path and the unexplained share, measured on the part not used for fitting if there is one."""
        p = self.ref; n = self.TAPS * self.rate // 8000
        if len(x) < 4 * n or len(p) < len(x) + 2 * n or np.abs(p).max() < 1e-3: return None, 9.0
        m = 1 << (len(p) + len(x) - 1).bit_length(); c = np.fft.irfft(np.fft.rfft(p, m) * np.conj(np.fft.rfft(x, m)), m)[:len(p) - len(x)]
        w = np.concatenate([[0], np.cumsum(p.astype("f8") ** 2)]); w = w[len(x):len(x) + len(c)] - w[:len(c)]
        if float((np.abs(c) / np.sqrt(np.maximum(w, 1e-4) * (x @ x + 1e-9))).max()) < 0.45: return None, 9.0  # nothing like our voice: skip the costly part
        k = int(np.abs(c).argmax()) - n // 8; A = p[np.clip(np.arange(len(x))[:, None] + k - np.arange(n)[None], 0, len(p) - 1)]; q = int(len(x) * part)  # x[t] = sum h[d] * p[t + k - d]
        B = A[:q]; G = B.T @ B; h = np.linalg.solve(G + np.eye(n) * (np.trace(G) / n * 1e-3 + 1e-9), B.T @ x[:q]); r = x - A @ h; v = slice(q, None) if part < 1 else slice(None)
        return (self.nref - len(p) + k - (self.nmic - len(x)), h.astype("f4")), float((r[v] ** 2).sum() / max(1e-9, (x[v] ** 2).sum()))

    def _learn_echo(self, raw, clean):
        """While we speak: is our own voice coming back (speakerphone)? Believed only if the path also predicts sound it was not made from: another person's vowels can look like ours, but not twice."""
        self.nwin = getattr(self, "nwin", 0) + 1; a = np.sqrt((raw * raw).mean())
        if self.nwin % (16 if self.path else 4) or self.talking or not self.agent_audible or a < 0.004 or self.path and np.sqrt((clean * clean).mean()) < 0.4 * a: return
        path, e = self._fit(np.concatenate(self.raws), 0.6)
        if e < 0.35 and e < 1.2 * self.fit:
            if not self.path: self.floor.clear(); self.hist.clear(); self.pre.clear(); self.back = float(a)  # what came before still contains the echo
            self.path = path; self.fit = e

    def _cancel(self, c):
        """Subtract the agent's own voice from what comes in, once the echo path is known."""
        off, h = self.path; a = self.nmic - len(c) + off - len(h) + 1 - (self.nref - len(self.ref)); b = a + len(c) + len(h) - 1
        if a < 0 or b > len(self.ref): return c
        e = np.convolve(self.ref[a:b], h, "valid"); y = c - e; self.back = 0.7 * self.back + 0.3 * float(np.sqrt((e * e).mean())); return y.astype("f4") if (y * y).sum() < (c * c).sum() else c

    def _play(self, f): self.nref += len(f); self.ref = np.concatenate([self.ref, f])[-self.rate * 3 // 2:].astype("f4")

    def _window(self, c):
        raw = c; self.nmic += len(c); c = self._cancel(c) if self.path else c
        p = self.vad.process(np.ascontiguousarray(c, "f4")); now = time.monotonic(); rms = float(np.sqrt((c * c).mean()))
        sp = p > self.SPEECH and rms > 0.002
        self.raws.append(raw); self._learn_echo(raw, c)
        if not self.talking:  # a television or people in the room: much quieter than the caller, or there all along
            if sp and (rms < 0.15 * self.level or rms < self.LEFT * self.back or rms < (2 * float(np.percentile(self.floor or [0], 80)) if len(self.floor) > 15 or self.path else 0.04)): sp = False
            self.floor.append(rms)
        self.hist.append((sp, c))
        if not self.talking:
            self.pre.append(c); v = sum(self.ms for s, _ in self.hist if s)
            if v >= (self.BARGE_MS if self.agent_audible else 96) and sp:
                if self.agent_audible and not self.path and self._fit(np.concatenate(self.raws))[1] < 0.25: self.hist.clear(); return
                self.sure = False; self.talking = True; self.loud = [float(np.sqrt((x * x).mean())) for s, x in self.hist if s]; w = getattr(self, "warming", None); w and w.cancel(); self.utt = list(self.pre); self.pre.clear(); self.voiced, self.quiet = v, 0; self.last = now; self.idle = 0
                if self.agent_audible: self._interrupt(now, v)
                elif self.job and not self.job.done() and self.commit.is_set() and not self.said:  # caller goes on before we answered: hear it all as one turn
                    self._drop(); self.utt = self.prev + self.utt
            return
        self.utt.append(c)
        top = float(np.percentile(self.loud, 80)) if self.loud else 0.0
        if p > (self.QUIET if self.quiet < 64 else self.SPEECH) and rms > max(0.0015, 0.2 * top):
            self.loud.append(rms)
            if self.quiet >= self.PREPARE_MS and self.job and not self.commit.is_set(): self._drop()  # caller resumed: discard the prepared reply
            self.voiced += self.ms; self.quiet = 0; self.sure = False; return
        self.quiet += self.ms
        if self.quiet == self.ms: self.end_speech = now - self.ms / 1000
        if self.quiet >= self.PREPARE_MS and (self.job is None or self.job.done()): self._prepare()
        f = getattr(self.s, "form", None); long = f and f.get("asked") in ("name", "date", "phone", "customer_id") or f and self.voiced < 0
        if self.quiet >= (self.END_LONG_MS if long else self.END_SURE_MS if self.sure else self.END_MS) or len(self.utt) * self.ms > 25000:
            self.level = top if not self.level else 0.6 * self.level + 0.4 * top; self.talking = False; self.hist.clear(); self.prev = self.utt; self.utt = []; self.last = now
            if self.job is None: self._prepare()
            self.commit.set()

    def _interrupt(self, now, v):
        """Silence the agent now and remember only what the caller could have heard."""
        self.barge.append(round(v)); left = len(self.out); self.pause_reply = list(self.out); self.out.clear()
        if self.job and not self.job.done(): self.job.cancel()
        self.job = None; heard = " ".join(self.said[:-1]) if self.said else ""
        if self.s.log and self.s.log[-1]["role"] == "assistant": self.s.log[-1]["content"] += " (caller interrupted)"
        asyncio.ensure_future(self.t.clear()); asyncio.ensure_future(self.event("interrupted", heard=heard, frames_dropped=left))

    def _drop(self):
        if self.job and not self.job.done(): self.job.cancel()
        self.job = None

    # ---- thinking
    def _prepare(self):
        self.sure = False; self.commit = asyncio.Event(); self.job = asyncio.create_task(self._reply(np.concatenate(self.utt), self.commit, self.pause_reply)); self.said = []

    async def _reply(self, x, commit, cut):
        s = copy.deepcopy(self.s); end = self.end_speech; t0 = time.monotonic()
        try:
            v = self.voiced; h = await self.e.run(self.e.stt, resample(x, self.rate, 16000), s.lang if s.n else None, tuple(self.a.c["languages"]), self.a.expects(s)); t1 = time.monotonic()
            if not h.text.strip() or len(h.text.strip()) < 2:
                await commit.wait()
                if cut: self.out.extend(cut); self.pause_reply = None  # it was only noise: carry on where we stopped
                elif v > 180: await self._queue(self.a.ph("unclear", s.lang))
                return
            if cut and len(cut) > 25 and not s.pending and not s.form and LISTENING.fullmatch(norm(h.text)):  # "acha", "ji": the caller is following along, so go on
                await commit.wait(); self.out.extend(cut); self.pause_reply = None; await self.event("caller", text=h.text, lang=h.lang, note="listening, went on speaking"); return
            if s.form and h.lang != s.lang and (len(h.text.split()) < 5 or h.lang == "en" and len(re.findall(r"\b(the|is|are|i|my|we|our|want|need|for|to|and|please|can|would|in|of|a|it)\b", h.text.lower())) < 2): h.lang = s.lang  # "Pakistan", "mobile app": a short answer to our question, not a wish to change the language
            if cut and len(cut) > 25 and v < self.NOD_MS and not s.pending and not s.form and len(h.text.split()) <= 2 and not STOP.search(norm(h.text)):  # one short unclear word while we speak: a nod, not a question
                await commit.wait(); self.out.extend(cut); self.pause_reply = None; await self.event("caller", text=h.text, lang=h.lang, note="short word, went on speaking"); return
            if await self.e.run(self.a.instant, s, h.text, h.lang if h.lang in self.a.c["languages"] else s.lang) is not None: self.sure = True
            self.pause_reply = None; first = True; st = {"first": True}; fl = asyncio.create_task(self._fill(end, commit, h.lang if h.lang in self.FILL else s.lang, st))
            async for a in self.a.turn(s, h.text, h.lang, commit):
                if isinstance(a, Say):
                    w = await self.e.run(self.e.tts, a.text, a.lang)
                    if first: t2 = time.monotonic()
                    await commit.wait()
                    if first:
                        st["first"] = False; self.s = s; m = round((time.monotonic() - end) * 1000); self.metrics.append(m); first = False
                        await self.event("caller", text=h.text, lang=h.lang, confidence=round(h.conf, 2), stt_ms=round((t1 - t0) * 1000), prepare_ms=round((t2 - t0) * 1000), response_ms=m)
                    await self._queue(a, w)
                elif isinstance(a, Transfer): await self._drain(); self.outcome = "transferred: " + a.reason; await self.event("transfer", reason=a.reason); await self.t.transfer(self.a.c.get("transfer", {})); self.closed.set()
                else: await self._drain(); self.outcome = "completed"; await self.t.hangup(); self.closed.set()
            self.s = s; self.warming = asyncio.create_task(self._warm(s))
        except asyncio.CancelledError: raise
        except Exception:
            log.exception("reply failed"); await commit.wait(); await self._queue(self.a.ph("toolfail", s.lang)); await self._drain(); self.outcome = "transferred: error"; await self.t.transfer(self.a.c.get("transfer", {})); self.closed.set()

        finally:
            if "fl" in locals(): fl.cancel()

    async def _ready(self):
        """Load this company's instructions into our slot of the model while the greeting plays."""
        if self.slot < 0 or not self.a.llm or not getattr(self.a, "saved", ""): return  # a failed load would empty the slot
        try: t = time.monotonic(); ok = await self.a.llm.slot(self.slot, "restore", self.a.saved); log.info("instructions loaded %s %.0f ms", ok, (time.monotonic() - t) * 1000)
        except Exception: log.exception("could not load instructions")

    async def _warm(self, s):
        """Let the model read the finished exchange now, so the next reply only waits for the new words."""
        try: await self.a.llm.text(self.a.warmup(s), slot=s.slot, max_tokens=1)
        except Exception: log.debug("warmup skipped")

    # ---- speaking
    async def _fill(self, end, commit, lang, st):
        await commit.wait(); await asyncio.sleep(max(0, end + self.FILL_MS / 1000 - time.monotonic()))
        if not st["first"] or self.out or self.talking: return
        self.nfill = getattr(self, "nfill", -1) + 1; t = self.FILL[lang][self.nfill % 2]; t = male(t) if self.a.man and lang == "ur" else t; w = await self.e.run(self.e.tts, t, lang)
        if st["first"] and not self.talking: self._frames(w)

    def _frames(self, w, tail=6):
        n = self.rate // 50; y = resample(w, 16000, self.rate); y = np.concatenate([y, np.zeros((-len(y)) % n + n * tail, "f4")]); self.out.extend(y[i:i + n] for i in range(0, len(y), n))

    async def _queue(self, a, w=None):
        if w is None: w = await self.e.run(self.e.tts, a.text, a.lang)
        self.said.append(a.text); self._frames(w); await self.event("agent", text=a.text, lang=a.lang)

    async def _drain(self):
        while self.out and not self.closed.is_set(): await asyncio.sleep(0.02)
        await asyncio.sleep(0.15)

    async def _pace(self):
        nxt = time.monotonic(); z = np.zeros(self.rate // 50, "f4")
        try:
            while True:
                if self.out:
                    f = self.out.popleft(); self._play(f); self.last = time.monotonic(); await self.t.send(pcm16(f))
                    if self.rec: self.tape[1].append((time.monotonic() - self.t0, f))
                else: self._play(z)
                nxt += 0.02; d = nxt - time.monotonic()
                if d < -0.2: nxt = time.monotonic()
                await asyncio.sleep(max(0, d))
        except (ConnectionError, RuntimeError): self.outcome = "caller hung up"; self.closed.set()

    async def _idle(self):
        while True:
            await asyncio.sleep(0.5)
            if time.monotonic() - self.t0 > self.a.c.get("max_minutes", 20) * 60: self.outcome = "time limit"; await self._queue(self.a.ph("bye", self.s.lang)); await self._drain(); await self.t.hangup(); self.closed.set(); return
            if self.talking or self.out or (self.job and not self.job.done()) or time.monotonic() - self.last < self.IDLE_S: continue
            self.idle += 1; self.last = time.monotonic()
            if self.idle >= 3: await self._queue(self.a.ph("bye", self.s.lang)); await self._drain(); self.outcome = "no answer"; await self.t.hangup(); self.closed.set(); return
            await self._queue(self.a.ph("there", self.s.lang))

    def _save(self):
        n = int((time.monotonic() - self.t0) * self.rate) + self.rate; y = np.zeros((n, 2), "f4")
        for ch in (0, 1):
            pos = 0
            for t, x in self.tape[ch]:
                i = max(pos, int(t * self.rate) - len(x)); y[i:i + len(x), ch] = x[:max(0, n - i)]; pos = i + len(x)
        os.makedirs(self.rec, exist_ok=True)
        with wave.open(f"{self.rec}/{self.a.tenant}-{self.id}.wav", "wb") as w: w.setnchannels(2); w.setsampwidth(2); w.setframerate(self.rate); w.writeframes(pcm16(y.reshape(-1)))
