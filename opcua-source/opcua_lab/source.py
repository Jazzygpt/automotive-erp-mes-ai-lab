"""Deterministic PLC-style simulator with read-only OPC UA variables."""
import asyncio
import json
import logging
import os
from uuid import uuid4
from asyncua import Server, ua
from .model import NAMESPACE, make_sample

log = logging.getLogger("zebline.source")


async def build_server(endpoint, interval=2.0, source_id="cell01-opcua-sim", cell_id="cell01", work_order=""):
    server = Server()
    await server.init()
    server.set_endpoint(endpoint)
    server.set_server_name("Zebline simulated assembly cell - read only")
    server.set_security_policy([ua.SecurityPolicyType.NoSecurity])
    idx = await server.register_namespace(NAMESPACE)
    obj = await server.nodes.objects.add_object(ua.NodeId("Cell01", idx), "Cell01")
    session = str(uuid4())
    initial = make_sample(session, 0, 0, 0, "RUN", interval, source_id, cell_id, work_order)
    values = {
        "Sample": (json.dumps(initial), ua.VariantType.String),
        "GoodCount": (0, ua.VariantType.Int64), "RejectCount": (0, ua.VariantType.Int64),
        "State": ("RUN", ua.VariantType.String), "Sequence": (0, ua.VariantType.Int64),
        "SessionId": (session, ua.VariantType.String), "WorkOrder": (work_order, ua.VariantType.String),
        "IdealCycleMs": (int(interval * 1000), ua.VariantType.Int64),
    }
    nodes = {}
    for name, (value, variant_type) in values.items():
        nodes[name] = await obj.add_variable(ua.NodeId("Cell01." + name, idx), name, ua.Variant(value, variant_type))
        # Deliberately never call set_writable(): clients cannot operate the source.
    return server, nodes, session


async def run():
    interval = float(os.getenv("SOURCE_INTERVAL_SECONDS", "2"))
    if not 0.5 <= interval <= 60:
        raise ValueError("SOURCE_INTERVAL_SECONDS must be 0.5 to 60")
    endpoint = os.getenv("SOURCE_ENDPOINT", "opc.tcp://0.0.0.0:4840/zebline/")
    source_id = os.getenv("SOURCE_ID", "cell01-opcua-sim")
    cell_id = os.getenv("CELL_ID", "cell01")
    work_order = os.getenv("WORK_ORDER", "")
    server, nodes, session = await build_server(endpoint, interval, source_id, cell_id, work_order)
    good = reject = sequence = 0
    async with server:
        log.info("SIMULATED source ready: %s; namespace=%s; session=%s", endpoint, NAMESPACE, session)
        while True:
            await asyncio.sleep(interval)
            sequence += 1
            state = "DOWN" if sequence % 20 in (17, 18, 19) else "RUN"
            if state == "RUN":
                if sequence % 10 == 0:
                    reject += 1
                else:
                    good += 1
            sample = make_sample(session, sequence, good, reject, state, interval, source_id, cell_id, work_order)
            for name, value in (("GoodCount", good), ("RejectCount", reject), ("Sequence", sequence)):
                await nodes[name].write_value(ua.Variant(value, ua.VariantType.Int64))
            await nodes["State"].write_value(state)
            # Publish one coherent sample after updating browsable scalar tags.
            await nodes["Sample"].write_value(json.dumps(sample, allow_nan=False))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    logging.getLogger("asyncua").setLevel(logging.WARNING)
    asyncio.run(run())
