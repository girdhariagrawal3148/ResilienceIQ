"""Read-only fanout for a session-owned collector. No credentials are persisted."""
import asyncio


class Feed:
    def __init__(self, config, target):
        self.config = config
        self.spec = target.model_dump(exclude={"authorization"})
        self.listeners = set()
        self.events = {}
        self.latest = None
        self.task = None
        self.failure = None

    def info(self):
        return dict(**self.spec, error=self.failure,
                    time=self.latest.get("time") if self.latest else None)

    async def publish(self, packet):
        if "error" in packet:
            self.failure = packet["error"]
        else:
            for event in packet.get("events", []):
                self.events[event["id"]] = event
            trimmed = len(self.events)>1000 or bool(self.latest and self.latest.get("trimmed"))
            if len(self.events)>1000:
                recent=sorted(self.events.values(),key=lambda e:e["time"],reverse=True)[:1000]
                self.events={e["id"]:e for e in recent}
            self.latest = dict(packet, trimmed=trimmed)
        for queue in self.listeners:
            if queue.full():
                while not queue.empty():
                    queue.get_nowait()
                if not self.failure:
                    queue.put_nowait(dict(self.latest, events=list(self.events.values()), trimmed=True))
                    continue
            queue.put_nowait(packet)

    async def follow(self, ws, check):
        queue=asyncio.Queue(maxsize=8)
        self.listeners.add(queue)
        try:
            if self.latest:
                check()
                await ws.send_json(dict(self.latest,events=list(self.events.values())))
            if self.failure:
                await ws.send_json({"error":self.failure})
                return
            while True:
                try:
                    packet=await asyncio.wait_for(queue.get(),5)
                except asyncio.TimeoutError:
                    check()
                    continue
                check()
                await ws.send_json(packet)
                if "error" in packet:
                    return
        finally:
            self.listeners.discard(queue)

    async def cancel(self):
        if self.task:
            self.task.cancel()
            await asyncio.gather(self.task,return_exceptions=True)
        await self.publish({"error":"Background collection stopped."})
        self.events.clear()
        self.latest=None
