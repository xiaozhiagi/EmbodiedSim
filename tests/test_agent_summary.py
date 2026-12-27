import json
from unittest.mock import Mock

from scripts.sim_mcp import TaskSessions
from src.client import SimClient
from test_sim_server import server


def test_summary_paging_and_minimization():
    sdk = Mock()
    sdk.list_simulations.return_value = [dict(simulation_id=str(i), name='demo', step=i,
        status='idle' if i % 2 else 'finished', console_url='private', future_debug_field='private')
        for i in range(45)]
    adapter = TaskSessions(sdk, False)
    assert len(adapter.manage('simulation_list', None, {})['simulations']) == 20
    result = adapter.call_tool('simulation_list', dict(status='active', offset=1, limit=1), False)
    assert result['structuredContent'] == dict(total=22, simulations=[dict(
        simulation_id='3', name='demo', step=3, status='idle')])
    assert 'private' not in json.dumps(result)


def test_control_and_summary_channels():
    with server() as url:
        sdk = SimClient(url)
        owner, other = TaskSessions(sdk, True), TaskSessions(sdk, True)
        def call(adapter, action, **args):
            response = adapter.call_tool('simulation_' + action, args, action not in ('list', 'get'))
            data = response['structuredContent']
            assert json.loads(response['content'][0]['text']) == data
            for key in ('console_url', 'session_id', 'created_at', 'source', 'lifecycle_lease', '#console'):
                assert key not in json.dumps(response)
            return data
        try:
            task = call(owner, 'create', name='demo')
            sid = task['simulation_id']
            assert sdk.get_simulation(sid)['console_url'].endswith('#console')
            args = dict(simulation_id=sid)
            assert call(owner, 'get', **args)['control']['can_acquire']
            call(owner, 'acquire_control', **args)
            assert call(owner, 'get', **args)['control']['held_by_me']
            assert call(other, 'get', **args)['control'] == dict(held_by_me=False, occupied=True, can_acquire=False)
            call(owner, 'pause', **args)
            call(owner, 'resume', **args)
            call(owner, 'finish', **args)
            assert not call(owner, 'get', **args)['control']['can_acquire']
            assert call(other, 'list')['total'] == 1
        finally:
            owner.close()
            other.close()
