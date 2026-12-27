import test from 'node:test';
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {copyFileSync,mkdirSync,mkdtempSync,rmSync,writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {health} from '../cli/service.js';
import {pkg,url} from '../cli/runtime.js';

test('fixed port and CLI version',()=>{
  assert.equal(url,'http://127.0.0.1:20110');
  const run=(...args)=>spawnSync(process.execPath,['bin/embodied-sim.js',...args],{encoding:'utf8'});
  assert.equal(run('--version').stdout.trim(),pkg.version);
  assert.equal(run('start','--port','18771').status,1);
  assert.equal(run('mcp','--url','http://localhost').status,1);
});

test('MCP forwards both image modes without changing the other flags',t=>{
  const root=mkdtempSync(join(tmpdir(),'embodied-sim-cli-'));
  t.after(()=>rmSync(root,{recursive:true,force:true}));
  for (const dir of ['bin','cli']) mkdirSync(join(root,dir));
  writeFileSync(join(root,'package.json'),'{"type":"module"}');
  copyFileSync(new URL('../bin/embodied-sim.js',import.meta.url),join(root,'bin','embodied-sim.js'));
  writeFileSync(join(root,'cli','runtime.js'),`
    export const env=process.env, home=${JSON.stringify(root)}, root=home, pkg={}, url='';
    export const python=process.execPath, exclusive=fn=>fn(), setup=()=>{};
  `);
  writeFileSync(join(root,'cli','service.js'),'export const health=()=>{}, start=()=>{}, stop=()=>{};');
  writeFileSync(join(root,'capture.js'),`
    import childProcess from 'node:child_process';
    import {EventEmitter} from 'node:events';
    import {syncBuiltinESMExports} from 'node:module';
    childProcess.spawn=(_python,args)=>{
      console.log(JSON.stringify(args));
      const child=new EventEmitter();
      setImmediate(()=>child.emit('exit',0));
      return child;
    };
    syncBuiltinESMExports();
    await import('./bin/embodied-sim.js');
  `);
  const run=(...args)=>spawnSync(process.execPath,['capture.js',...args],{cwd:root,encoding:'utf8'});
  for (const args of [[],['--allow-write'],['--image-mode','url','--allow-write'],
                      ['--allow-write','--image-mode','inline']]) {
    const result=run('mcp',...args);
    assert.equal(result.status,0,result.stderr);
    assert.deepEqual(JSON.parse(result.stdout),['-m','scripts.sim_mcp',...args]);
  }
  for (const args of [['mcp','--image-mode'],['mcp','--image-mode','invalid'],
                      ['mcp','--image-mode','inline','--image-mode','url'],
                      ['start','--image-mode','url']]) {
    const result=run(...args);
    assert.equal(result.status,1);
    assert.equal(result.stdout,'');
    assert.match(result.stderr,/--image-mode url\|inline/);
  }
});

test('reuse only compatible servers',async t=>{
  const info={ok:true,product:'EmbodiedSim',pid:1234,version:pkg.version};
  const request=t.mock.method(globalThis,'fetch',async()=>Response.json(info));
  assert.deepEqual(await health(),info);
  for (const change of [{product:'unknown'},{version:'other'},{pid:0}]) {
    request.mock.mockImplementation(async()=>Response.json({...info,...change}));
    await assert.rejects(health(),/incompatible/);
  }
  request.mock.mockImplementation(async()=>{throw new Error('offline',{cause:{code:'ECONNREFUSED'}});});
  assert.equal(await health(),null);
});
