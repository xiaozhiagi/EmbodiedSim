"""Bounded simulated control jobs, advanced one control cycle at a time."""
import math

from jsonschema import Draft202012Validator

LIMIT = 250

def number(lo, hi):
    return dict(type='number', minimum=lo, maximum=hi)

def integer(hi):
    return dict(type='integer', minimum=1, maximum=hi)

def obj(props, *required):
    return dict(type='object', properties=props, required=list(required), additionalProperties=False)

def vec(*items):
    return dict(type='array', minItems=len(items), maxItems=len(items), prefixItems=list(items))

def arr(item, limit):
    return dict(type='array', items=item, minItems=1, maxItems=limit)

D = number(-.01, .01)
G = number(0, 1)
X, Y, Z = number(.25, .75), number(-.35, .35), number(.01, .65)
MOVE = dict(speed=number(.01,.5), tolerance=number(.0005,.02), max_steps=integer(LIMIT), wait_until_stable=dict(type='boolean'))
GRIP = dict(opening=G, mode=dict(enum=['step','until_stable','until_contact']), max_steps=integer(LIMIT))
ACTION_SCHEMAS = {
    'execute_action_chunk': dict(obj(dict(actions=arr(vec(D,D,D,G),LIMIT), segments=arr(obj(dict(delta_per_step=vec(D,D,D),gripper=G,steps=integer(LIMIT)), 'delta_per_step','gripper','steps'),32), execution_horizon=integer(LIMIT))), oneOf=[{'required':['actions']},{'required':['segments']}]),
    'move_to': obj(dict(x=X,y=Y,z=Z,**MOVE),'x','y','z'),
    'set_gripper': obj(GRIP,'opening'),
    'wait_until_stable': obj(dict(max_steps=integer(LIMIT))),
    'simulation_step': obj(dict(steps=integer(LIMIT)),'steps'),
    'execute_trajectory': obj(dict(max_steps=integer(LIMIT), actions=arr(dict(oneOf=[obj(dict(type=dict(const='move_to'),position=vec(X,Y,Z),**MOVE),'type','position'),obj(dict(type=dict(const='set_gripper'),**GRIP),'type','opening')]),16)),'actions'),
}

class Halt(Exception):
    pass

def prepare(world, name, args):
    """Validate complete input before scheduling (including discarded chunk suffix)."""
    bad = next(Draft202012Validator(ACTION_SCHEMAS[name]).iter_errors(args), None)
    if bad:
        raise ValueError(bad.message)
    if name != 'execute_action_chunk':
        return args
    rows = args.get('actions')
    if rows is None:
        if sum(x['steps'] for x in args['segments']) > LIMIT:
            raise ValueError('Expanded action chunk exceeds the step limit')
        rows = [s['delta_per_step'] + [s['gripper']] for s in args['segments'] for _ in range(int(s['steps']))]
    horizon = int(args.get('execution_horizon', len(rows)))
    if horizon > len(rows):
        raise ValueError('execution_horizon exceeds the number of actions')
    target = list(world.telemetry()['tcp']['target_position'])
    limits = world.spec['workspace_m']
    for i, row in enumerate(rows):
        if math.hypot(*row[:3]) > .01:
            raise ValueError('Displacement exceeds 10 mm')
        if i < horizon:
            target = [a+b for a,b in zip(target,row[:3])]
            if any(not lo-1e-12 <= v <= hi+1e-12 for v,(lo,hi) in zip(target,limits)):
                raise ValueError('Commanded waypoint is outside the workspace')
    return dict(rows=rows, horizon=horizon)


def action_cycles(world, name, args):
    """Yield after each physical step; return a compact terminal summary."""
    start = world.observe()
    count = 0
    details = {}
    def step(row):
        nonlocal count
        try:
            world.step(row)
        except ValueError as exc:
            text = str(exc).lower()
            if 'workspace' in text or 'ik solver' in text:
                raise Halt('workspace_limit' if 'workspace' in text else 'ik_failed') from exc
            raise
        count += 1
        telemetry = world.telemetry()
        if telemetry['unexpected_collision']:
            raise Halt('unexpected_collision')
        if telemetry['tcp']['position_error_m'] > .05:
            raise Halt('tracking_error')
        yield

    def primitive(kind, a, budget):
        budget = min(budget, int(a.get('max_steps', 100)))
        if kind == 'simulation_step':
            budget = int(a['steps'])
        goal = None
        if kind == 'move_to':
            goal = [a[k] for k in ('x','y','z')] if 'x' in a else a['position']
            details['target_xyz'] = goal
        if kind == 'set_gripper':
            details['target_opening'] = a['opening']
        contact = 0
        for _ in range(budget):
            tel = world.telemetry()
            tcp, gripper = tel['tcp'], tel['gripper']
            delta = [0.,0.,0.]
            if goal is not None:
                offset = [v-w for v,w in zip(goal,tcp['target_position'])]
                length = math.hypot(*offset)
                if tcp['position_error_m'] > .05:
                    raise Halt('tracking_error')
                scale = min(1., a.get('speed',.2)*.02/length) if length > 1e-12 else 0.
                delta = [v*scale for v in offset]
            yield from step(delta + [a.get('opening',gripper['target_opening'])])
            tel = world.telemetry()
            tcp, gripper = tel['tcp'], tel['gripper']
            if goal is not None and math.dist(tcp['target_position'],goal) < 1e-8 and math.dist(tcp['position'],goal) <= a.get('tolerance',.002) and (not a.get('wait_until_stable',True) or tcp['stable']):
                return 'target_reached'
            if kind == 'set_gripper':
                mode = a.get('mode','step')
                contact = contact+1 if all(gripper[k] for k in ('left_contact','right_contact','same_body')) else 0
                if mode == 'step':
                    return 'completed'
                if mode == 'until_contact' and contact >= 3 and gripper['stable']:
                    return 'contact_stable'
                if mode == 'until_stable' and gripper['stable']:
                    return 'stable'
            if kind == 'wait_until_stable' and tcp['stable'] and gripper['stable']:
                return 'stable'
        if kind == 'simulation_step':
            return 'completed'
        raise Halt('step_budget_exhausted')

    reason = 'completed'
    success = True
    try:
        if name == 'execute_action_chunk':
            details['actions_received'] = len(args['rows'])
            for row in args['rows'][:args['horizon']]:
                yield from step(row)
        elif name == 'execute_trajectory':
            details['results'] = []
            for i, a in enumerate(args['actions']):
                before = count
                try:
                    result = yield from primitive(a['type'],a,int(args.get('max_steps',LIMIT))-count)
                except Halt as exc:
                    details['results'].append(dict(index=i, steps=count-before, status=str(exc)))
                    raise
                details['results'].append(dict(index=i, steps=count-before, status=result))
        else:
            reason = yield from primitive(name,args,LIMIT)
    except Halt as exc:
        success, reason = False, str(exc)
    except GeneratorExit:
        raise
    if name == 'execute_action_chunk':
        details.update(actions_executed=count, actions_discarded=len(args['rows'])-count)
    return summarize(world, start, success, reason, details)


def summarize(world, start, success, reason, details=None):
    frame = world.observe()
    return dict(frame, **world.telemetry(), **(details or {}), success=success,
                termination_reason=reason, steps_executed=frame['step']-start['step'],
                start_step=start['step'], end_step=frame['step'],
                sim_time_advanced=frame['sim_time']-start['sim_time'])
