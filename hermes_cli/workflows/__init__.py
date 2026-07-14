"""Generic workflow policy extension seam for Kanban lifecycle transitions.

Workflow support is intentionally opt-in. Standard Kanban tasks keep their
historical behavior, while non-standard ``tasks.workflow_type`` values must have
an explicitly registered policy adapter. If an adapter is absent, lifecycle
operations fail closed without guessing from task titles or bodies.
"""

from .models import STANDARD_WORKFLOW_TYPE, WorkflowPolicyDecision, WorkflowPolicyError
from .policy import register_workflow_policy, unregister_workflow_policy, workflow_policy_for_type

__all__ = [
    "STANDARD_WORKFLOW_TYPE",
    "WorkflowPolicyDecision",
    "WorkflowPolicyError",
    "register_workflow_policy",
    "unregister_workflow_policy",
    "workflow_policy_for_type",
]
