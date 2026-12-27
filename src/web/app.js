'use strict';
const $ = id => document.getElementById(id);
let session = '', frame, imageKey = '', busy = false, stopped = false;
const delay = ms => new Promise(resolve => setTimeout(resolve, ms));
function note(text) {
  $('message').textContent = text;
  const row = document.createElement('li');
  row.textContent = new Date().toLocaleTimeString(isZh ? 'zh-CN' : 'en-US') + '  ' + text;
  $('events').prepend(row);
  while ($('events').children.length > 8) $('events').lastChild.remove();
}
const taskId = location.pathname.match(/^\/sim\/([a-f0-9]{32})\/$/)?.[1];
const base = taskId ? '/sim/'+taskId : '';
let taskStatus='', listing=false;
const consoleTask=$('consoleTask');
consoleTask.setAttribute('aria-label',tr('Simulation','仿真任务'));
let consoleLoading=false, consoleRequest=0;
const consolePath=id=>'/sim/'+id+'/#console';
consoleTask.onchange=()=>{
  if(consoleTask.value && consoleTask.value!==taskId)location.assign(consolePath(consoleTask.value));
};
async function loadConsoleTasks(){
  const version=++consoleRequest;
  consoleLoading=true;
  consoleTask.disabled=true;
  try {
    const {simulations}=await request('/simulations');
    if(version!==consoleRequest || consoleTask.hidden)return;
    // The service returns newest first. Never redirect an explicit task link.
    if(!taskId && simulations.length){
      location.replace(consolePath(simulations[0].simulation_id));
      return;
    }
    const options=simulations.map(t=>new Option(`${t.name} · ${t.simulation_id.slice(0,8)} · ${labels[t.status]}`,t.simulation_id));
    if(!taskId)options.push(new Option(tr('Default world','默认世界'),''));
    else if(!simulations.some(t=>t.simulation_id===taskId))options.unshift(new Option(tr('Task unavailable','任务不可用'),taskId));
    consoleTask.replaceChildren(...options);
    consoleTask.value=taskId||'';
    consoleTask.title=consoleTask.selectedOptions[0]?.textContent||'';
  } catch(e){
    if(version!==consoleRequest)return;
    consoleTask.replaceChildren(new Option(tr('Retry loading tasks','重新加载任务'),''));
    $('status').textContent=appErrorText(e);
    setTimeout(()=>{if(version===consoleRequest&&!consoleTask.hidden)loadConsoleTasks();},3000);
    if(!taskId)return;
  }
  if(version===consoleRequest){
    consoleLoading=false;
    consoleTask.disabled=busy||!taskId;
  }
}
function appErrorText(e) {
  if (e.name==='TimeoutError') return tr('Request timed out', '请求超时');
  if (e.name==='AbortError') return tr('Request canceled', '请求已取消');
  if (e.name==='SyntaxError') return tr('Check the JSON syntax', '请检查 JSON 语法');
  if (/Failed to fetch|NetworkError|Load failed/i.test(e.message)) return tr('Network error. Check the connection.', '网络错误，请检查连接');
  return e.message || tr('Unexpected error', '发生未知错误');
}
function appServerError(message,status) {
  const errors = [
    ['unknown simulation','仿真任务不存在'], ['unknown session','会话不存在'],
    ['unknown route','接口不存在'], ['unknown tool','工具不存在'],
    ['simulation paused','仿真已暂停'], ['simulation finished','仿真已完成'],
    ['invalid simulation name or source','仿真名称或来源无效'],
    ['Simulation limit reached. Finish or delete a simulation first.','仿真数量已达上限，请先完成或删除任务'],
    ['controller lease occupied','控制权已被占用'], ['controller lease required','需要先取得控制权'],
    ['request_id payload conflict','相同的 request_id 对应不同的请求内容'],
    ['stale episode_id','回合已更新，请刷新后重试'], ['expected_step mismatch','步数已更新，请刷新后重试'],
    ['invalid world_id','世界 ID 无效'], ['invalid role','会话角色无效'],
    ['invalid camera or mode','相机或模式无效'], ['expected JSON object','需要 JSON 对象'],
    ['No valid depth','没有有效深度'], ['Displacement exceeds 10 mm','位移向量超过 10 mm'],
    ['Waypoint outside the workspace','指令路点超出工作空间'], ['IK solver failed','IK 求解失败'],
    ['Archives only contain RGB images from two cameras','存档仅含双视角 RGB 图像'],
    ['Free camera is unavailable in archives','存档不支持自由相机'],
    ['Unregistered write operation','未注册的写操作'], ['Seed must be a non-negative integer','seed 必须是非负整数']
  ];
  const pair=errors.find(([en,zh])=>message===en || message===zh);
  if (pair) return tr(...pair);
  if (status===409) return tr('Control is taken or the frame has changed. Refresh and try again.', '控制权已占用或帧已更新，请刷新后重试');
  if (status===400 && isZh && message && !/[一-龥]/.test(message)) return tr(message, '请求参数无效，请检查输入格式和取值范围：'+message);
  return tr('Request failed', '请求失败')+' (HTTP '+status+')'+(message ? tr(': ', '：')+message : '');
}
async function request(path, method='GET', data) {
  if (path === '/tools' || path === '/sessions') path = base + path;
  const resp = await fetch(path, {method, signal: AbortSignal.timeout(8000),
    headers: data ? {'Content-Type':'application/json'} : {}, body: JSON.stringify(data)});
  const result = await resp.json();
  if (!resp.ok) {
    // 工具目录或工具不存在时，不应丢弃当前会话。
    if (resp.status === 404 && session && path.startsWith(session+'/')) session = '';
    throw Error(appServerError(result.error, resp.status));
  }
  return result;
}
function controls() {
  const owner = !!session && frame?.controller;
  consoleTask.disabled=busy||consoleLoading||!taskId;
  $('role').textContent = owner ? tr('In control', '控制中') : tr('Read-only', '只读');
  document.querySelectorAll('[data-control]').forEach(b => b.disabled = busy || !owner);
  $('acquire').disabled = busy || !session || owner || ['finished','paused','error'].includes(taskStatus);
  $('release').disabled = busy || !owner;
  for (const id of ['replay','export']) $(id).disabled = busy || !owner || !frame.step;
  $('stop').disabled = !busy || !owner;
  toolControls();
}
function draw(id, encoded) {
  const bytes = atob(encoded), ctx = $(id).getContext('2d');
  const width = bytes.length === 640*480*3 ? 640 : 320;
  const height = width*3/4;
  if(bytes.length !== width*height*3) throw Error(tr('Invalid camera data length', '相机数据长度错误'));
  if(ctx.canvas.width !== width){ctx.canvas.width=width;ctx.canvas.height=height;}
  // 每个画布保留对应机位的原始分辨率。
  const img = ctx.createImageData(width,height);
  for (let i=0,j=0;i<bytes.length;i+=3,j+=4) {
    img.data[j]=bytes.charCodeAt(i); img.data[j+1]=bytes.charCodeAt(i+1);
    img.data[j+2]=bytes.charCodeAt(i+2); img.data[j+3]=255;
  }
  ctx.putImageData(img,0,0);
}
// 相机参数仅存在当前页面。最多保留一个在途渲染和一次最新请求。
let orbitQuery='', orbitBusy=false, orbitPending=false, orbitModule;
async function cameraChanged(query=orbitQuery) {
  orbitQuery=query; orbitPending=true;
  if(orbitBusy) return;
  orbitBusy=true;
  try {
    while(orbitPending && session && orbitQuery) {
      orbitPending=false;
      const path=session;
      const res=await fetch(path+'/orbit?'+orbitQuery,{signal:AbortSignal.timeout(8000)});
      if(!res.ok) throw Error(tr('Camera temporarily unavailable', '相机暂不可用'));
      const shot=await res.json();
      const bytes=Uint8Array.from(atob(shot.jpeg),ch=>ch.charCodeAt(0));
      const bitmap=await createImageBitmap(new Blob([bytes],{type:'image/jpeg'}));
      if(path===session && shot.episode_id===frame?.episode_id && shot.step>=frame.step) {
        $('overview').getContext('2d').drawImage(bitmap,0,0);
      }
      bitmap.close();
    }
  } catch(e) { imageKey=''; note(appErrorText(e)); }
  finally {orbitBusy=false;}
}
async function refresh() {
  if (taskId) {
    const task = await request('/simulations/'+taskId);
    taskStatus = task.status;
    $('currentTaskName').textContent = task.name;
    $('currentTaskName').hidden = $('toolsView').hidden;
    document.title = task.name + ' · EmbodiedSim';
  }
  const archived = taskStatus === 'finished';
  document.querySelector('.cameras').classList.toggle('archived', archived);
  const f = await request(session + '/dashboard?view='+(archived?'dual':'triple')+'&since=' + encodeURIComponent(imageKey));
  if (['paused','finished','error'].includes(taskStatus)) f.controller=false;
  if (f.images) {
    // 兼容已经运行的双画面服务。只合并同一回合、同一步的画面。
    if (f.image_key?.startsWith('triple:')) {
      frame=f;
      if (!orbitModule) {
        orbitModule=await import('/orbit.js');
        orbitModule.setup($('overview'), $('orbitReset'), cameraChanged);
        $('overview').title=tr('Drag to orbit, scroll or pinch to zoom, double-click to reset','拖动旋转，滚轮或双指缩放，双击复位');
      } else cameraChanged();
    } else if (!archived && !f.images.overview) {
      const hd = await request(session + '/dashboard?view=portfolio');
      if (hd.episode_id !== f.episode_id || hd.step !== f.step) return;
      f.images.overview = hd.images.overview;
    }
    for (const id of ['overview','overhead','wrist']) {
      if (f.images[id]) draw(id,f.images[id]);
    }
    imageKey = f.image_key || f.episode_id + ':' + f.step;
  }
  frame=f;
  $('episode').textContent=f.episode_id.slice(0,8);
  $('step').textContent=$('traceCount').textContent=f.step;
  $('simTime').textContent=f.sim_time.toFixed(2)+' s';
  ['tcpX','tcpY','tcpZ'].forEach((id,i)=>$(id).textContent=(f.state[i]*1000).toFixed(1)+' mm');
  $('grip').textContent=(100*f.state[3]).toFixed(1)+' %';
  $('joints').replaceChildren(...f.joints.map((q,i)=>{
    const cell=document.createElement('span');
    cell.textContent=`J${i+1}  ${(q*180/Math.PI).toFixed(1)}°`; return cell;
  }));
  $('status').textContent=labels[taskStatus] || tr('Connected', '已连接');
}
async function connect(role) {
  const previous=session;
  const s=await request('/sessions','POST',{world_id:'panda-tabletop',role});
  session=base+'/sessions/'+s.session_id;
  if (previous) await fetch(previous,{method:'DELETE'});
  imageKey=''; frame=null;
}
// 所有写操作串行执行。只在上次请求完成后使用服务器返回的游标。
async function write(op, fields) {
  const next=await request(session+'/'+op,'POST',{...fields,episode_id:frame.episode_id,
    expected_step:frame.step,request_id:crypto.randomUUID()});
  frame={...frame,...next};
}
let polling=null;
async function run(fn) {
  if (busy) return;
  busy=true; stopped=false; controls();
  try {
    await polling; await fn();
  } catch(e) {note(appErrorText(e));}
  finally {
    try {if(session) await refresh();} catch(e) {note(appErrorText(e));}
    busy=false; controls();
  }
}
async function poll() {
  if (!consoleLoading && !listing && $('tutorialView').hidden && ($('toolsView').hidden || taskId) && !busy && !document.hidden) {
    polling=(async()=>{
      try { if(!session) await connect('observer'); await refresh(); }
      catch(e) { $('status').textContent=tr('Connection error', '连接异常'); frame=null; }
      controls();
    })();
    await polling;
  }
  setTimeout(poll,350);
}
$('acquire').onclick=()=>run(async()=>{await connect('controller');note(tr('Control acquired', '已取得控制权'));});
$('release').onclick=()=>run(async()=>{await connect('observer');note(tr('Control released', '已释放控制权'));});
$('stop').onclick=()=>{stopped=true;note(tr('Remaining actions stopped', '已停止后续动作'));};
$('reset').onclick=()=>run(async()=>{
  const seed=$('seed').valueAsNumber;
  if(!Number.isSafeInteger(seed)||seed<0) throw Error(tr('Seed must be a non-negative integer', '种子须为非负整数'));
  if(frame.step && !confirm(tr('Resetting will clear the current trajectory. Continue?', '重置将清空当前轨迹，继续吗？'))) return;
  await write('reset',{seed,jitter:.005}); note(tr('Reset with seed ', '已重置，种子 ')+seed);
});
async function move(action,n,label) {
  for(let i=0;i<n && !stopped;i++){
    await write('step',{action});
    if(i%5===4) await refresh();
    await delay(20);
  }
  if(!stopped) note(label);
}
for(const button of document.querySelectorAll('[data-axis]')) button.onclick=()=>run(async()=>{
  const mm=$('distance').valueAsNumber;
  if(!(mm>0 && mm<=10)) throw Error(tr('Step size must be greater than 0 and at most 10 mm', '步长须大于 0 且不超过 10 mm'));
  const action=[0,0,0,frame.opening_target];
  action[+button.dataset.axis]=mm*button.dataset.sign/1000;
  await move(action,1,tr(`Submitted a ${mm} mm waypoint offset`, `已提交 ${mm} mm 路点增量`));
});
$('openGrip').onclick=()=>run(()=>move([0,0,0,1],25,tr('Sent command to open the gripper', '已发送开爪指令')));
$('closeGrip').onclick=()=>run(()=>move([0,0,0,0],25,tr('Sent command to close the gripper', '已发送闭爪指令')));
$('export').onclick=()=>run(async()=>{
  const trace=await request(session+'/trace');
  const a=document.createElement('a');
  a.href=URL.createObjectURL(new Blob([JSON.stringify(trace)],{type:'application/json'}));
  a.download='panda-'+trace.episode_id.slice(0,8)+'.json';a.click();
  setTimeout(()=>URL.revokeObjectURL(a.href),10000); note(tr('Steps exported: '+trace.actions.length, '已导出 '+trace.actions.length+' 步'));
});
$('replay').onclick=()=>run(async()=>{
  if(!confirm(tr('Replay resets the world. Stopping early keeps only the steps already replayed. Export the original trajectory first. Continue?', '回放会重置世界，提前停止只保留已执行部分。建议先导出原轨迹。继续吗？'))) return;
  const t=await request(session+'/trace');
  if(stopped) return;
  await write('reset',{seed:t.seed,jitter:t.jitter});
  let error=0;
  for(const [i,action] of t.actions.entries()){
    if(stopped) return;
    await write('step',{action});
    error=Math.max(error,...frame.state.map((x,k)=>Math.abs(x-t.states[i+1][k])));
    if(error>1e-6) throw Error(tr(`Replay exceeded tolerance at step ${i+1}`, `回放偏差超限，停止于第 ${i+1} 步`));
    if(i%5===0) await refresh();
    await delay(20);
  }
  note(tr('Replay complete. Maximum state difference: ', '回放完成，最大状态差 ')+error.toExponential(2));
});
window.addEventListener('pagehide',()=>{stopped=true;if(session) fetch(session,{method:'DELETE',keepalive:true});});
// 切换视图只加载工具目录，不创建会话，也不执行工具。
let catalog = [], selectedTool, loadingTools = false;
const pretty = value => JSON.stringify(value, null, 2);
function showView() {
  const tools = location.hash === '#tools';
  if (location.hash === '#tutorial') history.replaceState(history.state, '', '#mcp');
  const tutorial = location.hash === '#mcp';
  listing = !taskId && !tools && !tutorial && location.hash !== '#console';
  $('tutorialView').hidden = !tutorial;
  $('simList').hidden = !listing;
  document.querySelector('.session').hidden = listing || tutorial || (tools && !taskId);
  $('status').hidden = listing || tutorial || (tools && !taskId);
  if (listing) refreshList();
  $('consoleView').hidden = tools || listing || tutorial;
  consoleTask.hidden=$('consoleView').hidden;
  $('currentTaskName').hidden=!tools||!taskId;
  if(!consoleTask.hidden)loadConsoleTasks();
  else {consoleRequest++;consoleLoading=false;}
  $('toolsView').hidden = !tools;
  for (const link of document.querySelectorAll('nav a')) {
    if (link.hash === (tutorial ? '#mcp' : listing ? '#simulations' : tools ? '#tools' : '#console')) link.setAttribute('aria-current','page');
    else link.removeAttribute('aria-current');
  }
  if (tools && !selectedTool && !loadingTools) loadTools();
}
const reference = JSON.parse($('mcpReference').textContent);
const operations = {list:'仿真列表',get:'仿真详情',create:'创建仿真',acquire_control:'取得控制权',pause:'暂停仿真',resume:'恢复仿真',finish:'完成仿真',delete:'删除仿真'};
const toolSessions = new Map();
const createdHere = new Set();
let availableTools = new Map();
const target = $('toolTarget');
function unsupportedTool(t){
  return !t.op && !availableTools.has(t.name);
}
const conditions={
  execute_action_chunk: tr('Use either actions or segments. The execution horizon must not exceed the expanded sequence.', 'actions 和 segments 二选一；执行窗口不能超过展开后的动作数。'),
  pixel_to_world: tr('Use u and v together, or pixels for batch results (points). Supply episode_id and expected_step together.', '传入 u 和 v，或用 pixels 批量查询并返回 points。episode_id 和 expected_step 需同时填写。'),
  set_gripper: tr('Example: one step. until_stable and until_contact also report motion and contact feedback.', '示例为单步。until_stable 和 until_contact 还会返回动作与接触反馈。')
};
$('toolSearch').placeholder = tr('Search tools','搜索工具');
$('taskLabel').textContent=tr('Target simulation','目标仿真');
$('inputsTitle').textContent=tr('Input fields','输入参数');
$('outputsTitle').textContent=tr('Output fields','输出参数');
$('outputLabel').textContent=tr('Example · structuredContent','返回示例 · structuredContent');
$('exampleNote').textContent=tr('From an isolated MCP run. Fields vary by mode.','来自独立 MCP 演示调用，字段会随模式而变化。');
$('copyCall').textContent=tr('Copy call','复制调用');
$('copyCall').onclick=async()=>{
  try {await navigator.clipboard.writeText($('toolExample').textContent);$('copyCall').textContent=tr('Copied','已复制');}
  catch { $('copyCall').textContent=tr('Copy manually','请手动复制'); }
};
$('toolSearch').oninput=()=>{
  const q=$('toolSearch').value.toLowerCase().trim();
  for(const b of $('toolList').querySelectorAll('button'))b.hidden=!b.textContent.toLowerCase().includes(q);
};
function fieldRows(id,entries) {
  $(id).replaceChildren(...entries.map(([key,info])=>{
    const row=document.createElement('div'),code=document.createElement('code'),note=document.createElement('small');
    code.textContent=key;note.textContent=info;row.append(code,note);return row;
  }));
  if(!entries.length)$(id).textContent=tr('No arguments','无需参数');
}
function describeInput(t){
  const schema=t.inputSchema;
  fieldRows('inputFields',Object.entries(schema.properties).map(([key,prop])=>{
    const constraints=[prop.type,prop.enum?.join(' | '),prop.const!==undefined?'= '+prop.const:null,
      prop.minimum!=null?`${prop.minimum} … ${prop.maximum}`:null,prop.maxItems?`≤ ${prop.maxItems}`:null,
      schema.required?.includes(key)?tr('required','必填'):tr('optional / conditional','可选或条件必填')];
    return [key,constraints.filter(Boolean).join(' · ')];
  }));
}
function describeOutput(data){
  fieldRows('outputFields',Object.entries(data).map(([key,v])=>[key,Array.isArray(v)?'array':typeof v]));
  $('outputSample').textContent=pretty(data);
}
function fillCall(){
  const args={...selectedTool.example};
  if('simulation_id' in args && target.value)args.simulation_id=target.value;
  $('toolArgs').value=pretty(args);
  previewCall();
}
function previewCall(){
  $('copyCall').textContent=tr('Copy call','复制调用');
  try {
    const args=JSON.parse($('toolArgs').value);
    $('toolExample').textContent=pretty({tool:'mcp__embodied-sim__'+selectedTool.name,arguments:args});
    $('copyCall').disabled=false;
  } catch { $('toolExample').textContent=tr('Invalid JSON','JSON 格式错误'); $('copyCall').disabled=true; }
}
$('toolArgs').oninput=previewCall;
target.onchange=()=>{
  try {const args=JSON.parse($('toolArgs').value);args.simulation_id=target.value||'<simulation_id>';$('toolArgs').value=pretty(args);previewCall();}
  catch {fillCall();}
  toolStatus(tr('Not called yet','尚未调用'));toolControls();
};
async function refreshTargets(preferred=target.value||taskId){
  const {simulations}=await request('/simulations');
  target.replaceChildren(new Option(tr('Choose a task or enter an ID','选择任务或手动填写 ID'),''),...simulations.map(t=>new Option(`${t.name} · ${t.simulation_id.slice(0,8)} · ${labels[t.status]}`,t.simulation_id)));
  target.value=preferred||'';
}
function localizeTool(tool) {
  const copy = {
    observe: ['Synchronized observation','同步观察',
      'Return RGB images in the requested camera order, measured TCP position and gripper opening.','按 cameras 顺序返回 RGB 图像及实测 TCP 和夹爪开度。'],
    robot_state: ['Robot state','机器人状态',
      'Compare measured TCP position and gripper opening with their targets without advancing time.','对比 TCP 位置和夹爪开度的实测值与目标值，不推进时间。'],
    get_robot_spec: ['Robot specifications','机器人规格',
      'Check the robot workspace, control limits and units before planning motion.','规划动作前查看机器人的工作空间、控制限制和单位。'],
    camera_orbit: ['Third-person view','第三人称观察',
      'Render using azimuth and elevation in degrees and distance in meters without changing the world.','按方位角、俯仰角（度）和距离（米）渲染，不改变世界。'],
    pixel_to_world: ['Pixel to world','像素反投影',
      'Project camera pixels (origin at top left) using current depth. World coordinates describe the visible surface, not the object center.','根据当前深度反投影相机像素（原点在左上角）。返回的是可见表面的世界坐标，而非物体中心。'],
    move_to: ['Move to position','末端绝对移动',
      'Move the TCP toward an absolute position in world coordinates (meters).','将 TCP 移向世界坐标系中的绝对目标位置（米）。'],
    execute_action_chunk: ['Run action sequence','执行动作序列',
      'Execute a batch of robot actions in order.','按顺序执行一批机器人动作。'],
    simulation_step: ['Step simulation','推进仿真',
      'Advance the simulation by the requested number of control cycles.','按指定的控制周期数推进仿真。'],
    wait_until_stable: ['Wait for stability','等待稳定',
      'Advance the simulation until it settles or reaches the step limit.','推进仿真，直到状态稳定或达到步数上限。'],
    execute_trajectory: ['Follow trajectory','执行轨迹',
      'Move the TCP through a sequence of waypoints.','让 TCP 依次经过指定的轨迹路点。'],
    move_relative: ['Relative TCP motion','末端相对移动',
      'Move one step from the last commanded waypoint in world coordinates (meters). Maximum displacement: 0.01 m. Keep the gripper target unchanged.','相对上一指令路点移动一步，世界系米制，向量长度至多 0.01 m，保持夹爪目标。'],
    set_gripper: ['Set gripper opening','设置夹爪开度',
      'Set the target opening (0 closed, 1 open). Allow more control cycles if the measured opening still differs.','设置目标开度（0 全闭，1 全开）。若实测开度仍未到位，可继续推进控制周期。'],
    cancel_motion: ['Cancel current batch','取消当前批次',
      'Cancel the current batch and keep control. Completed actions are not undone.','取消当前批次并保留控制权。已执行的动作不会回滚。'],
    simulation_release_control: ['Release control','释放控制权',
      'Give up control of this simulation. Acquire control again before writing.','释放当前仿真的控制权。再次写入前需重新获取控制权。'],
  }[tool.name];
  if (!Array.isArray(copy)) return tool;
  return {...tool,title:tr(copy[0],copy[1]),description:tr(copy[2],copy[3])};
}
function renderCatalog() {
  $('toolCount').textContent=catalog.length+tr(' tools', ' 个');
  const list=$('toolList');
  list.replaceChildren();
  for (const [title,items] of [
    [tr('Simulation management', '仿真管理'),catalog.filter(t=>t.op)],
    [tr('Perception', '感知观察'),catalog.filter(t=>!t.op && t.access==='read')],
    [tr('Robot control', '机械臂控制'),catalog.filter(t=>!t.op && t.access==='write')]
  ]) {
    const heading=document.createElement('h3');
    heading.textContent=title+' · '+items.length;
    list.append(heading);
    for (const t of items) {
      const button=document.createElement('button');
      button.dataset.tool=t.name;
      button.title=t.description;
      if(unsupportedTool(t))button.dataset.preview='true';
      const code=document.createElement('code'), tag=document.createElement('small');
      code.textContent=t.name;
      tag.className=t.access;
      tag.textContent=t.access==='read'?tr('Read-only', '只读'):tr('Write', '写入');
      button.append(code,tag);
      if(isZh)button.append(document.createTextNode(t.title));
      button.onclick=()=>selectTool(t);
      list.append(button);
    }
  }
  selectTool(catalog[0]);
}
async function loadTools() {
  loadingTools = true;
  $('retryTools').hidden = true;
  $('toolDescription').textContent = tr('Loading tools…', '正在加载工具…');
  try {
    const {tools}=await request('/tools');
    availableTools=new Map(tools.map(t=>[t.name,t]));
    catalog=reference.map(t=>{
      const op=t.name.replace(/^simulation_/,'');
      if(t.name.startsWith('simulation_') && Object.hasOwn(operations,op))return {...t,op,title:tr(t.title,operations[op])};
      return isZh?localizeTool(t):t;
    });
    await refreshTargets();
    renderCatalog();
  } catch (e) {
    $('toolDescription').textContent = tr('Could not load the tool catalog: ', '工具目录加载失败：') + appErrorText(e);
    $('retryTools').hidden = false;
  } finally { loadingTools = false; }
}
function selectTool(t) {
  selectedTool=t;
  $('toolTitle').textContent=t.title || t.name;
  for(const button of $('toolList').querySelectorAll('button')) {
    button.setAttribute('aria-pressed',String(button.dataset.tool===t.name));
  }
  $('toolAccess').className = t.access;
  $('toolAccess').textContent = t.access === 'write' ? tr('Write', '写入') : tr('Read-only', '只读');
  $('toolDescription').textContent = [t.description, conditions[t.name]].filter(Boolean).join(' ');
  $('toolAvailability').textContent=unsupportedTool(t)?tr('Example only · not on the running server','仅示例 · 当前服务尚未加载此工具'):'';
  $('toolSchema').textContent = pretty(t.inputSchema || {});
  $('toolName').textContent='mcp__embodied-sim__'+t.name;
  target.hidden=$('taskLabel').hidden=!t.inputSchema.properties.simulation_id;
  describeInput(t);describeOutput(t.sample);fillCall();
  toolStatus(tr('Not called yet', '尚未调用'));
  toolControls();
}
function toolControls() {
  const disabled = busy || !selectedTool;
  for (const id of ['fillExample','toolArgs']) $(id).disabled = disabled;
  for (const button of $('toolList').querySelectorAll('button')) button.disabled=busy;
  target.disabled=disabled;
  const unsupported=selectedTool && unsupportedTool(selectedTool);
  $('callTool').disabled=disabled || unsupported;
  $('toolHint').textContent=unsupported?tr('Reference only. Restart the service from the latest source to run this tool.','仅供查阅，需用最新源码重启服务才能执行该工具。'):'';
}
function toolStatus(message, error = false) {
  $('toolStatus').textContent = message;
  $('toolStatus').classList.toggle('error', error);
  $('toolResult').replaceChildren();
}
function renderToolResult(data){
  const pre=document.createElement('pre');pre.textContent=pretty(data);$('toolResult').append(pre);
  for(const img of data.images||[]){
    const link=document.createElement('a');link.textContent=img.camera+' ↗';link.href=img.url;link.target='_blank';link.rel='noreferrer';$('toolResult').append(link);
  }
}
$('retryTools').onclick=loadTools;
$('fillExample').onclick=()=>{fillCall();$('toolArgs').focus();};
function releaseToolSession(id){
  const active=toolSessions.get(id);
  if(active)fetch(active.path,{method:'DELETE',keepalive:true}).catch(()=>{});
  toolSessions.delete(id);
}
window.addEventListener('pagehide',()=>{for(const id of toolSessions.keys())releaseToolSession(id);});
async function getToolSession(id,write,claim=false){
  if(id===taskId && session && frame?.controller)return {path:session,controller:true};
  const existing=toolSessions.get(id);
  if(existing && !claim && (!write||existing.controller))return existing;
  if(write&&!claim&&!createdHere.has(id))throw Error(tr('Call simulation_acquire_control first.','请先调用 simulation_acquire_control。'));
  if(existing){toolSessions.delete(id);await fetch(existing.path,{method:'DELETE'});}
  const prefix='/sim/'+id+'/sessions';
  const info=await request(prefix,'POST',{world_id:'panda-tabletop',role:write?'controller':'observer'});
  const active={path:prefix+'/'+info.session_id,controller:write};toolSessions.set(id,active);return active;
}
function agentSummary(row, compact=false){
  const keys=['simulation_id','name','status','step'];
  if(!compact) keys.push('episode_id','sim_time','motion_active');
  return Object.fromEntries(keys.filter(k=>Object.hasOwn(row,k)).map(k=>[k,row[k]]));
}
async function tryTool(t,args){
  const {simulation_id:id,...params}=args;
  const {name,op}=t;
  if(op==='list'){
    const {status,limit=20,offset=0}=params;
    if(!Number.isInteger(limit)||limit<1||limit>100||!Number.isInteger(offset)||offset<0||
       (status!==undefined&&!t.inputSchema.properties.status.enum.includes(status))) {
      throw Error(tr('Invalid filter or pagination','筛选条件或分页参数无效'));
    }
    let rows=(await request('/simulations')).simulations;
    if(status)rows=rows.filter(r=>status==='active'?r.status!=='finished':r.status===status);
    return {total:rows.length,simulations:rows.slice(offset,offset+limit).map(r=>agentSummary(r,true))};
  }
  if(op==='create'){
    const result=await request('/simulations','POST',{name:params.name,source:'Web'});
    createdHere.add(result.simulation_id);await refreshTargets(result.simulation_id);return agentSummary(result);
  }
  const path='/simulations/'+id;
  if(op==='get'){
    let info=await request(path);
    const current=toolSessions.get(id)?.path || (id===taskId?session:null);
    if(info.control && current)info=await request(path+'/inspect','POST',{session_id:current.split('/').pop()});
    const finished=info.status==='finished';
    const occupied=finished?false:info.control?.occupied??null;
    const held_by_me=finished?false:info.control?.held_by_me??null;
    const can_acquire=finished?false:occupied===null?null:!occupied;
    return {...agentSummary(info),control:{held_by_me,occupied,can_acquire}};
  }
  if(op==='acquire_control'){
    await getToolSession(id,true,true);return {simulation_id:id,control_acquired:true};
  }
  if(op==='delete' && params.confirm!==true)throw Error(tr('Set confirm to true','请设置 confirm: true'));
  if(op && !(await request(path)).lifecycle_lease)throw Error(tr('Update the service to support lease checks.','请先更新服务以支持租约校验。'));
  if(!op && Object.keys(params).some(k=>!Object.hasOwn(availableTools.get(name).inputSchema.properties,k)))throw Error(tr('This server does not support those arguments. Restart from updated source.', '当前服务不支持这些参数，请用最新源码重启。'));
  const active=await getToolSession(id,t.access==='write');
  if(op){
    const result=await request(path+(op==='delete'?'':'/'+op),op==='delete'?'DELETE':'POST',{session_id:active.path.split('/').pop()});
    if(['finish','delete'].includes(op)){releaseToolSession(id);createdHere.delete(id);await refreshTargets();}
    return op==='delete'?{ok:result.ok}:agentSummary(result);
  }
  const state=await request(active.path+'/observe');
  const body={name,arguments:params,episode_id:state.episode_id,expected_step:state.step,request_id:crypto.randomUUID()};
  if(['observe','camera_orbit'].includes(name))body.image_mode='url';
  let response;
  do {
    response=await request(active.path+'/tools/call','POST',body);
    if(response.structuredContent.action_pending)await delay(40);
  }while(response.structuredContent.action_pending);
  const result=response.structuredContent;
  if(body.image_mode && !result.images)throw Error(tr('Update the service for URL images.', '请更新服务以返回图片链接。'));
  if(result.control_released){releaseToolSession(id);createdHere.delete(id);}
  if(name!=='cancel_motion')result.simulation_id=id;
  return result;
}
$('callTool').onclick=async()=>{
  if($('callTool').disabled)return;
  const t=selectedTool;
  try {
    const args=JSON.parse($('toolArgs').value);
    if(!args||typeof args!=='object'||Array.isArray(args)||t.inputSchema.required?.some(k=>!(k in args))||Object.keys(args).some(k=>!Object.hasOwn(t.inputSchema.properties,k)))throw Error(tr('Check required fields and field names.','请检查必填项和字段名。'));
    if('simulation_id' in args && (typeof args.simulation_id!=='string'||!/^[0-9a-f]{32}$/.test(args.simulation_id)))throw Error(tr('Select a simulation or provide a valid ID.','请选择仿真任务或提供有效 ID。'));
    if('simulation_id' in args && target.value && target.value!==args.simulation_id)throw Error(tr('Target and simulation_id differ. Clear or change the selection.', '目标任务与 simulation_id 不一致，请清空或修改选择。'));
    if(t.access==='write'&&!confirm(`${t.name}
${pretty(args)}
${tr('Confirm write?','确认写入？')}`))return;
    busy=true;controls();toolStatus(tr('Calling…','调用中…'));
    await polling;
    const result=await tryTool(t,args);
    toolStatus(tr('Live result · structuredContent','实际返回 · structuredContent'));
    renderToolResult(result);
  } catch(e){toolStatus(appErrorText(e),true);}
  finally {busy=false;controls();}
};
function updateGuide() {
  const path = $('guidePath').value.trim().replace(/\/+$/, '');
  const mode = $('guideMode').value;
  const source = mode === 'source';
  $('guideSource').hidden = !source;
  $('guideInstall').hidden = mode !== 'global';
  $('guideNpx').hidden = mode !== 'npx';
  const valid = !source || path.startsWith('/');
  const root = valid ? path : '/path/to/EmbodiedSim';
  const write = $('guideWrite').checked;
  const [command, ...args] = {
    global: ['embodied-sim'],
    npx: ['npx', '-y', 'embodied-sim@latest'],
    source: ['node', root + '/bin/embodied-sim.js']
  }[mode];
  $('guideStart').textContent = source ? 'node bin/embodied-sim.js' : [command, ...args].join(' ');
  args.push('mcp');
  if (write) args.push('--allow-write');
  const service = {command,args};
  $('guideConfig').textContent = pretty({mcpServers:{'embodied-sim':service}});
  $('guideRead').hidden = write;
  $('guideControl').hidden = !write;
  $('copyGuide').disabled = !valid;
  $('guideFeedback').textContent = valid ? '' : tr('Enter the absolute path to the local project', '请输入本机项目的绝对路径');
}
$('guideMode').onchange = updateGuide;
$('guidePath').oninput = updateGuide;
$('guideWrite').onchange = updateGuide;
$('copyGuide').onclick = async () => {
  try {
    await navigator.clipboard.writeText($('guideConfig').textContent);
    $('guideFeedback').textContent = tr('Configuration copied', '已复制配置');
  } catch {
    $('guideFeedback').textContent = tr('Clipboard unavailable. Copy the configuration above manually.', '无法访问剪贴板，请手动复制上方配置');
  }
};
updateGuide();
window.addEventListener('hashchange', showView);
showView(); controls(); poll();
