import json
import os
from pathlib import Path


_package = json.loads((Path(__file__).resolve().parents[1] / 'package.json').read_text(encoding='utf-8'))
VERSION = _package['version']
PORT = _package['embodiedSim']['port']
DEFAULT_URL = f'http://127.0.0.1:{PORT}'


def default_history_dir():
    home = os.environ.get('EMBODIED_SIM_HOME') or '~/.embodied-sim'
    return Path(home).expanduser() / 'simulations'
