# Legacy: Plugin Pages (`pages/`, AstrBot 4.25.3 – 4.28.x)

> ## Scope: this file is a migration card, not a build guide
>
> This skill targets **AstrBot ≥4.30 only** (`SKILL.md` § Compatibility). The `pages/`
> surface documented here was superseded by **Views** in 4.29 (PR #10307, `4b049d1e`) and
> reworked again in 4.30 into a four-`target` system. **Do not build new plugins from this
> file.** For anything you actually ship, read [`plugin-views.md`](./plugin-views.md).
>
> Keep this file only for two jobs: recognising 4.28-era plugin code during review, and
> producing a correct migration diff. Every recipe that used to live here (Bridge SDK,
> backend API registration, SSE, static resources, i18n) is documented in its 4.30 form in
> `plugin-views.md`; this file intentionally does not duplicate them, because a half-updated
> copy is worse than no copy.

## What changed, per version

| Core | Surface | What it means |
|---|---|---|
| `4.25.3 – 4.28.x` | `pages/`, `window.AstrBotPluginPage` | Directory scanned, `pages/<page_name>/index.html`; assets served via server-side URL rewriting + `?asset_token=` |
| `4.29.0 – 4.29.4` | `views/`, `window.AstrBotPluginView` | Pages renamed to Views. `pages/` + the old bridge name still work as deprecated aliases. Asset URLs are served as-is with a **path token** `_t/<token>/`; the rewriting route and `?asset_token=` were removed (PR #10415) |
| **`4.30.0+`** | `views/` + `ViewSpec` | Four `target` kinds, `event.view_result()`, `@filter.ui_action` / `@filter.button_action`. **`pages:` is no longer an accepted alias in skill-generated metadata** — declare `views:` with an explicit `target` |

## Migration to Views

The mapping below is the whole point of this file. The "deprecated alias" column describes
what an old core still accepts; it is **not** a recommended target for new work.

| 4.28 and earlier | 4.30 canonical | Notes |
|---|---|---|
| `pages/<page_name>/index.html` | `views/<view_name>/index.html` | Move the directory; the extension `.html` and layout do not change |
| `window.AstrBotPluginPage` | `window.AstrBotPluginView` | Keep `window.AstrBotPluginView ?? window.AstrBotPluginPage` only if one build must still boot an old core |
| i18n key `pages.<page_name>` | `views.<view_name>` | File location is unchanged: `.astrbot-plugin/i18n/<locale>.json` |
| `metadata.yaml` without a views field | `views:` list with explicit `target` | A bare string entry defaults to `target: plugin_page`; declaring `target` explicitly is the recommended form |
| relative asset paths (`./app.js`) | unchanged | 4.28 rewrote them server-side; 4.29+ resolves them under the `_t/<token>/` prefix — still just use plain relative paths |
| `context.pageName` | `context.pageName` | Field name kept for wire compatibility |

**Do NOT do** (each one is a hard break on 4.29+):

- hardcode `/api/plugin/page/content/...` or append `asset_token` yourself — the route was
  removed in 4.29 (PR #10415);
- depend on server-side HTML/CSS/JS URL rewriting — gone in 4.29;
- create `_page.json` — it never existed in any version;
- call `/plugins/{id}/pages/{name}/assets/...` — those endpoints were removed;
- put `actions` on a `plugin_page` view — 4.30 raises `ValueError`.

## Migration checklist

1. `git mv pages/<name> views/<name>` and rename every JS reference to the bridge global.
2. Rename i18n keys `pages.<name>` → `views.<name>`.
3. Add an explicit `views:` block to `metadata.yaml` with a `target`.
4. Replace every hardcoded asset URL with a plain relative path.
5. Decide the `target`: a settings/dashboard page is `plugin_page`; anything that renders
   inside a chat message or the workbench needs `event.view_result()`.
6. Re-run `review_path` on the converted tree before installing.

Full 4.30 surface, including `ViewSpec` validation, the four targets, `view_result()` and
the action filters: [`plugin-views.md`](./plugin-views.md).
