# Configuration Schema (`_conf_schema.json`)

AstrBot uses schemas for automatic configuration parsing and WebUI visualization.

## Basic Fields

| Field | Type | Description |
|-------|------|-------------|
| `type` | **Required** | `string`, `text`, `int`, `float`, `bool`, `object`, `list`, `dict`, `template_list`, `file` |
| `description` | string | Configuration description |
| `hint` | string | Hover tooltip |
| `obvious_hint` | bool | Whether to display prominently |
| `default` | any | Default value |
| `options` | list | Dropdown options — the **stored values** (do not translate these) |
| `labels` | list | Display text aligned with `options` by index; stored values unchanged |
| `subtitles` | list | Short descriptions under each dropdown label, aligned with `options` by index. Empty string or omit trailing entries for options without one. **Single-select and multi-select dropdowns only** — plain checkboxes ignore it |
| `slider` | dict | `int` / `float` only: `{"min": 1, "max": 100, "step": 1}` renders a slider instead of a number box |
| `invisible` | bool | Whether hidden |
| `secret` | bool | **Mask in Dashboard** for `string` / string `list` (API keys, tokens, passwords). UI-only mask — value stays plaintext in config file. Plugins must not log/echo secrets. **AstrBot ≥4.28 (#9824)** also masks sensitive profile fields by default. |

> **≥4.29.1 notes for plugin authors**: `labels`, `subtitles`, and `slider` are documented schema fields. `labels`/`subtitles` follow the WebUI language when translated in `.astrbot-plugin/i18n/<locale>.json` (official `plugin-config.md` + `plugin-i18n.md` at 4.29.1; `slider` documented by #10289). `options` are stored values — translate `labels`, never `options`. `subtitles`/`labels` fall back to the schema value when a locale lacks them. All three are additive: older cores ignore the keys.
>
> **≥4.28 notes for plugin authors**: official `plugin-config.md` (v4.28.1) documents `secret`, `file`, `dict` (`template_schema`), `template_list` (`display_item` / `hide_hint_in_list`). Internal `_special` values such as `select_agent_runner_provider:*` / `select_plugin_set` may change — **do not use** in third-party plugins. `dict` user-defined content is preserved on config save (#9958).


## Type Examples

### string / int / float / bool

```json
{
  "api_key": {
    "type": "string",
    "description": "API 密钥",
    "default": ""
  },
  "max_retry": {
    "type": "int",
    "description": "最大重试次数",
    "default": 3,
    "hint": "建议 1-5"
  },
  "enable_feature": {
    "type": "bool",
    "description": "启用功能",
    "default": true
  }
}
```

### text (multi-line text)

```json
{
  "system_prompt": {
    "type": "text",
    "description": "系统提示词",
    "default": "你是一个助手"
  }
}
```

### dict (key-value pairs, supports template_schema)

```json
{
  "custom_params": {
    "type": "dict",
    "description": "自定义参数",
    "template_schema": {
      "temperature": {
        "type": "float",
        "default": 0.6,
        "slider": {"min": 0, "max": 2, "step": 0.1}
      }
    }
  }
}
```

### object (nested configuration group, collapsible since 4.30)

Child fields go in `items`. Since **4.30** (`#11067`) an object group can start collapsed
with `collapsed: true`; the user clicks the title to expand it. **The outermost
configuration object cannot be collapsed** — the flag only applies to nested groups.

```json
{
  "advanced": {
    "type": "object",
    "description": "高级设置",
    "collapsed": true,
    "items": {
      "timeout": {
        "type": "int",
        "description": "超时（秒）",
        "default": 30
      },
      "retries": {
        "type": "int",
        "description": "重试次数",
        "default": 3
      }
    }
  }
}
```

Use it to keep the common path short when a plugin has many rarely-touched options.

### template_list (repeated configuration groups, v4.10.4+)

```json
{
  "providers": {
    "type": "template_list",
    "description": "API 供应商列表",
    "templates": {
      "openai": {
        "name": "OpenAI",
        "items": {
          "api_key": {"type": "string", "default": "sk-xxxx"},
          "model": {"type": "string", "default": "gpt-4"}
        }
      }
    }
  }
}
```

### file (file upload, v4.13.0+)

```json
{
  "uploads": {
    "type": "file",
    "description": "上传文件",
    "file_types": [".pdf", ".docx"],
    "default": []
  }
}
```

File storage location: `data/plugins/<plugin_name>/files/<config_key>/`

## Built-in Selectors (_special)

| Value | Return Type | Description |
|-------|-------------|-------------|
| `select_provider` | string | Select model provider |
| `select_provider_tts` | string | Select TTS provider |
| `select_provider_stt` | string | Select STT provider |
| `select_persona` | string | Select persona |
| `select_knowledgebase` | list | Select knowledge base (multi-select) |

```json
{
  "model": {
    "type": "string",
    "description": "默认模型",
    "_special": "select_provider"
  }
}
```

## Usage in Code

```python
from astrbot.api import AstrBotConfig

class MyPlugin(Star):
    def __init__(self, context: Context, config: AstrBotConfig):
        super().__init__(context)
        self.config = config
        api_key = self.config.get("api_key")
        
        # Save configuration (call after modification)
        # self.config.save_config()
```

## Configuration Update Mechanism

- Automatically adds missing default values
- Automatically removes configuration items not present in the schema
- Reload the plugin after updating `_conf_schema.json` for changes to take effect
