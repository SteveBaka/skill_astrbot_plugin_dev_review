# Plugin Views (AstrBot 4.30+)

> **Primary reference**: https://docs.astrbot.app/dev/star/guides/plugin-views/
> (4.30 split the old single `plugin-pages.html` page into a `plugin-views/` section:
> `index` / `plugin-page` / `chat-message` / `workbench` / `bridge` / `web-api`)

> **Applies to**: AstrBot `>=4.30,<5` — this file is the primary Views reference.
> For the `4.25.3 – 4.28.x` Pages surface see [`plugin-pages.md`](./plugin-pages.md).
> **Sections marked `[version-independent]` are safe on any of them.**
> Sections marked **4.30+** did not exist before 4.30 — do not back-port them into a
> plugin that must load on an older core.
>
> **Evidence base** (do not "improve" these claims from memory):
> `docs/en/dev/star/guides/plugin-views/*.md` at tag **v4.30.0**, plus the rename
> commit `4b049d1e` (PR #10307, Pages→Views) and `8831d950` (PR #10415, path-token
> assets). The multi-target model, `event.view_result()`, `@filter.ui_action` and the
> ported Button/ActionRow components land in **4.30.0** (PRs #11179, #11218, #9809).
> Where this file disagrees with a core release note, the release note wins.

## 1. Terminology and the rename

"Plugin Pages" became "Plugin Views" in **4.29.0** (PR #10307). The rename is
**alias-compatible everywhere** — the commit message lists the guarantees:

> Views preferred, **Pages kept as a compatible alias everywhere**:
> `StarMetadata.pages → views`; `metadata.yaml` accepts `views:` (`pages:` alias);
> `views/` preferred, `pages/` still accepted; v1 API gains `/plugins/view(s)` alongside
> `/plugins/page(s)`; `window.AstrBotPluginView` with `AstrBotPluginPage` as alias;
> i18n `views.<name>.*` preferred with `pages.<name>.*` alias; frontend
> `/plugin-view/...` with `/plugin-page/...` redirecting.

| Surface | 4.29 canonical | 4.29 alias | 4.28 and below |
|---------|----------------|------------|----------------|
| Directory | `views/` | `pages/` | `pages/` only |
| Bridge global | `window.AstrBotPluginView` | `window.AstrBotPluginPage` | `AstrBotPluginPage` only |
| i18n key prefix | `views.<view_name>` | `pages.<page_name>` | `pages.<page_name>` only |
| `metadata.yaml` | `views:` | `pages:` | `pages:` (or neither) |
| v1 API | `/plugins/view(s)`, `/plugins/{id}/views` | `/plugins/page(s)`, `/plugins/{id}/pages` (**deprecated**) | `/plugins/page(s)` only |
| Static asset auth | path token `.../views/<view>/_t/<token>/` | — | server-side URL rewriting + `asset_token` query |
| v1 tag name | `Plugin Views` | — | `Plugin Pages` |

**If both `views/` and `pages/` exist, `views/` wins**
(`PLUGIN_PAGE_ROOT_DIR_NAMES = ("views", "pages")`,
`astrbot/dashboard/services/plugin_page_service.py:29`).

Full migration checklist: [`plugin-pages.md` § Migration](./plugin-pages.md#11-migration-to-views-429).

## 2. Four view targets (4.30+)

4.30 turned "a View is a settings page" into **four distinct hosts**. Pick one with
`target` in `metadata.yaml`; the default is `plugin_page`, which preserves 4.29 behaviour.

| Interface | `target` | Use cases | How it opens |
| --- | --- | --- | --- |
| Standalone plugin page | `plugin_page` | Settings, dashboards, logs | WebUI plugin entry |
| Interactive message component | `chat_message` | Result lists, selectors, confirm forms | a handler/tool returns `event.view_result()` |
| Workbench page | `chat_workbench` | File previews, notes, session analysis | `event.view_result()` |
| Workbench + launcher | `chat_workbench_with_launcher` | Notes, session analysis | `event.view_result()` or the workbench **+** entry |

`metadata.yaml`:

```yaml
views:
  - name: counter
    target: chat_message
    title: Counter
    version: 1
    actions: ["view_demo:increment"]
```

`ViewSpec` is validated with `extra="forbid"` — a typo'd field is a hard error, not a silent
no-op:

| Field | Type | Default | Notes |
| --- | --- | --- | --- |
| `name` | `str` | required | `^[a-zA-Z0-9_-]+$`, unique within the plugin |
| `target` | literal | `plugin_page` | one of the four above |
| `title` | `str` | `""` | ≤200 chars; default label, overridable by i18n |
| `description` | `str` | `""` | ≤500 chars |
| `version` | `int` | `1` | `>=1` |
| `actions` | `list[str]` | `[]` | permitted callbacks for message-created instances |

Hard constraints:

- The entry file is **always** `views/<name>/index.html` — there is **no `entry` field**.
- **`plugin_page` cannot declare `actions`.** Core raises
  `ValueError: Standalone views use plugin Web APIs, not UI interaction actions.`
- ChatUI targets stay out of the standalone page list.
- Undeclared `views/<dir>/` directories remain discoverable as standalone pages.
- A `views/` directory that ships **without** a `pages/` fallback needs
  `astrbot_version: ">=4.30,<5"` — on an older core it loads with no UI at all.

### 2.1 Interaction APIs by target

| Host | How you talk to it |
| --- | --- |
| `chat_message` and message-created `chat_workbench` | `@filter.ui_action` + `bridge.view.action()`; replace data with `event.view_result(data=...)` |
| `plugin_page` and resident `chat_workbench_with_launcher` | plugin Web APIs via `bridge.apiGet()` / `apiPost()` (§4) |

### 2.2 Creating and updating cards (4.30+)

`event.view_result()` builds the return value; call it from a command, message handler,
UI callback, or LLM tool.

```python
def view_result(self, *, data: dict, name: str | None = None,
                text: str = "", title: str = "")
```

Two mutually exclusive modes:

- **With `name`** → creates a new card. `text` is **required and non-empty**; it is what the
  model sees and what platforms without card support fall back to.
- **Without `name`** → replaces the current interaction's card data. Requires a live UI
  interaction, and **must not** pass `text` or `title` (raises `ValueError`).

`data` is bounded at **1 MiB** and serialized with `allow_nan=False`.

```python
from astrbot.api.event import AstrMessageEvent, filter
from astrbot.api.star import Star


class ViewDemo(Star):
    @filter.command("counter")
    async def counter(self, event: AstrMessageEvent):
        yield event.view_result(
            name="counter", data={"count": 0}, text="Counter created at zero.",
        )

    @filter.ui_action("view_demo:increment")
    async def increment(self, event: AstrMessageEvent):
        interaction = event.get_ui_interaction()
        if interaction is None:
            return
        yield event.view_result(
            data={"count": interaction.view.data["count"] + 1},
        )
```

Read the clicked action and payload from `event.get_ui_interaction()`:

| Attribute | Meaning |
| --- | --- |
| `interaction.action_id` | e.g. `"view_demo:increment"` |
| `interaction.interaction_id` | per-click id |
| `interaction.view.data` | persisted snapshot the card was rendered from |
| `interaction.data` | JSON payload the click sent |

**`@filter.ui_action` matches View actions only.** Portable buttons are a separate
surface — use `@filter.button_action` with `ButtonInteraction` and
`event.get_button_interaction()`. Mixing them up is the most common 4.30 mistake.

### 2.3 Components (4.30+)

`astrbot.api.message_components` gains:

| Component | Direction | Purpose |
| --- | --- | --- |
| `Button` | outbound | `id` + `label` + `action` (`CallbackAction` with `data`, or `UrlAction`) + `style` |
| `ActionRow` | outbound | groups buttons on one row; `fallback_text`, `action_timeout` |
| `InteractiveView` | outbound | reference to a persisted card (`view_id`, `module`, `name`, `version`, `fallback_text`, `title`) |
| `ButtonInteraction` | inbound | normalized click: `action_id`, `interaction_id`, `data`, `source_message_id` |
| `UIInteraction` | inbound | authenticated View action: `action_id`, `interaction_id`, `data` |

Custom adapters opt in by passing `support_ui_interaction=True` when registering the
platform adapter. Platforms without it render the **text fallback** — which is exactly why
`text` is mandatory when creating a card.

### 2.4 Related `metadata.yaml` fields (4.30+)

4.30 also added three display-oriented fields alongside `views`:

```yaml
category: media                    # one marketplace category id
short_desc: One-line card summary  # falls back to desc when omitted
links:
  homepage: https://github.com/you/plugin
  issues: https://github.com/you/plugin/issues
  funding:
    github: https://github.com/sponsors/you
    custom: ["https://example.com/donate"]
contributors:
  - name: Alice
    contact:
      email: alice@example.com
      homepage: https://alice.dev
```

Parsing rules that are easy to get wrong (all verified in `star_manager.py`):

| Field | Rule |
| --- | --- |
| `views` | Accepts the `pages` **alias**. Entries may be a **plain string** (`- settings`) or a full mapping — a bare string is shorthand for `{name: <that string>}`. Names must be unique or load fails |
| `category` | **Not** stored on `StarMetadata`. It is consumed by the marketplace / WebUI index; core never sees it |
| `links` | Any key maps to a URL string, **except `funding`**, which is a fixed allowlist: `github`, `afdian`, `open_collective`, `buy_me_a_coffee`, `patreon`, `ko_fi`, plus a `custom` **list** of URLs. Unknown funding keys are silently dropped |
| `contributors` | Each needs a non-empty `name`. `contact` accepts only **`email`** and **`homepage`**; other keys are dropped |
| `short_desc` | Must be a string; ignored otherwise (cards then fall back to `desc`) |

Because `category` and the display fields are consumed outside `StarMetadata`, a plugin can
declare them on any core without a load error — but only 4.30+ surfaces them.

## 3. Directory layout `[version-independent]`

Each direct child directory under `views/` is one View. AstrBot only discovers
`views/<view_name>/index.html`; directories without `index.html` are ignored.

```text
astrbot_plugin_view_demo/
├─ main.py
├─ metadata.yaml
└─ views/
   ├─ bridge-demo/
   │  ├─ index.html
   │  ├─ app.js
   │  ├─ style.css
   │  └─ assets/
   │     └─ logo.svg
   └─ settings/
      └─ index.html
```

- `view_name` rules: non-empty, not `.` / `..`, no leading `.`, no `/` or `\`.
- Users open views from the **plugin detail page** in the WebUI. Since 4.29 they are also
  listed in the sidebar's **Extensions** group, optionally grouped per plugin.

## 4. Development flow `[version-independent]`

1. Create `views/<view_name>/index.html`.
2. Talk to the Dashboard through `window.AstrBotPluginView`.
3. Register backend APIs with `context.register_web_api()` in `main.py`.
4. Read the request and return a response using `astrbot.api.web`.
5. Reload the plugin after **adding or removing View directories**, and after **editing
   locale files**. Static asset edits only need a View refresh.

## 5. Backend Web APIs `[version-independent]`

Plugin backend code should use `astrbot.api.web`. Do **not** expose raw FastAPI,
Starlette, or Quart request objects as your public business API.

> ### 5.0 Authorization is yours — the framework only authenticates
>
> A `register_web_api()` route is reachable by **any signed-in Dashboard user**. Core
> checks that the caller is logged in; it does **not** check that this caller is allowed to
> touch the resource your handler is about to touch. That decision is entirely yours:
>
> - **A client-supplied id is not authorization.** `session_id`, `umo`, `conversation_id`,
>   `plugin_id` arriving in the query or body are *selectors*, not proof of ownership.
>   Look the record up first, then compare its owner with `request.username`.
> - **`request.username` can be `None`.** Treat `None` as "not the owner" unless you have a
>   deliberate public-read path.
> - **Admin-only endpoints** must check the caller explicitly — registering a route under
>   your plugin name does not make it admin-scoped.
>
> ```python
> async def get_item(**kwargs):
>     item = await store.load(kwargs.get("item_id"))
>     if item is None:
>         return error_response("not found", status_code=404)
>     # ❌ trusting item_id: any logged-in user can read any item
>     # ✅ ownership check belongs here
>     if item.owner != request.username:
>         return error_response("forbidden", status_code=403)
>     return json_response({"id": item.id, "owner": item.owner})
> ```
>
> | Symptom in the wild | What it actually means |
> |---|---|
> | "Anyone can read other users' session data" | handler trusted the `session_id` it was given |
> | "The endpoint is only linked from my page" | links are not access control; the URL is guessable |
> | "It's under my plugin's route prefix" | the prefix is namespacing, not a permission check |

### 5.1 Route registration

```python
from astrbot.api.star import Context, Star
from astrbot.api.web import error_response, json_response, request

PLUGIN_NAME = "astrbot_plugin_view_demo"

class MyPlugin(Star):
    def __init__(self, context: Context):
        super().__init__(context)
        context.register_web_api(
            f"/{PLUGIN_NAME}/ping", self.page_ping, ["GET"], "View ping"
        )
        context.register_web_api(
            f"/{PLUGIN_NAME}/settings/save", self.save_settings, ["POST"], "Save View settings"
        )

    async def page_ping(self):
        limit = request.query.get("limit", 20, type=int)
        return json_response({"message": "pong", "limit": limit, "username": request.username})
```

The registered route **must include the plugin name prefix**; the bridge endpoint used
by the View **must not**. The Dashboard forwards `bridge.apiGet("items/123")` to
`/api/v1/plugins/extensions/<plugin_name>/items/123`, so `/<plugin_name>/items/<item_id>`
matches and `item_id` arrives as a keyword argument:

```python
async def get_item(self, item_id: str):
    return json_response({"item_id": item_id})
```

Dynamic segments: `<name>` matches one path segment; `<path:name>` matches the rest.

### 5.2 Request object

```python
from astrbot.api.web import request
```

`request` is a context proxy, valid only while a plugin Web API handler runs.

| API | Description |
| --- | --- |
| `request.method` | HTTP method |
| `request.path` | Current Dashboard API path |
| `request.plugin_name` | Plugin name parsed from the extension path |
| `request.username` | Current Dashboard username, possibly `None` |
| `request.headers` / `request.cookies` | Headers / cookies |
| `request.content_type` | Request Content-Type |
| `request.client_host` | Client address |
| `request.path_params` | Dynamic route parameters |
| `request.query` | Query params — `.get(key, default, type=int)`, `.getlist(key)` |
| `await request.body()` | Raw body bytes |
| `await request.json(default={})` | JSON body, `default` on parse failure |
| `await request.form()` | Form fields **without** uploaded files |
| `await request.files()` | Uploaded files |

`request.form()` and `request.files()` cache the parsed multipart data, so calling both
in one handler is fine.

### 5.3 Responses

```python
from astrbot.api.web import (
    error_response, file_response, json_response, stream_response, PluginUploadFile,
)
```

- `json_response({...})`
- `error_response("invalid threshold", status_code=400)`
- `file_response(path, filename="export.json", content_type="application/json")`
- `stream_response(async_gen())` — for SSE; must yield `data: ...\n\n`

Returning a `dict`, `list`, `(body, status_code)`, or a lower-level Response still works.
Returning `{"status": "ok", "data": value}` is unwrapped by the bridge (see §5.3).

### 5.4 Uploads

```python
from pathlib import Path
from astrbot.api.util import get_astrbot_plugin_data_path  # 4.30+: public path
from astrbot.api.web import PluginUploadFile, error_response, json_response, request

async def import_file(self):
    form = await request.form()
    files = await request.files()
    upload: PluginUploadFile | None = files.get("file")
    if not isinstance(upload, PluginUploadFile):
        return error_response("missing file")

    target_dir = (
        Path(get_astrbot_plugin_data_path())
        / (request.plugin_name or "unknown_plugin") / "imports"
    )
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / Path(upload.filename).name
    await upload.save(target)
    return json_response({"filename": upload.filename, "content_type": upload.content_type,
                          "tag": form.get("tag")})
```

### 5.5 Quart compatibility

Handlers registered through `register_web_api()` still run in a Quart-compatible request
context, so legacy `from quart import jsonify, request` keeps working. **Do not mix the
two `request` proxies in one handler** — migrate one handler at a time.

## 6. Bridge API

The View iframe cannot access Dashboard cookies, LocalStorage, or the parent DOM.
Everything that needs Dashboard identity goes through the bridge.

```js
const bridge = window.AstrBotPluginView;   // 4.29+; alias: window.AstrBotPluginPage
```

AstrBot injects `/api/plugin/page/bridge-sdk.js` into returned HTML (the path stays
`page` — it is a wire-compatible surface). **Do not import it manually.**

> **Injection is asynchronous.** A static top-level `const bridge = window.AstrBotPluginView;`
> may be `undefined` if the inline script runs before injection. Use an external
> `type="module"` script (recommended), or poll/wait for `bridge.ready()`.

### 6.1 Capability matrix (4.30+)

Not every bridge method exists on every host. Calling an unavailable one returns
`UNSUPPORTED_CAPABILITY` — it does not throw at load time, so a missing capability shows up
as a failed call, not a broken page.

| API | Standalone page | Message component / message-created workbench | Resident workbench |
| --- | --- | --- | --- |
| `ready` `getContext` `onContext` | ✅ | ✅ | ✅ |
| Theme CSS tokens + localization | ✅ | ✅ | ✅ |
| `view.subscribe` `view.action` | — | ✅ | — |
| `apiGet` `apiPost` upload/download `subscribeSSE` | ✅ | — | ✅ |
| `chat.fill` `chat.send` | — | — | ✅ |

`window.AstrBotPluginPage` remains a **compatibility alias**; use `AstrBotPluginView` in new
code.

### 6.2 Host identification (4.30+)

Identify the host with `target` **and** `view` together:

| Host | `target` | `view` | `sessionId` |
| --- | --- | --- | --- |
| Standalone page | `plugin_page` | absent | `null` |
| Message component | `chat_message` | `ViewSnapshot` | absent |
| Message-created workbench | `chat_workbench` / `chat_workbench_with_launcher` | `ViewSnapshot` | absent |
| Resident workbench | `chat_workbench_with_launcher` | absent | active session id, or `null` |

`view` contains only `id`, `revision`, `data` — **not** `name` or `version`. Read the
registered view name from `context.pageName`.

### 6.3 Context

`ready()` waits for the parent page to send the initial context.

```json
{
  "pluginName": "astrbot_plugin_view_demo",
  "displayName": "Plugin View Demo",
  "pageName": "bridge-demo",
  "pageTitle": "Bridge Demo",
  "locale": "en-US",
  "i18n": {},
  "isDark": false
}
```

`pageName` / `pageTitle` keep their historical names (wire compatibility) — read
them as-is, do not expect `viewName`.

| API | Returns | Description |
| --- | --- | --- |
| `ready()` | `Promise<context>` | Waits for the bridge, returns initial context |
| `getContext()` | `context \| null` | Latest context, synchronously (`null` before init) |
| `getLocale()` | `string` | WebUI locale, default `zh-CN` |
| `getI18n()` | `object` | Plugin i18n resources |
| `t(key, fallback)` | `string` | Dot-notation lookup: current locale → `zh-CN` → `en-US` → `fallback` |
| `onContext(handler)` | `() => void` | Fires immediately when context exists, then on every update; returns unsubscribe |

There is **no** `onContextChange()`. Use `onContext()`.

`t()` only reads the current **plugin** locale resources — it is unrelated to the bot reply
language in §10.

### 6.4 View actions (4.30+)

Message components and message-created workbench pages use `view.subscribe` /
`view.action` instead of HTTP:

```js
const bridge = window.AstrBotPluginView;
const ctx = await bridge.ready();
if (ctx.view) {
  bridge.view.subscribe(({ data }) => render(data));
  await bridge.view.action("view_demo:increment", { amount: 1 });
} else {
  const result = await bridge.apiGet("ping");   // standalone page path
}
```

Branch on `ctx.view` — presence means the host is a chat surface, absence means a
standalone/resident page that must use Web APIs.

`view.subscribe()` and `view.action()` semantics:

| Fact | Detail |
| --- | --- |
| When to subscribe | **After** `ready()` |
| First callback | Fires immediately with a **copy** of the current snapshot |
| Later callbacks | Fire when a snapshot with the **same or higher** `revision` arrives |
| Mutating the copy | Does **not** persist anything — the snapshot is read-only display state |
| Unsubscribe | Removes the listener only; it does not close or destroy the view |
| `action(data)` default | `data` defaults to `null` |
| Action success | Resolves to **`undefined`**, not a snapshot — read fresh data via `view.subscribe()` or `getContext().view` |
| When it settles | After the callback runs and state commits; it does **not** wait for the model's next turn |
| Action registration | Every action id must be declared in `views[].actions` in `metadata.yaml` |

A notification does **not** imply business data changed — treat `subscribe` as "the card
was re-rendered", and diff `revision` / `data` yourself if you need change detection.

### 6.5 Chat handoff (resident workbench only)

```ts
chat.fill(text: string): Promise<{ sessionId: string | null }>
chat.send(text: string): Promise<{ sessionId: string | null }>
```

- `chat.fill()` appends to the draft and focuses the composer; `chat.send()` sends to the
  current session while **preserving** the existing draft and attachments.
- Sending requires an **open session with no running reply**.
- Resolves when the request is **accepted**, not when the answer finishes.
- Text must not be blank or exceed **100,000 UTF-16 code units**.
- Available only on `chat_workbench_with_launcher` **resident** pages — not on
  message-created workbench tabs.

### 6.6 HTTP methods

- `apiGet(endpoint, params)` — GET, `params` become query parameters
- `apiPost(endpoint, body)` — POST JSON
- `upload(endpoint, file)` — one `File`, `multipart/form-data`, field name always `file`
- `download(endpoint, params, filename)` — triggers a browser download; resolves to
  `{"filename": "..."}`
- `subscribeSSE(endpoint, handlers, params)` — returns `Promise<subscriptionId>`;
  handlers: `onOpen`, `onMessage`, `onError`
- `unsubscribeSSE(subscriptionId)`

### 6.7 JSON result contract

- backend returns `{"status": "ok", "data": value}` → Promise resolves to **`value`**
- backend returns plain JSON, e.g. `{"message": "pong"}` → resolves to that **full body**
- backend returns `{"status": "error", "message": "..."}`, or the HTTP call fails →
  Promise **rejects** with `Error`

For View-only APIs prefer plain business JSON; use `error_response()` for failures and
`try/catch` on the View.

### 6.8 Endpoint rules

`endpoint` is a **plugin-local relative path**: `stats`, `settings/save`, `files/export`.

Rejected: empty string, `\`, a URL scheme, query strings, fragments, and empty / `.` /
`..` segments. Prefer **no leading `/`** — the bridge strips it for compatibility.

Query data goes in `params`, never in the endpoint string:

```js
await bridge.apiGet("stats", { limit: 20 });   // ✅
await bridge.apiGet("stats?limit=20");         // ❌
```

`bridge.apiGet` prepends the plugin name itself — adding it again double-prefixes.

### 6.9 SSE

```js
const id = await bridge.subscribeSSE(
  "events",
  {
    onOpen() { /* no args */ },
    onMessage(ev) { /* ev.raw, ev.parsed (auto-JSON), ev.lastEventId, ev.eventType */ },
    onClose() { /* stream ended normally */ },
    onError(err) { /* reading failed */ },
  },
  { topic: "logs" },
);
window.addEventListener("beforeunload", () => { bridge.unsubscribeSSE(id); });
```

Backend must return `text/event-stream` and end every message with a blank line.

Callback semantics worth knowing:

| Fact | Detail |
| --- | --- |
| `onMessage` payload | `raw` (string); `parsed` = JSON value when the message parses as JSON, else equals `raw` |
| `ev.eventType` | Mirrors the SSE `event:` field, defaults to `message` |
| `ev.lastEventId` | Starts `""`, persists across events that carry no `id:` |
| `onClose` vs `onError` | `onClose` = stream ended; `onError` = reading failed. **`unsubscribeSSE()` fires neither** |
| Reconnect | **None.** The bridge does not auto-reconnect — subscribe again yourself |
| Initial failure | Rejects the `Promise<subscriptionId>` you awaited |
| Unsubscribe | `unsubscribeSSE(id)` resolves `{subscriptionId: id}` **even if the stream already ended** |
| Param encoding | `subscribeSSE` calls `String(value)` per param and **does not support repeated keys or arrays** — omit optional params instead of passing `undefined`/`null` |

**Never** open a native `EventSource("/api/v1/...")` from the View — it cannot send
`Authorization`, so you get 401. Use `bridge.subscribeSSE()`.

### 6.10 Upload and download

`upload()` sends **one** file as `multipart/form-data`, field name always `file`:

```js
const result = await bridge.upload("files/import", input.files[0]);
```

Need extra structured fields? Send them in a **separate `apiPost`**, or use query
parameters to select import behaviour — the bridge cannot attach them to the same upload.

`download()` requests a backend file endpoint and triggers a browser download:

```js
await bridge.download("files/export", { format: "json" }, "export.json");
```

Resolves to `{ "filename": "export.json" }`. When `filename` is omitted the bridge reads it
from response headers. Backend side must return `file_response(...)`.

### 6.11 Type and error contract

- `UploadFile` accepts browser `File` and `Blob`. Default filename `upload.bin`, default
  MIME `application/octet-stream`.
- Generics on `apiGet` / `apiPost` / `upload` describe the **unwrapped** business response
  and default to `unknown`. They are **compile-time only** — no runtime validation.
- `apiGet` / `download` use Axios query serialization (arrays supported).
  `subscribeSSE` does **not** (see §6.9).
- With an omitted body, `null`, `false`, `0`, or `""`, the host sends `{}`. Prefer JSON
  object bodies for `apiPost`.

Failures are `Error` objects; **`code` is optional**:

| Code | Where |
| --- | --- |
| `UNSUPPORTED_CAPABILITY` | bridge method not available on this host (§6.1) |
| `ACTION_IN_PROGRESS` | an action on the same view is already running |
| `REVISION_CONFLICT` | snapshot revision moved; latest snapshot is synced **before** rejecting |

**`REVISION_CONFLICT` means do not blindly retry** — re-render from the new snapshot first,
then decide whether to re-issue the action (it may have side effects).

Emission differences matter when writing wrappers:

- `view.subscribe()` can throw **synchronously**.
- Request methods **reject their promise**.

`getAstrBotPluginView` type declarations ship at
`/types/astrbot-plugin-view.d.ts` (documented at `docs.astrbot.app/types/`). Download it
into `src/` and import types; the **runtime** SDK is still injected by the host, so there is
no JavaScript package to install:

```ts
import type { AstrBotPluginViewBridge, BridgeError } from "./astrbot-plugin-view";
```

## 7. Static assets — path token (4.29+)

Use **plain relative paths**:

```html
<link rel="stylesheet" href="./style.css" />
<script type="module" src="./app.js"></script>
<img src="./assets/logo.svg" alt="" />
```

AstrBot authenticates view assets with a **path token**: the `content_path` returned by
the entry config endpoint looks like `/api/v1/plugins/<plugin>/views/<view>/_t/<token>/`.
Relative URLs inside the page resolve under that prefix and inherit the token by normal
URL resolution. **Content is served as-is — no server-side rewriting.** The token lives
as long as the dashboard session and is scoped to exactly that plugin and view.

- Do **not** hardcode content URLs.
- Do **not** append `asset_token` yourself.
- Do **not** rely on `..` to escape the View root.
- The legacy `/api/plugin/page/content/...?asset_token=...` form is **removed** (PR #10415);
  so are `/api/v1/plugins/page/assets` and `.../{id}/pages/{name}/assets/...`.

A SPA should use **hash routing** (history routing needs a real file at every path).

## 8. Light / dark theme `[version-independent]`

The bridge keeps `data-theme` on `<html>`: `<html data-theme="light">` /
`<html data-theme="dark">`. "Follow System" still resolves to one of the two.

```css
:root { --bg: #ffffff; --text: #1a1a1a; }
[data-theme="dark"] { --bg: #1a1a1a; --text: #e0e0e0; }
body { background: var(--bg); color: var(--text); }
```

The server injects `data-theme` into returned HTML to avoid a flash. For runtime
reactions read `bridge.getContext()?.isDark` and subscribe with `onContext()`.

## 9. View metadata and internationalization (4.29+)

Put View metadata in `.astrbot-plugin/i18n/<locale>.json`, nested under
**`views.<view_name>`**. `views` is a top-level field alongside `metadata` and `config`;
`<view_name>` must exactly match the directory name under `views/`.

```text
astrbot_plugin_view_demo/
├─ views/bridge-demo/index.html
└─ .astrbot-plugin/i18n/{zh-CN,en-US}.json
```

```json
{
  "views": {
    "bridge-demo": {
      "title": "Bridge Demo",
      "description": "Shows how a view reads the WebUI locale and translations.",
      "heading": "Plugin View"
    }
  }
}
```

| Field | Required | Purpose |
| --- | --- | --- |
| `title` | No | View name in the sidebar, WebUI shell, and plugin detail page |
| `description` | No | View description on the plugin detail page |
| other keys | No | View-specific strings, read with `bridge.t()` |

- Use `views` for new plugins; `pages` remains only a compatibility alias.
- **Reload the plugin after editing locale files** so the WebUI picks up new metadata.
- If the current locale has no `title`: the **ungrouped** sidebar shows the plugin name;
  **grouped** mode shows the View directory name (the group already shows the plugin).

Since 4.30 the same i18n file also **overrides the `metadata.yaml` declaration** —
`views.<name>.title` / `description` win over the YAML `title` / `description`, per field:

```json
{
  "views": {
    "counter": {
      "title": "计数器",
      "description": "演示交互式卡片"
    }
  }
}
```

`metadata.yaml` values are the **default labels**; i18n is the override layer, not a
replacement — declare both so an unsupported locale still shows something.

> **There is no `_page.json`.** A per-directory `_page.json` with `{title: {i18n_key: ...}}`
> does not exist in AstrBot — not in 4.28, not in 4.29, not in 4.30
> (`git log --all -S "_page.json"` over `docs/` + `astrbot/` is empty). Locale metadata
> lives only in `.astrbot-plugin/i18n/<locale>.json`.

## 10. Security constraints `[version-independent]`

Views run in a restricted iframe: `allow-scripts allow-forms allow-downloads`.

They cannot access Dashboard cookies, LocalStorage, or the parent DOM, and cannot bypass
the bridge to reuse Dashboard auth. Asset responses carry:

- `X-Frame-Options: SAMEORIGIN`
- `Content-Security-Policy: frame-ancestors 'self'; object-src 'none'; base-uri 'self'`
- `Cache-Control: no-store`
- `X-Content-Type-Options: nosniff`

Backend handlers must still validate input — never trust paths, filenames, formats, or
numeric ranges sent by a View.

| Check | Measure |
|-------|---------|
| Path traversal | Whitelist/regex the id: `re.sub(r"[^a-zA-Z0-9_-\u4e00-\u9fff]", "", id)` |
| File size | e.g. base64 limit `len(file_b64) > 20 * 1024 * 1024` |
| Config injection | Key whitelist: `allowed_keys = set(self.config._SCHEMA_DEFAULTS.keys())` |
| File suffix | Whitelist: `suffix not in (".mp3", ".wav")` |
| Error messages | Never expose internal paths; return `str(e)` only |

## 11. Practical guidance (skill value-add) `[version-independent]`

**Tech stack**

| Approach | Use case |
|----------|----------|
| Vue 3 CDN + SPA | Medium complexity, no build step |
| Vanilla HTML + JS | Simple views |
| Vue + Vite build | **Not supported** — AstrBot has no Node build step |

Vue 3 CDN: `vue.global.prod.js` (~33KB gzip) + `vue-router.global.prod.js`.

**Known pitfalls**

1. `bridge.upload(endpoint, file)` takes **one `File`**, not `FormData`. Need extra fields?
   Do a separate `apiPost` first, or send base64 JSON.
2. Cross-origin audio is blocked in the sandbox (`OpaqueResponseBlocking`) — return base64
   and play it from a `data:` URI.
3. `localStorage` may be unavailable in the iframe — keep state in memory.
4. CDN responses can carry a wrong MIME type — prefer inline SVG over icon-font CDNs.

## 12. Debugging

| Symptom | Cause |
|---------|-------|
| View missing | no `views/<view_name>/index.html`, plugin disabled, or detail page not refreshed |
| Bridge undefined | script ran before injection → use an external `type="module"` script |
| Route not matched | registered route lacks `/{PLUGIN_NAME}` prefix, or the endpoint includes it |
| Empty query/JSON | GET values must go through `apiGet(endpoint, params)`; POST through `apiPost` |
| Empty upload | `upload()` always uses field name `file`; read `(await request.files()).get("file")` |
| `ValueError: Standalone views use plugin Web APIs…` | `plugin_page` declared `actions` — remove them, use Web APIs (§2) |
| `ValueError: Creating a view requires a name and fallback text.` | `view_result(name=...)` without non-empty `text` |
| `ValueError: A view update cannot replace the tool's text result.` | called `view_result(data=...)` **and** passed `text` — update mode forbids it |
| `ValueError: A view update requires a UI interaction and no text.` | update mode used outside a UI callback |
| Card never appears | `target` is a ChatUI target but the handler returned plain text, not `view_result()` |
| `UNSUPPORTED_CAPABILITY` | called a bridge method the host doesn't provide (§6.1) — e.g. `apiGet` on `chat_message` |
| Button callback dead | used `@filter.ui_action` for a portable button — that surface needs `@filter.button_action` |
| Workbench tab empty | `target: chat_workbench` but no `view_result()` returned (resident pages need `chat_workbench_with_launcher`) |
| `ValueError` on metadata load | unknown key in a `views:` entry — `ViewSpec` uses `extra="forbid"` |
| SSE silent | response not `text/event-stream`, or messages lack the trailing blank line |
| SSE 401 | native `EventSource` used instead of `bridge.subscribeSSE()` |
| `未找到该路由` | double plugin-name prefix, or the handler was never registered |
