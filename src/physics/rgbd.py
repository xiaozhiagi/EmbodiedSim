"""MuJoCo 双相机采集。"""

import mujoco as mj


class RGBD:
    def __init__(self, model, width=320, height=240):
        self.renderer = mj.Renderer(model, height=height, width=width)

    def capture(self, data, name):
        """同一场景分别渲染 RGB 和沿光轴的米制深度。"""
        self.renderer.update_scene(data, camera=name)
        rgb = self.renderer.render()
        self.renderer.enable_depth_rendering()
        try:
            depth = self.renderer.render()
        finally:
            self.renderer.disable_depth_rendering()
        return rgb, depth

    def close(self):
        self.renderer.close()


def aim_camera(camera):
    # 从桌面斜上方观察，兼顾原点处的底座和两侧色块。
    camera.lookat[:] = (0.35, 0.0, 0.23)
    camera.distance = 1.55
    camera.azimuth = 135
    camera.elevation = -32
