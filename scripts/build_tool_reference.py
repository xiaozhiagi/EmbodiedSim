"""Refresh the offline Web reference from actual MCP calls in an isolated world."""
import asyncio
import json
import re
import sys
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from mcp.shared.memory import create_connected_server_and_client_session as connected
from scripts.sim_mcp import TaskSessions, create_server
from src.client import SimClient


async def capture(url):
    adapter = TaskSessions(SimClient(url), True)
    try:
        async with connected(create_server(adapter, allow_write=True)) as c:
            tools = {t.name: t for t in (await c.list_tools()).tools}
            outputs = {}
            async def call(name, sid=None):
                args = dict(tools[name].meta['example'])
                if sid:
                    args['simulation_id'] = sid
                result = await c.call_tool(name, args)
                if result.isError:
                    raise RuntimeError((name, result.content[0].text[:180]))
                outputs.setdefault(name, result.structuredContent)
                return result.structuredContent
            sid = (await call('simulation_create'))['simulation_id']
            await call('simulation_list')
            for name in ('simulation_get','simulation_acquire_control','robot_state','get_robot_spec',
                         'observe','camera_orbit','pixel_to_world','move_relative','execute_action_chunk',
                         'move_to','wait_until_stable','simulation_step','set_gripper','execute_trajectory',
                         'cancel_motion','simulation_pause','simulation_resume',
                         'simulation_release_control','simulation_acquire_control',
                         'simulation_finish'):
                await call(name, sid)
            await call('simulation_delete', (await call('simulation_create'))['simulation_id'])
            assert outputs.keys() == tools.keys()
            result = []
            for name, t in tools.items():
                data = outputs[name]
                for image in data.get('images', []):
                    image['url'] = 'http://192.0.2.1:20110/api/media/' + '0'*31 + {'overhead':'1','wrist':'2','orbit':'3'}[image['camera']] + '.jpg'
                result.append(dict(name=name,title=t.title,description=t.description,inputSchema=t.inputSchema,
                                   access=t.meta['access'],example=t.meta['example'],sample=data))
            encoded = json.dumps(result,ensure_ascii=False,separators=(',',':')).replace('<','\\u003c')
            encoded = encoded.replace(url, 'http://127.0.0.1:20110').replace(sid, 'a'*32)
            return encoded
    finally:
        adapter.close()


if __name__ == '__main__':
    root = Path(__file__).resolve().parents[1]
    with TemporaryDirectory() as d:
        p = subprocess.Popen([sys.executable,'-B','-m','scripts.sim_server','--port','0','--history-dir',d],
                             cwd=root, stdout=subprocess.PIPE, text=True)
        try:
            line = p.stdout.readline().strip()
            if not line.startswith('EmbodiedSim http://127.0.0.1:'):
                raise RuntimeError('Isolated server unavailable')
            encoded = asyncio.run(capture(line.split()[1]))
        finally:
            p.terminate()
            p.wait(timeout=10)
    index = root / 'src/web/index.html'
    html = re.sub(r'  <script type="application/json" id="mcpReference">.*?</script>\n','',index.read_text())
    index.write_text(html.replace('</body>', '  <script type="application/json" id="mcpReference">'+encoded+'</script>\n</body>'))
    print('Captured',len(json.loads(encoded)),'tools')
