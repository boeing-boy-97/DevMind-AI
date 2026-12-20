from pydantic import BaseModel, Field
from typing import List, Optional, Any
class AgentTask(BaseModel):
    task_id: str; project_id: str; workflow_id: str; objective: str
    acceptance_criteria: List[str] = []; context_refs: List[str] = []
    allowed_tools: List[str] = []; deadline: Optional[str] = None
    channel: Optional[str] = None  # run id used for telemetry + event correlation
class AgentResult(BaseModel):
    status: str; summary: str; artifacts: List[str] = []
    evidence: List[str] = []; errors: List[str] = []
    data: dict = {}
class AgentMessage(BaseModel):
    workflow_id: str; sender: str; receiver: str; message_type: str; payload: dict = {}
class WorkflowState(str):
    CREATED="CREATED"; QUEUED="QUEUED"; ANALYSING="ANALYSING"; PLANNING="PLANNING"
    RUNNING="RUNNING"; INTEGRATING="INTEGRATING"; VERIFYING="VERIFYING"; PASS="PASS"; COMPLETED="COMPLETED"
    RETRY_WAIT="RETRY_WAIT"; BLOCKED="BLOCKED"; FAILED="FAILED"; CANCELLED="CANCELLED"; AWAITING_APPROVAL="AWAITING_APPROVAL"
