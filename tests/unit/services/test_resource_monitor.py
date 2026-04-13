# tests/unit/services/test_resource_monitor.py
import pytest
from aaos.services.resource_monitor import ResourceMonitor


@pytest.fixture
def monitor():
    return ResourceMonitor()


def test_get_memory_info(monitor):
    info = monitor.get_memory_info()
    assert "percent" in info
    assert 0 <= info["percent"] <= 100


def test_get_disk_info(monitor):
    info = monitor.get_disk_info()
    assert "percent" in info
    assert 0 <= info["percent"] <= 100


def test_check_memory_threshold(monitor):
    is_warning = monitor.check_memory_threshold(99.0)
    assert is_warning == False


@pytest.mark.asyncio
async def test_monitor_start_stop(monitor):
    await monitor.start()
    assert monitor._running
    await monitor.stop()
    assert not monitor._running


@pytest.mark.asyncio
async def test_get_status(monitor):
    status = await monitor.get_status()
    assert "memory_percent" in status
    assert "disk_percent" in status
    assert "cpu_percent" in status
    assert "temperature" in status