"""作品集录制使用的斜视全景和腕部视图。"""

import mujoco as mj


def portfolio_camera():
    """返回与原录制脚本一致的斜视相机。"""
    view = mj.MjvCamera()
    mj.mjv_defaultCamera(view)
    view.lookat[:] = (.46, 0, .20)
    view.azimuth, view.elevation, view.distance = 150, -28, 1.15
    return view


class PortfolioViews:
    """首次采集时创建独立渲染器，输出同一仿真状态的两幅 RGB 图像。"""

    def __init__(self, model):
        self._model = model
        self._overview = portfolio_camera()
        self._renderer = None

    def _render(self, data, camera):
        if self._renderer is None:
            self._renderer = mj.Renderer(self._model, height=480, width=640)
        self._renderer.update_scene(data, camera=camera)
        # 立即复制，避免切换机位或后续采集覆盖已返回的图像。
        return self._renderer.render().copy()

    def capture(self, data):
        return {'overview': self._render(data, self._overview),
                'wrist': self._render(data, 'wrist')}

    def orbit(self, data, azimuth, elevation, distance):
        # 仅共享渲染器，保留作品集相机的注视点，不修改原机位。
        camera = portfolio_camera()
        camera.azimuth = azimuth % 360
        camera.elevation = elevation
        camera.distance = distance
        return self._render(data, camera)

    def close(self):
        if self._renderer is not None:
            self._renderer.close()
            self._renderer = None
