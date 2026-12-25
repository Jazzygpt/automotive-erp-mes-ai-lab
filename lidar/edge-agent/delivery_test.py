"""Tries hard to make the edge agent lose or double a scan, then counts.

Everything is simulated: pretend rack, real detector, real MQTT broker, pretend MES.
"""
import json
import os
import random
import signal
import sqlite3
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
work = Path(tempfile.mkdtemp(prefix="lidar_delivery_"))
os.chdir(work)
PORT = os.environ.setdefault("MQTT_PORT", "18883")
os.environ["RETRY_SECONDS"] = "1"
inbox = work / "inbox"
inbox.mkdir()
Path("broker.conf").write_text(f"listener {PORT} 127.0.0.1\nallow_anonymous true\npersistence false\n")
logs = open("log.txt", "w")
running, expected = {}, {}

COMMANDS = {
    "broker": ["mosquitto", "-c", "broker.conf"],
    "mes": [sys.executable, str(HERE / "pretend_mes.py"), "mes.sqlite3"],
    "agent": ["edge-agent"],
}


def start(name, *extra):
    running[name] = subprocess.Popen(COMMANDS[name] + list(extra), stdout=logs, stderr=logs)


def kill(name):
    """Pull the plug: no chance to tidy up."""
    running[name].send_signal(signal.SIGKILL)
    running[name].wait()


def drop_in_inbox(name, text):
    """Write under a temporary name first, so the agent never sees half a file."""
    part = inbox / (name + ".part")
    part.write_text(text)
    part.rename(inbox / (name + ".json"))


def new_scans(count):
    for _ in range(count):
        n = len(expected) + 1
        subprocess.run(["rack_sim", str(n), "0.03", "1"], check=True, stdout=subprocess.DEVNULL)
        subprocess.run(["slot_detect"], check=True)
        scan = {
            "schema_version": "zebline.lidar.scan.v1",
            "scan_id": f"scan-{n:05d}",
            "scanned_at": datetime.now(timezone.utc).isoformat(),
            "source_id": "rack-sim", "cell_id": "cell01", "simulated": True,
            "slots": json.loads(Path("result.json").read_text())["slots"],
        }
        expected[scan["scan_id"]] = scan
        drop_in_inbox(scan["scan_id"], json.dumps(scan))


def ask(database, sql):
    if not Path(database).exists():
        return []
    db = sqlite3.connect(database, timeout=10)
    try:
        return db.execute(sql).fetchall()
    except sqlite3.OperationalError:
        return []       # not created yet
    finally:
        db.close()


def stored():
    return len(ask("mes.sqlite3", "SELECT 1 FROM scans"))


def wait_until_delivered(seconds=60):
    end = time.time() + seconds
    while time.time() < end:
        waiting = ask("outbox.sqlite3", "SELECT 1 FROM events WHERE confirmed = 0")
        if stored() >= len(expected) and not waiting and not list(inbox.glob("*.json")):
            return
        time.sleep(0.2)


def step(title):
    print(f"\n{title}", flush=True)


def report(note=""):
    print(f"   sent {len(expected)}, stored in MES {stored()} {note}", flush=True)


try:
    for name in COMMANDS:
        start(name)

    step("1. Normal day")
    new_scans(10)
    wait_until_delivered()
    report()

    step("2. Network goes down for a while")
    kill("broker")
    new_scans(10)
    time.sleep(2)
    report("<- network down, results waiting on disk")
    start("broker")
    wait_until_delivered()
    report("<- network back")

    step("3. MES goes down, network still up")
    kill("mes")
    new_scans(10)
    time.sleep(2)
    report("<- MES down")
    start("mes")
    wait_until_delivered()
    report("<- MES back")

    step("4. MES down again, and the plug pulled on the agent 5 times while scans arrive")
    kill("mes")
    for _ in range(5):
        new_scans(3)
        time.sleep(random.uniform(0, 0.4))
        kill("agent")
        new_scans(1)
        start("agent")
    report("<- only copy is in the agent's logbook")
    start("mes")
    wait_until_delivered()
    report("<- MES back")

    step("5. MES stores 5 scans but its signatures get lost, and one old scan is sent again")
    kill("mes")
    start("mes", "5")
    new_scans(10)
    drop_in_inbox("repeat", json.dumps(expected["scan-00001"]))
    wait_until_delivered()
    report()

    step("6. Three bad results: cut off, impossible state, old ID with changed contents")
    good = json.dumps(expected["scan-00002"])
    changed = json.loads(good)
    changed["slots"][0]["dots"] += 1
    drop_in_inbox("bad-cut-off", good[: len(good) // 2])
    drop_in_inbox("bad-state", good.replace("OCCUPIED", "MAYBE").replace("scan-00002", "scan-bad"))
    drop_in_inbox("bad-changed", json.dumps(changed))
    end = time.time() + 15
    while list(inbox.glob("*.json")) and time.time() < end:
        time.sleep(0.2)
    time.sleep(1)
    rejected = len(list(Path("rejected").glob("*.json")))
    print(f"   rejected {rejected} of 3")
finally:
    for name in running:
        if running[name].poll() is None:
            kill(name)

# Compare what the MES holds with what we sent, field by field
rows = [json.loads(r[0]) for r in ask("mes.sqlite3", "SELECT event FROM scans")]
arrivals = len(ask("mes.sqlite3", "SELECT 1 FROM arrivals"))
unconfirmed = len(ask("outbox.sqlite3", "SELECT 1 FROM events WHERE confirmed = 0"))
got = {}
doubled = 0
for row in rows:
    row.pop("event_id")
    doubled += row["scan_id"] in got
    got[row["scan_id"]] = row
missing = len(expected.keys() - got.keys())
altered = sum(got[k] != v for k, v in expected.items() if k in got)
extra = len(got.keys() - expected.keys())
passed = not (missing or doubled or altered or extra or unconfirmed) and rejected == 3

print("\n---------------- FINAL COUNT ----------------")
print(f"Scans sent:              {len(expected)}")
print(f"Stored in pretend MES:   {len(rows)}")
print(f"Missing:                 {missing}")
print(f"Doubled:                 {doubled}   ({arrivals - len(rows)} repeat deliveries arrived and were ignored)")
print(f"Changed on the way:      {altered}")
print(f"Still unsigned:          {unconfirmed}")
print(f"Bad results blocked:     {rejected} of 3")
print("RESULT:                  " + ("PASS" if passed else "FAIL"))
if not passed:
    logs.flush()
    print("\nLast log lines:\n" + "".join(Path("log.txt").read_text().splitlines(keepends=True)[-30:]))
sys.exit(0 if passed else 1)
