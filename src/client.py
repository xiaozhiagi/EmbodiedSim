"""仿真服务的同步 HTTP 客户端，仅解码图像时需要 NumPy。"""

import base64
import json
import threading
import time
import urllib.request
import uuid
from http.client import HTTPException
from urllib.error import HTTPError
from urllib.parse import quote, urlencode


from .sim_config import DEFAULT_URL


class SimError(RuntimeError):
    """仿真服务、通信或响应格式错误。"""


class SimClient:
    def __init__(self, base_url=DEFAULT_URL, *, timeout=10):
        self.base_url = base_url.rstrip('/')
        self.timeout = timeout

    @staticmethod
    def _id(simulation_id):
        if (not isinstance(simulation_id, str) or not simulation_id.strip()
                or simulation_id in ('.', '..')):
            raise SimError('invalid simulation_id')
        return quote(simulation_id, safe='')

    def list_simulations(self):
        return self._request('GET', '/simulations')['simulations']

    def create_simulation(self, name, source='MCP'):
        return self._request('POST', '/simulations', dict(name=name, source=source))

    def get_simulation(self, simulation_id, *, session_id=None):
        path = '/simulations/' + self._id(simulation_id)
        if session_id is not None:
            return self._request('POST', path + '/inspect', {'session_id': session_id})
        return self._request('GET', path)

    def _lifecycle(self, simulation_id, method, action='', *, session_id=None):
        path = '/simulations/' + self._id(simulation_id) + action
        if session_id is not None:
            return self._request(method, path, {'session_id': session_id})
        if method == 'DELETE':
            return self._request(method, path)
        return self._request(method, path, {})

    def finish_simulation(self, simulation_id, *, session_id=None):
        return self._lifecycle(simulation_id, 'POST', '/finish', session_id=session_id)

    def pause_simulation(self, simulation_id, *, session_id=None):
        return self._lifecycle(simulation_id, 'POST', '/pause', session_id=session_id)

    def resume_simulation(self, simulation_id, *, session_id=None):
        return self._lifecycle(simulation_id, 'POST', '/resume', session_id=session_id)

    def delete_simulation(self, simulation_id, *, session_id=None):
        return self._lifecycle(simulation_id, 'DELETE', session_id=session_id)

    def _prefix(self, simulation_id):
        return '' if simulation_id is None else '/sim/' + self._id(simulation_id)

    def list_tools(self, simulation_id=None):
        return self._request('GET', self._prefix(simulation_id) + '/tools')['tools']

    def connect(self, world_id='panda-tabletop', role='controller', *, simulation_id=None):
        if role not in ('controller', 'observer'):
            raise SimError('role must be controller or observer')
        path = self._prefix(simulation_id) + '/sessions'
        session = self._request('POST', path, dict(world_id=world_id, role=role))
        try:
            return SimEnv(self, role, session, simulation_id)
        except (KeyError, TypeError) as exc:
            raise SimError('Invalid session response') from exc

    def _request(self, method, path, payload=None):
        # 只序列化一次。创建会话没有幂等键，超时不能盲目重发。
        data = None if payload is None else json.dumps(payload, allow_nan=False).encode()
        headers = {'Content-Type': 'application/json'} if data is not None else {}
        retry = method == 'GET' or (payload is not None and 'request_id' in payload)
        for attempt in range(2):
            req = urllib.request.Request(self.base_url + path, data, headers, method=method)
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as response:
                    raw = response.read()
                break
            except HTTPError as exc:
                try:
                    with exc:
                        error = json.load(exc)['error']
                except (ValueError, KeyError, TypeError, OSError, HTTPException):
                    error = str(exc)
                raise SimError(error) from exc
            except (OSError, HTTPException) as exc:
                if retry and not attempt and isinstance(getattr(exc, 'reason', exc), TimeoutError):
                    continue
                raise SimError(str(exc) or 'Simulation request timed out') from exc

        if not raw and method == 'DELETE':
            return {}
        try:
            result = json.loads(raw)
        except ValueError as exc:
            raise SimError('Invalid JSON response') from exc
        if not isinstance(result, dict):
            raise SimError('Response must be a JSON object')
        if 'error' in result:
            raise SimError(result['error'])
        return result


class SimEnv:
    """一个远程仿真会话，退出上下文时释放。"""

    def __init__(self, client, role, session, simulation_id=None):
        self._client = client
        self.simulation_id = simulation_id
        self.role = role
        self.session_id = session['session_id']
        self.spec = session['spec']
        self._path = client._prefix(simulation_id) + '/sessions/' + quote(self.session_id, safe='')
        self._closed = False
        self._lock = threading.Lock()
        self._past_episodes = set()
        self.episode_id = session['observation']['episode_id']
        self.expected_step = session['observation']['step']

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        self.close()

    def close(self):
        if not self._closed:
            self._client._request('DELETE', self._path)
            self._closed = True

    def _exchange(self, endpoint, **fields):
        if self._closed:
            raise SimError('Session is closed')
        payload = None
        if fields:
            if self.role != 'controller':
                raise SimError('An observer can only read simulation state')
            with self._lock:
                payload = dict(fields, episode_id=self.episode_id,
                               expected_step=self.expected_step, request_id=uuid.uuid4().hex)
        result = self._client._request('POST' if fields else 'GET', self._path + endpoint, payload)
        episode, step = result.get('episode_id'), result.get('step')
        if type(episode) not in (int, str) or type(step) is not int or step < 0:
            raise SimError('Invalid simulation progress')
        # 返回本次请求的原始结果，但迟到的响应不能覆盖较新的写入前置条件。
        with self._lock:
            if episode == self.episode_id:
                self.expected_step = max(self.expected_step, step)
            elif isinstance(episode, int) and isinstance(self.episode_id, int):
                if episode > self.episode_id:
                    self.episode_id, self.expected_step = episode, step
            elif episode not in self._past_episodes:
                # 字符串标识不一定有序，记住已结束的回合。
                self._past_episodes.add(self.episode_id)
                self.episode_id, self.expected_step = episode, step
        return result

    def observe(self):
        return self._exchange('/observe')

    def list_tools(self):
        return self._client.list_tools(self.simulation_id)

    def function_tools(self):
        # 使用同一份 Schema 生成原生函数调用定义。
        return [dict(type='function', function=dict(name=t['name'], description=t['description'],
                                                   parameters=t['inputSchema']))
                for t in self.list_tools() if self.role == 'controller' or t['access'] == 'read']

    def call_tool(self, name, arguments, *, image_mode='inline'):
        """Call a tool, optionally requesting camera images as URLs."""
        if name == 'cancel_motion':
            return self.cancel_motion(arguments)
        if image_mode not in ('inline', 'url'):
            raise ValueError('image_mode must be inline or url')
        with self._lock:
            if self._closed:
                raise SimError('Session is closed')
            body = dict(name=name, arguments=arguments, episode_id=self.episode_id,
                        expected_step=self.expected_step, request_id=uuid.uuid4().hex)
            if image_mode == 'url':
                body['image_mode'] = 'url'
            deadline = time.monotonic() + 30
            pending = False
            while True:
                try:
                    result = self._client._request('POST', self._path + '/tools/call', body)
                except SimError as exc:
                    if pending:
                        # A batch may have partially executed. Do not let the adapter
                        # recreate its session and replay it with a new request ID.
                        raise SimError('Action result unavailable; read robot_state before retrying.') from exc
                    raise
                if not result['structuredContent'].get('action_pending'):
                    break
                pending = True
                if time.monotonic() >= deadline:
                    from contextlib import suppress
                    with suppress(SimError):
                        self.cancel_motion({})
                    raise SimError('Action wait timed out; read robot_state before retrying.')
                time.sleep(.025)
            obs = result['structuredContent']
            if obs['episode_id'] != self.episode_id:
                self._past_episodes.add(self.episode_id)
                self.episode_id, self.expected_step = obs['episode_id'], obs['step']
            else:
                self.expected_step = max(self.expected_step, obs['step'])
            if obs.get('control_released'):
                self.role = 'observer'
            return result

    def cancel_motion(self, arguments):
        """Cancel an active batch without waiting for its blocking tool call."""
        if self._closed:
            raise SimError('Session is closed')
        return self._client._request('POST', self._path + '/tools/call',
                                     dict(name='cancel_motion', arguments=arguments))

    @staticmethod
    def _info(obs):
        return {key: obs[key] for key in ('episode_id', 'step', 'sim_time') if key in obs}

    def reset(self, seed=0, jitter=0.005):
        obs = self._exchange('/reset', seed=seed, jitter=jitter)
        return obs, self._info(obs)

    def step(self, action):
        if hasattr(action, 'tolist'):
            action = action.tolist()
        obs = self._exchange('/step', action=action)
        # 自由控制模式不计算奖励，也不判断任务是否结束。
        return obs, 0.0, False, False, self._info(obs)

    def render(self, camera='overhead', mode='rgb'):
        import numpy as np

        query = urlencode(dict(camera=camera, mode=mode))
        frame = self._exchange('/render?' + query)
        try:
            raw = base64.b64decode(frame['data'], validate=True)
            return np.frombuffer(raw, dtype=frame['dtype']).reshape(frame['shape'], order='C')
        except (KeyError, ValueError, TypeError, OverflowError) as exc:
            raise SimError('Invalid render data') from exc
