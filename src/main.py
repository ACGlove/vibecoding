"""命令行入口。M1 只跑 PRELOAD：配置校验 → 日志 → 状态/会话快照落盘。

对外接口：
- build_parser() -> argparse.ArgumentParser
- run_async(argv=None) -> int（async，真正的流程）
- main(argv=None) -> int（0 成功 / 10 配置错误 / 130 中断）

异步边界：入口用 asyncio.run 驱动；PRELOAD 目前只有同步的配置/状态落盘，
面向 M2 的阶段循环会直接 await AgentLoop.run。
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

from src.config import ConfigError, load_settings, validate_settings
from src.log import configure_logging
from src.memory.session import SessionMemory
from src.memory.state import RunState, new_run_id, state_path
from src.primitives import load as load_primitives

EXIT_OK = 0
EXIT_CONFIG = 10
EXIT_INTERRUPTED = 130


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="agent-vibecoding",
        description="轻量 coding agent：写码 → 测试 → review → 重构 → 人工审核 → 提交 → 发布",
    )
    parser.add_argument("--repo", default=".", help="目标仓库路径（默认当前目录）")
    parser.add_argument("--task", help="任务描述；省略时从标准输入读取")
    parser.add_argument("--no-publish", action="store_true", help="本次不发布到 GitHub")
    parser.add_argument("--resume", action="store_true", help="从 .agent/state.json 恢复")
    parser.add_argument("--max-steps", type=int, help="单阶段最大步数，覆盖 MAX_STEPS_PER_PHASE")
    parser.add_argument("--log-level", help="日志级别：debug/info/warn/error")
    parser.add_argument("--no-input", action="store_true", help="非交互：所有确认一律拒绝")
    parser.add_argument("--yes", action="store_true", help="自动批准所有确认（含审核门），谨慎使用")
    return parser


def _resolve_task(args: argparse.Namespace, resumed: RunState | None) -> str:
    """任务来源优先级：--task > 管道 stdin > 上次状态（resume）。"""
    if args.task:
        return args.task.strip()
    if not sys.stdin.isatty():
        piped = sys.stdin.read().strip()
        if piped:
            return piped
    if resumed is not None:
        return resumed.task
    return ""


async def run_async(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    repo = Path(args.repo).expanduser()

    # 先过 PRELOAD 配置门禁：配置不完整就不写日志/状态，避免留下半截运行记录。
    try:
        settings = load_settings(
            repo,
            auto_yes=args.yes,
            no_input=args.no_input,
            publish=False if args.no_publish else None,
            max_steps=args.max_steps,
            log_level=args.log_level,
        )
        validate_settings(settings)
    except ConfigError as exc:
        print("配置错误：", file=sys.stderr)
        for problem in exc.problems:
            print(f"  - {problem}", file=sys.stderr)
        return EXIT_CONFIG

    run_id = new_run_id()
    state_file = state_path(settings.repo)
    resumed: RunState | None = None
    if args.resume and state_file.is_file():
        # state.json 损坏（手改/中断写坏）时退化为全新运行，而不是直接崩溃。
        try:
            resumed = RunState.load(state_file)
        except (OSError, ValueError):
            resumed = None

    task = _resolve_task(args, resumed)
    if not task and not args.resume:
        print("缺少任务描述：请用 --task 或通过标准输入提供", file=sys.stderr)
        return EXIT_CONFIG

    logger = configure_logging(
        settings.log_dir,
        run_id,
        keep_runs=settings.log_keep_runs,
        console=True,
    )
    # 所有阶段共享同一个 run 日志；finally 保证异常/中断时日志句柄也会关闭。
    primitives = None
    try:
        logger.event(
            "run_start",
            phase="PRELOAD",
            data={
                "repo": str(settings.repo),
                "model": settings.openai_model,
                "publish": settings.publish,
                "resume": bool(resumed),
                "run_id": run_id,
            },
        )
        if resumed is not None:
            state = resumed
            state.status = "running"
            state.phase = "PRELOAD"
            logger.event("resume", phase="PRELOAD", data={"from_phase": resumed.phase})
        else:
            state = RunState(run_id=run_id, repo=str(settings.repo), task=task)
        state.task = task or state.task
        state.save(state_file)
        logger.event(
            "state_saved",
            phase="PRELOAD",
            data={"path": ".agent/state.json", "phase": state.phase},
        )

        # L1 会话记忆：resume 时恢复上次对话，新运行则从空历史开始（L2 状态在上面）。
        session_file = settings.agent_dir / "session.json"
        if resumed is not None:
            memory = SessionMemory.load_or_new(session_file, run_id=state.run_id)
            logger.event(
                "session_loaded",
                phase="PRELOAD",
                data={"path": ".agent/session.json", **memory.summary()},
            )
        else:
            memory = SessionMemory(session_file, run_id=run_id)
        memory.save()
        logger.event(
            "session_saved",
            phase="PRELOAD",
            data={"path": ".agent/session.json", **memory.summary()},
        )

        # 前置层：技能目录 + MCP 工具；失败只告警，不阻断 M1 骨架启动。
        try:
            primitives = await load_primitives(settings)
        except Exception as exc:  # 前置层是可选能力，任何异常都不应拖垮主流程
            logger.event(
                "primitive_load_failed",
                phase="PRELOAD",
                level="warn",
                data={"error": f"{type(exc).__name__}: {exc}"},
            )
        if primitives is not None:
            for warning in primitives.warnings:
                logger.event(
                    "primitive_warning", phase="PRELOAD", level="warn", data={"message": warning}
                )
            logger.event(
                "primitives_loaded",
                phase="PRELOAD",
                data={
                    "tools": len(primitives.tools),
                    "skills": len(primitives.skills.skills),
                    "mcp_tools": len(primitives.mcp.tools()),
                },
            )
        skills_note = f"（技能 {len(primitives.skills.skills)} 项）" if primitives else ""
        print(
            f"M1 骨架就绪：run_id={state.run_id}\n"
            f"  仓库   {settings.repo}\n"
            f"  模型   {settings.openai_model}\n"
            f"  发布   {'开启' if settings.publish else '关闭'}\n"
            f"  日志   {logger.log_path}\n"
            f"  状态   {state_file}\n"
            f"  会话   {session_file}\n"
            f"  前置   {len(primitives.tools) if primitives else 0} 个工具{skills_note}"
        )
        return EXIT_OK
    except KeyboardInterrupt:
        logger.event("interrupted", phase="PRELOAD", level="warn")
        print("\n已中断", file=sys.stderr)
        return EXIT_INTERRUPTED
    finally:
        if primitives is not None:
            await primitives.close()
        logger.close()


def main(argv: list[str] | None = None) -> int:
    """同步入口：Ctrl-C 在 asyncio.run 退出后统一映射为 130。"""
    try:
        return asyncio.run(run_async(argv))
    except KeyboardInterrupt:
        print("\n已中断", file=sys.stderr)
        return EXIT_INTERRUPTED


if __name__ == "__main__":
    raise SystemExit(main())
