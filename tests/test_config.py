import os
from pathlib import Path

import pytest

from src.config import (
    DEFAULT_MODEL,
    ConfigError,
    Settings,
    default_skills_dirs,
    load_settings,
    validate_settings,
)

ENV_KEYS = [
    "OPENAI_API_KEY",
    "OPENAI_BASE_URL",
    "OPENAI_MODEL",
    "AGENT_TEMPERATURE",
    "MAX_STEPS_PER_PHASE",
    "MAX_TOKENS_TOTAL",
    "TEST_COMMAND",
    "SHELL_TIMEOUT",
    "SKILLS_DIRS",
    "MCP_CONFIG",
    "LOG_LEVEL",
    "LOG_KEEP_RUNS",
    "PUBLISH",
    "GITHUB_TOKEN",
    "GITHUB_OWNER",
    "GITHUB_REPO",
    "GITHUB_API_URL",
    "GIT_REMOTE_URL",
    "GITHUB_PRIVATE",
]


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    for key in ENV_KEYS:
        monkeypatch.delenv(key, raising=False)


def _load(tmp_path, **kwargs):
    return load_settings(tmp_path, env_file=tmp_path / "missing.env", **kwargs)


def test_load_settings_defaults(tmp_path):
    settings = _load(tmp_path)

    assert settings.repo == Path(tmp_path).resolve()
    assert settings.openai_model == DEFAULT_MODEL
    assert settings.temperature == 0.2
    assert settings.max_steps_per_phase == 40
    assert settings.max_tokens_total == 1_000_000
    assert settings.publish is True
    assert settings.auto_yes is False
    assert settings.skills_dirs == default_skills_dirs(tmp_path)


def test_load_settings_reads_env(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENAI_MODEL", "deepseek-chat")
    monkeypatch.setenv("AGENT_TEMPERATURE", "0.7")
    monkeypatch.setenv("MAX_STEPS_PER_PHASE", "7")
    monkeypatch.setenv("MAX_TOKENS_TOTAL", "1234")
    monkeypatch.setenv("SKILLS_DIRS", os.pathsep.join(["skills", "extra"]))
    monkeypatch.setenv("PUBLISH", "false")
    monkeypatch.setenv("GITHUB_PRIVATE", "0")
    monkeypatch.setenv("LOG_LEVEL", "DEBUG")

    settings = _load(tmp_path)

    assert settings.openai_model == "deepseek-chat"
    assert settings.temperature == 0.7
    assert settings.max_steps_per_phase == 7
    assert settings.max_tokens_total == 1234
    assert settings.skills_dirs == ["skills", "extra"]
    assert settings.publish is False
    assert settings.github_private is False
    assert settings.log_level == "debug"


def test_load_settings_rejects_bad_int(tmp_path, monkeypatch):
    monkeypatch.setenv("MAX_TOKENS_TOTAL", "not-a-number")

    with pytest.raises(ConfigError, match="必须是整数"):
        _load(tmp_path)


def test_load_settings_applies_cli_overrides(tmp_path):
    settings = _load(
        tmp_path,
        auto_yes=True,
        no_input=True,
        publish=False,
        max_steps=3,
        log_level="WARN",
    )

    assert settings.auto_yes is True
    assert settings.no_input is True
    assert settings.publish is False
    assert settings.max_steps_per_phase == 3
    assert settings.log_level == "warn"


def test_validate_settings_collects_all_problems(tmp_path, monkeypatch):
    monkeypatch.setattr("src.config._git_config", lambda key, repo: "configured")

    with pytest.raises(ConfigError) as exc:
        validate_settings(Settings(repo=tmp_path, publish=True))

    problems = "\n".join(exc.value.problems)
    assert "OPENAI_API_KEY" in problems
    assert "GITHUB_TOKEN" in problems
    assert "GITHUB_OWNER" in problems
    assert "GITHUB_REPO" in problems


def test_validate_settings_passes_with_required_values(tmp_path, monkeypatch):
    monkeypatch.setattr("src.config._git_config", lambda key, repo: "configured")

    validate_settings(
        Settings(
            repo=tmp_path,
            openai_api_key="key",
            publish=False,
        )
    )
