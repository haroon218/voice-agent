"""Client for llama-server: streamed text and constrained output."""
import asyncio, json, os, time, logging, aiohttp
log = logging.getLogger("llm"); DEBUG = bool(os.environ.get("VOICE_DEBUG"))  # VOICE_DEBUG=1 logs each request to the model with its timing


class LLM:
    def __init__(self, url="http://127.0.0.1:8090"): self.url, self.s = url, None

    async def stream(self, messages, **k):
        for n in (0, 1):
            some = False
            try:
                async for d in self._stream(messages, **k): some = True; yield d
                return
            except (aiohttp.ServerDisconnectedError, aiohttp.ClientConnectorError) as e:  # the server dropped the request before answering: ask once more
                if some or n: raise
                log.warning("model server: %r, asking again", e); await asyncio.sleep(0.05)

    async def _stream(self, messages, slot=-1, grammar=None, max_tokens=90, temperature=0.0, wait=8):
        if self.s is None or self.s.closed: self.s = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=600), connector=aiohttp.TCPConnector(force_close=True))  # a kept connection may be closed by the server just when it is used
        body = dict(messages=messages, stream=True, max_tokens=max_tokens, temperature=temperature, id_slot=slot, cache_prompt=True, chat_template_kwargs={"enable_thinking": False})
        if grammar: body["grammar"] = grammar
        t0 = time.monotonic(); got = []
        if DEBUG: log.info("ask  slot %s: ...%s", slot, messages[-1]["content"][-90:].replace("\n", " / "))
        async with self.s.post(self.url + "/v1/chat/completions", json=body) as r:
            if r.status != 200: raise RuntimeError(f"language model error {r.status}: {(await r.text())[:200]}")
            while True:
                line = await asyncio.wait_for(r.content.readline(), wait)  # a stalled model becomes a transfer to a person, never endless silence
                if not line: break
                if line.startswith(b"data: {"):
                    c = json.loads(line[6:]).get("choices") or [{}]
                    d = c[0].get("delta", {}).get("content")
                    if d:
                        if DEBUG and not got: log.info("first word after %.0f ms", (time.monotonic() - t0) * 1000)
                        got.append(d); yield d
            if DEBUG: log.info("done after %.0f ms: %s", (time.monotonic() - t0) * 1000, "".join(got)[:90])

    async def text(self, messages, **k): return "".join([d async for d in self.stream(messages, **k)])

    async def slots(self):
        if self.s is None or self.s.closed: self.s = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=600), connector=aiohttp.TCPConnector(force_close=True))  # a kept connection may be closed by the server just when it is used
        async with self.s.get(f"{self.url}/props") as r: return (await r.json()).get("total_slots", 1)

    async def slot(self, id, action, name):
        """Save or restore a company's already-read instructions, so its first call is as fast as the rest."""
        if self.s is None or self.s.closed: self.s = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=600), connector=aiohttp.TCPConnector(force_close=True))  # a kept connection may be closed by the server just when it is used
        async with self.s.post(f"{self.url}/slots/{id}?action={action}", json={"filename": name}) as r: return r.status == 200

    async def close(self):
        if self.s: await self.s.close()
