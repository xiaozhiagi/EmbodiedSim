#!/usr/bin/env node
import {spawn,execFileSync} from 'node:child_process';
import {once} from 'node:events';
import {env,exclusive,home,pkg,python,root,setup,url} from '../cli/runtime.js';
import {health,start,stop} from '../cli/service.js';

const usage = 'embodied-sim [setup|start|stop|restart|status|doctor|mcp [--allow-write] [--image-mode url|inline]|--version]';
function validateMcpArgs(args) {
  const seen=new Set();
  for (let i=0;i<args.length;i++) {
    const flag=args[i];
    if (seen.has(flag)) throw Error(usage);
    seen.add(flag);
    if (flag==='--allow-write') continue;
    if (flag==='--image-mode' && ['url','inline'].includes(args[++i])) continue;
    throw Error(usage);
  }
}

async function main() {
  const [command='start',...args]=process.argv.slice(2);
  if (command==='mcp') validateMcpArgs(args);
  else if (args.length) throw Error(usage);
  switch (command) {
    case '--version': return console.log(pkg.version);
    case '--help': return console.log(usage);
    case 'status': {
      const info=await health();
      return console.log(info ? `EmbodiedSim ${info.version} ${url}/ PID ${info.pid}` : `Stopped: ${url}`);
    }
    case 'setup':
      await exclusive(setup);
      return console.log(python);
    case 'doctor':
      console.log(`Node ${process.version} | ${home}`);
      await exclusive(setup);
      execFileSync(python,['-c',`from src.world import PandaWorld
w=PandaWorld()
try: print('RGB:',w.render('overhead','rgb').shape)
finally: w.close()`],{cwd:root,env,stdio:'inherit'});
      return console.log(url,await health() || 'Available');
    case 'stop':
      await exclusive(stop);
      return console.log('Stopped');
    case 'restart':
    case 'start': {
      const info=await exclusive(async()=>{if(command==='restart') await stop(); return start();});
      return console.log(`EmbodiedSim ${url}/ PID ${info.pid}`);
    }
    case 'mcp': {
      await exclusive(async()=>{await setup(); await start();});
      const child=spawn(python,['-m','scripts.sim_mcp',...args],{cwd:root,env,stdio:'inherit'});
      for (const signal of ['SIGINT','SIGTERM']) process.once(signal,()=>child.kill(signal));
      const [code]=await once(child,'exit');
      process.exitCode=code ?? 1;
      return;
    }
    default: throw Error(usage);
  }
}
main().catch(error=>{console.error(error.message);process.exitCode=1;});
