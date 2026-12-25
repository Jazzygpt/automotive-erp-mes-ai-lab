"""Stands in for Node-RED + the MES database. Stores each scan once, then signs for it.

Usage: pretend_mes.py <database> [signatures_to_lose]
"""
import json
import os
import sqlite3
import sys

import paho.mqtt.client as mqtt

TOPIC = "factory/lab/cell01/lidar/result"
ACK_TOPIC = "factory/lab/cell01/lidar/ack"
lose = int(sys.argv[2]) if len(sys.argv) > 2 else 0

db = sqlite3.connect(sys.argv[1], check_same_thread=False)
db.execute("CREATE TABLE IF NOT EXISTS scans (event_id TEXT PRIMARY KEY, event TEXT NOT NULL)")
db.execute("CREATE TABLE IF NOT EXISTS arrivals (event_id TEXT NOT NULL)")
db.commit()


def on_message(client, _userdata, message):
    global lose
    text = message.payload.decode()
    event_id = json.loads(text)["event_id"]
    with db:    # commits before we sign
        db.execute("INSERT INTO arrivals VALUES (?)", (event_id,))
        db.execute("INSERT INTO scans VALUES (?, ?) ON CONFLICT DO NOTHING", (event_id, text))
    if lose > 0:
        lose -= 1       # stored it, but the signature never gets back
        return
    client.publish(ACK_TOPIC, json.dumps({"event_id": event_id, "stored": True}), qos=1)


client = mqtt.Client(client_id="pretend-mes")
client.on_connect = lambda c, *_: c.subscribe(TOPIC, qos=1)
client.on_message = on_message
client.reconnect_delay_set(1, 1)
client.connect_async("localhost", int(os.getenv("MQTT_PORT", "1883")), keepalive=5)
client.loop_forever(retry_first_connection=True)
