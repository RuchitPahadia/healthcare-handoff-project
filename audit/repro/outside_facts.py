"""What the README says about the outside test, against the stored results and the archive.

Needs the archive (see experiments/outside/get.py) for the last two; reads the development half only.
"""

import json
import re

from audit.repro.common import verdict
from experiments.outside import convert, records

stored = json.load(open("experiments/results/outside.json", encoding="utf-8"))["halves"]["held-out"]["main"]["versions"]
readme = open("README.md", encoding="utf-8").read()
part = readme[readme.index("### 4. Does the gate"):readme.index("## Limitations")]
print("needless warnings of the original rules:", stored["original"]["false_alarms"]["k"], "of", stored["original"]["false_alarms"]["n"],
      "by message:", stored["original"]["false_alarm_codes"])
faults = [] if "still open" in part else ["the README does not say that all of them are 'items are still open'"]
folder = convert.data_folder()
lineage = json.load(open(folder / "meta.json", encoding="utf-8")).get("lineage", "")
if lineage.index("written, free form") < lineage.index("creation of spoken") and "spoken Australian handovers" in part:
    faults.append("the README says spoken handovers written down; the archive says written first, spoken later")
words = [label for path in (folder / "development").glob("*.labels.txt") for s in records.read(path) for word, label in s if re.search(r"\w", word)]
left_out = sum(label == "NA" for label in words)
print(f"development half: {left_out} of {len(words)} words have no label; the conversion never sees them")
if "label" not in part.split("**What it cannot show.**")[-1]:
    faults.append("nothing says that words without a label are left out")
print(*faults, sep="\n")
verdict(bool(faults))
