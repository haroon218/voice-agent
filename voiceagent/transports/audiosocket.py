"""Asterisk AudioSocket (TCP). Works on Asterisk 18 and later."""
import asyncio, struct, uuid, logging
log = logging.getLogger("audiosocket")


class Link:
    def __init__(self, r, w, control=None): self.r, self.w, self.c = r, w, control
    async def send(self, pcm): self.w.write(struct.pack(">BH", 0x10, len(pcm)) + pcm); await self.w.drain()
    async def clear(self): pass  # audio is sent in real time, so nothing is queued at Asterisk
    async def transfer(self, to):
        if self.c: await self.c.transfer(to)
        await self.hangup()
    async def hangup(self):
        try: self.w.write(b"\0\0\0"); await self.w.drain()
        except ConnectionError: pass


async def serve(app, host="0.0.0.0", port=9092):
    async def on(r, w):
        call = task = None
        try:
            while True:
                k, n = struct.unpack(">BH", await r.readexactly(3)); d = await r.readexactly(n)
                if k == 0x01:
                    id = str(uuid.UUID(bytes=d)); meta = await app.wait_meta(id)
                    call = app.make_call(Link(r, w, meta.get("control")), 8000, meta, id); task = asyncio.create_task(call.run())
                elif k == 0x10 and call and n and n % 2 == 0: call.feed(d)
                elif k in (0x00, 0xFF): break
        except (asyncio.IncompleteReadError, ConnectionError): pass
        except Exception: log.exception("audiosocket")
        finally:
            if call and not call.closed.is_set(): call.outcome = "caller hung up"; call.closed.set()
            if task: await asyncio.gather(task, return_exceptions=True)
            w.close()
    return await asyncio.start_server(on, host, port)
