"""用虚拟世界和手动时钟验证会话协议，不启动物理引擎。"""

import base64
import unittest

import numpy as np

from src.sessions import Sessions


class FakeWorld:
    spec = {'world_id': 'panda-tabletop', 'action_dim': 1}

    def __init__(self):
        self.n = 3
        self.actions = []
        self.resets = []
        # 非连续视图可以区分物理布局与 C 顺序。
        self.image = np.arange(18, dtype=np.uint8).reshape(2, 3, 3)[:, ::-1]

    def observe(self):
        return {'step': self.n, 'sim_time': self.n / 10, 'state': [self.n]}

    def step(self, action):
        if action != [1]:
            raise ValueError('bad action')
        self.actions.append(action)
        self.n += 1
        return self.observe()

    def reset(self, seed, jitter):
        if seed < 0:
            raise ValueError('bad seed')
        self.resets.append((seed, jitter))
        self.n = 0
        return self.observe()

    def render(self, camera, mode):
        if (camera, mode) != ('overhead', 'rgb'):
            raise ValueError('bad camera or mode')
        return self.image


class SessionTests(unittest.TestCase):
    def setUp(self):
        self.now = 0
        self.world = FakeWorld()
        self.api = Sessions(self.world, lease_seconds=10, clock=lambda: self.now)
        self.path, self.initial = self.connect()
        self.step = dict(episode_id=self.initial['episode_id'], expected_step=3,
                         request_id='move', action=[1])
        self.reset = dict(episode_id=self.initial['episode_id'], expected_step=3,
                          request_id='reset', seed=7, jitter=False)

    def call(self, method, path, body=None, status=200):
        code, result = self.api.dispatch(method, path, {} if body is None else body)
        self.assertEqual(code, status, result)
        if status >= 400:
            self.assertEqual(set(result), {'error'})
            self.assertIsInstance(result['error'], str)
        return result

    def connect(self, role='controller'):
        result = self.call('POST', '/sessions', {'role': role, 'world_id': 'panda-tabletop'})
        self.assertEqual(result['spec'], self.world.spec)
        return '/sessions/' + result['session_id'], result['observation']

    def test_connect_disconnect(self):
        self.assertTrue(self.call('GET', '/health')['ok'])
        self.assertEqual(self.initial['step'], 3)
        frame = self.call('POST', self.path + '/step', self.step)
        self.call('DELETE', self.path)
        self.call('GET', self.path + '/observe', status=404)
        self.assertEqual(self.connect()[1], frame)
        self.assertEqual(self.world.resets, [])

    def test_lease(self):
        observer, frame = self.connect('observer')
        self.assertEqual(frame, self.initial)
        self.call('POST', observer + '/step', self.step, 403)
        self.call('POST', observer + '/reset', self.reset, 403)
        self.now = 6
        self.call('GET', self.path + '/observe')
        self.now = 11
        self.call('GET', observer + '/observe')
        self.call('POST', '/sessions', {'role': 'controller', 'world_id': 'panda-tabletop'}, 409)
        self.now = 16
        new, frame = self.connect()
        self.assertEqual(frame, self.initial)
        self.call('POST', self.path + '/step', self.step, 403)
        self.call('DELETE', self.path)
        moved = self.call('POST', new + '/step', self.step)
        self.assertEqual(self.call('GET', observer + '/observe'), moved)

    def test_step_replay_and_conflicts(self):
        path = self.path + '/step'
        moved = self.call('POST', path, self.step)
        self.assertEqual(moved['step'], 4)
        moved['state'].clear()
        self.assertEqual(self.call('POST', path, self.step)['state'], [4])
        self.call('POST', path, dict(self.step, action=[2]), 409)
        self.call('POST', path, dict(self.step, request_id='late'), 409)
        self.call('POST', self.path + '/reset', dict(self.reset, request_id='move', expected_step=4), 409)
        self.assertEqual(self.world.actions, [[1]])
        self.assertEqual(self.world.resets, [])

    def test_reset_replay_and_old_episode(self):
        path = self.path + '/reset'
        frame = self.call('POST', path, self.reset)
        self.assertNotEqual(frame['episode_id'], self.initial['episode_id'])
        self.assertEqual(frame['step'], 0)
        self.assertEqual(self.call('POST', path, self.reset), frame)
        self.call('POST', path, dict(self.reset, seed=8), 409)
        self.call('POST', self.path + '/step', dict(self.step, expected_step=0), 409)
        self.assertEqual(self.world.resets, [(7, False)])
        self.assertEqual(self.connect('observer')[1], frame)

    def test_invalid_writes(self):
        for op, body in [('step', self.step), ('reset', self.reset)]:
            for key in body:
                with self.subTest(operation=op, missing=key):
                    incomplete = body.copy()
                    del incomplete[key]
                    self.call('POST', self.path + '/' + op, incomplete, 400)
        self.call('POST', self.path + '/step', dict(self.step, expected_step=True), 400)
        self.call('POST', self.path + '/step', dict(self.step, action=[]), 400)
        self.call('POST', self.path + '/reset', dict(self.reset, seed=-1), 400)
        self.assertEqual(self.call('GET', self.path + '/observe'), self.initial)
        self.assertEqual(self.world.resets, [])
        self.assertEqual(self.world.actions, [])

    def test_render(self):
        observer, frame = self.connect('observer')
        image = self.call('GET', observer + '/render?mode=rgb&camera=overhead')
        for key in ('episode_id', 'step', 'sim_time'):
            self.assertEqual(image[key], frame[key])
        self.assertEqual(image['shape'], [2, 3, 3])
        self.assertEqual(image['dtype'], 'uint8')
        self.assertEqual(base64.b64decode(image['data']), self.world.image.tobytes(order='C'))
        self.call('GET', observer + '/render?camera=bad&mode=rgb', status=400)

    def test_invalid_routes_and_sessions(self):
        self.call('POST', '/sessions', {'world_id': 'other', 'role': 'observer'}, 400)
        self.call('POST', '/sessions', {'world_id': 'panda-tabletop', 'role': 'other'}, 400)
        self.call('GET', self.path + '/step', status=404)
        self.call('GET', '/sessions/unknown/observe', status=404)
