import tempfile
from pathlib import Path
import unittest
from core import Store, jpeg_from_chunks, outcome


class Tests(unittest.TestCase):
    def test_jpeg_split_markers(self):
        self.assertEqual(jpeg_from_chunks([b'header\xff',b'\xd8image\xff',b'\xd9']),b'\xff\xd8image\xff\xd9')

    def test_invalid_camera_data(self):
        with self.assertRaises(ValueError): jpeg_from_chunks([b'no image'])

    def test_large_frame(self):
        with self.assertRaises(ValueError): jpeg_from_chunks([b'\xff\xd8'+b'a'*50+b'\xff\xd9'],limit=10)

    def test_presence_rule(self):
        self.assertEqual(outcome([{'label':'bottle','confidence':0.8}],'bottle',0.5),'DETECTED')
        self.assertEqual(outcome([{'label':'cup','confidence':0.8}],'bottle',0.5),'NOT_DETECTED')
        self.assertEqual(outcome([{'label':'bottle','confidence':0.2}],'bottle',0.5),'NOT_DETECTED')
        self.assertEqual(outcome([],'bottle',0.5),'NOT_DETECTED')

    def test_durable_and_duplicate_safe(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'records.sqlite3'
            s=Store(path); event={'inspection_id':'test-only-id','simulated':True}
            self.assertTrue(s.save(event)); self.assertFalse(s.save(event))
            s=Store(path)
            self.assertEqual(s.pending(),[event])
            self.assertEqual(s.counts(),{'saved':1,'mes_confirmed':0})

    def test_confirmation_keeps_local_history(self):
        with tempfile.TemporaryDirectory() as d:
            s=Store(Path(d)/'records.sqlite3'); event={'inspection_id':'test-only-id','simulated':True}
            s.save(event); s.confirm(event['inspection_id'])
            self.assertEqual(s.pending(),[])
            self.assertEqual(s.counts(),{'saved':1,'mes_confirmed':1})


if __name__=='__main__': unittest.main()
