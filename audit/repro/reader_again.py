"""How often an honest reader fails the first check (README, Results 3), played again on the present
code with the stored seeds, and compared with experiments/results/typed_final.json.

Amendment 6 does not ask for this run, so it writes no result. It says whether the published
figures still hold after the marking rules changed.
"""

import json
from pathlib import Path

from experiments.receiver import typed as T

ROOT = Path(__file__).resolve().parents[2]

if __name__ == "__main__":
    stored = json.loads((ROOT / "experiments/results/typed_final.json").read_text(encoding="utf-8"))
    T.ATTACKERS = {}  # the reader alone
    fault = False
    for cell in stored["after"]:
        job = (stored["meta"]["seed"], (stored["learning"]["seed"], 1), stored["single"], 0,
               cell["content"], cell["severity"])
        now = T.cell(job)
        same = now["reader"] == cell["reader"] and now["questions"] == cell["questions"]
        fault |= not same
        print(f"{cell['content']:9} {cell['severity']:8} published {cell['reader']['0.10']['rate']:.4f}, "
              f"now {now['reader']['0.10']['rate']:.4f}; everything the same: {same}")
    print("FAULT" if fault else "OK")
