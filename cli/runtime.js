import {createHash} from 'node:crypto';
import {execFileSync} from 'node:child_process';
import {existsSync, mkdirSync, mkdtempSync, readFileSync, renameSync, rmSync, writeFileSync} from 'node:fs';
import {homedir} from 'node:os';
import {join, resolve} from 'node:path';
import {setTimeout as wait} from 'node:timers/promises';

export const root = resolve(import.meta.dirname, '..');
export const pkg = JSON.parse(readFileSync(join(root,'package.json')));
export const home = resolve(process.env.EMBODIED_SIM_HOME || join(homedir(),'.embodied-sim'));
export const url = `http://127.0.0.1:${pkg.embodiedSim.port}`;
export const env = {...process.env, EMBODIED_SIM_HOME:home, PYTHONDONTWRITEBYTECODE:'1',
  UV_CACHE_DIR:process.env.UV_CACHE_DIR || join(home,'cache'), UV_PYTHON_INSTALL_DIR:join(home,'runtime','python')};
delete env.PYTHONPATH;
delete env.PYTHONHOME;
delete env.VIRTUAL_ENV;
const lock = join(root,'requirements.lock');
const key = createHash('sha256').update(readFileSync(lock)).digest('hex').slice(0,16);
const venv = join(home,'environments',`py312-${process.platform}-${process.arch}-${key}`);
export const python = join(venv,process.platform==='win32'?'Scripts/python.exe':'bin/python');
const ready = join(venv,'.ready');
const options = {cwd:root,env,stdio:['ignore',2,2]};

// Serialise setup and service changes, including simultaneous MCP launches.
export async function exclusive(fn) {
  const file = join(home,'run','startup.lock');
  mkdirSync(join(home,'run'),{recursive:true,mode:0o700});
  const until = Date.now()+600000;
  for (;;) {
    try { writeFileSync(file,String(process.pid),{flag:'wx',mode:0o600}); break; }
    catch (e) { if (e.code!=='EEXIST') throw e; }
    if (Date.now()>until) throw Error(`Startup lock timeout: ${file}`);
    await wait(250);
  }
  try {return await fn();} finally {rmSync(file,{force:true});}
}

const targets = {
  'darwin-arm64':['aarch64-apple-darwin','66e37d91f839e12481d7b932a1eccbfe732560f42c1cfb89faddfa2454534ba8'],
  'darwin-x64':['x86_64-apple-darwin','0a4bc8fcde4974ea3560be21772aeecab600a6f43fa6e58169f9fa7b3b71d302'],
  'linux-arm64':['aarch64-unknown-linux-gnu','f2ee1cde9aabb4c6e43bd3f341dadaf42189a54e001e521346dc31547310e284'],
  'linux-x64':['x86_64-unknown-linux-gnu','6681d691eb7f9c00ac6a3af54252f7ab29ae72f0c8f95bdc7f9d1401c23ea868'],
  'win32-x64':['x86_64-pc-windows-msvc','fe0c7815acf4fc45f8a5eff58ed3cf7ae2e15c3cf1dceadbd10c816ec1690cc1'],
  'win32-arm64':['aarch64-pc-windows-msvc','1387e1c94e15196351196b79fce4c1e6f4b30f19cdaaf9ff85fbd6b046018aa2']
};
async function ensureUv() {
  try {execFileSync('uv',['--version'],{stdio:'ignore',timeout:5000}); return 'uv';} catch {}
  const target = targets[`${process.platform}-${process.arch}`];
  if (!target) throw Error('Please install uv for this platform');
  const [triple,hash] = target;
  const win = process.platform==='win32';
  const dir=join(home,'runtime',`uv-0.11.7-${triple}`);
  const binary=win?'uv.exe':'uv';
  const dest=join(dir,binary);
  if (existsSync(dest)) return dest;
  mkdirSync(dir,{recursive:true});
  const tmp=mkdtempSync(join(dir,'download-'));
  try {
    const name=`uv-${triple}.${win?'zip':'tar.gz'}`;
    const response=await fetch(`https://github.com/astral-sh/uv/releases/download/0.11.7/${name}`,{signal:AbortSignal.timeout(120000)});
    if (!response.ok) throw Error(`uv download: HTTP ${response.status}`);
    const archive=Buffer.from(await response.arrayBuffer());
    if (createHash('sha256').update(archive).digest('hex')!==hash) throw Error('uv checksum mismatch');
    writeFileSync(join(tmp,name),archive);
    execFileSync('tar',['-xf',name],{...options,cwd:tmp});
    renameSync(join(tmp,win?'':`uv-${triple}`,binary),dest);
    return dest;
  } finally {rmSync(tmp,{recursive:true,force:true});}
}
export async function setup() {
  if (existsSync(ready) && existsSync(python)) return;
  console.error('Preparing Python 3.12 and EmbodiedSim dependencies...');
  const uv=await ensureUv();
  execFileSync(uv,['venv','--python','3.12','--clear',venv],options);
  execFileSync(uv,['pip','sync','--python',python,lock],options);
  execFileSync(python,['-c','import mujoco, numpy, mcp, PIL, jsonschema'],options);
  writeFileSync(ready,key);
}
