"""Marks the real-scan detector against the dataset's own labelled boxes.

Usage: exam_real.py <folder with the downloaded zip files> <results folder>

An object counts as FOUND only if one group of dots matches it well: the dots they share,
divided by all dots in either, is at least 0.5. Glued to its neighbour counts as a miss.
"""
import csv
import json
import os
import re
import subprocess
import sys
import tempfile
import zipfile
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

# Scans I looked at while writing the detector. They do not count in the exam.
SEEN = {"000050", "000400", "000750", "001100", "001450", "001800", "002150", "002500", "002850", "003200"}
NAMES = {"FTS": "Small robot platform", "ELFplusplus": "Large robot platform", "CargoBike": "Cargo bike",
         "Box": "Metal box", "ForkLift": "Forklift"}
FOUND, GLUED, BROKEN, MISSED = "found", "glued to something else", "broken into pieces", "missed"


def unpack(source, work):
    """Take only numbered scans and labels out of the zips, whatever folders they sit in."""
    zips = sorted(source.glob("*.zip"))
    if not zips:
        sys.exit(f"   No zip files found in {source.name}. Download the 'bin' and 'label' folders into it first.")
    for z in zips:
        try:
            with zipfile.ZipFile(z) as archive:
                for entry in archive.infolist():
                    name = Path(entry.filename).name
                    if re.fullmatch(r"\d{6}\.(bin|txt)", name) and entry.file_size < 5_000_000:
                        (work / name).write_bytes(archive.read(entry))
        except zipfile.BadZipFile:
            sys.exit(f"   {z.name} is incomplete. Delete it and download it again.")
    scans = {p.stem for p in work.glob("*.bin")}
    labels = {p.stem for p in work.glob("*.txt")}
    if not scans or not labels:
        sys.exit(f"   Found {len(scans)} scans and {len(labels)} label files. Both folders are needed.")
    return sorted(scans & labels), len(scans ^ labels)


def read_boxes(path):
    for line in path.read_text().splitlines():
        if line.strip():
            kind, *values = line.split()
            yield kind, *map(float, values)


def inside(dots, box, extra=0.05):
    _, x, y, z, length, width, height, yaw = box
    c, s = np.cos(yaw), np.sin(yaw)
    along = (dots[:, 0] - x) * c + (dots[:, 1] - y) * s
    across = -(dots[:, 0] - x) * s + (dots[:, 1] - y) * c
    return ((abs(along) < length / 2 + extra) & (abs(across) < width / 2 + extra)
            & (abs(dots[:, 2] - z) < height / 2 + extra))


def mark(scan, work, out):
    """One row per labelled object in this scan."""
    dots = np.fromfile(work / f"{scan}.bin", np.float32).reshape(-1, 4)
    ids = np.array((out / f"{scan}.ids").read_text().split(), int)
    info = json.loads((out / f"{scan}.json").read_text())
    rows = []
    for box in read_boxes(work / f"{scan}.txt"):
        mine = inside(dots, box) & (ids != -1)
        total, best, cover = int(mine.sum()), 0.0, 0.0
        for g in np.unique(ids[mine]):
            if g >= 0:
                group = ids == g
                shared = int((group & mine).sum())
                best = max(best, shared / int((group | mine).sum()))
                cover = max(cover, shared / total)
        result = FOUND if best >= 0.5 else GLUED if cover >= 0.5 else BROKEN if cover > 0 else MISSED
        rows.append({"scan": scan, "object": box[0], "distance_m": round(float(np.hypot(box[1], box[2])), 2),
                     "dots": total, "match": round(best, 3), "result": result})
    return rows, info


def picture(scan, work, out, rows, file, title):
    dots = np.fromfile(work / f"{scan}.bin", np.float32).reshape(-1, 4)
    ids = np.array((out / f"{scan}.ids").read_text().split(), int)
    fig, ax = plt.subplots(figsize=(9, 9))
    near = np.hypot(dots[:, 0], dots[:, 1]) < 12
    for pick, colour, size in ((ids == -1, "#d5dbe1", 2), ((ids == -2) | (ids == -3), "#8d99a6", 3)):
        ax.scatter(*dots[near & pick, :2].T, s=size, c=colour)
    objects = near & (ids >= 0)
    ax.scatter(*dots[objects, :2].T, s=7, c=ids[objects] * 7 % 20, cmap="tab20")
    for box, row in zip(read_boxes(work / f"{scan}.txt"), rows):
        kind, x, y, _, length, width, _, yaw = box
        c, s = np.cos(yaw), np.sin(yaw)
        corner = np.array([[1, 1], [1, -1], [-1, -1], [-1, 1], [1, 1]]) * [length / 2, width / 2]
        corner = corner @ np.array([[c, s], [-s, c]]) + [x, y]
        colour = "#2f855a" if row["result"] == FOUND else "#c53030"
        ax.plot(*corner.T, c=colour, lw=2.5)
        ax.annotate(f"{NAMES.get(kind, kind)}: {row['result']}", (x, y), (0, 28), textcoords="offset points",
                    ha="center", fontsize=10, color="white", bbox=dict(fc=colour, ec="none"))
    ax.plot(0, 0, "k^", ms=11)
    ax.annotate("sensor", (0, 0), (0, -16), textcoords="offset points", ha="center", fontsize=9)
    ax.set(title=title, xlabel="metres", ylabel="metres", aspect="equal", xlim=(-12, 12), ylim=(-12, 12))
    fig.text(0.5, 0.005, "Seen from above. Coloured dots = objects the detector picked out. Boxes = the dataset's labels.\n"
             "Data: Abdelhalim et al. 2024 (KIT / ANavS), CC BY-SA 4.0", ha="center", fontsize=8)
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(file, dpi=120)
    plt.close(fig)


def main(source, results):
    work = Path(tempfile.mkdtemp())
    out = work / "out"
    print("   unpacking...", flush=True)
    scans, unmatched = unpack(source, work)
    scans = [s for s in scans if s not in SEEN]
    print(f"   {len(scans)} real scans to mark (the {len(SEEN)} used while building are left out)", flush=True)
    if not scans:
        sys.exit("   Nothing new to mark")
    if unmatched:
        print(f"   note: {unmatched} scans or labels had no partner and were skipped")

    print("   running the detector...", flush=True)
    parts = [scans[i:i + 50] for i in range(0, len(scans), 50)]
    run = lambda part: subprocess.run(["real_detect", str(out), *(str(work / f"{s}.bin") for s in part)], check=True)
    with ThreadPoolExecutor(os.cpu_count() or 2) as pool:
        list(pool.map(run, parts))

    rows, by_scan, floors = [], {}, []
    for scan in scans:
        by_scan[scan], info = mark(scan, work, out)
        rows += by_scan[scan]
        floors.append(info["floor_found"])

    total, good = len(rows), sum(r["result"] == FOUND for r in rows)
    lines = [f"Real scans marked:       {len(scans)}",
             f"Floor found:             {sum(floors)} of {len(floors)}",
             f"Labelled objects:        {total}",
             f"Found cleanly:           {good} ({good / total:.1%})", ""]
    lines.append(f"{'Object':<24}{'Labelled':>9}{'Found':>8}{'Rate':>8}")
    kinds = defaultdict(list)
    for r in rows:
        kinds[NAMES.get(r["object"], r["object"])].append(r)
    for kind, group in sorted(kinds.items(), key=lambda k: -len(k[1])):
        n = sum(r["result"] == FOUND for r in group)
        lines.append(f"{kind:<24}{len(group):>9}{n:>8}{n / len(group):>8.0%}")
    lines += ["", "Why the others were not found:"]
    for reason in (GLUED, BROKEN, MISSED):
        lines.append(f"  {reason:<26}{sum(r['result'] == reason for r in rows)}")
    lines += ["", f"{'Distance':<24}{'Labelled':>9}{'Found':>8}{'Rate':>8}"]
    for low, high in ((0, 4), (4, 8), (8, 12), (12, 1000)):
        group = [r for r in rows if low <= r["distance_m"] < high]
        if group:
            n = sum(r["result"] == FOUND for r in group)
            name = f"{low} to {high} m" if high < 1000 else f"over {low} m (not looked at)"
            lines.append(f"{name:<24}{len(group):>9}{n:>8}{n / len(group):>8.0%}")
    lines += ["", "The detector finds objects but does not know what they are: the names come from the labels.",
              "Not measured: false alarms. Most things in this warehouse have no label, so an",
              "extra object in the results may be real. Neighbouring scans look alike, so this",
              "is one warehouse seen many times, not thousands of different places."]
    report = "\n".join(lines)
    print("\n" + "\n".join("   " + line for line in lines))
    results.mkdir(parents=True, exist_ok=True)
    (results / "real_result.txt").write_text(report + "\n")
    with open(results / "real_result.csv", "w", newline="") as f:
        table = csv.DictWriter(f, rows[0].keys())
        table.writeheader()
        table.writerows(rows)

    best = max((s for s in scans if by_scan[s]), key=lambda s: (
        all(r["result"] == FOUND for r in by_scan[s]) * len(by_scan[s]), min(r["match"] for r in by_scan[s])))
    picture(best, work, out, by_scan[best], results / "real_good.png", f"Real scan {best}: one that worked")
    failed = [s for s in scans if any(r["result"] == GLUED for r in by_scan[s])] or \
             [s for s in scans if any(r["result"] != FOUND for r in by_scan[s])]
    if failed:
        pick = failed[len(failed) // 2]
        picture(pick, work, out, by_scan[pick], results / "real_failed.png", f"Real scan {pick}: one that failed")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(Path(sys.argv[1]), Path(sys.argv[2]))
