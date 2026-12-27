"""从独立终端观察或控制已经启动的 EmbodiedSim。"""

import argparse
import json
import math
import time

from src.client import SimClient
from src.sim_config import DEFAULT_URL


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--url', default=DEFAULT_URL)
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('observe', help='只读查看当前世界')
    reset = commands.add_parser('reset', help='显式开始新回合')
    reset.add_argument('--seed', type=int, default=500)
    reset.add_argument('--jitter', type=float, default=.005)
    move = commands.add_parser('step', help='发送世界系米制增量与绝对夹爪开度')
    move.add_argument('action', type=float, nargs=4, metavar='VALUE')
    move.add_argument('--repeat', type=int, default=1)
    move.add_argument('--interval', type=float, default=.02)
    args = parser.parse_args()
    if args.command == 'step':
        if not 1 <= args.repeat <= 1000 or not all(map(math.isfinite, args.action)):
            parser.error('重复次数须为 1 到 1000，动作须为有限数值')
        if not math.isfinite(args.interval) or not 0 <= args.interval <= 10:
            parser.error('间隔须为 0 到 10 秒')
    role = 'observer' if args.command == 'observe' else 'controller'
    with SimClient(args.url).connect(role=role) as env:
        if args.command == 'observe':
            result = env.observe()
        elif args.command == 'reset':
            result, _ = env.reset(seed=args.seed, jitter=args.jitter)
        else:
            # 每次请求都是新的控制周期；等待只影响观看节奏，不推进物理时间。
            for i in range(args.repeat):
                if i:
                    time.sleep(args.interval)
                result, _, terminated, truncated, _ = env.step(args.action)
                if terminated or truncated:
                    break
        print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
