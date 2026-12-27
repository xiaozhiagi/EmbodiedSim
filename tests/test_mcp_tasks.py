import json
import unittest
from unittest.mock import Mock, call, patch

from mcp.shared.memory import create_connected_server_and_client_session as connected

from scripts import sim_mcp
from src.client import SimClient, SimError


class TestRoutes(unittest.TestCase):
    def test_task_routes(self):
        client = SimClient()
        client._request = request = Mock(side_effect=[
            {'simulations': []}, {'simulation_id': 'a'}, {}, {}, {}, {}, {},
            dict(session_id='s', spec={}, observation=dict(episode_id='e', step=0)),
            {'tools': []}, dict(episode_id='e', step=0), {},
        ])
        self.assertEqual(client.list_simulations(), [])
        client.create_simulation('demo')
        client.get_simulation('a')
        client.pause_simulation('a')
        client.resume_simulation('a')
        client.finish_simulation('a')
        client.delete_simulation('a')
        with client.connect(simulation_id='a b') as env:
            env.list_tools()
            env.observe()
        self.assertEqual(request.call_args_list, [
            call('GET', '/simulations'),
            call('POST', '/simulations', {'name': 'demo', 'source': 'MCP'}),
            call('GET', '/simulations/a'),
            call('POST', '/simulations/a/pause', {}),
            call('POST', '/simulations/a/resume', {}),
            call('POST', '/simulations/a/finish', {}),
            call('DELETE', '/simulations/a'),
            call('POST', '/sim/a%20b/sessions', dict(world_id='panda-tabletop', role='controller')),
            call('GET', '/sim/a%20b/tools'),
            call('GET', '/sim/a%20b/sessions/s/observe', None),
            call('DELETE', '/sim/a%20b/sessions/s'),
        ])

    def test_sdk_image_mode_is_a_top_level_opt_in(self):
        client = SimClient()
        client._request = request = Mock(side_effect=[
            dict(session_id='s', spec={}, observation=dict(episode_id='e', step=0)),
            *[dict(structuredContent=dict(episode_id='e', step=0)) for _ in range(3)],
        ])
        env = client.connect(role='observer', simulation_id='a')
        args = {'cameras': ['overhead']}
        env.call_tool('observe', args)
        env.call_tool('observe', args, image_mode='inline')
        env.call_tool('observe', args, image_mode='url')
        for request_call, mode in zip(request.call_args_list[1:], (None, None, 'url'), strict=True):
            method, path, body = request_call.args
            self.assertEqual((method, path), ('POST', '/sim/a/sessions/s/tools/call'))
            self.assertEqual(body['arguments'], {'cameras': ['overhead']})
            if mode is None:
                self.assertNotIn('image_mode', body)
            else:
                self.assertEqual(body['image_mode'], mode)

    def test_mcp_cli_image_mode(self):
        for args, mode in [([], 'url'), (['--image-mode', 'url'], 'url'),
                           (['--image-mode', 'inline'], 'inline')]:
            with self.subTest(mode=mode, args=args), patch.object(sim_mcp, 'create_server') as create, \
                    patch.object(sim_mcp, 'serve'):
                sim_mcp.main(['--allow-write', *args])
                self.assertEqual(create.call_args.kwargs, dict(allow_write=True, image_mode=mode))

    def test_cli_does_not_claim_default(self):
        with patch.object(SimClient, 'list_tools', return_value=[]), \
                patch.object(SimClient, 'connect') as connect, patch.object(sim_mcp, 'serve'):
            sim_mcp.main(['--allow-write'])
            connect.assert_not_called()


class TestTasks(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.sdk = SimClient()
        self.sdk.list_tools = Mock(return_value=[
            dict(name=name, title=name, description=name, access=access, example={},
                 inputSchema=dict(type='object', properties={}, additionalProperties=False))
            for name, access in [('view', 'read'), ('move', 'write'), ('stop_motion', 'write')]])
        self.sdk.create_simulation = Mock(side_effect=lambda name, source: dict(
            simulation_id=name, source=source, console_url='http://localhost/' + name))
        self.sdk.connect = Mock(side_effect=self.connect)
        self.envs = []

    def connect(self, role, simulation_id):
        env = Mock(role=role, session_id=f"session-{len(self.envs)}")
        env.call_tool.side_effect = lambda name, args: dict(content=[], structuredContent=dict(
            task=simulation_id, control_released=name == 'stop_motion'))
        self.envs.append(env)
        return env

    def add_camera_tools(self):
        self.sdk.list_tools.return_value.extend(
            sim_mcp.REGISTRY[name] for name in ('observe', 'camera_orbit'))
        return {
            'observe': {'cameras': ['overhead']},
            'camera_orbit': {'azimuth': 40, 'elevation': 20, 'distance': 1},
        }

    async def test_camera_urls_with_and_without_write_tools(self):
        camera_tools = self.add_camera_tools()
        url = 'http://127.0.0.1:20110/frames/test.jpg'
        self.sdk.connect.side_effect = None
        env = self.sdk.connect.return_value
        env.call_tool.side_effect = lambda *args, **kwargs: dict(
            content=[dict(type='text', text=json.dumps({'url': url}))],
            structuredContent={'url': url})
        for write in (False, True):
            async with connected(sim_mcp.create_server(self.sdk, allow_write=write)) as client:
                tools = {t.name: t for t in (await client.list_tools()).tools}
                self.assertEqual('move' in tools, write)
                for name, args in camera_tools.items():
                    self.assertTrue(tools[name].annotations.readOnlyHint)
                    self.assertIn('URLs', tools[name].description)
                    self.assertNotIn('image_mode', tools[name].inputSchema['properties'])
                    result = await client.call_tool(name, dict(args, simulation_id='a'))
                    self.assertFalse(result.isError, result.content)
                    self.assertEqual(result.structuredContent, {'url': url, 'simulation_id': 'a'})
                    env.call_tool.assert_called_with(name, args, image_mode='url')
                self.sdk.connect.assert_called_with(role='observer', simulation_id='a')
                await client.call_tool('view', {'simulation_id': 'a'})
                env.call_tool.assert_called_with('view', {})

    async def test_legacy_inline_camera_results_require_explicit_opt_in(self):
        camera_tools = self.add_camera_tools()
        self.sdk.connect.side_effect = None
        env = self.sdk.connect.return_value
        image = dict(type='image', data='Y2FtZXJh', mimeType='image/jpeg')
        env.call_tool.side_effect = lambda *args, **kwargs: dict(
            content=[dict(type='text', text='frame'), image], structuredContent={'step': 3})
        for options in ({}, {'image_mode': 'inline'}):
            async with connected(sim_mcp.create_server(self.sdk, **options)) as client:
                for name, args in camera_tools.items():
                    result = await client.call_tool(name, args)
                    if options:
                        self.assertFalse(result.isError)
                        self.assertEqual(result.content[1].data, image['data'])
                        env.call_tool.assert_called_with(name, args)
                    else:
                        self.assertTrue(result.isError)
                        self.assertRegex(result.content[0].text, r'Update and restart')
                        self.assertNotIn(image['data'], result.model_dump_json())
                        env.call_tool.assert_called_with(name, args, image_mode='url')

    async def test_legacy_catalog(self):
        legacy = '旧版工具'
        remote = [dict(item, title=legacy, description=legacy, example={'name': legacy})
                  for item in sim_mcp.REGISTRY.values()]
        self.sdk.list_tools.return_value = remote
        for write in (False, True):
            async with connected(sim_mcp.create_server(self.sdk, allow_write=write)) as client:
                tools = {t.name: t for t in (await client.list_tools()).tools}
                for tool in tools.values():
                    self.assertTrue(tool.title.isascii() and tool.description.isascii())
                    self.assertTrue(str(tool.meta).isascii())
                    self.assertEqual(tool.annotations.readOnlyHint, tool.meta['access'] == 'read')
                for spec in remote:
                    name = spec['name']
                    if name == 'stop_motion' or (not write and spec['access'] == 'write'):
                        self.assertNotIn(name, tools)
                        continue
                    expected = dict(sim_mcp.REGISTRY[name]['example'])
                    if write:
                        expected['simulation_id'] = '<simulation_id>'
                    self.assertEqual(tools[name].meta['example'], expected)
                    self.assertNotIn('simulation_id', spec['inputSchema']['properties'])
        self.sdk.connect.assert_not_called()

    async def test_isolation(self):
        async with connected(sim_mcp.create_server(self.sdk, allow_write=True)) as client:
            tools = {t.name: t for t in (await client.list_tools()).tools}
            self.assertNotIn('stop_motion', tools)
            self.assertIn('simulation_release_control', tools)
            self.assertIn('simulation_id', tools['view'].inputSchema['required'])
            for args in ({}, {'simulation_id': 'foreign'}):
                result = await client.call_tool('move', args)
                self.assertTrue(result.isError)
                if args:
                    self.assertIn('simulation_acquire_control', result.content[0].text)
            for sid in ('a', 'b'):
                result = await client.call_tool('simulation_create', {'name': sid})
                self.assertEqual(result.structuredContent, {'simulation_id': sid})
                self.assertNotIn('console_url', result.content[0].text)
            self.sdk.connect.assert_not_called()
            for sid in ('a', 'b', 'a'):
                result = await client.call_tool('move', {'simulation_id': sid})
                self.assertEqual(result.structuredContent['task'], sid)
            self.assertEqual(len(self.envs), 2)
            self.envs[0].call_tool.assert_called_with('move', {})
            self.envs[0].call_tool.side_effect = SimError('controller lease required')
            args = {'simulation_id': 'a'}
            self.assertFalse((await client.call_tool('move', args)).isError)
            self.envs[0].close.assert_called_once()
            self.envs[1].close.assert_not_called()
            self.assertEqual(len(self.envs), 3)
            self.assertTrue((await client.call_tool('stop_motion', args)).isError)
            self.assertFalse((await client.call_tool('simulation_release_control', args)).isError)
            self.envs[-1].call_tool.assert_called_with('stop_motion', {})
            result = await client.call_tool('move', args)
            self.assertTrue(result.isError)
            self.assertIn('released control', result.content[0].text)
            self.assertEqual(len(self.envs), 3)

    async def test_attach_existing(self):
        async with connected(sim_mcp.create_server(self.sdk, allow_write=True)) as client:
            args = {'simulation_id': 'existing'}
            result = await client.call_tool('view', args)
            self.assertFalse(result.isError)
            self.assertEqual(result.structuredContent['simulation_id'], 'existing')
            self.sdk.connect.assert_called_once_with(role='observer', simulation_id='existing')
            self.assertTrue((await client.call_tool('move', args)).isError)
            self.sdk.connect.side_effect = SimError('controller lease occupied')
            conflict = await client.call_tool('simulation_acquire_control', args)
            self.assertTrue(conflict.isError)
            self.assertEqual(conflict.structuredContent['code'], 'control_occupied')
            self.sdk.connect.side_effect = self.connect
            self.assertFalse((await client.call_tool('simulation_acquire_control', args)).isError)
            self.assertFalse((await client.call_tool('move', args)).isError)
            self.assertFalse((await client.call_tool('simulation_release_control', args)).isError)
            self.assertTrue((await client.call_tool('move', args)).isError)
            self.assertFalse((await client.call_tool('simulation_acquire_control', args)).isError)
            self.assertFalse((await client.call_tool('move', args)).isError)
            self.sdk.create_simulation.assert_not_called()

    async def test_lifecycle_requires_capable_service_and_confirmation(self):
        self.sdk.get_simulation = Mock(return_value={'status': 'idle'})
        self.sdk.delete_simulation = Mock()
        async with connected(sim_mcp.create_server(self.sdk, allow_write=True)) as client:
            args = {'simulation_id': 'existing'}
            self.assertTrue((await client.call_tool('simulation_delete', args)).isError)
            self.assertFalse((await client.call_tool('simulation_acquire_control', args)).isError)
            self.assertTrue((await client.call_tool('simulation_delete', dict(args, confirm=True))).isError)
            self.sdk.delete_simulation.assert_not_called()

    async def test_lifecycle(self):
        self.sdk._request = Mock(return_value={'ok': True, 'lifecycle_lease': True})
        async with connected(sim_mcp.create_server(self.sdk, allow_write=True)) as client:
            await client.call_tool('simulation_create', {'name': 'a'})
            args = {'simulation_id': 'a'}
            for name in ('move', 'simulation_pause', 'simulation_resume', 'move',
                         'simulation_finish'):
                result = await client.call_tool(name, args)
                self.assertFalse(result.isError, result.content)
            self.assertEqual(len(self.envs), 1)
            for env in self.envs:
                env.close.assert_called_once()
            self.assertTrue((await client.call_tool('move', args)).isError)
            self.assertEqual(len(self.envs), 1)

    async def test_delete_live_task(self):
        self.sdk.get_simulation = Mock(return_value={'status': 'idle', 'lifecycle_lease': True})
        self.sdk.delete_simulation = Mock(return_value={'ok': True})
        async with connected(sim_mcp.create_server(self.sdk, allow_write=True)) as client:
            args = {'simulation_id': 'existing'}
            await client.call_tool('simulation_acquire_control', args)
            self.assertTrue((await client.call_tool('simulation_delete', args)).isError)
            self.sdk.delete_simulation.assert_not_called()
            self.assertFalse((await client.call_tool('simulation_delete', dict(args, confirm=True))).isError)
            self.sdk.delete_simulation.assert_called_once_with('existing', session_id='session-0')

    async def test_progress_conflict_not_replayed(self):
        async with connected(sim_mcp.create_server(self.sdk, allow_write=True)) as client:
            await client.call_tool('simulation_create', {'name': 'a'})
            args = {'simulation_id': 'a'}
            await client.call_tool('move', args)
            self.envs[0].call_tool.side_effect = SimError('expected_step mismatch')
            self.assertTrue((await client.call_tool('move', args)).isError)
            self.assertEqual(self.envs[0].call_tool.call_count, 2)
            self.sdk.connect.assert_called_once()

    async def test_read_only(self):
        async with connected(sim_mcp.create_server(self.sdk)) as client:
            names = {t.name for t in (await client.list_tools()).tools}
            self.assertEqual(names, {'simulation_get', 'simulation_list', 'view'})
            self.assertTrue((await client.call_tool('simulation_create', {'name': 'a'})).isError)
            for args in ({}, {'simulation_id': 'a'}):
                self.assertFalse((await client.call_tool('view', args)).isError)
            self.assertEqual(self.sdk.connect.call_args_list, [
                call(role='observer', simulation_id=None), call(role='observer', simulation_id='a')])
