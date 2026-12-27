"""模拟 HTTP 边界，不启动仿真服务。"""

import base64
import io
import json
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from src.client import SimClient, SimError


def obs(episode, step):
    return dict(episode_id=episode, step=step, sim_time=step / 10, state=[1, 2], extra=True)


def reply(value):
    return io.BytesIO(json.dumps(value).encode())


def session(episode=1):
    return reply(dict(session_id='s1', spec={'dim': 4}, observation=obs(episode, 3)))


class TestSimClient(unittest.TestCase):
    def setUp(self):
        mock = patch('urllib.request.urlopen')
        self.http = mock.start()
        self.addCleanup(mock.stop)

    def request(self, index):
        return self.http.call_args_list[index].args[0]

    def body(self, index):
        return json.loads(self.request(index).data)

    def test_controller(self):
        result = dict(obs(2, 1), applied_action=[0.25])
        self.http.side_effect = [session(), reply(obs(1, 4)), reply(obs(2, 0)),
                                 reply(result), io.BytesIO()]
        with SimClient().connect() as env:
            self.assertEqual(env.spec, {'dim': 4})
            self.assertEqual(env.observe(), obs(1, 4))
            initial, info = env.reset()
            self.assertEqual(initial, obs(2, 0))
            self.assertEqual(info['episode_id'], 2)
            current, reward, terminated, truncated, info = env.step([0.25])
            self.assertEqual(current, result)
            self.assertEqual((reward, terminated, truncated), (0.0, False, False))
            self.assertEqual(info['step'], 1)
        env.close()
        with self.assertRaises(SimError):
            env.observe()
        root = 'http://127.0.0.1:20110/sessions'
        self.assertEqual([(c.args[0].get_method(), c.args[0].full_url)
                          for c in self.http.call_args_list], [
            ('POST', root), ('GET', root + '/s1/observe'), ('POST', root + '/s1/reset'),
            ('POST', root + '/s1/step'), ('DELETE', root + '/s1')])
        self.assertEqual(self.body(0), {'world_id': 'panda-tabletop', 'role': 'controller'})
        reset, step = self.body(2), self.body(3)
        first, second = reset.pop('request_id'), step.pop('request_id')
        self.assertTrue(first and second and first != second)
        self.assertEqual(reset, dict(episode_id=1, expected_step=4, seed=0, jitter=0.005))
        self.assertEqual(step, dict(episode_id=2, expected_step=0, action=[0.25]))

    def test_timeout_retry(self):
        self.http.side_effect = [session(), URLError(TimeoutError()), reply(obs(1, 4)),
                                 TimeoutError(), reply(obs(2, 0)), reply({})]
        with SimClient().connect() as env:
            env.step([1])
            env.reset(seed=42, jitter=0)
        for i in (1, 3):
            self.assertTrue(self.body(i)['request_id'])
            self.assertEqual(self.request(i).data, self.request(i + 1).data)
            self.assertEqual(self.request(i).full_url, self.request(i + 1).full_url)
        self.assertEqual(self.body(3)['expected_step'], 4)
        self.assertEqual(self.body(3)['seed'], 42)

    def test_late_responses(self):
        # 同回合旧快照和重置前的旧回合都不能改变下一次写入。
        for old, new in [(1, 2), ('z', 'a')]:
            with self.subTest(episode=old):
                self.http.side_effect = [session(old), reply(obs(new, 0)), reply(obs(new, 5)),
                                         reply(obs(new, 1)), reply(obs(old, 99)),
                                         reply(obs(new, 6)), reply({})]
                with SimClient().connect() as env:
                    env.reset()
                    env.observe()
                    env.observe()
                    env.observe()
                    env.step([0])
                self.assertEqual(self.body(-2)['episode_id'], new)
                self.assertEqual(self.body(-2)['expected_step'], 5)

    def test_observer(self):
        self.http.side_effect = [session(), reply(obs(1, 5)), reply({})]
        with SimClient('http://example.test/').connect('world', 'observer') as env:
            self.assertEqual(env.observe(), obs(1, 5))
            with self.assertRaises(SimError):
                env.step([0])
            with self.assertRaises(SimError):
                env.reset()
        self.assertEqual(self.body(0), dict(world_id='world', role='observer'))
        self.assertEqual(self.http.call_count, 3)

    def test_render(self):
        import numpy as np

        rgb = np.arange(12, dtype=np.uint8).reshape(2, 2, 3)
        depth = np.array([[1.25, 2.5]], dtype=np.float32)

        def frame(array):
            return reply(dict(episode_id=1, step=3, sim_time=0.3, shape=array.shape,
                              dtype=str(array.dtype), data=base64.b64encode(array.tobytes()).decode()))

        self.http.side_effect = [session(), frame(rgb), frame(depth), reply({})]
        with SimClient().connect(role='observer') as env:
            np.testing.assert_array_equal(env.render(), rgb)
            image = env.render('wrist 1', 'depth')
            self.assertEqual(image.dtype, depth.dtype)
            np.testing.assert_array_equal(image, depth)
        self.assertEqual(self.request(1).get_method(), 'GET')
        self.assertEqual(self.request(1).selector, '/sessions/s1/render?camera=overhead&mode=rgb')
        self.assertEqual(self.request(2).selector, '/sessions/s1/render?camera=wrist+1&mode=depth')

    def test_errors_and_cleanup(self):
        conflict = HTTPError('http://example.test', 409, 'Conflict', {}, reply({'error': 'stale'}))
        self.http.side_effect = [session(), conflict, reply({'error': 'expired'}), reply({})]
        with self.assertRaisesRegex(SimError, 'expired'):
            with SimClient().connect() as env:
                with self.assertRaisesRegex(SimError, 'stale'):
                    env.step([0])
                env.observe()
        self.assertEqual(self.request(-1).get_method(), 'DELETE')

    def test_session_creation_not_retried(self):
        self.http.side_effect = TimeoutError()
        with self.assertRaises(SimError):
            SimClient().connect()
        self.http.assert_called_once()
