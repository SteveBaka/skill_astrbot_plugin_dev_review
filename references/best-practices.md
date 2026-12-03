# AstrBot Plugin Development Best Practices

## 1. Exception Handling

Always catch exceptions and provide clear feedback to users:

```python
try:
    # Business logic
except TimeoutError:
    yield event.plain_result("会话已超时，请重新开始。")
except Exception as e:
    logger.error(f"插件执行出错: {e}")
    yield event.plain_result(f"发生错误: {e}")
finally:
    event.stop_event()
```

## 2. Platform Differences

When calling underlying SDKs, check the platform:

```python
if event.get_platform_name() == "aiocqhttp":
    # OneBot-specific API
    pass
```

## 3. Tool Development

- Recommend the `agent-as-tool` pattern
- Write thorough docstrings (determines how the LLM understands the tool)
- Keep tool functionality focused and single-purpose

## 4. Resource Cleanup

Clean up timers, database connections, and file handles in `terminate()`:

```python
async def terminate(self):
    if self.scheduler:
        self.scheduler.shutdown(wait=False)
    if self.db_conn:
        await self.db_conn.close()
```

## 5. Async Conventions

- All handlers/hooks use `async def`
- Use async libraries for network I/O (`aiohttp`, `httpx`)
- Synchronous file I/O is acceptable (AstrBot does not require async file I/O)
- Do not use `time.sleep()` in handlers; use `asyncio.sleep()`

## 6. Logging Conventions

```python
from astrbot.api import logger

logger.info("信息")
logger.warning("警告")
logger.error("错误")
logger.debug("调试")
```

**Do not** use `loguru`, `logging.getLogger()`, or other logging libraries.

## 7. Security Conventions

- Do not hardcode API keys or sensitive information; use `_conf_schema.json` configuration
- Do not use `pickle.loads()` to deserialize untrusted data
- Do not use `os.system()` or `subprocess.call(shell=True)` with untrusted input
- Escape user input before embedding into HTML/SQL

## 8. Code Organization

- `main.py` focuses on entry point and orchestration; extract complex logic into submodules
- Keep functions short with single responsibility
- Add type hints for public methods
- List all third-party dependencies in requirements.txt

## 9. Configuration Design

- Expose API keys, feature toggles, thresholds, etc. through `_conf_schema.json`
- Do not hardcode provider IDs or platform-specific IDs
- Provide reasonable default values for configuration items

## 10. Plugin Size

- Keep plugins under 32MB
- Use CDNs for large resources (high-resolution images, etc.)
- Do not package large data files inside the plugin

## 11. Code Formatting & Dev Principles

From official AstrBot dev principles (`star/plugin-new.md`):

- Use [ruff](https://docs.astral.sh/ruff/) to format code before submission
- All features must be tested before release
- Include good comments
- Store persistent data in `data/plugin_data/<plugin_name>/` via `StarTools.get_data_dir()`, NOT in the plugin directory and **NOT** as a bare file under the AstrBot data root (`get_astrbot_data_path() / "cache"` → marketplace LLM Guard reject, FIX-39)
- Do NOT use `requests` for network requests — use `aiohttp` or `httpx` (async)
- If extending another plugin's functionality, prefer submitting a PR to the original plugin rather than creating a new one
- Implement robust error handling — don't let a single error crash the plugin

## 12. Plugin Naming

From `star/plugin-new.md`:

- Start with `astrbot_plugin_`
- Lowercase only; digits and underscore allowed after prefix
- No spaces or hyphens in package `name`
- Concise
- **Before scaffold**: confirm `name` + `author` with the user (SKILL.md Step 0.2); do not invent author handles

## 13. Skills Bundling

Plugins can provide a `skills/` directory. After AstrBot loads the plugin, valid Skills are auto-registered:

```
your_plugin/
  skills/
    web-search-helper/
      SKILL.md
    report-writer/
      SKILL.md
```

Or if `skills/` itself is one Skill:

```
your_plugin/
  skills/
    SKILL.md
```

## 14. StarTools.get_data_dir() Context Restriction

`StarTools.get_data_dir()` uses the call stack to infer the plugin name. It **MUST be called from a `Star` subclass context** (e.g., the plugin's `__init__`). Non-Star classes (Service, Manager, etc.) cannot call it directly.

```python
# ✅ CORRECT — call in Star subclass, pass to other components
class MyPlugin(Star):
    def __init__(self, context: Context, config: AstrBotConfig):
        super().__init__(context)
        self.config = config
        data_dir = StarTools.get_data_dir()
        self.storage = StorageManager(data_dir)

class StorageManager:
    def __init__(self, data_dir: Path):  # Accept as parameter
        self._data_dir = data_dir
```

```python
# ❌ WRONG — calling from non-Star class
class StorageManager:
    def __init__(self):
        self._data_dir = StarTools.get_data_dir()  # RuntimeError!
```

## 15. Avoid Generic Package Names

In a multi-plugin environment, AstrBot adds all plugin directories to `sys.path`. Using generic names like `services`, `models`, `utils`, `pages` causes namespace collisions with other plugins.

```python
# ❌ WRONG — absolute import with generic name
from services.persona_manager import PersonaManager  # May find another plugin's services/!

# ✅ FIX — use plugin-specific prefix or sys.path.insert
# Option 1: Prefix your package name
from my_plugin_services.persona_manager import PersonaManager

# Option 2: Add plugin dir to sys.path in main.py
import sys, os
sys.path.insert(0, os.path.dirname(__file__))
from services.persona_manager import PersonaManager  # Now finds YOUR services/
```

**Rule**: If using sub-packages (handlers/, services/, etc.), add `sys.path.insert(0, os.path.dirname(__file__))` at the top of `main.py` before any relative imports. Or use plugin-prefixed package names.

## 16. Sync Code to Runtime Environment

AstrBot loads plugins from the **installation directory**, not the working directory. After modifying code locally, ensure the changes are synced to where AstrBot reads them. Use WebUI "Reload Plugin" or restart AstrBot. Local install is supported with install-source validation; the 4.26 line also fixed local upload hangs in WebUI (#9406).

### MCP / local ZIP install (Scheme A) — true update vs false success

When using Runtime `plugin_install_path` (or WebUI local upload):

1. **Do not assume `success=true` means new source is loaded.** Same `metadata.version` re-upload often leaves previous files; component descriptions and runtime behavior may stay unchanged.
2. **If behavior or component metadata did not change after install:**
   - **Preferred:** bump `version` in `metadata.yaml`, then install again; or
   - **Refresh without wiping user state:** uninstall with **keep config + keep data**, then install; MCP: `force_refresh=true` (or manual `uninstall` keep_* → `install_path`).
3. **Never** clear config/persistent data on refresh unless the user **explicitly** asked to wipe them. “Uninstall” alone defaults to keep both.
4. Tool may report `warning: possible_stale_install` when pre/post component fingerprints match — treat as a signal to refresh, not as install failure.

### Publishing (AstrBot Cloud market)

**Three fields are the plugin's identity.** `author`, `name` and `version` in `metadata.yaml`
must equal the market record exactly. `plugin_id` is `author/name`; neither half may contain
`/`, and renaming either half later looks like a different plugin to every existing install.

**Bump `version` or nobody sees the update.** Update checks compare the installed
`metadata.version` against the market record's `version`. Pushing new code with an unchanged
version ships a release that the update flow can never notice.

1. Push to your GitHub plugin repo.
2. Publish via [AstrBot Cloud](https://cloud.astrbot.app/publish) (WebUI marketplace data syncs from Cloud).
3. Keep release ZIP **≤ 16MB**; strip `.git`, `__pycache__`, venv, IDE dirs (same hygiene as MCP `zip_pack`).
4. **Give users a direct install link** (AstrBot 4.30.0+):
   `https://<your-astrbot>/#/extension/plugins?market_plugin_id=<owner>%2F<name>`
   — add `&registry_url=<encoded market json>` only for a non-default source. Values must be
   URL-encoded, and the link must not be combined with the repository `install_url` parameter.
5. Authority: [Plugin publish guide](https://docs.astrbot.app/dev/star/plugin-publish.html) (zh) / EN twin under `/en/dev/star/`.

**Checklist**:
- [ ] Code changes are in the directory AstrBot loads from
- [ ] No stale `.pyc` or `__pycache__` from old versions
- [ ] All imports match the current module exports (no stale variable names after refactoring)
- [ ] After local re-install: confirm behavior **or** component list actually changed; if not, bump version / force_refresh (keep config/data)
- [ ] If tools missing: check WebUI tool enable/permission separately from plugin enable
- [ ] After uninstall tests: expect plugin KV cleared
