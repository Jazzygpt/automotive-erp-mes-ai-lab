"""Turns stock mismatches into robot tasks, and sends the simulated robot to the approved ones.

Usage: rescan.py create <stock_check.csv>    make a task for each mismatch
       rescan.py work [--obstacle KIND]      do approved tasks until none are open
"""
import csv
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

sys.path[:0] = ["/opt/check", "/opt/robot"]
from check_stock import MISSING, RESCAN, UNRECORDED, erp_stock
from erp import ErpError, ReadOnlyErp

MES = os.getenv("MES_URL", "http://host.docker.internal:1880").rstrip("/") + "/lidar/rescan/"
PAGE = "http://localhost:1880/lidar/rescan"
DATA = Path(os.getenv("AGENT_DATA", "/data"))         # a Docker volume, so nothing is lost on exit
RESULTS = Path(os.getenv("RESULTS", "/results"))
DEMO_SOURCE = "lidar-demo-rack"


class Refused(Exception):
    """The MES understood, and said no."""


def mes(action, **body):
    """Ask the MES. Keeps trying while it cannot be reached, because every action is safe to repeat."""
    said = False
    while True:
        request = urllib.request.Request(MES + action, data=json.dumps(body).encode(), method="POST",
                                         headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=20) as r:
                if said:
                    print("   MES is back", flush=True)
                return json.load(r)
        except urllib.error.HTTPError as error:
            text = error.read().decode(errors="replace")
            if error.code == 409:
                raise Refused(json.loads(text)["error"]) from None
            problem = f"{error.code} {text[:160]}"
        except (OSError, ValueError) as error:
            problem = str(error)
        if not said:
            print(f"   MES cannot be reached, waiting ({problem})", flush=True)
            said = True
        time.sleep(3)


def create(report):
    with open(report, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    todo = [r for r in rows if r["result"] in (MISSING, UNRECORDED, RESCAN)]
    if not todo:
        print("   ERP and lidar agree everywhere, so there is nothing to send the robot to")
        return
    a = mes("create", source_id=DEMO_SOURCE, scan_id=rows[0]["scan_id"], work_order=rows[0]["work_order"],
            items=[{"slot": r["slot"], "problem": r["result"], "erp_qty": float(r["erp_qty"])} for r in todo])
    print(f"   mismatches: {a['asked']}   new tasks: {a['created']}   already open: {a['asked'] - a['created']}")


def worker_name():
    """Stays the same after a crash, so a restarted worker gets its own task back."""
    f = DATA / "worker"
    if not f.exists():
        f.write_text("robot-sim-" + uuid.uuid4().hex[:8])
    return f.read_text()


class Agent:
    """The existing Rust edge agent: it keeps the scan on disk until the MES signs for it."""
    def __enter__(self):
        (DATA / "inbox").mkdir(parents=True, exist_ok=True)
        env = dict(os.environ, INBOX=str(DATA / "inbox"), REJECTED=str(DATA / "rejected"),
                   OUTBOX_DB=str(DATA / "outbox.sqlite3"), RETRY_SECONDS="3",
                   MQTT_CLIENT_ID="zebline-robot-edge")
        env.pop("LD_LIBRARY_PATH", None)
        self.log = open(RESULTS / "agent.log", "w")
        self.process = subprocess.Popen(["edge-agent"], stdout=self.log, stderr=self.log, env=env)
        return self

    def __exit__(self, *_):
        self.process.terminate()
        self.process.wait()

    def send(self, scan):
        part = DATA / "inbox" / (scan["scan_id"] + ".part")
        part.write_text(json.dumps(scan))
        part.rename(part.with_suffix(".json"))


def compare(task, order_company={}):
    """Read ERP again and close the task. If ERP is down, the task stays on hold with the scan kept."""
    try:
        erp = ReadOnlyErp()
        if task["work_order"] not in order_company:
            order_company[task["work_order"]] = erp.trace(task["work_order"])["company"]
        qty = erp_stock(erp, [task["slot_id"]], order_company[task["work_order"]])[task["slot_id"]]
    except ErpError as error:
        print(f"   {task['slot_id']}  on hold, the scan is kept: {error}", flush=True)
        return False
    done = mes("finish", task_id=task["task_id"], erp_qty=qty)["task"]
    print(f"   {done['slot_id']}  robot saw {done['robot_state']}.  {done['status'].replace('_', ' ')}: {done['conclusion']}", flush=True)
    return True


def do(task, me, agent, obstacle):
    from run_robot import run
    slot = task["slot_id"]
    print(f"   {slot}  approved by {task['decided_by']}. Robot is on its way", flush=True)
    out = RESULTS / f"task_{task['task_id']}"
    run([slot], obstacle, 18, out)
    answer = out / f"check_{slot}.json"
    if not answer.exists():
        print(f"   {slot}  the robot gave no answer (try {task['attempts']} of 3)", flush=True)
        return
    answer = json.loads(answer.read_text())
    agent.send(answer["scan"])
    said = False
    while True:                                       # the MES answers "stored" only once it has the scan
        a = mes("scanned", task_id=task["task_id"], worker=me, scan_id=answer["scan"]["scan_id"], reason=answer["reason"])
        if a["stored"]:
            break
        if agent.process.poll() is not None:
            sys.exit(f"   The delivery agent stopped. The reason is in {agent.log.name}")
        if list((DATA / "rejected").glob(answer["scan"]["scan_id"] + "*")):
            sys.exit(f"   The delivery agent refused the scan. The reason is in {agent.log.name}")
        if not said:
            print(f"   {slot}  scan done, waiting for the MES to sign for it", flush=True)
            said = True
        time.sleep(1)
    if a["task"]["status"] == "NEEDS_PERSON":
        print(f"   {slot}  NEEDS PERSON: {a['task']['conclusion']}", flush=True)
    else:
        compare(a["task"])


def work(obstacle):
    me, waiting_for = worker_name(), None
    RESULTS.mkdir(parents=True, exist_ok=True)
    with Agent() as agent:
        next_erp_try = 0
        while True:
            tasks = mes("list")
            held = [t for t in tasks if t["status"] == "SCANNED"]
            if held and time.time() >= next_erp_try:
                if not all([compare(t) for t in held]):
                    next_erp_try = time.time() + 30
            task = mes("claim", worker=me)["task"]
            if task:
                do(task, me, agent, obstacle)
                continue
            tasks = mes("list")
            still = {s: sum(t["status"] == s for t in tasks) for s in ("WAITING", "RUNNING", "SCANNED")}
            if not any(still.values()):
                print("   No open tasks left")
                return
            if still["WAITING"] and still != waiting_for:
                print(f"   Waiting for your decision on {still['WAITING']} task(s): {PAGE}", flush=True)
            waiting_for = still
            time.sleep(2)


if __name__ == "__main__":
    try:
        if len(sys.argv) == 3 and sys.argv[1] == "create":
            create(sys.argv[2])
        elif len(sys.argv) in (2, 4) and sys.argv[1] == "work":
            work(sys.argv[3] if len(sys.argv) == 4 else "none")
        else:
            sys.exit(__doc__)
    except Refused as error:
        sys.exit(f"   The MES refused: {error}")
    except KeyboardInterrupt:
        sys.exit("\n   Stopped. Open tasks are kept in the MES")
