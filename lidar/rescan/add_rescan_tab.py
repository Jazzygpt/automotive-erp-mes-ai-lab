"""Adds one Node-RED tab for robot rescan tasks. Every other tab is left alone.

It reuses the database connection of the lidar tab, so no password is read, copied or typed.
"""
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

URL = os.getenv("NODE_RED_URL", "http://host.docker.internal:1880").rstrip("/")
HERE = Path(__file__).resolve().parent
LABEL = "Robot rescan tasks (SIMULATED)"
LIDAR_TAB = "Lidar scans -> MES (SIMULATED)"


def call(method, path, body=None):
    request = urllib.request.Request(URL + path, method=method, data=None if body is None else json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            text = response.read()
            return json.loads(text) if text else None
    except urllib.error.HTTPError as error:
        sys.exit(f"   Node-RED refused ({error.code}): {error.read().decode()[:300]}")
    except OSError as error:
        sys.exit(f"   Cannot reach Node-RED at {URL}: {error}")


flows = call("GET", "/flows")
tabs = {n["id"]: n["label"] for n in flows if n["type"] == "tab"}
database = next((n["postgreSQLConfig"] for n in flows
                 if n["type"] == "postgresql" and tabs.get(n.get("z")) == LIDAR_TAB), None)
if not database:
    sys.exit("   The lidar tab is not in Node-RED yet. Run mes-link\\connect_mes.cmd first.")


def node(id_, type_, name, x, y, wires, **more):
    return {"id": "zrescan-" + id_, "type": type_, "name": name, "x": x, "y": y,
            "wires": [["zrescan-" + w for w in group] for group in wires], **more}


def function(id_, name, code, x, y, wires):
    return node(id_, "function", name, x, y, wires, func=code, outputs=len(wires), timeout=0, noerr=0,
                initialize="", finalize="", libs=[])


page = ("msg.headers = {'Content-Type': 'text/html; charset=utf-8', 'X-Frame-Options': 'DENY', 'Cache-Control': 'no-store'};\n"
        f"msg.payload = {json.dumps((HERE / 'page.html').read_text(encoding='utf-8'))};\nreturn msg;")
tab = {
    "label": LABEL,
    "info": "Approval page: /lidar/rescan. The rules are in the database functions lidar.rescan_*.",
    "nodes": [
        node("open", "http in", "Approval page", 140, 80, [["page"]], url="/lidar/rescan", method="get", upload=False, swaggerDoc=""),
        function("page", "Page", page, 380, 80, [["send"]]),
        node("in", "http in", "Task action", 140, 180, [["route"]], url="/lidar/rescan/:action", method="post", upload=False, swaggerDoc=""),
        function("route", "Allowed action?", (HERE / "route.js").read_text(), 380, 180, [["db"], ["send"]]),
        node("db", "postgresql", "MES task functions", 620, 160, [["reply"]], query="", postgreSQLConfig=database,
             split=False, rowsPerMsg=1, outputs=1),
        function("reply", "Answer", (HERE / "reply.js").read_text(), 840, 160, [["send"]]),
        node("send", "http response", "Send", 1040, 160, [], statusCode="", headers={}),
        node("catch", "catch", "Database error", 140, 280, [["failed"]], scope=["zrescan-db"], uncaught=False),
        function("failed", "Say what failed", (HERE / "failed.js").read_text(), 380, 280, [["send"]]),
    ],
}
existing = next((i for i, label in tabs.items() if label == LABEL), None)
if existing:
    call("PUT", f"/flow/{existing}", {"id": existing, **tab})
else:
    call("POST", "/flow", tab)
print(f"   {'updated' if existing else 'added'} tab '{LABEL}'")
