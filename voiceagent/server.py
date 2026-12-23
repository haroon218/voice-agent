"""Run everything: python -m voiceagent.server [config/server.yaml]"""
import asyncio, glob, json, logging, os, sys, yaml, hmac
from aiohttp import web, WSMsgType
from .audio import from_ulaw, ulaw, pcm16, from_pcm16
from .brain import Agent, male, Say, Transfer
from .call import Call, Engine
from .llm import LLM
from .store import Store
from .stt import STT
from .tts import TTS
from .transports import audiosocket, ari
log = logging.getLogger("server"); ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class App:
    def __init__(self, cfg):
        self.cfg = cfg; M = os.path.join(ROOT, "models"); self.store = Store(os.path.join(ROOT, cfg.get("database", "data/calls.db"))); self.meta, self.wait = {}, {}
        self.llm = LLM(cfg["llm"]["url"]); self.agents = {}; self.live = {}; self.engines = {}; self.stt = STT(M, **cfg.get("stt", {}))
        for f in sorted(glob.glob(os.path.join(ROOT, "config/agents/*.yaml"))):
            only = os.environ.get("VOICE_ONLY", "").split()  # start only these companies
            if only and os.path.basename(f)[:-5] not in only: continue
            a = Agent(f, self.store, self.llm, self.embed, ROOT); self.agents[a.id] = a
            k = (a.c["voices"]["ur"], a.c["voices"]["en"])
            if k not in self.engines: self.engines[k] = Engine(self.stt, TTS(M, *k, [os.path.join(ROOT, "config/lexicon.yaml")], keep=os.path.join(ROOT, "data/speech")))
            a.engine = self.engines[k]
        if not self.agents: raise SystemExit("No company found in config/agents" + (f" named {os.environ['VOICE_ONLY']}" if os.environ.get("VOICE_ONLY") else ""))
        s = next(iter(self.engines.values())).slots; s.extend(range(cfg["llm"].get("slots", 4)))
        for e in self.engines.values(): e.slots = s

    @property
    def embed(self):
        def run(texts):  # loaded only when a company has a large knowledge base
            if not hasattr(self, "_e"):
                from .kb import Embedder; self._e = Embedder(os.path.join(ROOT, "models/e5"))
            return self._e(texts)
        return run

    def warm(self):
        """Record every fixed sentence in advance, so it plays instantly."""
        n = 0
        for a in self.agents.values():
            for l in a.c["languages"]:
                t = [a.c["greeting"][l], *a.phrases(l), *(c[l] for c in a.cards if l in c), *(x["ask"][l] for q in a.tools.values() for x in q.get("slots", []))]
                from .call import Call as C_
                t += [x if not (a.man and l == "ur") else male(x) for x in C_.FILL[l]]
                for x in t: a.engine.tts.record(x, l); n += 1
        for a in self.agents.values(): a.kb.search("hello", 1)  # loads the search model, so the first caller does not wait for it
        import numpy as np; from .brain import Session
        for a in self.agents.values():  # the word lists load at the first question (several seconds): ask one now
            for l, q in (("ur", "آپ کا آفس کہاں ہے"), ("en", "where is your office")): a.instant(Session("warm"), q, l)
        for a in self.agents.values():  # first use of a recognizer is slow, so use both now
            for l in a.c["languages"]: self.stt(np.asarray(a.engine.tts(a.c["greeting"][l], l))[:48000], None, tuple(a.c["languages"]))
        log.info("%d sentences ready", n)

    def agent_for(self, m): return self.agents.get(m.get("agent")) or next((a for a in self.agents.values() if str(m.get("to")) in map(str, a.c.get("numbers", []))), None) or self.agents.get(self.cfg.get("default_agent")) or next(iter(self.agents.values()))
    def put_meta(self, k, m): self.meta[k] = m; self.wait.setdefault(k, asyncio.Event()).set()
    async def wait_meta(self, k):
        try: await asyncio.wait_for(self.wait.setdefault(k, asyncio.Event()).wait(), 1.0)
        except asyncio.TimeoutError: pass
        self.wait.pop(k, None); return self.meta.pop(k, {})

    def make_call(self, link, rate, meta, id, on_event=None):
        a = self.agent_for(meta); c = Call(a.engine, a, link, rate, meta.get("caller", ""), id, os.path.join(ROOT, "data/recordings") if self.cfg.get("record") else None, on_event or self.on_event)
        self.live[id] = c; return c
    async def on_event(self, e):
        log.info(json.dumps(e, ensure_ascii=False))
        if e["type"] == "end": self.live.pop(e["call"], None)


class WSLink:
    def __init__(self, ws, enc): self.ws, self.enc = ws, enc
    async def send(self, pcm): await self.ws.send_bytes(pcm if self.enc == "pcm16" else ulaw(from_pcm16(pcm)))
    async def clear(self): await self.ws.send_json({"type": "clear"})
    async def transfer(self, to): await self.ws.send_json({"type": "transfer", "to": to})
    async def hangup(self): await self.ws.send_json({"type": "hangup"})


def web_app(app):
    r = web.RouteTableDef(); keys = {str(os.path.expandvars(k)): t for k, t in (app.cfg.get("api_keys") or {}).items()}
    if any(not k or k.startswith("$") for k in keys): raise SystemExit("api_keys: an environment variable is not set, so its key would be guessable")
    @web.middleware
    async def auth(q, handler):
        q["tenant"] = None
        o = q.headers.get("Origin", "")
        if o and o.split("://")[-1] != q.host: return web.json_response({"error": "wrong origin"}, status=403)  # no other web page may use a visitor's server
        if q.path not in ("/", "/health") and keys:
            k = q.headers.get("Authorization", "").removeprefix("Bearer ") or q.query.get("key", ""); q["tenant"] = next((t for x, t in keys.items() if hmac.compare_digest(x.encode(), k.encode())), "")
            if not q["tenant"]: return web.json_response({"error": "invalid key"}, status=401)
        return await handler(q)
    def mine(q, a): return a and (q["tenant"] in (None, "*", a.tenant))
    @r.get("/health")
    async def health(q): return web.json_response({"ok": True, "live_calls": len(app.live), "agents": len(app.agents)})
    @r.get("/")  # a page to talk to the agents from the browser
    async def page(q): return web.FileResponse(os.path.join(os.path.dirname(__file__), "page.html"))
    @r.get("/v1/agents")
    async def agents(q): return web.json_response([{"id": a.id, "name": a.c["company"]["en"]} for a in app.agents.values() if mine(q, a)])
    @r.get("/v1/stream")
    async def stream(q):
        ws = web.WebSocketResponse(heartbeat=20); await ws.prepare(q); m = json.loads((await ws.receive()).data); a = app.agent_for(m)
        if not mine(q, a): await ws.close(); return ws
        enc, rate = m.get("encoding", "pcm16"), int(m.get("rate", 8000))
        if rate not in (8000, 16000) or enc not in ("pcm16", "ulaw"): await ws.send_json({"type": "error", "error": "rate must be 8000 or 16000; encoding pcm16 or ulaw"}); await ws.close(); return ws
        async def ev(e):
            await app.on_event(e)
            if not ws.closed: await ws.send_json(e)
        import uuid; call = app.make_call(WSLink(ws, enc), rate, {**m, "agent": a.id}, uuid.uuid4().hex, ev); t = asyncio.create_task(call.run())
        async def closer(): await call.closed.wait(); await asyncio.sleep(0.1); await ws.close()
        c = asyncio.create_task(closer())
        async for x in ws:
            if x.type == WSMsgType.BINARY: call.feed(x.data if enc == "pcm16" else pcm16(from_ulaw(x.data)))
        if not call.closed.is_set(): call.outcome = "caller hung up"; call.closed.set()
        await asyncio.gather(t, c, return_exceptions=True); return ws
    chats = {}
    @r.post("/v1/chat")
    async def chat(q):
        from .text import is_urdu; b = await q.json(); a = app.agent_for(b)
        if not mine(q, a): return web.json_response({"error": "unknown agent"}, status=404)
        k = (a.id, b["session"])
        if k not in chats:
            if len(chats) > 500: chats.pop(next(iter(chats)))
            chats[k], _ = a.start(f"chat-{a.id}-{b['session']}", b.get("caller", ""))
        out = [x async for x in a.turn(chats[k], b["text"], b.get("lang") or ("ur" if is_urdu(b["text"]) else "en"))]
        return web.json_response({"reply": " ".join(x.text for x in out if isinstance(x, Say)), "lang": chats[k].lang, "transfer": any(isinstance(x, Transfer) for x in out)})
    @r.get("/v1/calls")
    async def calls(q):
        t = q["tenant"]; return web.json_response(app.store.q("select * from calls where tenant=? or ? in ('*','') order by started desc limit 100", t or "", t or ""))
    @r.get("/v1/calls/{id}")
    async def one(q):
        t = q["tenant"] or ""; return web.json_response(app.store.q("select n,who,lang,text,at from turns where call=? and (tenant=? or ? in ('*','')) order by n", q.match_info["id"], t, t))
    @r.get("/v1/requests")  # inquiries taken by tools with backend {type: save}
    async def reqs(q): return web.json_response(app.store.requests(q["tenant"] or q.query.get("tenant", "")))
    @r.post("/v1/audiosocket")  # for plain dialplan use without ARI: register who is calling before AudioSocket() connects
    async def reg(q):
        b = await q.json(); a = app.agent_for(b)
        if not mine(q, a): return web.json_response({"error": "unknown agent"}, status=404)
        app.put_meta(b["uuid"], {k: b.get(k) for k in ("caller", "to")} | {"agent": a.id}); return web.json_response({"ok": True})
    w = web.Application(middlewares=[auth]); w.add_routes(r); return w


async def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s"); cfg = yaml.safe_load(open(sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "config/server.yaml")))
    os.makedirs(os.path.join(ROOT, "data"), exist_ok=True); app = App(cfg); await asyncio.to_thread(app.warm)
    big = next((a for a in app.agents.values() if len(a.kb.facts) > 60), None)
    if big: await big.pick("hello there you")  # its slot reads the short instructions now, not during the first call
    for i, a in enumerate(app.agents.values()):  # read every company's instructions once and keep them ready
        import hashlib; h = hashlib.sha1((a.system + app.cfg["llm"].get("model", "e4")).encode()).hexdigest()[:10]; a.saved = f"{a.id}-{h}.bin"
        if await app.llm.slot(0, "restore", a.saved): continue
        await app.llm.text([{"role": "system", "content": a.system}, {"role": "user", "content": "["}], slot=0, max_tokens=1, wait=900); await app.llm.slot(0, "save", a.saved)
    for e in app.engines.values(): e.loaded = {}
    run = web.AppRunner(web_app(app)); await run.setup(); await web.TCPSite(run, os.environ.get("VOICE_HOST") or cfg.get("host", "127.0.0.1"), cfg.get("port", 8080)).start()
    a = cfg.get("audiosocket", {}); await audiosocket.serve(app, a.get("host", "127.0.0.1"), a.get("port", 9092))
    if cfg.get("ari"): asyncio.create_task(ari.ARI(app, **{k: os.path.expandvars(v) if isinstance(v, str) else v for k, v in cfg["ari"].items()}).run())
    log.info("READY"); await asyncio.Event().wait()

if __name__ == "__main__": asyncio.run(main())
