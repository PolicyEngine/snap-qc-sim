"""Match the published model bootstrap with fixed median draws in Node."""

import json
import subprocess
from pathlib import Path

import pytest

APP = Path(__file__).resolve().parents[1] / "app" / "public" / "app.js"


def test_model_draws_and_anchor():
    script = """
    const window = {};
    const document = {createElement: () => ({}), body: {appendChild() {}}};
    """
    script += APP.read_text().rstrip().removesuffix("main();")
    script += """
    mulberry32 = () => () => 0.5;
    MODEL = {states: {}, deviation_tolerance: 1, threshold: 56,
             quantile_levels: [.1,.2,.3,.4,.5,.6,.7,.9,.99], tail_scale_log: .25};
    SCEN = {states: {}};
    const results = [];
    for (const adopted of [false, true]) {
      for (const cap of [40, 56, 100, 1500]) {
        const code = String(results.length);
        const q = [Array(9).fill(Math.log(1000))];
        MODEL.states[code] = {n: 1, w: [1], iss: [100], cap: [cap], factor: 2,
                              p_dev: [1], q};
        const smd = {baseline_adopted: adopted, per_case: {i: [0], p_dev: [1], q}};
        SCEN.states[code] = {levers: {smd}};
        results.push([simulateModel(prepModelState(code))[0],
                      simulateModel(prepPatchedState(code))[0]]);
      }
    }
    console.log(JSON.stringify([results, shiftRates([0], -2)[0]]));
    """
    draws, shifted = json.loads(subprocess.check_output(["node", "-e", script]))
    for pair, expected in zip(draws, [0, 0, 200, 2000] * 2, strict=True):
        assert pair == pytest.approx([expected, expected])
    assert shifted == 0
