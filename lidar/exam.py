"""Marks the slot detector against the answer key over many random racks.

Usage: exam.py [racks] [noise_metres] [blockers] [first_rack]
blockers = how many objects stand in the aisle, hiding part of the rack.
Saves exam_result.png: what the detector decided for the last rack.
"""
import json
import subprocess
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

racks = int(sys.argv[1]) if len(sys.argv) > 1 else 100
noise = sys.argv[2] if len(sys.argv) > 2 else "0.01"
blockers = sys.argv[3] if len(sys.argv) > 3 else "0"
first = int(sys.argv[4]) if len(sys.argv) > 4 else 1
if racks < 1:
    sys.exit("racks must be at least 1")
REALLY_HIDDEN = 0.10    # UNKNOWN is fair if at least this much of the slot was hidden

right = missed = false_alarm = fair_unknown = needless_unknown = 0
fill_errors = []
for seed in range(first, first + racks):
    subprocess.run(["rack_sim", str(seed), noise, blockers], check=True, stdout=subprocess.DEVNULL)
    subprocess.run(["slot_detect"], check=True)
    truth = json.loads(Path("truth.json").read_text())["slots"]
    result = {s["id"]: s for s in json.loads(Path("result.json").read_text())["slots"]}
    for t in truth:
        r = result[t["id"]]
        said_full = r["state"] == "OCCUPIED"
        if r["state"] == "UNKNOWN":
            if t["blocked"] >= REALLY_HIDDEN:
                fair_unknown += 1
            else:
                needless_unknown += 1
        elif said_full == t["occupied"]:
            right += 1
            if said_full and r["fill"] is not None:
                fill_errors.append(abs(r["fill"] - t["fill"]) * 100)
        elif t["occupied"]:
            missed += 1
        else:
            false_alarm += 1

total = racks * len(truth)
print(f"Simulated racks: {racks}   slots: {total}   noise: {float(noise) * 100:g} cm   objects in aisle: {blockers}")
print(f"Correct:                     {right}/{total} ({right / total:.1%})")
print(f"Said UNKNOWN, view blocked:  {fair_unknown}")
print(f"Said UNKNOWN, view clear:    {needless_unknown}")
print(f"Said empty, really full:     {missed}")
print(f"Said full, really empty:     {false_alarm}")
if fill_errors:
    print(f"Fill level error:            average {sum(fill_errors) / len(fill_errors):.1f}, "
          f"worst {max(fill_errors):.1f} percentage points")

dots = [tuple(map(float, line.split())) for line in Path("scan.pcd").read_text().splitlines()[11:]]
front = [d for d in dots if d[1] < 3]          # leave the back wall out of the picture
fig, ax = plt.subplots(figsize=(10, 6.5))
ax.scatter([d[0] for d in front], [d[2] for d in front], s=2,
           c=["#4a5568" if d[1] < 1.75 and d[2] > 0.1 else "#b8c2cc" for d in front])
for t in truth:
    row, col = int(t["id"][1]) - 1, int(t["id"][3]) - 1
    r = result[t["id"]]
    full = r["state"] == "OCCUPIED"
    unknown = r["state"] == "UNKNOWN"
    ok = full == t["occupied"]
    says = r["state"] if not full else "FULL" if r["fill"] is None else f"FULL {r['fill']:.0%}"
    face, edge = (("#fdebc8", "#b7791f") if unknown else
                  ("#d9f2e3", "#2f855a") if ok else ("#f9d0d0", "#c53030"))
    really = f"{t['fill']:.0%}" if t["occupied"] else "empty"
    ax.text(col + 0.5, 0.2 + row * 0.8 + 0.4,
            f"{t['id']}\nDetector: {says}\nReally: {really}",
            ha="center", va="center", fontsize=9,
            bbox=dict(fc=face, ec=edge))
ax.set(title=f"Detector vs answer key, simulated rack {seed} (green = correct, amber = unknown, red = wrong)",
       xlabel="Along rack (m)", ylabel="Height (m)", aspect="equal")
fig.tight_layout()
fig.savefig("exam_result.png", dpi=130)
print("Picture saved: exam_result.png")
