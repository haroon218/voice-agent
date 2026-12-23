"""Web interface with a running language model: company separation, the http tool, chat. python tests/test_api.py"""
import sys, os, asyncio, re
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, R)
from aiohttp import web, ClientSession, WSMsgType
from voiceagent.brain import Agent; from voiceagent.store import Store; from voiceagent.llm import LLM; from voiceagent.server import web_app, App
URL = "http://127.0.0.1:8181"; N = [0, 0]
def ok(name, v, info=""): N[0] += bool(v); N[1] += 1; print(("ok  " if v else "X   ") + name, "" if v else info)

class Fake:
    agent_for = App.agent_for
    def __init__(self):
        self.cfg = {"default_agent": "clinic", "api_keys": {"key-clinic": "city-clinic", "key-isp": "nayanet", "key-admin": "*"}}; self.store = Store(); self.llm = LLM(); self.live = {}; self.meta = {}
        self.agents = {i: Agent(f"{R}/config/agents/{i}.yaml", self.store, self.llm, root=R) for i in ("clinic", "isp")}
    def put_meta(self, k, m): self.meta[k] = m

async def main():
    app = Fake(); posts = []; mode = {"status": 200, "delay": 0}
    async def ticket(q): posts.append(await q.json()); await asyncio.sleep(mode["delay"]); return web.json_response({"ticket": "4417"}, status=mode["status"])
    t = web.Application(); t.router.add_post("/tickets", ticket); runs = []
    for a, p in ((web_app(app), 8181), (t, 8199)): r = web.AppRunner(a); await r.setup(); await web.TCPSite(r, "127.0.0.1", p).start(); runs.append(r)
    async with ClientSession() as h:
        async def go(method, path, key=None, body=None):
            async with h.request(method, URL + path, json=body, headers={"Authorization": f"Bearer {key}"} if key else {}) as r: return r.status, await r.json()
        async def say(sess, text, agent="isp", key="key-isp", caller="0300"): return (await go("POST", "/v1/chat", key, {"agent": agent, "session": sess, "text": text, "caller": caller}))[1]
        for a in app.agents.values(): await app.llm.text([{"role": "system", "content": a.system}, {"role": "user", "content": "["}], max_tokens=1, wait=180)
        ok("no key refused", (await go("GET", "/v1/calls"))[0] == 401); ok("wrong key refused", (await go("GET", "/v1/calls", "nope"))[0] == 401); ok("health open", (await go("GET", "/health"))[0] == 200)
        ok("other company's agent refused", (await go("POST", "/v1/chat", "key-isp", {"agent": "clinic", "session": "x", "text": "hi"}))[0] == 404)
        ok("other company's call registration refused", (await go("POST", "/v1/audiosocket", "key-isp", {"uuid": "u1", "agent": "clinic"}))[0] == 404 and not app.meta)
        ok("own call registration works", (await go("POST", "/v1/audiosocket", "key-isp", {"uuid": "u2", "agent": "isp", "caller": "0300"}))[0] == 200 and app.meta["u2"]["agent"] == "isp")
        r = await say("a", "میرا انٹرنیٹ بالکل بند ہے"); ok("asks customer number", "کسٹمر نمبر" in r["reply"], r)
        r = await say("a", "45821"); ok("repeats and asks before acting", "45821" in r["reply"].replace(" ", "") and not posts, r)
        r = await say("a", "جی ہاں"); ok("ticket created once with right details", len(posts) == 1 and str(posts[0].get("customer_id")) == "45821" and posts[0].get("problem") == "down", posts); ok("ticket number spoken", "4417" in re.sub(r"\D", "", r["reply"]), r)
        mode["status"] = 500; await say("b", "my wifi is very slow"); await say("b", "45821"); r = await say("b", "yes"); ok("failed system: never claims success", "registered" not in r["reply"] and r["reply"], r); print("     ", r)
        n = len(posts); await say("c", "my internet is dead"); await say("c", "45821"); r = await say("c", "no"); ok("a no means nothing is sent", len(posts) == n, r)
        for key, want in (("key-isp", {"nayanet"}), ("key-clinic", set()), ("key-admin", {"nayanet"})):
            _, c = await go("GET", "/v1/calls", key); ok(f"calls seen by {key}", {x["tenant"] for x in c} == want, c)
        i = c[0]["id"]; ok("transcript hidden from other company", (await go("GET", f"/v1/calls/{i}", "key-clinic"))[1] == [] and len((await go("GET", f"/v1/calls/{i}", "key-isp"))[1]) > 1)
    for r in runs: await r.cleanup()
    await app.llm.close(); print(f"API {N[0]}/{N[1]}"); sys.exit(N[0] != N[1])
asyncio.run(main())
