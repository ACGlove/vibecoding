"""配置模型、环境变量读取与启动前校验。

功能简介：
- Settings 用 pydantic 描述全部运行配置及默认值；
- load_settings 按「进程环境 > .env > 默认值」读取，命令行覆盖最后生效；
- validate_settings 一次性汇总 PRELOAD 门禁问题，抛 ConfigError 交给 main；
- ConfigError 携带所有问题，main 打印后以退出码 10 结束。

对外接口：
- ConfigError(problems)
- Settings
- load_settings(repo, *, env_file=None, auto_yes=False, no_input=False,
  publish=None, max_steps=None, log_level=None) -> Settings
- validate_settings(settings, *, require_llm=True) -> None
- DEFAULT_API_URL / DEFAULT_MODEL / PROJECT_ROOT
- default_skills_dirs(repo)
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from pydantic import BaseModel, Field

DEFAULT_MODEL = "deepseek-v4.1"
DEFAULT_API_URL = "https://api.github.com"
PROJECT_ROOT = Path(__file__).resolve().parents[1]


def default_skills_dirs(repo: str | Path) -> list[str]:
    """技能扫描顺序：内置 -> 用户 -> 目标仓库；后者覆盖前者。"""
    return [
        str(PROJECT_ROOT / "skills"),
        str(Path.home() / ".agent-vibecoding" / "skills"),
        str(Path(repo).expanduser().resolve() / ".agent" / "skills"),
    ]


class ConfigError(Exception):
    """配置问题集合，main 捕获后打印并以退出码 10 结束。"""

    def __init__(self, problems: list[str]) -> None:
        self.problems = problems
        super().__init__("; ".join(problems))


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None or raw == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on", "y"}


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or raw == "":
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise ConfigError([f"{name} 必须是整数，当前值：{raw!r}"]) from exc


def _env_float(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw is None or raw == "":
        return default
    try:
        return float(raw)
    except ValueError as exc:
        raise ConfigError([f"{name} 必须是数字，当前值：{raw!r}"]) from exc


def _env_list(name: str) -> list[str]:
    raw = os.getenv(name, "")
    return [item.strip() for item in raw.split(os.pathsep) if item.strip()]


class Settings(BaseModel):
    repo: Path
    openai_api_key: str = ""
    openai_base_url: str | None = None
    openai_model: str = DEFAULT_MODEL
    temperature: float = 0.2
    max_steps_per_phase: int = 40
    max_tokens_total: int = 1_000_000
    test_command: str | None = None
    shell_timeout: int = 300
    skills_dirs: list[str] = Field(default_factory=list)
    mcp_config: str | None = None
    log_level: str = "info"
    log_keep_runs: int = 20
    publish: bool = True
    github_token: str | None = None
    github_owner: str | None = None
    github_repo: str | None = None
    github_api_url: str = DEFAULT_API_URL
    git_remote_url: str | None = None
    github_private: bool = True
    auto_yes: bool = False
    no_input: bool = False

    @property
    def agent_dir(self) -> Path:
        return self.repo / ".agent"

    @property
    def log_dir(self) -> Path:
        return self.agent_dir / "logs"


def load_settings(
    repo: str | Path,
    *,
    env_file: str | Path | None = None,
    auto_yes: bool = False,
    no_input: bool = False,
    publish: bool | None = None,
    max_steps: int | None = None,
    log_level: str | None = None,
) -> Settings:
    """读取 .env / 环境变量，命令行参数优先。

    override=False 保证已存在的进程环境变量优先于 .env，
    这样 CI 或临时 `OPENAI_API_KEY=... python -m src.main` 不会被文件覆盖。
    命令行开关（auto_yes / no_input / publish / max_steps / log_level）
    统一在构造 Settings 前最后覆盖，避免优先级散落在各处。
    """
    if env_file is not None:
        load_dotenv(env_file, override=False)
    else:
        # 先找目标仓库的 .env，再退回当前目录（agent 自身安装目录）。
        # 目标仓库优先，避免 agent 的全局配置意外覆盖被处理项目的配置。
        for candidate in (Path(repo).expanduser() / ".env", Path.cwd() / ".env"):
            if candidate.is_file():
                load_dotenv(candidate, override=False)
                break
        else:
            load_dotenv(override=False)

    # 所有配置集中在这里解析：数字/布尔解析失败抛 ConfigError，
    # 由 main 统一转成退出码 10，而不是让程序带着半截配置继续跑。
    repo_path = Path(repo).expanduser().resolve()
    data: dict[str, Any] = {
        "repo": repo_path,
        "openai_api_key": os.getenv("OPENAI_API_KEY", ""),
        "openai_base_url": os.getenv("OPENAI_BASE_URL") or None,
        "openai_model": os.getenv("OPENAI_MODEL") or DEFAULT_MODEL,
        "temperature": _env_float("AGENT_TEMPERATURE", 0.2),
        "max_steps_per_phase": _env_int("MAX_STEPS_PER_PHASE", 40),
        "max_tokens_total": _env_int("MAX_TOKENS_TOTAL", 1_000_000),
        "test_command": os.getenv("TEST_COMMAND") or None,
        "shell_timeout": _env_int("SHELL_TIMEOUT", 300),
        "skills_dirs": _env_list("SKILLS_DIRS") or default_skills_dirs(repo_path),
        "mcp_config": os.getenv("MCP_CONFIG") or None,
        "log_level": (os.getenv("LOG_LEVEL") or "info").lower(),
        "log_keep_runs": _env_int("LOG_KEEP_RUNS", 20),
        "publish": _env_bool("PUBLISH", True),
        "github_token": os.getenv("GITHUB_TOKEN") or None,
        "github_owner": os.getenv("GITHUB_OWNER") or None,
        "github_repo": os.getenv("GITHUB_REPO") or None,
        "github_api_url": os.getenv("GITHUB_API_URL") or DEFAULT_API_URL,
        "git_remote_url": os.getenv("GIT_REMOTE_URL") or None,
        "github_private": _env_bool("GITHUB_PRIVATE", True),
    }

    if auto_yes:
        data["auto_yes"] = True
    if no_input:
        data["no_input"] = True
    if publish is not None:
        data["publish"] = publish
    if max_steps is not None:
        if max_steps < 1:
            raise ConfigError(["--max-steps 必须 >= 1"])
        data["max_steps_per_phase"] = max_steps
    if log_level is not None:
        data["log_level"] = log_level.lower()

    return Settings(**data)


def _git_config(key: str, repo: Path) -> str | None:
    """读取 git 身份配置；git 不存在或未配置时返回 None（由调用方汇总报错）。"""
    git = shutil.which("git")
    if git is None:
        return None
    try:
        result = subprocess.run(
            [git, "config", "--get", key],
            cwd=repo,
            capture_output=True,
            text=True,
            timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    value = result.stdout.strip()
    return value or None


def validate_settings(settings: Settings, *, require_llm: bool = True) -> None:
    """PRELOAD 门禁：任何问题都汇总成 ConfigError（退出码 10）。

    刻意不在第一个错误就退出：一次把所有缺失项列给用户，
    避免「改一个、再跑一次、又报下一个」的往返。
    发布配置按 D-15 硬性要求，缺失时不做任何推导。
    """
    problems: list[str] = []

    if not settings.repo.is_dir():
        problems.append(f"目标目录不存在或不是目录：{settings.repo}")
    if require_llm and not settings.openai_api_key:
        problems.append("缺少 OPENAI_API_KEY（请在 .env 中配置）")
    if settings.max_tokens_total < 1:
        problems.append("MAX_TOKENS_TOTAL 必须 >= 1")
    if settings.shell_timeout < 1:
        problems.append("SHELL_TIMEOUT 必须 >= 1")

    if settings.publish:
        if not settings.github_token:
            problems.append("PUBLISH=true 时缺少 GITHUB_TOKEN")
        if not settings.github_owner:
            problems.append("PUBLISH=true 时缺少 GITHUB_OWNER")
        if not settings.github_repo:
            problems.append("PUBLISH=true 时缺少 GITHUB_REPO（不自动推导）")

    if settings.repo.is_dir():
        if _git_config("user.name", settings.repo) is None:
            problems.append("git 缺少 user.name（请先配置 git config --global user.name）")
        if _git_config("user.email", settings.repo) is None:
            problems.append("git 缺少 user.email（请先配置 git config --global user.email）")

    if problems:
        raise ConfigError(problems)


__all__ = [
    "ConfigError",
    "DEFAULT_API_URL",
    "PROJECT_ROOT",
    "default_skills_dirs",
    "DEFAULT_MODEL",
    "Settings",
    "load_settings",
    "validate_settings",
]
