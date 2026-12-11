"""Subscribe to a real OPC UA endpoint; persist and forward coherent samples."""
import asyncio
import json
import logging
import os
from asyncua import Client, ua
from .model import NAMESPACE
from .outbox import Outbox
from .transport import deliver

log = logging.getLogger("zebline.collector")


class Handler:
    def __init__(self, outbox, endpoint):
        self.outbox, self.endpoint = outbox, endpoint

    async def datachange_notification(self, node, value, data):
        try:
            status = data.monitored_item.Value.StatusCode
            if not status.is_good():
                raise ValueError("Bad OPC UA quality; sample not accepted")
            if not isinstance(value, str) or len(value) > 100000:
                raise ValueError("Invalid OPC UA sample size/type")
            sample = json.loads(value)
            event = await asyncio.to_thread(self.outbox.capture, sample, self.endpoint, status.name)
            if event:
                log.info("Captured seq=%s gap_before=%s baseline=%s", event["sequence"], event["gap_before"], event["baseline"])
        except Exception as exc:
            log.error("Sample not captured: %s", type(exc).__name__)


async def collect(outbox, endpoint):
    while True:
        try:
            async with Client(endpoint, timeout=5) as client:
                idx = await client.get_namespace_index(NAMESPACE)
                sample = client.get_node(ua.NodeId("Cell01.Sample", idx))
                subscription = await client.create_subscription(250, Handler(outbox, endpoint))
                await subscription.subscribe_data_change(sample, queuesize=100)
                log.info("OPC UA subscription active; collector is read-only")
                while True:
                    await asyncio.sleep(2)
                    await client.check_connection()
                    # An actual read also detects a connection that silently went away.
                    await client.get_node(ua.ObjectIds.Server_ServerStatus_CurrentTime).read_value()
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            log.warning("OPC UA disconnected (%s); reconnect in 3s. Unobserved changes are not recovered.", type(exc).__name__)
            await asyncio.sleep(3)


async def forward(outbox):
    while True:
        pending = await asyncio.to_thread(outbox.pending)
        for event in pending:
            try:
                await asyncio.to_thread(deliver, event)
                await asyncio.to_thread(outbox.confirm, event["event_id"])
                log.info("MES confirmed event_id=%s sequence=%s", event["event_id"], event["sequence"])
            except Exception as exc:
                log.warning("Delivery pending (%s); retry in 5s", type(exc).__name__)
                break
        await asyncio.sleep(5 if not pending else 1)


async def run():
    outbox = Outbox(os.getenv("OUTBOX_PATH", "/data/outbox.sqlite3"))
    endpoint = os.getenv("OPCUA_ENDPOINT", "opc.tcp://opcua-source:4840/zebline/")
    log.info("Startup outbox: %s", outbox.counts())
    await asyncio.gather(collect(outbox, endpoint), forward(outbox))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    logging.getLogger("asyncua").setLevel(logging.WARNING)
    asyncio.run(run())
