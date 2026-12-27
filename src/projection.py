"""Project camera pixels onto the current visible surfaces in world coordinates."""

import math

import numpy as np
from jsonschema import Draft202012Validator


_U = {'type': 'integer', 'minimum': 0, 'maximum': 319}
_V = {'type': 'integer', 'minimum': 0, 'maximum': 239}
PIXEL_SCHEMA = {
    'type': 'object',
    'properties': {
        'camera': {'type': 'string', 'enum': ['overhead', 'wrist']},
        'u': _U,
        'v': _V,
        'pixels': {
            'type': 'array', 'minItems': 1, 'maxItems': 64,
            'items': {
                'type': 'array', 'minItems': 2, 'maxItems': 2,
                'prefixItems': [_U, _V],
            },
        },
        'expected_step': {'type': 'integer', 'minimum': 0},
        'episode_id': {'type': 'string', 'minLength': 1},
    },
    'required': ['camera'],
    'additionalProperties': False,
    'oneOf': [
        {'required': ['u', 'v'], 'not': {'required': ['pixels']}},
        {'required': ['pixels'], 'not': {'anyOf': [{'required': ['u']}, {'required': ['v']}]}},
    ],
    'dependentRequired': {'expected_step': ['episode_id'], 'episode_id': ['expected_step']},
}
_VALIDATOR = Draft202012Validator(PIXEL_SCHEMA)


def project_pixels(world, args, episode_id, step) -> dict:
    """Project one pixel or an ordered batch against a single depth render."""
    problem = next(_VALIDATOR.iter_errors(args), None)
    if problem is not None:
        raise ValueError(problem.message)
    if 'expected_step' in args and (args['expected_step'], args['episode_id']) != (step, episode_id):
        raise ValueError('stale frame')

    camera = args['camera']
    depth = world.render(camera, 'depth')
    h, w = depth.shape
    model = world.model
    cutoff = model.vis.map.zfar * model.stat.extent * .999
    i = model.camera(camera).id
    f = h / (2 * math.tan(math.radians(model.cam_fovy[i]) / 2))
    origin = world.data.cam_xpos[i]
    rotation = world.data.cam_xmat[i].reshape(3, 3)

    def surface(u, v):
        if not (0 <= u < w and 0 <= v < h):
            return None
        z = float(depth[int(v), int(u)])
        if not 0 < z < cutoff:
            return None
        ray = np.array([(u + .5 - w / 2) / f, (h / 2 - v - .5) / f, -1])
        return (origin + rotation @ (ray * z)).tolist()

    if 'pixels' in args:
        points = []
        for u, v in args['pixels']:
            xyz = surface(u, v)
            points.append({'valid': xyz is not None, 'xyz': xyz})
        return {'points': points}

    xyz = surface(args['u'], args['v'])
    if xyz is None:
        raise ValueError('No valid depth at this pixel')
    return {'surface_xyz_m': xyz}
