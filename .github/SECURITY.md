# Security policy

Use EmbodiedSim on a trusted workstation and network. Control is loopback-only; the service also serves read-only JPEG snapshots on a private LAN address. Treat image links as private. See [Privacy](../docs/PRIVACY.md) for access and opt-out settings. The service is not designed for multi-tenant access.

MCP read-only mode prevents writes through that adapter only. A controller lease coordinates access; it is not user authentication. For restricted evaluations, isolate the client from unrestricted HTTP, shell, browser and file access. Permit only the required tools and snapshot retrieval.

Do not post sensitive findings in public issues or pull requests. If GitHub offers Security > Report a vulnerability, use that private form. Otherwise request a private contact channel from the maintainer without describing the issue publicly.

Include the version, operating system, affected component, impact and a sanitized example. Remove personal data, task IDs, tokens and unrelated logs. Never include authentication codes.
