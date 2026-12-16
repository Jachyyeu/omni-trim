"""Opt-in live model test. Uses synthetic text and existing loopback endpoints."""

import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "plugins/omni-trim"))
import engine

for backend, port in (
    ("ollama", os.getenv("TEST_OLLAMA_PORT", "11434")),
    ("omniroute", os.getenv("TEST_OMNIROUTE_PORT", "20148")),
):
    os.environ.update(OMNI_TRIM_BACKEND=backend, OMNI_TRIM_PORT=port)
    start = time.monotonic()
    selected = engine.rank(
        "How long do I have to return goods?",
        {
            1: "Office opens at nine.",
            2: "Roof is blue.",
            3: "Delivery takes two days.",
            4: "The garden is green.",
            5: "The refund period is 14 days.",
            6: "Printing costs five cents.",
        },
    )
    print(backend, selected, round(time.monotonic() - start, 2), flush=True)
    assert 5 in selected
