"""Every rate and 95% Wilson interval in experiments/results, computed again from its counts.

Does not import the project's own statistics. JSON: each {k, n, rate, low, high}. Tables: each
"rate [low, high] (k/n)", "k/n (x%)" and "x% (k/n)". Also: which runs were made on uncommitted code.
"""

import json
import math
import re
from pathlib import Path

RESULTS = Path(__file__).parents[2] / "experiments" / "results"
Z = 1.959963984540054


def wilson(k, n):
    if not n:
        return None
    p, z2 = k / n, Z * Z
    middle, half = p + z2 / (2 * n), Z * math.sqrt(p * (1 - p) / n + z2 / (4 * n * n))
    return max(0.0, (middle - half) / (1 + z2 / n)), min(1.0, (middle + half) / (1 + z2 / n))


bad, counted = [], 0


def close(a, b, by):
    return a is not None and abs(a - b) <= by


def walk(node, where):
    global counted
    if isinstance(node, dict):
        if {"k", "n", "rate", "low", "high"} <= node.keys():
            counted += 1
            if node["n"]:
                low, high = wilson(node["k"], node["n"])
                if not (close(node["rate"], node["k"] / node["n"], 1e-9)
                        and close(node["low"], low, 1e-6) and close(node["high"], high, 1e-6)):
                    bad.append((where, node, low, high))
        for key, value in node.items():
            walk(value, f"{where}/{key}")
    elif isinstance(node, list):
        for i, value in enumerate(node):
            walk(value, f"{where}[{i}]")


for path in sorted(RESULTS.glob("*.json")):
    data = json.loads(path.read_text("utf-8"))
    walk(data, path.name)
    if (data.get("meta") or {}).get("uncommitted_changes"):
        print("made on uncommitted code:", path.name)
print("JSON: rates", counted, "wrong", len(bad))

NUMBER = r"(\d+(?:\.\d+)?)"
for path in sorted(RESULTS.glob("*.md")):
    text, seen = path.read_text("utf-8"), 0
    for m in re.finditer(rf"{NUMBER} \[{NUMBER}, {NUMBER}\] \((\d+)/(\d+)\)", text):
        seen += 1
        rate, low, high, k, n = float(m[1]), float(m[2]), float(m[3]), int(m[4]), int(m[5])
        a, b = wilson(k, n)
        places = 0.5 * 10 ** -len(m[1].split(".")[1]) + 1e-9
        if not (close(rate, k / n, places) and close(low, a, places) and close(high, b, places)):
            bad.append((path.name, m[0], a, b))
    for m in re.finditer(rf"\b(\d+)/(\d+) \({NUMBER}%\)|{NUMBER}% \((\d+)/(\d+)\)", text):
        seen += 1
        k, n, share = (int(m[1]), int(m[2]), m[3]) if m[1] else (int(m[5]), int(m[6]), m[4])
        places = 0.5 * 10 ** -(len(share.split(".")[1]) if "." in share else 0) + 1e-9
        if n and not close(float(share), 100 * k / n, places):
            bad.append((path.name, m[0], 100 * k / n, ""))
    print(f"{path.name}: {seen}")
for row in bad[:40]:
    print("WRONG", row)
print("FAULT" if bad else "OK")
