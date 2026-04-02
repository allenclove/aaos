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