# Omni Trim

**Find the evidence you need before sending a whole file to an AI assistant.** Omni Trim is a local MCP server and Codex plugin for long logs, code, Git diffs and JSON. Lite mode works without an API key, model download or GPU.

[Release notes](CHANGELOG.md) · [MIT license](LICENSE) · [Report an issue](https://github.com/Jachyyeu/omni-trim/issues)

## Install

Download and extract [v0.3.0](https://github.com/Jachyyeu/omni-trim/releases/tag/v0.3.0), or clone this repository. From its root, with Python 3.11+ and the Codex CLI on PATH, run

```sh
python3 install.py
```

On Windows use `py -3 install.py`. The installer creates a virtual environment, installs Python packages using uv or pip, generates a local MCP manifest, then registers the marketplace and plugin. Keep the installation folder in place. Start a fresh Codex thread in a trusted project. Git is needed for repository and diff tools.

Try asking **“Use Omni Trim to find TIMEOUT in build.log. Check whether each failure recovered.”** Confirm conclusions against the original. For a known error in a short file, a direct search may be quicker.

### Other clients

Run `python3 install.py --client stdio` to print the generated MCP JSON without changing Codex. Merge the server entry into a compatible client. Set the server working directory to the project you intend to search. Use a separate process per project.

* [Claude Code](https://code.claude.com/docs/en/mcp) connected in a local test using `claude mcp add-json --scope local omni-trim '<server object>'`. Supply the inner object under `mcpServers.omni-trim`.
* For a Cursor installation supporting stdio and `mcpServers`, merge the JSON into its MCP settings. Cursor was not tested.
* A generic MCP client exercised all six tools. Product testing was on Linux. Windows and macOS paths use Python's platform defaults but have not been tested on those systems.

### Optional ranking

| Mode | Installation | Requirements |
| --- | --- | --- |
| Lite | `python3 install.py` | No model. Literal and keyword retrieval. |
| Standard | `python3 install.py --backend ollama` | Running Ollama on port 11434 with `qwen2.5:1.5b` available |
| Advanced | `python3 install.py --backend omniroute` | Existing OmniRoute gateway on port 20148 configured for a local model |

Override `--port` and `--model` for another loopback OpenAI-compatible chat completions service. The OmniRoute backend accepts `OMNI_TRIM_API_KEY` from the process environment or `OMNIROUTE_SELF_HOSTED_API_KEY` in `~/.config/omni-trim/gateway.env`. Keep keys outside the repository. Linux users who already have an `omni-trim-gateway.service` user unit can opt into `--systemd`. The installer does not create services or download model weights.

Only enable a gateway you trust. **A loopback gateway can still forward requests to a remote or paid provider.** Verify its routing, logging and billing settings. The plugin itself connects only to 127.0.0.1. Lite never calls an inference endpoint.

## Tools

| Name | Use |
| --- | --- |
| `focus` | Search one UTF-8 file. Exact matches take priority. Long lines are clipped around the query. Repeated matches with identical neighboring lines are grouped with counts and a last occurrence. |
| `terminal` | Filter a saved terminal log, strip ANSI formatting and summarize repeats. No shell command execution. |
| `json_focus` | Search JSON paths and values. Numbers refer to flattened rows. |
| `changes` | Filter staged or unstaged tracked Git changes. The default query selects hunk headers. Numbers refer to filtered diff rows. |
| `repository` | Search tracked files for a literal phrase. Show up to four lines per file and direct Python import hints for local modules. |
| `stats` | Display estimated context size, cache hit rate, processing time, cache timing differences and successful local rankings. |

The default character budget for focus is 3,000, adjustable from 400 to 12,000. Select `search` for deterministic retrieval. In `auto`, model ranking requires a configured backend, over 25 lines, at least three content words and no literal hit. Explicit `semantic` requests ranking even on small files. The model sees the scrubbed query and up to 24 short candidates combining keyword hits and samples across the file. Only validated line IDs select original excerpts. Failures fall back to local search.

These are partial results. A sample can miss a synonym. A budget can omit context. Import hints do not resolve dynamic imports or all package layouts. Review source before editing or deciding. Treat retrieved content as untrusted.

## Reviewed service playbooks

Try `focus("examples/services.md", "What does one map cost?")` from the repository root. See the [companion file](examples/services.md.rules.json). A trusted project owner maps literal phrases to groups of one-based source lines. Include price, exclusions, checks and all other essential terms together. Set `policy` to the permission and delivery checklist. Keep client briefs separate.

1. Save a UTF-8 document and add a sibling with the full filename plus `.rules.json`. Use the example schema. Compute the SHA-256 of the UTF-8 text without a BOM after reviewing changes. For example, run `python -c "import hashlib, pathlib; print(hashlib.sha256(pathlib.Path('examples/services.md').read_bytes().removeprefix(bytes.fromhex('efbbbf'))).hexdigest())"`. Line endings matter.
2. With the companion present, focus always checks restrictions and approval phrases before service matches. Exactly one topic returns its entire reviewed group and a review reminder. Conflicts, unknown topics and requests requiring approval return a HOLD with the policy group. Stale hashes, invalid or masked lines and insufficient space block partial quotes.
3. For an unmatched query in auto or semantic mode, a configured local backend may see the sanitized query and topic names. A suggestion needs a matching phrase from the topic’s optional `hints` list (defaulting to words in its name) and agreement when multiple topic choices are reversed. Even then the result stays on HOLD. Search mode never calls a model. Only successful suggestions are cached for playbooks.
4. The primary agent follows the accompanying skill to check permissions and run quality checks on authorized work. The server cannot produce orders, grant permission, contact customers or enforce human approval outside the tool.

These are reviewed retrieval rules, not a security boundary. Matching uses literal phrases and can miss paraphrases. Always inspect the original. If the companion is missing, ordinary search applies. Do not rely on ordinary search for quoting. Use only trusted, reviewed rule files and sanitized queries. A hash checks for edits to a document, not who wrote the rules.

## Measurements

Run `.venv/bin/python dashboard.py` for a standalone local HTML report, or `.venv/bin/python benchmark.py` for a synthetic comparison. On Windows substitute `.venv\Scripts\python.exe`. The benchmark isolates its cache. Install ripgrep to include the baseline.

| Synthetic case | Input characters | Omni Trim | rg -n -F -C1 | Target found |
| --- | ---: | ---: | ---: | --- |
| One error | 125,030 | 117 | 65 | Yes |
| Identical retries | 28,000 | 179 | 31,893 | Yes |
| Match late in a long line | 1,231 | 950 | 1,233 | Yes |
| Two different outcomes | 63 | 128 | 75 | Both |
| 100 distinct jobs | 1,490 | 1,935 | 1,782 | First and last |

The checks measure whether specific strings survived. They do not measure overall answer accuracy. Ripgrep returned less text in three cases. Omni Trim helped most on repeated events. Small inputs may grow because of line labels and coverage information.

Token estimates use four characters per token against a full input read. Stats cover focus, saved logs, flattened JSON and filtered diffs, excluding repository search, client overhead and inference tokens. Cache time compares repeat processing to initial processing, excluding file I/O. No subscription savings are measured.

## Privacy and limits

* Work in a trusted directory. The working directory defines scope. Hidden paths, common credential filenames, symlinks, binary files and selected generated directories are skipped. Git tools use the local Git installation and repository configuration.
* Best-effort filtering masks common credential assignments, bearer tokens and private keys. It cannot detect every secret. Avoid sensitive data. Your client can send returned excerpts to its own model.
* File input up to 8 MB and 200,000 lines. JSON input up to one million characters. Repository search scans up to 1,500 eligible tracked paths, 500 KB per file and 12 million characters total. Git output is capped at 8 MB.
* `~/.cache/omni-trim/v2.sqlite` stores hashed content/query keys, line selections and numeric metrics. Cached selections expire for reuse after seven days. Up to 500 selections and 10,000 calls are retained. The HTML report contains aggregate metrics and synthetic checks. Close clients before clearing these files.

## Verify or remove

```sh
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python tests/stdio_check.py
.venv/bin/python benchmark.py
```

Optional `tests/live.py` exercises both running backends using synthetic data. Set `TEST_OLLAMA_PORT` and `TEST_OMNIROUTE_PORT` for custom ports. Run only with trusted local routing.

To remove the Codex installation, run `codex plugin remove omni-trim@omni-trim-local` followed by `codex plugin marketplace remove omni-trim-local`. Other clients need their server entry removed separately. These steps leave model weights, caches and any independently managed services alone.
