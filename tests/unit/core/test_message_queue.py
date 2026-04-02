# tests/unit/core/test_message_queue.py
import pytest
from aaos.core.message_queue import MessageQueue, MessageChannel
from aaos.core.message_types import TaskMessage, MessageType


@pytest.fixture
async def mq():
    queue = MessageQueue("redis://localhost:6379/15")
    try:
        await queue.connect()
        yield queue
    finally:
        await queue.disconnect()


@pytest.mark.asyncio
async def test_publish_and_consume(mq):
    message = TaskMessage(
        type=MessageType.EXECUTION_TASK,
        task_id="task_001",
        description="Test task",
    )

    await mq.publish(MessageChannel.EXECUTION_TASKS, message)

    received = await mq.consume_one(MessageChannel.EXECUTION_TASKS, timeout=5)
    assert received is not None
    assert received.task_id == "task_001"


@pytest.mark.asyncio
async def test_queue_length(mq):
    await mq.clear_channel(MessageChannel.EXECUTION_TASKS)

    message = TaskMessage(
        type=MessageType.EXECUTION_TASK,
        task_id="task_002",
        description="Test",
    )

    await mq.publish(MessageChannel.EXECUTION_TASKS, message)
    length = await mq.get_queue_length(MessageChannel.EXECUTION_TASKS)
    assert length == 1