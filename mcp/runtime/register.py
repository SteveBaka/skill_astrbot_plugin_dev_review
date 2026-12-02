# [RUNTIME] Register optional tools onto the existing FastMCP instance.
"""
Hook point used by server.py AFTER all docs tools are defined.

Failure policy:
  - Import/register errors are caught in server.py so Docs MCP still starts.
  - This module only adds tools; it never patches docs tool functions.

Phases registered here:
  P0 read:  runtime_info, plugin_list, plugin_failed, plugin_get
  P1 manage: config_get/schema/set, set_enabled, reload
  P2 lifecycle: uninstall (keep config/data by default; double-confirm deletes)
  P2 install:   local path → gitignore ZIP → install/upload → enable/reload/failed
  P2.5 profile: plugin_dev_skill ensure + providers brief + post-install hints
  P3 chat:      chat_probe (SSE) + sessions brief (opt-in)
"""

from __future__ import annotations

import importlib
import json
import os
from typing import Any

# Lazily imported on first tool call. Eager `from . import tools_*` at import time
# pulls ~15 modules and is slow on cloud-synced filesystems (SynologyDrive cold
# start), which can blow the MCP client's connect timeout (30s). Deferring keeps
# server startup sub-second.
_RUNTIME_SUBMODULES = {
    "review_static",
    "scaffold_plugin",
    "tools_chat",
    "tools_impl",
    "tools_install",
    "tools_lifecycle",
    "tools_logs",
    "tools_manage",
    "tools_openapi",
    "tools_profile",
    "tools_smoke",
    "tools_version",
}


def __getattr__(name: str) -> Any:
    if name in _RUNTIME_SUBMODULES:
        module = importlib.import_module(f".{name}", __package__)
        globals()[name] = module  # cache after first import
        return module
    raise AttributeError(name)


def _m(name: str) -> Any:
    """Lazy-import a runtime submodule on first use (cold-start friendly)."""
    return importlib.import_module(f".{name}", __package__)


def register_runtime_tools(mcp: Any) -> None:
    """
    Attach P0+P1+P2 runtime tools to `mcp` (FastMCP).

    Exposed MCP tool names carry NO `astrbot_` prefix (4.30 alignment): the
    `mcp__<server>__<tool>` wrapper AstrBot applies already namespaces them, so a
    second prefix is redundant and eats into the 64-char budget. Python function
    names keep the prefix for grep-ability; only the wire name is short.

    Example: `astrbot_plugin_list()` registers as `plugin_list`, which a mounted
    AstrBot surfaces as `mcp__skill-astrbot-plugin__plugin_list` (38 chars).
    """

    # ── P0 read ────────────────────────────────────────────────

    @mcp.tool(name="runtime_info")
    def astrbot_runtime_info(probe: bool = True) -> str:
        """
        [RUNTIME P0] Show AstrBot runtime env (no secrets) and optionally probe OpenAPI.

        Use first when debugging LAN connectivity. Set ASTRBOT_BASE_URL on MCP host.
        Docs tools work even if this reports not_configured / connect failed.
        """
        return _m("tools_impl").astrbot_runtime_info(probe=probe)

    @mcp.tool(name="plugin_list")
    def astrbot_plugin_list(
        include_reserved: bool = True,
        enabled: str = "",
    ) -> str:
        """
        [RUNTIME P0] List installed plugins via GET /api/v1/plugins (read-only).

        enabled: empty = all; "true"/"false" filter when supported by the instance.
        """
        en: bool | None = None
        raw = (enabled or "").strip().lower()
        if raw in ("1", "true", "yes", "on"):
            en = True
        elif raw in ("0", "false", "no", "off"):
            en = False
        return _m("tools_impl").astrbot_plugin_list(include_reserved=include_reserved, enabled=en)

    @mcp.tool(name="plugin_failed")
    def astrbot_plugin_failed() -> str:
        """
        [RUNTIME P0] List failed plugins and load errors (GET /api/v1/plugins/failed).

        Primary signal after install/reload when a plugin crashes on load.
        """
        return _m("tools_impl").astrbot_plugin_failed()

    @mcp.tool(name="plugin_get")
    def astrbot_plugin_get(plugin_id: str) -> str:
        """
        [RUNTIME P0] Get one plugin's details (GET /api/v1/plugins/{plugin_id}).

        plugin_id: installed plugin id/name as reported by astrbot_plugin_list.
        """
        return _m("tools_impl").astrbot_plugin_get(plugin_id=plugin_id)

    # ── P1 manage ──────────────────────────────────────────────

    @mcp.tool(name="plugin_config_get")
    def astrbot_plugin_config_get(plugin_id: str, redact: bool = True) -> str:
        """
        [RUNTIME P1] Get plugin configuration (GET .../config). Read-only.

        redact=true (DEFAULT, preferred): masks api_key/token/secret/password-like
        fields. Use for inspection, debugging structure, or any non-edit read.

        redact=false: ONLY when you are about to edit and then call config_set
        (need raw values). Do NOT use for casual dumps, logs, chat replies, or
        "just looking". Never commit or paste unredacted output into the repo.
        Prefer: user names keys → config_get(redact=false) → edit → config_set
        → do not retain raw payload in agent memory longer than needed.
        """
        return _m("tools_manage").astrbot_plugin_config_get(plugin_id=plugin_id, redact=redact)

    @mcp.tool(name="plugin_config_schema")
    def astrbot_plugin_config_schema(plugin_id: str) -> str:
        """
        [RUNTIME P1] Get plugin config schema (GET .../config/schema). Read-only.
        """
        return _m("tools_manage").astrbot_plugin_config_schema(plugin_id=plugin_id)

    @mcp.tool(name="plugin_config_set")
    def astrbot_plugin_config_set(plugin_id: str, config_json: str) -> str:
        """
        [RUNTIME P1] Save plugin configuration (PUT .../config). Requires mutations.

        config_json: full JSON object string. Prefer config_get(redact=false) then edit.
        Needs ASTRBOT_ALLOW_MUTATIONS=true.
        """
        return _m("tools_manage").astrbot_plugin_config_set(
            plugin_id=plugin_id, config_json=config_json
        )

    @mcp.tool(name="plugin_set_enabled")
    def astrbot_plugin_set_enabled(plugin_id: str, enabled: bool) -> str:
        """
        [RUNTIME P1] Enable or disable a plugin (PATCH .../enabled). Requires mutations.

        Needs ASTRBOT_ALLOW_MUTATIONS=true.
        """
        return _m("tools_manage").astrbot_plugin_set_enabled(plugin_id=plugin_id, enabled=enabled)

    @mcp.tool(name="plugin_reload")
    def astrbot_plugin_reload(plugin_id: str, failed: bool = False) -> str:
        """
        [RUNTIME P1] Reload a plugin. Requires mutations.

        failed=false: normal reload. failed=true: reload via failed-plugins endpoint.
        On success, includes post_reload_failed_probe snapshot.
        Needs ASTRBOT_ALLOW_MUTATIONS=true.

        NOTE for Platform adapters: reload success does NOT replace the running
        adapter instance. After updating adapter code, fully restart the AstrBot
        process — otherwise the old Platform instance continues to run.
        """
        return _m("tools_manage").astrbot_plugin_reload(plugin_id=plugin_id, failed=failed)

    # ── P1 per-plugin log level (v4.27.0 public API) ───────────

    @mcp.tool(name="plugin_log_level_get")
    def astrbot_plugin_log_level_get(plugin_id: str) -> str:
        """
        [RUNTIME P1] Get per-plugin log level (read-only, v4.27.0).

        Returns only {plugin_id, log_level}; log_level null = follow global.
        Does NOT dump the full config (may contain secrets). Needs `plugin` scope.
        """
        return _m("tools_manage").astrbot_plugin_log_level_get(plugin_id=plugin_id)

    @mcp.tool(name="plugin_log_level_set")
    def astrbot_plugin_log_level_set(plugin_id: str, level: str, confirm: bool = False) -> str:
        """
        [RUNTIME P1] Set per-plugin log level via PUT .../log-level (v4.27.0).

        level: DEBUG | INFO | WARNING | ERROR | CRITICAL, or "" / "none" / "global"
        / "null" to follow the global level. Needs ASTRBOT_ALLOW_MUTATIONS=true.
        Privacy: DEBUG raises verbosity and may record user message content —
        reset to follow-global (empty level) after debugging.
        """
        return _m("tools_manage").astrbot_plugin_log_level_set(
            plugin_id=plugin_id, level=level, confirm=confirm
        )

    # ── P1 version compatibility probe (official gate, read-only) ──

    @mcp.tool(name="version_check")
    def astrbot_version_check(
        spec: str = "",
        plugin_dir: str = "",
        include_probe_version: bool = False,
    ) -> str:
        """
        [RUNTIME P1] Check an `astrbot_version` range against the RUNNING AstrBot
        via POST /api/v1/plugins/version-support/check (scope: plugin, read-only).

        This is the SAME validator that gates plugin loading in core, so the
        verdict is authoritative for this instance. Give plugin_dir to read the
        range from its metadata.yaml, or spec for an arbitrary PEP 440 range
        (e.g. ">=4.16,<5"). include_probe_version=true additionally reports the
        running core version (read from the gate's own message via an
        unsatisfiable probe spec — no system scope needed).
        """
        return _m("tools_version").astrbot_version_check(
            spec=spec, plugin_dir=plugin_dir, include_probe_version=include_probe_version
        )

    # ── P2 lifecycle (uninstall safety) ────────────────────────

    @mcp.tool(name="plugin_uninstall")
    def astrbot_plugin_uninstall(
        plugin_id: str,
        confirm_uninstall: bool = False,
        keep_config: bool = True,
        keep_data: bool = True,
        confirm_delete_config: bool = False,
        confirm_delete_data: bool = False,
    ) -> str:
        """
        [RUNTIME P2] Uninstall a plugin (DELETE .../plugins/{id}). Requires mutations.

        SAFETY (mandatory):
        - Ask the user whether to keep config files and persistent data.
        - If the user does not answer → keep both (defaults keep_config/keep_data true).
        - NEVER silently delete config/data; delete requires keep_*=false AND
          confirm_delete_config / confirm_delete_data true after explicit user OK.
        - confirm_uninstall must be true or the API is not called.
        - Do not uninstall production plugins during routine tests; prefer
          astrbot_plugin_mimo_tts only when user allows destructive tests.

        Needs ASTRBOT_ALLOW_MUTATIONS=true.
        """
        return _m("tools_lifecycle").astrbot_plugin_uninstall(
            plugin_id=plugin_id,
            confirm_uninstall=confirm_uninstall,
            keep_config=keep_config,
            keep_data=keep_data,
            confirm_delete_config=confirm_delete_config,
            confirm_delete_data=confirm_delete_data,
        )

    # ── P2 install (Scheme A: zip + upload) ────────────────────

    @mcp.tool(name="plugin_pack_preview")
    def astrbot_plugin_pack_preview(path: str) -> str:
        """
        [RUNTIME P2] Dry-run pack local plugin dir to ZIP stats (no upload).

        Uses .gitignore + hard excludes (venv/__pycache__/.git/...).
        Does not require ASTRBOT_ALLOW_MUTATIONS. Use before install_path.
        """
        return _m("tools_install").astrbot_plugin_pack_preview(path=path)

    @mcp.tool(name="plugin_install_path")
    def astrbot_plugin_install_path(
        path: str,
        enable: bool = True,
        reload: bool = True,
        ignore_version_check: bool = False,
        force_refresh: bool = False,
        clear_failed: bool = False,
    ) -> str:
        """
        [RUNTIME P2] Scheme A: pack local plugin → install/upload → enable → reload → failed.

        path: plugin root with metadata.yaml + main.py (absolute path recommended).
        ZIP excludes match .gitignore (+ hard denylist) so contents align with
        GitHub/marketplace packages.
        Dev update loop: edit → install_path → (reload/failed included by default).

        Install staleness contract (plan A+D + version evidence) — read install_status:
        - install_ok_version_bumped: metadata.version changed after upload; component
          fingerprint unchanged is NORMAL when commands/docstrings did not change.
          Do NOT force_refresh solely for that; smoke only if handler internals must
          be proven.
        - pack_changed_components_same: same version/components but packed main.py hash
          differs from last upload in this session — prefer smoke over force_refresh.
        - possible_stale_install: same version AND identical component fingerprint.
          stale_confidence=low|high (high only if pack hash matches previous upload).
          LOW → smoke first; HIGH → bump metadata.version or force_refresh=true
          (uninstall keep config+data → re-upload).
        - install_ok: version/components moved in a useful way.

        success=true does NOT by itself prove on-disk code replacement when version
        is unchanged. Default never auto-uninstall.
        clear_failed=true: if the plugin exists only in the FAILED list (stale
        failed record blocking all mutations), DELETE .../plugins/failed/{id}
        (keep config+data) first, then upload. Opt-in; never auto-clears.
        Needs ASTRBOT_ALLOW_MUTATIONS=true. Prefer testing on user-approved sandbox
        plugins (e.g. astrbot_plugin_mimo_tts) only.
        """
        return _m("tools_install").astrbot_plugin_install_path(
            path=path,
            enable=enable,
            reload=reload,
            ignore_version_check=ignore_version_check,
            force_refresh=force_refresh,
            clear_failed=clear_failed,
        )

    # ── P2+ OpenAPI extras (degradable on older cores) ─────────

    @mcp.tool(name="openapi_capabilities")
    def astrbot_openapi_capabilities(use_live: bool = True) -> str:
        """
        [RUNTIME P2+] Report which newer OpenAPI plugin features this AstrBot supports.

        Uses live openapi.json / local snapshot + running core version. Features older
        cores lack are marked unsupported with fallback tools. install_path remains
        the portable Scheme A path. Read-only. use_live=false → snapshot+version only.
        """
        return _m("tools_openapi").astrbot_openapi_capabilities(use_live=use_live)

    @mcp.tool(name="plugin_install_url")
    def astrbot_plugin_install_url(
        url: str,
        enable: bool = True,
        reload: bool = True,
        confirm: bool = False,
    ) -> str:
        """
        [RUNTIME P2+] Install from remote package URL (POST /plugins/install/url).

        Newer-core OpenAPI capability. On cores without this endpoint the tool
        DEGRADES (error_kind=openapi_unsupported|core_version_too_old) and points to
        astrbot_plugin_install_path. Needs ASTRBOT_ALLOW_MUTATIONS + confirm=true.
        """
        return _m("tools_openapi").astrbot_plugin_install_url(
            url=url, enable=enable, reload=reload, confirm=confirm
        )

    @mcp.tool(name="plugin_install_git")
    def astrbot_plugin_install_git(
        url: str,
        ref: str = "",
        enable: bool = True,
        reload: bool = True,
        confirm: bool = False,
    ) -> str:
        """
        [RUNTIME P2+] Install from git remote (POST /plugins/install/git).

        Degradable on older AstrBot — fallback guidance to install_path.
        Needs ASTRBOT_ALLOW_MUTATIONS + confirm=true.
        """
        return _m("tools_openapi").astrbot_plugin_install_git(
            url=url, ref=ref, enable=enable, reload=reload, confirm=confirm
        )

    @mcp.tool(name="plugin_update")
    def astrbot_plugin_update(plugin_id: str, confirm: bool = False) -> str:
        """
        [RUNTIME P2+] Marketplace/source update (POST /plugins/{plugin_id}/update).

        If the instance lacks the update API, returns a degraded payload directing
        the agent to Scheme A install_path (bump version / force_refresh).
        Needs ASTRBOT_ALLOW_MUTATIONS + confirm=true.
        """
        return _m("tools_openapi").astrbot_plugin_update(plugin_id=plugin_id, confirm=confirm)

    @mcp.tool(name="plugin_changelog")
    def astrbot_plugin_changelog(plugin_id: str = "") -> str:
        """
        [RUNTIME P2+] Read plugin changelog (per-plugin or market aggregate).

        Degradable when changelog endpoints are missing — suggests README/releases.
        """
        return _m("tools_openapi").astrbot_plugin_changelog(plugin_id=plugin_id)

    @mcp.tool(name="plugin_validate_repo")
    def astrbot_plugin_validate_repo(repo: str) -> str:
        """
        [RUNTIME P2+] Validate plugin repository (POST /plugins/validate/repo).

        Read-only. Degradable when unavailable on older cores.
        """
        return _m("tools_openapi").astrbot_plugin_validate_repo(repo=repo)

    # ── P2.5 plugin_dev_skill + privacy-safe hints ─────────────

    @mcp.tool(name="plugin_failed_remove")
    def astrbot_plugin_failed_remove(
        plugin_id: str,
        confirm: bool = False,
        keep_config: bool = True,
        keep_data: bool = True,
        confirm_delete_config: bool = False,
        confirm_delete_data: bool = False,
    ) -> str:
        """
        [RUNTIME P2] Remove a FAILED-plugin record (DELETE .../plugins/failed/{id}).

        The ONLY API that clears a stale failed entry (v4.27.0). Plugins present
        only in the failed list block all normal mutations (generic '插件操作失败')
        and can't be removed via uninstall or force_refresh — remove the failed
        record first, then re-install. Needs mutations + confirm. Config/data are
        kept by default; deletes need explicit keep_*=false + confirm_delete_*.
        """
        return _m("tools_lifecycle").astrbot_plugin_failed_remove(
            plugin_id=plugin_id,
            confirm=confirm,
            keep_config=keep_config,
            keep_data=keep_data,
            confirm_delete_config=confirm_delete_config,
            confirm_delete_data=confirm_delete_data,
        )

    @mcp.tool(name="providers_brief")
    def astrbot_providers_brief() -> str:
        """
        [RUNTIME P2.5] List providers (id/name only) for user to pick default_provider_id.

        No secrets. Use before astrbot_ensure_plugin_dev_skill.
        """
        return _m("tools_profile").astrbot_providers_brief()

    @mcp.tool(name="config_profiles_brief")
    def astrbot_config_profiles_brief() -> str:
        """
        [RUNTIME P2.5] List config profile names/ids only (no full config bodies).

        Check whether plugin_dev_skill already exists before create.
        """
        return _m("tools_profile").astrbot_config_profiles_brief()

    @mcp.tool(name="post_install_hints")
    def astrbot_post_install_hints(plugin_id: str, plugin_type: str = "") -> str:
        """
        [RUNTIME P2.5] Dashboard checklist after install (no config API reads).

        plugin_type: command|llm_tool|session|cron|hook|web|adapter|auto
        Reminds user to use WebChat with profile plugin_dev_skill.
        """
        return _m("tools_profile").astrbot_post_install_hints(
            plugin_id=plugin_id, plugin_type=plugin_type
        )

    @mcp.tool(name="ensure_plugin_dev_skill")
    def astrbot_ensure_plugin_dev_skill(
        plugin_id: str,
        provider_id: str,
        confirm_create: bool = False,
        exist_policy: str = "abort",
        confirm_delete_existing: bool = False,
        rename_old_to: str = "",
        extra_plugins: str = "",
    ) -> str:
        """
        [RUNTIME P2.5] Create profile plugin_dev_skill from default (minimal overrides).

        REQUIRED interaction before confirm_create=true:
        - User picks provider_id (from astrbot_providers_brief / Dashboard)
        - If profile exists: user chooses exist_policy=abort|recreate|rename_old
        - recreate needs confirm_delete_existing=true (deletes profile only, not plugin)
        Sets plugin_set to plugin_id (+ optional comma-separated extra_plugins).
        Never returns full config body. Needs ASTRBOT_ALLOW_MUTATIONS=true.
        After success: tell user to select plugin_dev_skill in Dashboard WebChat.
        Does NOT send WebChat messages (smoke is separate opt-in; not implemented here).
        """
        return _m("tools_profile").astrbot_ensure_plugin_dev_skill(
            plugin_id=plugin_id,
            provider_id=provider_id,
            confirm_create=confirm_create,
            exist_policy=exist_policy,
            confirm_delete_existing=confirm_delete_existing,
            rename_old_to=rename_old_to,
            extra_plugins=extra_plugins,
        )

    # ── P3 chat probe (opt-in SSE smoke) ───────────────────────

    @mcp.tool(name="chat_sessions_brief")
    def astrbot_chat_sessions_brief(
        username: str = "",
        page: int = 1,
        page_size: int = 20,
    ) -> str:
        """
        [RUNTIME P3] List WebChat sessions (metadata only). Needs chat-scoped API key.

        username: WebChat creator (or ASTRBOT_CHAT_USERNAME). Message bodies not returned;
        GET by id may still be Permission denied — use astrbot_chat_probe for smoke text.
        """
        return _m("tools_chat").astrbot_chat_sessions_brief(
            username=username, page=page, page_size=page_size
        )

    @mcp.tool(name="chat_probe")
    def astrbot_chat_probe(
        message: str,
        confirm_probe: bool = False,
        username: str = "",
        config_name: str = "",
        config_id: str = "",
        session_id: str = "",
        enable_streaming: bool = False,
        timeout_seconds: float = 0,
        auto_cleanup: bool = False,
    ) -> str:
        """
        [RUNTIME P3] Opt-in WebChat smoke: POST /api/v1/chat, parse SSE summary.

        SAFETY: confirm_probe=true after user explicitly allows (or ASTRBOT_ALLOW_CHAT_PROBE).
        Defaults: config_name=plugin_dev_skill; username required (arg or
        ASTRBOT_CHAT_USERNAME). Needs chat-scoped API key.
        Session policy: all probes reuse ONE fixed smoke session
        ("mcp-smoke-<username>", override via session_id arg or
        ASTRBOT_CHAT_SMOKE_SESSION_ID). Cleanup depends on that owner string:
        WebChat username → user deletes it in Dashboard (an API key gets
        Permission denied); set ASTRBOT_CHAT_USERNAME=api_key:<key_id> (key_id is
        shown in Dashboard → API keys) → the session is API-key-owned and
        astrbot_chat_sessions_cleanup CAN delete it. The result reports
        cleanup.mode = auto|manual|unknown after verifying ownership.

        auto_cleanup=true removes this run's session AND any older mcp-smoke-*
        leftovers for the same owner (needs ASTRBOT_ALLOW_MUTATIONS=true).
        Report says what it did; nothing user-owned is ever touched.
        Do not use for production chatter; prefer Dashboard WebChat for main testing.

        MESSAGE GUIDANCE (LLM): fill `message` with the PLUGIN'S OWN command from
        its component list (astrbot_plugin_get / smoke_suite derive them). When
        unsure which command the plugin supports, use "/plugin_help" as a minimal
        discovery probe FIRST, then probe the plugin's real commands. Never hardcode
        mimo_tts-specific commands like "/ttsinfo" for other plugins.

        RESULT READING: `error_kind=chat_api_error`/`auth` means the API key lacks
        the chat scope (403). `error_kind=empty_response` or verdict `no_content`
        (SSE stream OK but zero output, even for plain LLM text) means the WebChat
        config profile's provider is not configured/valid — that is NOT a key/scope
        problem; fix the profile provider instead.
        """
        return _m("tools_chat").astrbot_chat_probe(
            message=message,
            confirm_probe=confirm_probe,
            username=username,
            config_name=config_name,
            config_id=config_id,
            session_id=session_id,
            enable_streaming=enable_streaming,
            timeout_seconds=timeout_seconds,
            auto_cleanup=auto_cleanup,
        )

    @mcp.tool(name="chat_sessions_cleanup")
    def astrbot_chat_sessions_cleanup(
        session_ids: str = "",
        username: str = "",
        all_for_username: bool = False,
        confirm_cleanup: bool = False,
        max_delete: int = 50,
    ) -> str:
        """
        [RUNTIME P3] Delete WebChat sessions ONLY (batch-delete with per-id fallback).

        KNOWN LIMIT (source-verified): AstrBot checks session.creator ==
        auth identity, and API-key identity is "api_key:<key_id>" — so this tool
        cannot delete sessions created by Dashboard users (Permission denied;
        delete those in Dashboard WebChat). It CAN delete sessions created under
        this key's own identity "api_key:<key_id>" — i.e. smoke sessions whose
        owner (ASTRBOT_CHAT_USERNAME) is that same string.
        HARD SCOPE: webchat platform only. Every id (caller-supplied included) is
        verified against the username's webchat session list; any id from another
        platform/source (QQ/Telegram/... real conversations) fails the whole call
        with scope_violation — those are privacy-protected and never deleted.
        Modes: session_ids="id1,id2,..." (surgical) OR all_for_username=true.
        username required in both modes (arg or ASTRBOT_CHAT_USERNAME) and must equal
        the session creator — an API key can only delete sessions owned by its own
        identity "api_key:<key_id>" (see astrbot_chat_probe cleanup.mode).
        SAFETY: needs ASTRBOT_ALLOW_MUTATIONS=true AND confirm_cleanup=true —
        first show the user the list via astrbot_chat_sessions_brief and get
        explicit OK. Hard cap max_delete per call (default 50).
        """
        return _m("tools_chat").astrbot_chat_sessions_cleanup(
            session_ids=session_ids,
            username=username,
            all_for_username=all_for_username,
            confirm_cleanup=confirm_cleanup,
            max_delete=max_delete,
        )

    # ── P2+ scaffold (contracts + review invariant) ────────────

    @mcp.tool(name="scaffold_plugin")
    def astrbot_scaffold_plugin(
        name: str,
        author: str,
        plugin_type: str = "command",
        output_dir: str = "",
        command: str = "",
        display_name: str = "",
        desc: str = "",
        overwrite: bool = False,
        extra_files_json: str = "",
    ) -> str:
        """
        [RUNTIME P2+] Scaffold from shared contracts (multi-type + adapter frame).

        plugin_type: command|llm_tool|session|cron|hook|web|agent|adapter
        Star plugins: metadata + main + requirements; review profile=plugin.
        adapter: framework-only Platform skeleton; review profile=adapter (FIX-06);
        NOT WebChat-smokeable — supply a working adapter later for E2E.
        **Invariant:** fresh scaffold review error count must be 0.
        Confirm name/author (or adapter id) with the user first. Dashboard
        config before any smoke for Star plugins.

        WORKFLOW (staging → install): output_dir is only a STAGING area (default
        ASTRBOT_DEV_WORKSPACE or ~/.astrbot_skill_workspace; never cwd). After
        scaffolding — with or without extra_files_json — upload the plugin with
        astrbot_plugin_install_path(path). The INSTALLED location is always
        <data>/plugins/<root_dir_name>/, regardless of staging path; never ask
        the user to copy files into /AstrBot/<name>/.
        extra_files_json: optional JSON {relpath: content} to deliver the FULL
        plugin in one call (allowlist: main.py/metadata.yaml/requirements.txt/
        _conf_schema.json/README.md) — avoids needing a file-system tool when the
        MCP runs inside AstrBot. If the plugin reads `config`, ship
        `_conf_schema.json` here or astrbot_plugin_config_set will 400
        "没有注册配置".
        """
        return _m("scaffold_plugin").astrbot_scaffold_plugin(
            name=name,
            author=author,
            plugin_type=plugin_type,
            output_dir=output_dir,
            command=command,
            display_name=display_name,
            desc=desc,
            overwrite=overwrite,
            extra_files_json=extra_files_json,
        )

    # ── P2+ static reviewer (no AstrBot needed) ────────────────

    @mcp.tool(name="review_path")
    def astrbot_review_path(path: str, profile: str = "plugin") -> str:
        """
        [RUNTIME P2+] AST static review of a local plugin or adapter dir.

        profile=plugin (default): Star plugin FIX/META/REQ checks + FIX-03 hooks.
        profile=adapter: Platform subclass required methods + FIX-06 reserved attrs.
        No AstrBot instance needed. errors block install; judgment stays Phase A/B.
        """
        report = _m("review_static").review_path(path, profile=profile)
        return json.dumps(report.to_dict(), ensure_ascii=False, indent=2)

    # ── P3+ smoke suite (composite) ────────────────────────────

    @mcp.tool(name="smoke_suite")
    def astrbot_smoke_suite(
        plugin_id: str,
        confirm: bool = False,
        username: str = "",
        config_name: str = "",
        include_admin: bool = False,
        max_cases: int = 8,
        extra_messages: str = "",
        timeout_seconds: float = 0,
        auto_cleanup: bool = True,
    ) -> str:
        """
        [RUNTIME P3+] Composite smoke test for an installed plugin.

        Pipeline: plugin status (+failed diagnosis with FIX links if not
        loaded) → auto-derive cases from components (non-admin commands
        prioritized info/help-first, command groups, one hook probe, one
        llm_tool soft probe) → run each via chat_probe into the ONE fixed
        smoke session → post-run failed re-check (runtime crash detector) →
        aggregated pass/fail verdict.
        SAFETY: same posture as chat_probe — confirm=true after user allows
        (or ASTRBOT_ALLOW_CHAT_PROBE); chat-scoped key; username required
        (arg or ASTRBOT_CHAT_USERNAME); admin commands skipped unless
        include_admin=true; hard cap max_cases (default 8).
        extra_messages: optional '||'-separated custom case messages.
        auto_cleanup (default TRUE): after the run — including aborted and
        early-exit paths — remove this run's smoke session AND older mcp-smoke-*
        leftovers for the same owner, so repeated smoke cycles leave no residue.
        Needs ASTRBOT_ALLOW_MUTATIONS=true; otherwise cleanup is skipped with a
        reason (the smoke result itself is unaffected). Set false to keep the
        session for manual inspection.
        """
        return _m("tools_smoke").astrbot_smoke_suite(
            plugin_id,
            confirm=confirm,
            username=username,
            config_name=config_name,
            include_admin=include_admin,
            max_cases=max_cases,
            extra_messages=extra_messages,
            timeout_seconds=timeout_seconds,
            auto_cleanup=auto_cleanup,
        )

    # ── P1 log bridge relay (MCP client → plugin SSE server) ───
    # ENABLED ONLY when ASTRBOT_LOG_MCP_URL is set on the MCP host. If unset,
    # these tools are NOT registered (feature disabled; no connection attempt).
    # Requires astrbot_plugin_mcp_logs_bridge installed+enabled on AstrBot.
    # ASTRBOT_LOG_MCP_TOKEN (optional) is sent as X-MCP-Token and must equal the
    # plugin's auth_token / in-AstrBot env. Read-only.

    if os.environ.get("ASTRBOT_LOG_MCP_URL"):

        @mcp.tool(name="logs_history")
        async def astrbot_logs_history(
            limit: int = 100,
            level: str = "",
            keyword: str = "",
            category: str = "",
        ) -> str:
            """
            [RUNTIME P1] Recent AstrBot logs via MCP (plugin log bridge, read-only).

            Enabled only when ASTRBOT_LOG_MCP_URL is set on the MCP host. Reads
            the in-process LogBroker cache (last 500 entries, same source as
            Dashboard /logs/history) through astrbot_plugin_mcp_logs_bridge over
            MCP. Filters: level (INFO/WARNING/ERROR/...), keyword (substring),
            category. Optional ASTRBOT_LOG_MCP_TOKEN is sent as X-MCP-Token and
            must equal the plugin's auth_token.
            """
            return await _m("tools_logs").astrbot_logs_history(
                limit=limit, level=level, keyword=keyword, category=category
            )

        @mcp.tool(name="logs_tail")
        async def astrbot_logs_tail(lines: int = 50, level: str = "", source: str = "auto") -> str:
            """
            [RUNTIME P1] Tail last N AstrBot log lines via MCP (read-only).

            Enabled only when ASTRBOT_LOG_MCP_URL is set. source=auto (default)
            reads the in-process LogBroker cache (last 500 entries); source=file
            force-reads the log file — use it for entries older than the cache.
            """
            return await _m("tools_logs").astrbot_logs_tail(lines=lines, level=level, source=source)

        @mcp.tool(name="logs_search")
        async def astrbot_logs_search(
            keyword: str,
            level: str = "",
            limit: int = 100,
            source: str = "auto",
            since: str = "",
            until: str = "",
        ) -> str:
            """
            [RUNTIME P1] Search AstrBot logs for a keyword via MCP (read-only).

            Enabled only when ASTRBOT_LOG_MCP_URL is set. source=auto (default)
            searches the in-process LogBroker cache (last 500 entries); source=file
            searches the log file line-by-line for entries older than the cache.
            since/until ('YYYY-MM-DD' or 'YYYY-MM-DD HH:MM:SS', inclusive) filter on
            the log timestamp — giving them implies file source.
            """
            return await _m("tools_logs").astrbot_logs_search(
                keyword=keyword, level=level, limit=limit, source=source, since=since, until=until
            )
