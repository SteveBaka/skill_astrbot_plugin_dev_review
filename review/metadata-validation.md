# metadata.yaml & Project Structure Validation

## 1. Required Files

| File | Required | Notes |
|------|----------|-------|
| `main.py` | ✅ | Plugin entry point |
| `metadata.yaml` | ✅ | Plugin metadata |
| `README.md` | Recommended | Documentation |
| `_conf_schema.json` | Recommended | Config definition |
| `requirements.txt` | Recommended | Python dependencies |
| `LICENSE` | Recommended | License |
| `.gitignore` | Recommended | Git ignore rules |

## 2. metadata.yaml Field Validation

**Pre-scaffold gate** (see SKILL.md Step 0.2): `name` and `author` must match values **confirmed with the user** before first file write.

**Required fields**:

| Field | Rule |
|-------|------|
| `name` | Non-empty; **must** match `^astrbot_plugin_[a-z0-9_]+$` and equal the plugin folder name |
| `desc` or `description` | Non-empty, **cannot have both** |
| `version` | Non-empty, e.g. `v1.0.0` |
| `author` | Non-empty; equals user-confirmed author |
| `repo` | **Local/first scaffold**: empty string is valid. **Marketplace publish**: must be a valid GitHub URL |

**Optional fields**: `display_name`, `short_desc`, `astrbot_version`, `support_platforms`, `tags`, `social_link`, `views`, `category`, `links`, `contributors`

**Optional files**:
- `logo.png` — Plugin logo (1:1 ratio, recommended 256x256)
- `skills/` — Directory containing Skill definitions (auto-registered by AstrBot)

**Optional field details** (from `star/plugin-new.md`):

| Field | Type | Description |
|-------|------|-------------|
| `short_desc` | string | One-line summary for marketplace cards; falls back to `desc` if omitted |
| `astrbot_version` | string | PEP 440 format, no `v` prefix. **Skill scaffold default `">=4.30,<5"`** (`SCAFFOLD_ASTRBOT_VERSION`). Official docs examples may show `">=4.16,<5"` — use only if the plugin avoids 4.30+ contracts. **Hard load gate**: unsatisfied range blocks loading. **4.30+ also requires Python ≥3.12 at runtime** (`main.py` exits before importing app code) |
| `support_platforms` | list[str] | Platform keys: `aiocqhttp`, `telegram`, `discord`, `wecom`, `lark`, `dingtalk`, `slack`, `kook`, `misskey`, `line`, etc. |
| `views` | list[object] | **4.30+**. Declares Views with `name` / `target` / `title` / `description` / `version` / `actions`. Validated by `ViewSpec` with `extra="forbid"` — an unknown key is a hard error. See `webui/plugin-views.md` §2 |
| `category` | string | **4.30+**. One marketplace category id: `utility`, `ai_context`, `entertainment`, `game`, `media`, `productivity`, `integration`, `platform_adapter`, `provider_adapter`, `other`. Consumed by the marketplace/WebUI, **not** stored on `StarMetadata` |
| `links` | object | **4.30+**. `dict[str, str | dict]` for homepage / issues / funding links shown on the detail page and marketplace |
| `contributors` | list[object] | **4.30+**. `{name, contact: {...}}` entries shown on the detail page and marketplace |

`views` entry shape (4.30+):

```yaml
views:
  - name: settings
    target: plugin_page      # plugin_page | chat_message | chat_workbench | chat_workbench_with_launcher
    title: Settings
    version: 1
  - name: counter
    target: chat_message
    title: Counter
    actions: ["view_demo:increment"]   # NOT allowed on plugin_page
```

Constraints the reviewer must enforce:
- `name` matches `^[a-zA-Z0-9_-]+$` and is unique within the plugin.
- Entry file is `views/<name>/index.html` — there is **no `entry` field**.
- `plugin_page` **must not** declare `actions` (core raises `ValueError`).
- A `views/`-only plugin (no `pages/` fallback) needs `astrbot_version: ">=4.30,<5"`.

## 3. Common metadata.yaml Errors

```
❌ desc and description both present
❌ version missing
❌ repo set but is not a valid URL (empty is OK on first scaffold; required valid URL when publishing)
❌ name uses reserved words or special characters
```

## 4. _conf_schema.json Validation (if exists)

- Must be valid JSON
- **UTF-8 BOM is accepted by AstrBot ≥4.26.7**; prefer UTF-8 without BOM for editor portability
- **Dict-type schema fields** get default-value mapping in core **≥4.26.8** (#9414); still declare explicit defaults and avoid shared mutable defaults in Python code (FIX-20)
- **Marketplace package size**: published ZIP **must be ≤ 16MB** (official plugin-publish doc / Cloud CI); MCP `zip_pack` hard-excludes venv/git/cache to help stay under the limit
- Each config item must have `type` field
- `type` must be: `string`, `text`, `int`, `float`, `bool`, `object`, `list`, `dict`, `template_list`, `file`
- Recommended: `description` and `default` for each item
- First generation: `description` / `hint` language matches user language

## 5. requirements.txt Validation (if exists)

- One package per line, valid format
- Must NOT include `astrbot` (AstrBot is the runtime, not a dependency)
- Must NOT include `quart` (already bundled with AstrBot)
- Version constraints should be reasonable (avoid over-pinning)
- Every third-party `import` in .py files must have a corresponding entry in requirements.txt
- Every entry in requirements.txt must be actually imported somewhere in the code

### Cross-Check: imports vs requirements.txt

**Audit rule**: Scan all `.py` files for `import X` / `from X import ...`. For each third-party package (not `astrbot.*`, not Python stdlib), verify it appears in `requirements.txt`.

Common third-party packages that MUST be in requirements.txt:

| Package | Import Statement |
|---------|-----------------|
| `aiohttp` | `import aiohttp` |
| `httpx` | `import httpx` |
| `aiofiles` | `import aiofiles` |
| `pydantic` | `from pydantic import ...` |
| `jinja2` | `from jinja2 import ...` |

Packages that should NOT be in requirements.txt (already provided by AstrBot or Python):

| Package | Reason |
|---------|--------|
| `astrbot` | Runtime environment |
| `quart` | Bundled with AstrBot |
| `asyncio` | Python stdlib |
| `json` | Python stdlib |
| `pathlib` | Python stdlib |

### Example (from real plugin)

`astrbot_plugin_synochat_adapter/requirements.txt`:
```
aiohttp
```

Only the third-party dependency that AstrBot doesn't provide. No version pinning needed for simple cases.

## Output Format

```markdown
### Structure Validation Result

| Check | Status | Detail |
|-------|--------|--------|
| main.py | ✅ | Exists |
| metadata.yaml | ✅ | Exists, fields complete |
| _conf_schema.json | ⚠️ | Missing, recommended |
| README.md | ✅ | Exists |
| requirements.txt | ⚠️ | Missing |
| .gitignore | ✅ | Exists |

metadata.yaml fields:
- name: astrbot_plugin_example ✅
- desc: Example plugin ✅
- version: v1.0.0 ✅
- author: Test ✅
- repo: (empty on first scaffold) ✅ — or https://github.com/... when publishing ✅
```
