import asyncio
import json
import re
from pathlib import Path
from unittest.mock import Mock
from jsonschema import Draft202012Validator
from mcp.shared.memory import create_connected_server_and_client_session as connected
from scripts.sim_mcp import create_server, TaskSessions
from src.tools import TOOLS


def test_mcp_web_catalog_parity():
    html = (Path(__file__).resolve().parents[1]/'src/web/index.html').read_text()
    reference = json.loads(re.search(r'id="mcpReference">(.*?)</script>',html).group(1))
    guide = (Path(__file__).resolve().parents[1]/'docs/MCP.md').read_text()
    rows = re.findall(r'^\| `(\w+)` \| (read|write) \| `([^`]+)` \| (.+) \|$', guide, re.M)
    samples = {item['name']: item['sample'] for item in reference}
    async def check():
        sdk = Mock()
        sdk.list_tools.return_value = TOOLS
        async with connected(create_server(TaskSessions(sdk, True), allow_write=True)) as c:
            tools = {t.name: t for t in (await c.list_tools()).tools}
            assert len(rows) == len(tools)
            assert {name for name, *_ in rows} == tools.keys()
            for name, access, arguments, fields in rows:
                assert tools[name].meta['access'] == access, name
                Draft202012Validator(tools[name].inputSchema).validate(json.loads(arguments))
                assert set(re.findall(r'`(\w+)`', fields)) <= samples[name].keys(), name
            for name, arguments in re.findall(r'^(\w+) +([{}].+|\{\})$', guide, re.M):
                schema = tools[name].inputSchema
                Draft202012Validator(schema).validate(json.loads(arguments))
            async with connected(create_server(TaskSessions(sdk, False))) as reader:
                read_names = {t.name for t in (await reader.list_tools()).tools}
                assert read_names == {n for n, access, *_ in rows if access == 'read'}
            assert f'{len(read_names)} read-only tools or {len(tools)} with writes enabled' in guide
            assert len(reference) == len(tools)
            assert {t['name'] for t in reference} == tools.keys()
            for entry in reference:
                remote = tools[entry['name']]
                assert entry['inputSchema'] == remote.inputSchema
                assert entry['example'] == remote.meta['example']
                assert entry['description'] == remote.description
                assert entry['access'] == remote.meta['access']
                Draft202012Validator(remote.inputSchema).validate(entry['example'])
                assert isinstance(entry['sample'],dict) and entry['sample']
    asyncio.run(check())
