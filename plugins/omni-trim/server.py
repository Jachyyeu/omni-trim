"""Omni Trim stdio server. Run with the project as the working directory."""

import ast
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Literal

from mcp.server.fastmcp import FastMCP

sys.path.insert(0, str(Path(__file__).resolve().parent))
import engine as e  # noqa: E402
import playbook  # noqa: E402

app = FastMCP("omni-trim")
Mode = Literal["auto", "search", "semantic"]


@app.tool()
def focus(path: str, query: str, mode: Mode = "auto", budget: int = 3000) -> str:
    """Find numbered excerpts in a project-relative UTF-8 file. Budget 400–12000 characters."""
    source = e.read(path)
    rules = Path(path + ".rules.json")
    if rules.exists() or rules.is_symlink():
        return playbook.answer(source, e.read(rules), query, mode, budget)
    return e.focus_text(source, query, mode, budget)


@app.tool()
def terminal(path: str, query: str = "error", budget: int = 3000) -> str:
    """Filter a saved terminal log, strip ANSI controls and group repeated events. Never runs commands."""
    return focus(path, query, "search", budget)


def flatten(obj, prefix="$"):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield from flatten(v, prefix + "[" + json.dumps(k, ensure_ascii=False) + "]")
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from flatten(v, f"{prefix}[{i}]")
    else:
        yield prefix + " = " + json.dumps(obj, ensure_ascii=False)


@app.tool()
def json_focus(path: str, query: str, budget: int = 3000) -> str:
    """Search flattened JSON paths and values. Numbers refer to flattened rows."""
    raw = e.read(path)
    if len(raw) > 1_000_000:
        raise ValueError("JSON limit is 1 MB")
    rows = []
    size = 0
    for row in flatten(json.loads(raw)):
        size += len(row) + 1
        if size > e.LIMIT:
            raise ValueError("Expanded JSON too large")
        rows.append(row)
    return e.focus_text("\n".join(rows), query, "search", budget)


def git(*args):
    cmd = [
        "git",
        "--no-pager",
        "-c",
        "core.fsmonitor=false",
        "-c",
        "diff.external=",
        "-c",
        "core.quotePath=false",
        *args,
    ]
    with subprocess.Popen(
        cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL
    ) as p:
        assert p.stdout
        data = p.stdout.read(e.LIMIT + 1)
        if len(data) > e.LIMIT:
            p.kill()
            raise ValueError("Git output exceeds 8 MB")
        if p.wait() != 0:
            raise ValueError("Run in a Git working tree")
    return data.decode("utf-8", errors="replace")


@app.tool()
def changes(query: str = "@@", staged: bool = False, budget: int = 3000) -> str:
    """Find changed lines in tracked Git files. Select staged or unstaged edits."""
    flags = ["--cached"] if staged else []
    diff = git(
        "diff",
        "--no-ext-diff",
        "--no-textconv",
        "--no-color",
        "--relative",
        "--unified=1",
        *flags,
        "--",
        ".",
    )
    rows = []
    name = ""
    for line in diff.splitlines():
        if line.startswith("diff --git "):
            name = ""
        if line.startswith("+++ b/") or line.startswith("--- a/"):
            name = line[6:]
        if (
            name
            and e.allowed(Path(name))
            and line.startswith(("+", "-", "@@"))
            and not line.startswith(("+++ ", "--- "))
        ):
            rows.append(f"{name} {line}")
    return e.focus_text("\n".join(rows), query, "search", budget)


def imports(source, path):
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError, RecursionError):
        return set()
    modules = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(x.name for x in node.names)
        if isinstance(node, ast.ImportFrom):
            base = list(path.parent.parts)
            if node.level:
                base = base[: max(0, len(base) - node.level + 1)]
            else:
                base = []
            if node.module:
                base.extend(node.module.split("."))
            modules.add(".".join(base))
            modules.update(".".join(base + [a.name]) for a in node.names)
    return {Path(*s.split(".")) for s in modules if s}


@app.tool()
def repository(query: str, budget: int = 4000) -> str:
    """Search tracked project files with line numbers and direct Python import hints. Reports scan limits."""
    if (
        not 400 <= budget <= 12000
        or not 1 <= len(query.strip()) <= 300
        or "[REDACTED]" in e.scrub(query)
    ):
        raise ValueError("Use a non-sensitive query and budget 400–12000")
    names = git("ls-files", "-z", "--", ".").split("\0")
    paths = [Path(name) for name in names if name and e.allowed(Path(name)) and name.isprintable()]
    known = set(paths)
    rows = []
    scanned = size = 0
    needle = query.casefold()
    for path in paths[:1500]:
        try:
            if path.stat().st_size > 500_000:
                continue
            source = e.read(path)
        except (OSError, ValueError):
            continue
        size += len(source)
        if size > 12_000_000:
            break
        scanned += 1
        matches = []
        for i, line in enumerate(e.scrub(source).splitlines(), 1):
            if needle in line.casefold():
                matches.append(f"{path}:{i} {e.clip(line, query, 280)}")
        if matches:
            rows.extend(e.spread(matches, 4))
            if path.suffix == ".py":
                deps = {
                    str(f)
                    for m in imports(source, path)
                    for f in (m.with_suffix(".py"), m / "__init__.py")
                    if f in known
                }
                if deps:
                    rows.append(f"{path} imports " + ", ".join(sorted(deps)[:8]))
    head = f"Partial scan: {scanned}/{len(paths)} eligible tracked files, up to 4 hits per file\n"
    return (head + e.scrub("\n".join(rows) or "No matches in scanned files."))[:budget]


@app.tool()
def stats() -> str:
    """Local dashboard for focus, JSON, terminal and diff calls. Token estimates are approximate."""
    return e.dashboard()


if __name__ == "__main__":
    if os.name == "posix":
        os.umask(0o077)
    app.run()
