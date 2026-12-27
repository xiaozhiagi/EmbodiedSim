# EmbodiedSim

[English](README.md) | 简体中文 | [npm](https://www.npmjs.com/package/embodied-sim) | [MCP 接入指南](docs/MCP.md)

在本机用 MuJoCo 仿真 Panda 机械臂。你可以在浏览器里观察 Python、HTTP 或 MCP 客户端操作的同一个仿真世界。每个任务的物理状态、控制权和轨迹相互独立。

## 快速启动

安装 **Node.js 22 或更高版本** 后，在任意目录运行已发布的 npm 包，无需克隆源码或全局安装。

```sh
npx -y embodied-sim@latest
```

首次运行时，CLI 会用 uv 准备 Python 3.12 并联网下载依赖。启动后，在运行 EmbodiedSim 的电脑上用浏览器打开 **[http://127.0.0.1:20110/](http://127.0.0.1:20110/)**。如果 MCP 客户端已启动服务，可跳过上面的命令。

### 手动体验机械臂

无需配置 AI 客户端。页面默认显示英文，点击右上角的「中文」即可切换。

1. 在「仿真列表」点击「新建仿真」，输入任务名称，点击「创建」。
2. 进入控制台后点击「获取控制权」。把「移动步长」设为 5 毫米，点几次 `+X`，观察机械臂移动和 TCP X 读数变化。
3. 先点击「闭合夹爪」，再点击「张开夹爪」，观察腕部相机画面和夹爪开度。
4. 体验结束后点击「释放控制权」。如需保存只读存档，回到「仿真列表」，点击该任务的「完成」。

## MCP 快速接入

在可信的 MCP 客户端中添加以下本地 stdio 配置。连接时 CLI 会自动启动或复用仿真服务。`--allow-write` 允许智能体创建、删除任务和控制机械臂；如需只读，移除该参数。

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

重新连接后，让智能体调用 `simulation_list`。返回空列表也表示连接成功。

### 观看智能体操作

1. 启用写入后，先对智能体说：「创建一个名为『夹爪演示』的仿真任务，记住任务 ID，等我下一步指令。」
2. 打开 [http://127.0.0.1:20110/](http://127.0.0.1:20110/)，找到「夹爪演示」并点击「进入」。保持只读，不要点击「获取控制权」，让智能体操作机械臂。
3. 在同一对话中继续说：「在刚才的任务中，让夹爪闭合并保持 30 个控制周期，再张开 30 个控制周期。」此时可在控制台观察腕部相机画面和夹爪开度变化。

权限和调用示例详见 [MCP 接入指南](docs/MCP.md)，也可在[工具中心](http://127.0.0.1:20110/#tools)查看参数。

![Panda 仿真控制台](docs/console.png)

## 全局安装

如需直接使用 `embodied-sim` 命令，执行一次全局安装：

```sh
npm install -g embodied-sim@latest
embodied-sim start
```

在 `embodied-sim` 或 `npx -y embodied-sim@latest` 后追加子命令，省略时执行 `start`。开发者也可以在源码根目录运行 `node bin/embodied-sim.js start`。

| 命令 | 用途 |
| --- | --- |
| `setup` | 仅准备运行环境，不启动服务。 |
| `start`、`status`、`stop`、`restart` | 启动、查看状态、停止或重启本地服务。 |
| `doctor` | 检查运行环境、RGB 渲染和服务状态。 |
| `mcp` | 启动只读 stdio 适配器。仅对可信客户端使用 `mcp --allow-write`。 |

## 运行独立仿真

在[仿真列表](http://127.0.0.1:20110/#simulations)创建或查看任务。

![仿真列表](docs/simulations.png)

**停止或重启服务前，请先完成任务。** 只有已完成的任务会持久化。默认存档目录 `~/.embodied-sim/simulations` 保存最终图像、状态和当前回合的轨迹。删除任务也会删除对应存档。

## 用 Python 观察

保持服务运行，在源码根目录使用 `node bin/embodied-sim.js setup` 输出的 Python 解释器执行以下示例。它读取默认世界，不申请控制权。

```python
from src.client import SimClient

client = SimClient('http://127.0.0.1:20110')
with client.connect(role='observer') as env:
    result = env.call_tool('observe', {'cameras': ['overhead', 'wrist']})
    print(result['structuredContent'])
```

## 项目信息

[隐私说明](docs/PRIVACY.md) · [贡献指南](.github/CONTRIBUTING.md) · [安全政策](.github/SECURITY.md) · [第三方声明](docs/THIRD_PARTY_NOTICES.md)

[Apache-2.0 许可证](LICENSE)。第三方组件保留各自的许可证。
