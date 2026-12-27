import {PerspectiveCamera, MathUtils} from 'three';
import {OrbitControls} from 'three/addons/controls/OrbitControls.js';
import {createElement,RotateCcw} from 'lucide';

export function setup(canvas,button,notify){
  // 浏览器只计算球面坐标，实际图像由 MuJoCo 渲染。
  const camera=new PerspectiveCamera(45,4/3,.01,10);
  camera.position.set(0,0,1.15);
  const controls=new OrbitControls(camera,canvas);
  controls.enablePan=false; controls.rotateSpeed=.6;
  controls.minDistance=.3; controls.maxDistance=3;
  controls.minPolarAngle=MathUtils.degToRad(1);
  controls.maxPolarAngle=MathUtils.degToRad(179);
  controls.setPolarAngle?.(MathUtils.degToRad(62));
  camera.position.setFromSphericalCoords(1.15,MathUtils.degToRad(62),0);
  controls.update(); controls.saveState();
  const icon=createElement(RotateCcw);icon.setAttribute('width','17');icon.setAttribute('height','17');
  button.replaceChildren(icon);button.hidden=false;
  canvas.classList.add('orbit');canvas.title='拖动旋转，滚轮或双指缩放，双击复位';
  button.onclick=canvas.ondblclick=()=>controls.reset();
  function send(){
    const azimuth=(150+MathUtils.radToDeg(controls.getAzimuthalAngle())+360)%360;
    const elevation=MathUtils.radToDeg(controls.getPolarAngle())-90;
    notify(new URLSearchParams({azimuth:azimuth.toFixed(4),elevation:elevation.toFixed(4),distance:controls.getDistance().toFixed(5)}).toString());
  }
  controls.addEventListener('change',send);send();
}
