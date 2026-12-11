"""Small, dependency-free helpers for local inspection records."""
import json
import sqlite3
import time


def jpeg_from_chunks(chunks, limit=4_000_000):
    buf = bytearray()
    started = time.monotonic()
    for chunk in chunks:
        if time.monotonic() - started > 15:
            raise TimeoutError('Camera frame timed out')
        buf.extend(chunk)
        start = buf.find(b'\xff\xd8')
        end = buf.find(b'\xff\xd9', start + 2) if start >= 0 else -1
        if end >= 0:
            frame = bytes(buf[start:end+2])
            if len(frame) > limit:
                raise ValueError('Camera image too large; lower DroidCam resolution')
            return frame
        if len(buf) > limit + 8192:
            raise ValueError('Camera response too large')
    raise ValueError('No JPEG frame in camera response')


def outcome(detections, expected, threshold):
    return 'DETECTED' if any(d['label'] == expected and d['confidence'] >= threshold
                             for d in detections) else 'NOT_DETECTED'


class Store:
    def __init__(self, path):
        self.path = str(path)
        with sqlite3.connect(self.path) as db:
            db.execute('''CREATE TABLE IF NOT EXISTS inspections
                (id TEXT PRIMARY KEY, event TEXT NOT NULL, mes_confirmed INTEGER NOT NULL DEFAULT 0)''')

    def save(self, event):
        with sqlite3.connect(self.path) as db:
            cur = db.execute('INSERT OR IGNORE INTO inspections(id,event) VALUES (?,?)',
                             (event['inspection_id'], json.dumps(event, allow_nan=False)))
            return cur.rowcount == 1

    def pending(self):
        with sqlite3.connect(self.path) as db:
            return [json.loads(r[0]) for r in db.execute(
                'SELECT event FROM inspections WHERE mes_confirmed=0 ORDER BY rowid LIMIT 25')]

    def confirm(self, key):
        with sqlite3.connect(self.path) as db:
            db.execute('UPDATE inspections SET mes_confirmed=1 WHERE id=?', (key,))

    def counts(self):
        with sqlite3.connect(self.path) as db:
            total, confirmed = db.execute('SELECT count(*),coalesce(sum(mes_confirmed),0) FROM inspections').fetchone()
            return {'saved': total, 'mes_confirmed': confirmed}
