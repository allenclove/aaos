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
    execution_log: Optional[dict] = None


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