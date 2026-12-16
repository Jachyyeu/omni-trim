"""Start the installed MCP server in a temporary project and exercise all tools."""

import asyncio
import json
import subprocess
import tempfile
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def run():
    manifest = Path(__file__).resolve().parents[1] / "plugins/omni-trim/.mcp.json"
    cfg = json.loads(manifest.read_text(encoding="utf-8"))["mcpServers"]["omni-trim"]
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp)
        (path / "sample.json").write_text('{"error":"retry later"}')
        for args in (["init", "-q"], ["add", "sample.json"]):
            subprocess.run(["git", *args], check=True, cwd=temp)
        cfg["env"].update(HOME=temp, USERPROFILE=temp)
        async with (
            stdio_client(StdioServerParameters(**cfg, cwd=temp)) as (read, write),
            ClientSession(read, write) as session,
        ):
            await session.initialize()
            tests = {
                "focus": dict(path="sample.json", query="retry"),
                "stats": {},
                "terminal": dict(path="sample.json"),
                "repository": dict(query="retry"),
                "changes": dict(query="retry", staged=True),
                "json_focus": dict(path="sample.json", query="retry"),
            }
            assert set(t.name for t in (await session.list_tools()).tools) == set(tests)
            for name, args in tests.items():
                res = await session.call_tool(name, args)
                assert (
                    not res.isError
                    and ("cache hits" if name == "stats" else "retry later") in res.content[0].text
                ), (name, res)
                print(name, "OK")


asyncio.run(run())
