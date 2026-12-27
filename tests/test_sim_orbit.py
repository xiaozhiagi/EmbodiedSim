"""使用真实 Panda 世界验证只读自由相机和控制台视图。"""

import base64
import unittest
from io import BytesIO
from unittest.mock import patch

import numpy as np
from PIL import Image

from src.sessions import Sessions, WORLD_ID
from src.trajectory import RecordedWorld
from src.world import PandaWorld


class TestOrbit(unittest.TestCase):
    def setUp(self):
        self.world = RecordedWorld(PandaWorld())
        self.addCleanup(self.world.close)
        self.sessions = Sessions(self.world)
        status, result = self.sessions.dispatch('POST', '/sessions',
                                                dict(world_id=WORLD_ID, role='observer'))
        self.assertEqual(status, 200)
        self.path = '/sessions/' + result['session_id'] + '/'

    def get(self, operation):
        status, result = self.sessions.dispatch('GET', self.path + operation, {})
        self.assertEqual(status, 200)
        return result

    def test_observer_orbit(self):
        self.world.step([0, 0, -.005, 0])
        before = self.world.observe()
        trace = self.world.export()
        data = self.world.data
        physics = [a.copy() for a in (data.qpos, data.qvel, data.ctrl)]
        original = self.world.portfolio_views()
        result = self.get('orbit?azimuth=150&elevation=-28&distance=1.15')
        self.assertEqual(set(result), {'episode_id', 'step', 'jpeg'})
        self.assertEqual(result['episode_id'], self.sessions.episode_id)
        self.assertEqual(result['step'], 1)
        with Image.open(BytesIO(base64.b64decode(result['jpeg'], validate=True))) as image:
            self.assertEqual((image.format, image.size), ('JPEG', (640, 480)))
            # JPEG 有损，允许与原斜视机位存在少量像素误差。
            error = np.abs(np.asarray(image, dtype=float) - original['overview'])
            self.assertLess(error.mean(), 8)
        for angle in (-210, 510):
            self.assertEqual(self.get(f'orbit?azimuth={angle}'), result)
        self.assertNotEqual(self.get('orbit?azimuth=30')['jpeg'], result['jpeg'])
        self.assertEqual(self.world.observe(), before)
        self.assertEqual(self.world.export(), trace)
        for expected, actual in zip(physics, (data.qpos, data.qvel, data.ctrl)):
            np.testing.assert_array_equal(expected, actual)
        for name, image in self.world.portfolio_views().items():
            # 同一机位重复渲染时，显卡可能产生一级颜色舍入误差。
            np.testing.assert_allclose(image, original[name], rtol=0, atol=1)

    def test_bounds(self):
        with patch.object(self.world, 'orbit') as render:
            for query in ('azimuth=nan', 'azimuth=inf', 'azimuth=', 'azimuth=1&azimuth=2',
                          'elevation=-inf', 'elevation=89.1', 'elevation=-90',
                          'distance=nan', 'distance=0.299', 'distance=3.01', 'distance=x'):
                with self.subTest(query=query):
                    status, _ = self.sessions.dispatch('GET', self.path + 'orbit?' + query, {})
                    self.assertEqual(status, 400)
            render.assert_not_called()
        self.get('orbit?elevation=-89&distance=0.3')
        self.get('orbit?elevation=89&distance=3')

    def test_dashboard(self):
        default = self.get('dashboard')
        with patch.object(self.world, 'portfolio_views') as capture:
            triple = self.get('dashboard?view=triple')
            self.assertEqual(set(triple['images']), {'overhead', 'wrist'})
            self.assertEqual(triple['images'], default['images'])
            cached = self.get('dashboard?view=triple&since=' + triple['image_key'])
            self.assertNotIn('images', cached)
            capture.assert_not_called()
        quad = self.get('dashboard?view=quad')
        self.assertEqual(set(quad['images']), {'overhead', 'wrist', 'overview', 'wristHD'})
        portfolio = self.get('dashboard?view=portfolio')
        self.assertEqual(set(portfolio['images']), {'overview', 'wrist'})
