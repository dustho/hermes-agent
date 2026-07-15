from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import pytest

from hermes_cli import kanban_db as kb
from hermes_cli.workflows.models import WorkflowPolicyDecision
from hermes_cli.workflows.policy import WorkflowPolicyError, register_workflow_policy, unregister_workflow_policy


@pytest.fixture
def conn(tmp_path, monkeypatch):
    home = tmp_path / ".hermes"
    home.mkdir()
    monkeypatch.setenv("HERMES_HOME", str(home))
    monkeypatch.setenv("HERMES_KANBAN_HOME", str(home))
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    kb._INITIALIZED_PATHS.clear()
    kb.init_db()
    with kb.connect() as c:
        yield c


@dataclass
class DummyWorkflowPolicy:
    workflow_type: str = "dummy_workflow"
    calls: list[str] = field(default_factory=list)
    reject_create: bool = False
    reject_link: bool = False
    reject_claim: bool = False
    reject_complete: bool = False
    reject_unblock: bool = False

    def before_task_create(self, *, conn, task):
        self.calls.append(f"create:{task['title']}")
        if self.reject_create:
            return WorkflowPolicyDecision.reject("DUMMY_CREATE_REJECTED", "dummy create rejected")
        return WorkflowPolicyDecision.allow()

    def before_task_link(self, *, conn, parent, child):
        self.calls.append(f"link:{parent.id}->{child.id}")
        if self.reject_link:
            return WorkflowPolicyDecision.reject("DUMMY_LINK_REJECTED", "dummy link rejected")
        return WorkflowPolicyDecision.allow()

    def before_task_claim(self, *, conn, task):
        self.calls.append(f"claim:{task.id}")
        if self.reject_claim:
            return WorkflowPolicyDecision.reject("DUMMY_CLAIM_REJECTED", "dummy claim rejected")
        return WorkflowPolicyDecision.allow()

    def before_task_complete(self, *, conn, task, summary, metadata):
        self.calls.append(f"complete:{task.id}")
        if self.reject_complete:
            return WorkflowPolicyDecision.reject("DUMMY_COMPLETE_REJECTED", "dummy complete rejected")
        return WorkflowPolicyDecision.allow()

    def before_task_unblock(self, *, conn, task):
        self.calls.append(f"unblock:{task.id}")
        if self.reject_unblock:
            return WorkflowPolicyDecision.reject("DUMMY_UNBLOCK_REJECTED", "dummy unblock rejected")
        return WorkflowPolicyDecision.allow()


def test_fresh_db_installs_generic_task_workflow_discriminator_without_dead_definition_store(conn):
    tables = {r["name"] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    assert "workflow_definitions" not in tables
    cols = {r["name"] for r in conn.execute("PRAGMA table_info(tasks)")}
    assert "workflow_type" in cols


def test_standard_tasks_keep_existing_lifecycle_without_registered_policy(conn):
    parent = kb.create_task(conn, title="parent", assignee="worker")
    child = kb.create_task(conn, title="child", assignee="worker", parents=[parent])

    assert kb.get_task(conn, parent).workflow_type == "standard"
    assert kb.get_task(conn, child).status == "todo"
    assert kb.claim_task(conn, parent) is not None
    assert kb.complete_task(conn, parent, summary="done") is True
    assert kb.get_task(conn, child).status == "ready"


def test_unregistered_non_standard_workflow_fails_closed_on_create(conn):
    with pytest.raises(WorkflowPolicyError, match="UNREGISTERED_WORKFLOW"):
        kb.create_task(conn, title="custom", assignee="worker", workflow_type="missing_workflow")

    assert conn.execute("SELECT COUNT(*) AS n FROM tasks").fetchone()["n"] == 0


def test_registered_dummy_policy_hooks_create_link_claim_complete_unblock(conn):
    policy = DummyWorkflowPolicy()
    register_workflow_policy(policy)
    try:
        parent = kb.create_task(conn, title="parent", assignee="worker")
        task_id = kb.create_task(
            conn,
            title="dummy",
            assignee="worker",
            parents=[parent],
            workflow_type=policy.workflow_type,
        )
        task = kb.get_task(conn, task_id)
        assert task.workflow_type == policy.workflow_type
        assert task.status == "todo"
        assert any(call.startswith("create:dummy") for call in policy.calls)
        assert any(call.startswith(f"link:{parent}->{task_id}") for call in policy.calls)

        assert kb.claim_task(conn, parent) is not None
        assert kb.complete_task(conn, parent, summary="parent done") is True
        claimed = kb.claim_task(conn, task_id)
        assert claimed is not None
        assert kb.block_task(conn, task_id, reason="needs review") is True
        assert kb.unblock_task(conn, task_id) is True
        assert kb.claim_task(conn, task_id) is not None
        assert kb.complete_task(conn, task_id, summary="dummy done", metadata={"ok": True}) is True

        assert any(call == f"claim:{task_id}" for call in policy.calls)
        assert any(call == f"unblock:{task_id}" for call in policy.calls)
        assert any(call == f"complete:{task_id}" for call in policy.calls)
    finally:
        unregister_workflow_policy(policy.workflow_type)


def test_ready_legacy_non_standard_task_blocks_before_spawn_when_policy_missing(conn):
    now = 1
    conn.execute(
        """
        INSERT INTO tasks (id, title, assignee, status, priority, created_at, workflow_type)
        VALUES ('t_legacy_custom', 'legacy custom', 'worker', 'ready', 0, ?, 'missing_workflow')
        """,
        (now,),
    )
    conn.commit()

    assert kb.claim_task(conn, "t_legacy_custom") is None
    task = kb.get_task(conn, "t_legacy_custom")
    assert task.status == "blocked"
    events = [r["kind"] for r in conn.execute("SELECT kind FROM task_events WHERE task_id = ?", (task.id,))]
    assert "workflow_policy_blocked" in events


def test_registered_policy_rejection_isolated_to_workflow_task(conn):
    policy = DummyWorkflowPolicy(reject_create=True)
    register_workflow_policy(policy)
    try:
        with pytest.raises(WorkflowPolicyError, match="DUMMY_CREATE_REJECTED"):
            kb.create_task(conn, title="dummy", assignee="worker", workflow_type=policy.workflow_type)
        standard = kb.create_task(conn, title="standard", assignee="worker")
        assert kb.claim_task(conn, standard) is not None
    finally:
        unregister_workflow_policy(policy.workflow_type)


def test_adapter_miss_triggers_one_shot_plugin_discovery(conn, monkeypatch):
    """A lookup miss runs plugin discovery once so plugin-registered adapters
    are reachable from processes that never triggered discovery themselves."""
    from hermes_cli.workflows import policy as policy_mod
    import hermes_cli.plugins as plugins_mod

    monkeypatch.setattr(policy_mod, "_PLUGIN_DISCOVERY_RAN", False)
    calls = {"n": 0}

    def _fake_discover(force=False):
        calls["n"] += 1
        register_workflow_policy(DummyWorkflowPolicy())

    monkeypatch.setattr(plugins_mod, "discover_plugins", _fake_discover)
    try:
        task_id = kb.create_task(
            conn, title="via-plugin", assignee="worker", workflow_type="dummy_workflow"
        )
        assert calls["n"] == 1
        assert kb.get_task(conn, task_id).workflow_type == "dummy_workflow"
        # A second miss (unknown type) must NOT rediscover — one-shot per process
        with pytest.raises(WorkflowPolicyError, match="UNREGISTERED_WORKFLOW"):
            kb.create_task(conn, title="x", assignee="worker", workflow_type="still_missing")
        assert calls["n"] == 1
    finally:
        policy_mod.unregister_workflow_policy("dummy_workflow")
