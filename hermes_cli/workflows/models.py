from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol

STANDARD_WORKFLOW_TYPE = "standard"


class WorkflowPolicyError(ValueError):
    """Raised when a non-standard workflow violates its registered policy."""

    def __init__(self, code: str, message: str, *, workflow_type: str | None = None):
        self.code = code
        self.workflow_type = workflow_type
        super().__init__(f"{code}: {message}")


@dataclass(frozen=True)
class WorkflowPolicyDecision:
    """Result returned by a workflow policy hook.

    ``allowed=True`` preserves the normal Kanban mutation. ``allowed=False`` is
    fail-closed: create/link/complete/unblock callers surface a
    :class:`WorkflowPolicyError`; claim callers may instead block the task before
    a worker is spawned so dispatcher retries remain safe and idempotent.
    """

    allowed: bool = True
    code: str | None = None
    message: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def allow(cls, **metadata: Any) -> "WorkflowPolicyDecision":
        return cls(True, metadata=metadata)

    @classmethod
    def reject(
        cls,
        code: str,
        message: str,
        **metadata: Any,
    ) -> "WorkflowPolicyDecision":
        return cls(False, code=code, message=message, metadata=metadata)


class WorkflowPolicyAdapter(Protocol):
    workflow_type: str

    def before_task_create(self, *, conn: Any, task: dict[str, Any]) -> WorkflowPolicyDecision | None: ...
    def before_task_link(self, *, conn: Any, parent: Any, child: Any) -> WorkflowPolicyDecision | None: ...
    def before_task_claim(self, *, conn: Any, task: Any) -> WorkflowPolicyDecision | None: ...
    def before_task_complete(
        self, *, conn: Any, task: Any, summary: str | None, metadata: dict[str, Any] | None
    ) -> WorkflowPolicyDecision | None: ...
    def before_task_unblock(self, *, conn: Any, task: Any) -> WorkflowPolicyDecision | None: ...
