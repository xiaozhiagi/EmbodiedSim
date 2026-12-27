"""单线程多世界管理；已完成任务按需读取最后一次双视角观测。"""
import base64
import json
import logging
import re
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlsplit
from uuid import uuid4

import numpy as np

from .sessions import Sessions, _error


class Snapshot:
    def __init__(self, record):
        self.spec = record['spec']
        self.frame = record['frame']
        self.images = record['images']
        self._telemetry = record.get('telemetry') or {}
        self.data = SimpleNamespace(qpos=np.array(record['joints']), ctrl=record['ctrl'])

    def observe(self):
        return self.frame.copy()

    def telemetry(self):
        return dict(self._telemetry)

    def render(self, camera, mode):
        if camera not in self.images or mode != 'rgb':
            raise ValueError('Archives contain only two RGB camera views')
        return np.frombuffer(base64.b64decode(self.images[camera]), dtype=np.uint8).reshape(240, 320, 3)

    def orbit(self, *args):
        raise ValueError('Archives do not support the orbit camera')

    def portfolio_views(self):
        raise ValueError('Archives contain only two RGB camera views')


class SimulationManager:
    def __init__(self, default, factory, port, directory, limit):
        self.default, self.factory, self.port = default, factory, port
        self.directory, self.limit = Path(directory), limit
        self.live = {}
        self.metadata = {}
        self.archived = {}
        for path in self.directory.glob('*.json'):
            if not re.fullmatch('[0-9a-f]{32}', path.stem):
                continue
            try:
                with path.open(encoding='utf8') as stream:
                    info = json.loads(stream.readline().removesuffix(',\n') + '}')['summary']
                if info['simulation_id'] == path.stem and info['status'] == 'finished':
                    self.metadata[path.stem] = info
            except (OSError, ValueError, KeyError, TypeError):
                logging.warning('Cannot read simulation summary %s', path)

    def close(self):
        for session in self.live.values():
            session.world.close()
        self.live.clear()

    def advance_actions(self):
        pending = False
        for session in (self.default, *self.live.values()):
            session.advance_action()
            pending |= session.action_pending
        return pending

    def summary(self, key, session_id=None):
        info = self.metadata[key].copy()
        info['lifecycle_lease'] = True
        info['console_url'] = f'http://127.0.0.1:{self.port}/sim/{key}/#console'
        if key in self.live:
            session = self.live[key]
            frame = session.world.observe()
            info.update(step=frame['step'], sim_time=frame['sim_time'], episode_id=session.episode_id)
            occupied = session.controlled
            info['control'] = dict(occupied=occupied, held_by_me=session.holds_control(session_id))
            info['motion_active'] = session.action_pending
            if info.get('status') != 'error':
                info['status'] = 'paused' if session.paused else ('running' if session.controlled else 'idle')
        else:
            info.update(motion_active=False, control=dict(occupied=False, held_by_me=False))
        return info

    def create(self, body):
        name, source = body.get('name'), body.get('source', 'Web')
        if not isinstance(name, str) or not 0 < len(name.strip()) <= 100 or source not in ('MCP', 'Web', 'SDK'):
            return _error(400, 'invalid simulation name or source')
        if len(self.live) >= self.limit:
            return _error(409, 'Simulation limit reached. Finish or delete a simulation first.')
        key = uuid4().hex
        self.live[key] = Sessions(self.factory(), self.default.lease_seconds,
                                  media=self.default.media, simulation_id=key)
        self.metadata[key] = dict(simulation_id=key, name=name.strip(), source=source,
                                  created_at=datetime.now(timezone.utc).isoformat())
        return 200, self.summary(key)

    def finish(self, key):
        session = self.live[key]
        world = session.world
        info = dict(self.metadata[key], status='finished', step=world.observe()['step'],
                    episode_id=session.episode_id, sim_time=world.observe()['sim_time'])
        record = dict(spec=world.spec, frame=world.observe(), episode_id=session.episode_id,
                      telemetry=world.telemetry() if hasattr(world, 'telemetry') else None,
                      joints=world.data.qpos[:7].tolist(), ctrl=world.data.ctrl[:8].tolist(),
                      images={c: session._render('camera=' + c)[1]['data'] for c in ('overhead', 'wrist')},
                      trace=world.export())
        self.directory.mkdir(exist_ok=True, parents=True)
        path = self.directory / (key + '.json')
        temp = path.with_suffix('.tmp')
        # 首行只存摘要，启动时不加载轨迹和图像。落盘成功后才释放世界。
        with temp.open('w', encoding='utf8') as stream:
            stream.write('{"summary": ')
            json.dump(info, stream)
            stream.write(',\n"snapshot": ')
            json.dump(record, stream, allow_nan=False)
            stream.write('}')
        temp.replace(path)
        self.metadata[key] = info
        del self.live[key]
        session._release()
        session.world = Snapshot(record)
        self.archived[key] = session
        world.close()

    def archived_session(self, key):
        if key not in self.archived:
            with (self.directory / (key + '.json')).open(encoding='utf8') as stream:
                record = json.load(stream)['snapshot']
            session = Sessions(Snapshot(record), media=self.default.media, simulation_id=key)
            session.episode_id = record['episode_id']
            self.archived[key] = session
        return self.archived[key]

    def dispatch(self, method, path, body):
        url = urlsplit(path)
        parts = url.path.split('/')
        if len(parts) < 2 or parts[1] not in ('simulations', 'sim'):
            return self.default.dispatch(method, path, body)
        if url.path == '/simulations':
            if method == 'GET':
                rows = sorted(map(self.summary, self.metadata), key=lambda row: row['created_at'], reverse=True)
                return 200, {'simulations': rows}
            if method == 'POST':
                return self.create(body)
        if len(parts) < 3 or parts[2] not in self.metadata:
            return _error(404, 'unknown simulation')
        key = parts[2]
        session = self.live.get(key)
        if method == 'POST' and parts[3:] == ['inspect'] and parts[1] == 'simulations':
            return 200, self.summary(key, body.get('session_id'))
        if parts[1] == 'sim':
            route = '/' + '/'.join(parts[3:])
            if session is None:
                if method == 'POST' and route == '/sessions' and body.get('role') != 'observer':
                    return _error(409, 'simulation finished')
                session = self.archived_session(key)
            try:
                return session.dispatch(method, route + ('?' + url.query if url.query else ''), body)
            except Exception:
                if key in self.live:
                    session.paused = True
                    self.metadata[key]['status'] = 'error'
                raise
        lifecycle = (len(parts) == 3 and method == 'DELETE' or
                     len(parts) == 4 and method == 'POST' and parts[3] in ('pause', 'resume', 'finish'))
        if lifecycle and 'session_id' in body:
            if session is None:
                return _error(409, 'simulation finished')
            if not session.holds_control(body['session_id']):
                return _error(403, 'controller lease required')
        if len(parts) == 3:
            if method == 'GET':
                return 200, self.summary(key)
            if method == 'DELETE':
                if self.default.media is not None:
                    self.default.media.delete_simulation(key)
                if session:
                    session.cancel_action()
                    session.world.close()
                    del self.live[key]
                else:
                    (self.directory / (key + '.json')).unlink(missing_ok=True)
                    self.archived.pop(key, None)
                del self.metadata[key]
                return 200, {'ok': True}
        if method == 'POST' and len(parts) == 4 and parts[3] in ('pause', 'resume', 'finish'):
            if parts[3] == 'finish':
                if session:
                    session.cancel_action()
                    self.finish(key)
            elif not session:
                return _error(409, 'simulation finished')
            else:
                session.paused = parts[3] == 'pause'
                if session.paused:
                    session.cancel_action('simulation_paused')
                self.metadata[key].pop('status', None)
            return 200, self.summary(key)
        return _error(404, 'unknown route')
