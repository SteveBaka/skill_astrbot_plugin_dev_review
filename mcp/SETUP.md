# MCP Server Setup

## Authority

| Source | Role |
|--------|------|
| **This file (`mcp/SETUP.md`)** | MCP install & client config **source of truth** |
| `README.md` § MCP | Chinese quick start only; must match this file |
| Working client config | Runtime proof (e.g. `~/.config/kilo/kilo.jsonc`) |

**Required launch shape (all stdio clients):**

1. **Absolute** path to venv `python3`
2. **Absolute** path to `mcp/server.py` (do **not** use bare `server.py`)
3. **Absolute** `cwd` pointing at the `mcp/` directory

Why: some hosts (notably Kilo) spawn the process from the **workspace / project root** and resolve the script argument relative to that root, **not** relative to `cwd`. Relative `server.py` then becomes `<project>/server.py` (missing) → process exits → `MCP error -32000: Connection closed`.

## 1. Create venv and install dependencies

```bash
cd skill_astrbot_plugin_dev_review/mcp
python3 -m venv .venv
.venv/bin/pip install mcp pyyaml uvicorn starlette
```

> Requires Python 3.10+. If your system Python is older, use the Python from another 3.12 venv:
> ```bash
> /path/to/python3.12 -m venv .venv
> ```

## 2. Add to your MCP client config

Replace `/your/actual/path/skill_astrbot_plugin_dev_review` with the real absolute skill root.

> ### ⚠️ Do NOT keep the MCP venv on a cloud-synced drive
>
> `python`, `python3` and `python3.12` inside a venv are **symlinks**. Synology Drive,
> iCloud Drive and similar providers **silently drop or break symlinks**, after which
> the interpreter disappears and the MCP client fails with
> `Fatal Python error: init_import_site: Failed to import the site module`.
> This has already happened to this repo's `mcp/.venv` more than once.
>
> **Put the venv on a local path** and point `command[0]` at it:
>
> ```bash
> python3.12 -m venv ~/.local/share/skill-astrbot-mcp/venv
> ~/.local/share/skill-astrbot-mcp/venv/bin/python -m pip install -r mcp/requirements.txt
> ```
>
> Keep `server.py` wherever the repo lives — only the **interpreter** must be local.
> Cold-start on a cloud drive is also ~100x slower (287 tests: 0.8 s local vs 99 s synced).

### Kilo CLI / global (`~/.config/kilo/kilo.jsonc`)

`command` is a single array: `[python, server.py]`.

```json
{
  "mcp": {
    "skill-astrbot-plugin": {
      "type": "local",
      "command": [
        "/your/actual/path/skill_astrbot_plugin_dev_review/mcp/.venv/bin/python3",
        "/your/actual/path/skill_astrbot_plugin_dev_review/mcp/server.py"
      ],
      "cwd": "/your/actual/path/skill_astrbot_plugin_dev_review/mcp",
      "enabled": true
    }
  }
}
```

### Kilo / VS Code extension (`mcp_settings.json`)

Uses `command` + `args` (not a single array):

```json
{
  "mcpServers": {
    "skill-astrbot-plugin": {
      "command": "/your/actual/path/skill_astrbot_plugin_dev_review/mcp/.venv/bin/python3",
      "args": [
        "/your/actual/path/skill_astrbot_plugin_dev_review/mcp/server.py"
      ],
      "cwd": "/your/actual/path/skill_astrbot_plugin_dev_review/mcp",
      "disabled": false
    }
  }
}
```

Typical path:  
`~/Library/Application Support/Code/User/globalStorage/kilocode.kilo-code/settings/mcp_settings.json`  
(or the equivalent Cursor/globalStorage path for your editor).

### Other clients (Claude Desktop / Cursor / Windsurf)

Prefer the same **absolute python + absolute server.py + cwd**. Map fields to that client’s schema (`command`/`args` vs array). Do not rely on relative `server.py` + `cwd` alone unless you have verified that client resolves scripts against `cwd`.

Config file locations:

| Client | Path |
|--------|------|
| Kilo CLI | `~/.config/kilo/kilo.jsonc` |
| Kilo extension | `.../globalStorage/kilocode.kilo-code/settings/mcp_settings.json` |
| Claude Desktop | `~/Library/Application Support/Claude/claude_desktop_config.json` |
| Cursor | `~/.cursor/mcp.json` |
| Windsurf | `~/.codeium/windsurf/mcp_config.json` |
| VS Code user MCP | `~/.vscode/mcp.json` or Code `User/mcp.json` (may be separate from Kilo extension settings) |

## 3. Verify

Restart your MCP client (or Reload Window). You should see **6 docs tools** always, plus **runtime tools** when the server starts (runtime needs env for live calls):

| Tool | Description |
|------|-------------|
| `get_skill_info` | Get skill overview (categories, doc count, quick start) |
| `list_docs` | List all categories and documents |
| `get_doc(category, doc_name)` | Fetch a specific document |
| `search_docs(query)` | Search docs — multi-word queries use **token AND**; single token = substring; top-level `*.md` per category |
| `validate_import(symbol)` | Check if an AstrBot import path is correct |
| `get_review_checklist(file_type)` | Get review checklist (main/general/metadata/adapter) |
| `runtime_info` | **[P0]** Config + optional OpenAPI probe (no token leak) |
| `plugin_list` | **[P0]** GET `/api/v1/plugins` (read-only) |
| `plugin_failed` | **[P0]** GET `/api/v1/plugins/failed` (read-only) |
| `plugin_get` | **[P0]** GET `/api/v1/plugins/{plugin_id}` (read-only) |
| `plugin_config_get` | **[P1]** GET plugin config — **`redact=true` default**; `redact=false` **only** when about to `config_set` (not casual read/log/chat) |
| `plugin_config_schema` | **[P1]** GET plugin config schema (read) |
| `plugin_config_set` | **[P1]** PUT plugin config (**mutations**) |
| `plugin_set_enabled` | **[P1]** PATCH enable/disable (**mutations**) |
| `plugin_reload` | **[P1]** POST reload (+ failed endpoint) (**mutations**) |
| `plugin_log_level_get` | **[P1]** Read per-plugin log level (**read-only**, v4.27.0; returns only `log_level`, no config dump) |
| `plugin_log_level_set` | **[P1]** Set per-plugin log level (**mutations**, v4.27.0; DEBUG/INFO/WARNING/ERROR/CRITICAL or follow-global) |
| `plugin_uninstall` | **[P2]** DELETE uninstall (**mutations** + confirm; **default keep config/data**) |
| `plugin_pack_preview` | **[P2]** Dry-run local ZIP pack (gitignore; **no upload**) |
| `plugin_install_path` | **[P2]** Scheme A: pack → upload → enable → reload → failed (**mutations**; optional `force_refresh`) |
| `openapi_capabilities` | **[P2+]** Which newer OpenAPI plugin features this instance supports (read-only; snapshot + live best-effort + core version) |
| `plugin_install_url` | **[P2+]** Install from remote URL — **degrades** to `install_path` when core lacks endpoint |
| `plugin_install_git` | **[P2+]** Install from git remote — **degradable** |
| `plugin_update` | **[P2+]** Plugin update API — **degrades** to Scheme A when unsupported |
| `plugin_changelog` | **[P2+]** Changelog read — **degradable** |
| `plugin_validate_repo` | **[P2+]** Repo validate — **degradable** |
| `plugin_failed_remove` | **[P2]** Remove a failed-plugin record (`DELETE .../plugins/failed/{id}`, v4.27.0) — the only API that clears stale failed entries blocking all mutations (**mutations** + confirm; keep config/data by default) |
| `providers_brief` | **[P2.5]** Provider id/name list (no secrets) |
| `config_profiles_brief` | **[P2.5]** Profile names/ids only |
| `post_install_hints` | **[P2.5]** Dashboard checklist (no config reads) |
| `ensure_plugin_dev_skill` | **[P2.5]** Create `plugin_dev_skill` from default (**mutations** + confirms) |
| `chat_sessions_brief` | **[P3]** List WebChat sessions metadata (chat scope) |
| `chat_probe` | **[P3]** Opt-in SSE smoke via `POST /chat` (**confirm_probe**; fixed reusable smoke session) |
| `chat_sessions_cleanup` | **[P3]** Delete **webchat-only** sessions (**mutations** + confirm). Two-stage: `chat/sessions` (creator-gated) → `conversations/{cid}` (**`data`** scope) + re-list verify. Only `mcp-smoke-*` ids reach stage two. `smoke_suite` runs this automatically |
| `scaffold_plugin` | **[P2+]** Scaffold `command\|llm_tool\|session\|cron\|hook\|web\|agent\|adapter` from contracts; review error=0 invariant |
| `review_path` | **[P2+]** AST review `profile=plugin\|adapter` (FIX-mapped; contracts single source) |
| `smoke_suite` | **[P3+]** Composite smoke after **user** Dashboard config (enable / plugin_set / schema). `auto_cleanup=true` (default) drains smoke leftovers; needs mutations |
| `logs_history` | **[P1]** Recent AstrBot logs via MCP — relay to `astrbot_plugin_mcp_logs_bridge` SSE server (`limit`/`level`/`keyword`/`category` filters; needs `ASTRBOT_LOG_MCP_URL`) |
| `logs_tail` | **[P1]** Tail last N log lines via MCP relay (read-only) |
| `logs_search` | **[P1]** Keyword search over recent logs via MCP relay (read-only) |

CLI check (if `kilo` is installed):

```bash
kilo mcp list
```

Expect `skill-astrbot-plugin` **connected**. Server stderr may show `ListToolsRequest`.

## 3.1 Runtime env (optional — LAN AstrBot)

> **Docs MCP does not need these.** Empty `ASTRBOT_BASE_URL` ⇒ runtime tools return `not_configured`; docs tools stay healthy.

Configure on the **MCP host** (`env` next to the server entry in `kilo.jsonc` / `mcp_settings.json`), never commit secrets into this repo.

| Env | Required | Meaning |
|-----|----------|---------|
| `ASTRBOT_BASE_URL` | for runtime | e.g. `http://192.168.1.50:6185` (AstrBot on **another LAN device** — do not use that device's `localhost` from Kilo's machine) |
| `ASTRBOT_TOKEN` | if instance requires auth | Dashboard API key / token (sent as `X-API-Key` by default; scope set per table below) |
| `ASTRBOT_AUTH_MODE` | no | `api_key` (default) \| `bearer` \| `auto` |
| `ASTRBOT_HTTP_TIMEOUT` | no | seconds, default `15` (raise on slow NAS/VPN; upload/chat may need more) |
| `ASTRBOT_ALLOW_MUTATIONS` | no | default off; `true` enables reload / set_enabled / config_set / install / uninstall / ensure_plugin_dev_skill |
| `ASTRBOT_ALLOW_CHAT_PROBE` | no | default off; allows chat_probe without per-call `confirm_probe` |
| `ASTRBOT_CHAT_USERNAME` | for chat_probe | **smoke session owner.** Prefer the operator's real Dashboard (admin) username — sessions then show up in their own WebChat. Admin ids require the key to hold the sensitive sub-scope `chat:admin`; a plain non-admin username needs no extra scope but stays invisible in their WebChat. Also accepts this key's identity `api_key:<key_id>` (key-owned ⇒ session row deletable by the key) |
| `ASTRBOT_CHAT_CONFIG_NAME` | no | default `plugin_dev_skill` |
| `ASTRBOT_CHAT_SMOKE_SESSION_ID` | no | fixed smoke session id (default `mcp-smoke-<username>`) |
| `ASTRBOT_CHAT_SMOKE_DEADLINE` | no | overall cap for one chat probe in seconds (default `25`, kept under a typical MCP client window; `0` disables the client-window clamp) |
| `ASTRBOT_EXPECT_CORE` | no | expected core version, e.g. `4.30`. When set, `runtime_info` reports `core_version.satisfied`. **Best-effort only**: `/stats/version` requires the `system` scope, which this skill deliberately does not request, so a 403 leaves the result `unknown` rather than claiming a mismatch. The path is also **absent from the published OpenAPI** (`system` scope is not exposed there) while still existing at runtime — a missing entry is not evidence that the probe is gone |
| `ASTRBOT_STRICT_VERSION` | no | `true` marks a *confirmed* version mismatch as blocking. Because the probe usually 403s, do not rely on this as a hard gate — confirm the core version with the user (Dashboard → About) |
| `ASTRBOT_ERROR_KB` | no | error-fingerprint store path (gitignored); install/smoke failures auto-record desensitized fingerprints |
| `ASTRBOT_DEV_WORKSPACE` | no | scaffold staging dir (default `~/.astrbot_skill_workspace`; never cwd) |
| `ASTRBOT_LOG_MCP_URL` | **enables** `astrbot_logs_*` | SSE endpoint of `astrbot_plugin_mcp_logs_bridge`. **Feature is DISABLED (tools not registered) when unset**; set explicitly to enable, e.g. `http://<astrbot>:6185/api/v1/plugins/extensions/astrbot_plugin_mcp_logs_bridge/sse`. `ASTRBOT_BASE_URL` alone does NOT enable it |
| `ASTRBOT_LOG_MCP_TOKEN` | no | Shared bidirectional auth token; sent as `X-MCP-Token` to the plugin. Must equal the plugin's `auth_token` config (or the `ASTRBOT_LOG_MCP_TOKEN` env inside AstrBot). Prevents accidentally talking to the wrong bridge |

> **Env-gate vs key-scope**: `allow_chat_probe` / `chat_username_configured` in
> `runtime_info` are **MCP-host env gates**, not API-key scope indicators. A key
> lacking chat scope surfaces as `auth`/`chat_api_error` (403) in tool output.
> **`no_content` / `empty_response`** (SSE OK but zero output, even a plain LLM
> message) means the WebChat profile's **provider is not configured** — fix the
> provider in Dashboard, not the API key.

### API Key scopes (AstrBot ≥4.27.0, #9503)

AstrBot API keys use **scope** permissions (`Dashboard → 设置 → API Key → scopes`).
The OpenAPI `x-astrbot-scope` values (4.27.0) are:
`bot` · `chat` · `config` · `data` · `file` · `im` · `mcp` · `persona` · `plugin` · `provider` · `skill`.

**Recommended set for this MCP: `plugin` + `config` + `provider` + `chat`.**

| Scope | Covers in this skill | Tools |
|-------|----------------------|-------|
| **`plugin`** | plugin list/get/failed, enable/reload/uninstall, install/upload, **plugin config get/set/schema** (`/plugins/{id}/config*` is `plugin` scope, not `config`), log-level | `plugin_list/get/failed`, `set_enabled`, `reload`, `uninstall`, `install_path`, `pack_preview`, `config_get/set/schema`, `smoke_suite`(部分) |
| **`config`** | config **profiles** (global AstrBot config) | `config_profiles_brief`, `ensure_plugin_dev_skill` |
| **`provider`** | provider list (for `plugin_dev_skill` default_provider_id) | `providers_brief` |
| **`chat`** | WebChat sessions + probe | `chat_sessions_brief`, `chat_probe`, `chat_sessions_cleanup`, `smoke_suite` |

**Not needed**: `bot`, `im`, `data`, `file`, `mcp`, `persona`, `skill` (no endpoints we call use them).

**v4.27.0 changes to be aware of (#9503):**
- **`config` is no longer pre-selected** when creating an API key — tick it explicitly if you use profile/config tools.
- New **sensitive sub-scopes** (shown only where relevant in the UI):
  - `config:edit_admin` — needed **only** to change admin config (e.g. `admins_id`). This skill does not, so **not required**.
  - `chat:admin` — needed **only** if a chat-scoped key must act as a **configured administrator** identity in chat (e.g. smoke-testing admin-only commands). Optional.
- Hardened boundaries: chat keys cannot read arbitrary server files or select dashboard-only custom workspaces; smoke on normal users is unaffected.

> Auth is additive across tools: P0 reads need `plugin`; P1 config needs `plugin`(+`config` for profiles); P2 install/uninstall need `plugin`; P3 chat needs `chat`. `ASTRBOT_ALLOW_MUTATIONS` gates *writes* on top of these scopes.

### Example `kilo.jsonc` fragment (paths absolute; env for LAN)

```jsonc
"skill-astrbot-plugin": {
  "type": "local",
  "command": [
    "/your/actual/path/skill_astrbot_plugin_dev_review/mcp/.venv/bin/python3",
    "/your/actual/path/skill_astrbot_plugin_dev_review/mcp/server.py"
  ],
  "cwd": "/your/actual/path/skill_astrbot_plugin_dev_review/mcp",
  "enabled": true,
  "env": {
    // 局域网 AstrBot 根地址（跨设备写主机 IP:端口）
    "ASTRBOT_BASE_URL": "http://192.168.x.x:6185",
    // Dashboard API Key（chat_probe 需含 chat 权限；勿提交仓库）
    "ASTRBOT_TOKEN": "your-api-key",
    // 鉴权方式：api_key（默认）| bearer | auto
    "ASTRBOT_AUTH_MODE": "api_key",
    // HTTP 超时秒数（上传/对话可调高）
    "ASTRBOT_HTTP_TIMEOUT": "20",
    // 允许写操作：reload/启停/配置/安装/卸载/建 plugin_dev_skill
    "ASTRBOT_ALLOW_MUTATIONS": "true",
    // 允许不经 confirm_probe 调 chat_probe（默认建议 false）
    "ASTRBOT_ALLOW_CHAT_PROBE": "false",
    // WebChat 发送者用户名（chat_probe）
    "ASTRBOT_CHAT_USERNAME": "your_webchat_user",
    // chat_probe 默认配置档案名
    "ASTRBOT_CHAT_CONFIG_NAME": "plugin_dev_skill"
  }
}
```

### Connectivity check order

1. Restart MCP client after env change.
2. Call `runtime_info` → expect `connection: "ok"` and `probe.summary.plugin_count`.
3. If `error_kind=connect|timeout`: fix IP/port/firewall/AstrBot process (LAN).
4. If `error_kind=auth`: set/fix `ASTRBOT_TOKEN` / try `bearer`.
5. Then `plugin_list` / `plugin_failed`.

### Plugin manage flow (P1)

```
list/get → config_get → (optional config_set) → set_enabled → reload → failed probe
```

| Result | Meaning |
|--------|---------|
| `mutations_disabled` | Gate closed; OpenAPI write **not** called. Set `ASTRBOT_ALLOW_MUTATIONS=true` + restart MCP. |
| reload `ok` + empty failed | Plugin reloaded cleanly |
| reload `ok` + still in failed | Load error — fix code, reload again |
| `http_status` 4xx/5xx | Auth/body/id wrong — see response `data` |

### Local install / update — Scheme A (recommended)

```
edit source on MCP host machine
  → plugin_pack_preview(path)   # optional
  → plugin_install_path(path)   # zip + upload + enable + reload + failed
```

**Install failure troubleshooting order (real-world lesson):**
1. `plugin_failed` first — decide strategy by WHERE the plugin is:
   - only in the **failed list** (not the normal list) → a stale failed record blocks
     all mutations (generic `插件操作失败`). **Stop retrying**; clean it in Dashboard/
     filesystem, then re-upload (`install_path` result reports `stale_failed`).
   - in the normal list but load error → fix code, bump version or re-upload.
2. Fix code → re-upload. If re-upload is **rejected quickly** (~200ms) while GET works
   → server-side worker issue, not network/code: verify upload actually landed
   (same-version re-upload may be stale; bump version or `force_refresh`).
3. `force_refresh` only re-installs plugins already in the **normal** list; it does
   **not** clear failed-list-only entries.

| Detail | Behavior |
|--------|----------|
| ZIP file name | From `metadata.yaml`: `{name}-{version}.zip` (fallback `{name}.zip`) |
| ZIP root folder | Prefers `metadata.name`; else directory basename |
| Required files | `metadata.yaml`, `main.py` |
| Excludes | Plugin/parent `.gitignore` + hard list (`.git`, `.venv`, `__pycache__`, `node_modules`, …) |
| API | `POST /api/v1/plugins/install/upload` multipart field `file` |
| Update loop (**primary**) | Re-run `install_path` after edits — **no uninstall** |
| Same-name conflict (**fallback**) | If upload conflicts with already-installed plugin: uninstall with `keep_config=true` + `keep_data=true` (never delete config/data by default), then `install_path` again |
| **Stale same-version** | `success=true` **≠** “source replaced”. Core may keep old files when `version` unchanged — behavior/component docstrings stay old |
| **Refresh options** | (1) Bump `metadata.yaml` `version` then `install_path`; (2) `install_path(..., force_refresh=true)` → uninstall **keep config+data** then upload (`refresh_mode=reinstall_keep_config_data`); (3) manual uninstall keep_* then install |
| **Default safety** | `force_refresh` default **false** — never silent uninstall. No confirm → no wipe of config/data |
| Gate | `ASTRBOT_ALLOW_MUTATIONS=true` |
| Timeout | Upload uses ≥60s or `ASTRBOT_HTTP_TIMEOUT` if higher |

**Result analysis:**

| Field | Meaning |
|-------|---------|
| `success=true` + `plugin_in_failed=false` | Load path OK — **not** proof that every local edit is on disk |
| `install_status` | `install_ok` \| `install_ok_version_bumped` \| `pack_changed_components_same` \| `possible_stale_install` |
| `install_fingerprint` | version before/after + component fingerprint compare |
| `stale_confidence` | `none` \| `low` \| `high` (only with `possible_stale_install`) |
| `agent_action` | Short contract for the agent (e.g. treat_as_success, smoke first) |
| `pack_main_py_sha256_16` | Fingerprint of `main.py` inside the uploaded ZIP |
| `last_pack_main_py_sha256_16` | Previous upload hash in this MCP session (if any) |
| `snapshot_before` / `snapshot_after` | Version + component fingerprint (type/name/command/description) |
| `warning=possible_stale_install` | Same version + identical component fingerprint; see `stale_confidence` |
| `refresh_mode` | `upload_only` (default) or `reinstall_keep_config_data` (when force_refresh ran) |
| `pack_failed` / `not_a_plugin` | Fix local path structure before retry |
| `same_name_conflict_suspected=true` | Fallback uninstall-keep-then-install (or `force_refresh`) only after primary re-upload fails |

**Agent contract (A+D + version evidence):**

| `install_status` | Action |
|------------------|--------|
| `install_ok_version_bumped` | Version changed after upload; components same → **success**. Do **not** force_refresh only because docstrings/commands are unchanged. Smoke only if handler internals must be proven. |
| `pack_changed_components_same` | Same version/components; pack hash ≠ last upload → prefer **smoke** over force_refresh |
| `possible_stale_install` + `stale_confidence=low` | Same version + same components; no pack-hash baseline → **smoke first**; bump/force_refresh only if behavior is old |
| `possible_stale_install` + `stale_confidence=high` | Same version + same components + **same pack hash** → package likely unchanged; bump `metadata.version` or `force_refresh=true` |
| `install_ok` | Continue |

**Agent rule:** After code changes, if smoke/behavior still looks old, do **not** only re-`install_path` blindly — read `install_status`/`stale_confidence`; bump version or `force_refresh=true` (still keeps config/data unless user explicitly asked to wipe).

### Dev profile `plugin_dev_skill` (P2.5)

```
providers_brief          # user picks provider_id
config_profiles_brief    # see if plugin_dev_skill exists
ensure_plugin_dev_skill(plugin_id, provider_id, confirm_create=true, exist_policy=...)
→ user: Dashboard WebChat → select plugin_dev_skill
```

| Rule | Behavior |
|------|----------|
| Base | Deep copy of **default** profile config (server-side) |
| Overrides | `plugin_set=[plugin_id(+extras)]`, `default_provider_id=user choice` |
| Output | **Never** returns full config body |
| Exists | User chooses `abort` / `recreate` (+ delete confirm) / `rename_old` |
| Chat smoke | **Not** done by this tool; MCP auto-chat only if user later allows |
| Privacy | No auto `plugin_config_get`; install only attaches Dashboard hints |
| `config_get` redact | **Default true.** `redact=false` **only** when immediately editing via `config_set`; never for browse/log/chat; do not commit raw secrets |

### Chat probe (P3) — opt-in smoke

```
# After user explicitly allows MCP smoke:
# message = plugin's OWN command. "/plugin_help" is a minimal discovery probe
# when you don't know which commands the plugin supports; never hardcode
# mimo_tts-only commands like "/ttsinfo" for other plugins.
chat_probe(
  message="/plugin_help",
  username="your_webchat_user",
  config_name="plugin_dev_skill",
  confirm_probe=true
)
```

| Rule | Behavior |
|------|----------|
| Gate | `confirm_probe=true` **or** env `ASTRBOT_ALLOW_CHAT_PROBE=true` |
| API key | Must include **chat** scope (else 403) |
| username | Required (`username` arg or `ASTRBOT_CHAT_USERNAME`) — this value becomes the session **creator** |
| config | Default `config_name=plugin_dev_skill` (or `ASTRBOT_CHAT_CONFIG_NAME` / `config_id`) |
| **message** | Fill the **plugin's actual command** (from `plugin_get` / `smoke_suite` components). Use `/plugin_help` to discover when unsure. Do **not** hardcode other plugins' commands (`/help` is Astrbot build-in command) |
| session | **Fixed reusable smoke session** (default `mcp-smoke-<username>`; override via `session_id` arg or `ASTRBOT_CHAT_SMOKE_SESSION_ID`); server auto-creates it, all probes land in one stable Dashboard WebChat entry |
| cleanup | Reported as `cleanup.mode`. A WebChat username ⇒ `manual` (an API key gets Permission denied on `chat/sessions`); `ASTRBOT_CHAT_USERNAME=api_key:<key_id>` ⇒ `auto`. Ownership is **verified** after the probe (one extra `GET /chat/sessions`). Independent of this mode, `auto_cleanup` (see below) still removes the **conversation** via the `data` scope |
| Response | SSE (`data: {...}`); tool returns truncated `plain_texts` / `records` |
| Timeout | Two separate limits. **Overall cap** = `min(timeout + 15s, ASTRBOT_CHAT_SMOKE_DEADLINE)` (default 25 s), enforced by streaming reads — without it an SSE body that keeps flowing never trips httpx's per-operation timeout and the sync read **blocks the whole MCP process**, so every other tool times out. The cap is deliberately smaller than a typical **MCP client window** (~30 s): a client-side `-32001` discards the parsed events, whereas a truncated result is still usable (`truncated: true`, `summary.ended: false`). Raise `ASTRBOT_CHAT_SMOKE_DEADLINE` if your client allows longer |
| Privacy | No transcript files; main test remains Dashboard WebChat |

Env extras: `ASTRBOT_ALLOW_CHAT_PROBE`, `ASTRBOT_CHAT_USERNAME`, `ASTRBOT_CHAT_CONFIG_NAME`, `ASTRBOT_CHAT_SMOKE_SESSION_ID`.

### Session cleanup (P3) — webchat-only, verified limits

`chat_sessions_cleanup` deletes WebChat sessions with a hard privacy gate: every id must verify as a **webchat-platform** session of the given username (other platforms → `scope_violation`, whole call refused). Requires `ASTRBOT_ALLOW_MUTATIONS=true` + `confirm_cleanup=true`, hard cap `max_delete`.

**Two different permission models — this is the key fact:**

| Endpoint | Scope | Gate |
|---|---|---|
| `DELETE /api/v1/chat/sessions/{session_id}` | `chat` | `session.creator == auth identity` — an API key **always** loses for username-owned sessions |
| `GET/DELETE /api/v1/conversations/{cid}` | `data` | **no creator check**; `user_id` is a request parameter |

So the chat session row can stay blocked while the **user-visible conversation is still
removable**. Verified live on 4.30.0: the conversation delete returns 200 and a follow-up
`GET` returns 400 (`对话不存在`), while the session row survives and stays visible in the
owner's WebChat list until they delete it there (`batch-delete` also refuses it with
`permission denied`). `chat_sessions_cleanup` therefore does:

1. `DELETE /chat/sessions/{session_id}` (works only for key-owned sessions);
2. if refused → `GET /conversations?platforms=webchat` to find the real **`cid`**
   (a conversation uuid — **not** the session id), then
   `DELETE /conversations/{cid}?user_id=<umo>`;
3. **re-list and verify** — this endpoint returns 200 for a non-existent `cid` too, so
   `res.ok` alone is not evidence (that mistake produced a false success once;
   `test_verification_catches_a_silent_no_op` pins it).

Result fields: `cleanup.mode` (`auto`/`manual`/`unknown`, from the probe),
`conversation_fallback` (what the `data`-scope step did), `session_row_retained`
(true when core kept the platform session row while the conversation is gone).

### Auto-cleanup — closed-loop smoke (default ON for `smoke_suite`)

Smoke runs create sessions; without a drain they accumulate invisibly (a `creator` the
Dashboard user filter can't see). So `smoke_suite(auto_cleanup=True)` and
`chat_probe(auto_cleanup=True)` call `cleanup_smoke_workspace()`, which:

| Step | What happens |
|---|---|
| 1 | collects this run's session id **plus** older `mcp-smoke-*` sessions of the owner (found by listing) |
| 2 | tries `DELETE /chat/sessions/{session_id}` (succeeds only for key-owned sessions) |
| 3 | falls back to `GET /conversations` → `DELETE /conversations/{cid}` for whatever survived |
| 4 | re-lists and verifies; reports `cleaned`, `stale_discovered`, `failures` |

Design rules worth keeping:

- **Once per run, not per case.** All cases share one fixed session; clearing between
  cases would rebuild it and break multi-turn context.
- **Every exit path cleans** — normal end, aborted case, disabled plugin, no cases.
  A crashed run is exactly when leftovers appear.
- **Deletion respects `ASTRBOT_ALLOW_MUTATIONS`.** Probing sends messages, but cleaning
  deletes; a read-only setup must not silently start deleting. When off, the report is
  `cleanup.skipped=mutations_disabled` with a hint, and the smoke verdict is unaffected.
- **Idempotent when already clean** — `attempted: false, cleaned: true`,
  "No smoke leftovers for this owner".
- `auto_cleanup=false` keeps the session for manual inspection.

**HARD SCOPE:** only `mcp-smoke-*` session ids ever reach the `data`-scope delete, even
though that endpoint could technically remove any conversation. Real conversations are
never touched.

Do **not** grant `system` scope to discover `key_id`: that is privilege escalation and
the skill never requests it. `key_id` is unnecessary for cleanup anyway.

### Uninstall safety (P2) — keep by default

OpenAPI body: `{ "delete_config": bool, "delete_data": bool }`.

| Rule | Behavior |
|------|----------|
| Ask user | Keep config? Keep persistent data? |
| No answer | **Keep both** (`keep_config=true`, `keep_data=true` → API `delete_*=false`) |
| Never silent wipe | `delete_config`/`delete_data` true only after explicit user OK |
| Tool gates | `confirm_uninstall=true` required for any uninstall; if deleting config/data, also `confirm_delete_config` / `confirm_delete_data` |
| Soft refuse | `error_kind=confirm_required` / `delete_*_confirm_required` → **API not called** |

Agent must not uninstall production plugins during routine tests; use a dedicated sandbox only with user permission.

### Scaffold (P2+) — contracts + review invariant

`scaffold_plugin(name, author, plugin_type=..., output_dir=...)`:

**Types:** `command` | `llm_tool` | `session` | `cron` | `hook` | `web` | `agent` | `adapter`

1. Validates name/author (adapter: id slug)  
2. Writes tree from **`runtime/contracts.py`**  
3. Review: Star → `profile=plugin` (+ FIX-03); **adapter** → `profile=adapter` (FIX-06)  
4. **Invariant:** fresh scaffold **0 review errors**

**adapter** = framework only (not WebChat-smokeable). Full adapter E2E when you provide a working adapter.

Confirm name/author first. Star: BUSINESS → review → install → **user Dashboard** → smoke.

### Static review (P2+) — codified FIX rules

`review_path(path, profile=plugin|adapter)` — **no AstrBot instance needed**. Import/FIX tables in `runtime/contracts.py`. Adapter profile adds FIX-06 / ADAPT-*. Findings link `review/auto-fix-guide.md`:

| Severity | Meaning | Examples |
|----------|---------|----------|
| error | breaks at import/load | FIX-00 wrong imports, FIX-04 sync requests, FIX-20 dataclass mutable defaults, FIX-21 unknown/non-existent filter attrs (`on_keyword` never existed), FIX-01 missing super().__init__, SYNTAX |
| warning | mandatory-rule violation | FIX-02 command arg policy (untyped/free-text extras; typed structured = info), FIX-17 missing docstring, FIX-26 namespace, FIX-27 StarTools context, FIX-39 data-root persistent files (LLM Guard), META-03/04 naming/PEP440, REQ-01 undeclared deps |
| info | hygiene | FIX-23 unused imports, FIX-22 config-injection hint |

Recommended order: `review_path` → fix errors → `plugin_install_path` → `smoke_suite`. Judgment-level review (architecture, logic) stays with the Phase A/B LLM workflow — this tool only automates the statically decidable subset.

### Smoke suite (P3+) — composite pipeline

**Dashboard-first gate (product rule):** After installing a **new** plugin, or after adding/changing **`_conf_schema.json`**, profile **`plugin_set`**, per-tool enable, or other UI-only settings, the agent must **remind the user** to configure them in **AstrBot Dashboard** (plugin config + WebChat profile such as `plugin_dev_skill`). Run `smoke_suite` / `chat_probe` **only after** the user confirms those settings (or explicitly asks to smoke without waiting). Do not silently mutate live `plugin_set` just to pass smoke.

`smoke_suite(plugin_id, confirm=true, username=...)` codifies the proven manual loop:

1. Plugin status check — not loaded → failed-list diagnosis with FIX links; disabled → enable hint
2. Case derivation from components: non-admin commands (info/help-like first), command groups, one hook probe, one llm_tool soft probe; `extra_messages="a||b"` appends custom cases; `max_cases` cap (default 8)
3. Sequential `chat_probe` runs into the ONE fixed smoke session
4. Post-run failed re-check — catches plugins that crash *during* the run
5. Aggregated verdict: `pass` / `soft_pass` (llm_tool declined) / `error` / `no_content`

Same gates as chat_probe: `confirm=true` (or `ASTRBOT_ALLOW_CHAT_PROBE`), chat-scoped key, username. Admin commands skipped unless `include_admin=true`.

**Not done yet:** ~~local log tail (P4)~~ → **done via MCP log bridge** (below).

**Result analysis (P0):** success only means OpenAPI control plane is reachable and auth works.  
**Result analysis (P1):** manage tools change live AstrBot state; use deliberately on LAN instances.  
**Result analysis (P2 uninstall):** soft refuse means safety gate worked; hard `ok` means plugin removed with the `kept` flags in the response.

### Log bridge (P1) — read AstrBot logs via MCP

The public OpenAPI has **no API-key-accessible log endpoint** (`/logs/history` and
`/logs/live` require the dashboard-only `system` scope). To read AstrBot runtime logs,
install the companion plugin **`astrbot_plugin_mcp_logs_bridge`** (source:
`script/astrbot_plugin_mcp_logs_bridge/`; `plugin_install_path`). It hosts an
MCP **SSE server inside the AstrBot process** that reads the shared in-process
`LogBroker` (same source as Dashboard `/logs/history` — last 500 entries with
`level`/`time`/`data`/`category`), falling back to the log file when file logging is on.

| Piece | Value |
|-------|-------|
| SSE endpoint | `http://<astrbot>:6185/api/v1/plugins/extensions/astrbot_plugin_mcp_logs_bridge/sse` (**plugin-owned route**: the spec only declares the wildcard proxy `/plugins/extensions/{plugin_path}`, so `/sse` and `/messages` will not appear in `openapi.json` — that is expected, not drift) |
| Message endpoint | same path with `/messages` (JSON-RPC POST) |
| Auth (AstrBot layer) | plugin-scope API key via `X-API-Key` header (both endpoints) |
| Auth (shared token, recommended) | `X-MCP-Token` must equal the plugin's `auth_token` (config) or `ASTRBOT_LOG_MCP_TOKEN` (env inside AstrBot) — **set it on both sides** to avoid accidentally talking to the wrong bridge |
| Relay tools | `logs_history` / `logs_tail` / `logs_search` |
| MCP-host env | `ASTRBOT_LOG_MCP_URL` (**required to enable**); `ASTRBOT_LOG_MCP_TOKEN` (optional shared token); `ASTRBOT_LOG_MCP_TIMEOUT` (default 15s) |

**Enablement gate (security):** the `astrbot_logs_*` relay tools are **NOT
registered** unless `ASTRBOT_LOG_MCP_URL` is explicitly set on the MCP host.
`ASTRBOT_BASE_URL` alone does NOT enable them. Unset URL ⇒ feature fully disabled
(no connection attempts); set it and restart the MCP server to enable.

Wiring:
1. Install the plugin on AstrBot (`plugin_install_path(path=.../astrbot_plugin_mcp_logs_bridge)`), enable it.
2. (Recommended) Set the same shared token on BOTH sides: plugin config `auth_token`
   (or AstrBot env `ASTRBOT_LOG_MCP_TOKEN`) AND MCP host env `ASTRBOT_LOG_MCP_TOKEN`.
3. MCP host: set `ASTRBOT_LOG_MCP_URL` (explicitly — not auto-derived), restart MCP.
4. Call `logs_history(limit=...)` / `logs_tail(...)` / `logs_search(keyword=...)`.

Result analysis:
- `error_kind=not_configured` → `ASTRBOT_LOG_MCP_URL` unset (feature off) — set it and restart MCP.
- `error_kind=mcp_call_error` → endpoint unreachable, plugin not enabled, key scope
  missing, **or `X-MCP-Token` mismatch** (host token ≠ plugin auth_token).
- HTTP 401 on `/sse` / `/messages` → shared token missing/wrong on the client side.

Privacy: tools return log text only (no configs/secrets); the relay is read-only; no
system-scope workaround is attempted (that scope is not grantable to API keys by design).

## 3.2 Maintenance (dev)

- **Docs index (`mcp/docs_index.json`)**: precomputed so the MCP server loads doc
  metadata in milliseconds. **Regenerate after adding/renaming skill `.md` files**:
  `cd mcp && .venv/bin/python3 -c "import json,sys; sys.path.insert(0,'.'); from server import discover_docs, SKILL_ROOT; json.dump(discover_docs(SKILL_ROOT), open('docs_index.json','w'), ensure_ascii=False, indent=2)"`
  (The server loads the index **eagerly at cold start**: JSON first (milliseconds);
  if the json is missing/unreadable it falls back to a live scan — that scan takes
  ~30s on cloud-synced volumes and now runs during startup, never inside a request
  window, so the failure surfaces at startup instead of timing out a tool call.)
- **Unit tests** (`mcp/tests/`, no AstrBot needed; env auto-cleared):
  `.venv/bin/pytest tests/` — covers zip_pack exclusions/naming, config gates,
  chat SSE/session policy, client auth/errors. Fixture plugin:
  `plugin-types/type2-session-waiter`.
- **OpenAPI drift check** (`mcp/scripts/check_openapi_drift.py`):
  live source `https://docs.astrbot.app/openapi.json` (the scalar.html data URL;
  `info.version` is pinned 0.1.0 — drift is by ETag/content, never version).
  `./mcp/.venv/bin/python mcp/scripts/check_openapi_drift.py` → exit 0 no **new**
  drift / 1 runtime endpoints affected (fix `mcp/runtime` first) / 2 new drift
  elsewhere only / 3 bad invocation (incl. Python < 3.10).
  Needs **Python >= 3.10** — use the venv interpreter, a bare `python3` on 3.9 aborts.
  `--update` refreshes the local snapshot (`AstrBot OpenAPI v1.json`, gitignored);
  `--offline` validates runtime paths against the snapshot without network;
  `--no-baseline` shows the raw delta. Known drift is recorded in
  `mcp/openapi_drift_baseline.json` (older-core compatibility) and is filtered out,
  so the exit code only reflects **new** drift.
  Run after each AstrBot release.
  **v4.26.8 note (2026-07-30):** 145 paths, no delta vs prior snapshot for
  runtime-used routes. Core also has `PUT /api/v1/plugins/{plugin_id}/log-level`
  (`plugin` scope, body `{"level": "DEBUG"|…|null}`) — **not yet listed** in
  public openapi.json; do not invent MCP tools against undocumented-only
  routes until the published spec includes them (or pin instance version).
  **v4.27.0 (2026-08-02):** snapshot refreshed → 162 paths; `log-level` now public;
  new `install/git`, `conversations*`, `sessions*`; removed `files/tokens/{id}`.
  **v4.27.2 (2026-08-05):** pure maintenance/fix patch — live spec still 162 paths,
  no API/scope changes; no skill update needed.
  **Skill validation refresh (2026-09-17, running core 4.27.4 then 4.28.1):**
  live spec **163** paths; on 4.28.1 `check_openapi_drift` reported **ETag 304 — no drift**
  vs the refreshed snapshot; runtime-used 21 endpoints unaffected. H1-B probe and
  plugin manage APIs (install/reload/log-level/chat_probe) re-verified on **4.28.1**.
  Next-core prep: keep following official `docs.astrbot.app/openapi.json` + public
  `astrbot.api.*` surfaces — do not hardcode Quart/core-only paths in new templates.
  Scaffold load floor is `">=4.30,<5"` (contracts verified against v4.30.0; implies Python >=3.12).
- **Error-fingerprint KB → auto-fix-guide** (`mcp/runtime/error_fingerprint.py` + `mcp/scripts/error_kb.py`):
  captures **desensitized** error shapes (paths/UUID/token/plugin-id/line numbers
  stripped) during regression/smoke; proposes new `auto-fix-guide.md` FIX entries
  for recurring unclassified errors.
  ```bash
  # opt-in: record install/smoke diagnoses automatically
  # ⚠️ Use an ABSOLUTE path or a temp dir OUTSIDE the plugin dir. A literal
  # "$PWD/..." (unexpanded) creates a "$PWD" folder inside the CWD — and if that
  # CWD is a plugin being packed, it pollutes the ZIP. zip_pack now hard-excludes
  # "$"-prefixed dirs, but still use an absolute path.
  export ASTRBOT_ERROR_KB="$(pwd)/.error_kb.json"   # gitignored; absolute
  # CLI (record one / report / propose new FIX entries)
  python3 scripts/error_kb.py --store /tmp/kb.json record --error "No module named 'x'" --rule FIX-00 --source plugin
  python3 scripts/error_kb.py --store /tmp/kb.json report
  python3 scripts/error_kb.py --store /tmp/kb.json propose --guide ../review/auto-fix-guide.md --min 2
  ```
  Recorded samples never contain secrets/paths.

  **If a literal `$PWD` dir still got created and you must delete it — NEVER run
  `rm -rf "$PWD"`** (the shell expands `$PWD` to the current working directory and
  deletes everything). Use an escaped form or `find`:
  ```bash
  rm -rf "\$PWD"                                    # literal "$PWD" name
  # or
  find <plugin_dir> -maxdepth 1 -name '$PWD' -exec rm -rf {} +
  ```
  See `review/auto-fix-guide.md` FIX-33.

  **Regression feedback loop (plugin-types + adapters):**
  1. `export ASTRBOT_ERROR_KB="$(pwd)/.error_kb.json"`  # absolute path
  2. Run `smoke_suite` / `install_path` on `plugin-types/type*` and the
     adapter under test; errors auto-record into the KB.
  3. `report` → review desensitized samples + counts + source plugins.
  4. `propose --min 2` → **only entries passing `validate_fix_entry` are printed
     as writable drafts** (exit 0); rejected ones (placeholder-only / too-generic /
     duplicate pattern/title / invalid regex) are listed as *skipped* and must
     **not** be appended to `auto-fix-guide.md` as-is (exit 1 when none pass).
  5. For accepted drafts: verify the root cause in a real traceback, add the FIX
     section to `review/auto-fix-guide.md`, and (optionally) fold the fingerprint
     regex into `failure_analysis._SIGNATURES` so it classifies automatically next run.

## 4. SSE Mode (optional)

For MCP clients that don't support stdio:

```bash
MCP_TRANSPORT=sse MCP_PORT=3000 .venv/bin/python3 server.py
```

Client URL: `http://localhost:3000/sse`.

> **推荐用法**：当本 Skill 以插件形式**上传并安装到 AstrBot 内**时，直接用 AstrBot 自带 MCP 客户端注册本服务器（stdio），无需 SSE——见下一节「在 AstrBot 内注册」。

## 4b. Register inside AstrBot (recommended)

AstrBot ships an **MCP client** (v3.5.0+): the WebUI lets you add an MCP server by
giving a `command` + `args` (+ optional `env`), and AstrBot spawns it as a local
stdio process. Because this Skill is **installed into AstrBot as a plugin**, its
`mcp/` folder is already on the same host — point the MCP client at the local
files instead of remote SSE.

**Assumed install path (Docker/source data dir):**

```
/AstrBot/data/skills/skill_astrbot_plugin_dev_review/
├── SKILL.md
└── mcp/
    ├── run.py        ← self-bootstrap launcher (recommended entry)
    ├── server.py
    └── ...
```

### 1) Zero-setup: register via `run.py` (recommended, no manual venv)

`mcp/run.py` is a **self-bootstrapping launcher**: the first time AstrBot spawns
it, it creates `.venv` + installs `requirements.txt` automatically (falling back
to the container's system Python if `venv` is unavailable), then execs
`server.py`. Later spawns skip straight to `server.py`.

AstrBot's MCP stdio allowlist already permits `python3` (and blocks `bash`/`sh`
and `-c`), so this is the sanctioned shape:

```json
{
  "command": "python3",
  "args": [
    "/AstrBot/data/skills/skill_astrbot_plugin_dev_review/mcp/run.py"
  ],
  "env": {
    "ASTRBOT_BASE_URL": "http://127.0.0.1:6185",
    "ASTRBOT_TOKEN": "your-dashboard-api-key",
    "ASTRBOT_AUTH_MODE": "api_key",
    "ASTRBOT_HTTP_TIMEOUT": "15",
    "ASTRBOT_ALLOW_MUTATIONS": "false",
    "ASTRBOT_ALLOW_CHAT_PROBE": "false",
    "ASTRBOT_CHAT_USERNAME": "your_webchat_user",
    "ASTRBOT_CHAT_CONFIG_NAME": "plugin_dev_skill"
  }
}
```

> First "test connection" may take 30–60 s while it builds the venv and installs
> deps; subsequent tests are instant. No `docker exec` needed.

### 1b) Manual venv (alternative, only if you prefer)

```bash
docker exec astrbot bash -c "cd /AstrBot/data/skills/skill_astrbot_plugin_dev_review/mcp && \
  python3 -m venv .venv && .venv/bin/pip install -r requirements.txt"
# then register with command = ".../.venv/bin/python3", args = [ ".../server.py" ]
```

> **`.venv` is gitignored** — a GitHub-downloaded skill zip will **not** contain it.
> The `run.py` launcher (step 1) handles this automatically; the manual path only
> matters if you skip the launcher.

### 2) Register the MCP server in AstrBot WebUI

`AstrBot 设置 → MCP` → add server using the **step 1 (run.py)** template above
(adjust the path to your actual install).

Because it runs **inside** AstrBot, `ASTRBOT_BASE_URL` points at the same
instance (`127.0.0.1:6185`), so runtime tools talk to AstrBot's own OpenAPI —
no LAN IP, no token over the network.

### 3) Notes & safety

- **`ASTRBOT_ALLOW_MUTATIONS`**: keep `false` unless you want the LLM chat to
  install/change/remove plugins through MCP — enable only after deciding that is
  acceptable (it is AstrBot controlling itself).
- **`ASTRBOT_TOKEN`**: must be an API key with the scopes you want (read-only
  tools need at least `plugin`; chat tools need `chat`). Create it in Dashboard
  `设置 → API Key`; it stays in the AstrBot UI config, not in the skill repo.
- **`ASTRBOT_CHAT_USERNAME`**: the owner used by `chat_probe`/`smoke_suite`, and it becomes
  the session `creator`. Three supported choices:

  | Owner value | Extra key scope | Session visibility | Session-row delete |
  |---|---|---|---|
  | **operator's real Dashboard (admin) username** — *preferred* | **`chat:admin`** (sensitive; also needs `chat`) | appears in **their own** WebChat | API key refused (creator gate); conversation still removable |
  | a plain non-admin username | none | **invisible** in their WebChat | refused; conversation still removable |
  | this key's identity `api_key:<key_id>` | none | not a human session | **key can delete it** |

  Why prefer the admin username: sessions land in the operator's own WebChat, so anything
  that slips past cleanup is still visible and manually removable — and the setup does not
  depend on a synthetic name a future core might start validating.
  Cost: the key must carry `chat:admin`, which lets it act as **any** configured admin id.
  Treat that as a deliberate privilege decision; if it is unacceptable, use a plain
  non-admin username and rely on the automatic conversation cleanup instead.
  Without `chat:admin`, core rejects admin ids and the probe returns
  `error_kind=admin_username_needs_chat_admin` (message: "username is reserved for an
  AstrBot administrator").

  Note the API-key identity is not discoverable through the chat API (`GET /chat/sessions`
  requires an explicit `username`, and `/api-keys` needs `system` scope which this skill
  deliberately does not request) — the operator supplies it once.
- Docs tools (6) work even without any env — register the server and the agent
  gets import/checklist/search help immediately.
- Do **not** commit `ASTRBOT_TOKEN` into the skill repo; it lives only in the
  AstrBot WebUI MCP config.

### Install-path rule (do not fabricate absolute paths)

- AstrBot installs **plugins** to `<data_dir>/plugins/<root_dir_name>/`
  (Docker: `/AstrBot/data/plugins/<root_dir_name>/`).
- AstrBot installs **skills** to `<data_dir>/skills/<name>/`
  (Docker: `/AstrBot/data/skills/<name>/`).
- The OpenAPI plugin list/get **only exposes `root_dir_name` (bare name), never
  absolute filesystem paths.** Agents must **not** claim a plugin lives at
  `/AstrBot/<name>/` or any other invented absolute path — the API cannot know
  it. If a real path is needed, ask the user to check the Dashboard or run
  `docker exec astrbot ls /AstrBot/data/plugins`.
- Wrong-looking answers (e.g. `/AstrBot/astrbot_plugin_x/`) are a
  **hallucination**, not data from the API.

### Scaffold → install loop (AstrBot-internal agent)

1. `scaffold_plugin` writes to a **staging** dir — default `ASTRBOT_DEV_WORKSPACE`
   or `~/.astrbot_skill_workspace`, **never cwd** (cwd inside AstrBot may be
   `/AstrBot`, which produced confusing paths like `/AstrBot/<name>/`).
2. Deliver the complete plugin in one call via `extra_files_json`
   (allowlist: `main.py` / `metadata.yaml` / `requirements.txt` /
   `_conf_schema.json` / `README.md`). If the plugin uses `config`, **include
   `_conf_schema.json`** or `plugin_config_set` returns
   `400 插件 … 没有注册配置`.
3. Upload: `plugin_install_path(path=<staging>/<name>)`. The installed
   location is always `<data>/plugins/<root_dir_name>/`; the staging path is
   irrelevant. Never ask the user to copy files into `/AstrBot/<name>/`.

## Troubleshooting

| Symptom | Fix |
|---------|-----|
| `MCP error -32000: Connection closed` | Almost always: process exited. Use **absolute** `server.py`. Check host logs for `can't open file '.../server.py'`. |
| `can't open file '.../server.py'` (under project root, not `mcp/`) | Relative script was resolved from workspace root; switch to absolute path to `mcp/server.py`. |
| `Executable not found: python3` | Use full absolute path to `.venv/bin/python3`. |
| `ModuleNotFoundError: mcp` | Use venv Python, not system Python; re-run step 1. |
| `No such file or directory: '.../.venv/bin/python3'` | `.venv` is gitignored and absent from a GitHub zip. Use the `run.py` launcher (auto-creates it), or create it manually (§4b step 1b). |
| Tools not appearing | Confirm `cwd` is the `mcp/` directory; restart client; confirm both paths exist. |
| Extension red / CLI green | Align **extension** `mcp_settings.json` to the same absolute python + absolute `server.py` as `kilo.jsonc`. |
