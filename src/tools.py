"""Tool definitions shared by the web UI, SDK, function calls and MCP."""
import base64
import json
import math
from io import BytesIO

from PIL import Image
from jsonschema import Draft202012Validator

from .actions import ACTION_SCHEMAS
from .projection import PIXEL_SCHEMA, project_pixels


def number(lo, hi):
    return dict(type='number', minimum=lo, maximum=hi)


def tool(name, title, description, props, example, access='read'):
    schema = dict(type='object', properties=props, required=list(props), additionalProperties=False)
    return dict(name=name, title=title, description=description, inputSchema=schema,
                access=access, example=example)


CAM = dict(type='string', enum=['overhead', 'wrist'])
TOOLS = [
    tool('observe', 'Synchronized observation', 'Return RGB images in the requested camera order, the measured TCP position and gripper opening.',
         {'cameras': dict(type='array', items=CAM, uniqueItems=True, minItems=1, maxItems=2)},
         {'cameras': ['overhead', 'wrist']}),
    tool('robot_state', 'Robot state', 'Read world-frame TCP xyz in meters and the measured gripper opening ratio without advancing time.', {}, {}),
    tool('camera_orbit', 'Orbit camera', 'Render a view using azimuth and elevation in degrees and distance in meters without changing the world.',
         dict(azimuth=number(-360, 360), elevation=number(-89, 89), distance=number(.3, 3)),
         dict(azimuth=150, elevation=-28, distance=1.15)),
    tool('pixel_to_world', 'Pixel to world coordinates', 'Use current depth to project a pixel (origin at top left) into world coordinates. Returns the visible surface point, not the object center.',
         dict(camera=CAM, u=dict(type='integer', minimum=0, maximum=319),
              v=dict(type='integer', minimum=0, maximum=239)), dict(camera='overhead', u=100, v=183)),
    tool('move_relative', 'Move the end effector', 'Move one step from the last commanded waypoint in world coordinates (meters). Limit displacement to 0.01 m and keep the gripper target unchanged.',
         {k: number(-.01, .01) for k in ('dx','dy','dz')}, dict(dx=0,dy=0,dz=-.005), 'write'),
    tool('set_gripper', 'Set gripper opening', 'Set the absolute target opening (0 closed, 1 open) and advance one 20 ms cycle. The gripper may not reach the target in one cycle.',
         dict(opening=number(0, 1)), dict(opening=1), 'write'),
    tool('stop_motion', 'Stop motion', 'Release control and reject further writes from this session. Past actions are not undone.', {}, {}, 'write'),
]
ACTION_INFO = {
    'execute_action_chunk': ('Execute action chunk', 'Execute a prefix of a bounded sequence of 20 ms actions. Each row is [dx, dy, dz, absolute gripper opening]. Unexecuted actions are discarded.', {'actions': [[0, 0, -.002, 1]] * 2, 'execution_horizon': 1}),
    'move_to': ('Move to position', 'Move to absolute world-frame TCP coordinates in meters, preserving orientation and gripper target.', {'x': .55, 'y': 0, 'z': .48}),
    'wait_until_stable': ('Wait until stable', 'Hold targets and advance bounded steps until TCP and gripper stabilize.', {'max_steps': 50}),
    'simulation_step': ('Advance simulation', 'Advance a bounded number of control cycles while holding existing targets.', {'steps': 5}),
    'execute_trajectory': ('Execute trajectory', 'Execute a bounded sequence of explicit move_to and set_gripper commands. Stop after the first failure.', {'actions': [{'type': 'move_to', 'position': [.55, 0, .48]}]}),
}
for name, (title, description, example) in ACTION_INFO.items():
    TOOLS.append(dict(name=name, title=title, description=description, example=example,
                      access='write', inputSchema=ACTION_SCHEMAS[name]))
TOOLS += [
    tool('get_robot_spec', 'Robot specification', 'Read robot capabilities, units, action reference and control timing.', {}, {}),
    tool('cancel_motion', 'Cancel motion', 'Cancel the current motion batch without releasing control. Applied steps are not undone.', {}, {}, 'write'),
    tool('simulation_release_control', 'Release control', 'Cancel pending motion and release the exclusive control lease.', {}, {}, 'write'),
]
for spec in TOOLS:
    if spec['name'] == 'pixel_to_world':
        spec.update(inputSchema=PIXEL_SCHEMA, description='Project one pixel or a batch of pixels onto visible surfaces. Supply episode_id and expected_step together to reject stale observations.')
    elif spec['name'] == 'set_gripper':
        spec.update(inputSchema=ACTION_SCHEMAS['set_gripper'], description='Set the absolute target opening. Defaults to one 20 ms step; use until_stable or until_contact for bounded multi-step execution.')
    elif spec['name'] == 'robot_state':
        spec['description'] = 'Read measured and target TCP and gripper state, stability and contact feedback without advancing time.'
REGISTRY = {t['name']: t for t in TOOLS}


def image(rgb):
    buf = BytesIO()
    Image.fromarray(rgb).save(buf, 'JPEG', quality=92)
    return dict(type='image', mimeType='image/jpeg', data=base64.b64encode(buf.getvalue()).decode())


def project(world, camera, u, v):
    return project_pixels(world, dict(camera=camera, u=u, v=v), '', 0)['surface_xyz_m']


def invoke(manager, sid, body):
    name = body.get('name')
    if not isinstance(name, str) or name not in REGISTRY:
        return 400, {'error':'unknown tool'}
    item = REGISTRY[name]
    args = body.get('arguments')
    json.dumps(args, allow_nan=False)
    problem = next(Draft202012Validator(item['inputSchema']).iter_errors(args), None)
    if problem:
        return 400, {'error':problem.message}
    world = manager.world
    result = manager._observation(world.observe())
    blocks = []
    if item['access'] == 'write':
        if sid != manager._controller:
            return 403, {'error':'controller lease required'}
        # Reuse the session commit record so retries cannot move the robot twice.
        if name == 'cancel_motion':
            result = manager.cancel_action()
            return 200, tool_result(result)
        code, result = manager._write('tool', body)
        if code != 200:
            return code, result
    elif name in ('observe', 'camera_orbit'):
        mode = body.get('image_mode', 'inline')
        if mode not in ('inline', 'url'):
            return 400, {'error': 'image_mode must be url or inline'}
        if mode == 'url' and manager.media is None:
            return 503, {'error': 'No LAN image address. Set EMBODIED_SIM_MEDIA_HOST to a local private IPv4 address and restart the service, or use --image-mode inline.'}
        if name == 'observe':
            result['cameras'] = args['cameras']
            frames = [(cam, world.render(cam, 'rgb')) for cam in args['cameras']]
            parameters = None
        else:
            frames = [('orbit', world.orbit(args['azimuth'], args['elevation'], args['distance']))]
            parameters = args
        if mode == 'inline':
            blocks = [image(rgb) for _, rgb in frames]
        else:
            try:
                result['images'] = [manager.media.put(manager.simulation_id, manager.episode_id,
                                                      result['step'], camera, rgb, parameters)
                                    for camera, rgb in frames]
            except OSError:
                return 503, {'error': 'Could not save the JPEG snapshot. Check local storage.'}
    elif name == 'pixel_to_world':
        if not hasattr(world, 'model'):
            return 409, {'error': 'Archived simulations do not retain depth'}
        result.update(project_pixels(world, args, manager.episode_id, result['step']))
    elif name == 'robot_state' and hasattr(world, 'telemetry'):
        result.update(world.telemetry())
    elif name == 'get_robot_spec':
        result['spec'] = world.spec
    return 200, tool_result(result, blocks)


def tool_result(result, blocks=()):
    return dict(content=[dict(type='text', text=json.dumps(result, allow_nan=False)), *blocks],
                structuredContent=result)


def apply_tool(manager, body):
    args = body['arguments']
    world = manager.world
    if body['name'] in ('stop_motion', 'simulation_release_control'):
        manager._release()
        return dict(world.observe(), control_released=True)
    if body['name'] == 'move_relative':
        xyz = [args[k] for k in ('dx','dy','dz')]
        if math.hypot(*xyz) > .01:
            raise ValueError('Displacement exceeds 10 mm')
        return world.step(xyz + [float(world.data.ctrl[7])/255])
    if body['name'] == 'set_gripper':
        return world.step([0,0,0,args['opening']])
    raise ValueError('Unknown write operation')
