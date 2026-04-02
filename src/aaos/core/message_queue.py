# src/aaos/core/message_queue.py
import json
from typing import Optional
from redis import asyncio as aioredis
import structlog

from .message_types import BaseMessage, MessageChannel
from aaos.config import get_settings


logger = structlog.get_logger()


class MessageQueue:
    """Redis消息队列，内存受限"""

    def __init__(self, redis_url: str = None):
        settings = get_settings()
        self.redis_url = redis_url or settings.redis_url
        self.redis: Optional[aioredis.Redis] = None
        self._sequence = 0

    async def connect(self) -> None:
        self.redis = await aioredis.from_url(self.redis_url)

        settings = get_settings()
        try:
            await self.redis.config_set("maxmemory", settings.redis_maxmemory)
            await self.redis.config_set("maxmemory-policy", "allkeys-lru")
        except Exception:
            logger.warning("redis_maxmemory_config_failed")

        logger.info("redis_connected", url=self.redis_url)

    async def disconnect(self) -> None:
        if self.redis:
            await self.redis.close()
            logger.info("redis_disconnected")

    async def publish(self, channel: MessageChannel, message: BaseMessage) -> None:
        self._sequence += 1
        message.sequence_id = self._sequence
        data = message.model_dump_json()
        await self.redis.lpush(channel.value, data)
        logger.debug("message_published", channel=channel.value, seq=self._sequence)

    async def consume_one(
        self,
        channel: MessageChannel,
        timeout: int = 5
    ) -> Optional[BaseMessage]:
        result = await self.redis.brpop(channel.value, timeout=timeout)
        if not result:
            return None

        _, data = result
        parsed = json.loads(data)
        return BaseMessage.model_validate(parsed)

    async def consume_non_blocking(
        self, channel: MessageChannel
    ) -> Optional[BaseMessage]:
        result = await self.redis.rpop(channel.value)
        if not result:
            return None

        parsed = json.loads(result)
        return BaseMessage.model_validate(parsed)

    async def get_queue_length(self, channel: MessageChannel) -> int:
        return await self.redis.llen(channel.value)

    async def clear_channel(self, channel: MessageChannel) -> None:
        await self.redis.delete(channel.value)