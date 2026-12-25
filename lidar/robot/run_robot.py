"""Starts the simulated warehouse, sends the robot to the slots you ask for, then stops everything.

Usage: run_robot.py <slot> [<slot> ...] [--obstacle none|view:<slot>|detour|wall|lost] [--seed N] [--out folder]
"""
import argparse
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).parent


def run(slots, obstacle="none", seed=18, out="/data/robot-run"):
    out = Path(out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("check_*.json"):
        old.unlink()                              # never show an old answer as a new one
    subprocess.run(["rack_sim", str(seed), "0.03", "0"], cwd=out, check=True, stdout=subprocess.DEVNULL)
    subprocess.run([sys.executable, HERE / "make_world.py", out, obstacle], check=True)
    with open(out / "simulator.log", "w") as log:
        sim = subprocess.Popen(["ros2", "launch", str(HERE / "bringup.launch.py"), f"folder:={out}"],
                               stdout=log, stderr=log, start_new_session=True)
        try:
            job = subprocess.Popen([sys.executable, HERE / "check_slot.py", out, *slots])
            while job.poll() is None:
                time.sleep(0.5)
                if sim.poll() is not None:
                    job.kill()
                    print(f"   The simulation stopped by itself. The reason is in {log.name}")
                    return 1
            for s in slots:                       # the system Python has the drawing tools
                if (out / f"check_{s}.json").exists():
                    subprocess.run(["/usr/bin/python3", HERE / "picture.py", out, s], check=False,
                                   env={"PATH": "/usr/bin:/bin", "HOME": "/tmp"})
            return job.returncode
        finally:
            for s in (signal.SIGINT, signal.SIGKILL):
                try:
                    os.killpg(sim.pid, s)
                    sim.wait(15)
                except (ProcessLookupError, subprocess.TimeoutExpired):
                    pass


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("slots", nargs="+")
    p.add_argument("--obstacle", default="none")
    p.add_argument("--seed", type=int, default=18)
    p.add_argument("--out", default="/data/robot-run")
    a = p.parse_args()
    sys.exit(run(a.slots, a.obstacle, a.seed, a.out))
