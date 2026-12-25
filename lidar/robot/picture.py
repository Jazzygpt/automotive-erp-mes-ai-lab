"""Draws what the robot did: its route from above, and what its lidar saw of the rack from the front."""
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

folder, slot = Path(sys.argv[1]), sys.argv[2]
r = json.loads((folder / f"check_{slot}.json").read_text())
one = r["scan"]["slots"][0]
colour = {"OCCUPIED": "#1b7f4b", "EMPTY": "#c0392b", "UNKNOWN": "#b9770e"}[one["state"]]
row, col = int(slot[1]) - 1, int(slot[3]) - 1

fig, (top, front) = plt.subplots(1, 2, figsize=(13, 5.2), gridspec_kw={"width_ratios": [1.25, 1]})
top.add_patch(Rectangle((-3, -2), 10, 6, fill=False, lw=2, color="#555"))
top.add_patch(Rectangle((0, 2), 4, 0.8, color="#dfe6ee"))
top.add_patch(Rectangle((col, 2), 1, 0.8, color=colour, alpha=0.35))
for c in range(4):
    top.text(c + 0.5, 2.4, f"C{c + 1}", ha="center", va="center")
if r["dots"]:
    x, y, z = zip(*r["dots"])
    top.plot(x, y, ".", ms=1, color="#7aa6d8", label="lidar dots")
if r["route"]:
    x, y = zip(*r["route"])
    top.plot(x, y, "-", lw=2.5, color="#1f4e8c", label="robot's route")
    top.plot(x[0], y[0], "o", ms=9, color="#1f4e8c")
    top.text(x[0], y[0] - 0.4, "start", ha="center")
top.set(xlim=(-3.3, 7.3), ylim=(-2.3, 4.3), aspect="equal", title="From above", xlabel="metres", ylabel="metres")
top.legend(loc="lower right", fontsize=9)

rack = [(p[0], p[2]) for p in r["dots"] if 0.8 <= p[1] <= 2.85]
if rack:
    front.plot(*zip(*rack), ".", ms=2, color="#7aa6d8")
for i in range(3):
    for j in range(4):
        front.add_patch(Rectangle((j, 0.2 + i * 0.8), 1, 0.8, fill=False, color="#bbb"))
        front.text(j + 0.05, 0.2 + i * 0.8 + 0.66, f"R{i + 1}C{j + 1}", fontsize=8, color="#555")
front.add_patch(Rectangle((col, 0.2 + row * 0.8), 1, 0.8, fill=False, lw=3, color=colour))
front.set(xlim=(-0.4, 4.4), ylim=(0, 2.9), aspect="equal", title="Rack from the front, as the robot saw it", xlabel="metres")
fig.suptitle(f"{slot}: {one['state']}" + (f" ({r['reason']})" if r["reason"] else "") + "   simulated", color=colour, fontsize=14)
fig.tight_layout()
fig.savefig(folder / f"check_{slot}.png", dpi=110, bbox_inches="tight")
