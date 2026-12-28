from __future__ import annotations

import asyncio
import json
import logging
from collections import defaultdict
from typing import Any, AsyncGenerator, Dict, List

from app.core.config import get_settings

logger = logging.getLogger(__name__)


class EventBroker:
    """Pub/sub broker using Redis when configured and reachable, else asyncio queues."""

    def __init__(self) -> None:
        self._local_subscribers: Dict[str, List[asyncio.Queue[str]]] = defaultdict(list)
        self._redis = None
        self._checked = False

    async def _get_redis(self):
        settings = get_settings()
        if not settings.REDIS_URL:
            return None
        if not self._checked:
            self._checked = True
            try:
                import redis.asyncio as aioredis

                client = aioredis.from_url(settings.REDIS_URL, decode_responses=True)
                await client.ping()
                self._redis = client
            except Exception as exc:
                logger.warning("Redis unavailable (%s); falling back to in-memory broker", exc)
                self._redis = None
        return self._redis

    async def publish(self, channel: str, payload: Dict[str, Any]) -> None:
        data = json.dumps(payload, default=str)
        r = await self._get_redis()
        if r is not None:
            try:
                await r.publish(channel, data)
            except Exception as exc:
                logger.warning("Redis publish failed (%s); delivering locally", exc)
        for q in list(self._local_subscribers.get(channel, [])):
            await q.put(data)

    async def subscribe(self, channel: str) -> AsyncGenerator[str, None]:
        r = await self._get_redis()
        if r is not None:
            pubsub = r.pubsub()
            await pubsub.subscribe(channel)
            try:
                async for message in pubsub.listen():
                    if message.get("type") == "message":
                        yield str(message["data"])
            finally:
                await pubsub.unsubscribe(channel)
                await pubsub.close()
            return

        queue: asyncio.Queue[str] = asyncio.Queue()
        self._local_subscribers[channel].append(queue)
        try:
            while True:
                msg = await queue.get()
                yield msg
        finally:
            if queue in self._local_subscribers[channel]:
                self._local_subscribers[channel].remove(queue)


event_broker = EventBroker()
