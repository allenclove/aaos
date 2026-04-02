# AAOS Implementation Plan (树莓派优化版)

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Build an Autonomous AI Operations System optimized for Raspberry Pi, where AI acts as the "engine" handling software development, deployment, and operations autonomously, while humans provide directional guidance as the "steering wheel."

**Architecture:** Layered system with AI Decision Brain → Triangle Verification (3 fixed agents: Builder/Auditor/Judge) → Execution Engine → Guardian Process. SQLite for lightweight storage, Redis with memory limits for message queue. Built-in resource-aware self-healing for memory/SD card/temperature protection.

**Tech Stack (树莓派优化):** 
- Backend: Python 3.11+ with FastAPI
- AI: Claude API (claude-sonnet-4-6 for main work)
- Database: SQLite with WAL mode (~10MB, no separate process)
- Message Queue: Redis with 128MB memory limit
- Monitoring: Built-in lightweight monitoring (no Prometheus)
- Deployment: Direct install on Raspberry Pi, SSH (paramiko) for local operations
- Reverse Proxy: Nginx + frp for external access

**Target Hardware:**
- Raspberry Pi 4 (4GB/8GB RAM)
- Target memory usage: 200-300MB (steady state)
- SD card protection: reduced writes, log buffering

---

## Phase 1: Core Framework (树莓派优化)

### Task 1.1: Project Structure and Dependencies

**Files:**
- Create: `pyproject.toml`
- Create: `src/aaos/__init__.py`
- Create: `src/aaos/config.py`
- Create: `src/aaos/main.py`

**Step 1: Create project structure**

```bash
mkdir -p src/aaos/{core,agents,models,services,utils,guardian}
mkdir -p tests/{unit,integration}
mkdir -p config
mkdir -p data/{db,logs,cache}
```

**Step 2: Create pyproject.toml (轻量级依赖)**

```toml
[project]
name = "aaos"
version = "0.1.0"
description = "Autonomous AI Operations System (Raspberry Pi Optimized)"
requires-python = ">=3.11"
dependencies = [
    "fastapi>=0.109.0",
    "uvicorn>=0.27.0",
    "pydantic>=2.5.0",
    "pydantic-settings>=2.1.0",
    "aiosqlite>=0.19.0",        # SQLite async
    "redis>=5.0.0",
    "anthropic>=0.18.0",
    "paramiko>=3.4.0",
    "psutil>=5.9.0",            # System monitoring
    "structlog>=24.1.0",
]

[project.optional-dependencies]
dev = [
    "pytest>=8.0.0",
    "pytest-asyncio>=0.23.0",
    "pytest-cov>=4.1.0",
    "httpx>=0.26.0",
    "ruff>=0.2.0",
    "mypy>=1.8.0",
]

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[tool.ruff]
line-length = 100
select = ["E", "F", "I", "N", "W", "UP"]

[tool.pytest.ini_options]
asyncio_mode = "auto"
testpaths = ["tests"]
```

**Step 3: Create config.py (树莓派资源限制)**

```python
# src/aaos/config.py
from pydantic_settings import BaseSettings
from functools import lru_cache
from typing import Literal


class Settings(BaseSettings):
    # SQLite (轻量级)
    database_path: str = "data/db/aaos.db"
    
    # Redis (内存限制)
    redis_url: str = "redis://localhost:6379/0"
    redis_maxmemory: str = "128mb"
    
    # Claude API
    anthropic_api_key: str = ""
    claude_model_main: str = "claude-sonnet-4-6-20250514"
    
    # Agent settings (固定池模式)
    agent_pool_size: int = 1  # 每种Agent 1个
    agent_timeout_quick: int = 300
    agent_timeout_normal: int = 1800
    agent_timeout_complex: int = 7200
    
    # 资源保护阈值
    memory_warning_percent: float = 70.0
    memory_critical_percent: float = 85.0
    memory_emergency_percent: float = 95.0
    
    disk_warning_percent: float = 80.0
    disk_critical_percent: float = 90.0
    
    temp_warning: float = 70.0  # 摄氏度
    temp_critical: float = 80.0
    
    # Guardian
    guardian_enabled: bool = True
    guardian_check_interval: int = 60
    
    # 日志 (减少SD卡写入)
    log_buffer_size: int = 100
    log_flush_interval: int = 60  # 秒
    
    # 部署模式
    deployment_mode: Literal["raspberry_pi", "standard"] = "raspberry_pi"

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


@lru_cache
def get_settings() -> Settings:
    return Settings()
```

**Step 4: Create main.py**

```python
# src/aaos/main.py
from fastapi import FastAPI
from contextlib import asynccontextmanager
import structlog

from aaos.config import get_settings
from aaos.services.resource_monitor import ResourceMonitor


logger = structlog.get_logger()


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    
    # Startup
    logger.info("aaos_starting", mode=settings.deployment_mode)
    
    # 初始化资源监控
    app.state.resource_monitor = ResourceMonitor()
    await app.state.resource_monitor.start()
    
    # TODO: 初始化数据库
    # TODO: 初始化Redis
    # TODO: 初始化Agent池
    
    yield
    
    # Shutdown
    logger.info("aaos_stopping")
    await app.state.resource_monitor.stop()


app = FastAPI(
    title="AAOS",
    description="Autonomous AI Operations System (Raspberry Pi Optimized)",
    version="0.1.0",
    lifespan=lifespan,
)


@app.get("/health")
async def health_check():
    return {"status": "healthy"}


@app.get("/health/resources")
async def resource_status():
    """获取资源状态"""
    monitor = app.state.resource_monitor
    return await monitor.get_status()
```

**Step 5: Run tests to verify structure**

```bash
python -c "from aaos.config import get_settings; s=get_settings(); print(f'Mode: {s.deployment_mode}, DB: {s.database_path}')"
```

Expected: `Mode: raspberry_pi, DB: data/db/aaos.db`

**Step 6: Commit**

```bash
git add pyproject.toml src/aaos/
git commit -m "feat: initialize AAOS project (Raspberry Pi optimized)"
```

---

### Task 1.2: SQLite Database with WAL Mode

**Files:**
- Create: `src/aaos/services/database.py`
- Create: `src/aaos/models/base.py`
- Create: `src/aaos/models/suggestion.py`
- Create: `tests/unit/services/test_database.py`

**Step 1: Write failing test**

```python
# tests/unit/services/test_database.py
import pytest
import asyncio
from aaos.services.database import Database


@pytest.fixture
async def db():
    database = Database(":memory:")
    await database.connect()
    yield database
    await database.disconnect()


@pytest.mark.asyncio
async def test_database_connect(db):
    assert db.is_connected


@pytest.mark.asyncio
async def test_create_table(db):
    await db.execute("""
        CREATE TABLE test (
            id TEXT PRIMARY KEY,
            name TEXT
        )
    """)
    result = await db.fetch_one("SELECT name FROM sqlite_master WHERE type='table' AND name='test'")
    assert result is not None


@pytest.mark.asyncio
async def test_insert_and_query(db):
    await db.execute("CREATE TABLE test (id TEXT, name TEXT)")
    await db.execute("INSERT INTO test VALUES (?, ?)", ["1", "hello"])
    result = await db.fetch_one("SELECT name FROM test WHERE id = ?", ["1"])
    assert result["name"] == "hello"
```

**Step 2: Run test to verify it fails**

```bash
pytest tests/unit/services/test_database.py -v
```

Expected: FAIL

**Step 3: Create database service**

```python
# src/aaos/services/database.py
import aiosqlite
from typing import Optional, List, Any, Dict
from pathlib import Path
import structlog

from aaos.config import get_settings


logger = structlog.get_logger()


class Database:
    """轻量级SQLite数据库服务，WAL模式减少写入"""
    
    def __init__(self, path: Optional[str] = None):
        settings = get_settings()
        self.path = path or settings.database_path
        self._connection: Optional[aiosqlite.Connection] = None
    
    @property
    def is_connected(self) -> bool:
        return self._connection is not None
    
    async def connect(self) -> None:
        """连接数据库并配置WAL模式"""
        # 确保目录存在
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        
        self._connection = await aiosqlite.connect(self.path)
        
        # 启用WAL模式（减少写入，提高并发）
        await self._connection.execute("PRAGMA journal_mode=WAL")
        
        # 减少fsync频率（SD卡保护）
        await self._connection.execute("PRAGMA synchronous=NORMAL")
        
        # 设置缓存大小（内存优化）
        await self._connection.execute("PRAGMA cache_size=-32000")  # 32MB
        
        logger.info("database_connected", path=self.path)
    
    async def disconnect(self) -> None:
        if self._connection:
            await self._connection.close()
            self._connection = None
            logger.info("database_disconnected")
    
    async def execute(self, query: str, params: List[Any] = None) -> None:
        """执行SQL语句"""
        if not self._connection:
            raise RuntimeError("Database not connected")
        await self._connection.execute(query, params or [])
        await self._connection.commit()
    
    async def fetch_one(self, query: str, params: List[Any] = None) -> Optional[Dict]:
        """查询单条记录"""
        if not self._connection:
            raise RuntimeError("Database not connected")
        cursor = await self._connection.execute(query, params or [])
        row = await cursor.fetchone()
        if row:
            columns = [desc[0] for desc in cursor.description]
            return dict(zip(columns, row))
        return None
    
    async def fetch_all(self, query: str, params: List[Any] = None) -> List[Dict]:
        """查询多条记录"""
        if not self._connection:
            raise RuntimeError("Database not connected")
        cursor = await self._connection.execute(query, params or [])
        rows = await cursor.fetchall()
        if rows:
            columns = [desc[0] for desc in cursor.description]
            return [dict(zip(columns, row)) for row in rows]
        return []
    
    async def execute_many(self, query: str, params_list: List[List[Any]]) -> None:
        """批量执行"""
        if not self._connection:
            raise RuntimeError("Database not connected")
        await self._connection.executemany(query, params_list)
        await self._connection.commit()
    
    async def create_tables(self) -> None:
        """创建核心表"""
        await self.execute("""
            CREATE TABLE IF NOT EXISTS suggestions (
                id TEXT PRIMARY KEY,
                source TEXT NOT NULL,
                type TEXT NOT NULL,
                content TEXT NOT NULL,
                priority TEXT DEFAULT 'normal',
                status TEXT DEFAULT 'pending',
                priority_score REAL,
                context TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP
            )
        """)
        
        await self.execute("""
            CREATE TABLE IF NOT EXISTS tasks (
                id TEXT PRIMARY KEY,
                description TEXT NOT NULL,
                type TEXT NOT NULL,
                status TEXT DEFAULT 'pending',
                complexity TEXT,
                suggestion_id TEXT,
                dependencies TEXT,
                assigned_agent TEXT,
                started_at TIMESTAMP,
                completed_at TIMESTAMP,
                result TEXT,
                error TEXT,
                timeout_count INTEGER DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        await self.execute("""
            CREATE TABLE IF NOT EXISTS cases (
                id TEXT PRIMARY KEY,
                error_type TEXT NOT NULL,
                severity TEXT NOT NULL,
                status TEXT DEFAULT 'active',
                description TEXT NOT NULL,
                root_cause TEXT,
                solution TEXT,
                keywords TEXT,
                is_merged INTEGER DEFAULT 0,
                merged_from TEXT,
                related_rules TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        await self.execute("""
            CREATE TABLE IF NOT EXISTS rules (
                id TEXT PRIMARY KEY,
                type TEXT NOT NULL,
                trigger_condition TEXT,
                check_logic TEXT,
                action TEXT,
                priority INTEGER DEFAULT 50,
                status TEXT DEFAULT 'pending',
                trigger_count INTEGER DEFAULT 0,
                intercept_count INTEGER DEFAULT 0,
                false_positive_count INTEGER DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        await self.execute("""
            CREATE TABLE IF NOT EXISTS verification_records (
                id TEXT PRIMARY KEY,
                task_id TEXT NOT NULL,
                builder_id TEXT,
                auditor_id TEXT,
                judge_id TEXT,
                verification_issues TEXT,
                verification_score INTEGER,
                arbitration_decision TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # 创建索引
        await self.execute("CREATE INDEX IF NOT EXISTS idx_suggestions_status ON suggestions(status)")
        await self.execute("CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks(status)")
        await self.execute("CREATE INDEX IF NOT EXISTS idx_cases_keywords ON cases(keywords)")
        
        logger.info("database_tables_created")
```

**Step 4: Run tests to verify they pass**

```bash
pytest tests/unit/services/test_database.py -v
```

Expected: PASS

**Step 5: Commit**

```bash
git add src/aaos/services/database.py tests/unit/services/
git commit -m "feat: add SQLite database service with WAL mode"
```

---

### Task 1.3: Resource Monitor (树莓派资源监控)

**Files:**
- Create: `src/aaos/services/resource_monitor.py`
- Create: `src/aaos/utils/system_info.py`
- Create: `tests/unit/services/test_resource_monitor.py`

**Step 1: Write failing test**

```python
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
    # 设置一个较低的阈值测试
    is_warning = monitor.check_memory_threshold(99.0)  # 99%阈值，当前应该低于此
    assert is_warning == False


@pytest.mark.asyncio
async def test_monitor_start_stop(monitor):
    await monitor.start()
    assert monitor._running
    await monitor.stop()
    assert not monitor._running
```

**Step 2: Run test to verify it fails**

```bash
pytest tests/unit/services/test_resource_monitor.py -v
```

Expected: FAIL

**Step 3: Create system info utilities**

```python
# src/aaos/utils/system_info.py
import psutil
import platform
from typing import Dict, Optional
import subprocess


def get_system_info() -> Dict:
    """获取系统基本信息"""
    return {
        "platform": platform.system(),
        "platform_release": platform.release(),
        "architecture": platform.machine(),
        "hostname": platform.node(),
        "is_raspberry_pi": _is_raspberry_pi(),
    }


def _is_raspberry_pi() -> bool:
    """检测是否为树莓派"""
    try:
        with open("/proc/device-tree/model", "r") as f:
            return "Raspberry Pi" in f.read()
    except:
        return False


def get_memory_info() -> Dict:
    """获取内存信息"""
    mem = psutil.virtual_memory()
    return {
        "total_gb": round(mem.total / (1024**3), 2),
        "available_gb": round(mem.available / (1024**3), 2),
        "used_gb": round(mem.used / (1024**3), 2),
        "percent": mem.percent,
    }


def get_disk_info(path: str = "/") -> Dict:
    """获取磁盘信息"""
    disk = psutil.disk_usage(path)
    return {
        "total_gb": round(disk.total / (1024**3), 2),
        "used_gb": round(disk.used / (1024**3), 2),
        "free_gb": round(disk.free / (1024**3), 2),
        "percent": disk.percent,
    }


def get_cpu_info() -> Dict:
    """获取CPU信息"""
    return {
        "count": psutil.cpu_count(),
        "percent": psutil.cpu_percent(interval=1),
        "load_avg": list(psutil.getloadavg()) if hasattr(psutil, "getloadavg") else None,
    }


def get_temperature() -> Optional[float]:
    """获取CPU温度（树莓派）"""
    try:
        # 树莓派温度读取
        result = subprocess.run(
            ["vcgencmd", "measure_temp"],
            capture_output=True,
            text=True
        )
        # 输出格式: temp=42.8'C
        temp_str = result.stdout.strip()
        if temp_str.startswith("temp="):
            return float(temp_str[5:-2])
    except:
        pass
    
    # 通用方法尝试
    try:
        with open("/sys/class/thermal/thermal_zone0/temp", "r") as f:
            return int(f.read()) / 1000.0
    except:
        pass
    
    return None


def get_process_memory() -> int:
    """获取当前进程内存使用（字节）"""
    return psutil.Process().memory_info().rss
```

**Step 4: Create resource monitor**

```python
# src/aaos/services/resource_monitor.py
import asyncio
from typing import Dict, Optional
import structlog
from datetime import datetime

from aaos.config import get_settings
from aaos.utils.system_info import (
    get_memory_info,
    get_disk_info,
    get_cpu_info,
    get_temperature,
    get_process_memory,
)


logger = structlog.get_logger()


class ResourceStatus:
    NORMAL = "normal"
    WARNING = "warning"
    CRITICAL = "critical"
    EMERGENCY = "emergency"


class ResourceMonitor:
    """资源监控器，支持树莓派特有的温度和SD卡监控"""
    
    def __init__(self):
        self.settings = get_settings()
        self._running = False
        self._task: Optional[asyncio.Task] = None
        self._status = ResourceStatus.NORMAL
        self._last_check: Optional[datetime] = None
        
    async def start(self) -> None:
        """启动监控"""
        self._running = True
        self._task = asyncio.create_task(self._monitor_loop())
        logger.info("resource_monitor_started")
    
    async def stop(self) -> None:
        """停止监控"""
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        logger.info("resource_monitor_stopped")
    
    async def _monitor_loop(self) -> None:
        """监控循环"""
        while self._running:
            try:
                await self._check_resources()
                await asyncio.sleep(self.settings.guardian_check_interval)
            except Exception as e:
                logger.error("monitor_error", error=str(e))
                await asyncio.sleep(10)
    
    async def _check_resources(self) -> None:
        """检查所有资源"""
        self._last_check = datetime.utcnow()
        
        # 检查内存
        mem_info = self.get_memory_info()
        if mem_info["percent"] >= self.settings.memory_emergency_percent:
            self._status = ResourceStatus.EMERGENCY
            await self._handle_emergency("memory", mem_info)
        elif mem_info["percent"] >= self.settings.memory_critical_percent:
            self._status = ResourceStatus.CRITICAL
            await self._handle_critical("memory", mem_info)
        elif mem_info["percent"] >= self.settings.memory_warning_percent:
            self._status = ResourceStatus.WARNING
            await self._handle_warning("memory", mem_info)
        
        # 检查磁盘
        disk_info = self.get_disk_info()
        if disk_info["percent"] >= self.settings.disk_critical_percent:
            await self._handle_critical("disk", disk_info)
        elif disk_info["percent"] >= self.settings.disk_warning_percent:
            await self._handle_warning("disk", disk_info)
        
        # 检查温度（树莓派）
        temp = get_temperature()
        if temp and temp >= self.settings.temp_critical:
            await self._handle_critical("temperature", {"temp": temp})
        elif temp and temp >= self.settings.temp_warning:
            await self._handle_warning("temperature", {"temp": temp})
    
    async def _handle_warning(self, resource: str, info: Dict) -> None:
        """处理警告级别"""
        logger.warning("resource_warning", resource=resource, info=info)
        # 触发清理动作
        if resource == "memory":
            await self._cleanup_memory()
        elif resource == "disk":
            await self._cleanup_disk()
    
    async def _handle_critical(self, resource: str, info: Dict) -> None:
        """处理严重级别"""
        logger.error("resource_critical", resource=resource, info=info)
        # 通知守护者
        # TODO: 发送消息给守护者
    
    async def _handle_emergency(self, resource: str, info: Dict) -> None:
        """处理紧急级别"""
        logger.critical("resource_emergency", resource=resource, info=info)
        # 暂停非关键任务
        # TODO: 暂停任务队列
    
    async def _cleanup_memory(self) -> None:
        """清理内存"""
        logger.info("cleanup_memory_started")
        # 清理Python缓存
        import gc
        gc.collect()
        # TODO: 清理Redis缓存
        # TODO: 压缩SQLite
    
    async def _cleanup_disk(self) -> None:
        """清理磁盘"""
        logger.info("cleanup_disk_started")
        # TODO: 清理旧日志
        # TODO: 归档旧案例
    
    def get_memory_info(self) -> Dict:
        return get_memory_info()
    
    def get_disk_info(self, path: str = "/") -> Dict:
        return get_disk_info(path)
    
    def get_cpu_info(self) -> Dict:
        return get_cpu_info()
    
    def get_temperature(self) -> Optional[float]:
        return get_temperature()
    
    def get_process_memory(self) -> int:
        return get_process_memory()
    
    def check_memory_threshold(self, threshold: float) -> bool:
        """检查内存是否超过阈值"""
        return self.get_memory_info()["percent"] >= threshold
    
    async def get_status(self) -> Dict:
        """获取完整状态"""
        return {
            "status": self._status,
            "last_check": self._last_check.isoformat() if self._last_check else None,
            "memory": self.get_memory_info(),
            "disk": self.get_disk_info(),
            "cpu": self.get_cpu_info(),
            "temperature": self.get_temperature(),
            "process_memory_mb": round(self.get_process_memory() / (1024**2), 2),
        }
```

**Step 5: Create services __init__.py**

```python
# src/aaos/services/__init__.py
from .database import Database
from .resource_monitor import ResourceMonitor

__all__ = ["Database", "ResourceMonitor"]
```

**Step 6: Run tests**

```bash
pytest tests/unit/services/test_resource_monitor.py -v
```

Expected: PASS

**Step 7: Commit**

```bash
git add src/aaos/services/ src/aaos/utils/ tests/unit/services/
git commit -m "feat: add resource monitor for Raspberry Pi (memory/disk/temperature)"
```

---

### Task 1.4: Message Queue (内存限制)

**Files:**
- Create: `src/aaos/core/message_queue.py`
- Create: `src/aaos/core/message_types.py`
- Create: `tests/unit/core/test_message_queue.py`

**Step 1: Write failing test**

```python
# tests/unit/core/test_message_queue.py
import pytest
from aaos.core.message_queue import MessageQueue, MessageChannel
from aaos.core.message_types import TaskMessage, MessageType


@pytest.fixture
async def mq():
    queue = MessageQueue("redis://localhost:6379/15")  # 使用测试DB
    await queue.connect()
    yield queue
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
```

**Step 2: Run test to verify it fails**

```bash
pytest tests/unit/core/test_message_queue.py -v
```

Expected: FAIL

**Step 3: Create message types**

```python
# src/aaos/core/message_types.py
from enum import Enum
from typing import Optional, List
from datetime import datetime
from pydantic import BaseModel, Field


class MessageType(str, Enum):
    EXECUTION_TASK = "execution_task"
    EXECUTION_RESULT = "execution_result"
    VERIFICATION_TASK = "verification_task"
    VERIFICATION_REPORT = "verification_report"
    ARBITRATION_TASK = "arbitration_task"
    ARBITRATION_REPORT = "arbitration_report"
    HEARTBEAT = "heartbeat"
    HELP_SIGNAL = "help_signal"
    INTERVENTION_COMMAND = "intervention_command"


class MessageChannel(str, Enum):
    EXECUTION_TASKS = "aaos:execution"
    VERIFICATION_TASKS = "aaos:verification"
    ARBITRATION_TASKS = "aaos:arbitration"
    HEARTBEAT = "aaos:heartbeat"
    GUARDIAN = "aaos:guardian"


class BaseMessage(BaseModel):
    type: MessageType
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    sequence_id: Optional[int] = None


class TaskMessage(BaseMessage):
    type: MessageType = MessageType.EXECUTION_TASK
    task_id: str
    description: str
    deliverables: Optional[List[str]] = None
    execution_log: Optional[dict] = None  # 仅仲裁者可见


class VerificationMessage(BaseMessage):
    type: MessageType = MessageType.VERIFICATION_REPORT
    task_id: str
    verifier_id: str
    issues: List[dict] = Field(default_factory=list)
    verdict: str
    confidence: int


class ArbitrationMessage(BaseMessage):
    type: MessageType = MessageType.ARBITRATION_REPORT
    task_id: str
    arbitrator_id: str
    validation_score: int
    decision: str
    reasoning: str


class HeartbeatMessage(BaseMessage):
    type: MessageType = MessageType.HEARTBEAT
    system_status: dict
    agents: List[dict]
    resource_status: dict


class HelpSignalMessage(BaseMessage):
    type: MessageType = MessageType.HELP_SIGNAL
    priority: str
    issue_type: str
    description: str
    attempts: List[dict] = Field(default_factory=list)
```

**Step 4: Create message queue (简化版)**

```python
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
        
        # 设置内存限制
        settings = get_settings()
        try:
            await self.redis.config_set("maxmemory", settings.redis_maxmemory)
            await self.redis.config_set("maxmemory-policy", "allkeys-lru")
        except:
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
    
    async def consume_non_blocking(self, channel: MessageChannel) -> Optional[BaseMessage]:
        result = await self.redis.rpop(channel.value)
        if not result:
            return None
        
        parsed = json.loads(result)
        return BaseMessage.model_validate(parsed)
    
    async def get_queue_length(self, channel: MessageChannel) -> int:
        return await self.redis.llen(channel.value)
    
    async def clear_channel(self, channel: MessageChannel) -> None:
        await self.redis.delete(channel.value)
```

**Step 5: Create core __init__.py**

```python
# src/aaos/core/__init__.py
from .message_queue import MessageQueue, MessageChannel
from .message_types import (
    MessageType,
    BaseMessage,
    TaskMessage,
    VerificationMessage,
    ArbitrationMessage,
    HeartbeatMessage,
    HelpSignalMessage,
)

__all__ = [
    "MessageQueue",
    "MessageChannel",
    "MessageType",
    "BaseMessage",
    "TaskMessage",
    "VerificationMessage",
    "ArbitrationMessage",
    "HeartbeatMessage",
    "HelpSignalMessage",
]
```

**Step 6: Run tests**

```bash
# 需要Redis运行
docker run -d -p 6379:6379 redis:alpine

pytest tests/unit/core/test_message_queue.py -v
```

Expected: PASS

**Step 7: Commit**

```bash
git add src/aaos/core/ tests/unit/core/
git commit -m "feat: add Redis message queue with memory limit"
```

---

### Task 1.5: Agent Base and Fixed Pool

**Files:**
- Create: `src/aaos/agents/base.py`
- Create: `src/aaos/agents/prompts.py`
- Create: `src/aaos/services/agent_pool.py`
- Create: `tests/unit/agents/test_base.py`

**Step 1: Write failing test**

```python
# tests/unit/agents/test_base.py
import pytest
from aaos.agents.base import Agent, AgentRole, AgentState


def test_agent_creation():
    agent = Agent(id="builder_001", role=AgentRole.BUILDER)
    assert agent.state == AgentState.IDLE
    assert agent.current_task is None


def test_agent_assign_task():
    agent = Agent(id="builder_001", role=AgentRole.BUILDER)
    agent.assign_task("task_001")
    assert agent.state == AgentState.BUSY


def test_agent_complete_task():
    agent = Agent(id="builder_001", role=AgentRole.BUILDER)
    agent.assign_task("task_001")
    agent.complete_task()
    assert agent.state == AgentState.IDLE
    assert agent.tasks_completed == 1
```

**Step 2: Run test to verify it fails**

```bash
pytest tests/unit/agents/test_base.py -v
```

Expected: FAIL

**Step 3: Create agent base**

```python
# src/aaos/agents/base.py
from abc import ABC, abstractmethod
from enum import Enum
from typing import Optional, Any
from datetime import datetime
from pydantic import BaseModel
import asyncio
import structlog


logger = structlog.get_logger()


class AgentRole(str, Enum):
    BUILDER = "builder"
    AUDITOR = "auditor"
    JUDGE = "judge"


class AgentState(str, Enum):
    IDLE = "idle"
    BUSY = "busy"
    ERROR = "error"


class AgentConfig(BaseModel):
    role: AgentRole
    timeout_seconds: int = 1800


class Agent(ABC):
    """Agent基类，支持固定池模式"""
    
    def __init__(self, id: str, role: AgentRole, config: Optional[AgentConfig] = None):
        self.id = id
        self.role = role
        self.config = config or AgentConfig(role=role)
        self.state = AgentState.IDLE
        self.current_task: Optional[str] = None
        self.task_started_at: Optional[datetime] = None
        
        # 统计
        self.tasks_completed = 0
        self.tasks_failed = 0
    
    def assign_task(self, task_id: str) -> None:
        if self.state != AgentState.IDLE:
            raise RuntimeError(f"Agent {self.id} is not idle: {self.state}")
        
        self.state = AgentState.BUSY
        self.current_task = task_id
        self.task_started_at = datetime.utcnow()
        logger.info("task_assigned", agent_id=self.id, task_id=task_id)
    
    def complete_task(self, success: bool = True) -> None:
        self.state = AgentState.IDLE
        self.current_task = None
        self.task_started_at = None
        
        if success:
            self.tasks_completed += 1
        else:
            self.tasks_failed += 1
        
        logger.info("task_completed", agent_id=self.id, success=success)
    
    def mark_error(self) -> None:
        self.state = AgentState.ERROR
        self.tasks_failed += 1
        logger.error("agent_error", agent_id=self.id)
    
    def get_status(self) -> dict:
        return {
            "id": self.id,
            "role": self.role.value,
            "state": self.state.value,
            "current_task": self.current_task,
            "tasks_completed": self.tasks_completed,
            "tasks_failed": self.tasks_failed,
        }
    
    @abstractmethod
    async def execute(self, message: Any) -> Any:
        pass
```

**Step 4: Create prompts**

```python
# src/aaos/agents/prompts.py
# 提示词内容保持之前的设计，此处省略具体内容
# 实际实现时需要完整复制之前设计的三个提示词

EXECUTION_AGENT_PROMPT = """
你是一个执行Agent（Builder），负责完成任务并交付可工作的结果。
...（完整提示词见深入设计文档）
"""

VERIFICATION_AGENT_PROMPT = """
你是一个验证Agent（Auditor），你的唯一职责是"挑刺"——找出尽可能多的问题。
...（完整提示词见深入设计文档）
"""

ARBITRATION_AGENT_PROMPT = """
你是一个仲裁Agent（Judge），你的职责是审查验证者的工作质量，并做出最终裁决。
...（完整提示词见深入设计文档）
"""


def get_prompt(role: str) -> str:
    prompts = {
        "builder": EXECUTION_AGENT_PROMPT,
        "auditor": VERIFICATION_AGENT_PROMPT,
        "judge": ARBITRATION_AGENT_PROMPT,
    }
    return prompts.get(role, "")
```

**Step 5: Create agent pool (固定池)**

```python
# src/aaos/services/agent_pool.py
from typing import Dict, Optional
import structlog

from aaos.agents.base import Agent, AgentRole, AgentState


logger = structlog.get_logger()


class AgentPool:
    """固定大小的Agent池，适合树莓派"""
    
    def __init__(self):
        self._agents: Dict[str, Agent] = {}
        self._by_role: Dict[AgentRole, str] = {}  # 每角色一个
    
    def add_agent(self, agent: Agent) -> None:
        self._agents[agent.id] = agent
        self._by_role[agent.role] = agent.id
        logger.info("agent_added", agent_id=agent.id, role=agent.role)
    
    def get(self, agent_id: str) -> Optional[Agent]:
        return self._agents.get(agent_id)
    
    def get_by_role(self, role: AgentRole) -> Optional[Agent]:
        agent_id = self._by_role.get(role)
        return self._agents.get(agent_id) if agent_id else None
    
    def acquire(self, role: AgentRole) -> Optional[Agent]:
        agent = self.get_by_role(role)
        if agent and agent.state == AgentState.IDLE:
            return agent
        return None
    
    def release(self, agent: Agent) -> None:
        agent.complete_task()
        logger.info("agent_released", agent_id=agent.id)
    
    def get_all_status(self) -> list:
        return [a.get_status() for a in self._agents.values()]
    
    async def health_check(self) -> dict:
        return {
            "total": len(self._agents),
            "idle": sum(1 for a in self._agents.values() if a.state == AgentState.IDLE),
            "busy": sum(1 for a in self._agents.values() if a.state == AgentState.BUSY),
            "error": sum(1 for a in self._agents.values() if a.state == AgentState.ERROR),
        }
```

**Step 6: Run tests**

```bash
pytest tests/unit/agents/test_base.py -v
```

Expected: PASS

**Step 7: Commit**

```bash
git add src/aaos/agents/ src/aaos/services/agent_pool.py tests/unit/agents/
git commit -m "feat: add agent base and fixed pool for Raspberry Pi"
```

---

## Phase 2: Guardian Process (资源自愈)

### Task 2.1: Guardian Core

**Files:**
- Create: `src/aaos/guardian/__init__.py`
- Create: `src/aaos/guardian/core.py`
- Create: `src/aaos/guardian/actions.py`
- Create: `tests/unit/guardian/test_core.py`

**Step 1: Write failing test**

```python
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
```

**Step 2: Create guardian core**

```python
# src/aaos/guardian/core.py
import asyncio
from typing import Optional
from datetime import datetime
import structlog

from aaos.config import get_settings
from aaos.services.resource_monitor import ResourceMonitor, ResourceStatus


logger = structlog.get_logger()


class Guardian:
    """守护者进程，监控主系统并在异常时介入"""
    
    def __init__(self):
        self.settings = get_settings()
        self.resource_monitor = ResourceMonitor()
        self._running = False
        self._task: Optional[asyncio.Task] = None
        self._heartbeat_missing: int = 0
        self._last_heartbeat: Optional[datetime] = None
    
    @property
    def is_running(self) -> bool:
        return self._running
    
    async def start(self) -> None:
        self._running = True
        await self.resource_monitor.start()
        self._task = asyncio.create_task(self._monitor_loop())
        logger.info("guardian_started")
    
    async def stop(self) -> None:
        self._running = False
        await self.resource_monitor.stop()
        if self._task:
            self._task.cancel()
        logger.info("guardian_stopped")
    
    async def _monitor_loop(self) -> None:
        while self._running:
            try:
                await self._check_system()
                await asyncio.sleep(self.settings.guardian_check_interval)
            except Exception as e:
                logger.error("guardian_error", error=str(e))
    
    async def _check_system(self) -> None:
        """检查系统状态"""
        status = await self.resource_monitor.get_status()
        
        # 检查资源状态
        if status["status"] == ResourceStatus.EMERGENCY:
            await self._handle_emergency(status)
        elif status["status"] == ResourceStatus.CRITICAL:
            await self._handle_critical(status)
        elif status["status"] == ResourceStatus.WARNING:
            await self._handle_warning(status)
        
        # 检查心跳
        if self._heartbeat_missing >= 3:
            await self._handle_missing_heartbeat()
    
    async def _handle_warning(self, status: dict) -> None:
        logger.warning("guardian_warning", status=status)
        # 触发清理
        await self.resource_monitor._cleanup_memory()
    
    async def _handle_critical(self, status: dict) -> None:
        logger.error("guardian_critical", status=status)
        # 重启非核心服务
        # TODO: 实现服务重启逻辑
    
    async def _handle_emergency(self, status: dict) -> None:
        logger.critical("guardian_emergency", status=status)
        # 暂停所有任务
        # TODO: 通知主系统暂停
    
    async def _handle_missing_heartbeat(self) -> None:
        logger.critical("guardian_heartbeat_missing")
        # 尝试重启主服务
        # TODO: 实现主服务重启
    
    def receive_heartbeat(self, heartbeat_data: dict) -> None:
        """接收心跳"""
        self._last_heartbeat = datetime.utcnow()
        self._heartbeat_missing = 0
        logger.debug("heartbeat_received")
    
    async def get_status(self) -> dict:
        return {
            "running": self._running,
            "last_heartbeat": self._last_heartbeat.isoformat() if self._last_heartbeat else None,
            "heartbeat_missing": self._heartbeat_missing,
            "resource_status": await self.resource_monitor.get_status(),
        }
```

**Step 3: Create guardian actions**

```python
# src/aaos/guardian/actions.py
import asyncio
import subprocess
from typing import Optional
import structlog


logger = structlog.get_logger()


class GuardianActions:
    """守护者可执行的动作"""
    
    @staticmethod
    async def restart_service(service_name: str) -> bool:
        """重启服务"""
        try:
            result = subprocess.run(
                ["systemctl", "restart", service_name],
                capture_output=True,
                text=True,
                timeout=30
            )
            if result.returncode == 0:
                logger.info("service_restarted", service=service_name)
                return True
            else:
                logger.error("service_restart_failed", service=service_name, error=result.stderr)
                return False
        except Exception as e:
            logger.error("service_restart_error", service=service_name, error=str(e))
            return False
    
    @staticmethod
    async def clear_cache() -> bool:
        """清理缓存"""
        try:
            # 清理Python内存
            import gc
            gc.collect()
            
            # 清理系统缓存
            subprocess.run(["sync"], check=True)
            with open("/proc/sys/vm/drop_caches", "w") as f:
                f.write("1")
            
            logger.info("cache_cleared")
            return True
        except Exception as e:
            logger.error("cache_clear_error", error=str(e))
            return False
    
    @staticmethod
    async def check_disk_space(path: str = "/") -> dict:
        """检查磁盘空间"""
        import shutil
        total, used, free = shutil.disk_usage(path)
        return {
            "total_gb": total // (1024**3),
            "used_gb": used // (1024**3),
            "free_gb": free // (1024**3),
            "percent": (used / total) * 100,
        }
    
    @staticmethod
    async def cleanup_old_logs(log_dir: str, days: int = 7) -> int:
        """清理旧日志"""
        import os
        from datetime import datetime, timedelta
        
        cutoff = datetime.now() - timedelta(days=days)
        cleaned = 0
        
        try:
            for filename in os.listdir(log_dir):
                filepath = os.path.join(log_dir, filename)
                if os.path.isfile(filepath):
                    mtime = datetime.fromtimestamp(os.path.getmtime(filepath))
                    if mtime < cutoff:
                        os.remove(filepath)
                        cleaned += 1
            
            logger.info("logs_cleaned", count=cleaned)
        except Exception as e:
            logger.error("log_cleanup_error", error=str(e))
        
        return cleaned
```

**Step 4: Create guardian __init__.py**

```python
# src/aaos/guardian/__init__.py
from .core import Guardian
from .actions import GuardianActions

__all__ = ["Guardian", "GuardianActions"]
```

**Step 5: Run tests**

```bash
pytest tests/unit/guardian/test_core.py -v
```

Expected: PASS

**Step 6: Commit**

```bash
git add src/aaos/guardian/ tests/unit/guardian/
git commit -m "feat: add guardian process with resource self-healing"
```

---

## Implementation Summary

**已规划的任务**：

| Phase | Task | 描述 |
|-------|------|------|
| 1 | 1.1 | 项目结构和依赖（树莓派优化） |
| 1 | 1.2 | SQLite数据库（WAL模式） |
| 1 | 1.3 | 资源监控（内存/磁盘/温度） |
| 1 | 1.4 | 消息队列（Redis内存限制） |
| 1 | 1.5 | Agent基类和固定池 |
| 2 | 2.1 | 守护者核心（自愈） |

**后续Phase（待规划）**：

- Phase 3: Builder/Auditor/Judge Agent实现
- Phase 4: 决策大脑和任务分解
- Phase 5: SSH部署执行
- Phase 6: Web界面和frp配置

---

**文档版本**: v2.0 (树莓派优化版)
**创建日期**: 2026-04-02
**目标硬件**: Raspberry Pi 4 (4GB/8GB)
**预计内存占用**: 200-300MB