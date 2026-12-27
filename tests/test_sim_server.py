"""独立进程验收：控制端断开时，仿真时间必须冻结。"""

import json
import selectors
import subprocess
import sys
import time
import unittest
from contextlib import contextmanager
from tempfile import TemporaryDirectory
from urllib.request import urlopen
from unittest.mock import patch
from pathlib import Path
import os


@contextmanager
def server(*, with_pid=False):
    with TemporaryDirectory() as history, _test_process(history, with_pid) as result:
        yield result


@contextmanager
def _test_process(history, with_pid):
    # 只停止本测试创建的进程，不连接已有用户实例。
    process = subprocess.Popen([sys.executable, '-B', '-m', 'scripts.sim_server', '--port', '0',
                                '--history-dir', history],
                               stdout=subprocess.PIPE, text=True)
    try:
        with selectors.DefaultSelector() as selector:
            selector.register(process.stdout, selectors.EVENT_READ)
            if not selector.select(15):
                raise TimeoutError('服务启动超时')
        line = process.stdout.readline().strip()
        if not line.startswith('EmbodiedSim http://127.0.0.1:'):
            raise RuntimeError(line)
        url = line.split()[1]
        yield (url, process.pid) if with_pid else url
    finally:
        process.terminate()
        process.wait(timeout=5)
        process.stdout.close()


CLIENT = '''
from src.client import SimClient
import json,sys
with SimClient(sys.argv[1]).connect() as env:
    if sys.argv[2] == 'A':
        start,_ = env.reset(seed=500)
        for _ in range(10):
            env.step([0,0,-.001,1])
        print(json.dumps([start,env.observe()]))
    else:
        start = env.observe()
        result = env.step([0,0,-.001,1])[0]
        print(json.dumps([start,result]))
'''


class ServerTests(unittest.TestCase):
    def test_health(self):
        from src.sim_config import VERSION

        with server(with_pid=True) as (url, pid):
            with urlopen(url + '/health', timeout=5) as response:
                self.assertEqual(response.status, 200)
                data = json.load(response)
            self.assertIs(type(data['pid']), int)
            self.assertIs(data['ok'], True)
            self.assertEqual(data, {'ok': True, 'product': 'EmbodiedSim',
                                    'version': VERSION, 'pid': pid})

    def test_port_choices(self):
        from scripts import sim_server
        with patch.object(sim_server, 'serve') as serve:
            for args, expected in [([], 20110), (['--port', '20110'], 20110), (['--port', '0'], 0)]:
                with patch.object(sys, 'argv', ['sim_server', *args]):
                    sim_server.main()
                    self.assertEqual(serve.call_args.kwargs['port'], expected)
            serve.reset_mock()
            with patch.object(sys, 'argv', ['sim_server', '--port', '20111']), patch('sys.stderr'):
                with self.assertRaises(SystemExit) as error:
                    sim_server.main()
                self.assertEqual(error.exception.code, 2)
                serve.assert_not_called()

    def test_history_dir(self):
        from src.sim_config import default_history_dir
        with patch.dict(os.environ, {'EMBODIED_SIM_HOME': '/tmp/sim-home'}):
            self.assertEqual(default_history_dir(), Path('/tmp/sim-home/simulations'))
            del os.environ['EMBODIED_SIM_HOME']
            self.assertEqual(default_history_dir(), Path.home() / '.embodied-sim' / 'simulations')

    def test_handoff(self):
        with server() as url:
            def run(name):
                return json.loads(subprocess.check_output(
                    [sys.executable, '-B', '-c', CLIENT, url, name], timeout=15, text=True))
            initial, a = run('A')
            time.sleep(5)
            b, end = run('B')
            self.assertEqual(a, b)
            self.assertEqual(initial['episode_id'], end['episode_id'])
            self.assertEqual((a['step'], end['step']), (10, 11))
            self.assertAlmostEqual(a['sim_time'], .20)
            self.assertAlmostEqual(end['sim_time'], .22)
            self.assertLess(a['state'][2], initial['state'][2])
            print('handoff:', a['step'], a['sim_time'], end['step'], end['sim_time'])

    def test_observer_and_cameras(self):
        from src.client import SimClient, SimError
        import numpy as np
        with server() as url, SimClient(url).connect() as writer, SimClient(url).connect(role='observer') as reader:
            with self.assertRaises(SimError):
                SimClient(url).connect()
            with self.assertRaises(SimError):
                reader.step([0,0,0,1])
            self.assertEqual(writer.spec['reference'], 'previous_waypoint')
            self.assertEqual(writer.spec['control_hz'], 50)
            before = writer.observe()
            for camera in ('overhead', 'wrist'):
                rgb = reader.render(camera, 'rgb')
                depth = reader.render(camera, 'depth')
                self.assertEqual(rgb.shape, (240,320,3))
                self.assertEqual(rgb.dtype, np.uint8)
                self.assertGreater(np.ptp(rgb), 0)
                self.assertEqual(depth.shape, (240,320))
                self.assertTrue(np.isfinite(depth).all())
            self.assertEqual(before, writer.observe())
