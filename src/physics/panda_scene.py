"""在内存中扩展上游 Panda 模型，构建桌面抓放场景。"""

from pathlib import Path
import xml.etree.ElementTree as ET

import mujoco as mj


_PANDA_XML = Path(__file__).resolve().parents[2] / 'assets/panda/panda.xml'


def build_model() -> mj.MjModel:
    """编译场景；调用方可用 home 关键帧初始化仿真数据。"""
    root = ET.parse(_PANDA_XML).getroot()
    compiler = root.find('compiler')
    compiler.set('meshdir', str((_PANDA_XML.parent / compiler.attrib['meshdir']).resolve()))
    world = root.find('worldbody')
    # 桌面补光：从侧上方照亮指尖和盒壁，避免与手臂的阴影重叠。
    ET.SubElement(world, 'light', pos='0.85 -0.35 1.4', dir='-0.3 0.25 -1',
                  diffuse='0.65 0.65 0.65', specular='0.1 0.1 0.1', castshadow='false')

    # 只补偿机械臂、手掌和手指的重力，方块仍受正常重力作用。
    for body in world.find(".//body[@name='link1']").iter('body'):
        body.set('gravcomp', '1')
    hand = world.find(".//body[@name='hand']")
    # 相机仅定义视点，不增加质量或碰撞体；腕部视线朝向指尖。
    ET.SubElement(world, 'camera', name='overhead', pos='0.56 0 0.48', fovy='60')
    ET.SubElement(hand, 'camera', name='wrist', pos='0.055 0 0.015',
                  xyaxes='1 0 0.55 0 -1 0', fovy='80')
    ET.SubElement(hand, 'site', name='tcp', pos='0 0 0.1034', size='0.003',
                  rgba='0 0.8 0.3 0.8')
    # 保留上游夹爪传动和碰撞结构，增强指垫的滑动与扭转摩擦。
    for geom in hand.iter('geom'):
        if geom.get('class', '').startswith('fingertip_pad_collision_'):
            geom.attrib.update(condim='4', friction='2 0.008 0.0001')
    root.find('option').attrib.update(cone='elliptic', impratio='10')

    ET.SubElement(world, 'geom', name='table', type='box', pos='0.35 0 -0.025',
                  size='0.55 0.45 0.025', rgba='0.65 0.61 0.54 1')
    # 四面墙厚 1 厘米，内半宽 6.5 厘米；直接以桌面为盒底。
    box = ET.SubElement(world, 'body', name='red_box', pos='0.58 -0.13 0')
    for side, pos, size in (
        ('west', '-0.07 0 0.0225', '0.005 0.075 0.0225'),
        ('east', '0.07 0 0.0225', '0.005 0.075 0.0225'),
        ('south', '0 -0.07 0.0225', '0.065 0.005 0.0225'),
        ('north', '0 0.07 0.0225', '0.065 0.005 0.0225'),
    ):
        ET.SubElement(box, 'geom', name=f'wall_{side}', type='box', pos=pos,
                      size=size, rgba='0.75 0.23 0.17 1')
    # 用站点标记蓝色区域，不增加碰撞几何体。
    ET.SubElement(world, 'site', name='blue_target', type='box',
                  pos='0.58 0.13 0.0001', size='0.065 0.065 0.0001',
                  rgba='0.1 0.4 1 0.45')

    home = root.find("keyframe/key[@name='home']")
    qpos = home.attrib['qpos'].split()
    ctrl = home.attrib['ctrl'].split()
    qpos[6] = ctrl[6] = '0.785398163'
    for name, pos, color in (
        ('red', '0.44 -0.13 0.021', '0.9 0.06 0.04 1'),
        ('blue', '0.44 0.13 0.021', '0.04 0.18 0.9 1'),
    ):
        block = ET.SubElement(world, 'body', name=name, pos=pos)
        ET.SubElement(block, 'freejoint', name=f'{name}_free')
        ET.SubElement(block, 'geom', name=name, type='box', size='0.02 0.02 0.02',
                      mass='0.064', friction='1 0.005 0.0001', rgba=color)
        # 按自由关节的声明顺序追加位置和单位四元数。
        qpos.extend(pos.split() + ['1', '0', '0', '0'])
    home.set('qpos', ' '.join(qpos))
    home.set('ctrl', ' '.join(ctrl))
    return mj.MjModel.from_xml_string(ET.tostring(root, encoding='unicode'))
