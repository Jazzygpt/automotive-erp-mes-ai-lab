"""MQTT QoS 1 transport. PUBACK is not a MES commit acknowledgement."""
import json
import os
import threading
import time
from uuid import uuid4
import paho.mqtt.client as mqtt


def matches_ack(payload, retained, event_id):
    try:
        ack = json.loads(payload)
        return (not retained and isinstance(ack, dict) and ack.get("event_id") == event_id
                and ack.get("stored") is True)
    except (ValueError, TypeError):
        return False


def deliver(event, timeout=10):
    ready, committed = threading.Event(), threading.Event()
    ack_topic = os.getenv("MQTT_ACK_TOPIC", "factory/lab/cell01/opcua/ack")
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="zebline-opcua-" + uuid4().hex[:10])
    if os.getenv("MQTT_USERNAME"):
        client.username_pw_set(os.environ["MQTT_USERNAME"], os.getenv("MQTT_PASSWORD", ""))
    if os.getenv("MQTT_TLS", "false").lower() == "true":
        client.tls_set()
    client.connect_timeout = min(timeout, 5)

    def on_connect(c, userdata, flags, code, properties):
        if not code.is_failure:
            c.subscribe(ack_topic, qos=1)

    def on_subscribe(c, userdata, mid, codes, properties):
        if codes and all(not code.is_failure for code in codes):
            ready.set()

    def on_message(c, userdata, message):
        if matches_ack(message.payload, message.retain, event["event_id"]):
            committed.set()

    client.on_connect, client.on_subscribe, client.on_message = on_connect, on_subscribe, on_message
    deadline = time.monotonic() + timeout
    try:
        client.connect(os.getenv("MQTT_HOST", "automotive-assembly-lab-mosquitto-1"), int(os.getenv("MQTT_PORT", "1883")))
        client.loop_start()
        if not ready.wait(max(0, deadline - time.monotonic())):
            raise TimeoutError("MQTT connection/ack subscription unavailable")
        result = client.publish(os.getenv("MQTT_TOPIC", "factory/lab/cell01/opcua/result"),
                                json.dumps(event, allow_nan=False), qos=1, retain=False)
        result.wait_for_publish(timeout=max(0.01, deadline - time.monotonic()))
        if not result.is_published() or not committed.wait(max(0, deadline - time.monotonic())):
            raise TimeoutError("MES commit acknowledgement missing; sample stays queued")
    finally:
        client.disconnect()
        client.loop_stop()
