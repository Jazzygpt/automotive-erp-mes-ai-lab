"""Adds one new tab to the existing Node-RED. Every other tab is left alone.

It reuses the broker and database connections Node-RED already has,
so no password is read, copied or typed.
"""
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

URL = os.getenv("NODE_RED_URL", "http://host.docker.internal:1880").rstrip("/")
HERE = Path(__file__).resolve().parent
LABEL = "Lidar scans -> MES (SIMULATED)"
TOPIC = "factory/lab/cell01/lidar/result"
ACK_TOPIC = "factory/lab/cell01/lidar/ack"


def call(method, path, body=None):
    request = urllib.request.Request(
        URL + path, method=method,
        data=None if body is None else json.dumps(body).encode(),
        headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            text = response.read()
            return json.loads(text) if text else None
    except urllib.error.HTTPError as error:
        if error.code == 401:
            sys.exit("Node-RED asks for a login, so the tab was not added.")
        sys.exit(f"Node-RED refused ({error.code}): {error.read().decode()[:300]}")
    except OSError as error:
        sys.exit(f"Cannot reach Node-RED at {URL}: {error}")


def connection(flows, config_type, user_type, setting, matches):
    """Pick a connection that a working tab already uses, preferring the OPC UA tab."""
    tabs = {n["id"]: n.get("label", "") for n in flows if n["type"] == "tab" and not n.get("disabled")}
    choices = {n["id"]: n for n in flows if n["type"] == config_type and matches(n)}
    users = [n for n in flows if n["type"] in user_type and n.get(setting) in choices
             and n.get("z") in tabs and not n.get("d")]
    users.sort(key=lambda n: "OPC UA" not in tabs[n["z"]])
    if not users:
        sys.exit(f"No working {config_type} connection found in Node-RED, so nothing was changed.")
    chosen = choices[users[0][setting]]
    print(f"   using connection '{chosen.get('name') or chosen['id']}' from tab '{tabs[users[0]['z']]}'")
    return chosen["id"]


flows = call("GET", "/flows")
existing = next((n["id"] for n in flows if n["type"] == "tab" and n.get("label") == LABEL), None)
database = connection(flows, "postgreSQLConfig", ("postgresql",), "postgreSQLConfig",
                      lambda n: n.get("database") == "manufacturing")
broker = connection(flows, "mqtt-broker", ("mqtt in", "mqtt out"), "broker", lambda n: True)


def node(id_, type_, name, x, y, wires, **more):
    return {"id": "zlidar-" + id_, "type": type_, "name": name, "x": x, "y": y,
            "wires": [["zlidar-" + w for w in group] for group in wires], **more}


def function(id_, name, file, x, y, wires):
    return node(id_, "function", name, x, y, wires, func=(HERE / file).read_text(),
                outputs=len(wires), timeout=0, noerr=0, initialize="", finalize="", libs=[])


def debug(id_, name, x, y, complete):
    return node(id_, "debug", name, x, y, [], active=True, tosidebar=True, console=False,
                tostatus=False, complete=complete, targetType="msg")


tab = {
    "label": LABEL,
    "info": "Stores simulated lidar scans in lidar.scans and lidar.slot_observations. "
            "Does not touch production counts or ERP.",
    "nodes": [
        node("in", "mqtt in", "Lidar scan from edge agent", 150, 100, [["check"]],
             topic=TOPIC, qos="1", datatype="utf8", broker=broker, nl=False, rap=False, rh=0, inputs=0),
        function("check", "Check + safe insert", "validate.js", 390, 100, [["db"], ["refused"]]),
        node("db", "postgresql", "Store in MES (lidar)", 640, 100, [["sign"]], query="",
             postgreSQLConfig=database, split=False, rowsPerMsg=1, outputs=1),
        function("sign", "Sign only if stored", "ack.js", 390, 200, [["out"]]),
        node("out", "mqtt out", "Signature back to edge agent", 650, 200, [],
             topic=ACK_TOPIC, qos="1", retain="false", broker=broker),
        debug("refused", "Refused scan", 640, 280, "payload"),
        node("catch", "catch", "Database error", 150, 280, [["error"]],
             scope=["zlidar-db"], uncaught=False),
        debug("error", "Not stored, agent will retry", 400, 340, "error.message"),
    ],
}
if existing:
    call("PUT", f"/flow/{existing}", {"id": existing, **tab})
    print(f"   updated tab '{LABEL}'")
else:
    call("POST", "/flow", tab)
    print(f"   added tab '{LABEL}'")
