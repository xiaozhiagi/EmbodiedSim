import pytest

from src.client import SimClient, SimError
from src.sessions import Sessions, WORLD_ID
from src.trajectory import RecordedWorld
from src.world import PandaWorld
from test_sim_server import server


def test_action_batch_http():
    with server() as url, SimClient(url).connect() as env:
        initial = env.call_tool('robot_state', {})['structuredContent']
        start = initial['tcp']['target_position']
        result = env.call_tool('execute_action_chunk', {'actions': [[0, 0, -.001, 1]] * 50,
                                                       'execution_horizon': 25})['structuredContent']
        assert result['success'] and result['actions_executed'] == result['actions_discarded'] == 25
        assert result['end_step'] == 25 and result['sim_time_advanced'] == pytest.approx(.5)
        assert result['tcp']['target_position'][2] == pytest.approx(start[2] - .025)
        with pytest.raises(SimError, match='Displacement'):
            env.call_tool('execute_action_chunk', {'actions': [[0, 0, -.001, 1], [.01, .01, 0, 1]],
                                                  'execution_horizon': 1})
        assert env.observe()['step'] == 25
        result = env.call_tool('move_to', dict(x=start[0], y=start[1], z=start[2]-.01))['structuredContent']
        assert result['success'], result
        result = env.call_tool('set_gripper', {'opening': .5, 'mode': 'until_stable'})['structuredContent']
        assert result['success'], result
        assert result['steps_executed'] > 1


def test_cancel_and_retry_do_not_replay():
    world = RecordedWorld(PandaWorld())
    try:
        sessions = Sessions(world)
        _, session = sessions.dispatch('POST', '/sessions', dict(world_id=WORLD_ID, role='controller'))
        path = '/sessions/' + session['session_id'] + '/tools/call'
        request = dict(name='simulation_step', arguments={'steps': 50}, episode_id=sessions.episode_id,
                       expected_step=0, request_id='batch')
        def call(body):
            code, result = sessions.dispatch('POST', path, body)
            assert code == 200, result
            return result['structuredContent']
        assert call(request)['action_pending']
        sessions.advance_action()
        assert call(request)['step'] == 1
        assert call(dict(name='cancel_motion',arguments={}))['motion_cancelled']
        assert sessions.controlled
        end = call(request)
        assert not end['success'] and end['termination_reason'] == 'cancelled'
        assert end['steps_executed'] == 1
        assert call(request) == end
        sessions.advance_action()
        assert world.observe()['step'] == 1
        assert len(world.export()['actions']) == 1
    finally:
        world.close()
