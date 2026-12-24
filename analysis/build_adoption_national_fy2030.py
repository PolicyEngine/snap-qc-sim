"""Commit the all-53 adoption sums under the share that starts in FY2030.

The new-law counterpart of analysis/build_adoption_national.py. The page's
takeaway under the all-states table shows the same three sums, which it works
out in the browser. Runs the Python mirror (analysis/adoption_mirror.py) over
every jurisdiction at the committed seed and draw count, drift band off, with
the FY2025 rate standing in for FY2027's.

    uv run --frozen --extra analysis python -m analysis.build_adoption_national_fy2030
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from analysis.adoption_mirror import DATA, ROOT, run_state_fy2030

OUTPUT = ROOT / "analysis/adoption_national_fy2030.json"
SCHEMA = "snap_qc_sim.adoption_national_fy2030.v1"


def sha256(path: Path) -> str:
    return hashlib.file_digest(path.open("rb"), "sha256").hexdigest()


def build_payload() -> dict:
    states = {}
    sums = {"base": 0.0, "strict": 0.0, "broad": 0.0}
    for code in sorted(DATA["states"]):
        r = run_state_fy2030(code)
        row = {k: round(r[k]["expected"], 2) for k in ("base", "strict", "broad")}
        states[code] = row
        for k in sums:
            sums[k] += r[k]["expected"]
    return {
        "schema": SCHEMA,
        "engine": {"seed": 11, "draws": 4000, "convention": "additive_anchor"},
        "provenance": {
            "data_json_sha256": sha256(ROOT / "app/public/data.json"),
            "engine_scenario_data_sha256": sha256(
                ROOT / "app/public/engine_scenario_data.json"
            ),
        },
        "national_expected_fy2030_bills_usd": {k: round(v, 2) for k, v in sums.items()},
        "states_expected_fy2030_bills_usd": states,
    }


def write_payload(payload: dict, output_path: Path = OUTPUT) -> None:
    output_path.write_text(
        json.dumps(payload, sort_keys=True, separators=(",", ":")) + "\n"
    )


def main() -> None:
    write_payload(build_payload())
    print(OUTPUT)


if __name__ == "__main__":
    main()
