"""Connect to a running EmbodiedSim service over MCP stdio."""

import argparse
import asyncio
import json
import sys
from collections import defaultdict
from contextlib import suppress
from copy import deepcopy
from pathlib import Path

from mcp import types
from mcp.server.lowlevel import Server
from mcp.server.stdio import stdio_server

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.client import SimClient, SimError
from src.sim_config import DEFAULT_URL
from src.tools import REGISTRY


MANAGEMENT = {
    'simulation_list': ('List simulations by status. Active includes all unfinished tasks. Returns total before pagination.', 'read'),
    'simulation_get': ('Read simulation progress and control availability without acquiring control.', 'read'),
    'simulation_create': ('Create only for a new task. Save and reuse the returned simulation_id.', 'write'),
    'simulation_acquire_control': ('Acquire exclusive control of an existing live simulation. Never displaces another controller.', 'write'),
    'simulation_pause': ('Pause a simulation', 'write'),
    'simulation_resume': ('Resume a simulation', 'write'),
    'simulation_finish': ('Finish a simulation', 'write'),
    'simulation_delete': ('Permanently delete a live simulation you control. Requires confirm=true.', 'write'),
}


LIST_FIELDS = ('simulation_id', 'name', 'status', 'step')
DETAIL_FIELDS = LIST_FIELDS + ('episode_id', 'sim_time', 'motion_active')


def agent_summary(info, fields=DETAIL_FIELDS):
    return {key: info[key] for key in fields if key in info}


def agent_control(info, allow_write):
    if info.get('status') == 'finished':
        return dict(held_by_me=False, occupied=False, can_acquire=False)
    lease = info.get('control') or {}
    occupied = lease.get('occupied')
    held = lease.get('held_by_me')
    available = None if occupied is None else not occupied
    return dict(held_by_me=held if allow_write else False, occupied=occupied,
                can_acquire=available if allow_write else False)


CAMERA_TOOLS = {'observe', 'camera_orbit'}


def call_session_tool(env, name, arguments, image_mode):
    if image_mode != 'url' or name not in CAMERA_TOOLS:
        return env.call_tool(name, arguments)
    result = env.call_tool(name, arguments, image_mode='url')
    if any(item.get('type') == 'image' for item in result['content']):
        raise SimError('The EmbodiedSim service returned inline images instead of URLs. '
                       'Update and restart the EmbodiedSim service to use URL image mode.')
    return result


class TaskSessions:
    def __init__(self, client, allow_write):
        self.client = client
        self.allow_write = allow_write
        self.owned = set()
        self.attached = set()
        self.sessions = {}
        self.stopped = set()

    def release(self, sid):
        env = self.sessions.pop(sid, None)
        if env is not None:
            with suppress(SimError):  # Finished or deleted simulations may have dropped the session.
                env.close()

    def close(self):
        for sid in list(self.sessions):
            self.release(sid)

    def list_tools(self):
        for name, (description, access) in MANAGEMENT.items():
            example = {'name': 'Grasping experiment'} if name == 'simulation_create' else {}
            properties = {k: dict(type='string', pattern=r'\S') for k in example}
            if name == 'simulation_delete':
                properties['confirm'] = dict(type='boolean', const=True)
                example['confirm'] = True
            if name == 'simulation_list':
                properties.update(status=dict(type='string', enum=['active','idle','running','paused','error','finished']),
                                  limit=dict(type='integer', minimum=1, maximum=100, default=20),
                                  offset=dict(type='integer', minimum=0, default=0))
            yield dict(name=name, title=description, description=description, access=access,
                       example=example, inputSchema=dict(type='object', additionalProperties=False,
                                                         properties=properties, required=list(example)))
        for spec in self.client.list_tools():
            if spec['name'] not in MANAGEMENT:
                yield deepcopy(spec)

    def manage(self, name, sid, arguments):
        if name == 'simulation_list':
            rows = self.client.list_simulations()
            status = arguments.get('status')
            if status == 'active':
                rows = [r for r in rows if r.get('status') != 'finished']
            elif status:
                rows = [r for r in rows if r.get('status') == status]
            start, size = int(arguments.get('offset', 0)), int(arguments.get('limit', 20))
            return dict(total=len(rows), simulations=[agent_summary(r, LIST_FIELDS)
                        for r in rows[start:start+size]])
        if name == 'simulation_create':
            result = self.client.create_simulation(arguments['name'], source='MCP')
            self.owned.add(result['simulation_id'])
            return agent_summary(result)
        action = name.removeprefix('simulation_')
        if action == 'get':
            info = self.client.get_simulation(sid)
            env = self.sessions.get(sid)
            if env is not None and info.get('control') is not None:
                info = self.client.get_simulation(sid, session_id=env.session_id)
            return dict(agent_summary(info), control=agent_control(info, self.allow_write))
        if action == 'acquire_control':
            # Re-request the lease explicitly so an expired cached session is not
            # mistaken for control. The server never evicts another controller.
            self.release(sid)
            self.connect(sid, 'controller')
            self.attached.add(sid)
            self.stopped.discard(sid)
            return {'simulation_id': sid, 'control_acquired': True}
        if action == 'delete' and arguments.get('confirm') is not True:
            raise SimError('Set confirm to true to permanently delete this simulation.')
        info = self.client.get_simulation(sid)
        if info.get('status') == 'finished':
            raise SimError('simulation finished')
        if info.get('lifecycle_lease') is not True:
            raise SimError('Lifecycle changes require an updated EmbodiedSim service. Restart it from the matching source checkout.')
        env = self.controller(sid)
        try:
            result = getattr(self.client, action + '_simulation')(sid, session_id=env.session_id)
        except SimError as exc:
            if str(exc) == 'controller lease required':
                self.release(sid)
                self.stopped.add(sid)
            raise
        if action in ('finish', 'delete'):
            self.release(sid)
            self.owned.discard(sid)
            self.attached.discard(sid)
            self.stopped.discard(sid)
        return agent_summary(result, ('ok',)) if action == 'delete' else agent_summary(result)

    def connect(self, sid, role):
        env = self.client.connect(role=role, simulation_id=sid)
        self.sessions[sid] = env
        return env

    def controller(self, sid):
        if sid in self.stopped:
            raise SimError('This session has released control. Call simulation_acquire_control to acquire it again.')
        if sid not in self.owned and sid not in self.attached:
            raise SimError('Call simulation_acquire_control before writing to this existing simulation.')
        env = self.sessions.get(sid)
        if env is None or env.role != 'controller':
            self.release(sid)
            env = self.connect(sid, 'controller')
        return env

    def call_tool(self, name, arguments, write, *, image_mode='url'):
        arguments = dict(arguments)
        sid = arguments.pop('simulation_id', None)
        if name not in ('simulation_list', 'simulation_create') and (
                self.allow_write or name in MANAGEMENT or sid is not None):
            if not isinstance(sid, str) or not sid.strip():
                raise ValueError('simulation_id required')
        if write and not self.allow_write:
            raise SimError('Start the MCP adapter with --allow-write to use this tool.')
        if name in MANAGEMENT:
            data = self.manage(name, sid, arguments)
            return dict(structuredContent=data, content=[dict(type='text', text=json.dumps(
                data, ensure_ascii=False))])
        for attempt in range(2):
            env = self.controller(sid) if write else self.sessions.get(sid)
            if env is None:
                env = self.connect(sid, 'observer')
            try:
                result = call_session_tool(env, name, arguments, image_mode)
            except SimError as exc:
                if str(exc) not in ('unknown session', 'controller lease required'):
                    raise
                self.release(sid)
                if attempt:
                    raise
                continue
            if result['structuredContent'].get('control_released'):
                self.stopped.add(sid)
                self.release(sid)
            if sid is not None:
                result['structuredContent']['simulation_id'] = sid
                if result['content'] and result['content'][0].get('type') == 'text':
                    result['content'][0]['text'] = json.dumps(result['structuredContent'], ensure_ascii=False)
            return result


def create_server(env, *, allow_write=False, image_mode='url'):
    if hasattr(type(env), 'list_simulations'):
        env = TaskSessions(env, allow_write)
    tasks = isinstance(env, TaskSessions)
    server = Server('EmbodiedSim')
    registry = {}
    specs = list(env.list_tools())
    # Only legacy HTTP servers need the old wire name.
    aliases = {}
    if not any(s['name'] == 'simulation_release_control' for s in specs):
        aliases['simulation_release_control'] = 'stop_motion'
    for spec in specs:
        if spec['name'] == 'stop_motion':
            if not aliases:
                continue
            spec = dict(spec, name='simulation_release_control')
        access = spec['access']
        if access != 'read' and not (allow_write and access == 'write'):
            continue
        name = spec['name']
        # Older services may still advertise localized text. Keep remote schemas and access.
        if name in REGISTRY:
            local = REGISTRY[name]
            spec = dict(spec, title=local['title'], description=local['description'],
                        example=deepcopy(local['example']))
        if tasks and name not in ('simulation_create', 'simulation_list'):
            schema = spec['inputSchema']
            schema.setdefault('properties', {})['simulation_id'] = dict(type='string', pattern=r'\S')
            if allow_write or name in MANAGEMENT:
                schema.setdefault('required', []).append('simulation_id')
                spec['example'] = dict(spec.get('example') or {}, simulation_id='<simulation_id>')
        description = spec['description']
        if name in CAMERA_TOOLS:
            description += (' Camera images are returned as URLs.' if image_mode == 'url'
                            else ' Camera images are included inline.')
        registry[name] = types.Tool(
            name=name, title=spec['title'], description=description,
            inputSchema=spec['inputSchema'],
            annotations=types.ToolAnnotations(readOnlyHint=access == 'read'),
            _meta={'access': access, 'example': spec.get('example')},
        )

    locks = defaultdict(asyncio.Lock)

    @server.list_tools()
    async def list_tools():
        return list(registry.values())

    @server.call_tool()
    async def call_tool(name, arguments):
        if name not in registry:
            raise ValueError(f'Unknown or unauthorized tool: {name}')
        sid = arguments.get('simulation_id')
        # Cancellation uses the existing lease and must not wait behind motion.
        if tasks and name == 'cancel_motion':
            current = env.sessions.get(sid) if isinstance(sid, str) else None
            if current is None or current.role != 'controller':
                raise ValueError('Acquire control before cancelling motion.')
            result = await asyncio.to_thread(current.cancel_motion, {})
            return types.CallToolResult.model_validate(result)
        # Serialize each task independently; unrelated tasks remain responsive.
        async with locks[sid if tasks and isinstance(sid, str) else None]:
            try:
                if tasks:
                    write = not registry[name].annotations.readOnlyHint
                    result = await asyncio.to_thread(env.call_tool, aliases.get(name, name), arguments, write,
                                                     image_mode=image_mode)
                else:
                    result = await asyncio.to_thread(call_session_tool, env, aliases.get(name, name), arguments,
                                                     image_mode)
            except SimError as exc:
                codes = {
                    'unknown simulation': ('unknown_simulation', 'This simulation no longer exists. Use simulation_list to find available tasks.'),
                    'controller lease occupied': ('control_occupied', 'Another client controls this simulation. You can observe it or wait for the lease to be released.'),
                    'controller lease required': ('control_required', 'The control lease expired or was released. Call simulation_acquire_control and try again.'),
                    'simulation paused': ('simulation_paused', 'This simulation is paused. Call simulation_resume before moving the arm.'),
                    'simulation finished': ('simulation_finished', 'This simulation is finished. You can read its archived state, but cannot change it via MCP.'),
                    'stale episode_id': ('state_conflict', 'The simulation was reset. Observe its current state before retrying.'),
                    'stale frame': ('stale_frame', 'The observation is stale. Call observe again before projecting.'),
                    'motion in progress': ('motion_in_progress', 'Wait for the current batch or call cancel_motion.'),
                    'expected_step mismatch': ('state_conflict', 'The simulation has advanced. Observe its current state before retrying.'),
                }
                code, message = codes.get(str(exc), ('simulation_error', str(exc)))
                data = dict(code=code, message=message)
                if isinstance(arguments.get('simulation_id'), str):
                    data['simulation_id'] = arguments['simulation_id']
                return types.CallToolResult(isError=True, structuredContent=data,
                                            content=[types.TextContent(type='text', text=message)])
        return types.CallToolResult.model_validate(result)

    return server


async def serve(server):
    async with stdio_server() as (reader, writer):
        await server.run(reader, writer, server.create_initialization_options())


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--url', default=DEFAULT_URL)
    parser.add_argument('--allow-write', action='store_true', help='Allow creating and controlling separate simulations')
    parser.add_argument('--image-mode', choices=('url', 'inline'), default='url',
                        help='Return camera images as URLs (default) or inline Base64')
    args = parser.parse_args(argv)
    options = dict(allow_write=args.allow_write, image_mode=args.image_mode)
    client = SimClient(args.url)
    if not hasattr(type(client), 'list_simulations'):
        # Older SDKs only support a single session.
        role = 'controller' if args.allow_write else 'observer'
        with client.connect(role=role) as env:
            asyncio.run(serve(create_server(env, **options)))
        return
    tasks = TaskSessions(client, args.allow_write)
    try:
        asyncio.run(serve(create_server(tasks, **options)))
    finally:
        tasks.close()


if __name__ == '__main__':
    main()
