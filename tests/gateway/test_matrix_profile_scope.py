"""Regression tests for Matrix profile-scoped multiplex configuration."""

from gateway.config import PlatformConfig
from plugins.platforms.matrix.adapter import MatrixAdapter, _apply_yaml_config, _is_connected


def test_matrix_yaml_credentials_seed_profile_scoped_extra(monkeypatch):
    monkeypatch.setenv("MATRIX_ACCESS_TOKEN", "default-token")
    monkeypatch.setenv("MATRIX_HOMESERVER", "https://default.example")

    seeded = _apply_yaml_config(
        {},
        {
            "homeserver": "https://profile.example/",
            "access_token": "profile-token",
            "user_id": "@bot:profile.example",
        },
    )

    assert seeded == {
        "homeserver": "https://profile.example",
        "access_token": "profile-token",
        "user_id": "@bot:profile.example",
        "_matrix_profile_scoped": True,
    }


def test_matrix_profile_scoped_adapter_does_not_fallback_to_process_env(monkeypatch):
    monkeypatch.setenv("MATRIX_ACCESS_TOKEN", "default-token")
    monkeypatch.setenv("MATRIX_HOMESERVER", "https://default.example")
    monkeypatch.setenv("MATRIX_USER_ID", "@default:example")
    monkeypatch.setenv("MATRIX_PASSWORD", "default-password")
    monkeypatch.setenv("MATRIX_DEVICE_ID", "DEFAULTDEVICE")

    adapter = MatrixAdapter(
        PlatformConfig(
            enabled=True,
            extra={
                "homeserver": "https://profile.example",
                "access_token": "profile-token",
                "_matrix_profile_scoped": True,
            },
        )
    )

    assert adapter._homeserver == "https://profile.example"
    assert adapter._access_token == "profile-token"
    assert adapter._user_id == ""
    assert adapter._password == ""
    assert adapter._device_id == ""


def test_matrix_profile_scoped_is_connected_does_not_inherit_env(monkeypatch):
    monkeypatch.setenv("MATRIX_ACCESS_TOKEN", "default-token")
    monkeypatch.setenv("MATRIX_HOMESERVER", "https://default.example")

    assert not _is_connected(
        PlatformConfig(
            enabled=True,
            extra={"homeserver": "https://profile.example", "_matrix_profile_scoped": True},
        )
    )
    assert _is_connected(
        PlatformConfig(
            enabled=True,
            extra={
                "homeserver": "https://profile.example",
                "access_token": "profile-token",
                "_matrix_profile_scoped": True,
            },
        )
    )

def test_matrix_yaml_profile_scoped_authz_routing_extra_prevents_order_leak(monkeypatch):
    """Two profile configs loaded in one process must not share Matrix authz/routing."""
    monkeypatch.setenv("MATRIX_ALLOWED_USERS", "@env:example")
    monkeypatch.setenv("MATRIX_ALLOWED_ROOMS", "!env:example")
    monkeypatch.setenv("MATRIX_REQUIRE_MENTION", "true")
    monkeypatch.setenv("MATRIX_FREE_RESPONSE_ROOMS", "!env-free:example")
    monkeypatch.setenv("MATRIX_THREAD_REQUIRE_MENTION", "true")
    monkeypatch.setenv("MATRIX_AUTO_THREAD", "false")
    monkeypatch.setenv("MATRIX_DM_AUTO_THREAD", "true")
    monkeypatch.setenv("MATRIX_DM_MENTION_THREADS", "true")
    monkeypatch.setenv("MATRIX_SESSION_SCOPE", "room")
    monkeypatch.setenv("MATRIX_PROCESS_NOTICES", "true")
    monkeypatch.setenv("MATRIX_IGNORE_USER_PATTERNS", "@envbot:.*")

    first_extra = _apply_yaml_config(
        {},
        {
            "homeserver": "https://first.example",
            "access_token": "first-token",
            "allowed_users": ["@first:example"],
            "allowed_rooms": ["!first:example"],
            "require_mention": False,
            "free_response_rooms": ["!first-free:example"],
            "thread_require_mention": False,
            "auto_thread": True,
            "dm_auto_thread": False,
            "dm_mention_threads": False,
            "session_scope": "thread",
            "process_notices": False,
            "ignore_user_patterns": ["@firstbot:.*"],
        },
    )
    second_extra = _apply_yaml_config(
        {},
        {
            "homeserver": "https://second.example",
            "access_token": "second-token",
            "allowed_users": ["@second:example"],
            "allowed_rooms": ["!second:example"],
            "require_mention": True,
            "free_response_rooms": ["!second-free:example"],
            "thread_require_mention": True,
            "auto_thread": False,
            "dm_auto_thread": True,
            "dm_mention_threads": True,
            "session_scope": "room",
            "process_notices": True,
            "ignore_user_patterns": ["@secondbot:.*"],
        },
    )

    first = MatrixAdapter(PlatformConfig(enabled=True, extra=first_extra))
    second = MatrixAdapter(PlatformConfig(enabled=True, extra=second_extra))

    assert first._allowed_user_ids == {"@first:example"}
    assert first._allowed_rooms == {"!first:example"}
    assert first._allowed_room_ids == {"!first:example"}
    assert first._require_mention is False
    assert first._free_rooms == {"!first-free:example"}
    assert first._thread_require_mention is False
    assert first._auto_thread is True
    assert first._dm_auto_thread is False
    assert first._dm_mention_threads is False
    assert first._matrix_session_scope == "thread"
    assert first._process_notices is False
    assert [p.pattern for p in first._ignored_user_patterns] == ["@firstbot:.*"]

    assert second._allowed_user_ids == {"@second:example"}
    assert second._allowed_rooms == {"!second:example"}
    assert second._allowed_room_ids == {"!second:example"}
    assert second._require_mention is True
    assert second._free_rooms == {"!second-free:example"}
    assert second._thread_require_mention is True
    assert second._auto_thread is False
    assert second._dm_auto_thread is True
    assert second._dm_mention_threads is True
    assert second._matrix_session_scope == "room"
    assert second._process_notices is True
    assert [p.pattern for p in second._ignored_user_patterns] == ["@secondbot:.*"]


def test_matrix_profile_scoped_missing_authz_routing_does_not_inherit_env(monkeypatch):
    monkeypatch.setenv("MATRIX_ALLOWED_USERS", "@env:example")
    monkeypatch.setenv("MATRIX_ALLOWED_ROOMS", "!env:example")
    monkeypatch.setenv("MATRIX_FREE_RESPONSE_ROOMS", "!env-free:example")
    monkeypatch.setenv("MATRIX_THREAD_REQUIRE_MENTION", "true")
    monkeypatch.setenv("MATRIX_AUTO_THREAD", "false")
    monkeypatch.setenv("MATRIX_DM_AUTO_THREAD", "true")
    monkeypatch.setenv("MATRIX_DM_MENTION_THREADS", "true")
    monkeypatch.setenv("MATRIX_SESSION_SCOPE", "room")
    monkeypatch.setenv("MATRIX_PROCESS_NOTICES", "true")
    monkeypatch.setenv("MATRIX_IGNORE_USER_PATTERNS", "@envbot:.*")

    adapter = MatrixAdapter(
        PlatformConfig(
            enabled=True,
            extra={
                "homeserver": "https://profile.example",
                "access_token": "profile-token",
                "_matrix_profile_scoped": True,
            },
        )
    )

    assert adapter._allowed_user_ids == set()
    assert adapter._allowed_rooms == set()
    assert adapter._allowed_room_ids == set()
    assert adapter._free_rooms == set()
    assert adapter._thread_require_mention is False
    assert adapter._auto_thread is True
    assert adapter._dm_auto_thread is False
    assert adapter._dm_mention_threads is False
    assert adapter._matrix_session_scope == "auto"
    assert adapter._process_notices is False
    assert adapter._ignored_user_patterns == []
