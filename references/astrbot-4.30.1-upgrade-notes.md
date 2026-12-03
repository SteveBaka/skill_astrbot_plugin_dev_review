# AstrBot 4.30.1 — delta over 4.30.0

**Release**: `v4.30.1` (tag exists; no GitHub release object was published — read the tag).
**Skill baseline**: still `astrbot_version: ">=4.30,<5"`; 4.30.1 adds no new API surface.
Verified against the `v4.30.1` tag (spec, source, and the 18 commits over `v4.30.0`).

## 1. OpenAPI

Both specs are **unchanged in shape**:

| Spec | 4.30.0 | 4.30.1 |
|---|---|---|
| published (`docs/public/openapi.json`) | 175 paths | **175 paths** |
| repo (`openspec/openapi-v1.yaml`) | 250 paths | **250 paths** |

No path was added or removed, and no operation changed method or scope. The only
documentation-level changes are three plugin schemas:

- `GET /api/v1/plugins` now documents a typed response (was the generic `Ok` envelope):
  `data` is an array of **`InstalledPlugin`**.
- New schema **`InstalledPlugin`**: required `name`, `root_dir_name`, `activated`,
  `failed`; optional `error`. `failed` marks load failures so they stay visible and
  updatable in the dashboard (#11598).
- `PluginUrlInstallRequest` / `PluginRepositoryInstallRequest`:
  **`ignore_version_check` is deprecated** (still accepted, never honoured).

## 2. `astrbot_version` is now a hard install gate (#11585)

This is the only behaviour change that affects skill-generated plugins.

- The declared range is validated **before extraction and before installing
  dependencies**, for marketplace, GitHub and ZIP uploads alike.
- `ignore_version_check` no longer bypasses the check; the "force install" action is gone.
- Error messages now carry both the running version and the required range.

What the skill does about it:

- `contracts.SCAFFOLD_ASTRBOT_VERSION` stays `">=4.30,<5"` — it is already honest, so a
  plugin I generate still installs on any 4.30.x core.
- `plugin_install_path` pre-checks via `POST /api/v1/plugins/version-support/check`
  (`plugin` scope, no dashboard login) and returns `astrbot_version_unsupported`
  instead of uploading an archive the server will reject.
- The `ignore_version_check` argument is kept for call compatibility but is a **no-op**.
  Fix `metadata.yaml` instead of reaching for the flag.

> A plugin declaring the official teaching range `">=4.16,<5"` still installs — the floor
> is a *minimum*, not an exact match. Only ranges that exclude the running core fail.

### 2.1 Two gates, not one — do not conflate them

Verified against `master` on 2026-12-03:

| Gate | Where | Can it be skipped? |
|---|---|---|
| **Public install API** (OpenAPI `/plugins/install/*`, WebUI) | `dashboard/schemas.py` + `plugin_service.py` | **No.** The request field is `deprecated=True`: *"installation always checks AstrBot version requirements."* Market install has no such field at all and raises `PluginVersionUnsupportedError` |
| **Core install functions** | `star_manager.install_plugin_from_file(ignore_version_check=...)` | **Yes, internally.** The parameter still exists and skips the check; the public API never sets it to `True` |
| **Load** | `star_manager.load_plugin(ignore_version_check=...)` | **Yes, internally.** Same parameter, one layer later |

`plugin-new.md` still claims the WebUI offers *"Ignore Warning and Install"*. That sentence does
not match the public install path on `master` — the flag survives only inside core. Treat it as
stale documentation, and satisfy the range in `metadata.yaml` rather than hunting for a bypass.

One real caveat: the GitHub **archive/repo** install path only validates when it can read the
metadata first (`plugin_service.py`, `transport == "archive"`); if the fetch fails it installs
and lets the **load** gate decide. Either way an excluded range ends in a blocked plugin.

For authors this is simple: **never write a range that excludes the core you target.** The
skill floor `">=4.30,<5"` already satisfies every 4.30.x release.

## 3. JWT / dashboard login — deliberately not used

A dashboard session JWT carries `scopes = ["*"]`, which is the only way to reach the
`system` / `tool` / `kb` scopes that API keys can never satisfy
(`ALL_OPEN_API_SCOPES` omits all three; see §4). The skill **does not** adopt JWT auth:

- it requires storing a dashboard **password or a 7-day account-level token**, far beyond
  an API key's blast radius;
- the same thing can be done manually in the dashboard, where the operator sees it.

Anything needing those scopes is a documented dashboard-manual step, not an MCP call.

## 4. Still true in 4.30.1: `system` / `tool` / `kb` are unreachable by API key

`astrbot/dashboard/services/auth_service.py` still defines:

```python
DEFAULT_OPEN_API_SCOPES = ("bot","provider","persona","im","config",
                           "chat","data","file","plugin","mcp","skill")
```

`auth.py` rejects any scope outside `ALL_OPEN_API_SCOPES` **before looking the key up**, so
the ~68 operations declared with `system` (45), `tool` (7) or `kb` (16) always return
`403 Insufficient API key scope` — regardless of what the key was granted. This is an
upstream spec/code mismatch, not a key misconfiguration. `GET /api/v1/api-keys` is also
gated behind `system`, so a key cannot even list its own scopes.

## 5. JWT verification tightened (#11582)

Not a breaking change, but it constrains any future token handling: JWTs carrying a
`token_type` claim are rejected by `require_scope()` / `require_dashboard_user()`, and the
`Authorization` scheme is now parsed case-insensitively (RFC 7235).

## 6. Checklist

1. Do not rely on `ignore_version_check`; the declared range must include the core.
2. Expect `GET /plugins` to return `InstalledPlugin[]` (read `failed`, not just `activated`).
3. Keep using API keys; take `system`/`tool`/`kb` work to the dashboard.
