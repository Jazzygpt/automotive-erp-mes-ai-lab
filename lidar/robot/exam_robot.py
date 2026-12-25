"""Marks the robot against the answer key it never sees.

Usage: exam_robot.py [racks] [folder]      about 6 minutes per rack, plus 3 for the obstacles
Part 1: every slot on different racks. Part 2: obstacles the robot was not told about.
"""
import json
import sys
from collections import Counter
from pathlib import Path

from run_robot import run

SLOTS = [f"R{r}C{c}" for r in (1, 2, 3) for c in (1, 2, 3, 4)]


def answers(folder, slots):
    for s in slots:
        f = folder / f"check_{s}.json"
        yield s, json.loads(f.read_text()) if f.exists() else None


def main(racks=3, folder="/data/robot-exam"):
    folder, total, wrong, errors, seconds, matches = Path(folder), Counter(), [], [], [], []
    for seed in range(201, 201 + racks):              # new racks, not the demo rack
        out = folder / f"rack{seed}"
        print(f"\n   Rack {seed}", flush=True)
        run(SLOTS, "none", seed, out)
        truth = {s["id"]: s["occupied"] for s in json.loads((out / "truth.json").read_text())["slots"]}
        for s, a in answers(out, SLOTS):
            state = a["scan"]["slots"][0]["state"] if a else "NO ANSWER"
            right = state == ("OCCUPIED" if truth[s] else "EMPTY")
            total["right" if right else state if state in ("UNKNOWN", "NO ANSWER") else "WRONG"] += 1
            if a:
                seconds.append(a["sim_seconds"])
                if a["position_error_m"] is not None:
                    errors.append(a["position_error_m"])
                if a["map_match"] is not None:
                    matches.append(a["map_match"])
            if not right:
                wrong.append((seed, s, state))

    print("\n   Obstacles (demo rack)", flush=True)
    tests = [("Stack in front of the slot", "view:R2C1", "R2C1", "UNKNOWN"),
             ("Pallet on the route, room to go round", "detour", "R2C3", "OCCUPIED"),
             ("Aisle completely closed", "wall", "R2C1", "UNKNOWN"),
             ("Robot starts 1 m from where it thinks", "lost", "R2C2", "UNKNOWN or EMPTY")]
    lines = [f"Slots checked: {sum(total.values())} on {racks} racks",
             f"  right {total['right']}   wrong {total['WRONG']}   UNKNOWN {total['UNKNOWN']}   no answer {total['NO ANSWER']}",
             *(f"  rack {a} {b}: {c}" for a, b, c in wrong)]
    if errors:
        lines.append(f"Robot's own idea of its position: average {100 * sum(errors) / len(errors):.1f} cm out, "
                     f"worst {100 * max(errors):.1f} cm")
    if matches:
        lines.append(f"Lowest map match in these runs: {min(matches):.2f}")
    if seconds:
        lines.append(f"Time for one check: average {sum(seconds) / len(seconds):.0f} s, longest {max(seconds):.0f} s (simulated time)")
    for name, obstacle, slot, expected in tests:
        out = folder / obstacle.replace(":", "_")
        run([slot], obstacle, 18, out)
        a = dict(answers(out, [slot]))[slot]
        got = a["scan"]["slots"][0]["state"] if a else "NO ANSWER"
        ok = got in expected.split(" or ")
        total["bad"] += not ok
        lines.append(f"{name}: {got} {'as expected' if ok else 'EXPECTED ' + expected}"
                     + (f" ({a['reason']})" if a and a["reason"] else ""))
    report = "\n".join(lines)
    (folder / "robot_result.txt").write_text(report + "\n")
    print("\n   " + report.replace("\n", "\n   "))
    return 1 if total["WRONG"] or total["bad"] or total["NO ANSWER"] else 0


if __name__ == "__main__":
    sys.exit(main(int(sys.argv[1]) if len(sys.argv) > 1 else 3, *sys.argv[2:3]))
