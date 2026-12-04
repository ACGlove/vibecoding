"""文件工具：read_file / write_file / edit_file / list_dir / grep（异步）。

对外接口（全部为协程，供 ToolRegistry 统一 await）：
- FileTools(guard).read_file(path, offset=1, limit=400) -> str
- FileTools(guard).write_file(path, content) -> str
- FileTools(guard).edit_file(path, old_string, new_string) -> str
- FileTools(guard).list_dir(path=".", depth=2) -> str
- FileTools(guard).grep(pattern, include="*.py", max_results=100) -> str
- ToolError

设计：对外是协程，内部把磁盘扫描/大文件读取丢进线程池（asyncio.to_thread），
事件循环在文件 IO 期间仍可处理其他协程；确认等交互同理。
"""

from __future__ import annotations

import asyncio
import fnmatch
import os
import re
from pathlib import Path

from src.tool.paths import PathGuard

# 搜索/列目录时跳过的重型目录：依赖、缓存、VCS。
# 不跳过的后果是 grep .venv 会把 token 和耗时都烧光。
SKIP_DIRS = {
    ".git",
    ".agent",
    ".venv",
    "venv",
    "__pycache__",
    "node_modules",
    "dist",
    "build",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
}
MAX_FILE_BYTES = 2 * 1024 * 1024
MAX_GREP_RESULTS = 200


class ToolError(Exception):
    pass


class FileTools:
    def __init__(self, guard: PathGuard) -> None:
        self.guard = guard

    async def _file(self, path: str, *, write: bool = False) -> Path:
        # 先过沙箱：越界时在这里触发确认，拒绝会抛 SandboxError 并由注册表转成错误文本。
        resolved = await self.guard.resolve(path, write=write)
        if resolved.exists() and resolved.is_dir():
            raise ToolError(f"这是一个目录，不是文件：{self.guard.relative(resolved)}")
        return resolved

    # ---- 对外协程接口 -------------------------------------------------

    async def read_file(self, path: str, offset: int = 1, limit: int = 400) -> str:
        target = await self._file(path)
        return await asyncio.to_thread(self._read_sync, target, offset, limit)

    async def write_file(self, path: str, content: str) -> str:
        target = await self._file(path, write=True)
        return await asyncio.to_thread(self._write_sync, target, content)

    async def edit_file(self, path: str, old_string: str, new_string: str) -> str:
        target = await self._file(path, write=True)
        return await asyncio.to_thread(self._edit_sync, target, old_string, new_string)

    async def list_dir(self, path: str = ".", depth: int = 2) -> str:
        root = await self.guard.resolve(path)
        return await asyncio.to_thread(self._list_sync, root, depth)

    async def grep(self, pattern: str, include: str = "*.py", max_results: int = 100) -> str:
        try:
            regex = re.compile(pattern)
        except re.error as exc:
            raise ToolError(f"正则无效：{exc}") from exc
        limit = max(1, min(max_results, MAX_GREP_RESULTS))
        return await asyncio.to_thread(self._grep_sync, regex, include, limit)

    # ---- 线程池里的同步实现（不在事件循环中直接跑） --------------------

    def _read_sync(self, target: Path, offset: int, limit: int) -> str:
        if not target.exists():
            raise ToolError(f"文件不存在：{self.guard.relative(target)}")
        if target.stat().st_size > MAX_FILE_BYTES:
            raise ToolError(f"文件过大（>{MAX_FILE_BYTES // 1024 // 1024}MB）：{self.guard.relative(target)}")
        text = target.read_text(encoding="utf-8", errors="replace")
        lines = text.splitlines()
        start = max(1, offset)
        end = min(len(lines), start - 1 + max(1, limit))
        body = "\n".join(f"{number:>5} | {lines[number - 1]}" for number in range(start, end + 1))
        header = f"# {self.guard.relative(target)} ({start}-{end}/{len(lines)} 行)"
        return f"{header}\n{body}"

    def _write_sync(self, target: Path, content: str) -> str:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        return f"已写入 {self.guard.relative(target)}（{len(content)} 字符）"

    def _edit_sync(self, target: Path, old_string: str, new_string: str) -> str:
        if not target.exists():
            raise ToolError(f"文件不存在：{self.guard.relative(target)}")
        if not old_string:
            raise ToolError("old_string 不能为空")
        text = target.read_text(encoding="utf-8")
        count = text.count(old_string)
        # 要求唯一匹配：多处命中时模型很可能改错位置，宁可报错让它补充上下文。
        if count == 0:
            raise ToolError("未找到 old_string，请先 read_file 确认原文")
        if count > 1:
            raise ToolError(f"old_string 出现 {count} 次，请提供更多上下文使其唯一")
        target.write_text(text.replace(old_string, new_string, 1), encoding="utf-8")
        return f"已修改 {self.guard.relative(target)}"

    def _list_sync(self, root: Path, depth: int) -> str:
        if not root.is_dir():
            raise ToolError(f"不是目录：{self.guard.relative(root)}")
        max_depth = max(1, min(depth, 5))
        lines: list[str] = []
        base_depth = len(root.parts)
        for current, dirs, files in os.walk(root):
            dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
            current_path = Path(current)
            level = len(current_path.parts) - base_depth
            if level >= max_depth:
                dirs[:] = []
                continue
            prefix = "  " * level
            if current_path != root:
                lines.append(f"{prefix}{current_path.name}/")
            for name in sorted(files):
                lines.append(f"{prefix}  {name}")
            if len(lines) > 1000:
                lines.append("...（条目过多，已截断）")
                return "\n".join(lines)
        return "\n".join(lines) if lines else "（空目录）"

    def _grep_sync(self, regex: re.Pattern[str], include: str, limit: int) -> str:
        root = self.guard.root
        hits: list[str] = []
        for current, dirs, files in os.walk(root):
            dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
            for name in sorted(files):
                if include and not fnmatch.fnmatch(name, include):
                    continue
                file_path = Path(current) / name
                try:
                    if file_path.stat().st_size > MAX_FILE_BYTES:
                        continue
                    text = file_path.read_text(encoding="utf-8", errors="ignore")
                except OSError:
                    continue
                for number, line in enumerate(text.splitlines(), start=1):
                    if regex.search(line):
                        # 单行最多 300 字符：避免 minified 文件把一次 grep 撑爆上下文。
                        hits.append(f"{self.guard.relative(file_path)}:{number}:{line[:300]}")
                        if len(hits) >= limit:
                            hits.append(f"...（命中超过 {limit} 条，已截断）")
                            return "\n".join(hits)
        return "\n".join(hits) if hits else "（无匹配）"


__all__ = ["FileTools", "ToolError"]