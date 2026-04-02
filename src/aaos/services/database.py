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

    async def fetch_one(
        self, query: str, params: List[Any] = None
    ) -> Optional[Dict]:
        """查询单条记录"""
        if not self._connection:
            raise RuntimeError("Database not connected")
        cursor = await self._connection.execute(query, params or [])
        row = await cursor.fetchone()
        if row:
            columns = [desc[0] for desc in cursor.description]
            return dict(zip(columns, row))
        return None

    async def fetch_all(
        self, query: str, params: List[Any] = None
    ) -> List[Dict]:
        """查询多条记录"""
        if not self._connection:
            raise RuntimeError("Database not connected")
        cursor = await self._connection.execute(query, params or [])
        rows = await cursor.fetchall()
        if rows:
            columns = [desc[0] for desc in cursor.description]
            return [dict(zip(columns, row)) for row in rows]
        return []

    async def execute_many(
        self, query: str, params_list: List[List[Any]]
    ) -> None:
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
        await self.execute(
            "CREATE INDEX IF NOT EXISTS idx_suggestions_status ON suggestions(status)"
        )
        await self.execute(
            "CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks(status)"
        )
        await self.execute(
            "CREATE INDEX IF NOT EXISTS idx_cases_keywords ON cases(keywords)"
        )

        logger.info("database_tables_created")