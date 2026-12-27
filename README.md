# EmbodiedSim

English | [简体中文](docs/README_zh-CN.md) | [npm](https://www.npmjs.com/package/embodied-sim) | [MCP guide](docs/MCP.md)

Run a simulated Panda arm locally in MuJoCo. Watch the robot in a browser while a Python, HTTP or MCP client interacts with the same simulation. Each simulation has its own physics state, control lease and trajectory.

## Quick start

With **Node.js 22 or later**, run the published package from any directory. No source checkout or global installation is required.

```sh
npx -y embodied-sim@latest
```

The first run uses uv to prepare Python 3.12 and download dependencies. Open **[http://127.0.0.1:20110/](http://127.0.0.1:20110/)** in a browser on the machine running EmbodiedSim. If your MCP client has already started the service, skip the command above.

### Try it manually

No AI client is required.

1. In **Simulations**, click **New simulation**, enter a name and click **Create**.
2. In the console, click **Take control**. Set **Step size** to 5 mm and click **+X** a few times. Watch the arm and the TCP X reading change.
3. Try **Close gripper**, then **Open gripper**. Watch the wrist camera and gripper opening.
4. Click **Release control** when done. To save a read-only archive, return to **Simulations** and click **Finish** on that task.

## MCP quick start

Add this local stdio server to a trusted MCP client. The CLI starts or reuses the simulator automatically. `--allow-write` lets the agent create and delete tasks and control the arm. Remove it for read-only access.

```json
{
  "mcpServers": {
    "embodied-sim": {
      "command": "npx",
      "args": ["-y", "embodied-sim@latest", "mcp", "--allow-write"]
    }
  }
}
```

Reconnect and ask the agent to call `simulation_list`. An empty list is a valid response.

### Watch the agent work

1. With writes enabled, ask the agent: “Create a simulation named Gripper demo, remember its ID and wait for me.”
2. Open [http://127.0.0.1:20110/](http://127.0.0.1:20110/) and click **Open** next to **Gripper demo**. Stay in read-only mode so the agent can control the arm.
3. In the same conversation, ask: “In that simulation, close the gripper, hold it closed for 30 control cycles, then open it for 30 cycles.” Watch the wrist camera and gripper opening.

See the [MCP guide](docs/MCP.md) for permissions and examples, or explore the [tool catalog](http://127.0.0.1:20110/#tools).

![Panda simulation console](docs/console.png)

## Global installation

To use the shorter `embodied-sim` command, install the CLI once:

```sh
npm install -g embodied-sim@latest
embodied-sim start
```

Append a command to `embodied-sim` or `npx -y embodied-sim@latest`. Omitting the command runs `start`. To run from a source checkout, use `node bin/embodied-sim.js start` in the repository root.

| Command | Purpose |
| --- | --- |
| `setup` | Prepare the runtime without starting the service. |
| `start`, `status`, `stop`, `restart` | Manage the local service. |
| `doctor` | Check the runtime, RGB rendering and service availability. |
| `mcp` | Start the read-only stdio adapter. Use `mcp --allow-write` only for trusted clients. |

## Run a separate simulation

Create or watch tasks in [Simulations](http://127.0.0.1:20110/#simulations).

![Simulation list](docs/simulations.png)

**Finish tasks before stopping or restarting the service.** Only finished tasks persist. By default, `~/.embodied-sim/simulations` stores final images, state and the current episode's trajectory. Deleting a task removes its archive.

## Observe from Python

From the source root, use the Python executable printed by `node bin/embodied-sim.js setup` with the service running. This reads the default world without taking control.

```python
from src.client import SimClient

client = SimClient('http://127.0.0.1:20110')
with client.connect(role='observer') as env:
    result = env.call_tool('observe', {'cameras': ['overhead', 'wrist']})
    print(result['structuredContent'])
```

## Project information

[Privacy](docs/PRIVACY.md) · [Contributing](.github/CONTRIBUTING.md) · [Security](.github/SECURITY.md) · [Third-party notices](docs/THIRD_PARTY_NOTICES.md)

[Apache License 2.0](LICENSE). Third-party components retain their respective licenses.
