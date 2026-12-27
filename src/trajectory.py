"""Panda 自由控制回合的公开观测记录与回放。"""

import math
from copy import deepcopy


class RecordedWorld:
    """包装刚构造的 PandaWorld，只保留当前回合。"""

    def __init__(self, world):
        self._world = world
        # 世界构造时已经按默认参数重置。
        self._start(0, .005, world.observe())

    @property
    def spec(self):
        return self._world.spec

    @property
    def model(self):
        return self._world.model

    @property
    def data(self):
        return self._world.data

    def _start(self, seed, jitter, frame):
        self._trace = dict(seed=int(seed), jitter=float(jitter), actions=[],
                           applied_actions=[], states=[list(frame['state'])],
                           times=[frame['sim_time']])

    def reset(self, seed=0, jitter=.005):
        frame = self._world.reset(seed=seed, jitter=jitter)
        self._start(seed, jitter, frame)
        return frame

    def step(self, action):
        # 先让世界校验并提交，不能提前把布尔值转成数值。
        frame = self._world.step(action)
        trace = self._trace
        trace['actions'].append([float(x) for x in action])
        trace['applied_actions'].append(list(frame['applied_action']))
        trace['states'].append(list(frame['state']))
        trace['times'].append(frame['sim_time'])
        return frame

    def observe(self):
        return self._world.observe()

    def telemetry(self):
        return self._world.telemetry()

    def render(self, camera, mode):
        return self._world.render(camera, mode)

    def orbit(self, azimuth, elevation, distance):
        return self._world.orbit(azimuth, elevation, distance)

    def portfolio_views(self):
        return self._world.portfolio_views()

    def close(self):
        return self._world.close()

    def export(self):
        """返回独立的 JSON 快照。"""
        return deepcopy(self._trace)


def _finite(value):
    try:
        return type(value) in (int, float) and math.isfinite(value)
    except OverflowError:
        return False


def _vector(value, name):
    if not isinstance(value, list) or len(value) != 4 or not all(map(_finite, value)):
        raise ValueError(f'{name} must be a list of four finite numbers')


def validate_trace(trace):
    """检查完整回合；格式错误时抛出 ValueError。"""
    if not isinstance(trace, dict) or type(trace.get('seed')) is not int or trace['seed'] < 0:
        raise ValueError('Trajectory must be an object with a nonnegative integer seed')
    if not _finite(trace.get('jitter')) or not 0 <= trace['jitter'] <= .035:
        raise ValueError('jitter must be between 0 and 0.035 meters')
    for key in ('actions', 'applied_actions', 'states', 'times'):
        if not isinstance(trace.get(key), list):
            raise ValueError(f'{key} must be a list')
    steps = len(trace['actions'])
    for key, size in (('actions', steps), ('applied_actions', steps), ('states', steps + 1)):
        if len(trace[key]) != size:
            raise ValueError(f'{key} length mismatch')
        for i, row in enumerate(trace[key]):
            _vector(row, f'{key}[{i}]')
    times = trace['times']
    if len(times) != steps + 1 or not all(map(_finite, times)):
        raise ValueError('times must include a finite timestamp for the initial frame and each step')
    if times[0] != 0 or any(a >= b for a, b in zip(times, times[1:])):
        raise ValueError('Simulation time must start at zero and increase strictly')


def replay(env, trace):
    """通过 SimClient 控制会话回放，报告含初始帧的最大绝对误差。"""
    validate_trace(trace)
    obs, _ = env.reset(seed=trace['seed'], jitter=trace['jitter'])
    state_error = time_error = 0.0
    for i, expected in enumerate(trace['states']):
        if i:
            # 使用原始指令，让世界再次执行限幅。
            obs, _, _, _, _ = env.step(trace['actions'][i - 1])
        _vector(obs['state'], f'replay state[{i}]')
        if not _finite(obs['sim_time']):
            raise ValueError(f'replay time[{i}] is not finite')
        for actual, target in zip(obs['state'], expected):
            state_error = max(state_error, abs(actual - target))
        time_error = max(time_error, abs(obs['sim_time'] - trace['times'][i]))
    return dict(steps=len(trace['actions']), max_state_error=state_error,
                max_time_error=time_error)
