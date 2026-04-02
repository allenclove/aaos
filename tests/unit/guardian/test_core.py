# tests/unit/guardian/test_core.py
import pytest
from aaos.guardian.core import Guardian


@pytest.fixture
def guardian():
    return Guardian()


def test_guardian_creation(guardian):
    assert guardian.is_running == False


@pytest.mark.asyncio
async def test_guardian_start_stop(guardian):
    await guardian.start()
    assert guardian.is_running
    await guardian.stop()
    assert not guardian.is_running


@pytest.mark.asyncio
async def test_guardian_get_status(guardian):
    status = await guardian.get_status()
    assert "running" in status
    assert "resource_status" in status