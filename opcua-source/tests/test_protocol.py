"""Runs a real local OPC UA server/client; no PLC hardware is involved."""
import asyncio
import json
import logging
import socket
import tempfile
import unittest
from pathlib import Path
from asyncua import Client, ua
from opcua_lab.source import build_server
from opcua_lab.model import NAMESPACE, make_sample
from opcua_lab.collector import Handler
from opcua_lab.outbox import Outbox

logging.getLogger('asyncua').setLevel(logging.CRITICAL)


class ProtocolTests(unittest.IsolatedAsyncioTestCase):
    async def test_real_subscription_and_read_only_source(self):
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            port = sock.getsockname()[1]
        endpoint = f'opc.tcp://127.0.0.1:{port}/zebline/'
        server, nodes, session = await build_server(endpoint)
        with tempfile.TemporaryDirectory() as tmp:
            store = Outbox(Path(tmp) / 'outbox.db')
            async with server:
                async with Client(endpoint) as client:
                    idx = await client.get_namespace_index(NAMESPACE)
                    cell = client.get_node(ua.NodeId('Cell01', idx))
                    self.assertGreaterEqual(len(await cell.get_children()), 8)
                    sample_node = client.get_node(ua.NodeId('Cell01.Sample', idx))
                    # The collector requires read/subscription access only.
                    with self.assertRaises(ua.UaStatusCodeError):
                        await sample_node.write_value('unauthorised test write')
                    sub = await client.create_subscription(50, Handler(store, endpoint))
                    await sub.subscribe_data_change(sample_node)
                    sample = make_sample(session, 1, 1, 0, 'RUN', 2, 'cell01-opcua-sim', 'cell01', 'MFG-WO-2026-00003')
                    await nodes['Sample'].write_value(json.dumps(sample))
                    for _ in range(40):
                        if any(e['sequence'] == 1 for e in store.pending()): break
                        await asyncio.sleep(0.05)
                    recorded = [e for e in store.pending() if e['sequence'] == 1]
                    self.assertEqual(len(recorded), 1)
                    self.assertTrue(recorded[0]['simulated'])
                    self.assertEqual(recorded[0]['ua_status'], 'Good')
                    self.assertEqual(recorded[0]['work_order'], 'MFG-WO-2026-00003')
                    await sub.delete()


if __name__ == '__main__': unittest.main()
