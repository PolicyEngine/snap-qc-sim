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
