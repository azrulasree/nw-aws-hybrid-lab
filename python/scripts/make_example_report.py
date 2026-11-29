#!/usr/bin/env python3
"""Build docs/examples/{pre,post}.json and report.html from the test fixtures.

Shows what a failed change looks like (tunnel 2 to AWS lost) without needing the lab running.
    python scripts/make_example_report.py
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parent / "tests"))

from netcheck import __main__ as cli  # noqa: E402
from netcheck.collect import snapshot_from_outputs  # noqa: E402
from test_compare import HEALTHY_IOS, HEALTHY_VRP, TUNNEL2_DOWN_IOS  # noqa: E402

FIX = HERE.parent / "tests" / "fixtures"
OUT = HERE.parents[1] / "docs" / "examples"


def snap(ios, vrp, ts):
    read = lambda files: {k: (FIX / v).read_text() for k, v in files.items()}  # noqa: E731
    return {"taken_at": ts, "devices": {
        "edge-csr1": snapshot_from_outputs("ios_xe", read(ios)),
        "core-ce1": snapshot_from_outputs("vrp", read(vrp)),
    }}


OUT.mkdir(parents=True, exist_ok=True)
(OUT / "pre.json").write_text(json.dumps(snap(HEALTHY_IOS, HEALTHY_VRP, "2026-11-29T10:00:00+08:00"), indent=2))
(OUT / "post.json").write_text(json.dumps(snap(TUNNEL2_DOWN_IOS, HEALTHY_VRP, "2026-11-29T10:08:00+08:00"), indent=2))
rc = cli.main(["diff", str(OUT / "pre.json"), str(OUT / "post.json"), "--out-dir", str(OUT)])
print(f"exit code {rc} (1 = change should be rolled back)")
