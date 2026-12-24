"""Python mirror of the browser adoption engine (app.js), bit-faithful RNG.

Shared by the contract tests and the committed national-sums builder.
The mirror reproduces app.js's mulberry32 stream exactly; summation uses
numpy, so agreement with the browser is within float-reduction noise
(tolerances live at the call sites).

``delay_met``, ``election`` and ``run_state`` follow the law before
December 23, 2026: the choice between the FY2025 and FY2026 rates, and the
delay for high rates. The paper's figures and the registered study
(analysis/PREREGISTRATION_OBBBA_BOUNDARY.md) use them, so they stay as they
were. ``bill`` and ``run_state_fy2030`` follow 7 U.S.C. 2013(a)(2)(B) as
amended by section 4102 of H.R. 11270, which app.js now shows: one simulated
rate, standing in for FY2027's, sets one share.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
DATA = json.loads((ROOT / "app/public/data.json").read_text())
ADOPT = json.loads((ROOT / "app/public/engine_scenario_data.json").read_text())

DRAWS = 4000
SEED = 11


def delay_met(rate: float) -> bool:
    return rate * 1.5 >= 20


def tier_of(rate: float) -> int:
    for cut, share in ((6, 0), (8, 5), (10, 10)):
        if rate < cut:
            return share
    return 15


def mulberry32_stream(seed: int, count: int) -> np.ndarray:
    """The exact rng stream app.js draws (mulberry32, uint32 arithmetic)."""
    out = np.empty(count)
    a = seed & 0xFFFFFFFF
    for i in range(count):
        a = (a + 0x6D2B79F5) & 0xFFFFFFFF
        t = ((a ^ (a >> 15)) * (1 | a)) & 0xFFFFFFFF
        t = (t + (((t ^ (t >> 7)) * (61 | t)) & 0xFFFFFFFF)) ^ t
        t &= 0xFFFFFFFF
        out[i] = (t ^ (t >> 14)) / 4294967296
    return out


def simulate(st: dict, err: np.ndarray, anchor: float, stream: np.ndarray):
    """Mirror of app.js simulate(): resample, center on the anchor."""
    w = np.asarray(st["w"])
    iss = np.asarray(st["iss"])
    n = len(err)
    we, wi = w * err, w * iss
    point = 100 * we.sum() / wi.sum()
    idx = (stream * n).astype(np.int64).reshape(DRAWS, n)
    return anchor + 100 * we[idx].sum(axis=1) / wi[idx].sum(axis=1) - point


def election(st: dict, draws: np.ndarray) -> dict:
    fy25 = st["official_fy2025"]
    lock = tier_of(fy25)
    delay25 = delay_met(fy25)
    crossed = draws * 1.5 >= 20
    zero28 = delay25 | crossed
    elected = np.array([tier_of(min(d, fy25)) for d in draws], dtype=float)
    e28 = np.where(zero28, 0.0, elected / 100 * st["issuance"]).mean()
    b29 = np.where(
        crossed, 0.0, np.array([tier_of(d) for d in draws]) / 100 * st["issuance"]
    ).mean()
    return {
        "e28": e28,
        "b29": b29,
        "pWin": float((draws < fy25).mean()),
        "pDelay26": float(crossed.mean()),
        "lock": lock,
    }


def bill(st: dict, draws: np.ndarray) -> dict:
    """Mirror of app.js summarize(): expected FY2030 bill and its spread."""
    costs = np.array([tier_of(d) for d in draws]) / 100 * st["issuance"]
    return {"expected": float(costs.mean()), "sd": float(costs.std())}


def drift_draws(tau: float, seed: int = 1107) -> np.ndarray:
    """Mirror of app.js driftDraws(): the optional N(0, tau^2) band."""
    u = mulberry32_stream(seed, 2 * DRAWS).reshape(DRAWS, 2)
    radius = np.sqrt(-2 * np.log(np.maximum(u[:, 0], 1e-12)))
    return tau * radius * np.cos(2 * math.pi * u[:, 1])


def point_rate(st: dict, err: np.ndarray) -> float:
    w = np.asarray(st["w"])
    return float(100 * (w * err).sum() / (w * np.asarray(st["iss"])).sum())


def adoption_draws(code: str) -> dict[str, np.ndarray]:
    """Simulated rates for the baseline and both cause-class scenarios."""
    st = DATA["states"][code]
    ad = ADOPT["states"][code]
    n = len(st["err"])
    stream = mulberry32_stream(SEED, DRAWS * n)
    err0 = np.asarray(st["err"], dtype=float)
    out = {"base": simulate(st, err0, st["official_fy2025"], stream)}
    for key in ("strict", "broad"):
        flags = np.asarray(ad[f"any_{key}"], dtype=bool)
        err = np.where(flags, 0.0, err0)
        # Additive anchor: the official-minus-file offset is a fixed layer,
        # so the anchor shifts by the file-rate reduction alone (app.js
        # adoptDraws convention).
        anchor = st["official_fy2025"] - (point_rate(st, err0) - point_rate(st, err))
        out[key] = simulate(st, err, anchor, stream)
    return out


def run_state(code: str) -> dict:
    """The law before December 23, 2026 (the paper's figures)."""
    st = DATA["states"][code]
    return {key: election(st, draws) for key, draws in adoption_draws(code).items()}


def run_state_fy2030(code: str, drift: np.ndarray | None = None) -> dict:
    """The law as amended: the share that starts in FY2030."""
    st = DATA["states"][code]
    return {
        key: bill(st, draws if drift is None else draws + drift)
        for key, draws in adoption_draws(code).items()
    }
