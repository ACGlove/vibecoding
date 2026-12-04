"""路径沙箱：仓库内直接放行，仓库外必须人工确认（异步）。

对外接口：
- PathGuard(root, confirmer=None).resolve(raw, write=False) -> Path（async，越界时 await 确认）
- PathGuard.contains(path) -> bool / PathGuard.relative(path) -> str（同步纯计算）
- SandboxError
"""

from __future__ import annotations

from pathlib import Path

from src.confirm import Confirmer


class SandboxError(Exception):
    """路径越界且用户未批准。"""


class PathGuard:
    def __init__(self, root: str | Path, confirmer: Confirmer | None = None) -> None:
        self.root = Path(root).expanduser().resolve()
        self.confirmer = confirmer

    def contains(self, path: str | Path) -> bool:
        # resolve() 会展开 .. 和符号链接，防止用 a/../../x 或软链绕过沙箱。
        candidate = Path(path).resolve()
        return candidate == self.root or self.root in candidate.parents

    async def resolve(self, raw: str | Path, *, write: bool = False) -> Path:
        """解析绝对/相对路径；越界时询问，拒绝则抛 SandboxError。

        相对路径一律以仓库根为基准（而不是进程 cwd），
        否则 agent 在子目录里执行时行为会随 cwd 漂移。
        """
        raw_path = Path(raw).expanduser()
        candidate = raw_path if raw_path.is_absolute() else self.root / raw_path
        candidate = candidate.resolve()
        if self.contains(candidate):
            return candidate

        action = f"{'写入' if write else '读取'}仓库外路径"
        approved = False
        if self.confirmer is not None:
            # 确认接口是协程：等待用户输入期间不阻塞事件循环（提示放线程池）。
            approved = await self.confirmer.confirm(
                action,
                detail=str(candidate),
                risk="该路径不在目标仓库内，可能读写仓库外文件",
            )
        if not approved:
            raise SandboxError(f"路径不在仓库内，操作已拒绝：{candidate}")
        return candidate

    def relative(self, path: str | Path) -> str:
        try:
            return str(Path(path).resolve().relative_to(self.root))
        except ValueError:
            return str(path)


__all__ = ["PathGuard", "SandboxError"]