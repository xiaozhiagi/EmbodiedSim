import json
from pathlib import Path

import pytest

from src.sessions import Sessions, WORLD_ID
from src.simulations import SimulationManager
from src.trajectory import RecordedWorld, validate_trace
from src.world import PandaWorld


def test_task_lifecycle(tmp_path):
    def manager():
        return SimulationManager(Sessions(None), lambda: RecordedWorld(PandaWorld()), 8771, tmp_path, 2)

    service = manager()

    def call(method, path, status=200, **fields):
        code, data = service.dispatch(method, path, fields)
        assert code == status, data
        return data

    def connect(key, role='controller'):
        base = '/sim/' + key + '/sessions'
        return base + '/' + call('POST', base, role=role, world_id=WORLD_ID)['session_id']

    try:
        a, b = [call('POST', '/simulations', name=name)['simulation_id'] for name in ('A', 'B')]
        call('POST', '/simulations', 409, name='C')
        one, two = connect(a), connect(b)
        original = call('GET', two + '/observe')
        call('GET', one.replace(a, b) + '/observe', 404)
        task = '/simulations/' + a
        assert call('GET', task)['status'] == 'running'
        assert call('GET', task)['lifecycle_lease'] is True
        observer = connect(a, 'observer').rsplit('/', 1)[1]
        for action in ('pause', 'resume', 'finish'):
            call('POST', task + '/' + action, 403, session_id=observer)
        call('DELETE', task, 403, session_id=two.rsplit('/', 1)[1])
        lease = one.rsplit('/', 1)[1]
        state = call('GET', one + '/observe')
        move = dict(episode_id=state['episode_id'], expected_step=0, request_id='r', action=[0, 0, -.001, 1])
        call('POST', task + '/pause', session_id=lease)
        call('POST', one + '/step', 409, **move)
        call('POST', task + '/resume', session_id=lease)
        call('POST', one + '/step', **move)
        assert call('GET', two + '/observe') == original
        assert call('POST', task + '/finish', session_id=lease)['step'] == 1
        call('DELETE', task, 409, session_id=lease)
        call('POST', one + '/step', 403, **move)
        call('POST', '/sim/' + a + '/sessions', 409, role='controller', world_id=WORLD_ID)
        assert call('GET', one + '/dashboard')['controller'] is False
        call('POST', '/simulations', name='C')
    finally:
        service.close()
    validate_trace(json.loads((tmp_path / (a + '.json')).read_text())['snapshot']['trace'])
    service = manager()
    assert len(call('GET', '/simulations')['simulations']) == 1
    frame = call('GET', connect(a, 'observer') + '/dashboard')
    assert frame['step'] == 1 and set(frame['images']) == {'overhead', 'wrist'}
    call('DELETE', task)
    call('GET', task, 404)
    assert not list(tmp_path.iterdir())
