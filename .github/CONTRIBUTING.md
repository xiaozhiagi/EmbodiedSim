# Contributing

Describe the problem, expected behavior and how to reproduce it. Include regression tests for behavior changes. Report sensitive issues through [private reporting](SECURITY.md).

Use Node.js 22+, Python 3.12 and OpenGL. From the repository root:

```sh
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements-dev.txt -c requirements.lock
.venv/bin/python -m pytest -q tests
node --test tests/*.test.js
npm pack --dry-run --ignore-scripts
```

On headless Linux use Xvfb and Mesa. Use temporary ports and synthetic simulations. Keep English and Chinese guides aligned, and MCP descriptions in English.

### Updating MCP tools

Update the [tool reference](../docs/MCP.md), both README files and the bilingual web tutorial together. Regenerate the embedded examples with `.venv/bin/python -m scripts.build_tool_reference` on a trusted private network with rendering enabled. This uses an isolated server, not your running tasks. Run `.venv/bin/python -m pytest -q tests/test_web_reference.py` to compare the docs and examples with MCP discovery. Keep HTTP compatibility aliases out of the MCP tables.

Only contribute work you have permission to share. Document the origins and terms of third-party resources. Review staged files and your Git author identity before committing. Do not include private logs, credentials, paths or user archives. See [Privacy](../docs/PRIVACY.md).
