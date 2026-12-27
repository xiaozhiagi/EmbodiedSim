"""Panda 场景重置、动作限幅和逆运动学。"""

import math
from numbers import Integral, Real

import mujoco as mj
import numpy as np


_DOWN = np.diag([1., -1., -1.])


def reset(model, data, seed, jitter):
    if isinstance(seed, bool) or not isinstance(seed, Integral) or seed < 0:
        raise ValueError('seed 必须是非负整数')
    if isinstance(jitter, bool) or not isinstance(jitter, Real):
        raise ValueError('jitter 必须是实数')
    if not 0 <= jitter <= 0.035:
        raise ValueError('jitter 必须是 0 到 0.035 米之间的有限数值（含端点）')
    jitter = float(jitter)
    rng = np.random.default_rng(int(seed))
    mj.mj_resetDataKeyframe(model, data, model.key('home').id)
    # 固定采样顺序，确保同一种子能复现原布局。
    for name in ('red', 'blue'):
        joint = model.body_jntadr[model.body(name).id]
        if joint < 0 or model.jnt_type[joint] != mj.mjtJoint.mjJNT_FREE:
            raise ValueError(f'{name} 必须具有自由关节')
        addr = model.jnt_qposadr[joint]
        data.qpos[addr:addr+2] += rng.uniform(-jitter, jitter, 2)
    data.ctrl[:7] = data.qpos[:7]
    data.ctrl[7] = 255.
    mj.mj_forward(model, data)


def validate_action(raw):
    # 混合列表转为数组后，布尔值可能已被转换成整数。
    if isinstance(raw, (list, tuple)) and any(
            isinstance(v, (bool, np.bool_)) for v in raw):
        raise ValueError('动作不能含布尔值')
    message = '动作必须是四维有限数值向量'
    try:
        a = np.asarray(raw)
        if a.shape != (4,) or a.dtype.kind not in 'iuf':
            raise ValueError(message)
        a = a.astype(float, copy=True)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(message) from exc
    if not np.isfinite(a).all():
        raise ValueError(message)
    # 按向量范数限幅，保留运动方向。
    length = math.hypot(*a[:3])
    if length > .01:
        a[:3] *= .01 / length
    a[3] = np.clip(a[3], 0., 1.)
    return a


def solve_ik(model, ik, site, position):
    # 以前一路点作初值，阻尼最小二乘同时约束位置和手腕朝向。
    jac = np.empty((6, model.nv))
    limits = model.jnt_range[:7]
    q = ik.qpos[:7]
    quat = np.empty(4)
    error = np.empty(6)
    for _ in range(80):
        mj.mj_fwdPosition(model, ik)
        error[:3] = position - ik.site_xpos[site]
        rot = _DOWN @ ik.site_xmat[site].reshape(3, 3).T
        mj.mju_mat2Quat(quat, rot.ravel())
        mj.mju_quat2Vel(error[3:], quat, 1.)
        if np.linalg.norm(error[:3]) < 0.00015 and np.linalg.norm(error[3:]) < 0.001:
            return q.copy()
        mj.mj_jacSite(model, ik, jac[:3], jac[3:], site)
        j = jac[:, :7]
        dq = j.T @ np.linalg.solve(j @ j.T + 0.0001 * np.eye(6), error)
        q[:] = np.clip(q + dq / max(1., abs(dq).max() / 0.12),
                       limits[:, 0] + 0.002, limits[:, 1] - 0.002)
    return None
