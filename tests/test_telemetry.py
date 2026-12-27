"""Read-only telemetry tests using the Panda MuJoCo scene."""

import json
import math
import unittest

import mujoco as mj
import numpy as np

from src.trajectory import RecordedWorld
from src.world import PandaWorld


class TestTelemetry(unittest.TestCase):
    def setUp(self):
        self.world = PandaWorld()
        self.addCleanup(self.world.close)

    def test_schema_units_and_waypoint(self):
        w = self.world
        initial = w.telemetry()
        self.assertEqual(set(initial), {'tcp', 'gripper', 'unexpected_collision'})
        self.assertEqual(set(initial['tcp']), {'position', 'target_position', 'speed_m_s',
                                               'position_error_m', 'stable'})
        self.assertEqual(set(initial['gripper']), {'opening', 'target_opening', 'width_m',
                                                   'stable', 'left_contact', 'right_contact',
                                                   'same_body'})
        self.assertEqual(initial['tcp']['position'], initial['tcp']['target_position'])
        self.assertEqual(initial['tcp']['speed_m_s'], 0.)
        self.assertEqual(initial['gripper']['target_opening'], 1.)
        self.assertAlmostEqual(initial['gripper']['width_m'], .08)
        np.testing.assert_allclose(w.data.site('tcp').xmat.reshape(3, 3),
                                   w.spec['tcp_rotation_matrix'], atol=1e-6)

        frame = w.step([-.03, .04, 0., -2.])
        current = w.telemetry()
        tcp, gripper = current['tcp'], current['gripper']
        np.testing.assert_allclose(tcp['target_position'],
                                   np.array(initial['tcp']['position']) + [-.006, .008, 0.])
        self.assertEqual(tcp['position'], frame['state'][:3])
        self.assertAlmostEqual(tcp['position_error_m'], math.dist(tcp['position'],
                                                                 tcp['target_position']))
        self.assertGreater(tcp['speed_m_s'], 0.)
        self.assertEqual(gripper['target_opening'], 0.)
        self.assertEqual(gripper['opening'], frame['state'][3])
        self.assertAlmostEqual(gripper['width_m'], .08 * gripper['opening'])
        self.assertEqual(json.loads(json.dumps(current, allow_nan=False)), current)

    def test_stability_requires_accepted_steps_and_resets(self):
        w = self.world
        steps = w.spec['telemetry']['stable_steps']
        for completed in range(steps + 1):
            before = w.observe()
            qpos, qvel = w.data.qpos.copy(), w.data.qvel.copy()
            for _ in range(steps + 1):
                current = w.telemetry()
                self.assertIs(current['tcp']['stable'], completed == steps)
                self.assertIs(current['gripper']['stable'], completed == steps)
                self.assertFalse(current['unexpected_collision'])  # blocks settle on the table
            with self.assertRaises(ValueError):
                w.step([0, 0, 0, True])
            self.assertEqual(w.telemetry(), current)
            self.assertEqual(w.observe(), before)
            np.testing.assert_array_equal(w.data.qpos, qpos)
            np.testing.assert_array_equal(w.data.qvel, qvel)
            if completed < steps:
                w.step([0, 0, 0, 1])
        # Even a target change within tolerances needs a fresh window.
        w.step([.00001, 0, 0, .99999])
        self.assertFalse(w.telemetry()['tcp']['stable'])
        self.assertFalse(w.telemetry()['gripper']['stable'])
        w.reset()
        self.assertFalse(w.telemetry()['tcp']['stable'])
        self.assertFalse(w.telemetry()['gripper']['stable'])

    def test_recorded_world_forwards_without_mutating_trace(self):
        recorded = RecordedWorld(self.world)
        recorded.step([0, 0, -.001, .75])
        trace = recorded.export()
        original = recorded.telemetry()
        change = recorded.telemetry()
        change['tcp']['position'][0] = 99.
        change['tcp']['target_position'][0] = 99.
        change['gripper']['opening'] = 99.
        self.assertEqual(recorded.telemetry(), original)
        self.assertEqual(recorded.telemetry(), self.world.telemetry())
        self.assertEqual(recorded.export(), trace)
        self.assertEqual(set(trace), {'seed', 'jitter', 'actions', 'applied_actions',
                                      'states', 'times'})

    def place_free_bodies_at_tcp_offsets(self, *offsets):
        """Inject physical contact fixtures without identifying episode objects by name."""
        w = self.world
        joints = np.flatnonzero(w.model.jnt_type == mj.mjtJoint.mjJNT_FREE)
        tcp = w.data.site('tcp').xpos.copy()
        for joint, offset in zip(joints, offsets):
            addr = w.model.jnt_qposadr[joint]
            w.data.qpos[addr:addr + 3] = tcp + offset
        mj.mj_forward(w.model, w.data)

    def test_distinct_objects_do_not_indicate_same_body(self):
        w = self.world
        self.place_free_bodies_at_tcp_offsets([0, .062, .012], [0, -.062, .012])
        w.step([0, 0, 0, 1])
        state = w.telemetry()
        gripper = state['gripper']
        self.assertTrue(gripper['left_contact'])
        self.assertTrue(gripper['right_contact'])
        self.assertFalse(gripper['same_body'])
        self.assertFalse(state['unexpected_collision'])

    def test_tabletop_grasp_settles_with_bilateral_contact(self):
        w = self.world
        w.reset(jitter=0)
        # Known fixture layout, used only by the test to drive public actions.
        for position in ([.44, -.13, .20], [.44, -.13, .024]):
            target = w.telemetry()['tcp']['target_position']
            delta = np.array(position) - target
            count = math.ceil(math.hypot(*delta) / w.spec['max_translation_m'])
            for _ in range(count):
                w.step([*(delta / count), 1.])
            for _ in range(20):
                w.step([0, 0, 0, 1])
        for _ in range(35):
            w.step([0, 0, 0, 0])
        state = w.telemetry()
        gripper = state['gripper']
        self.assertTrue(state['tcp']['stable'])
        self.assertTrue(gripper['stable'])
        self.assertTrue(gripper['left_contact'])
        self.assertTrue(gripper['right_contact'])
        self.assertTrue(gripper['same_body'])
        self.assertFalse(state['unexpected_collision'])
        self.assertGreater(gripper['opening'], .4)
        self.assertEqual(gripper['target_opening'], 0.)

    def test_unexpected_palm_collision_clears_next_step(self):
        w = self.world
        self.place_free_bodies_at_tcp_offsets([.003, 0, .058])
        w.step([0, 0, 0, 1])
        state = w.telemetry()
        self.assertTrue(state['unexpected_collision'])
        self.assertFalse(state['gripper']['left_contact'])
        self.assertFalse(state['gripper']['right_contact'])
        w.step([0, 0, 0, 1])
        self.assertFalse(w.telemetry()['unexpected_collision'])
