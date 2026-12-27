# Privacy and local data

The console and control API listen on `127.0.0.1:20110`. There is no per-user login. Task IDs select a world, not a security boundary. Use a trusted workstation and do not expose the port through a public proxy or tunnel.

## LAN snapshot links

The service also listens for JPEG requests on one private IPv4 interface, port 20110. Links disclose that IP to the client and anyone receiving its transcript. Anyone who knows a link and can reach the interface can fetch the image without login over unencrypted HTTP. Use only on trusted networks. Set `EMBODIED_SIM_MEDIA_HOST=off` **before starting the service** to disable this listener and select `mcp --image-mode inline` for compatible clients. Selecting inline alone does not stop a shared server's listener.

URL-mode snapshots are cached under `~/.embodied-sim/media` by default for up to 24 hours, subject to earlier size eviction or task deletion. Copies downloaded by clients have separate retention policies.

## Storage and deletion

The CLI stores environments, caches, logs, process information and finished simulations under `~/.embodied-sim` by default. `EMBODIED_SIM_HOME` changes this directory. The Python server also accepts `--history-dir`. Dependency managers can use other caches.

Active worlds live in memory. Finishing a task writes its name, ID, source, time, final camera frames, robot state and current episode trace to a local JSON file. The app does not encrypt archives. Disconnecting a client does not delete a task. Delete a finished task in Simulations to remove the server copy. Exports, logs and backups are separate. Clearing browser site data removes the language preference.

## Network and AI clients

MCP task summaries omit management links, creation metadata and internal session identifiers. This does not prevent a client with browser, shell or file access from using other interfaces. Task names and IDs are visible to other local clients. Keep sensitive details out of names.

Setup can contact npm, GitHub and Python distribution services. Simulation requires no hosted model. MCP clients can list task names and IDs and receive observations including images. Read-only mode limits writes, not disclosure. A client may retain transcripts or send tool results to an AI provider. Review its settings before connecting. Enable writes only for trusted clients. Use synthetic examples in public reports and remove identifiers and local paths. See [Security](../.github/SECURITY.md).
