"""One-command local installation. No model or service installation is required."""

import argparse
import json
import os
import shutil
import subprocess
import sys
import venv
from pathlib import Path

root = Path(__file__).resolve().parent
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--backend", choices=["lite", "ollama", "omniroute"], default="lite")
parser.add_argument("--port", type=int)
parser.add_argument("--model", default="qwen2.5:1.5b")
parser.add_argument(
    "--systemd",
    action="store_true",
    help="Start an existing omni-trim-gateway user service on demand",
)
parser.add_argument("--client", choices=["auto", "codex", "stdio"], default="auto")
args = parser.parse_args()
if sys.version_info < (3, 11):
    parser.error("Use Python 3.11 or newer")
if args.systemd and (args.backend != "omniroute" or not sys.platform.startswith("linux")):
    parser.error("--systemd needs Linux and --backend omniroute")
if args.port is not None and not 1 <= args.port <= 65535:
    parser.error("Invalid port")
codex = shutil.which("codex")
if args.client == "codex" and not codex:
    parser.error("Codex CLI not found")
env = root / ".venv"
python = env / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
if not python.exists():
    venv.create(env, with_pip=True)
run = subprocess.check_call
if shutil.which("uv"):
    run(["uv", "pip", "install", "--python", str(python), "-r", str(root / "requirements.txt")])
else:
    run([str(python), "-m", "pip", "install", "-r", str(root / "requirements.txt")])
plugin = root / "plugins/omni-trim"
settings = {"OMNI_TRIM_BACKEND": args.backend, "OMNI_TRIM_MODEL": args.model}
if args.port:
    settings["OMNI_TRIM_PORT"] = str(args.port)
if args.systemd:
    settings["OMNI_TRIM_SYSTEMD"] = "1"
server = {"command": str(python), "args": ["-I", str(plugin / "server.py")], "env": settings}
manifest = json.dumps({"mcpServers": {"omni-trim": server}}, indent=2)
(plugin / ".mcp.json").write_text(manifest + "\n", encoding="utf-8")
if codex and args.client != "stdio":
    run([codex, "plugin", "marketplace", "add", str(root)])
    run([codex, "plugin", "add", "omni-trim@omni-trim-local"])
    print("Start a fresh Codex thread. Keep this folder in place.")
else:
    print("Merge this entry into your client's stdio configuration:")
    print(manifest)
