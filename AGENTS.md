# AGENTS.md — AstrBot Plugin Development Skill

This directory is a **complete skill system** for AstrBot plugin development with automated code review.

## How to Use

0. If `MAINTENANCE.local.md` exists in the repo root (gitignored, local only), read it
   first — it pins the AstrBot version this working copy currently targets and the
   release anchors. It never ships, so nothing it says is a public commitment.
1. Read `SKILL.md` — Mandatory Rules, Workflow, Token Efficiency Guide, File Map
2. Follow the workflow steps in order
3. **Gates (do not skip)**:
   - Before scaffold: confirm plugin name `astrbot_plugin_*` + author with the user
   - **Pre-code**: official Always-Read + `main-file-checklist` §1 + FIX-00/02 + **one** type example — do not invent astrbot imports/handlers from memory (`SKILL.md` Step 0.5)
   - **On-demand reads only**: never load the whole skill tree; Tier caps in `SKILL.md` Token Efficiency Guide; review opens FIX sections that fired only
   - High-risk ops (`git commit` / `git push` / force / large rewrite of working code): wait for explicit user OK
   - **Plugin uninstall**: ask keep config? keep data? Unanswered → **keep both**. Never delete config/data without explicit user OK (`mcp/runtime/tools_lifecycle.py`, `SKILL.md` Uninstall data safety)
   - **Local install/update**: Scheme A — `plugin_install_path` (…); stale same-version → bump version or `force_refresh` keep config/data. See `SKILL.md` + `mcp/SETUP.md`
   - **Dashboard before smoke**: after new plugin or new `_conf_schema` / profile `plugin_set` / tool toggles — **remind user to configure in AstrBot Dashboard**, then smoke only after they confirm (or explicitly override)
   - **WebChat test profile**: `plugin_dev_skill` … fixed session `mcp-smoke-<owner>`. **Owner: prefer the operator's real (admin) Dashboard username** so sessions appear in their own WebChat and stay manually manageable — requires the key to hold the sensitive sub-scope `chat:admin` (else core rejects the admin id; probe reports `admin_username_needs_chat_admin`). A plain non-admin username needs no extra scope but leaves sessions invisible in their WebChat. **Closed cleanup loop** — `smoke_suite` auto-cleans by default (`auto_cleanup=true`), removing this run's session *and* draining older `mcp-smoke-*` leftovers for the owner; no system log tail
   - **chat_probe message**: always use the **plugin's own command**; `/plugin_help` to discover when unsure; never hardcode `/ttsinfo` (mimo_tts only)
   - **Staging → install (no hand-copy)**: `scaffold_plugin` output_dir is staging only (default `ASTRBOT_DEV_WORKSPACE` / `~/.astrbot_skill_workspace`, never cwd). Upload via `install_path`; installed path is always `<data>/plugins/<root_dir_name>/`. Never tell the user to copy files into `/AstrBot/<name>/`. Deliver full files (incl. `_conf_schema.json` when the plugin uses `config`) via `extra_files_json`, else `config_set` 400s "没有注册配置"
   - **Install failure order**: check `plugin_failed` first. Plugin only in failed list + generic `插件操作失败` → **stale failed record** blocks all mutations — remove it with `plugin_failed_remove(confirm=true)` (or `install_path(clear_failed=true)`), then re-upload. `force_refresh` does NOT clear failed-list-only entries. Adapter "未通过 Star 注册" → missing `Star` subclass (FIX-30, dual registration).
   - **WebChat session cleanup**: webchat-only + confirms; two endpoints with different gates — `DELETE /chat/sessions/{session_id}` is `creator`-gated (API key loses), `DELETE /conversations/{cid}` is `data`-scope without a creator check; only `mcp-smoke-*` ids ever reach the latter. Deletion needs mutations (auto-cleanup then reports `skipped=mutations_disabled`)
   - **Privacy**: do not auto-read plugin/AstrBot configs unless user names the keys; post-install = Dashboard hints only
   - After first code output: **Phase A** review (prefer `review_path` + targeted FIX reads)
   - After feature-complete or user audit: **Phase B** full-tree review
 4. Use `review/` files for code review — **on demand**, not wholesale

## Quick Reference

| Task | Read |
|------|------|
| Create a plugin | `plugin-development-workflow.md` |
| **4.30 upgrade / breaking changes** | `references/astrbot-4.30-upgrade-notes.md` + `references/astrbot-4.30.1-upgrade-notes.md` |
| Pick plugin type | `plugin-types/README.md` |
| Check import paths | `review/main-file-checklist.md` §1 |
| Review code | `review/review-workflow.md` |
| Fix issues | `review/auto-fix-guide.md` |
| LLM tools | `agent/tools.md` |
| Cron jobs | `agent/cron.md` |
| **WebUI views (4.30+)** | `webui/plugin-views.md` |
| Legacy Pages → Views migration card | `webui/plugin-pages.md` |
| Platform adapter | `platform_adapters/adapter_interface.md` |

## Official AstrBot Docs (authority)

**Always fetch** (before code generation / review):

- `https://raw.githubusercontent.com/AstrBotDevs/AstrBot/master/docs/en/dev/star/plugin-new.md`
- `https://raw.githubusercontent.com/AstrBotDevs/AstrBot/master/docs/en/dev/star/guides/simple.md`
- `https://raw.githubusercontent.com/AstrBotDevs/AstrBot/master/docs/en/dev/star/guides/listen-message-event.md`

**By type**: other files under `docs/en/dev/star/guides/` (ai, plugin-config, plugin-pages, storage, session-control, …)

**Publish / market** (authoritative for shipping):
- `https://docs.astrbot.app/dev/star/plugin-publish.html` (Cloud: `https://cloud.astrbot.app`)
- ZIP ≤16MB; clean package tree

**Adapters MUST**:
`https://github.com/AstrBotDevs/AstrBot/blob/master/docs/en/dev/plugin-platform-adapter.md`

**OpenAPI**: `https://docs.astrbot.app/openapi.json` (UI: `/scalar.html`); re-check after each core release via `mcp/scripts/check_openapi_drift.py`

**Do not use as authority**: `docs/en/dev/plugin.md` (legacy redirect only)

**Log reading**: AstrBot's public OpenAPI exposes **no** API-key-accessible log endpoint
(`/logs/history` + `/logs/live` need the dashboard-only `system` scope). To read AstrBot
logs, use the MCP log bridge: install **`astrbot_plugin_mcp_logs_bridge`
(`script/astrbot_plugin_mcp_logs_bridge/`)** on AstrBot (hosts an MCP SSE server that
reads the in-process `LogBroker`, same source as `/logs/history`). The skill MCP relay
tools `logs_history` / `logs_tail` / `logs_search` are
**registered ONLY when `ASTRBOT_LOG_MCP_URL` is explicitly set** on the MCP host
(`ASTRBOT_BASE_URL` alone does not enable them); set `ASTRBOT_LOG_MCP_TOKEN` on the MCP
host and the plugin's `auth_token` (or AstrBot env `ASTRBOT_LOG_MCP_TOKEN`) to the SAME
value for bidirectional `X-MCP-Token` auth. Full setup: `mcp/SETUP.md` § log bridge.

**Target core for current notes**: **≥4.30.0** — validated against the `v4.30.0` tag surface (and smoke-tested on production **4.30.0 / 4.30.1 / 4.30.2**; pre-4.30 cores are out of scope). **Skill-generated plugin `astrbot_version` default: `">=4.30,<5"`** (`contracts.SCAFFOLD_ASTRBOT_VERSION`) — metadata is a hard load gate matching skill contracts (Views targets, `ui_action`/`button_action`, public `astrbot.api.agents`). **4.30 hard-requires Python ≥3.12 at startup** (`main.py` exits before importing app code), so a `>=4.30` floor implicitly demands a 3.12+ runtime — state that in install notes. Official **teaching** examples may still show `">=4.16,<5"` (ecosystem floor); do not copy that into skill scaffolds unless the plugin stays on the ancient surface only. Prefer **public API paths** (`astrbot.api.*`, `astrbot.api.agents`, `astrbot.api.util`); official docs win on API semantics. **4.29/4.30 UI**: Agent Runner config lives on each **profile** (not a standalone provider page); logs/conversations under **Data & Logs**; subagents under **Config → AI → Capabilities**. **4.30.1 enforces the declared range at install time** (#11585): the archive is checked before extraction and `ignore_version_check` is a deprecated no-op. Per-version delta: `references/astrbot-4.30-upgrade-notes.md` and `references/astrbot-4.30.1-upgrade-notes.md`.

**OpenAPI — the snapshot tracks `4.30.0`.** `AstrBot OpenAPI v1.json` is byte-identical to the v4.30.0 published spec (**175 paths**) and ships in git; `mcp/openapi_drift_baseline.json` is therefore **empty**. The 4.28.1 → 4.30.0 delta is already inside the snapshot: **−8 / +20** paths (163 → 175,
folding in the whole 4.29 surface), listed in `mcp/OPENAPI-SYNC.md`. Re-record a baseline
entry only when a *newer* live spec drifts again. Reference the table below before claiming
an endpoint exists:

| Area | `≤4.28.1` | **`4.29.0 – 4.29.4`** | **`4.30.0+`** |
|------|-----------|----------------------|---------------|
| Plugin view endpoints | `/plugins/page(s)`, `/plugins/{id}/pages` | `/plugins/view(s)`, `/plugins/{id}/views` (+ page routes as deprecated aliases) | unchanged, **plus** `/chat/views/{view_id}` (+`/actions`, `/actions/{interaction_id}`), `/chat/workbench/views` |
| Page/view assets | `/plugins/page/assets`, `/plugins/{id}/pages/{name}/assets/{path}` | **removed** → path token `/views/<view>/_t/<token>/` (PR #10415) | unchanged |
| View asset serving | server rewrites URLs + `asset_token` query | **content served as-is**, token in path; legacy `?asset_token=` gone | unchanged |
| Session admin | `GET /sessions`, `PATCH /sessions/{provider,service}` | unchanged | **removed** → `/sessions/active-umos`, `/sessions/overrides`, `/sessions/senders` |
| Subagents | `/subagents/config`, `/subagents/available-tools` | unchanged | **removed** → `/agent-configs`, `/agent-configs/{config_id}`, `/agent-runtimes` |
| Chat file uploads | single-shot | `/files/upload/{init,chunk,complete,abort,status}` — scope `file`, **chat attachments only** (#10123) | unchanged |
| Plugin install | `POST /plugins/install/upload` = single `multipart/form-data` | **unchanged** — Scheme A `install_path` unaffected | unchanged |
| Runtime-used endpoints | 28 | 28, all present | **30, all present** → no MCP control-plane drift |

Skill pitfall notes (`review/auto-fix-guide.md`) are **secondary** to official docs.

## MCP Server (Optional)

If MCP is configured:

- **Docs tools (6)**: `get_skill_info`, `validate_import`, `get_review_checklist`, `search_docs`, `list_docs`, `get_doc`
- **Runtime tools (35, `astrbot_*`)**: P0–P3 as before, plus P2+ **`scaffold_plugin`** and **`review_path`**, P1 **`log_level_get/set`**, and **OpenAPI extras (degradable)**: `openapi_capabilities`, `plugin_install_url` / `install_git` / `plugin_update` / `plugin_changelog` / `validate_repo` — older cores return `openapi_unsupported` + fallback to **Scheme A `install_path`** (see `runtime/openapi_caps.py`)

**AstrBot 4.30 MCP naming** — if this skill's MCP server is mounted *inside* AstrBot, core
prefixes every tool as `mcp__<server>__<tool>` (64-char cap). Our longest name
(`ensure_plugin_dev_skill`, 31 chars) yields 58 chars under the default
`skill-astrbot-plugin` key, so **nothing is truncated or hash-suffixed — no rename is
required**. Keep the `astrbot_` prefix: stripping it would invalidate users' existing MCP
tool permissions a second time. Full analysis: `references/astrbot-4.30-upgrade-notes.md` §3.1.

**Recommended loop**: `scaffold_plugin` (or hand code after Step 0.5) → `review_path` → `plugin_install_path` → **user Dashboard** (enable / plugin_set / schema) → `smoke_suite` (only after user confirms)

**Error feedback (regression)**: set `ASTRBOT_ERROR_KB` to a gitignored store so install/smoke failures auto-record desensitized fingerprints; `mcp/scripts/error_kb.py report` reviews them, `propose` writes auto-fix-guide drafts **only after built-in validation** (dedupe + non-generic; rejected entries skipped). Details: `SKILL.md` Error feedback loop / `mcp/SETUP.md` §3.2.

Setup + authoritative tool rules: `mcp/SETUP.md`

## Language

- `SKILL.md`, review files, reference files: **English**
- `README.md`: **Chinese**
