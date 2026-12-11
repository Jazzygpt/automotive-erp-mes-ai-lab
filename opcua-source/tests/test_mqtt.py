"""Real MQTT broker, explicit test ack responder; not a PostgreSQL integration test."""
import asyncio
import json
import os
import socket
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4
import paho.mqtt.client as mqtt
from amqtt.broker import Broker
from opcua_lab.model import make_sample
from opcua_lab.outbox import Outbox
from opcua_lab.transport import deliver


class MQTTTests(unittest.IsolatedAsyncioTestCase):
    async def test_missing_ack_keeps_event_then_retry_confirms(self):
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0)); port=sock.getsockname()[1]
        broker=Broker({'listeners':{'default':{'type':'tcp','bind':f'127.0.0.1:{port}'}},
                       'plugins':{'amqtt.plugins.authentication.AnonymousAuthPlugin':{'allow_anonymous':True}}})
        await broker.start()
        responder=mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,client_id='explicit-test-ack-responder')
        subscribed=threading.Event()
        responder.on_connect=lambda c,u,f,rc,p: c.subscribe('test/opcua/result',qos=1)
        responder.on_subscribe=lambda *args: subscribed.set()
        def respond(c,u,message):
            event=json.loads(message.payload)
            c.publish('test/opcua/ack',json.dumps({'event_id':event['event_id'],'stored':True}),qos=1)
        responder.on_message=respond
        try:
            with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,{
                'MQTT_HOST':'127.0.0.1','MQTT_PORT':str(port),'MQTT_USERNAME':'','MQTT_TLS':'false',
                'MQTT_TOPIC':'test/opcua/result','MQTT_ACK_TOPIC':'test/opcua/ack'}):
                store=Outbox(Path(tmp)/'outbox.db')
                sample=make_sample(str(uuid4()),1,1,0,'RUN',2,'test-source','test-cell','')
                event=store.capture(sample,'test endpoint')
                with self.assertRaises(TimeoutError):
                    await asyncio.to_thread(deliver,event,1.5)
                self.assertEqual(store.counts()['pending'],1)
                responder.connect('127.0.0.1',port); responder.loop_start()
                self.assertTrue(await asyncio.to_thread(subscribed.wait,3))
                await asyncio.to_thread(deliver,event,3)
                store.confirm(event['event_id'])
                self.assertEqual(store.counts()['pending'],0)
                # Replay exact payload; a second acknowledgement is accepted.
                await asyncio.to_thread(deliver,event,3)
        finally:
            responder.disconnect(); responder.loop_stop()
            await broker.shutdown()


if __name__=='__main__': unittest.main()
