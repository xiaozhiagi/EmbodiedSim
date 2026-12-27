"""Serve immutable JPEGs on one LAN interface, never the control API."""
import ipaddress
import logging
import os
import re
import socket
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread

from .media import MediaManager


LAN = tuple(map(ipaddress.ip_network, ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16')))


def media_host():
    host = os.environ.get('EMBODIED_SIM_MEDIA_HOST', '').strip()
    if host == 'off':
        return None
    if not host:
        # UDP connect asks the OS for a route. No packets are sent.
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(('192.0.2.1', 9))
            host = sock.getsockname()[0]
    address = ipaddress.IPv4Address(host)
    if not any(address in subnet for subnet in LAN):
        raise ValueError('Set EMBODIED_SIM_MEDIA_HOST to a local private IPv4 address')
    return str(address)


class MediaHandler(BaseHTTPRequestHandler):
    timeout = 3

    def log_message(self, *args):
        pass  # Do not log bearer URLs.

    def do_GET(self):
        host, port = self.server.server_address
        match = re.fullmatch(r'/api/media/([a-f0-9]{32})\.jpg', self.path)
        if not match or self.headers.get('Host') != f'{host}:{port}':
            self.send_error(404)
            return
        data = self.server.media.get(match[1])
        if data is None:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header('Content-Type', 'image/jpeg')
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'private, no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.end_headers()
        if self.command == 'GET':
            self.wfile.write(data)

    do_HEAD = do_GET


def start_media(stack, port, directory):
    try:
        host = media_host()
        if not host:
            return None
        listener = stack.enter_context(HTTPServer((host, port), MediaHandler))
    except (ValueError, OSError) as exc:
        logging.warning('LAN images unavailable: %s. Set EMBODIED_SIM_MEDIA_HOST or use inline mode.', exc)
        return None
    media = MediaManager(directory, f'http://{host}:{port}')
    stack.callback(media.close)
    listener.media = media
    thread = Thread(target=listener.serve_forever, name='jpeg-server', daemon=True)
    thread.start()
    stack.callback(thread.join)
    stack.callback(listener.shutdown)
    return media
