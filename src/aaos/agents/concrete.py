# src/aaos/agents/concrete.py
"""具体的Agent实现：Builder、Auditor、Judge"""
import asyncio
import re
from typing import Any, Optional
from datetime import datetime
import structlog

from anthropic import AsyncAnthropic
from aaos.agents.base import Agent, AgentRole, AgentState
from aaos.agents.prompts import get_prompt
from aaos.config import get_settings


logger = structlog.get_logger()


def _create_client(api_key: str) -> AsyncAnthropic:
    """创建Anthropic客户端（共享函数）"""
    if not api_key:
        raise ValueError("ANTHROPIC_API_KEY 未设置，请在.env文件中配置")
    return AsyncAnthropic(
        api_key=api_key,
        timeout=60.0,  # Raspberry Pi资源优化
    )


class BuilderAgent(Agent):
    """执行Agent - 负责完成任务构建"""

    def __init__(self, id: str = "builder_001"):
        super().__init__(id, AgentRole.BUILDER)
        self.settings = get_settings()
        self._client: Optional[AsyncAnthropic] = None
        self._execution_log: list[dict] = []

    def _get_client(self) -> AsyncAnthropic:
        if self._client is None:
            self._client = _create_client(self.settings.anthropic_api_key)
        return self._client

    async def execute(self, message: Any) -> dict:
        """执行任务构建"""
        if self.state != AgentState.BUSY:
            raise RuntimeError(f"Builder not ready: {self.state}")

        self._execution_log = []
        task_desc = message.get("description", str(message))

        try:
            client = self._get_client()
            prompt = get_prompt("builder")

            response = await client.messages.create(
                model=self.settings.claude_model_main,
                max_tokens=4096,
                system=prompt,
                messages=[
                    {
                        "role": "user",
                        "content": f"请执行以下任务，每个步骤必须记录时间戳和执行动作:\n\n{task_desc}"
                    }
                ]
            )

            result_text = response.content[0].text

            execution_record = {
                "timestamp": datetime.utcnow().isoformat(),
                "task_id": self.current_task,
                "agent_id": self.id,
                "role": "builder",
                "input": task_desc[:200],  # 截断避免日志过大
                "output": result_text[:500],
                "tokens_used": response.usage.input_tokens + response.usage.output_tokens,
            }
            self._execution_log.append(execution_record)

            logger.info("builder_execution_complete", task_id=self.current_task)

            return {
                "success": True,
                "result": result_text,
                "execution_log": self._execution_log,
                "deliverable": {"raw_output": result_text, "verified": False},
            }

        except Exception as e:
            logger.error("builder_execution_failed", error=str(e))
            self.mark_error()
            return {"success": False, "error": str(e), "execution_log": self._execution_log}

    def get_execution_log(self) -> list[dict]:
        return self._execution_log.copy()


class AuditorAgent(Agent):
    """验证Agent - 负责挑刺和问题发现"""

    def __init__(self, id: str = "auditor_001"):
        super().__init__(id, AgentRole.AUDITOR)
        self.settings = get_settings()
        self._client: Optional[AsyncAnthropic] = None
        self._verification_report: Optional[dict] = None

    def _get_client(self) -> AsyncAnthropic:
        if self._client is None:
            self._client = _create_client(self.settings.anthropic_api_key)
        return self._client

    async def execute(self, message: Any) -> dict:
        """执行验证 - 只看到交付物，信息隔离"""
        if self.state != AgentState.BUSY:
            raise RuntimeError(f"Auditor not ready: {self.state}")

        deliverable = message.get("deliverable", message)

        try:
            client = self._get_client()
            prompt = get_prompt("auditor")

            response = await client.messages.create(
                model=self.settings.claude_model_main,
                max_tokens=4096,
                system=prompt,
                messages=[
                    {
                        "role": "user",
                        "content": f"请验证以下交付物，找出所有问题:\n\n交付物:\n{deliverable}"
                    }
                ]
            )

            result_text = response.content[0].text
            self._verification_report = {
                "raw_output": result_text,
                "issues": self._extract_issues(result_text),
                "timestamp": datetime.utcnow().isoformat(),
            }

            logger.info("auditor_verification_complete", task_id=self.current_task)

            return {
                "success": True,
                "verification_report": self._verification_report,
                "raw_output": result_text,
            }

        except Exception as e:
            logger.error("auditor_verification_failed", error=str(e))
            self.mark_error()
            return {"success": False, "error": str(e)}

    def _extract_issues(self, text: str) -> list[dict]:
        """从验证结果提取问题列表"""
        issues = []
        if "无问题" in text or "没有发现问题" in text:
            issues.append({"level": "WARNING", "description": "验证者声称无问题"})
        return issues

    def get_verification_report(self) -> Optional[dict]:
        return self._verification_report


class JudgeAgent(Agent):
    """仲裁Agent - 负责审查验证质量并做最终裁决"""

    def __init__(self, id: str = "judge_001"):
        super().__init__(id, AgentRole.JUDGE)
        self.settings = get_settings()
        self._client: Optional[AsyncAnthropic] = None
        self._final_decision: Optional[dict] = None

    def _get_client(self) -> AsyncAnthropic:
        if self._client is None:
            self._client = _create_client(self.settings.anthropic_api_key)
        return self._client

    async def execute(self, message: Any) -> dict:
        """执行仲裁 - 可看到所有信息"""
        if self.state != AgentState.BUSY:
            raise RuntimeError(f"Judge not ready: {self.state}")

        try:
            client = self._get_client()
            prompt = get_prompt("judge")

            full_context = f"""
交付物: {message.get('deliverable', {})}
验证报告: {message.get('verification_report', {})}
执行日志: {message.get('execution_log', [])}
请评估验证质量并给出最终裁决。
"""

            response = await client.messages.create(
                model=self.settings.claude_model_main,
                max_tokens=4096,
                system=prompt,
                messages=[{"role": "user", "content": full_context}]
            )

            result_text = response.content[0].text
            self._final_decision = self._parse_decision(result_text)

            logger.info("judge_arbitration_complete", task_id=self.current_task)

            return {
                "success": True,
                "decision": self._final_decision,
                "raw_output": result_text,
            }

        except Exception as e:
            logger.error("judge_arbitration_failed", error=str(e))
            self.mark_error()
            return {"success": False, "error": str(e)}

    def _parse_decision(self, text: str) -> dict:
        """解析裁决结果"""
        decision = "pending"
        # 注意顺序：先检查负面词汇，再检查正面词汇
        if "驳回" in text or "reject" in text.lower():
            decision = "rejected"
        elif "补充验证" in text:
            decision = "needs_reverification"
        elif "合格" in text or "pass" in text.lower():
            decision = "approved"

        score_match = re.search(r'(\d{1,3})分', text)
        quality_score = int(score_match.group(1)) if score_match else None

        return {
            "decision": decision,
            "quality_score": quality_score,
            "timestamp": datetime.utcnow().isoformat(),
        }

    def get_final_decision(self) -> Optional[dict]:
        return self._final_decision


def create_agent_pool() -> dict[AgentRole, Agent]:
    """创建固定Agent池"""
    return {
        AgentRole.BUILDER: BuilderAgent(),
        AgentRole.AUDITOR: AuditorAgent(),
        AgentRole.JUDGE: JudgeAgent(),
    }