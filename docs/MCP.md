# Connect EmbodiedSim over MCP

[English README](../README.md) · [中文说明](../README.zh-CN.md) · [Privacy](PRIVACY.md) · [Security](../.github/SECURITY.md)

Use a local **stdio** client. The CLI starts or reuses the simulation service and launches the adapter. `http://127.0.0.1:20110` serves the browser and HTTP API, not an MCP endpoint. Reserve stdout for MCP messages.

[Source setup](#source-setup) · [Tool reference](#tool-reference) · [Action examples](#action-examples) · [Troubleshooting](#troubleshooting)

The adapter exposes **7 read-only tools or 22 with writes enabled**.

## Configure a trusted agent with npm

`--allow-write` lets the agent create simulations, control the simulated arm and delete its own tasks. Omit it for read-only access.

Use Node.js 22 or newer. Run `npx -y embodied-sim@latest setup` before connecting to avoid first-run downloads during client startup. If the service is already running, the [MCP page](http://127.0.0.1:20110/#mcp) can generate the configuration.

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

After [global installation](../README.md#global-installation), use `"command": "embodied-sim"` and `"args": ["mcp", "--allow-write"]`. Restart the MCP connection after changing the configuration.

## When is the web UI available?

Saving the configuration alone does not start a server. When the client launches the MCP command, the CLI prepares the runtime and starts or reuses the local background service. Some clients wait until the first tool call. Open [EmbodiedSim](http://127.0.0.1:20110/) on the same machine. No separate start command is required.

The background service normally stays up after the agent disconnects. It does not register for startup at boot. After a reboot or service shutdown, launch the MCP command again or run `npx -y embodied-sim@latest start`. Check with `npx -y embodied-sim@latest status`. Only finished simulations persist across server restarts.

## Verify access

Ask the agent: “Call `simulation_create` with the name `Gripper check`, then call `robot_state` with the returned `simulation_id`.” Connecting alone does not create a task.

For read-only access, remove `--allow-write` and reconnect. Call `simulation_list {}` to list tasks or `robot_state {}` to read the default world.

## Source setup

To run locally, use the service and adapter from the same checkout. In the client configuration above, replace the command and arguments with `"command": "node"` and `"args": ["/absolute/path/to/EmbodiedSim/bin/embodied-sim.js", "mcp", "--allow-write"]`, substituting your local path. Omit `--allow-write` for read-only access.

## Tool reference

Use `simulation_list {}` to find a task and `simulation_get` to check its status. Reading any existing simulation by `simulation_id` requires no lease, regardless of who created it. **With `--allow-write`, every call except `simulation_list` and `simulation_create` requires an ID**, including reads.

Examples use write-enabled arguments. Replace `TASK_ID` with the returned ID. Only **read** rows are available without `--allow-write`; `simulation_get` still needs an ID, while robot reads default to the default world. The [tool center](http://127.0.0.1:20110/#tools) shows full input schemas and example `structuredContent`. Clients may prefix names with `mcp__embodied-sim__`. These are independent examples, not a sequence to run blindly.

### Task management

| Tool | Access | Example arguments | Selected result fields |
| --- | --- | --- | --- |
| `simulation_list` | read | `{}` | `total`, `simulations` |
| `simulation_get` | read | `{"simulation_id":"TASK_ID"}` | `name`, `status`, `motion_active`, `control` |
| `simulation_create` | write | `{"name":"Grasping experiment"}` | `simulation_id`, `name`, `status`, `step` |
| `simulation_acquire_control` | write | `{"simulation_id":"TASK_ID"}` | `control_acquired` |
| `simulation_pause` | write | `{"simulation_id":"TASK_ID"}` | `name`, `status`, `motion_active` |
| `simulation_resume` | write | `{"simulation_id":"TASK_ID"}` | `name`, `status`, `motion_active` |
| `simulation_finish` | write | `{"simulation_id":"TASK_ID"}` | `name`, `status`, `motion_active` |
| `simulation_delete` | write | `{"confirm":true,"simulation_id":"TASK_ID"}` | `ok` |

### Perception and state

| Tool | Access | Example arguments | Selected result fields |
| --- | --- | --- | --- |
| `observe` | read | `{"cameras":["overhead","wrist"],"simulation_id":"TASK_ID"}` | `cameras`, `images` |
| `robot_state` | read | `{"simulation_id":"TASK_ID"}` | `tcp`, `gripper`, `unexpected_collision` |
| `camera_orbit` | read | `{"azimuth":150,"elevation":-28,"distance":1.15,"simulation_id":"TASK_ID"}` | `images` |
| `pixel_to_world` | read | `{"camera":"overhead","u":100,"v":183,"simulation_id":"TASK_ID"}` | `surface_xyz_m` |
| `get_robot_spec` | read | `{"simulation_id":"TASK_ID"}` | `spec` |

### Motion and control

| Tool | Access | Example arguments | Selected result fields |
| --- | --- | --- | --- |
| `move_relative` | write | `{"dx":0,"dy":0,"dz":-0.005,"simulation_id":"TASK_ID"}` | `applied_action` |
| `set_gripper` | write | `{"opening":1,"simulation_id":"TASK_ID"}` | `applied_action` |
| `execute_action_chunk` | write | `{"actions":[[0,0,-0.002,1],[0,0,-0.002,1]],"execution_horizon":1,"simulation_id":"TASK_ID"}` | `tcp`, `gripper`, `unexpected_collision`, `actions_received`, `actions_executed`, `actions_discarded`, `success`, `termination_reason`, `steps_executed`, `start_step`, `end_step`, `sim_time_advanced` |
| `move_to` | write | `{"x":0.55,"y":0,"z":0.48,"simulation_id":"TASK_ID"}` | `tcp`, `gripper`, `unexpected_collision`, `target_xyz`, `success`, `termination_reason`, `steps_executed`, `start_step`, `end_step`, `sim_time_advanced` |
| `wait_until_stable` | write | `{"max_steps":50,"simulation_id":"TASK_ID"}` | `tcp`, `gripper`, `unexpected_collision`, `success`, `termination_reason`, `steps_executed`, `start_step`, `end_step`, `sim_time_advanced` |
| `simulation_step` | write | `{"steps":5,"simulation_id":"TASK_ID"}` | `tcp`, `gripper`, `unexpected_collision`, `success`, `termination_reason`, `steps_executed`, `start_step`, `end_step`, `sim_time_advanced` |
| `execute_trajectory` | write | `{"actions":[{"type":"move_to","position":[0.55,0,0.48]}],"simulation_id":"TASK_ID"}` | `tcp`, `gripper`, `unexpected_collision`, `results`, `target_xyz`, `success`, `termination_reason`, `steps_executed`, `start_step`, `end_step`, `sim_time_advanced` |
| `cancel_motion` | write | `{"simulation_id":"TASK_ID"}` | `motion_cancelled` |
| `simulation_release_control` | write | `{"simulation_id":"TASK_ID"}` | `control_released` |

State-bearing calls also return `state`, `step`, `sim_time` and `episode_id`. Fields vary by execution mode. Finished archives support final `observe`, `robot_state` and `get_robot_spec` reads, not orbit rendering, depth projection or writes. Older archives may lack telemetry.

### Task summaries

Task summaries include IDs and progress but omit management links and internal session details.

`simulation_list` defaults to `limit=20` (range 1–100) and `offset=0`. The optional `status` filter accepts `active` (unfinished tasks), `idle`, `running`, `paused`, `error` or `finished`. The result contains `total` (matching task count before pagination) and `simulations` (the current page).

`simulation_get` returns a `control` object. `held_by_me` indicates whether this adapter holds the lease, `occupied` whether anyone holds it (including this adapter), and `can_acquire` whether this adapter can acquire control. Read-only adapters cannot acquire control. Treat missing or null values as unknown.

### JPEG links

`observe` and `camera_orbit` default to `--image-mode url`. Their tool arguments do not change. The result contains `images` in camera order, not Base64 text or MCP image blocks. For example, a single image entry might look like this:

```json
{"camera":"overhead","url":"http://192.168.1.20:20110/api/media/7f8a31c29bce4a71b305bd9f77d40680.jpg","width":320,"height":240,"mime_type":"image/jpeg"}
```

The host is selected from the server's default IPv4 route at startup, not from the HTTP request. On a multi-interface machine set `EMBODIED_SIM_MEDIA_HOST` to a private IPv4 address assigned to the desired interface before starting the service. Restart after a network change. No public IP lookup, loopback substitution or automatic Base64 fallback is used. Keep control traffic on localhost.

The agent must fetch the JPEG over HTTP and pass it as an image to its vision model. A text URL alone is not vision input. Private addresses generally cannot be fetched directly by cloud models. For clients supporting MCP image blocks, append `"--image-mode", "inline"` to the adapter arguments. SDK calls keep their inline default; pass `image_mode='url'` to `env.call_tool` to opt in.

Each URL identifies an immutable snapshot. Snapshots expire after 24 hours, or earlier on cache eviction (1 GiB) or task deletion. Missing images return 404. Anyone on the network with the link can read that snapshot. See [Privacy](PRIVACY.md).

### Continue an existing task

Replace `TASK_ID` with the selected ID. Stop after `observe` if you only want to inspect the task. To write, explicitly request control. If another controller holds the lease, the server refuses the request; it never forces a takeover. Wait for the lease to become available before retrying.

```text
simulation_get             {"simulation_id":"TASK_ID"}
observe                    {"simulation_id":"TASK_ID","cameras":["overhead"]}
simulation_acquire_control {"simulation_id":"TASK_ID"}
```

Acquiring control does not resume a paused task. If paused, call `simulation_resume {"simulation_id":"TASK_ID"}` before moving the arm or changing the gripper.

### Create a new task

Call `simulation_create` once per new task. Replace `TASK_ID` below with its `simulation_id`. The adapter automatically requests the lease on the first write for tasks it created.

```text
simulation_create {"name":"Gripper check"}
robot_state       {"simulation_id":"TASK_ID"}
set_gripper       {"simulation_id":"TASK_ID","opening":0.5}
observe           {"simulation_id":"TASK_ID","cameras":["wrist"]}
simulation_pause  {"simulation_id":"TASK_ID"}
simulation_resume {"simulation_id":"TASK_ID"}
simulation_finish {"simulation_id":"TASK_ID"}
```

`set_gripper` sets an absolute target from 0 (closed) to 1 (open) and by default advances one 20 ms cycle. The measured opening may not reach the target in one call. `move_relative` uses world coordinates in meters, with a maximum displacement of 0.01 m per call.

### Release control, finish or delete

- **Hand off a live task:** `simulation_release_control {"simulation_id":"TASK_ID"}` releases control. Before any further writes, including finish or delete, call `simulation_acquire_control` again, even for a task you created.
- **Keep an archive:** Call `simulation_finish` while holding the lease. Finished archives are read-only over MCP. Use the web UI to delete an archive.
- **Discard a live task:** Instead of finishing, call `simulation_delete {"simulation_id":"TASK_ID","confirm":true}` while holding the lease. Only confirm if you intend to remove the task.

Restarting the **adapter** leaves live tasks on the running service. Reattach by ID and explicitly acquire control before writing. Restarting the **simulation service** preserves only finished archives, so finish tasks you want to keep before shutting it down.

## Action examples

Replace `TASK_ID` and use the actual frame and coordinates for your task. Calls are shown as `tool_name arguments`.

### Read first

```text
get_robot_spec {"simulation_id":"TASK_ID"}
observe {"simulation_id":"TASK_ID","cameras":["overhead"]}
pixel_to_world {"simulation_id":"TASK_ID","camera":"overhead","episode_id":"EPISODE_ID","expected_step":0,"pixels":[[101,61],[169,182]]}
```

Copy `episode_id` and `step` from the same observation into `episode_id` and `expected_step`. Both are optional together. Pixels start at the upper left (`u` 0–319, `v` 0–239). Supply either `u,v` for `surface_xyz_m` or 1–64 `pixels` for ordered `points` with `valid` and `xyz`. These are visible surfaces, not object centers. For a different angle, `camera_orbit` needs azimuth −360…360°, elevation −89…89° and distance 0.3–3 m. Orbit images cannot be projected with this tool.

### Move and settle

```text
move_to {"simulation_id":"TASK_ID","x":0.55,"y":0,"z":0.48,"speed":0.2,"tolerance":0.002,"max_steps":100,"wait_until_stable":true}
set_gripper {"simulation_id":"TASK_ID","opening":0.5,"mode":"until_stable","max_steps":50}
execute_trajectory {"simulation_id":"TASK_ID","actions":[{"type":"move_to","position":[0.55,0,0.5]},{"type":"set_gripper","opening":1,"mode":"until_stable"}],"max_steps":200}
```

`move_to` preserves the gripper target. Its workspace in meters is X 0.25–0.75, Y −0.35–0.35, Z 0.01–0.65. Speed is 0.01–0.5 m/s (default 0.2), tolerance 0.0005–0.02 m (default 0.002). Disabling the stability check does not skip the position check. Compare `tcp.position` with `tcp.target_position` in `robot_state`.

`set_gripper` defaults to `step`. `until_contact` requires both fingers contacting the same body for at least three consecutive samples and a stable gripper. `until_stable` does not require contact. `wait_until_stable` waits for both TCP and gripper. These bounded primitives default to 100 steps; specify 1–250. A trajectory accepts 1–16 primitives and has a shared 250-step default and maximum. It stops at the first failure.

### Action chunks

```text
execute_action_chunk {"simulation_id":"TASK_ID","segments":[{"delta_per_step":[0,0,-0.001],"gripper":1,"steps":50}],"execution_horizon":25}
```

Use exactly one of `actions` (1–250 rows) or `segments` (1–32 segments, at most 250 rows after expansion). The example advances 25 cycles, or 0.5 simulated seconds, if uninterrupted. Without `execution_horizon`, the entire block is requested. A horizon cannot exceed the expanded length.

In Step mode, one `execute_action_chunk` call can submit a sequence of
`[dx, dy, dz, opening]` rows or compact `segments` (`delta_per_step`,
`gripper`, `steps`). Each row advances one 20 ms control cycle. Translation
is relative to the previous commanded waypoint in world-frame meters;
opening is an absolute ratio. No row may translate more than 10 mm.

For example, `{"simulation_id":"TASK_ID","actions":[[0,0,-0.002,1],[0,0,-0.002,1]],"execution_horizon":1}`
executes only the first row and discards the suffix. A policy can predict 50
rows and execute 25, but neither number is mandatory. Observe again before
planning the next chunk. The current mode does not advance between batches
and does not implement realtime policy inference or RTC.

`move_to` accepts an absolute TCP goal; `execute_trajectory` accepts explicit
`move_to` and `set_gripper` segments. `set_gripper` defaults to the legacy
single step; opt into `until_stable` or `until_contact` for a bounded wait.
`simulation_step` advances with fixed targets; `wait_until_stable` waits with
fixed targets. Inspect `success`, `steps_executed`, and `termination_reason`
for partial results. A failed batch does not roll back applied steps. Contact
is physical feedback, not a guarantee of a successful grasp.

`cancel_motion` can interrupt an in-flight batch when the client supports concurrent calls. The physics steps already recorded remain in the trajectory. `simulation_release_control` is for handing off the lease. `simulation_finish` archives the task; it does not score task success.

## Troubleshooting

| Symptom | What to do |
| --- | --- |
| Missing write tools | Enable `--allow-write` for a trusted client and reconnect MCP. |
| `control_occupied` | Observe without taking control. Wait for the current controller to release its lease. Do not create a replacement task. |
| `stale_frame` or `state_conflict` | Read a fresh observation and replan. Do not blindly replay a motion. |
| `success: false` | Inspect `steps_executed` and `termination_reason`. For `tracking_error`, `unexpected_collision`, `ik_failed` or `step_budget_exhausted`, inspect the measured state before planning the next move. |
| No JPEG URL | Check the private IPv4 interface and firewall. If necessary use `--image-mode inline` with a compatible client. |
| Startup timeout | Run `npx -y embodied-sim@latest doctor` or `node bin/embodied-sim.js doctor` for the selected installation. |
