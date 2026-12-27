"""EmbodiedSim 本机同步服务。macOS 窗口模式使用 mjpython。"""

import argparse
import json
import math
import os
import time
import traceback
from contextlib import ExitStack
from http.server import BaseHTTPRequestHandler, HTTPServer


from src.sim_config import PORT, VERSION, default_history_dir


def _invalid(value):
    raise ValueError('非有限 JSON 数字')


class Handler(BaseHTTPRequestHandler):
    timeout = 3

    def log_message(self, *args):
        # 请求路径含会话标识，不打印到访问日志。
        pass

    def handle_api(self):
        try:
            host = self.headers.get('Host')
            origin = self.headers.get('Origin')
            allowed = {f'{h}:{self.server.server_port}' for h in ('localhost', '127.0.0.1')}
            if host not in allowed or (origin is not None and origin != 'http://' + host) or self.headers.get('Transfer-Encoding'):
                self.reply(403, {'error': 'unsupported_origin_or_encoding'})
                return
            if self.command == 'GET' and self.path.partition('?')[0] == '/health':
                self.reply(200, {'ok': True, 'product': 'EmbodiedSim',
                                 'version': VERSION, 'pid': os.getpid()})
                return
            # 固定资源白名单，不允许通过 URL 读取工作区其他文件。
            assets = {'/': ('index.html', 'text/html'), '/app.js': ('app.js', 'text/javascript'), '/style.css': ('style.css', 'text/css')}
            assets['/orbit.js'] = ('orbit.js', 'text/javascript')
            assets['/simulations.js'] = ('simulations.js', 'text/javascript')
            import re
            if re.fullmatch(r'/sim/[0-9a-f]{32}/', self.path):
                assets[self.path] = assets['/']
            if self.command == 'GET' and self.path in assets:
                from pathlib import Path
                name, mime = assets[self.path]
                self.send_bytes((Path(__file__).resolve().parents[1] / 'src/web' / name).read_bytes(), mime + '; charset=utf-8')
                return
            length = int(self.headers.get('Content-Length', '0'))
            if not 0 <= length <= 65536:
                raise ValueError
            raw = self.rfile.read(length)
            body = json.loads(raw.decode('utf-8'), parse_constant=_invalid) if raw else {}
            if type(body) is not dict or len(raw) != length:
                raise ValueError
        except (ValueError, RecursionError):
            self.reply(400, {'error': 'invalid_json'})
            return
        try:
            code, result = self.server.sessions.dispatch(self.command, self.path, body)
        except Exception:
            traceback.print_exc()
            code, result = 500, {'error': 'internal_error'}
        self.reply(code, result)

    do_GET = do_POST = do_DELETE = handle_api

    def reply(self, code, result):
        payload = json.dumps(result, allow_nan=False, separators=(',', ':')).encode()
        self.send_bytes(payload, 'application/json', code)

    def send_bytes(self, payload, mime, code=200):
        try:
            self.send_response(code)
            self.send_header('Content-Type', mime)
            self.send_header('Content-Security-Policy', "default-src 'self'; frame-ancestors 'none'; object-src 'none'")
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Content-Length', str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
        except (BrokenPipeError, ConnectionResetError):
            # 已提交的动作不回滚；客户端可用原请求 ID 复查。
            pass


def mirror(world, model, data):
    import mujoco as mj
    # GUI 修改副本，绝不把交互产生的力或关节状态写回真实世界。
    mj.mj_resetData(model, data)
    data.qpos[:] = world.data.qpos
    data.qvel[:] = world.data.qvel
    data.ctrl[:] = world.data.ctrl
    data.time = world.data.time
    mj.mj_forward(model, data)


def serve(port=PORT, lease_seconds=60., viewer=False, history_dir=None, max_simulations=8):
    from pathlib import Path
    from src.media_http import start_media
    if port not in (PORT, 0):
        raise ValueError(f'端口只允许 {PORT} 或 0')
    media_dir = (default_history_dir().parent / 'media' if history_dir is None
                 else Path(history_dir) / 'media')
    if history_dir is None:
        history_dir = default_history_dir()
    from src.world import PandaWorld
    from src.sessions import Sessions
    with ExitStack() as stack:
        server = stack.enter_context(HTTPServer(('127.0.0.1', port), Handler))
        from src.trajectory import RecordedWorld
        world = RecordedWorld(PandaWorld())
        stack.callback(world.close)
        from src.simulations import SimulationManager
        media = start_media(stack, server.server_port, media_dir)
        next_cleanup = time.monotonic() + 600
        default = Sessions(world, lease_seconds=lease_seconds, media=media)
        server.sessions = SimulationManager(default, lambda: RecordedWorld(PandaWorld()),
                                            server.server_port, history_dir, max_simulations)
        stack.callback(server.sessions.close)
        window = None
        if viewer:
            import mujoco as mj
            from mujoco.viewer import launch_passive
            from src.physics.panda_scene import build_model
            from src.physics.rgbd import aim_camera
            model = build_model()
            data = mj.MjData(model)
            mirror(world, model, data)
            window = stack.enter_context(launch_passive(model, data))
            with window.lock():
                aim_camera(window.cam)
        print(f'EmbodiedSim http://127.0.0.1:{server.server_port}', flush=True)
        # 只有当前线程接触物理引擎及离屏渲染上下文，轮询不推进物理时间。
        server.timeout = .016 if viewer else .25
        refresh = 0.
        while True:
            if media is not None and time.monotonic() >= next_cleanup:
                next_cleanup = time.monotonic() + 600
                try:
                    media.cleanup()
                except OSError:
                    traceback.print_exc()
            if window is not None and time.monotonic() >= refresh:
                if not window.is_running():
                    window = None
                    server.timeout = .25
                else:
                    with window.lock():
                        mirror(world, model, data)
                    window.sync()
                    refresh = time.monotonic() + .016
            pending = server.sessions.advance_actions()
            server.timeout = 0 if pending else (.016 if window is not None else .25)
            server.handle_request()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, choices=(PORT, 0), default=PORT)
    parser.add_argument('--lease-seconds', type=float, default=60.)
    parser.add_argument('--viewer', action='store_true')
    parser.add_argument('--history-dir')
    parser.add_argument('--max-simulations', type=int, default=8)
    args = parser.parse_args()
    if args.max_simulations < 1:
        parser.error('仿真容量必须为正数')
    if not 0 <= args.port <= 65535 or not math.isfinite(args.lease_seconds) or args.lease_seconds <= 0:
        parser.error('端口无效或租约不是有限正数')
    try:
        serve(**vars(args))
    except KeyboardInterrupt:
        pass


if __name__ == '__main__':
    main()
