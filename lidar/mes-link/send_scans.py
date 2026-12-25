"""Scans simulated racks and sends them to the real lab MES through the edge agent.

Usage: send_scans.py [how_many]
Set RACK_SEED to scan one particular rack, and SOURCE_ID to name the scanner.
"""
import json
import os
import random
import sqlite3
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

count = int(sys.argv[1]) if len(sys.argv) > 1 else 20
if not 1 <= count <= 1000:
    sys.exit("Choose between 1 and 1000 scans")
data = Path(os.getenv("AGENT_DATA", "/data"))       # a Docker volume, so nothing is lost on exit
inbox = data / "inbox"
inbox.mkdir(parents=True, exist_ok=True)
os.environ.update(INBOX=str(inbox), REJECTED=str(data / "rejected"),
                  OUTBOX_DB=str(data / "outbox.sqlite3"), RETRY_SECONDS="3")
os.chdir("/tmp")

run = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")
seed = os.getenv("RACK_SEED")
source = os.getenv("SOURCE_ID", "rack-sim")
start = random.randrange(1, 1_000_000)
print(f"   scanning {count} simulated rack(s) (3 cm noise, one object in the aisle)", flush=True)
for n in range(1, count + 1):
    subprocess.run(["rack_sim", seed or str(start + n), "0.03", "1"], check=True, stdout=subprocess.DEVNULL)
    subprocess.run(["slot_detect"], check=True)
    scan = {
        "schema_version": "zebline.lidar.scan.v1", "scan_id": f"{run}-{n:04d}",
        "scanned_at": datetime.now(timezone.utc).isoformat(),
        "source_id": source, "cell_id": "cell01", "simulated": True,
        "slots": json.loads(Path("result.json").read_text())["slots"],
    }
    part = inbox / f"{run}-{n:04d}.part"
    part.write_text(json.dumps(scan))
    part.rename(part.with_suffix(".json"))

with open("agent.log", "w") as log:
    agent = subprocess.Popen(["edge-agent"], stdout=log, stderr=log)
signed = waiting = 0
try:
    end = time.time() + 60
    while time.time() < end and agent.poll() is None:
        time.sleep(0.5)
        if not Path(os.environ["OUTBOX_DB"]).exists() or list(inbox.glob("*.json")):
            continue
        db = sqlite3.connect(os.environ["OUTBOX_DB"], timeout=10)
        try:
            waiting = db.execute("SELECT count(*) FROM events WHERE confirmed = 0").fetchone()[0]
            signed = db.execute("SELECT count(*) FROM events WHERE confirmed = 1 "
                                "AND json_extract(event, '$.scan_id') LIKE ?", (run + "-%",)).fetchone()[0]
        except sqlite3.OperationalError:
            continue
        finally:
            db.close()
        if signed == count and waiting == 0:
            break
finally:
    agent.terminate()
    agent.wait()
print(f"   signed for by the MES: {signed} of {count}   still waiting: {waiting}")
if signed != count or waiting:
    print("   Nothing is lost: unsigned scans stay saved and are sent on the next run.")
    print("   Agent log:\n" + "".join(Path("agent.log").read_text().splitlines(keepends=True)[-10:]))
    sys.exit(1)
