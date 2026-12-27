"""单线程串行调用的单世界会话管理器。"""

import base64
import json
import math
import time
from io import BytesIO
from copy import deepcopy
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4


WORLD_ID = 'panda-tabletop'


def _error(status, message):
    return status, {'error': message}


class Sessions:
    def __init__(self, world, lease_seconds=60, clock=time.monotonic, *, media=None, simulation_id='default'):
        self.media = media
        self.simulation_id = simulation_id
        self.world = world
        self.lease_seconds = lease_seconds
        self.clock = clock
        self.episode_id = uuid4().hex
        self._sessions = set()
        self._controller = None
        self._expires = 0
        self._committed = {}
        self.paused = False
        self._job = None

    @property
    def controlled(self):
        return self._controller is not None and self.clock() < self._expires

    def holds_control(self, session_id):
        return isinstance(session_id, str) and self.controlled and session_id == self._controller

    def _release(self):
        self.cancel_action('control_lost')
        self._controller = None
        self._committed.clear()

    @property
    def action_pending(self):
        return self._job is not None

    def _complete_action(self, result):
        rid, signature, _, _ = self._job
        self._job = None
        self._committed[rid] = signature, self._observation(result)

    def cancel_action(self, reason='cancelled'):
        from .actions import summarize
        pending = self.action_pending
        if pending:
            _, _, start, cycles = self._job
            cycles.close()
            self._complete_action(summarize(self.world, start, False, reason))
        return self._observation(dict(self.world.observe(), motion_cancelled=pending))

    def advance_action(self):
        if not self.action_pending:
            return
        if not self.controlled:
            self._release()
            return
        if self.paused:
            self.cancel_action('simulation_paused')
            return
        _, _, start, cycles = self._job
        try:
            next(cycles)
        except StopIteration as done:
            self._complete_action(done.value)
        except Exception:
            import logging
            from .actions import summarize
            logging.exception('Unexpected action execution failure')
            self._complete_action(summarize(self.world, start, False, 'execution_error'))
            self.paused = True

    def _observation(self, frame):
        return {**deepcopy(frame), 'episode_id': self.episode_id}

    def _connect(self, body):
        if body.get('world_id') != WORLD_ID:
            return _error(400, 'invalid world_id')
        role = body.get('role')
        if role not in ('controller', 'observer'):
            return _error(400, 'invalid role')
        if role == 'controller' and self._controller is not None:
            return _error(409, 'controller lease occupied')

        # 读取现有状态，确认成功后再授予租约。
        spec = getattr(self.world, 'spec', {'world_id': WORLD_ID})
        spec = deepcopy(spec() if callable(spec) else spec)
        observation = self._observation(self.world.observe())
        sid = uuid4().hex
        self._sessions.add(sid)
        if role == 'controller':
            self._controller = sid
            self._expires = self.clock() + self.lease_seconds
        return 200, {'session_id': sid, 'spec': spec, 'observation': observation}

    def _render(self, query):
        params = parse_qs(query, keep_blank_values=True)
        camera = params.get('camera', ['overhead'])
        mode = params.get('mode', ['rgb'])
        if len(camera) != 1 or len(mode) != 1 or not camera[0] or not mode[0]:
            return _error(400, 'invalid camera or mode')
        image = self.world.render(camera[0], mode[0])
        frame = self.world.observe()
        return 200, {
            'episode_id': self.episode_id, 'step': frame['step'],
            'sim_time': frame['sim_time'], 'shape': list(image.shape),
            'dtype': str(image.dtype),
            'data': base64.b64encode(image.tobytes(order='C')).decode('ascii'),
        }

    def _orbit(self, query):
        from PIL import Image

        params = parse_qs(query, keep_blank_values=True)

        def number(name, default):
            values = params.get(name, [default])
            if len(values) != 1:
                raise ValueError(f'{name} must appear only once')
            value = float(values[0])
            if not math.isfinite(value):
                raise ValueError(f'{name} must be a finite number')
            return value

        azimuth = number('azimuth', 150)
        elevation = number('elevation', -28)
        distance = number('distance', 1.15)
        if not -89 <= elevation <= 89:
            raise ValueError('elevation must be in [-89, 89]')
        if not .3 <= distance <= 3:
            raise ValueError('distance must be in [0.3, 3]')

        rgb = self.world.orbit(azimuth, elevation, distance)
        buffer = BytesIO()
        Image.fromarray(rgb).save(buffer, format='JPEG', quality=90)
        return 200, {'episode_id': self.episode_id, 'step': self.world.observe()['step'],
                     'jpeg': base64.b64encode(buffer.getvalue()).decode('ascii')}

    def _write(self, operation, body):
        for field in ('episode_id', 'request_id'):
            if not isinstance(body.get(field), str) or not body[field].strip():
                return _error(400, 'invalid ' + field)
        expected = body.get('expected_step')
        if type(expected) is not int or expected < 0:
            return _error(400, 'invalid expected_step')
        required = {'step': ('action',), 'reset': ('seed', 'jitter'), 'tool': ('name', 'arguments')}[operation]
        for field in required:
            if field not in body:
                return _error(400, 'missing ' + field)

        # 同一租约内跨回合保留提交结果，重试 reset 时旧回合已结束。
        rid = body['request_id']
        signature = (operation, json.dumps(body, sort_keys=True, allow_nan=False))
        if rid in self._committed:
            previous, result = self._committed[rid]
            if previous != signature:
                return _error(409, 'request_id payload conflict')
            return 200, deepcopy(result)
        name = body.get('name') if operation == 'tool' else None
        releasing = name in ('stop_motion', 'simulation_release_control')
        if self.action_pending:
            active_id, active_signature, _, _ = self._job
            if rid == active_id:
                if signature != active_signature:
                    return _error(409, 'request_id payload conflict')
                return 200, self._observation(dict(self.world.observe(), action_pending=True))
            if not releasing:
                return _error(409, 'motion in progress')
        if self.paused and not releasing:
            return _error(409, 'simulation paused')
        if body['episode_id'] != self.episode_id:
            return _error(409, 'stale episode_id')
        if not releasing and expected != self.world.observe()['step']:
            return _error(409, 'expected_step mismatch')

        if operation == 'tool':
            from .actions import ACTION_SCHEMAS, action_cycles, prepare
            if name in ACTION_SCHEMAS and (name != 'set_gripper' or body['arguments'].get('mode', 'step') != 'step'):
                start = self.world.observe()
                args = prepare(self.world, name, body['arguments'])
                self._job = rid, signature, start, action_cycles(self.world, name, args)
                return 200, self._observation(dict(start, action_pending=True))
            from .tools import apply_tool
            frame = apply_tool(self, body)
        elif operation == 'step':
            frame = self.world.step(body['action'])
        else:
            frame = self.world.reset(seed=body['seed'], jitter=body['jitter'])
            self.episode_id = uuid4().hex
        result = self._observation(frame)
        self._committed[rid] = signature, result
        return 200, deepcopy(result)

    def dispatch(self, method, path, body):
        if not isinstance(body, dict):
            return _error(400, 'expected JSON object')
        try:
            return self._dispatch(method, urlsplit(path), body)
        except ValueError as exc:
            return _error(400, str(exc))

    def _dispatch(self, method, url, body):
        # 写租约过期后原连接仅可读，不能靠迟到请求恢复写权限。
        if self._controller is not None and self.clock() >= self._expires:
            self._release()
        if method == 'GET' and url.path == '/tools':
            from .tools import TOOLS
            return 200, {'tools': deepcopy(TOOLS)}
        if method == 'GET' and url.path == '/health':
            return 200, {'ok': True}
        if method == 'POST' and url.path == '/sessions':
            return self._connect(body)

        parts = url.path.split('/')
        if len(parts) == 5 and parts[3:] == ['tools','call'] and method == 'POST':
            parts = parts[:3] + ['tools/call']
        if len(parts) not in (3, 4) or parts[:2] != ['', 'sessions']:
            return _error(404, 'unknown route')
        sid = parts[2]
        if sid not in self._sessions:
            return _error(404, 'unknown session')
        if method == 'DELETE' and len(parts) == 3:
            self._sessions.remove(sid)
            if sid == self._controller:
                self._release()
            return 200, {'ok': True}

        operation = parts[3] if len(parts) == 4 else ''
        if operation == 'tools/call':
            from .tools import invoke
            response = invoke(self, sid, body)
        elif method == 'GET' and operation == 'observe':
            response = 200, self._observation(self.world.observe())
        elif method == 'GET' and operation == 'trace':
            # 回放参数包含布局种子和历史指令，只向当前控制者导出。
            if sid != self._controller:
                return _error(403, 'controller lease required')
            response = 200, self._observation(self.world.export())
        elif method == 'GET' and operation == 'orbit':
            response = self._orbit(url.query)
        elif method == 'GET' and operation == 'dashboard':
            frame = self._observation(self.world.observe())
            frame['controller'] = sid == self._controller
            frame['joints'] = self.world.data.qpos[:7].tolist()
            frame['opening_target'] = float(self.world.data.ctrl[7]) / 255.
            # 同一请求内渲染双视角，避免其他控制端在两张图之间推进世界。
            key = f"{self.episode_id}:{frame['step']}"
            params = parse_qs(url.query)
            # 三视图的自由相机单独请求，此处只走原有双图路径。
            if params.get('view') == ['triple']:
                key = 'triple:' + key
            if params.get('view') == ['quad']:
                # 在同一次串行请求内采集四幅图，保证控制端无法在画面之间推进仿真。
                key = 'quad:' + key
                if params.get('since') != [key]:
                    images = {c: self._render('camera=' + c)[1]['data'] for c in ('overhead', 'wrist')}
                    for name, rgb in self.world.portfolio_views().items():
                        images['wristHD' if name == 'wrist' else name] = base64.b64encode(rgb.tobytes()).decode('ascii')
                    frame['images'] = images
            elif params.get('view') == ['portfolio']:
                key = 'portfolio:' + key
                if params.get('since') != [key]:
                    frame['images'] = {name: base64.b64encode(rgb.tobytes()).decode('ascii')
                                       for name, rgb in self.world.portfolio_views().items()}
            elif params.get('since') != [key]:
                frame['images'] = {c: self._render('camera=' + c)[1]['data'] for c in ('overhead', 'wrist')}
            frame['image_key'] = key
            response = 200, frame
        elif method == 'GET' and operation == 'render':
            response = self._render(url.query)
        elif method == 'POST' and operation in ('step', 'reset'):
            if sid != self._controller:
                return _error(403, 'controller lease required')
            response = self._write(operation, body)
        else:
            return _error(404, 'unknown route')

        # 只有当前控制者的成功请求才会续租。
        if sid == self._controller and response[0] == 200:
            self._expires = self.clock() + self.lease_seconds
        return response
