"""The simulator follows the cost share that starts in fiscal year 2030.

7 U.S.C. 2013(a)(2)(B), as amended by section 4102 of H.R. 11270: every
year's share uses the payment error rate from three years earlier, with no
choice of year and no delay for high rates.
"""

from __future__ import annotations

import json
import re

import numpy as np
import pytest

from analysis import build_adoption_national_fy2030 as builder
from analysis.adoption_mirror import (
    DATA,
    ROOT,
    adoption_draws,
    bill,
    drift_draws,
    run_state_fy2030,
    tier_of,
)

JS = (ROOT / "app/public/app.js").read_text()
HTML = (ROOT / "app/public/index.html").read_text()
ARTIFACT = json.loads(builder.OUTPUT.read_text())


@pytest.fixture(scope="module")
def all_draws() -> dict:
    """Every jurisdiction's simulated rates, computed once for this file."""
    return {code: adoption_draws(code) for code in DATA["states"]}


def test_app_js_has_no_earlier_schedule_code() -> None:
    for name in ("electionStats", "delayMet", "DELAY_THRESHOLD"):
        assert name not in JS, name


@pytest.mark.parametrize("source", [JS, HTML], ids=["app.js", "index.html"])
def test_page_has_no_earlier_schedule_wording(source: str) -> None:
    for phrase in (
        "FY 2028 bill",
        "FY28",
        "delay clause",
        "delayed start",
        "electing",
        "election year",
    ):
        assert phrase.lower() not in source.lower(), phrase


def test_index_says_which_rate_sets_the_first_share() -> None:
    text = re.sub(r"\s+", " ", HTML)
    assert "so the FY 2027 rate sets the first share" in text


def test_baseline_bills_match_the_registered_draw_counts() -> None:
    """The committed draw counts, times the shares and issuance."""
    # Expected bill and spread, from counts_of_4000 in
    # analysis/preregistration_obbba_boundary.json.
    expected = {
        "CO": (159_081_857, 32_538_423),
        "NY": (1_080_872_920, 0),
        "GA": (463_780_849, 0),
        "MI": (364_498_297, 79_260_776),
        "IL": (665_029_040, 0),
    }
    for code, (mean, sd) in expected.items():
        got = run_state_fy2030(code)["base"]
        assert got["expected"] == pytest.approx(mean, abs=1), code
        assert got["sd"] == pytest.approx(sd, abs=1), code


def test_national_sums_and_states_match_the_live_mirror(all_draws) -> None:
    assert ARTIFACT["schema"] == builder.SCHEMA
    prov = ARTIFACT["provenance"]
    public = builder.ROOT / "app/public"
    assert prov["data_json_sha256"] == builder.sha256(public / "data.json")
    assert prov["engine_scenario_data_sha256"] == builder.sha256(
        public / "engine_scenario_data.json"
    )
    states = ARTIFACT["states_expected_fy2030_bills_usd"]
    assert set(states) == set(DATA["states"])
    sums = ARTIFACT["national_expected_fy2030_bills_usd"]
    assert sums["base"] == pytest.approx(10_612_198_593, abs=1)
    for key in ("base", "strict", "broad"):
        live = {
            code: bill(DATA["states"][code], draws[key])["expected"]
            for code, draws in all_draws.items()
        }
        for code, value in live.items():
            assert states[code][key] == pytest.approx(value, abs=0.01), (code, key)
        assert sums[key] == pytest.approx(sum(live.values()), abs=0.01)
    # The takeaway says the sum "falls to" both scenarios.
    assert sums["broad"] < sums["strict"] < sums["base"]


def test_five_jurisdictions_have_a_40_percent_chance_of_another_tier(all_draws) -> None:
    flips = []
    for code, draws in all_draws.items():
        own = tier_of(DATA["states"][code]["official_fy2025"])
        if np.mean([tier_of(d) != own for d in draws["base"]]) >= 0.4:
            flips.append(code)
    assert sorted(flips) == ["CO", "LA", "MI", "ND", "NV"]


@pytest.mark.parametrize("drift_on", [False, True])
def test_no_adoption_scenario_costs_more_than_its_baseline(all_draws, drift_on) -> None:
    """The adoption panel has one sentence, for a saving of zero or more."""
    tau = json.loads((ROOT / "app/public/fy2027_data.json").read_text())
    drift = drift_draws(tau["drift_tau_pp"]["robust"]) if drift_on else 0.0
    for code, draws in all_draws.items():
        st = DATA["states"][code]
        base = bill(st, draws["base"] + drift)["expected"]
        for key in ("strict", "broad"):
            assert bill(st, draws[key] + drift)["expected"] <= base, (code, key)
