# src/aaos/brain/decision_brain.py
"""决策大脑 - AAOS核心决策模块"""
import asyncio
from typing import Optional, Callable, Any
from datetime import datetime
from enum import Enum
import structlog

from aaos.core.triangle_verification import (
    TriangleVerificationOrchestrator,
    VerificationState,
)
from aaos.config import get_settings


logger = structlog.get_logger()


class BrainState(str, Enum):
    """决策大脑状态"""
    IDLE = "idle"               # 空闲，等待任务
    PLANNING = "planning"       # 规划中
    EXECUTING = "executing"     # 执行中
    WAITING_HUMAN = "waiting_human"  # 等待人类输入
    ERROR = "error"             # 错误状态


class DecisionBrain:
    """
    决策大脑 - 负责任务分解、调度和整体决策

    职责：
    1. 接收人类指令/目标
    2. 分解复杂任务
    3. 调用三角验证执行子任务
    4. 处理人类干预信号
    5. 管理决策历史
    """

    def __init__(self):
        self.settings = get_settings()
        self.orchestrator = TriangleVerificationOrchestrator()

        self._state = BrainState.IDLE
        self._current_goal: Optional[str] = None
        self._sub_tasks: list[dict] = []
        self._completed_tasks: list[dict] = []
        self._decision_history: list[dict] = []

        # 人类干预回调
        self._human_intervention_callback: Optional[Callable] = None

    @property
    def state(self) -> BrainState:
        return self._state

    def set_human_intervention_callback(self, callback: Callable) -> None:
        """设置人类干预回调函数"""
        self._human_intervention_callback = callback

    def get_status(self) -> dict:
        """获取大脑状态"""
        return {
            "state": self._state.value,
            "current_goal": self._current_goal,
            "pending_tasks": len(self._sub_tasks),
            "completed_tasks": len(self._completed_tasks),
            "history_count": len(self._decision_history),
        }

    async def process_goal(self, goal: str) -> dict:
        """
        处理目标

        Args:
            goal: 人类输入的目标描述

        Returns:
            处理结果
        """
        self._state = BrainState.PLANNING
        self._current_goal = goal
        self._sub_tasks = []
        self._completed_tasks = []

        logger.info("goal_received", goal=goal[:100])

        try:
            # 分解任务
            self._sub_tasks = await self._decompose_goal(goal)

            if not self._sub_tasks:
                self._state = BrainState.ERROR
                return {
                    "success": False,
                    "error": "无法分解任务",
                    "goal": goal,
                }

            # 执行子任务
            self._state = BrainState.EXECUTING
            results = await self._execute_sub_tasks()

            # 汇总结果
            final_result = self._aggregate_results(results)

            self._state = BrainState.IDLE
            self._record_decision(goal, final_result)

            return final_result

        except Exception as e:
            self._state = BrainState.ERROR
            logger.error("goal_processing_failed", error=str(e))
            return {
                "success": False,
                "error": str(e),
                "goal": goal,
            }

    async def _decompose_goal(self, goal: str) -> list[dict]:
        """
        分解目标为子任务

        简化版本：基于关键词分解
        实际版本：调用LLM进行智能分解
        """
        # 简单的启发式分解
        sub_tasks = []

        # 检测任务复杂度
        if len(goal) < 50:
            # 简单任务，直接执行
            sub_tasks.append({
                "task_id": f"simple_{datetime.utcnow().timestamp()}",
                "description": goal,
                "priority": 1,
            })
        else:
            # 复杂任务，尝试分解
            # 这里简化为单个任务，实际应该调用LLM分解
            sub_tasks.append({
                "task_id": f"complex_{datetime.utcnow().timestamp()}",
                "description": goal,
                "priority": 1,
            })

        logger.info("goal_decomposed", sub_task_count=len(sub_tasks))
        return sub_tasks

    async def _execute_sub_tasks(self) -> list[dict]:
        """执行所有子任务"""
        results = []

        while self._sub_tasks:
            task = self._sub_tasks.pop(0)

            # 检查人类干预
            if self._human_intervention_callback:
                intervention = await self._check_human_intervention(task)
                if intervention:
                    self._state = BrainState.WAITING_HUMAN
                    logger.info("waiting_for_human_intervention", task_id=task["task_id"])
                    # 处理干预...

            # 调用三角验证执行任务
            task_id = await self.orchestrator.submit_task(task)
            status = await self.orchestrator.get_verification_status(task_id)

            result = {
                "task_id": task_id,
                "task": task,
                "status": status,
            }

            results.append(result)
            self._completed_tasks.append(result)

            logger.info("sub_task_completed", task_id=task_id)

        return results

    async def _check_human_intervention(self, task: dict) -> bool:
        """检查是否需要人类干预"""
        if self._human_intervention_callback:
            return await self._human_intervention_callback(task)
        return False

    def _aggregate_results(self, results: list[dict]) -> dict:
        """汇总执行结果"""
        success_count = sum(1 for r in results if r.get("status", {}).get("state") == "approved")

        return {
            "success": success_count == len(results),
            "total_tasks": len(results),
            "successful_tasks": success_count,
            "results": results,
            "timestamp": datetime.utcnow().isoformat(),
        }

    def _record_decision(self, goal: str, result: dict) -> None:
        """记录决策历史"""
        record = {
            "goal": goal[:200],
            "result_summary": {
                "success": result.get("success"),
                "tasks": result.get("total_tasks"),
            },
            "timestamp": datetime.utcnow().isoformat(),
        }
        self._decision_history.append(record)

        # 限制历史记录大小
        if len(self._decision_history) > 100:
            self._decision_history = self._decision_history[-100:]

    def get_decision_history(self, limit: int = 10) -> list[dict]:
        """获取决策历史"""
        return self._decision_history[-limit:]

    async def handle_human_signal(self, signal: dict) -> dict:
        """
        处理人类信号

        Args:
            signal: 人类发送的信号，包含 type 和 content

        Returns:
            处理结果
        """
        signal_type = signal.get("type", "unknown")

        if signal_type == "stop":
            # 停止当前执行
            self._sub_tasks = []
            self._state = BrainState.IDLE
            logger.info("human_stop_signal_received")
            return {"success": True, "action": "stopped"}

        elif signal_type == "redirect":
            # 重定向到新目标
            new_goal = signal.get("content", "")
            self._sub_tasks = []
            logger.info("human_redirect_signal_received", new_goal=new_goal[:50])
            # 异步启动新目标处理
            asyncio.create_task(self.process_goal(new_goal))
            return {"success": True, "action": "redirected"}

        elif signal_type == "feedback":
            # 记录反馈
            feedback = signal.get("content", "")
            logger.info("human_feedback_received", feedback=feedback[:100])
            return {"success": True, "action": "feedback_recorded"}

        else:
            logger.warning("unknown_human_signal", signal_type=signal_type)
            return {"success": False, "error": f"未知信号类型: {signal_type}"}