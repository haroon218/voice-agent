"""Asterisk ARI: answers calls sent to Stasis(voiceagent), connects audio, transfers and hangs up.
media=audiosocket works on Asterisk 18+. media=websocket needs 20.16, 21.11, 22.6 or 23.0+."""
import re, asyncio, json, uuid, logging, aiohttp
log = logging.getLogger("ari")


class Control:
    def __init__(self, ari, chan): self.ari, self.chan, self.bridge, self.media, self.gone, self.key, self.joined = ari, chan, None, None, False, None, False
    async def transfer(self, to):
        self.gone = True
        if to: await self.ari.api("post", f"channels/{self.chan}/continue", context=to.get("context", "default"), extension=str(to.get("extension", "s")), priority=1)
        await self.clean()
    async def clean(self):
        for k, i in (("channels", self.media), ("bridges", self.bridge)):
            if i: await self.ari.api("delete", f"{k}/{i}", quiet=True)


class ARI:
    def __init__(self, app, url, user, password, audio_host="127.0.0.1:9092", name="voiceagent", media="audiosocket", ws_client=None):
        self.app, self.url, self.auth, self.host, self.name, self.media, self.wsc = app, url.rstrip("/"), aiohttp.BasicAuth(user, password), audio_host, name, media, ws_client; self.calls = {}

    async def api(self, method, path, quiet=False, **q):
        async with self.http.request(method, f"{self.url}/ari/{path}", params={k: str(v) for k, v in q.items()}, auth=self.auth) as r:
            t = await r.text()
            if r.status >= 400:
                if not quiet: log.error("ARI %s %s: %s %s", method, path, r.status, t[:200])
                return None
            return json.loads(t) if t else {}

    async def run(self):
        async with aiohttp.ClientSession() as self.http:
            while True:
                try:
                    async with self.http.ws_connect(f"{self.url.replace('http', 'ws', 1)}/ari/events", params={"app": self.name, "subscribeAll": "false"}, auth=self.auth, heartbeat=20) as ws:
                        log.info("connected to Asterisk"); await self.tidy()
                        async for m in ws:
                            if m.type == aiohttp.WSMsgType.TEXT: asyncio.create_task(self.on(json.loads(m.data)))
                except (aiohttp.ClientError, OSError) as e: log.warning("ARI connection: %s", e)
                await asyncio.sleep(2)

    async def tidy(self):
        """After a restart or lost connection: remove audio legs and bridges of calls we no longer handle (a dead audio leg uses a whole core)."""
        mine = {i for c in self.calls.values() for i in (c.chan, c.media, c.bridge, c.key)}
        for c in await self.api("get", "channels") or []:
            d = c.get("dialplan", {})
            if c["id"] in mine: continue
            if c["name"].startswith((f"AudioSocket/{self.host}", "WebSocket/")) and d.get("app_name") == "Stasis" and d.get("app_data", "").split(",")[0] == self.name: await self.api("delete", f"channels/{c['id']}", quiet=True)
            elif d.get("app_name") == "Stasis" and d.get("app_data", "").split(",")[0] == self.name: await self.api("post", f"channels/{c['id']}/continue", quiet=True)  # back to the dialplan, not silence
        for b in await self.api("get", "bridges") or []:
            if b["id"] not in mine and b.get("name", "").startswith(self.name + "-"): await self.api("delete", f"bridges/{b['id']}", quiet=True)

    async def check(self, id, ctl, meta):
        """If the audio never connected, send the caller to a person instead of leaving silence."""
        if id in self.calls and not ctl.joined and not ctl.gone: log.error("audio did not connect, transferring %s", id); await ctl.transfer(self.app.agent_for(meta).c.get("transfer"))

    async def on(self, e):
        try:
            c = e.get("channel", {}); id = c.get("id")
            if e["type"] == "StasisStart" and not c["name"].startswith(("AudioSocket/", "WebSocket/")):
                ctl = self.calls[id] = Control(self, id); key = str(uuid.uuid4())
                meta = {"caller": c["caller"]["number"] if re.fullmatch(r"\+?\d{3,}", c["caller"]["number"] or "") else "", "to": (e.get("args") or [None])[0] or c["dialplan"]["exten"], "control": ctl, "asterisk_channel": id}; self.app.put_meta(key, meta)
                await self.api("post", f"channels/{id}/answer"); b = await self.api("post", "bridges", type="mixing", name=f"{self.name}-{id}")
                if not b: return await ctl.transfer(self.app.agent_for(meta).c.get("transfer"))
                ctl.bridge = b["id"]
                if id not in self.calls: return await ctl.clean()  # the caller hung up while we were setting up
                q = dict(app=self.name, format="slin", channelId=key)
                if self.media == "websocket": q |= dict(external_host=self.wsc, transport="websocket", encapsulation="none", connection_type="client", format="slin", transport_data=f"v(id={key})")
                else: q |= dict(external_host=self.host, transport="tcp", encapsulation="audiosocket", data=key)
                x = await self.api("post", "channels/externalMedia", **q)
                if not x: return await ctl.transfer(self.app.agent_for(meta).c.get("transfer"))
                ctl.media = x["id"]
                if id not in self.calls: return await ctl.clean()
                await self.api("post", f"bridges/{ctl.bridge}/addChannel", channel=id)
                asyncio.get_running_loop().call_later(5, lambda: asyncio.ensure_future(self.check(id, ctl, meta)))
            elif e["type"] == "StasisStart":  # our audio leg is ready only now; joining it earlier fails on a busy machine
                for _ in range(100):  # the bridge may still be on its way
                    ctl = next((c for c in self.calls.values() if c.media == id or c.key == id), None)
                    if ctl and ctl.bridge: break
                    await asyncio.sleep(0.02)
                if ctl and ctl.bridge: ctl.joined = await self.api("post", f"bridges/{ctl.bridge}/addChannel", channel=id) is not None
            elif e["type"] in ("StasisEnd", "ChannelDestroyed") and id in self.calls:
                ctl = self.calls.pop(id)
                if not ctl.gone: await ctl.clean()
            elif e["type"] == "StasisEnd":  # our audio leg closed: the agent ended the call
                for k, ctl in list(self.calls.items()):
                    if ctl.media == id and not ctl.gone: ctl.gone = True; await self.api("delete", f"channels/{k}", quiet=True); await ctl.clean()
        except Exception: log.exception("ARI event")
