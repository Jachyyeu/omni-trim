"""Small reproducible retrieval comparison. Uses generated data and an isolated cache."""

import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent / "plugins/omni-trim"))
import engine

CASES = [
    (
        "single",
        "routine successful check\n" * 5000 + "ERROR_702 retry in 10 seconds\n",
        "ERROR_702",
        ["10 seconds"],
    ),
    ("retries", "TIMEOUT retry in 10 seconds\n" * 1000, "TIMEOUT", ["10 seconds"]),
    ("long", "a" * 1200 + " ERROR_702 retry in 10 seconds\n", "ERROR_702", ["ERROR_702"]),
    (
        "events",
        "worker A\nTIMEOUT\nrecovered\nworker B\nTIMEOUT\nfailed permanently\n",
        "TIMEOUT",
        ["recovered", "failed permanently"],
    ),
    ("many", "".join(f"TIMEOUT job {n}\n" for n in range(100)), "TIMEOUT", ["job 99", "job 0"]),
]
with (
    tempfile.TemporaryDirectory() as temp,
    patch.object(Path, "home", return_value=Path(temp)),
    patch.dict(os.environ, OMNI_TRIM_BACKEND="lite"),
):
    passed = 0
    print("case | input chars | returned chars | rg chars | found targets | cold ms | cached ms")
    for name, source, q, targets in CASES:
        f = Path(temp) / "sample.txt"
        f.write_text(source, encoding="utf-8")
        start = time.perf_counter()
        out = engine.focus_text(source, q, "search")
        mid = time.perf_counter()
        cached = engine.focus_text(source, q, "search")
        end = time.perf_counter()
        assert cached == "cache | " + out
        good = all(t in out for t in targets)
        passed += good
        baseline = (
            len(subprocess.check_output(["rg", "-n", "-F", "-C1", q, str(f)], text=True))
            if shutil.which("rg")
            else "n/a"
        )
        print(
            name,
            len(source),
            len(out),
            baseline,
            good,
            round((mid - start) * 1000, 2),
            round((end - mid) * 1000, 2),
            sep=" | ",
        )
    print(f"Target coverage {passed}/{len(CASES)}")
    print(engine.dashboard())
    assert passed == len(CASES)
