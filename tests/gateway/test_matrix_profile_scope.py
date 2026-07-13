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
