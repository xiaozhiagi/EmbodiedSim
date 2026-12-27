import asyncio
import json
import sys
from io import BytesIO
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import ProxyHandler, build_opener

import pytest
from PIL import Image
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from src.client import SimClient, SimError
from src.media_http import media_host
from test_sim_server import server


def test_host_selection(monkeypatch):
    for value in ('127.0.0.1', '0.0.0.0', '8.8.8.8', 'localhost', '::1'):
        monkeypatch.setenv('EMBODIED_SIM_MEDIA_HOST', value)
        with pytest.raises(ValueError):
            media_host()
    monkeypatch.setenv('EMBODIED_SIM_MEDIA_HOST', '10.4.3.2')
    assert media_host() == '10.4.3.2'


def test_mcp_stdio_image_links(monkeypatch):
    monkeypatch.delenv('EMBODIED_SIM_MEDIA_HOST', raising=False)
    try:
        host = media_host()
    except (OSError, ValueError):
        pytest.skip('No private LAN interface on this runner')

    async def probe(url):
        options = StdioServerParameters(command=sys.executable,
                                        args=['-m', 'scripts.sim_mcp', '--url', url])
        async with stdio_client(options) as streams, ClientSession(*streams) as client:
            await client.initialize()
            for name, args in [('observe', {'cameras': ['overhead', 'wrist']}),
                               ('camera_orbit', {'azimuth': 150, 'elevation': -28, 'distance': 1.15})]:
                result = await client.call_tool(name, args)
                assert not result.isError, result.content[0].text[:180]
                assert [item.type for item in result.content] == ['text']
                assert len(result.model_dump_json()) < 4096
                assert json.loads(result.content[0].text) == result.structuredContent
                for entry in result.structuredContent['images']:
                    assert urlsplit(entry['url']).hostname == host
                    with build_opener(ProxyHandler({})).open(entry['url'], timeout=5) as image:
                        assert image.read(2) == b'\xff\xd8'

    with server() as url:
        asyncio.run(probe(url))


def test_disabled_media_does_not_fall_back_to_base64(monkeypatch):
    monkeypatch.setenv('EMBODIED_SIM_MEDIA_HOST', 'off')
    with server() as url, SimClient(url).connect(role='observer') as env:
        with pytest.raises(SimError, match='EMBODIED_SIM_MEDIA_HOST'):
            env.call_tool('observe', {'cameras': ['overhead']}, image_mode='url')
        assert env.call_tool('observe', {'cameras': ['overhead']})['content'][1]['type'] == 'image'


def test_lan_snapshot_lifecycle(monkeypatch):
    monkeypatch.delenv('EMBODIED_SIM_MEDIA_HOST', raising=False)
    try:
        host = media_host()
    except (OSError, ValueError):
        pytest.skip('No private LAN interface on this runner')
    opener = build_opener(ProxyHandler({}))

    def read(link):
        with opener.open(link, timeout=5) as response:
            assert response.headers.get_content_type() == 'image/jpeg'
            return response.read()

    with server() as url:
        client = SimClient(url)
        sid = client.create_simulation('Snapshot test')['simulation_id']
        with client.connect(simulation_id=sid) as env:
            def capture():
                result = env.call_tool('observe', {'cameras': ['wrist', 'overhead']}, image_mode='url')
                assert [item['type'] for item in result['content']] == ['text']
                assert json.loads(result['content'][0]['text']) == result['structuredContent']
                assert len(json.dumps(result)) < 4096
                return result['structuredContent']['images']

            images = capture()
            assert [item['camera'] for item in images] == ['wrist', 'overhead']
            assert capture() == images
            link = images[0]['url']
            base = f'http://{host}:{urlsplit(url).port}'
            assert link.startswith(base + '/api/media/') and link.endswith('.jpg')
            data = read(link)
            assert Image.open(BytesIO(data)).size == (320, 240)
            env.call_tool('set_gripper', {'opening': .5})
            assert capture()[0]['url'] != link
            assert read(link) == data
            params = {'azimuth': 150, 'elevation': -28, 'distance': 1.15}
            result = env.call_tool('camera_orbit', params, image_mode='url')
            assert len(result['content']) == 1
            orbit, = result['structuredContent']['images']
            assert orbit['camera'] == 'orbit' and orbit['azimuth'] == 150
            assert Image.open(BytesIO(read(orbit['url']))).size == (640, 480)
            assert env.observe()['step'] == 1
        for path in ('/simulations', '/health', '/', '/api/media/bad.jpg'):
            with pytest.raises(HTTPError) as err:
                read(base + path)
            assert err.value.code == 404
        client.finish_simulation(sid)
        assert read(link) == data
        client.delete_simulation(sid)
        with pytest.raises(HTTPError) as err:
            read(link)
        assert err.value.code == 404
