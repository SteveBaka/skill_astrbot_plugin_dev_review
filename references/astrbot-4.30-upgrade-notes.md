# AstrBot 4.30 Upgrade Notes (Upgrading from 4.29.x)

**Skill baseline**: `astrbot_version: ">=4.30,<5"` (`contracts.SCAFFOLD_ASTRBOT_VERSION`).
Everything below is verified against tag **v4.30.0** (`b6dfe22b`).

> This file exists so a plugin author (or a codegen model) knows **what breaks when
> moving a plugin from 4.29 to 4.30**, and what they must tell users to do before
> upgrading a running instance. Official docs/source win on conflict.

Version range: `v4.29.3 → v4.30.0` = **252 commits** (50 feat / 136 fix / 13 perf).
There is an intermediate **v4.29.4** (2026-10-31). Release date of `v4.30.0` is
**2026-12-01**; the tag was *verified* on 2026-12-02. No `BREAKING CHANGE` marker appears in
any commit body — every breaking behaviour below was found in source and the changelog.

---

## 1. Non-negotiable: Python 3.12 at startup

`main.py` rejects older interpreters **before importing any application code**:

```python
if sys.version_info < (3, 12):  # noqa: UP036
    raise SystemExit("Please run this project with Python 3.12 or later.")
```

- The old `check_env()` floor (`>= 3.10`) was deleted (#11469).
- `pyproject.toml` already said `requires-python = ">=3.12"` in 4.29.3 — 4.30 is the first
  release where it is **actually enforced at launch**, so 4.29.x could still boot on 3.10/3.11.
- Practical consequence: declaring `astrbot_version: ">=4.30,<5"` implicitly requires the
  user's runtime to be 3.12+. Say so in the install notes.

## 2. Data migration — the upgrade is one-way

4.30 migrates conversation storage, Agents, session settings, tool/skill settings, and
button callbacks. **Downgrading is not a rollback**: conversations appear to vanish (the
rows are still there; re-installing 4.30 restores them). Back up `data/` and the config
before upgrading.

| Migration | PR | Content |
|---|---|---|
| `migra_conversation_events.py` | #10077 | conversation storage → event sourcing |
| `migra_token_usage.py` | #10077 | per-request token usage |
| `migra_webchat_session.py` | #10077 | WebChat sessions |
| `migra_agent_configs.py` | #11053 | subagent config, profile-scoped |
| `migra_session_overrides.py` | #11097 | session config overrides |
| `migra_config_bindings.py` | #11097 | config bindings |

`config_version` moves **5 → 6**.

**Plugin author impact**: if your plugin reads conversation/session storage directly
instead of through the public API, re-check it. Plugins that only use `context.*` and the
documented public modules are unaffected.

## 3. MCP tool names are now namespaced

Tools from MCP servers are renamed `mcp__<server>__<tool>` (#11408):

```python
prefix = f"mcp__{self.server_namespace(mcp_server_name)}__"
limit = 64 - len(prefix)
```

- `server_namespace()` keeps the server name when it is ASCII and ≤40 chars; otherwise it
  hashes it into a **stable six-letter** segment.
- The tool name is normalized to `[A-Za-z0-9_-]`; lossy renames or over-long names get a
  12-char sha256 suffix. Total length is capped at **64**.
- **Users must re-apply MCP tool permissions and enabled/disabled state after upgrading.**
  This is a user-facing migration step, not a plugin-code change.

### 3.1 What this means for THIS skill's MCP server

The skill is an MCP **server** (`FastMCP("skill-astrbot-plugin")` in `mcp/server.py`), while
AstrBot would be the **client**. The rename happens entirely on the client side, so it
applies only if someone mounts this skill's MCP server *inside* AstrBot.

Verified arithmetic against the 4.30 algorithm (`mcp_client.py:917-971`):

| Question | Answer |
| --- | --- |
| Do our tool names get truncated or hash-suffixed? | **No.** Longest exposed name is `ensure_plugin_dev_skill` (23 chars). With server name `skill-astrbot-plugin` the prefix is 27 chars (`mcp__` + 19 + `__`), leaving a 37-char budget: worst final name is **50 chars < 64** |
| Does any name need escaping? | **No.** All 41 exposed tools (35 runtime + 6 docs) match `[A-Za-z0-9_-]`, so the `tool_name != mcp_tool.name` branch never fires |
| Is any tool name ambiguous across servers? | **No.** The `mcp__<server>__` prefix disambiguates, which *removes* a former collision class |

### 3.2 Decision taken: strip `astrbot_` from the wire name

The `astrbot_` prefix dated from the era when names were exposed bare (4.29 and earlier),
purely to avoid colliding with the six docs tools. Under 4.30 the server segment already
namespaces everything, so it was redundant and consumed 8 of the 37 available characters.

**What changed**: every runtime tool now registers with an explicit short name via
`@mcp.tool(name="...")`, while the **Python function names keep their `astrbot_` prefix**:

| Layer | Before | After |
| --- | --- | --- |
| Python function | `def astrbot_plugin_list()` | `def astrbot_plugin_list()` (unchanged) |
| Exposed MCP name | `astrbot_plugin_list` | `plugin_list` |
| Mounted in AstrBot | `mcp__skill-astrbot-plugin__astrbot_plugin_list` (58) | `mcp__skill-astrbot-plugin__plugin_list` (38) |

This keeps grep-ability and internal call sites intact while shortening the wire name.
A new tool named longer than 37 chars under this server key would still trip the hash
suffix — keep new names short.

**Migration note for users**: any AstrBot MCP tool permission, allow-list, or
enabled/disabled entry is keyed by the final tool name, so the short names must be
re-granted once. This coincides with the mandatory 4.30 rename, so it is a single
re-configuration pass rather than two. Docs tools (`get_skill_info`, `list_docs`,
`get_doc`, `search_docs`, `validate_import`, `get_review_checklist`) never had the prefix
and are unaffected.

## 4. New filters — the "no new filters" era is over

`astrbot/core/star/register/star_handler.py` went **23 → 24** decorators; the filter module
directory went **8 → 10**:

| New surface | Module | Matches |
|---|---|---|
| `filter.ui_action` / `UIActionFilter` | `star/filter/ui_action.py` | plugin View actions (`UIInteraction`) |
| `filter.button_action` / `ButtonActionFilter` | `star/filter/button_action.py` | portable buttons (`ButtonInteraction`) |

Both take `(action_id: str | None = None)`; `None` matches every action of the plugin.

> `filter.ui_action` handles **view actions only**. Buttons keep using
> `filter.button_action`. Using one for the other is the most common 4.30 mistake.

`mcp/runtime/contracts.py` `FILTER_ATTR_KNOWN` now includes all four symbols; verify with:

```bash
./mcp/.venv/bin/python mcp/scripts/check_contract_drift.py   # must print "no drift"
```

## 5. Views became a multi-host system

See the full reference in `webui/plugin-views.md`. Summary of what's new in 4.30:

- `metadata.yaml` gains `views:` with a validated `ViewSpec` (`extra="forbid"`), where
  `target` selects one of `plugin_page` / `chat_message` / `chat_workbench` /
  `chat_workbench_with_launcher`.
- `event.view_result(data=..., name=..., text=..., title=...)` creates or updates cards.
- `window.AstrBotPluginView` bridge gains a capability matrix — `view.subscribe` /
  `view.action` for chat surfaces, `apiGet`/`apiPost`/SSE for pages, `chat.fill`/`chat.send`
  for resident workbench pages only.
- New components: `Button`, `ActionRow`, `ButtonInteraction`, `InteractiveView`,
  `ViewContext`, `UIInteraction`.
- Custom adapters opt in with `support_ui_interaction=True`.

`filter.ui_action` is **required** for card callbacks; a `plugin_page` must not declare
`actions` at all.

## 6. Public import paths moved (old ones still work)

`astrbot/api/agents.py` (new, 84 exports) and `astrbot/api/interactive_ui.py` (new) are the
intended entry points now. Official dev docs were rewritten to prefer them:

| Old (still importable) | New (4.30+) |
|---|---|
| `from astrbot.core.agent.tool import FunctionTool, ToolExecResult` | `from astrbot.api import FunctionTool, ToolExecResult` |
| `from astrbot.core.agent.run_context import ContextWrapper` | `from astrbot.api.agents import ContextWrapper` |
| `from astrbot.core.astr_agent_context import AstrAgentContext` | `from astrbot.api.agents import AstrAgentContext` |
| `from astrbot.core.utils.astrbot_path import get_astrbot_plugin_data_path` | `from astrbot.api.util import get_astrbot_plugin_data_path` |
| — | `from astrbot.api.interactive_ui import ViewResult, ViewSpec` |

The private paths all still exist in 4.30, so nothing breaks immediately. New code should
use the public paths; older cores need the private ones.

`astrbot/api/util/__init__.py` additionally gained `get_astrbot_data_path` and
`SessionFilter` in 4.30.

## 7. Bot reply language (new, not a replacement)

```python
await self.context.get_locale(event.unified_msg_origin)   # "zh-CN" | "en-US"
```

- Reads `platform_settings.locale` (default `zh-CN`, schema allows only `zh-CN` / `en-US`);
  unsupported/missing falls back to `zh-CN`.
- Resolves through profile routing and session overrides; with no `umo` it uses the active
  message's session, else the default profile.
- This is the **bot's reply language**, independent of the WebUI display language.

> **`get_locales()` does not exist.** The final `v4.30.0` release note writes the plural
> form in both Chinese and English — that is a documentation typo, already corrected in the
> `v4.30.0-beta.2` changelog to `Context.get_locale(...)` (#11355). The method is singular
> `get_locale`.
> Core's `astrbot/core/i18n.py` only holds ~16 built-in reply strings; plugin reply
> translations remain the plugin's own responsibility.

## 8. OpenAPI: 5 removed paths, 9 added (4.29.4 → 4.30.0), plus one documented gap

Published spec (`docs/public/openapi.json`) went **171 → 175** paths.

> **Spec coverage gap — `POST /api/v1/chat`.** It is implemented in
> `astrbot/dashboard/api/open_api.py` (`OpenApiChatRequest`, `chat` scope,
> `chat:admin` sensitive sub-scope) and served by the runtime, but it appears in
> **neither** the published spec **nor** the repo `openspec/openapi-v1.yaml`. That is the
> only API-key path that sends a new chat turn, so `chat_probe` must keep using it.
> Do not swap it for `/chat/threads/{thread_id}/messages` — that is the ChatUI
> **side-thread** entry (`ChatThreadCreateRequest` needs a `parent_message_id`) and
> rejects a plain session id with `Thread ... not found`.

`securitySchemes` unchanged (`ApiKeyAuth`, `BearerAuth`); `info.version` still `0.1.0`
(never use it as a core-version marker).

Removed (breaking):

| Removed | Replacement |
|---|---|
| `GET /api/v1/sessions` | `GET /api/v1/sessions/active-umos` |
| `PATCH /api/v1/sessions/provider` | folded into `GET /api/v1/sessions/overrides` |
| `PATCH /api/v1/sessions/service` | folded into `GET /api/v1/sessions/overrides` |
| `GET /api/v1/subagents/available-tools` | none |
| `GET,PUT /api/v1/subagents/config` | `POST /api/v1/agent-configs` (different shape) |

Added: `/agent-configs`, `/agent-configs/{config_id}`, `/agent-runtimes`,
`/chat/views/{view_id}` (+`/actions`, `/actions/{interaction_id}`),
`/chat/workbench/views` (+`/{plugin_name}/{view_name}`), `/sessions/overrides`.

> `sessions/active-umos` (since 4.28.0) and `sessions/senders` (**since 4.29.x**) already
> existed at the 4.29.4 baseline — do not list them as 4.30 additions.
> Measured against the older **4.28.1** Pages-era baseline (163 paths) the whole
> 4.28.1 → 4.30.0 delta is **−8 / +20**, because it also folds in the 4.29 surface
> (`plugins/views` routes, `files/upload/*`).

The skill snapshot is re-pinned to **4.30.0** (175 paths) and
`mcp/openapi_drift_baseline.json` is empty as a result — re-record an entry only when a
*newer* live spec drifts again.

## 9. Smaller plugin-facing changes

| Change | PR | Note |
|---|---|---|
| `metadata.yaml`: `category`, `links`, `contributors` | #11094 / #11495 | `links` + `contributors` land in `StarMetadata`; `category` is consumed by the market / plugin-detail service, not `StarMetadata` |
| `metadata.yaml`: `short_desc` fallback | — | cards fall back to `desc` |
| Config groups: `collapsed: true` | #11067 | outermost object cannot collapse |
| Plugin pages can read theme colors | #11046 | via `bridge.onContext` |
| SSE close notification to plugin pages | #10932 | avoids stale connection state |
| Views re-resolved on enable/disable | #11306 | fixes view state drift |
| Structured-only MCP tool results kept | #11433 | previously silently dropped |
| Skill/archive path traversal validation | #11399 | keep skill names and zip paths clean |
| `ctx.agent.run_turn()` | #10934…#11153 | programmatic Agent turns |
| Subagents → profile-scoped background tasks | #11053 | UI moved to Config → AI → Capabilities |
| Context compression truncates whole user turns | #11316 | tool calls/results preserved |
| Default tool-call prompt removed | #11152 | do not rely on core injecting it |

`run_turn` signature (`astrbot/core/agent_service.py`):

```python
async def run_turn(self, *, umo: str, input_message: Sequence[InputComponent],
                   send_to_user: bool = True,
                   source_event: AstrMessageEvent | None = None,
                   conversation_id: str | None = None,
                   metadata: dict[str, JsonValue] | None = None,
                   session_id: str | None = None) -> AgentRun
```

`session_id` is a **deprecated alias** for `conversation_id`; passing both with different
values raises `ValueError`.

## 10. Pre-4.30 history — kept only where it still shapes 4.30 behaviour

This skill targets 4.30+ only, so the 4.28-era notes file was folded away. The facts that
still matter are these; everything else about 4.25–4.28 is history with no bearing on code
you write today.

**Optional-endpoint degradation is still how the MCP behaves.** `openapi_caps.py` resolves
each optional capability in this order: live `openapi.json` of the running instance →
the shipped snapshot → the core version. A capability that the instance does not expose is
reported as `unsupported` / `openapi_unsupported` with `degraded=true` — treat it as an
environment fact, never as an agent bug, and fall back to the named tool. On 4.30+ every
plugin-lifecycle endpoint this skill uses is present, so degradation should not fire; if it
does, the instance is worth inspecting rather than working around.

**Scheme A install staleness (still live).** `install/upload` refreshes `metadata.version`
in the plugin list after a successful re-upload, so `install_path` does **not** report
`possible_stale_install` when the version changed. What still bites is the **failed list**:
a plugin that is only in `plugins/failed` blocks every later mutation with a generic
`插件操作失败`. Clear it with `plugin_failed_remove(confirm=true)` before re-uploading;
`force_refresh` does not clear failed-list-only entries.

**Two surfaces that never existed** — if you see either in old code or old blogs, it is
not something 4.30 renamed:

- `_page.json` — page metadata has always lived in `.astrbot-plugin/i18n/<locale>.json`;
- `context.get_locales()` (plural) — the API is `get_locale(...)`; the plural in the 4.30
  changelog is a typo.

## 11. Checklist for plugin authors

1. Pin `astrbot_version: ">=4.30,<5"` and state the Python 3.12 requirement.
2. If you ship `views/`, declare `views:` in `metadata.yaml`. A full mapping with an explicit
   `target` is recommended; a bare string entry (`- settings`) is also accepted since 4.30
   (`#11568`) and defaults to `target: plugin_page`.
3. Card callbacks → `@filter.ui_action`. Portable buttons → `@filter.button_action`. Never mix.
4. Never put `actions` on a `plugin_page`.
5. Always pass non-empty `text` when creating a card — that is the fallback for platforms
   without `support_ui_interaction`.
6. Move new imports to `astrbot.api` / `astrbot.api.agents` / `astrbot.api.util`.
7. Use `context.get_locale(...)` (singular) for reply language.
8. Tell users: back up before upgrading, MCP tool permissions reset, downgrade is not a rollback.
