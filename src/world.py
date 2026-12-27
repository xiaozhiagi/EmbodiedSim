"""常驻的 Panda 世界，按 20 ms 控制周期同步推进。"""

import math

import mujoco as mj
import numpy as np

from .physics import control
from .physics.panda_scene import build_model
from .physics.rgbd import RGBD


_MAX_GRIPPER_WIDTH_M = .08
_STABLE_STEPS = 3
_TCP_SPEED_LIMIT_M_S = .01
_TCP_ERROR_LIMIT_M = .002
_FINGER_SPEED_LIMIT_M_S = .005
_GRIPPER_ERROR_LIMIT_M = .002
_CONTACT_FORCE_MIN_N = 1e-4


class PandaWorld:
    # 客户端应以动作含义和单位判断是否兼容，不能只看维度。
    spec = {
        'world_id': 'panda-tabletop', 'robot': 'franka_panda',
        'control_mode': 'world_tcp_delta', 'reference': 'previous_waypoint',
        'action_shape': [4], 'action_units': ['m', 'm', 'm', 'ratio'],
        'tcp_frame': 'world', 'tcp_orientation': 'fixed_downward',
        'tcp_rotation_matrix': [[1, 0, 0], [0, -1, 0], [0, 0, -1]],
        'gripper_semantics': 'absolute_opening', 'max_translation_m': .01,
        'gripper_opening_range': [0., 1.],  # 0 closed, 1 open (commands)
        'gripper_max_width_m': _MAX_GRIPPER_WIDTH_M,
        'telemetry': {
            'stable_steps': _STABLE_STEPS,
            'tcp_max_speed_m_s': _TCP_SPEED_LIMIT_M_S,
            'tcp_max_position_error_m': _TCP_ERROR_LIMIT_M,
            'gripper_max_finger_speed_m_s': _FINGER_SPEED_LIMIT_M_S,
            'gripper_max_width_error_m': _GRIPPER_ERROR_LIMIT_M,
            'gripper_stable_on_blocked_close': 'both_fingers_on_same_body',
            'contact_min_normal_force_n': _CONTACT_FORCE_MIN_N,
            'finger_contact_sample': 'end_of_step',
            'finger_contacts': 'load_bearing_contact_with_free_body',
            'unexpected_collision_sample': 'any_substep_or_end_of_step',
            'collision_exclusions': ['internal_robot', 'table_free_body', 'finger_free_body'],
        },
        'workspace_m': [[.25, .75], [-.35, .35], [.01, .65]],
        'control_hz': 50, 'physics_timestep': .002, 'substeps': 10,
        'state': ['tcp_x_m', 'tcp_y_m', 'tcp_z_m', 'measured_opening'],
        'cameras': ['overhead', 'wrist'], 'render_modes': ['rgb', 'depth'],
        'task_scoring': False,
    }

    def __init__(self):
        self.model = build_model()
        if not math.isclose(10 * self.model.opt.timestep, .02):
            raise ValueError('10 physics substeps must take 20 ms')
        self.data = mj.MjData(self.model)
        self._site = self.model.site('tcp').id
        slides = np.flatnonzero(self.model.jnt_type == mj.mjtJoint.mjJNT_SLIDE)
        self._fingers = self.model.jnt_qposadr[slides[:2]]
        self._finger_dofs = self.model.jnt_dofadr[slides[:2]]
        self._finger_bodies = tuple(self.model.body(name).id
                                    for name in ('left_finger', 'right_finger'))
        # Classify by the robot tree and free joints, not episode object names/poses.
        self._robot_bodies = {self.model.body('link0').id}
        for body in range(1, self.model.nbody):
            if self.model.body_parentid[body] in self._robot_bodies:
                self._robot_bodies.add(body)
        self._free_bodies = set(self.model.jnt_bodyid[
            self.model.jnt_type == mj.mjtJoint.mjJNT_FREE])
        self._table = self.model.geom('table').id
        self._vision = None
        self.reset()

    def reset(self, seed=0, jitter=.005):
        control.reset(self.model, self.data, seed, jitter)
        self._waypoint = self.data.site_xpos[self._site].copy()
        self._count = 0
        self._target_opening = float(self.data.ctrl[7] / 255.)
        self._tcp_stable_steps = self._gripper_stable_steps = 0
        self._sample_telemetry(count_step=False)
        return self.observe()

    def observe(self):
        state = self.data.site_xpos[self._site].tolist()
        state.append(float(self.data.qpos[self._fingers].sum() / _MAX_GRIPPER_WIDTH_M))
        return dict(state=state, step=self._count, sim_time=float(self.data.time))

    def _contacts(self):
        left, right = set(), set()
        fingers = dict(zip(self._finger_bodies, (left, right)))
        unexpected = False
        force = np.empty(6)
        for i, contact in enumerate(self.data.contact):
            g1, g2 = contact.geom
            if min(g1, g2) < 0 or contact.efc_address < 0 or contact.dist > 0:
                continue
            b1, b2 = self.model.geom_bodyid[[g1, g2]]
            r1, r2 = b1 in self._robot_bodies, b2 in self._robot_bodies
            if r1 and r2:
                continue
            # Use the welded body ID so compound rigid bodies behave as one object.
            w1, w2 = self.model.body_weldid[[b1, b2]]
            if (g1 == self._table and w2 in self._free_bodies or
                    g2 == self._table and w1 in self._free_bodies):
                continue
            mj.mj_contactForce(self.model, self.data, i, force)
            if force[0] <= _CONTACT_FORCE_MIN_N:
                continue
            if b1 in fingers and w2 in self._free_bodies:
                fingers[b1].add(w2)
            elif b2 in fingers and w1 in self._free_bodies:
                fingers[b2].add(w1)
            else:
                unexpected = True
        return bool(left), bool(right), bool(left & right), unexpected

    def _sample_telemetry(self, count_step=True, substep_collision=False):
        position = self.data.site_xpos[self._site]
        velocity = np.empty(6)
        mj.mj_objectVelocity(self.model, self.data, mj.mjtObj.mjOBJ_SITE,
                             self._site, velocity, 0)
        speed = math.hypot(*velocity[3:])
        error = math.dist(position, self._waypoint)
        width = float(self.data.qpos[self._fingers].sum())
        width_error = width - self._target_opening * _MAX_GRIPPER_WIDTH_M
        left, right, same, unexpected = self._contacts()
        if count_step:
            tcp_settled = speed <= _TCP_SPEED_LIMIT_M_S and error <= _TCP_ERROR_LIMIT_M
            fingers_slow = max(abs(self.data.qvel[self._finger_dofs])) <= _FINGER_SPEED_LIMIT_M_S
            # A held object can block closing without making the gripper unstable.
            gripper_settled = fingers_slow and (abs(width_error) <= _GRIPPER_ERROR_LIMIT_M
                                                or (same and width_error > 0))
            self._tcp_stable_steps = (min(self._tcp_stable_steps + 1, _STABLE_STEPS)
                                      if tcp_settled else 0)
            self._gripper_stable_steps = (min(self._gripper_stable_steps + 1, _STABLE_STEPS)
                                          if gripper_settled else 0)
        self._telemetry = {
            'tcp': dict(position=position.tolist(), target_position=self._waypoint.tolist(),
                        speed_m_s=speed, position_error_m=error,
                        stable=self._tcp_stable_steps >= _STABLE_STEPS),
            'gripper': dict(opening=width / _MAX_GRIPPER_WIDTH_M,
                            target_opening=self._target_opening, width_m=width,
                            stable=self._gripper_stable_steps >= _STABLE_STEPS,
                            left_contact=left, right_contact=right, same_body=same),
            'unexpected_collision': substep_collision or unexpected,
        }

    def telemetry(self):
        """Return a detached JSON snapshot of the last completed control sample."""
        tcp = dict(self._telemetry['tcp'])
        tcp['position'] = list(tcp['position'])
        tcp['target_position'] = list(tcp['target_position'])
        return dict(tcp=tcp, gripper=dict(self._telemetry['gripper']),
                    unexpected_collision=self._telemetry['unexpected_collision'])

    def step(self, action):
        applied = control.validate_action(action)
        waypoint = self._waypoint + applied[:3]
        x, y, z = waypoint
        if not (.25 <= x <= .75 and abs(y) <= .35 and .01 <= z <= .65):
            raise ValueError('Commanded waypoint is outside the workspace')

        # 求解器会原地修改关节角；每次只从上次已提交的目标热启动。
        ik = mj.MjData(self.model)
        ik.qpos[:] = self.data.qpos
        ik.qpos[:7] = self.data.ctrl[:7]
        try:
            q = control.solve_ik(self.model, ik, self._site, waypoint)
        except np.linalg.LinAlgError as exc:
            raise ValueError('IK solver failed') from exc
        if q is None or not np.isfinite(q).all():
            raise ValueError('IK solver failed')

        prev = self.data.ctrl[:8].copy()
        delta = np.r_[q, applied[3] * 255.] - prev
        collision = False
        for sub in range(1, 11):
            self.data.ctrl[:8] = prev + (sub / 10) * delta
            mj.mj_step(self.model, self.data)
            if not collision:
                collision = self._contacts()[3]
        mj.mj_forward(self.model, self.data)
        if np.any(waypoint != self._waypoint):
            self._tcp_stable_steps = 0
        if applied[3] != self._target_opening:
            self._gripper_stable_steps = 0
        self._waypoint = waypoint
        self._target_opening = float(applied[3])
        self._count += 1
        self._sample_telemetry(substep_collision=collision)
        return dict(self.observe(), applied_action=applied.tolist())

    def render(self, camera, mode):
        if not isinstance(camera, str) or camera not in ('overhead', 'wrist'):
            raise ValueError('camera must be overhead or wrist')
        if not isinstance(mode, str) or mode not in ('rgb', 'depth'):
            raise ValueError('mode must be rgb or depth')
        if self._vision is None:
            self._vision = RGBD(self.model)
        rgb, depth = self._vision.capture(self.data, camera)
        return rgb if mode == 'rgb' else depth

    def _portfolio_renderer(self):
        # 仅供控制台观察，策略使用的 RGB-D 相机规格保持不变。
        if getattr(self, '_portfolio', None) is None:
            from .views import PortfolioViews
            self._portfolio = PortfolioViews(self.model)
        return self._portfolio

    def portfolio_views(self):
        return self._portfolio_renderer().capture(self.data)

    def orbit(self, azimuth, elevation, distance):
        return self._portfolio_renderer().orbit(self.data, azimuth, elevation, distance)

    def close(self):
        if getattr(self, '_portfolio', None) is not None:
            self._portfolio.close()
            self._portfolio = None
        if self._vision is not None:
            self._vision.close()
            self._vision = None
