"""Exercise the simulator in Node with a minimal DOM and no network."""

import json
import subprocess
from pathlib import Path

PUBLIC = Path(__file__).resolve().parents[1] / "app" / "public"


def browser(expression):
    script = """
    const window = {};
    const document = {
      createElement: () => ({}), body: {appendChild() {}},
      getElementById: () => ({value: "100"})
    };
    """
    app = (PUBLIC / "app.js").read_text().rstrip().removesuffix("main();")
    return json.loads(
        subprocess.check_output(
            ["node", "-e", script + app + "\n" + expression], cwd=PUBLIC, text=True
        )
    )


def test_stage_sources():
    titles = browser("""
      ENGINE = require("./engine_data.json");
      const state = ENGINE.states.CO;
      state.stages = state.stages.map(({label}) => ({
        label, n: 1, matched: 1, certified_size: 1, BENMAX: 999
      }));
      console.log(JSON.stringify(Array.from(
        enginePanelBody("CO").matchAll(/stage-chip" title="([^"]+)"/g), m => m[1]
      )));
    """)
    assert len(titles) == 6
    assert sum("QC file" in title for title in titles) == 5
    maximum = next(title for title in titles if "maximum allotment" in title)
    assert "USDA" in maximum and "household size" in maximum
    assert "999" not in maximum


def test_render_process_bands():
    checks = browser("""
      FY27 = require("./fy2027_data.json");
      DATA = {states: {CO: {}, AZ: {}}};
      const controls = {state: {}, audits: {value: "1"}, "lever-drift": {}};
      document.getElementById = id => controls[id] ?? {};
      syncScenarioControl = () => {};
      pointRate = () => 0;
      simulate = (_, opts) => new Float64Array(DRAWS).fill(opts.extra ? 9 : 8);
      const done = Symbol();
      function matches(code, mode, sd) {
        controls.state.value = code;
        controls["lever-drift"].value = mode;
        const expected = driftDraws(sd);
        const samples = [];
        electionStats = (_, rates) => {
          samples.push(rates);
          if (samples.length === 3) throw done;
        };
        try { render(); } catch (err) { if (err !== done) throw err; }
        return samples.length === 3 && samples.every((rates, j) =>
          rates.every((r, i) => r === (j === 2 ? 9 : 8) + expected[i]));
      }
      const sd = FY27.process_sd_fy2026_pp;
      const results = [matches("CO", "", 0),
                       matches("CO", "1", FY27.drift_tau_pp.robust),
                       matches("CO", "longitudinal", sd.CO),
                       matches("AZ", "longitudinal", sd.AZ)];
      sd.CO = 0;
      results.push(matches("CO", "longitudinal", 0));
      console.log(JSON.stringify(results));
    """)
    assert checks == [True] * 5
    assert 'value="longitudinal"' in (PUBLIC / "index.html").read_text()
