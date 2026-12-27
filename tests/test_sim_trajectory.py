"""自由控制轨迹的格式、提交语义和真实 HTTP 回放。"""

import json
import threading
import unittest
from http.server import HTTPServer
from unittest.mock import Mock

import numpy as np

from src.client import SimClient
from src.sessions import Sessions
from src.trajectory import RecordedWorld, replay, validate_trace
from src.world import PandaWorld
from scripts.sim_server import Handler


class TraceTests(unittest.TestCase):
    def test_validate_before_reset(self):
        zero = [0.] * 4
        trace = dict(seed=0, jitter=.005, actions=[zero], applied_actions=[zero],
                     states=[zero, zero], times=[0., .02])
        validate_trace(trace)
        env = Mock()
        for bad in (None, {}, dict(trace, seed=True), dict(trace, seed=-1),
                    dict(trace, jitter=.036), dict(trace, jitter=float('nan')),
                    dict(trace, actions=[[0, True, 0, 1]]), dict(trace, actions=[[0]*3]),
                    dict(trace, applied_actions=[]), dict(trace, applied_actions=[[np.inf]*4]),
                    dict(trace, states=[zero]), dict(trace, states=[zero, [np.nan]*4]),
                    dict(trace, times=[0]), dict(trace, times=[0, np.inf]),
                    dict(trace, times=[0, 0])):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                replay(env, bad)
        env.reset.assert_not_called()

    def test_forwarding(self):
        base = Mock()
        base.observe.return_value = dict(state=[0]*4, step=0, sim_time=0.)
        world = RecordedWorld(base)
        base.reset.assert_not_called()
        for key in ('spec', 'model', 'data'):
            self.assertIs(getattr(world, key), getattr(base, key))
        self.assertIs(world.render('wrist', 'depth'), base.render.return_value)
        base.render.assert_called_once_with('wrist', 'depth')
        world.close()
        base.close.assert_called_once_with()


class PandaTrajectoryTests(unittest.TestCase):
    def setUp(self):
        self.world = RecordedWorld(PandaWorld())
        self.addCleanup(self.world.close)

    def test_commit_and_reset(self):
        w = self.world
        initial = w.observe()['state']
        self.assertEqual(w.export(), dict(seed=0, jitter=.005, actions=[],
                         applied_actions=[], states=[initial], times=[0.]))
        raw = np.array([-.03, .04, 0., 2.])
        frame = w.step(raw)
        raw[:] = 0
        frame['state'][0] = 99
        frame['applied_action'][0] = 99
        snapshot = w.export()
        self.assertEqual(snapshot['actions'], [[-.03, .04, 0., 2.]])
        np.testing.assert_allclose(snapshot['applied_actions'], [[-.006, .008, 0, 1]])
        self.assertEqual(snapshot['states'], [initial, w.observe()['state']])
        self.assertEqual(snapshot['times'], [0., frame['sim_time']])
        with self.assertRaises(ValueError):
            w.step([True, 0, 0, 1])
        with self.assertRaises(ValueError):
            w.reset(seed=-1)
        self.assertEqual(w.export(), snapshot)
        snapshot['states'][0][0] = 99
        self.assertEqual(w.export()['states'][0], initial)
        reset = w.reset(np.int64(17), .035)
        self.assertEqual(w.export(), dict(seed=17, jitter=.035, actions=[],
                         applied_actions=[], states=[reset['state']], times=[0.]))
        validate_trace(w.export())

    def test_http_replay(self):
        # 仅绑定本机临时端口，通过真实会话重置和推进 MuJoCo。
        server = HTTPServer(('127.0.0.1', 0), Handler)
        self.addCleanup(server.server_close)
        server.sessions = Sessions(self.world)
        thread = threading.Thread(target=server.serve_forever, args=(.01,))
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        client = SimClient(f'http://127.0.0.1:{server.server_port}')
        with client.connect() as env:
            env.reset(seed=42, jitter=.01)
            for action in ([0, 0, -.02, 2], [.001, 0, 0, .5], [0, 0, .002, 1]):
                env.step(action)
            trace = json.loads(json.dumps(self.world.export(), allow_nan=False))
            report = replay(env, trace)
            self.assertEqual(report['steps'], 3)
            self.assertLess(report['max_state_error'], 1e-10)
            self.assertLess(report['max_time_error'], 1e-12)
            self.assertEqual(self.world.export()['actions'], trace['actions'])
            for index in (0, 2):
                changed = self.world.export()
                changed['states'][index][0] += .125
                self.assertAlmostEqual(replay(env, changed)['max_state_error'], .125)
