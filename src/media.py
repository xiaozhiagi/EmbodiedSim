"""Bounded JPEG snapshot cache. IDs are opaque and never used as paths."""
import json
import sqlite3
import time
from io import BytesIO
from pathlib import Path
from threading import RLock
from uuid import uuid4

from PIL import Image


class MediaManager:
    def __init__(self, directory, base_url, *, ttl=86400, max_bytes=1073741824, clock=time.time):
        path = Path(directory)
        path.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.base_url = base_url.rstrip('/')
        self.ttl, self.max_bytes, self.clock = ttl, max_bytes, clock
        self.lock = RLock()
        self.db = sqlite3.connect(path / 'snapshots.sqlite3', check_same_thread=False)
        with self.db:
            self.db.execute('''CREATE TABLE IF NOT EXISTS images (
                id TEXT PRIMARY KEY, task TEXT NOT NULL, frame TEXT UNIQUE NOT NULL,
                created REAL NOT NULL, size INTEGER NOT NULL, jpeg BLOB NOT NULL)''')
            self.db.execute('CREATE INDEX IF NOT EXISTS oldest ON images(created)')
            self.db.execute('CREATE INDEX IF NOT EXISTS by_task ON images(task)')
        self.cleanup()

    def close(self):
        with self.lock:
            self.db.close()

    def _prune(self, now, reserve=0):
        self.db.execute('DELETE FROM images WHERE created<=?', (now-self.ttl,))
        used = self.db.execute('SELECT COALESCE(SUM(size),0) FROM images').fetchone()[0]
        if used + reserve <= self.max_bytes:
            return
        for rowid, size in self.db.execute('SELECT rowid,size FROM images ORDER BY created,rowid').fetchall():
            self.db.execute('DELETE FROM images WHERE rowid=?', (rowid,))
            used -= size
            if used + reserve <= self.max_bytes:
                break

    def cleanup(self):
        with self.lock, self.db:
            self._prune(self.clock())

    def delete_simulation(self, simulation_id):
        with self.lock, self.db:
            self.db.execute('DELETE FROM images WHERE task=?', (simulation_id,))

    def get(self, media_id):
        with self.lock:
            row = self.db.execute('SELECT jpeg FROM images WHERE id=? AND created>?',
                                  (media_id, self.clock()-self.ttl)).fetchone()
            return row[0] if row else None

    def put(self, simulation_id, episode_id, step, camera, rgb, parameters=None):
        params = parameters or {}
        frame = json.dumps([simulation_id, episode_id, step, camera, params],
                           sort_keys=True, allow_nan=False)
        with self.lock, self.db:
            now = self.clock()
            row = self.db.execute('SELECT id FROM images WHERE frame=? AND created>?',
                                  (frame, now-self.ttl)).fetchone()
            if row:
                media_id = row[0]
            else:
                buf = BytesIO()
                Image.fromarray(rgb).save(buf, 'JPEG', quality=92)
                data = buf.getvalue()
                if len(data) > self.max_bytes:
                    raise ValueError('Snapshot exceeds the cache limit')
                self._prune(now, len(data))
                media_id = uuid4().hex
                self.db.execute('INSERT INTO images VALUES (?,?,?,?,?,?)',
                                (media_id, simulation_id, frame, now, len(data), data))
        height, width = rgb.shape[:2]
        return dict(camera=camera, width=width, height=height, mime_type='image/jpeg',
                    url=f'{self.base_url}/api/media/{media_id}.jpg', **params)
