import {spawn} from 'node:child_process';
import {once} from 'node:events';
import {closeSync, existsSync, mkdirSync, openSync, readFileSync, rmSync, writeFileSync} from 'node:fs';
import {join} from 'node:path';
import {setTimeout as wait} from 'node:timers/promises';
import {env, home, pkg, python, root, setup, url} from './runtime.js';

const pidFile = join(home,'run','server.pid');
const log = join(home,'logs','server.log');
const request = path => fetch(url+path,{redirect:'error',signal:AbortSignal.timeout(5000)});
export async function health() {
  try {
    const res = await request('/health');
    const info = await res.json();
    if (res.ok && info.ok === true && info.product === 'EmbodiedSim' &&
        Number.isSafeInteger(info.pid) && info.pid > 1 && info.version === pkg.version) return info;
  } catch (error) {
    if (error.cause?.code === 'ECONNREFUSED') return null;
  }
  throw Error(`${url} occupied or incompatible. Expected EmbodiedSim ${pkg.version}.`);
}

export async function start() {
  const running = await health();
  if (running) return running;
  await setup();
  mkdirSync(join(home,'logs'),{recursive:true});
  const fd = openSync(log,'a',0o600);
  let child;
  try {
    child = spawn(python,['-m','scripts.sim_server'],{cwd:root,env,detached:true,
      windowsHide:true,stdio:['ignore',fd,fd]});
    await once(child,'spawn');
  } finally {closeSync(fd);}
  try {
    for (let i=0;i<150 && child.exitCode===null && !child.signalCode;i++) {
      await wait(200);
      const info = await health();
      if (info?.pid === child.pid) {
        writeFileSync(pidFile,String(child.pid),{mode:0o600});
        child.unref();
        return info;
      }
    }
    throw Error(`Could not start server. See ${log}`);
  } catch (error) {
    if (child.exitCode===null && !child.signalCode) child.kill();
    throw error;
  }
}

export async function stop() {
  const info = await health();
  if (!info) return;
  if (!existsSync(pidFile) || readFileSync(pidFile,'utf8') !== String(info.pid))
    throw Error('Refusing to stop a server not started by this CLI.');
  const {simulations} = await (await request('/simulations')).json();
  if (simulations.some(task=>task.status!=='finished'))
    throw Error('Finish or delete active simulations before stopping the server.');
  process.kill(info.pid,'SIGTERM');
  for (let i=0;i<50;i++) {
    await wait(100);
    if (!(await health())) {rmSync(pidFile,{force:true}); return;}
  }
  throw Error('Server did not stop in time.');
}
