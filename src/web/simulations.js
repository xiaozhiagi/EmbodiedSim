'use strict';
const english = {
  "EmbodiedSim · 仿真实验室": "EmbodiedSim · Simulation Lab",
  "仿真实验室": "Simulation Lab",
  "主导航": "Main navigation",
  "仿真列表": "Simulations",
  "控制台": "Console",
  "工具中心": "Tools",
  "未连接": "Disconnected",
  "回合": "Episode",
  "步数": "Steps",
  "仿真时间": "Sim time",
  "角色": "Role",
  "MCP 接入教程": "Connect an MCP client",
  "请使用同机的 stdio 客户端。服务固定在": "Use a local stdio client. The CLI starts the service at ",
  "，能打开本页就不必重复启动。": ". Existing services are reused.",
  "1. 准备本机环境": "1. Set up your environment",
  "需要 Node.js ≥ 22。CLI 自动准备 uv 和 Python 环境。": "Use Node.js 22 or later. The CLI prepares uv and Python.",
  "接入方式": "Installation method",
  "npm 全局（推荐）": "Global npm install (recommended)",
  "源码": "Source code",
  "安装全局命令：": "Install the CLI globally:",
  "首次连接前建议先运行": "Before the first connection, run ",
  "启动命令（省略子命令即 start）：": "Start the service:",
  "其他命令与历史记录": "Commands and archives",
  "在启动命令后加": "Append ",
  "准备环境，": " to prepare dependencies, ",
  "查看状态，": " to check the service, ",
  "停止，": " to stop, ",
  "重启，": " to restart, ",
  "诊断，或": " to run diagnostics, or ",
  "启动适配器。停止前请完成任务，历史保存在": " to launch the adapter. Finish active runs before stopping. Archives are saved in ",
  "2. 配置 MCP 客户端": "2. Configure your MCP client",
  "项目根目录（运行 pwd 获取绝对路径）": "Project directory (use pwd for the absolute path)",
  "允许写入（创建任务、控制机械臂和删除任务）": "Allow writes, including robot control, creation and deletion",
  "在客户端的 MCP 设置中添加本地 stdio 服务。以下示例适用于使用": "Add a local stdio server. For clients using ",
  "的 JSON 配置。已有其他服务时，只合并": ", merge the ",
  "条目，保存后重启连接。": " entry into your JSON configuration and reconnect.",
  "复制配置": "Copy configuration",
  "3. 验证连接": "3. Verify the connection",
  "在 AI 对话中发送：": "Ask your assistant:",
  "请调用 embodied-sim 的 simulation_list，列出仿真任务。": "Call simulation_list on embodied-sim and show me the simulations.",
  "返回": "A returned ",
  "数组就表示连接成功，空数组表示还没有任务。": " array confirms the connection. An empty array means there are no tasks yet.",
  "observe 和 camera_orbit 默认通过 URL 返回图像。": "By default, observe and camera_orbit return image URLs.",
  "用 cancel_motion 取消动作并保留控制权，用 simulation_release_control 释放控制权。": "Use cancel_motion to keep control or simulation_release_control to release it.",
  "只读模式下，调用 robot_state 可读取默认世界的机械臂状态。": "In read-only mode, call robot_state to inspect the default world.",
  "允许写入后，试着发送：": "With writes enabled, try this prompt:",
  "用 simulation_create 创建“观察实验”，用返回的 simulation_id 调用 robot_state 读取状态，再调用 simulation_finish 保存结果。": "Create an observation task with simulation_create. Use the returned simulation_id to call robot_state, then save with simulation_finish.",
  "每个新任务只创建一次。除创建和列表外，调用都要带上任务 ID。": "Create each task once. Pass its ID except for create and list.",
  "查看仿真列表": "View simulations",
  "查看工具参数": "Explore tools",
  "连接失败或工具不全？": "Connection issues or missing tools?",
  "确认客户端能在 PATH 中找到配置里的命令，源码模式还需检查绝对路径。用 status 和 doctor 排查服务。HTTP 地址不是 MCP 端点，请使用 stdio。": "Check the command is on your client's PATH and verify the project path. Run status and doctor for diagnostics. Use stdio, not the HTTP URL, as the MCP transport.",
  "找不到 simulation_create：勾选允许写入，更新客户端配置并重启适配器。手动运行适配器时等待输入属于正常现象。": "Missing simulation_create? Enable writes, update your configuration and restart the adapter. When launched manually, the adapter waits for input.",
  "新建仿真": "New simulation",
  "任务名称": "Simulation name",
  "取消": "Cancel",
  "创建": "Create",
  "搜索仿真": "Search simulations",
  "状态": "Status",
  "全部状态": "All statuses",
  "来源": "Source",
  "创建时间": "Created",
  "操作": "Actions",
  "暂无仿真任务": "No simulations yet",
  "相机画面": "Camera feeds",
  "机械臂全景": "Orbit camera",
  "恢复默认视角": "Reset camera",
  "俯视相机": "Overhead",
  "工作台俯视": "Overhead view",
  "腕部相机": "Wrist camera",
  "末端遥测": "TCP telemetry",
  "世界坐标系": "World frame",
  "夹爪开度": "Gripper opening",
  "七轴关节": "Joint angles",
  "机器人控制": "Robot controls",
  "会话控制": "Session",
  "申请当前仿真会话的控制权": "Request control of this simulation",
  "获取控制权": "Take control",
  "释放控制权，切换为观察者": "Switch to observer mode",
  "释放控制权": "Release control",
  "随机种子": "Seed",
  "重置场景时使用的非负整数种子": "Non-negative integer seed for reset",
  "以指定种子重置仿真场景": "Reset the simulation using the seed",
  "重置": "Reset",
  "末端点动": "Jog end effector",
  "移动步长": "Step size",
  "单次移动 1 至 10 毫米": "Move 1 to 10 millimeters",
  "移动步长（毫米）": "Step size in millimeters",
  "毫米": "mm",
  "沿世界 X 轴正向移动一步": "Move along +X",
  "沿世界 Y 轴正向移动一步": "Move along +Y",
  "沿世界 Z 轴正向移动一步": "Move along +Z",
  "沿世界 X 轴负向移动一步": "Move along −X",
  "沿世界 Y 轴负向移动一步": "Move along −Y",
  "沿世界 Z 轴负向移动一步": "Move along −Z",
  "将夹爪目标设为完全张开": "Set gripper target to fully open",
  "张开夹爪": "Open gripper",
  "将夹爪目标设为闭合": "Set gripper target to fully closed",
  "闭合夹爪": "Close gripper",
  "停止当前操作": "Stop the current operation",
  "停止": "Stop",
  "动作轨迹": "Trajectory",
  "步": "steps",
  "导出已记录的动作轨迹": "Export the recorded trajectory",
  "导出轨迹": "Export",
  "在仿真中回放已记录的动作轨迹": "Replay the recorded trajectory",
  "回放轨迹": "Replay",
  "事件记录": "Event log",
  "仿真事件": "Simulation events",
  "全部工具": "All tools",
  "重新加载": "Retry",
  "工具详情": "Tool details",
  "输入 Schema": "Input schema",
  "调用示例": "Example",
  "填入参数": "Use example",
  "JSON 参数": "JSON arguments",
  "调用工具": "Run tool",
  "调用结果": "Result",
  "尚未调用": "No calls yet"
};
let isZh=false;
try { isZh=localStorage.getItem('sim.language')==='zh'; } catch {}
const tr=(en,zh)=>isZh?zh:en;
document.documentElement.lang=tr('en','zh-CN');
const byId=id=>document.getElementById(id);
if(!isZh){
  const walk=document.createTreeWalker(document,NodeFilter.SHOW_TEXT);
  while(walk.nextNode()){
    const node=walk.currentNode, key=node.data.trim();
    if(Object.hasOwn(english,key)) node.data=node.data.replace(key,english[key]);
    else if(key==='。') node.data='.';
  }
  for(const attr of ['title','aria-label','placeholder']) for(const el of document.querySelectorAll(`[${attr}]`)){
    const key=el.getAttribute(attr);
    if(Object.hasOwn(english,key)) el.setAttribute(attr,english[key]);
  }
}
function icon(name){
  const ns='http://www.w3.org/2000/svg';
  const svg=document.createElementNS(ns,'svg'),use=document.createElementNS(ns,'use');
  svg.setAttribute('aria-hidden','true');svg.setAttribute('class','ic');
  use.setAttribute('href','#icon-'+name); svg.append(use);return svg;
}
for(const item of document.querySelectorAll('[data-icon]'))item.replaceWith(icon(item.dataset.icon));
byId('language').querySelector('span').textContent=tr('中文','English');
byId('language').onclick=()=>{
  if(busy)return;
  try{localStorage.setItem('sim.language',tr('zh','en'));location.reload();}
  catch{byId('language').title='Enable local storage / 请启用本地存储';}
};
const labels={idle:tr('Idle','空闲'),running:tr('Running','运行中'),paused:tr('Paused','已暂停'),finished:tr('Finished','已完成'),error:tr('Error','异常')};
for(const [key,value] of Object.entries(labels))byId('filterTask').add(new Option(value,key));
byId('addTask').onclick=()=>{byId('createError').textContent='';byId('newTask').showModal();};
byId('cancelTask').onclick=()=>byId('newTask').close();
let allTasks=[];
let visibleTasks=[], updatingTasks=false, listVersion=0;
const selectedTasks=new Set();
const batchOps={
  pause:[tr('Pause','暂停'),'pause',['idle','running']],
  resume:[tr('Resume','恢复'),'play',['paused','error']],
  finish:[tr('Finish','完成'),'check',['idle','running','paused','error']],
  delete:[tr('Delete','删除'),'trash-2',null]
};
const selectVisible=byId('selectVisible');
byId('selectLabel').textContent=tr('Select all results','全选当前结果');
function batchTargets(op){
  const states=batchOps[op][2];
  return visibleTasks.filter(t=>selectedTasks.has(t.simulation_id)&&(!states||states.includes(t.status)));
}
function syncSelection(){
  const n=selectedTasks.size;
  selectVisible.disabled=updatingTasks||!visibleTasks.length;
  selectVisible.checked=n>0&&n===visibleTasks.length;
  selectVisible.indeterminate=n>0&&n<visibleTasks.length;
  $('selectedCount').textContent=n?tr(`${n} selected`,`已选 ${n} 项`):'';
  $('batchActions').hidden=!n;
  for(const b of $('batchActions').children){
    const count=batchTargets(b.dataset.op).length;
    b.disabled=updatingTasks||!count;
    b.lastChild.textContent=batchOps[b.dataset.op][0]+` (${count})`;
  }
  for(const box of $('tasks').querySelectorAll('.taskCheck')){
    box.checked=selectedTasks.has(box.value);
    box.closest('tr').classList.toggle('selected',box.checked);
  }
}
selectVisible.onchange=()=>{
  selectedTasks.clear();
  if(selectVisible.checked)for(const t of visibleTasks)selectedTasks.add(t.simulation_id);
  syncSelection();
};
for(const [op,[label,glyph]] of Object.entries(batchOps)){
  const button=document.createElement('button');
  button.dataset.op=op;button.append(icon(glyph),document.createTextNode(label));
  button.onclick=()=>applyTaskAction(op,batchTargets(op));
  byId('batchActions').append(button);
}
async function applyTaskAction(op,targets){
  if(updatingTasks||!targets.length)return;
  const label=batchOps[op][0], n=targets.length;
  const identify=t=>`${t.name} · ${t.simulation_id.slice(0,8)}`;
  if(op==='finish'||op==='delete'){
    const warning=op==='delete'?tr('Permanently delete tasks and their archives?','永久删除任务和对应存档？'):tr('Archive tasks as read-only?','完成任务并存为只读存档？');
    const names=targets.slice(0,10).map(identify).join('\n');
    const more=n>10?tr(`\n… and ${n-10} more`,`\n… 另有 ${n-10} 项`):'';
    if(!confirm(`${label} (${n}) · ${warning} ${tr('This cannot be undone.','此操作无法撤销。')}\n\n${names}${more}`))return;
  }
  updatingTasks=true;listVersion++;
  const controls=$('simList').querySelectorAll('#tasks input,#tasks button,#filterTask,#searchTask,#addTask');
  controls.forEach(el=>el.disabled=true);syncSelection();
  $('listError').textContent='';
  const failures=[];
  try {
    for(const [i,t] of targets.entries()){
      $('batchResult').textContent=`${label} · ${i+1}/${n}`;
      const path='/simulations/'+t.simulation_id;
      try {
        if(op==='delete')await request(path,'DELETE');
        else await request(path+'/'+op,'POST',{});
        selectedTasks.delete(t.simulation_id);
      } catch(e){ failures.push(`${identify(t)}: ${e.message}`); }
    }
    $('batchResult').textContent=tr(`${label}: ${n-failures.length} succeeded, ${failures.length} failed`,`${label}：成功 ${n-failures.length} 项，失败 ${failures.length} 项`);
    $('listError').textContent=failures.join('\n');
  } finally {
    updatingTasks=false;lastRows='';
    controls.forEach(el=>el.disabled=false);syncSelection();
    await refreshList();
  }
}
function displayTasks(){
  const query=$('searchTask').value.trim().toLowerCase(), status=$('filterTask').value;
  const rows=allTasks.filter(t=>(!status||t.status===status)&&[t.name,t.simulation_id,t.source??''].some(s=>s.toLowerCase().includes(query)));
  visibleTasks=rows;
  const ids=new Set(rows.map(t=>t.simulation_id));
  for(const id of selectedTasks)if(!ids.has(id))selectedTasks.delete(id);
  $('tasks').replaceChildren(...rows.map(taskRow));
  syncSelection();
  $('emptyList').hidden=!!rows.length;
  $('emptyList').textContent=allTasks.length?tr('No matches','没有匹配的任务'):tr('No simulations yet','暂无仿真任务');
  $('total').textContent=rows.length;
}
byId('searchTask').oninput=byId('filterTask').onchange=displayTasks;
let lastRows='', refreshing=false;
function taskRow(t) {
  const row=document.createElement('tr');
  const link=document.createElement('a');
  link.href='/sim/'+t.simulation_id+'/#console';
  link.textContent=t.name;
  const name=row.insertCell();
  const box=document.createElement('input');
  box.type='checkbox';box.className='taskCheck';box.value=t.simulation_id;
  box.setAttribute('aria-label',tr('Select ','选择 ')+t.name+' '+t.simulation_id.slice(0,8));
  box.onchange=()=>{
    if(box.checked)selectedTasks.add(box.value);else selectedTasks.delete(box.value);
    syncSelection();
  };
  name.append(box);
  const id=document.createElement('small');id.textContent=t.simulation_id.slice(0,8);id.title=t.simulation_id;
  link.prepend(icon('box')); link.append(id); name.append(link);
  row.insertCell().textContent=t.source;
  const status=document.createElement('span');row.insertCell().append(status);
  status.textContent=labels[t.status]; status.className=t.status;
  row.insertCell().textContent=t.step;
  row.insertCell().textContent=new Date(t.created_at).toLocaleString(tr('en-US','zh-CN'),{month:'short',day:'numeric',hour:'2-digit',minute:'2-digit',hour12:false});
  const actions=row.insertCell();
  const enter=link.cloneNode(); enter.append(tr('Open','进入'),icon('arrow-up-right')); actions.append(enter);
  function action(op,label) {
    const button=document.createElement('button');
    button.title=label;button.setAttribute('aria-label',label);
    button.append(icon({resume:'play',pause:'pause',finish:'check',delete:'trash-2'}[op]));
    button.onclick=()=>applyTaskAction(op,[t]);
    actions.append(button);
  }
  if(t.status!=='finished') {
    if(['paused','error'].includes(t.status)) action('resume',tr('Resume','恢复'));
    else action('pause',tr('Pause','暂停'));
    action('finish',tr('Finish','完成'));
  }
  action('delete',tr('Delete','删除'));
  return row;
}
async function refreshList() {
  if(refreshing || updatingTasks || !listing || document.hidden) return;
  const version=listVersion;
  refreshing=true;
  try {
    const {simulations}=await request('/simulations');
    if(version!==listVersion)return;
    const signature=JSON.stringify(simulations);
    $('sync').textContent=tr('Live','实时更新');
    if(signature!==lastRows) {
      allTasks=simulations;displayTasks();
      lastRows=signature;
    }
  } catch(e) { $('sync').textContent='';$('listError').textContent=e.message; }
  finally {refreshing=false;}
}
document.getElementById('createTask').onsubmit=async event=>{
  event.preventDefault();
  const button=event.currentTarget.querySelector('.primary');
  if(button.disabled) return;
  button.disabled=true;
  try {
    const task=await request('/simulations','POST',{name:$('taskName').value.trim(),source:'Web'});
    location.href='/sim/'+task.simulation_id+'/#console';
  } catch(e) { $('createError').textContent=e.message; button.disabled=false; }
};
setInterval(refreshList,2000);
