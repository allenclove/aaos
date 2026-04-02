# src/aaos/agents/base.py
from abc import ABC, abstractmethod
from enum import Enum
from typing import Optional, Any
from datetime import datetime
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


class Agent(ABC):
    """Agent基类，支持固定池模式"""

    def __init__(self, id: str, role: AgentRole):
        self.id = id
        self.role = role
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
        """执行Agent的主逻辑"""
        pass