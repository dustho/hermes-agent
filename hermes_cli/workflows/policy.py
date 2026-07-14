from __future__ import annotations

from typing import Any

from .models import STANDARD_WORKFLOW_TYPE, WorkflowPolicyDecision, WorkflowPolicyError

_POLICIES: dict[str, Any] = {}


def _normalize_workflow_type(workflow_type: str | None) -> str:
    return str(workflow_type or STANDARD_WORKFLOW_TYPE).strip() or STANDARD_WORKFLOW_TYPE


def register_workflow_policy(adapter: Any) -> None:
    workflow_type = _normalize_workflow_type(getattr(adapter, "workflow_type", None))
    if workflow_type == STANDARD_WORKFLOW_TYPE:
        raise WorkflowPolicyError(
            "INVALID_WORKFLOW_TYPE",
            "standard Kanban lifecycle is not registered through workflow policies",
            workflow_type=workflow_type,
        )
    _POLICIES[workflow_type] = adapter


def unregister_workflow_policy(workflow_type: str) -> None:
    _POLICIES.pop(_normalize_workflow_type(workflow_type), None)


def workflow_policy_for_type(workflow_type: str | None) -> Any | None:
    workflow_type = _normalize_workflow_type(workflow_type)
    if workflow_type == STANDARD_WORKFLOW_TYPE:
        return None
    adapter = _POLICIES.get(workflow_type)
    if adapter is None:
        raise WorkflowPolicyError(
            "UNREGISTERED_WORKFLOW",
            f"workflow_type {workflow_type!r} has no registered policy adapter",
            workflow_type=workflow_type,
        )
    return adapter


def workflow_policy_for_task(task: Any) -> Any | None:
    if isinstance(task, dict):
        workflow_type = task.get("workflow_type")
    else:
        workflow_type = getattr(task, "workflow_type", None)
    return workflow_policy_for_type(workflow_type)


def apply_policy_decision(
    decision: WorkflowPolicyDecision | None,
    *,
    operation: str,
    workflow_type: str | None = None,
) -> None:
    if decision is None or decision.allowed:
        return
    raise WorkflowPolicyError(
        decision.code or "WORKFLOW_POLICY_REJECTED",
        decision.message or f"workflow policy rejected {operation}",
        workflow_type=workflow_type,
    )


def invoke_policy_hook(adapter: Any, hook_name: str, **kwargs: Any) -> WorkflowPolicyDecision:
    hook = getattr(adapter, hook_name, None)
    if hook is None:
        return WorkflowPolicyDecision.allow()
    decision = hook(**kwargs)
    if decision is None:
        return WorkflowPolicyDecision.allow()
    if not isinstance(decision, WorkflowPolicyDecision):
        raise WorkflowPolicyError(
            "INVALID_WORKFLOW_POLICY_DECISION",
            f"{hook_name} must return WorkflowPolicyDecision or None",
            workflow_type=getattr(adapter, "workflow_type", None),
        )
    return decision
