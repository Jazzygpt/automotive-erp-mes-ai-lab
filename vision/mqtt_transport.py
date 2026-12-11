"""MQTT transport with a database-level acknowledgement."""
import os
import json
import threading
from uuid import uuid4

def deliver(event, timeout=20):
    import paho.mqtt.client as mqtt
    connected, subscribed, committed = threading.Event(), threading.Event(), threading.Event()
    ack_topic = os.getenv('MQTT_ACK_TOPIC', 'factory/lab/cell01/inspection/ack')
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id='inspection-' + uuid4().hex[:12])
    if os.getenv('MQTT_USERNAME'):
        client.username_pw_set(os.environ['MQTT_USERNAME'], os.getenv('MQTT_PASSWORD', ''))
    if os.getenv('MQTT_TLS', 'false').lower() == 'true':
        client.tls_set()

    def on_connect(c, userdata, flags, code, properties):
        if code == 0:
            connected.set()
            c.subscribe(ack_topic, qos=1)

    def on_subscribe(c, userdata, mid, codes, properties):
        if all(not code.is_failure for code in codes):
            subscribed.set()

    def on_message(c, userdata, msg):
        try:
            ack = json.loads(msg.payload)
            if not msg.retain and ack.get('inspection_id') == event['inspection_id'] and ack.get('stored') is True:
                committed.set()
        except (ValueError, AttributeError):
            pass

    client.on_connect, client.on_subscribe, client.on_message = on_connect, on_subscribe, on_message
    client.connect(os.getenv('MQTT_HOST', 'localhost'), int(os.getenv('MQTT_PORT', '1883')), 60)
    client.loop_start()
    try:
        if not connected.wait(timeout) or not subscribed.wait(timeout):
            raise TimeoutError("MQTT connection/ack subscription failed")
        info = client.publish(os.getenv('MQTT_TOPIC', 'factory/lab/cell01/inspection/result'),
                              json.dumps(event, allow_nan=False), qos=1, retain=False)
        info.wait_for_publish(timeout=timeout)
        if not info.is_published() or not committed.wait(timeout):
            raise TimeoutError("No database acknowledgement; result remains queued")
    finally:
        client.disconnect()
        client.loop_stop()
