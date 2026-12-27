"""用真实 Panda 场景验证世界接口和拒绝动作后的轨迹。"""
import json
import unittest

import mujoco as mj
import numpy as np

from src.world import PandaWorld


class TestPandaWorld(unittest.TestCase):
    def setUp(self):
        self.world = PandaWorld()
        self.addCleanup(self.world.close)

    def test_reset_and_observe(self):
        w = self.world
        self.assertIsInstance(w.model, mj.MjModel)
        self.assertIsInstance(w.data, mj.MjData)
        initial = w.observe()
        self.assertEqual(set(initial), {'state', 'step', 'sim_time'})
        self.assertEqual(initial['step'], 0)
        self.assertEqual(initial['sim_time'], 0.)
        self.assertIsInstance(initial['state'], list)
        self.assertEqual(len(initial['state']), 4)
        np.testing.assert_allclose(initial['state'][:3], w.data.site('tcp').xpos)
        self.assertAlmostEqual(initial['state'][3], 1.)
        home = w.data.qpos.copy()
        w.reset(seed=17, jitter=.035)
        self.assertFalse(np.array_equal(home, w.data.qpos))
        w.step([0, 0, -.005, 0])
        reset = w.reset()
        self.assertEqual(json.loads(json.dumps(reset, allow_nan=False)), initial)
        np.testing.assert_array_equal(home, w.data.qpos)

    def test_control_period_and_limits(self):
        w = self.world
        for i in range(1, 12):
            result = w.step(np.array([-.03, .04, 0, 2]))
            self.assertIs(type(result['step']), int)
            self.assertEqual(result['step'], i)
            self.assertAlmostEqual(result['sim_time'], .02 * i)
            self.assertEqual(result['sim_time'], w.data.time)
            self.assertEqual(json.loads(json.dumps(result, allow_nan=False)), result)
            np.testing.assert_allclose(result.pop('applied_action'), [-.006, .008, 0, 1])
            self.assertEqual(result, w.observe())
        self.assertEqual(w.step([0, 0, 0, -1])['applied_action'][3], 0)
        self.assertEqual(w.data.ctrl[7], 0.)

    def test_invalid_inputs(self):
        w = self.world
        w.step([0, 0, -.005, .5])
        before = w.observe()
        for action in ([True, 0, 0, 1], [0, 0, 0, np.bool_(False)],
                       [0, np.nan, 0, 1], [0, 0, 0, np.inf], [0] * 6, [0] * 3, None):
            with self.subTest(action=action), self.assertRaises(ValueError):
                w.step(action)
            self.assertEqual(w.observe(), before)
        for kwargs in ({'seed': True}, {'seed': -1}, {'seed': .5}, {'jitter': False},
                       {'jitter': np.nan}, {'jitter': -.001}, {'jitter': .036}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                w.reset(**kwargs)
            self.assertEqual(w.observe(), before)

    def check_rejection(self, action, count, message):
        w = self.world
        for _ in range(count):
            w.step(action)
        before = w.observe()
        physics = np.r_[w.data.qpos, w.data.qvel, w.data.ctrl]
        with self.assertRaisesRegex(ValueError, message):
            w.step(action)
        self.assertEqual(w.observe(), before)
        np.testing.assert_array_equal(physics, np.r_[w.data.qpos, w.data.qvel, w.data.ctrl])

        # 反向退一步，与未插入失败动作的轨迹逐项对比。
        back = [-v for v in action[:3]] + [.5]
        actual = w.step(back)
        physics = np.r_[w.data.qpos, w.data.qvel, w.data.ctrl]
        w.reset()
        for _ in range(count):
            w.step(action)
        self.assertEqual(actual, w.step(back))
        np.testing.assert_array_equal(physics, np.r_[w.data.qpos, w.data.qvel, w.data.ctrl])

    def test_workspace_uses_commanded_waypoint(self):
        # 实测 TCP 仍有跟踪误差，但第 13 个指令路点已超过 0.65 米。
        self.check_rejection([0, 0, .01, 1], 12, 'workspace')

    def test_failed_ik_does_not_change_next_solution(self):
        self.check_rejection([.01, 0, 0, 1], 13, 'IK')

    def test_render(self):
        w = self.world
        before = w.observe()
        for camera in ('overhead', 'wrist'):
            rgb = w.render(camera, 'rgb')
            depth = w.render(camera, 'depth')
            self.assertEqual(rgb.shape, (240, 320, 3))
            self.assertEqual(rgb.dtype, np.uint8)
            self.assertEqual(depth.shape, (240, 320))
            self.assertEqual(depth.dtype, np.float32)
            self.assertTrue(np.all(np.isfinite(depth) & (depth > 0)))
        with self.assertRaises(ValueError):
            w.render('unknown', 'rgb')
        with self.assertRaises(ValueError):
            w.render('wrist', 'segmentation')
        self.assertEqual(before, w.observe())
        w.close()
