# OpenAPI local snapshot

| Field | Value |
|-------|--------|
| Live URL | https://docs.astrbot.app/openapi.json |
| UI | https://docs.astrbot.app/scalar.html |
| Last skill sync | 2026-12-02 (re-pinned to **4.30.0**; snapshot **175** paths = live **175**) |
| Paths in snapshot | **175** — byte-identical to the published v4.30.0 spec |
| `info.version` | `0.1.0` (pinned by upstream — **not** a core version marker) |
| Snapshot file | `AstrBot OpenAPI v1.json` (**tracked in git** — the load-bearing baseline) |
| Refresh | `./mcp/.venv/bin/python mcp/scripts/check_openapi_drift.py --update` |
| Accepted drift baseline | `mcp/openapi_drift_baseline.json` (**empty** — snapshot now tracks the current baseline core) |

> **Interpreter requirement**: the script uses `zip(..., strict=...)`, which needs
> **Python ≥3.10**. On a machine whose default `python3` is older (this Mac: 3.9.6)
> it aborts with a version message (`exit 3`); `--offline` aborts too. Use the 3.12
> venv interpreter (`./mcp/.venv/bin/python`) as shown above.

## v4.30.0 re-pin (2026-12-02) — snapshot moved 4.28.1 → 4.30.0, baseline emptied

The skill baseline core moved to **4.30.0**, so the snapshot is no longer pinned to 4.28.
`AstrBot OpenAPI v1.json` is now a byte-for-byte copy of `docs/public/openapi.json` at tag
`v4.30.0` (**175 paths**; `v4.30.0` and `master` are identical here). Because the snapshot
and live now agree, every previously accepted entry became STALE and
`openapi_drift_baseline.json` was **cleared**.

Delta absorbed into the snapshot, `v4.28.1 → v4.30.0`:

**Removed (5) — real deletions, not curation:**

| Removed | Replacement |
|---|---|
| `GET /api/v1/sessions` | `GET /api/v1/sessions/active-umos` |
| `PATCH /api/v1/sessions/provider` | folded into `/api/v1/sessions/overrides` |
| `PATCH /api/v1/sessions/service` | folded into `/api/v1/sessions/overrides` |
| `GET /api/v1/subagents/available-tools` | none |
| `GET,PUT /api/v1/subagents/config` | `POST /api/v1/agent-configs` (different payload) |

**Added (10):** `/agent-configs`, `/agent-configs/{config_id}`, `/agent-runtimes`,
`/chat/views/{view_id}`, `/chat/views/{view_id}/actions`,
`/chat/views/{view_id}/actions/{interaction_id}`, `/chat/workbench/views`,
`/chat/workbench/views/{plugin_name}/{view_name}`, `/sessions/overrides`, `/sessions/senders`.

Intermediate step: `v4.29.4` added only `/api/v1/sessions/senders`.

Unchanged: `components.securitySchemes` (`ApiKeyAuth`, `BearerAuth`), `openapi: 3.1.0`,
`info.version: 0.1.0`.

**Runtime impact: none.** `mcp/runtime` uses `/api/v1/chat/sessions*` and
`/api/v1/chat/threads/*`, so none of the removed paths are referenced.
One endpoint used by the runtime is **missing from the spec itself**: `POST /api/v1/chat`
lives in `open_api.py` (`OpenApiChatRequest`) but is in neither the published nor the repo
`openapi.json` — keep using it. The 4.28-era
`/files/upload/*` and view routes are inside the new snapshot, so they remain valid.
Verified: `check_openapi_drift.py --no-baseline` reports **no path/method drift**.

## v4.29.3 check (2026-10-24) — new paths, all `system`, none API-key usable

> Historical: this section describes the **4.28-pinned** snapshot era. The snapshot has
> since moved to 4.30.0; see the re-pin section above for the current state.

`openspec/openapi-v1.yaml` in the repo *did* change (3 commits touching it), adding four
paths — all `system` scope, so a developer API key cannot call them:

**No change needed to the snapshot or the accepted-drift baseline.** At the time of that
record the published spec `docs.astrbot.app/openapi.json` held **170 paths** and live drift
was exactly the 11 accepted entries (it now serves 175, matching the 4.30.0 snapshot).

`openspec/openapi-v1.yaml` in the repo *did* change (3 commits touching it), adding four
paths — all `system` scope, so a developer API key cannot call them:

| Path | Scope | Note |
|---|---|---|
| `GET /api/v1/logs/export` | `system` | **BearerAuth only — “Developer API keys are not accepted”**. Diagnostic bundle (logs, trace history, config, plugin status, env); `redact=true` by default |
| `GET /api/v1/trace/history` | `system` | persisted trace summaries (paging + query/errors filters) |
| `GET /api/v1/trace/{trace_id}` | `system` | trace spans/events; 404 when evicted |
| `GET /api/v1/trace/settings` | `system` | trace settings |

⚠️ `/logs/export` is **not** a replacement for the MCP log bridge: it requires a dashboard
admin session and explicitly rejects API keys. Log access for the skill still goes through
`astrbot_plugin_mcp_logs_bridge`.

### Published spec ≠ repo spec (important, affects how to read drift)

`repo (master / v4.30.0) = 250 paths`, `published = 175`, `snapshot = 175` (in sync at
4.30.0). The published document is a **curated subset**, not a lagging copy — it omits
whole areas: `system` (36 paths incl. api-keys, auth, backups, logs, trace, stats, updates,
cron) plus `kb` (11), `tool` (6), `chat` WS (2) and unauthenticated/dashboard-only routes
(15). So **never** conclude “we are 75 paths behind” from the repo file; compare against the
published URL, which is what `check_openapi_drift.py` does.

One repo-only plugin-facing route worth knowing (path-token auth, `-none-` scope, not in
the published subset):

`/api/v1/plugins/{plugin_id}/views/{view_name}/_t/{token}/{asset_path}` — the actual asset
route behind the `content_path` documented in `webui/plugin-views.md`.

## v4.29.1 check (2026-10-17) — no OpenAPI change

Range checked: `v4.29.0..dffe922` (the “bump version to 4.29.1” commit, PR #10602),
11 commits. **`openspec/` and `docs/en/dev/openapi-scopes.md` are untouched**, so the
163-path snapshot and the accepted-drift baseline need no update — the 4.29.1 release is
plugin-surface neutral on the REST side.

Plugin-author-relevant changes in that range (docs only, no API):

| Change | PR | Plugin impact |
|---|---|---|
| `labels` + **`subtitles`** documented as `_conf_schema.json` fields; both follow WebUI language via `.astrbot-plugin/i18n/<locale>.json` | #10601 | **Additive**: dropdown display text + per-option description. `options` stay stored values — translate `labels`, not `options`. Older cores ignore the keys |
| Skills fault isolation: one unreadable plugin directory no longer fails the whole agent request | #10591 | `skills/` shipping plugins: a broken sibling is skipped, not fatal; keep your own `SKILL.md` readable and valid |
| Web search providers: SerpApi (web/image/scholar/finance) + DeepSeek (search + page extraction) | #10599, #10601 | Do not hardcode provider tool names; availability stays profile-dependent |

Non-plugin: Windows workspace file access + Local permission modelling (#10584), session
isolation memory leak / ordering (#10581), Telegram hidden links (#10557), Discord
everyone mentions (#10563), Edge TTS User-Agent (#10588), mobile View popover (#10562).

## Accepted drift baseline (2026-10-16)

**Live verification (2026-10-16):** against a real AstrBot **4.29.0** deployment
(`openapi_capabilities`, `use_live=true`) the report came back
`openapi_source: "snapshot"` with `snapshot_path_count: 163` — i.e. that instance does
**not** serve `/openapi.json`, so `openapi_caps` resolved every capability from this
snapshot. Pinning the snapshot is therefore **load-bearing**, not cosmetic: on such a
deployment it is the only spec source the skill has. (The `--update` refresh still pulls
from `docs.astrbot.app`, never from the instance.)

The snapshot deliberately stays at the 4.28-era baseline so that **older cores +
newer skill** remains a supported combination. That makes the delta against live
permanent, which previously meant every run re-reported the same entries and buried
new drift. `mcp/openapi_drift_baseline.json` lists the known delta with a per-entry
PR reference and an old-core note; the script subtracts it and reports only new
drift (`--no-baseline` shows the raw delta, stale entries are flagged for pruning).

Recorded delta at live **4.29.0** (170 paths) vs snapshot **163** — 9 added,
2 removed, 0 method changes, **no runtime impact**:

- added `/api/v1/plugins/views`, `/api/v1/plugins/view`,
  `/api/v1/plugins/{plugin_id}/views`, `/api/v1/plugins/{plugin_id}/views/{view_name}`
  — plugin Pages→Views rename, tag renamed **Plugin Pages → Plugin Views**
  (#10307 / #10415); the page-named routes stay as **deprecated** aliases.
- added `/api/v1/files/upload/{init,chunk,complete,abort,status}` — **chat
  attachment** chunked upload (#10123), scope `file`; unrelated to plugin install.
- removed `/api/v1/plugins/page/assets` and
  `/api/v1/plugins/{plugin_id}/pages/{page_name}/assets/{asset_path}` — superseded by
  the path-token view asset route (#10415).

## v4.27.0 delta (2026-08-02)

- **Runtime-used routes: 18/18 present, methods & scopes unchanged** — no impact on the MCP control plane.
- `PUT /api/v1/plugins/{plugin_id}/log-level` (scope `plugin`) is **now in the public spec** — previously only in core source. Implementing a log-level MCP tool is now spec-backed.
- **New endpoints** (not used by runtime):
  - `/api/v1/plugins/install/git` — install/update from HTTP(S)/SSH/SCP Git repos (#9493)
  - `/api/v1/conversations*`, `/api/v1/sessions*`, `/api/v1/session-groups*` — group message history (#9465) / session management (#9499)
  - `/api/v1/chat/projects/{project_id}/workspace/file*` — project workspace files (#9505)
- **Removed**: `/api/v1/files/tokens/{id}` — not used by runtime.
- **Scope metadata**: plugin config endpoints (`/api/v1/plugins/{id}/config*`) are scope **`plugin`** (not `config`); `config` covers config-profiles; `provider` covers providers; `chat` covers WebChat. See `mcp/SETUP.md` API Key scopes.

## v4.27.2 check (2026-08-05)

Pure maintenance/fix patch (#9525/#9539/#9532/…). Live spec verified: **162 paths
identical to snapshot**, runtime-used routes + scopes unchanged → **no skill/MCP
update required**.

## v4.27.3 check (2026-08-13)

Feature/performance patch (async SharedPreferences #9582/#9584/#9649, cron
timezone #9579/#9581, plugin config default reset #9599, MCP tool-name sanitize
#9534, empty-config-schema #9619, …). Live spec verified: **162 paths identical
to snapshot**, runtime-used routes + scopes unchanged → **no MCP/OpenAPI update
required**. Doc-only notes added: KV storage async API reaffirmed, cron timezone.

## Runtime-used routes (28)

All present in the 163-path snapshot (chat / plugins / config-profiles / providers /
plugin-sources). See `check_openapi_drift.py` extraction from `mcp/runtime/*.py`.
