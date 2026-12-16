"""Generate a private, standalone usage report. No external resources or source excerpts."""

import html
import subprocess
import sys
import time
from pathlib import Path

root = Path(__file__).resolve().parent
sys.path.insert(0, str(root / "plugins/omni-trim"))
import engine  # noqa: E402

db = engine.db_open()
try:
    routes = db.execute(
        "SELECT route,count(*),sum(hit),sum(source),sum(output),avg(ms) FROM calls GROUP BY route ORDER BY count(*) DESC"
    ).fetchall()
finally:
    db.close()
bench = subprocess.check_output([sys.executable, str(root / "benchmark.py")], text=True)
coverage = next(s for s in bench.splitlines() if s.startswith("Target coverage"))
rows = ""
for route, n, h, a, b, ms in routes:
    rows += f"<tr><th>{html.escape(route)}</th><td>{n}</td><td>{h}</td><td>{a // 4:,}</td><td>{b // 4:,}</td><td>{ms:.1f}</td></tr>"
report = Path.home() / ".cache/omni-trim/dashboard.html"
report.write_text(
    f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Omni Trim · Local usage</title>
<style>
body{{max-width:980px;margin:6vh auto;padding:0 5%;font:16px/1.6 system-ui;background:#101b22;color:#e2edef}}
h1{{font-size:clamp(2rem,6vw,4rem);line-height:1.1;margin:.3em 0}}
small,strong{{color:#79e7c7;letter-spacing:.08em}}section{{padding:22px;border:1px solid #33505b;border-radius:14px;background:#152731;margin:24px 0;overflow:auto}}
table{{width:100%;text-align:right;border-collapse:collapse}}th,td{{padding:.5em;border-bottom:1px solid #33505b}}th:first-child{{text-align:left}}pre{{font:14px/1.8 monospace}}p{{color:#b3c9cf}}
</style>
<small>OMNI TRIM / 0.2 · {time.strftime("%Y-%m-%d %H:%M")}</small>
<h1>Local usage</h1><p>Last 10,000 recorded calls. Rebuild the report to refresh.</p>
<section>{html.escape(engine.dashboard()).replace(chr(10), "<br>")}</section>
<h2>By retrieval method</h2><section><table><tr><th>Method</th><th>Calls</th><th>Cached</th><th>Est. in</th><th>Est. out</th><th>Mean ms</th></tr>{rows}</table></section>
<h2>Retrieval checks</h2><strong>{html.escape(coverage)}</strong>
<p>Synthetic cases run separately from usage. A pass means every specified target appeared in the excerpt. Times vary by machine.</p>
<section><pre>{html.escape(bench.split("Target coverage")[0])}</pre></section></html>""",
    encoding="utf-8",
)
print(report)
