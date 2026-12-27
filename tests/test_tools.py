import base64
import unittest
from test_sim_server import server
from src.client import SimClient, SimError


class ToolIntegration(unittest.TestCase):
    def test_http(self):
        with server() as url:
            client = SimClient(url)
            with client.connect(role='observer') as reader, client.connect() as writer:
                self.assertEqual(len(reader.function_tools()), 5)
                self.assertEqual(len(writer.function_tools()), 15)
                for item in reader.list_tools():
                    if item['access'] == 'write':
                        with self.assertRaises(SimError):
                            reader.call_tool(item['name'], item['example'])
                    else:
                        result = reader.call_tool(item['name'], item['example'])
                        self.assertEqual(result['structuredContent']['step'], 0)
                        if item['name'] == 'observe':
                            self.assertEqual(len(result['content']), 3)
                            for block in result['content'][1:]:
                                self.assertTrue(base64.b64decode(block['data']).startswith(b'\xff\xd8'))
                with self.assertRaises(SimError):
                    writer.call_tool('move_relative', dict(dx=.01,dy=.01,dz=0))
                self.assertEqual(writer.observe()['step'], 0)
                writer.call_tool('move_relative',dict(dx=0,dy=0,dz=-.005))
                writer.call_tool('set_gripper',{'opening':0})
                self.assertEqual(writer.observe()['step'],2)
                writer.call_tool('stop_motion',{})
                with client.connect() as other:
                    self.assertEqual(other.observe()['step'],2)
                    with self.assertRaises(SimError):
                        writer.call_tool('set_gripper',{'opening':1})
