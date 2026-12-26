import asyncio


class Hub:
    def __init__(self):
        self.clients = set()
        self.lock = asyncio.Lock()

    async def emit(self, event, **payload):
        async with self.lock:

            async def send(ws):
                try:
                    await asyncio.wait_for(ws.send_json(dict(event=event, **payload)), 2)
                except Exception:
                    self.clients.discard(ws)

            await asyncio.gather(*(send(ws) for ws in list(self.clients)))
