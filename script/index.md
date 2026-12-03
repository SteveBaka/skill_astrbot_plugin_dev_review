# Plugin Templates

This directory contains plugin scaffolding templates.

## astrbot-plugin-demo

A minimal AstrBot plugin template with:

- `main.py` — Star subclass with `@filter.command("helloworld")`, `initialize()` / `terminate()` hooks
- `metadata.yaml` — Plugin metadata, `astrbot_version: ">=4.30,<5"` (4.30.1 enforces it at install)
- `_conf_schema.json` — Configuration schema example
- `README.md` — Template README

The skill's own release automation lives in `.github/workflows/release.yml` at the
repository root, not inside this template.

## astrbot_plugin_mcp_logs_bridge

A working companion plugin (not a template) that exposes AstrBot's `LogBroker` over MCP
SSE so the skill can read logs through `logs_history` / `logs_tail` / `logs_search`.
Install it on the AstrBot host; see `mcp/SETUP.md` § log bridge.

Use this as a starting point when creating new plugins.

### Quick Start

```bash
cp -r script/astrbot-plugin-demo my_plugin
cd my_plugin
# Edit metadata.yaml, main.py, _conf_schema.json
```
