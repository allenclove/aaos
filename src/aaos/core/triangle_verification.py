# src/aaos/core/triangle_verification.py
"""三角验证流程 - AAOS核心逻辑"""
import asyncio
from typing import Optional, Any
from datetime import datetime
from enum import Enum
import structlog

from aaos.agents.base import AgentRole, AgentState
from aaos.agents.concrete import BuilderAgent, AuditorAgent, JudgeAgent, create_agent_pool
from aaos.config import get_settings


logger = structlog.get_logger()


class VerificationState(str, Enum):
    """验证流程状态"""
    PENDING = "pending"
    BUILDING = "building"
    AUDITING = "auditing"
    JUDGING = "judging"
    APPROVED = "approved"
    REJECTED = "rejected"
    NEEDS_REVERIFICATION = "needs_reverification"
    FAILED = "failed"


class TriangleVerification:
    """
    三角验证流程

    流程: Builder -> Auditor -> Judge
    Auditor看不到Builder的执行日志(信息隔离)
    Judge可以看到所有信息
    """

    def __init__(
        self,
        builder: BuilderAgent,
        auditor: AuditorAgent,
        judge: JudgeAgent,
    ):
        self.builder = builder
        self.auditor = auditor
        self.judge = judge
        self.settings = get_settings()

        self._state: VerificationState = VerificationState.PENDING
        self._current_task_id: Optional[str] = None
        self._iteration_count: int = 0
        self._max_iterations: int = 3  # 最大重试次数

        # 流程记录
        self._history: list[dict] = []

    @property
    def state(self) -> VerificationState:
        return self._state

    def get_status(self) -> dict:
        return {
            "state": self._state.value,
            "current_task": self._current_task_id,
            "iteration_count": self._iteration_count,
            "builder_status": self.builder.get_status(),
            "auditor_status": self.auditor.get_status(),
            "judge_status": self.judge.get_status(),
        }

    async def run_verification(self, task: dict) -> dict:
        """
        运行完整的三角验证流程

        Args:
            task: 任务描述，包含 description 字段

        Returns:
            最终验证结果
        """
        self._current_task_id = task.get("task_id", f"task_{datetime.utcnow().timestamp()}")
        self._iteration_count = 0
        self._state = VerificationState.PENDING
        self._history = []

        logger.info(
            "verification_started",
            task_id=self._current_task_id,
            task_description=task.get("description", "")[:100]
        )

        try:
            while self._iteration_count < self._max_iterations:
                self._iteration_count += 1
                result = await self._run_single_iteration(task)

                if result["decision"] == "approved":
                    self._state = VerificationState.APPROVED
                    logger.info("verification_approved", task_id=self._current_task_id)
                    return self._build_final_result(result, "approved")

                elif result["decision"] == "rejected":
                    self._state = VerificationState.REJECTED
                    logger.warning("verification_rejected", task_id=self._current_task_id)
                    return self._build_final_result(result, "rejected")

                elif result["decision"] == "needs_reverification":
                    self._state = VerificationState.NEEDS_REVERIFICATION
                    logger.info(
                        "verification_needs_recheck",
                        task_id=self._current_task_id,
                        iteration=self._iteration_count
                    )
                    # 继续下一轮迭代
                    continue

                else:
                    # 未知状态，视为失败
                    self._state = VerificationState.FAILED
                    logger.error("verification_unknown_state", decision=result["decision"])
                    return self._build_final_result(result, "failed")

            # 达到最大迭代次数仍未通过
            self._state = VerificationState.FAILED
            logger.error(
                "verification_max_iterations",
                task_id=self._current_task_id,
                iterations=self._iteration_count
            )
            return self._build_final_result({}, "max_iterations_exceeded")

        except Exception as e:
            self._state = VerificationState.FAILED
            logger.error("verification_exception", error=str(e))
            return {
                "success": False,
                "error": str(e),
                "state": "failed",
                "task_id": self._current_task_id,
            }

    async def _run_single_iteration(self, task: dict) -> dict:
        """运行单次验证迭代"""
        iteration_record = {
            "iteration": self._iteration_count,
            "started_at": datetime.utcnow().isoformat(),
        }

        # Step 1: Builder执行
        self._state = VerificationState.BUILDING
        self.builder.assign_task(self._current_task_id)

        builder_result = await self.builder.execute(task)
        iteration_record["builder_result"] = builder_result
        self.builder.complete_task(builder_result["success"])

        if not builder_result["success"]:
            iteration_record["failed_at"] = "builder"
            iteration_record["error"] = builder_result.get("error")
            self._history.append(iteration_record)
            return {"decision": "failed", "iteration": iteration_record}

        # Step 2: Auditor验证 (信息隔离 - 只看到交付物)
        self._state = VerificationState.AUDITING
        self.auditor.assign_task(self._current_task_id)

        # Auditor只能看到交付物，不能看到执行日志
        auditor_input = {
            "deliverable": builder_result.get("deliverable", {}),
        }
        auditor_result = await self.auditor.execute(auditor_input)
        iteration_record["auditor_result"] = auditor_result
        self.auditor.complete_task(auditor_result["success"])

        if not auditor_result["success"]:
            iteration_record["failed_at"] = "auditor"
            self._history.append(iteration_record)
            return {"decision": "failed", "iteration": iteration_record}

        # Step 3: Judge仲裁 (拥有完整信息)
        self._state = VerificationState.JUDGING
        self.judge.assign_task(self._current_task_id)

        # Judge可以看到所有信息
        judge_input = {
            "deliverable": builder_result.get("deliverable", {}),
            "verification_report": auditor_result.get("verification_report", {}),
            "execution_log": builder_result.get("execution_log", []),
        }
        judge_result = await self.judge.execute(judge_input)
        iteration_record["judge_result"] = judge_result
        self.judge.complete_task(judge_result["success"])

        iteration_record["completed_at"] = datetime.utcnow().isoformat()
        self._history.append(iteration_record)

        if not judge_result["success"]:
            return {"decision": "failed", "iteration": iteration_record}

        decision = judge_result.get("decision", {})
        return {
            "decision": decision.get("decision", "pending"),
            "quality_score": decision.get("quality_score"),
            "iteration": iteration_record,
        }

    def _build_final_result(self, iteration_result: dict, final_state: str) -> dict:
        """构建最终结果"""
        return {
            "success": final_state == "approved",
            "state": final_state,
            "task_id": self._current_task_id,
            "iterations": self._iteration_count,
            "history": self._history,
            "final_iteration": iteration_result,
            "timestamp": datetime.utcnow().isoformat(),
        }

    def get_history(self) -> list[dict]:
        """获取验证历史"""
        return self._history.copy()


class TriangleVerificationOrchestrator:
    """三角验证编排器 - 管理多个验证流程"""

    MAX_ACTIVE_VERIFICATIONS = 50  # 防止内存泄漏

    def __init__(self):
        self.agent_pool = create_agent_pool()
        self._active_verifications: dict[str, TriangleVerification] = {}

    async def submit_task(self, task: dict) -> str:
        """提交任务进行验证"""
        task_id = task.get("task_id", f"task_{datetime.utcnow().timestamp()}")

        verification = TriangleVerification(
            builder=self.agent_pool[AgentRole.BUILDER],
            auditor=self.agent_pool[AgentRole.AUDITOR],
            judge=self.agent_pool[AgentRole.JUDGE],
        )

        self._active_verifications[task_id] = verification

        # 清理超量的旧验证记录
        if len(self._active_verifications) > self.MAX_ACTIVE_VERIFICATIONS:
            oldest_key = next(iter(self._active_verifications))
            del self._active_verifications[oldest_key]
            logger.info("verification_cleaned", removed_id=oldest_key)

        result = await verification.run_verification(task)
        return task_id

    async def get_verification_status(self, task_id: str) -> Optional[dict]:
        """获取验证状态"""
        verification = self._active_verifications.get(task_id)
        if verification:
            return verification.get_status()
        return None

    async def get_verification_result(self, task_id: str) -> Optional[dict]:
        """获取验证结果"""
        verification = self._active_verifications.get(task_id)
        if verification:
            return {
                "status": verification.get_status(),
                "history": verification.get_history(),
            }
        return None