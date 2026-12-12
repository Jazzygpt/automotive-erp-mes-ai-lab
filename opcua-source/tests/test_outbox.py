import tempfile
import unittest
from pathlib import Path
from uuid import uuid4
from opcua_lab.model import make_sample
from opcua_lab.outbox import Outbox
from opcua_lab.transport import matches_ack


class OutboxTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'outbox.db'
        self.store = Outbox(self.path)
        self.session = str(uuid4())

    def sample(self, seq=1):
        return make_sample(self.session, seq, seq, 0, 'RUN', 2, 'cell01-opcua-sim', 'cell01', 'MFG-WO-2026-00003')

    def test_restart_duplicate_and_confirm(self):
        sample = self.sample()
        saved = self.store.capture(sample, 'opc.tcp://source:4840')
        self.assertIsNone(self.store.capture(sample, 'opc.tcp://source:4840'))
        restarted = Outbox(self.path)
        self.assertEqual(restarted.pending(), [saved])
        restarted.confirm(saved['event_id'])
        self.assertEqual(restarted.pending(), [])
        self.assertEqual(restarted.counts()['retained_confirmed'], 1)

    def test_gap_is_recorded_but_never_filled(self):
        self.store.capture(self.sample(1), 'endpoint')
        event = self.store.capture(self.sample(5), 'endpoint')
        self.assertEqual(event['gap_before'], 3)
        self.assertFalse(event['baseline'])
        self.assertEqual(len(self.store.pending()), 2)

    def test_new_session_resets_baseline(self):
        first = self.store.capture(self.sample(90), 'endpoint')
        self.session = str(uuid4())
        second = self.store.capture(self.sample(0), 'endpoint')
        self.assertTrue(second['baseline'])
        self.assertEqual(second['gap_before'], 0)
        self.assertNotEqual(first['event_id'], second['event_id'])

    def test_identity_conflict_rejected(self):
        sample = self.sample()
        self.store.capture(sample, 'endpoint')
        sample['good_count'] = 9
        with self.assertRaises(ValueError): self.store.capture(sample, 'endpoint')

    def test_capacity_failure_does_not_advance_cursor(self):
        store = Outbox(self.path, max_pending=1)
        first = store.capture(self.sample(1), 'endpoint')
        with self.assertRaises(RuntimeError): store.capture(self.sample(2), 'endpoint')
        store.confirm(first['event_id'])
        third = store.capture(self.sample(3), 'endpoint')
        self.assertEqual(third['gap_before'], 1)

    def test_invalid_counter_rejected(self):
        sample = self.sample()
        sample['good_count'] = -1
        with self.assertRaises(ValueError): self.store.capture(sample, 'endpoint')

    def test_bad_or_unrelated_ack_does_not_confirm(self):
        self.assertFalse(matches_ack('{"event_id":"id","stored":true}', True, 'id'))
        self.assertFalse(matches_ack('{"event_id":"other","stored":true}', False, 'id'))
        self.assertFalse(matches_ack('{"event_id":"id","stored":"true"}', False, 'id'))
        self.assertFalse(matches_ack('bad', False, 'id'))
        self.assertTrue(matches_ack('{"event_id":"id","stored":true}', False, 'id'))


if __name__ == '__main__': unittest.main()
