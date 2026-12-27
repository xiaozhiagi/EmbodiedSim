"""使用官方 MCP 内存传输，不启动仿真。"""

import unittest
from unittest.mock import Mock, patch

from mcp import types
from mcp.shared.memory import create_connected_server_and_client_session

from scripts import sim_mcp


def spec(name, access):
    return dict(name=name, title=name.title(), description='Test tool', access=access,
                inputSchema={'type': 'object'}, example={})


class TestTools(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.env = Mock()
        self.env.list_tools.return_value = [spec('view', 'read'), spec('move', 'write'),
                                            spec('other', 'unknown')]

    async def test_read_only(self):
        server = sim_mcp.create_server(self.env)
        async with create_connected_server_and_client_session(server) as client:
            tools = (await client.list_tools()).tools
            self.assertEqual([t.name for t in tools], ['view'])
            self.assertTrue(tools[0].annotations.readOnlyHint)
            self.assertEqual(tools[0].meta['example'], {})
            for name in ('move', 'missing'):
                self.assertTrue((await client.call_tool(name, {})).isError)
            self.env.call_tool.assert_not_called()
            self.env.list_tools.assert_called_once_with()

    async def test_image_and_structured_content(self):
        self.env.call_tool.return_value = dict(
            content=[dict(type='text', text='frame'),
                     dict(type='image', data='AA==', mimeType='image/png')],
            structuredContent={'step': 3})
        async with create_connected_server_and_client_session(sim_mcp.create_server(self.env)) as client:
            result = await client.call_tool('view', {'camera': 'top'})
            self.assertFalse(result.isError)
            self.assertEqual(result.content[0].text, 'frame')
            self.assertIsInstance(result.content[1], types.ImageContent)
            self.assertEqual(result.content[1].data, 'AA==')
            self.assertEqual(result.content[1].mimeType, 'image/png')
            self.assertEqual(result.structuredContent, {'step': 3})
            self.env.call_tool.assert_called_once_with('view', {'camera': 'top'})

    async def test_write(self):
        server = sim_mcp.create_server(self.env, allow_write=True)
        self.env.call_tool.return_value = dict(content=[], structuredContent={'step': 4})
        async with create_connected_server_and_client_session(server) as client:
            tools = (await client.list_tools()).tools
            self.assertEqual([t.name for t in tools], ['view', 'move'])
            self.assertFalse(tools[1].annotations.readOnlyHint)
            self.assertFalse((await client.call_tool('move', {'x': 1})).isError)
            self.env.call_tool.assert_called_once_with('move', {'x': 1})


class TestCommand(unittest.TestCase):
    def test_session(self):
        for argv, url, role in [([], 'http://127.0.0.1:20110', 'observer'),
                                (['--url', 'http://localhost:9000', '--allow-write'],
                                 'http://localhost:9000', 'controller')]:
            with (
                self.subTest(role=role),
                patch.object(sim_mcp, 'SimClient') as client,
                patch.object(sim_mcp, 'serve') as serve,
            ):
                session = client.return_value.connect.return_value
                sim_mcp.main(argv)
                client.assert_called_once_with(url)
                client.return_value.connect.assert_called_once_with(role=role)
                serve.assert_awaited_once()
                session.__exit__.assert_called_once()
