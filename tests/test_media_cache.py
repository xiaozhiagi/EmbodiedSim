from pathlib import PurePosixPath

import numpy as np

from src.media import MediaManager


def test_snapshot_persistence_and_limits(tmp_path):
    now = 1000
    base = 'http://192.168.1.2:20110'
    rgb = np.zeros((48, 64, 3), dtype=np.uint8)

    def store(task, step):
        item = cache.put(task, 'episode', step, 'wrist', rgb)
        return PurePosixPath(item['url']).stem

    cache = MediaManager(tmp_path, base, ttl=10, clock=lambda: now)
    try:
        first = store('one', 1)
        data = cache.get(first)
        assert data.startswith(b'\xff\xd8')
        assert store('one', 1) == first
    finally:
        cache.close()

    cache = MediaManager(tmp_path, base, ttl=10, clock=lambda: now, max_bytes=2*len(data))
    try:
        assert cache.get(first) == data
        now += 1
        other = store('two', 1)
        assert first != other
        now += 1
        third = store('one', 2)
        assert cache.get(first) is None
        assert cache.get(other) and cache.get(third)
        cache.delete_simulation('one')
        assert cache.get(third) is None and cache.get(other) == data
        now += 10
        assert cache.get(other) is None
        cache.cleanup()
        assert store('two', 1) != other
    finally:
        cache.close()
