import unittest
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
from jsonschema import Draft202012Validator

from src.projection import PIXEL_SCHEMA, project_pixels
from src.tools import project


class ProjectionTest(unittest.TestCase):
    def setUp(self):
        self.depth = np.full((240, 320), 2.0)
        self.depth[3, 4] = 10.0
        self.depth[5, 6] = np.nan
        self.depth[7, 8] = 0.0
        self.world = SimpleNamespace(
            render=Mock(return_value=self.depth),
            model=SimpleNamespace(
                vis=SimpleNamespace(map=SimpleNamespace(zfar=5.0)),
                stat=SimpleNamespace(extent=2.0),
                camera=Mock(return_value=SimpleNamespace(id=0)),
                cam_fovy=[60.0],
            ),
            data=SimpleNamespace(
                cam_xpos=np.array([[1.0, 2.0, 3.0]]),
                cam_xmat=np.array([[0, -1, 0, 1, 0, 0, 0, 0, 1]]),
            ),
        )

    def test_single_pixel_matches_legacy_projection(self):
        expected = project(self.world, 'overhead', 23, 37)
        self.world.render.reset_mock()
        self.assertEqual(
            project_pixels(self.world, dict(camera='overhead', u=23, v=37), 'ep', 5),
            {'surface_xyz_m': expected},
        )
        self.world.render.assert_called_once_with('overhead', 'depth')

    def test_batch_preserves_order_and_marks_invalid_depth(self):
        a = project(self.world, 'wrist', 10, 20)
        b = project(self.world, 'wrist', 319, 239)
        self.world.render.reset_mock()
        args = dict(camera='wrist', pixels=[[10, 20], [4, 3], [6, 5], [8, 7], [319, 239], [10, 20]],
                    expected_step=5, episode_id='ep')
        result = project_pixels(self.world, args, 'ep', 5)
        invalid = {'valid': False, 'xyz': None}
        self.assertEqual(result, {'points': [
            {'valid': True, 'xyz': a}, invalid, invalid, invalid,
            {'valid': True, 'xyz': b}, {'valid': True, 'xyz': a},
        ]})
        self.world.render.assert_called_once_with('wrist', 'depth')

    def test_single_invalid_depth_preserves_error(self):
        with self.assertRaisesRegex(ValueError, '^No valid depth at this pixel$'):
            project_pixels(self.world, dict(camera='overhead', u=4, v=3), 'ep', 5)
        self.world.render.assert_called_once_with('overhead', 'depth')

    def test_stale_step_or_episode_rejected_before_render(self):
        for step, episode_id in [(4, 'ep'), (5, 'old')]:
            with self.subTest(step=step, episode_id=episode_id):
                args = dict(camera='wrist', pixels=[[10, 20]], expected_step=step, episode_id=episode_id)
                with self.assertRaisesRegex(ValueError, '^stale frame$'):
                    project_pixels(self.world, args, 'ep', 5)
        self.world.render.assert_not_called()

    def test_schema_bounds_and_exclusive_input_shapes(self):
        Draft202012Validator.check_schema(PIXEL_SCHEMA)
        validator = Draft202012Validator(PIXEL_SCHEMA)
        self.assertTrue(validator.is_valid(dict(camera='overhead', pixels=[[319, 239]] * 64)))
        for args in [
            {}, {'u': 0}, {'u': 320, 'v': 0}, {'u': 0, 'v': -1},
            {'pixels': []}, {'pixels': [[0, 0]] * 65}, {'pixels': [[0]]},
            {'pixels': [[0, 0, 0]]}, {'pixels': [[0, 240]]},
            {'pixels': [[320, 0]]}, {'pixels': [[True, 0]]},
            {'pixels': [[0, 0]], 'u': 0}, {'pixels': [[0, 0]], 'u': 0, 'v': 0},
            {'pixels': [[0, 0]], 'expected_step': 0},
            {'pixels': [[0, 0]], 'episode_id': 'ep'},
            {'pixels': [[0, 0]], 'unknown': True},
        ]:
            with self.subTest(args=args):
                self.assertFalse(validator.is_valid(dict(camera='overhead', **args)))
        with self.assertRaises(ValueError):
            project_pixels(self.world, dict(camera='wrist', pixels=[[0, 0]] * 65), 'ep', 5)
        self.world.render.assert_not_called()
