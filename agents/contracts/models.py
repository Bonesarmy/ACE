"""Task and handoff contracts (Pydantic). Single source of truth for validation."""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, field_validator

AGENTS = sorted(p.stem for p in Path(__file__).resolve().parents[2].joinpath(".claude/agents").glob("*.md"))


class Status(StrEnum):
    BACKLOG = "BACKLOG"
    ASSIGNED = "ASSIGNED"
    IN_PROGRESS = "IN_PROGRESS"
    REVIEW = "REVIEW"
    APPROVED = "APPROVED"
    COMPLETE = "COMPLETE"
    BLOCKED = "BLOCKED"
    REJECTED = "REJECTED"


TRANSITIONS: dict[Status, set[Status]] = {
    Status.BACKLOG: {Status.ASSIGNED, Status.BLOCKED, Status.REJECTED},
    Status.ASSIGNED: {Status.IN_PROGRESS, Status.BLOCKED, Status.BACKLOG},
    Status.IN_PROGRESS: {Status.REVIEW, Status.BLOCKED},
    Status.REVIEW: {Status.APPROVED, Status.REJECTED, Status.IN_PROGRESS},
    Status.APPROVED: {Status.COMPLETE},
    Status.COMPLETE: set(),
    Status.BLOCKED: {Status.BACKLOG, Status.ASSIGNED, Status.IN_PROGRESS},
    Status.REJECTED: {Status.BACKLOG},
}
OPEN = {Status.ASSIGNED, Status.IN_PROGRESS, Status.REVIEW}


class HistoryEntry(BaseModel):
    at: str
    status: Status
    by: str
    note: str = ""


class Task(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(pattern=r"^T-\d{3}$")
    objective: str = Field(min_length=5)
    requirements: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    agent: str
    inputs: list[str] = Field(default_factory=list)
    dependencies: list[str] = Field(default_factory=list)
    deliverables: list[str] = Field(min_length=1)
    acceptance_criteria: list[str] = Field(min_length=1)
    priority: str = Field(pattern=r"^P[1-4]$")
    status: Status = Status.BACKLOG
    files_locked: list[str] = Field(default_factory=list)
    handoffs: list[str] = Field(default_factory=list)
    history: list[HistoryEntry] = Field(default_factory=list)

    @field_validator("agent")
    @classmethod
    def known_agent(cls, v: str) -> str:
        if v not in AGENTS:
            raise ValueError(f"unknown agent {v!r}; expected one of {AGENTS}")
        return v


class Register(BaseModel):
    tasks: list[Task] = Field(default_factory=list)


class AIEvidence(BaseModel):
    """Evidence Template fields of docs/ai-testing-kit.md section 4 (Verification record)."""

    model_config = ConfigDict(extra="forbid")
    prompt_used: str = Field(
        min_length=1, description="kit prompt number (e.g. 'Prompt 25') or the prompt text; note changes"
    )
    data_shared: str = Field(min_length=1, description="what went into the prompt and that it was sanitised")
    verification_steps: str = Field(min_length=1, description="how the output was checked; name real files or commands")
    ai_output_summary: str | None = Field(default=None, description="summary of, or link to, the raw AI output")
    tester_changes: str | None = Field(default=None, description="what the human removed, corrected or added, and why")
    reviewer: str | None = Field(default=None, description="who else checked it, and when")


class Handoff(BaseModel):
    model_config = ConfigDict(extra="forbid")
    task_id: str = Field(pattern=r"^T-\d{3}$")
    agent: str
    inputs_and_dependencies: list[str]
    files_changed: list[str]
    test_cases: list[str]
    requirement_ids: list[str]
    execution_evidence: list[str] = Field(min_length=1, description="real artefact paths or 'not executed'")
    risks_and_issues: list[str]
    completion_status: Status
    next_action: str
    ai_evidence: AIEvidence | None = Field(
        default=None, description="optional AI-assisted work record (docs/ai-testing-kit.md section 4)"
    )
