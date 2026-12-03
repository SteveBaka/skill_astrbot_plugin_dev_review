"""Unit tests for runtime.review_static — AST checks mapped to FIX rules.

Primary fixture: the real example plugin plugin-types/type2-session-waiter
(must be finding-free at error level). Synthetic bad plugins cover each rule.
"""

from __future__ import annotations

from runtime.review_static import review_adapter_directory, review_plugin_directory


def _write_plugin(tmp_path, main_src: str, meta: str | None = None, req: str = ""):
    (tmp_path / "metadata.yaml").write_text(
        meta
        if meta is not None
        else "name: astrbot_plugin_t\ndesc: test\nversion: 1.0.0\nauthor: t\n"
    )
    (tmp_path / "main.py").write_text(main_src)
    if req:
        (tmp_path / "requirements.txt").write_text(req)
    return tmp_path


def _rules(report, severity=None):
    return [f.rule for f in report.findings if severity is None or f.severity == severity]


# ── real example plugin must pass at error level ───────────────


class TestFixturePluginClean:
    def test_type2_no_errors(self, fixture_plugin_dir):
        report = review_plugin_directory(fixture_plugin_dir)
        assert report.files_checked >= 1
        errors = [f for f in report.findings if f.severity == "error"]
        assert errors == [], [f.to_dict() for f in errors]
        assert report.ok


# ── import rules ───────────────────────────────────────────────


class TestImportRules:
    def test_fix00_wrong_logger_module(self, tmp_path):
        root = _write_plugin(tmp_path, "from astrbot.api.logger import logger\n")
        report = review_plugin_directory(root)
        assert "FIX-00" in _rules(report, "error")
        assert not report.ok

    def test_fix00_wrong_symbol_from_api(self, tmp_path):
        root = _write_plugin(tmp_path, "from astrbot.api import filter, Star\n")
        report = review_plugin_directory(root)
        assert _rules(report, "error").count("FIX-00") == 2

    def test_fix04_requests_import(self, tmp_path):
        for src in ("import requests\n", "from requests import get\n"):
            root = _write_plugin(tmp_path, src)
            report = review_plugin_directory(root)
            assert "FIX-04" in _rules(report, "error")

    def test_fix23_unused_import(self, tmp_path):
        root = _write_plugin(tmp_path, "import os\nimport json\nprint(json.dumps({}))\n")
        report = review_plugin_directory(root)
        info = [f for f in report.findings if f.rule == "FIX-23"]
        assert len(info) == 1 and "os" in info[0].message
        assert report.ok  # info does not block

    def test_correct_imports_clean(self, tmp_path):
        root = _write_plugin(
            tmp_path,
            "from astrbot.api import logger, AstrBotConfig\n"
            "from astrbot.api.event import filter, AstrMessageEvent\n"
            "logger.info(str(AstrBotConfig))\n"
            "print(filter, AstrMessageEvent)\n",
        )
        report = review_plugin_directory(root)
        assert _rules(report, "error") == []


# ── AST structure rules ────────────────────────────────────────


STAR_OK = """
from astrbot.api.star import Star, Context

class MyPlugin(Star):
    def __init__(self, context: Context, config=None):
        super().__init__(context)
        self.config = config
"""

STAR_NO_SUPER = """
from astrbot.api.star import Star, Context

class MyPlugin(Star):
    def __init__(self, context: Context):
        self.context = context
"""


class TestStructureRules:
    def test_fix01_missing_super(self, tmp_path):
        report = review_plugin_directory(_write_plugin(tmp_path, STAR_NO_SUPER))
        assert "FIX-01" in _rules(report, "error")

    def test_star_ok_clean(self, tmp_path):
        report = review_plugin_directory(_write_plugin(tmp_path, STAR_OK))
        assert "FIX-01" not in _rules(report)

    def test_fix20_dataclass_mutable_default(self, tmp_path):
        src = "from dataclasses import dataclass\n@dataclass\nclass P:\n    params: dict = {}\n"
        report = review_plugin_directory(_write_plugin(tmp_path, src))
        assert "FIX-20" in _rules(report, "error")

    def test_fix21_deprecated_filter(self, tmp_path):
        src = (
            "from astrbot.api.event import filter\n"
            "@filter.on_keyword('hi')\n"
            "async def h(self, event):\n"
            "    pass\n"
        )
        report = review_plugin_directory(_write_plugin(tmp_path, src))
        # H1/FIX-21: on_keyword never existed — warning (AttributeError risk), not error
        assert "FIX-21" in _rules(report, "warning")
        assert "FIX-21" not in _rules(report, "error")

    def test_fix17_command_missing_docstring(self, tmp_path):
        src = (
            "from astrbot.api.event import filter\n"
            "class T:\n"
            "    @filter.command('hello')\n"
            "    async def hello(self, event):\n"
            "        return 1\n"
        )
        report = review_plugin_directory(_write_plugin(tmp_path, src))
        assert "FIX-17" in _rules(report, "warning")

    def test_fix02_extra_handler_params(self, tmp_path):
        src = (
            "from astrbot.api.event import filter\n"
            "class T:\n"
            "    @filter.command('echo')\n"
            "    async def echo(self, event, text):\n"
            "        '''echo'''\n"
            "        return text\n"
        )
        report = review_plugin_directory(_write_plugin(tmp_path, src))
        assert "FIX-02" in _rules(report, "warning")

    def test_fix02_typed_structured_is_info(self, tmp_path):
        src = (
            "from astrbot.api.event import filter\n"
            "class T:\n"
            "    @filter.command('add')\n"
            "    async def add(self, event, a: int, b: int):\n"
            "        '''add'''\n"
            "        return a + b\n"
        )
        report = review_plugin_directory(_write_plugin(tmp_path, src))
        assert "FIX-02" not in _rules(report, "warning")
        assert "FIX-02" in _rules(report, "info")

    def test_fix27_startools_outside_star(self, tmp_path):
        src = (
            "from astrbot.api.star import StarTools\n"
            "class Service:\n"
            "    def d(self):\n"
            "        return StarTools.get_data_dir('x')\n"
        )
        report = review_plugin_directory(_write_plugin(tmp_path, src))
        assert "FIX-27" in _rules(report, "warning")

    def test_syntax_error_reported(self, tmp_path):
        report = review_plugin_directory(_write_plugin(tmp_path, "def broken(\n"))
        assert "SYNTAX" in _rules(report, "error")

    def test_fix39_data_root_join_flagged(self, tmp_path):
        src = (
            "import os\n"
            "from astrbot.core.utils.astrbot_path import get_astrbot_data_path\n"
            "path = os.path.join(get_astrbot_data_path(), 'flowbot_adapter_bot_wxid')\n"
            "print(path)\n"
        )
        report = review_plugin_directory(_write_plugin(tmp_path, src))
        assert "FIX-39" in _rules(report, "warning")

    def test_fix39_pathlib_data_root_flagged(self, tmp_path):
        src = (
            "from astrbot.core.utils.astrbot_path import get_astrbot_data_path\n"
            "path = get_astrbot_data_path() / 'bot_wxid_cache.json'\n"
            "print(path)\n"
        )
        report = review_plugin_directory(_write_plugin(tmp_path, src))
        assert "FIX-39" in _rules(report, "warning")

    def test_fix39_plugin_data_and_logs_clean(self, tmp_path):
        src = (
            "import os\n"
            "from astrbot.core.utils.astrbot_path import get_astrbot_data_path\n"
            "p1 = os.path.join(get_astrbot_data_path(), 'plugin_data', 'astrbot_plugin_t', 'x')\n"
            "p2 = get_astrbot_data_path() / 'plugin_data' / 'astrbot_plugin_t' / 'y'\n"
            "p3 = os.path.join(get_astrbot_data_path(), 'logs', 'astrbot.log')\n"
            "print(p1, p2, p3)\n"
        )
        report = review_plugin_directory(_write_plugin(tmp_path, src))
        assert "FIX-39" not in _rules(report, "warning")
        assert "FIX-39" not in _rules(report, "error")


class TestCommonAntipatterns:
    """FIX-05 / FIX-08 / FIX-09 / FIX-11 / FIX-14 — rules that used to be prose only."""

    @staticmethod
    def _scan(src: str):
        import ast

        from runtime.review_static import scan_common_antipatterns

        return scan_common_antipatterns("main.py", ast.parse(src))

    @staticmethod
    def _rules(src: str) -> set[str]:
        return {f.rule for f in TestCommonAntipatterns._scan(src)}

    def test_fix05_flags_permission_type_on_llm_tool(self):
        src = (
            "@filter.llm_tool('x')\n"
            "@filter.permission_type(filter.PermissionType.ADMIN)\n"
            "async def t(self, e): pass\n"
        )
        assert "FIX-05" in self._rules(src)

    def test_fix05_accepts_permission_type_on_command(self):
        src = (
            "@filter.command('x')\n"
            "@filter.permission_type(filter.PermissionType.ADMIN)\n"
            "async def t(self, e): pass\n"
        )
        assert "FIX-05" not in self._rules(src)

    def test_fix14_flags_command_group_on_class(self):
        assert "FIX-14" in self._rules("@filter.command_group('m')\nclass M:\n    pass\n")

    def test_fix14_accepts_command_group_on_function(self):
        assert "FIX-14" not in self._rules("@filter.command_group('m')\ndef m(): pass\n")

    def test_fix08_flags_literal_credential(self):
        assert "FIX-08" in self._rules('api_key = "sk-live-abcdef123456"\n')

    def test_fix08_ignores_placeholder_and_short_values(self):
        assert "FIX-08" not in self._rules('api_key = "your_key_here"\n')
        assert "FIX-08" not in self._rules('token = "abc"\n')

    def test_fix08_ignores_computed_values(self):
        assert "FIX-08" not in self._rules('api_key = os.environ["K"]\n')

    def test_fix09_flags_absolute_paths(self):
        assert "FIX-09" in self._rules('p = "/tmp/x"\n')
        assert "FIX-09" in self._rules('p = "C:\\\\Users\\\\x"\n')

    def test_fix09_ignores_relative_paths(self):
        assert "FIX-09" not in self._rules('p = "data/file.txt"\n')

    def test_fix11_flags_bare_open(self):
        assert "FIX-11" in self._rules("f = open('a.txt')\nd = f.read()\n")

    def test_fix11_accepts_with_and_async_with(self):
        assert "FIX-11" not in self._rules("with open('a.txt') as f:\n    d = f.read()\n")
        assert "FIX-11" not in self._rules(
            "async def m():\n    async with open('a') as f:\n        pass\n"
        )


class TestFIX39DataRootResolution:
    """FIX-39 must follow the value, not just match a literal next to the call."""

    @staticmethod
    def _scan(src: str):
        import ast

        from runtime.review_static import scan_data_root_paths

        return scan_data_root_paths("main.py", ast.parse(src))

    @staticmethod
    def _flagged(findings) -> set[str]:
        return {f.severity for f in findings}

    def test_assign_then_join_is_still_a_data_root_hit(self):
        found = self._scan(
            "from astrbot.api.util import get_astrbot_data_path\n"
            "root = get_astrbot_data_path()\n"
            "cache = root / 'cache.json'\n"
        )
        assert "warning" in self._flagged(found)

    def test_path_wrapped_root_is_resolved(self):
        found = self._scan(
            "from pathlib import Path\n"
            "from astrbot.api.util import get_astrbot_data_path\n"
            "p = Path(get_astrbot_data_path()) / 'cache.json'\n"
        )
        assert "warning" in self._flagged(found)

    def test_variable_segment_reports_unverified_instead_of_passing(self):
        for seg in ("fname", "f'{n}.json'"):
            found = self._scan(
                "from astrbot.api.util import get_astrbot_data_path\n"
                f"p = get_astrbot_data_path() / {seg}\n"
            )
            assert "info" in self._flagged(found), seg
            assert "warning" not in self._flagged(found), seg

    def test_join_with_variable_segment_reports_unverified(self):
        found = self._scan(
            "import os\n"
            "from astrbot.api.util import get_astrbot_data_path\n"
            "p = os.path.join(get_astrbot_data_path(), name)\n"
        )
        assert "info" in self._flagged(found)

    def test_public_helpers_are_clean(self):
        src = (
            "import os\n"
            "from pathlib import Path\n"
            "from astrbot.api.star import StarTools\n"
            "from astrbot.api.util import get_astrbot_data_path, get_astrbot_plugin_data_path\n"
            "a = StarTools.get_data_dir() / 'c.json'\n"
            "b = StarTools.get_data_dir('astrbot_plugin_x') / 'c.json'\n"
            "c = Path(get_astrbot_data_path()) / 'plugin_data' / 'astrbot_plugin_x' / 'c.json'\n"
            "d = Path(get_astrbot_plugin_data_path()) / 'astrbot_plugin_x' / 'c.json'\n"
            "e = os.path.join(get_astrbot_data_path(), 'logs', 'astrbot.log')\n"
        )
        assert not self._scan(src)

    def test_plugin_data_level_without_a_literal_reports_unverified(self):
        found = self._scan(
            "from astrbot.api.util import get_astrbot_plugin_data_path\n"
            "p = get_astrbot_plugin_data_path() / name\n"
        )
        assert "info" in self._flagged(found)


# ── metadata / requirements ────────────────────────────────────


class TestMarketIdentityRules:
    """META-05/06/07: fields the plugin market validates but the loader does not."""

    _BASE = "name: astrbot_plugin_x\ndesc: d\nversion: '1.0.0'\nauthor: me\n"

    @classmethod
    def _rules(cls, tmp_path, extra: str) -> set[str]:
        root = _write_plugin(tmp_path, "x = 1\n", meta=cls._BASE + extra)
        report = review_plugin_directory(root)
        return {f.rule for f in report.findings if f.rule.startswith("META-0")}

    def test_clean_identity_and_repo(self, tmp_path):
        found = self._rules(tmp_path, "repo: https://github.com/me/astrbot_plugin_x\n")
        assert "META-05" not in found
        assert "META-06" not in found

    def test_slash_in_author_is_flagged(self, tmp_path):
        root = _write_plugin(
            tmp_path,
            "x = 1\n",
            meta=self._BASE.replace("author: me", "author: me/other"),
        )
        report = review_plugin_directory(root)
        assert "META-05" in {f.rule for f in report.findings}

    def test_slash_in_name_is_flagged(self, tmp_path):
        root = _write_plugin(
            tmp_path,
            "x = 1\n",
            meta=self._BASE.replace("name: astrbot_plugin_x", "name: astrbot_plugin_x/sub"),
        )
        report = review_plugin_directory(root)
        assert "META-05" in {f.rule for f in report.findings}

    def test_non_github_repo_forms_are_flagged(self, tmp_path):
        for repo in (
            "git@github.com:me/x.git",
            "https://gitlab.com/me/x",
            "https://github.com/me/x/releases/tag/v1",
            "http://github.com/me/x",
        ):
            found = self._rules(tmp_path, f"repo: {repo}\n")
            assert "META-06" in found, repo

    def test_allowed_repo_forms_pass(self, tmp_path):
        for repo in (
            "https://github.com/me/x",
            "https://github.com/me/x.git",
            "https://github.com/me/x/tree/main",
        ):
            found = self._rules(tmp_path, f"repo: {repo}\n")
            assert "META-06" not in found, repo

    def test_deprecated_platform_keys_are_flagged(self, tmp_path):
        for key in ("support_platform", "platform"):
            found = self._rules(tmp_path, f"{key}:\n  - telegram\n")
            assert "META-07" in found, key

    def test_support_platforms_is_clean(self, tmp_path):
        assert "META-07" not in self._rules(tmp_path, "support_platforms:\n  - telegram\n")


class TestMetadataRules:
    def test_missing_fields(self, tmp_path):
        root = _write_plugin(tmp_path, "x = 1\n", meta="name: astrbot_plugin_x\n")
        report = review_plugin_directory(root)
        # desc/version/author missing
        assert _rules(report, "error").count("META-02") == 3

    def test_naming_prefix(self, tmp_path):
        root = _write_plugin(
            tmp_path,
            "x = 1\n",
            meta="name: myplugin\ndesc: d\nversion: 1.0.0\nauthor: a\n",
        )
        report = review_plugin_directory(root)
        assert "META-03" in _rules(report, "warning")

    def test_astrbot_version_v_prefix(self, tmp_path):
        root = _write_plugin(
            tmp_path,
            "x = 1\n",
            meta="name: astrbot_plugin_x\ndesc: d\nversion: 1.0.0\nauthor: a\nastrbot_version: '>=v4.16'\n",
        )
        report = review_plugin_directory(root)
        assert "META-04" in _rules(report, "warning")


class TestRequirementsRules:
    def test_req01_undeclared_third_party(self, tmp_path):
        root = _write_plugin(tmp_path, "import aiofiles\nprint(aiofiles)\n")
        report = review_plugin_directory(root)
        assert "REQ-01" in _rules(report, "warning")

    def test_declared_dep_clean(self, tmp_path):
        root = _write_plugin(tmp_path, "import aiofiles\nprint(aiofiles)\n", req="aiofiles>=23.0\n")
        report = review_plugin_directory(root)
        assert "REQ-01" not in _rules(report)

    def test_stdlib_and_astrbot_ignored(self, tmp_path):
        root = _write_plugin(
            tmp_path,
            "import os, json, asyncio\nfrom astrbot.api import logger\n"
            "print(os, json, asyncio, logger)\n",
        )
        report = review_plugin_directory(root)
        assert "REQ-01" not in _rules(report)


class TestNamespaceRule:
    def test_fix26_generic_pkg_without_guard(self, tmp_path):
        root = _write_plugin(tmp_path, "from services.api import x\nprint(x)\n")
        pkg = root / "services"
        pkg.mkdir()
        (pkg / "__init__.py").write_text("")
        (pkg / "api.py").write_text("x = 1\n")
        report = review_plugin_directory(root)
        assert "FIX-26" in _rules(report, "warning")

    def test_guarded_is_clean(self, tmp_path):
        root = _write_plugin(
            tmp_path,
            "import sys, os\nsys.path.insert(0, os.path.dirname(__file__))\n"
            "from services.api import x\nprint(x)\n",
        )
        pkg = root / "services"
        pkg.mkdir()
        (pkg / "__init__.py").write_text("")
        (pkg / "api.py").write_text("x = 1\n")
        report = review_plugin_directory(root)
        assert "FIX-26" not in _rules(report)


def _write_adapter(tmp_path, main_src: str):
    d = tmp_path / "astrbot_plugin_adapt"
    d.mkdir()
    (d / "metadata.yaml").write_text(
        "name: astrbot_plugin_adapt\ndesc: x\nversion: 0.1.0\nauthor: t\n",
        encoding="utf-8",
    )
    (d / "requirements.txt").write_text("#\n", encoding="utf-8")
    (d / "main.py").write_text(main_src, encoding="utf-8")
    return d


class TestAdapterStarEntry:
    def test_fix30_register_without_star(self, tmp_path):
        src = """import asyncio
from astrbot.api.platform import Platform, PlatformMetadata
from astrbot.core.platform.register import register_platform_adapter
from astrbot.api.event import MessageChain

@register_platform_adapter("x", "x")
class X(Platform):
    def meta(self):
        return PlatformMetadata(name="x", description="x", id="x")
    async def run(self):
        await asyncio.sleep(1)
    async def send_by_session(self, session, message_chain: MessageChain):
        pass
"""
        report = review_adapter_directory(_write_adapter(tmp_path, src))
        rules = [f.rule for f in report.findings if f.severity == "error"]
        assert "FIX-30" in rules
        assert not report.ok

    def test_star_entry_clears_fix30(self, tmp_path):
        src = """import asyncio
from astrbot.api.platform import Platform, PlatformMetadata
from astrbot.api.star import Context, Star
from astrbot.core.platform.register import register_platform_adapter
from astrbot.api.event import MessageChain

@register_platform_adapter("x", "x")
class X(Platform):
    def meta(self):
        return PlatformMetadata(name="x", description="x", id="x")
    async def run(self):
        await asyncio.sleep(1)
    async def send_by_session(self, session, message_chain: MessageChain):
        pass

class XPlugin(Star):
    def __init__(self, context: Context):
        super().__init__(context)
"""
        report = review_adapter_directory(_write_adapter(tmp_path, src))
        rules = [f.rule for f in report.findings if f.severity == "error"]
        assert "FIX-30" not in rules


class TestEntryGates:
    def test_not_a_dir(self, tmp_path):
        report = review_plugin_directory(tmp_path / "nope")
        assert not report.ok and report.error

    def test_no_main(self, tmp_path):
        (tmp_path / "metadata.yaml").write_text("name: x\n")
        report = review_plugin_directory(tmp_path)
        assert not report.ok and "main.py" in report.error


class TestAdapterBehavioralChecks:
    def _adapter(self, tmp_path, main_src: str, name="astrbot_plugin_adap"):
        d = tmp_path / name
        d.mkdir()
        (d / "metadata.yaml").write_text(
            f"name: {name}\ndesc: x\nversion: 0.1.0\nauthor: t\n",
            encoding="utf-8",
        )
        (d / "requirements.txt").write_text("#\n", encoding="utf-8")
        (d / "main.py").write_text(main_src, encoding="utf-8")
        return d

    def test_fix35_get_sender_id_warns(self, tmp_path):
        src = """import asyncio
from astrbot.api.platform import Platform, PlatformMetadata
from astrbot.api.star import Context, Star
from astrbot.core.platform.register import register_platform_adapter
from astrbot.api.event import MessageChain

@register_platform_adapter("x", "x")
class X(Platform):
    def meta(self):
        return PlatformMetadata(name="x", desc="x", id="x")
    async def run(self):
        await asyncio.sleep(1)
    async def send_by_session(self, session, message_chain: MessageChain):
        pass

class XPlugin(Star):
    def __init__(self, context: Context):
        super().__init__(context)

async def send(msg):
    await client.send_text(self.get_sender_id(), msg)  # no get_session_id
"""
        report = review_adapter_directory(self._adapter(tmp_path, src))
        rules = [f.rule for f in report.findings]
        assert "FIX-35" in rules
        assert report.ok

    def test_fix35_session_fallback_no_warning(self, tmp_path):
        src = """import asyncio
from astrbot.api.platform import Platform, PlatformMetadata
from astrbot.api.star import Context, Star
from astrbot.core.platform.register import register_platform_adapter
from astrbot.api.event import MessageChain

@register_platform_adapter("x", "x")
class X(Platform):
    def meta(self):
        return PlatformMetadata(name="x", desc="x", id="x")
    async def run(self):
        await asyncio.sleep(1)
    async def send_by_session(self, session, message_chain: MessageChain):
        pass

class XPlugin(Star):
    def __init__(self, context: Context):
        super().__init__(context)

async def send(msg):
    sid = self.get_session_id() or self.get_sender_id()
    await client.send_text(sid, msg)
"""
        report = review_adapter_directory(self._adapter(tmp_path, src))
        assert "FIX-35" not in [f.rule for f in report.findings]

    def test_self_id_set_clears_fix36(self, tmp_path):
        src = """import asyncio
from astrbot.api.platform import AstrBotMessage, Platform, PlatformMetadata
from astrbot.api.star import Context, Star
from astrbot.core.platform.register import register_platform_adapter
from astrbot.api.event import MessageChain

@register_platform_adapter("x", "x")
class X(Platform):
    def meta(self):
        return PlatformMetadata(name="x", desc="x", id="x")
    async def run(self):
        await asyncio.sleep(1)
    async def send_by_session(self, session, message_chain: MessageChain):
        pass

class XPlugin(Star):
    def __init__(self, context: Context):
        super().__init__(context)

def convert():
    abm = AstrBotMessage(...)
    abm.self_id = "wxid_xxx"
"""
        report = review_adapter_directory(self._adapter(tmp_path, src))
        rules = [f.rule for f in report.findings]
        assert "FIX-36" not in rules

    def test_self_id_missing_warns(self, tmp_path):
        src = """import asyncio
from astrbot.api.platform import AstrBotMessage, Platform, PlatformMetadata
from astrbot.api.star import Context, Star
from astrbot.core.platform.register import register_platform_adapter
from astrbot.api.event import MessageChain

@register_platform_adapter("x", "x")
class X(Platform):
    def meta(self):
        return PlatformMetadata(name="x", desc="x", id="x")
    async def run(self):
        await asyncio.sleep(1)
    async def send_by_session(self, session, message_chain: MessageChain):
        pass

class XPlugin(Star):
    def __init__(self, context: Context):
        super().__init__(context)

def convert():
    abm = AstrBotMessage(...)
    # no self_id set
"""
        report = review_adapter_directory(self._adapter(tmp_path, src))
        rules = [f.rule for f in report.findings]
        assert "FIX-36" in rules


class TestAdapterFix32Collision:
    def _adapter(self, tmp_path, tmpl_keys):
        d = tmp_path / "astrbot_plugin_col"
        d.mkdir()
        (d / "metadata.yaml").write_text(
            "name: astrbot_plugin_col\ndesc: x\nversion: 0.1.0\nauthor: t\n",
            encoding="utf-8",
        )
        (d / "requirements.txt").write_text("#\n", encoding="utf-8")
        tmpl = ", ".join(f'"{k}": ""' for k in tmpl_keys)
        (d / "main.py").write_text(
            f"""import asyncio
from astrbot.api.platform import Platform, PlatformMetadata
from astrbot.api.star import Context, Star
from astrbot.core.platform.register import register_platform_adapter
from astrbot.api.event import MessageChain

@register_platform_adapter("col", "col", default_config_tmpl={{{tmpl}}})
class Col(Platform):
    def meta(self):
        return PlatformMetadata(name="col", description="x", id="col")
    async def run(self):
        await asyncio.sleep(1)
    async def send_by_session(self, session, message_chain: MessageChain):
        pass

class ColPlugin(Star):
    def __init__(self, context: Context):
        super().__init__(context)
""",
            encoding="utf-8",
        )
        return d

    def test_builtin_port_collision_warns(self, tmp_path):
        report = review_adapter_directory(self._adapter(tmp_path, ["port", "token"]))
        warns = [f.rule for f in report.findings if f.severity == "warning"]
        assert "FIX-32" in warns
        # no error → still passes ok
        assert report.ok

    def test_prefixed_fields_clean(self, tmp_path):
        report = review_adapter_directory(self._adapter(tmp_path, ["xx_port", "xx_token"]))
        assert "FIX-32" not in [f.rule for f in report.findings]


class TestFix39AdapterDataRoot:
    def test_adapter_wxid_cache_on_data_root_flagged(self, tmp_path):
        src = (
            "import os\n"
            "from astrbot.api.platform import Platform, PlatformMetadata, register_platform_adapter\n"
            "from astrbot.api.star import Context, Star\n"
            "from astrbot.core.utils.astrbot_path import get_astrbot_data_path\n"
            "@register_platform_adapter('flow', 'Flow')\n"
            "class FlowPlatform(Platform):\n"
            "    def meta(self):\n"
            "        return PlatformMetadata()\n"
            "    def run(self):\n"
            "        pass\n"
            "    async def send_by_session(self, session_id, message, **kwargs):\n"
            "        pass\n"
            "    def cache_path(self):\n"
            "        return os.path.join(get_astrbot_data_path(), 'flowbot_adapter_bot_wxid')\n"
            "class FlowPlugin(Star):\n"
            "    def __init__(self, context: Context):\n"
            "        super().__init__(context)\n"
        )
        report = review_adapter_directory(_write_adapter(tmp_path, src))
        assert "FIX-39" in [f.rule for f in report.findings]


class TestToolSchemaRoot:
    """FIX-40: non-object root raises ValueError on Anthropic since AstrBot 4.29.0."""

    @staticmethod
    def _plugin(main_src: str):
        import pathlib
        import tempfile

        d = pathlib.Path(tempfile.mkdtemp())
        (d / "metadata.yaml").write_text(
            "name: astrbot_plugin_t\ndesc: d\nversion: '1.0'\nauthor: a\n"
        )
        (d / "main.py").write_text(main_src)
        return d

    def test_flags_non_object_root(self):
        from runtime.review_static import review_plugin_directory

        d = self._plugin('TOOL_PARAMS = {"type": "array", "properties": {}}\n')
        r = review_plugin_directory(d)
        hits = [f for f in r.findings if f.rule == "FIX-40"]
        assert len(hits) == 1
        assert hits[0].severity == "error"
        assert "object root" in hits[0].message

    def test_flags_non_object_in_function_tool_call(self):
        from runtime.review_static import review_plugin_directory

        d = self._plugin(
            "from astrbot.core.agent.tool import FunctionTool\n"
            "t = FunctionTool(name='x', parameters={'type': 'string', 'properties': {}}, "
            "description='d', handler=None)\n"
        )
        r = review_plugin_directory(d)
        assert [f for f in r.findings if f.rule == "FIX-40"]

    def test_accepts_object_root(self):
        from runtime.review_static import review_plugin_directory

        d = self._plugin(
            'TOOL_PARAMS = {"type": "object", "properties": {"a": {"type": "string"}}}\n'
        )
        assert not [f for f in review_plugin_directory(d).findings if f.rule == "FIX-40"]

    def test_accepts_omitted_type(self):
        from runtime.review_static import review_plugin_directory

        d = self._plugin('TOOL_PARAMS = {"properties": {"a": {"type": "string"}}}\n')
        assert not [f for f in review_plugin_directory(d).findings if f.rule == "FIX-40"]


class TestLlmToolDecoratorKwargs:
    """FIX-43: `@filter.llm_tool(...)` silently drops every decorator kwarg."""

    @staticmethod
    def _plugin(main_src: str):
        import pathlib
        import tempfile

        d = pathlib.Path(tempfile.mkdtemp())
        (d / "metadata.yaml").write_text(
            "name: astrbot_plugin_t\ndesc: d\nversion: '1.0'\nauthor: a\n"
        )
        (d / "main.py").write_text(main_src)
        return d

    def test_flags_parameters_kwarg(self):
        from runtime.review_static import review_plugin_directory

        d = self._plugin(
            "from astrbot.api.event import filter\n"
            "class P:\n"
            "    @filter.llm_tool(parameters={'type': 'object', 'properties': {}})\n"
            "    async def t(self, event):\n"
            '        """x\n\n        Args:\n            a(string): b\n        """\n'
        )
        hits = [f for f in review_plugin_directory(d).findings if f.rule == "FIX-43"]
        assert len(hits) == 1
        assert hits[0].severity == "error"
        assert "parameters" in hits[0].message

    def test_flags_multiple_ignored_kwargs(self):
        from runtime.review_static import review_plugin_directory

        d = self._plugin(
            "from astrbot.api.event import filter\n"
            "@filter.llm_tool(name='x', description='d')\n"
            "async def t(event):\n"
            "    pass\n"
        )
        r = review_plugin_directory(d)
        assert [f for f in r.findings if f.rule == "FIX-43"]

    def test_accepts_bare_decorator(self):
        from runtime.review_static import review_plugin_directory

        d = self._plugin(
            "from astrbot.api.event import filter\n"
            "class P:\n"
            "    @filter.llm_tool\n"
            "    async def t(self, event):\n"
            "        pass\n"
        )
        assert not [f for f in review_plugin_directory(d).findings if f.rule == "FIX-43"]

    def test_ignores_other_decorators(self):
        from runtime.review_static import review_plugin_directory

        d = self._plugin(
            "from astrbot.api.event import filter\n"
            "@filter.command('hi')\n"
            "async def t(event):\n"
            "    pass\n"
        )
        assert not [f for f in review_plugin_directory(d).findings if f.rule == "FIX-43"]

    def test_ignores_unrelated_dict(self):
        from runtime.review_static import review_plugin_directory

        d = self._plugin('OTHER_SCHEMA = {"type": "array"}\n')
        assert not [f for f in review_plugin_directory(d).findings if f.rule == "FIX-40"]


class TestViewsContract:
    """FIX-42: 4.30 View API misuse that raises ValueError at runtime."""

    @staticmethod
    def _plugin(main_src: str):
        import pathlib
        import tempfile

        d = pathlib.Path(tempfile.mkdtemp())
        (d / "metadata.yaml").write_text(
            "name: astrbot_plugin_t\ndesc: d\nversion: '1.0'\nauthor: a\n"
        )
        (d / "main.py").write_text(main_src)
        return d

    def _hits(self, src: str):
        from runtime.review_static import review_plugin_directory

        return [
            f for f in review_plugin_directory(self._plugin(src)).findings if f.rule == "FIX-42"
        ]

    def test_flags_create_without_text(self):
        hits = self._hits(
            "class P:\n"
            "    @filter.command('c')\n"
            "    async def c(self, event):\n"
            "        yield event.view_result(name='card', data={'a': 1})\n"
        )
        assert len(hits) == 1
        assert hits[0].severity == "error"
        assert "text" in hits[0].message

    def test_flags_blank_text(self):
        hits = self._hits(
            "class P:\n"
            "    async def c(self, event):\n"
            "        yield event.view_result(name='card', data={}, text='   ')\n"
        )
        assert len(hits) == 1

    def test_flags_update_with_text(self):
        hits = self._hits(
            "class P:\n"
            "    async def c(self, event):\n"
            "        yield event.view_result(data={'a': 2}, text='nope')\n"
        )
        assert len(hits) == 1
        assert "update" in hits[0].message

    def test_flags_update_with_title(self):
        hits = self._hits(
            "class P:\n"
            "    async def c(self, event):\n"
            "        yield event.view_result(data={'a': 2}, title='T')\n"
        )
        assert len(hits) == 1

    def test_flags_ui_action_with_button_interaction(self):
        hits = self._hits(
            "from astrbot.api.event import filter\n"
            "from astrbot.api.message_components import ButtonInteraction\n"
            "class P:\n"
            "    @filter.ui_action('x:y')\n"
            "    async def c(self, event):\n"
            "        bi = event.get_button_interaction()\n"
            "        yield event.view_result(data={})\n"
        )
        assert len(hits) == 1
        assert "ui_action" in hits[0].message

    def test_accepts_valid_create(self):
        assert not self._hits(
            "class P:\n"
            "    async def c(self, event):\n"
            "        yield event.view_result(name='card', data={'a': 1}, text='ok')\n"
        )

    def test_accepts_valid_update(self):
        assert not self._hits(
            "class P:\n"
            "    async def c(self, event):\n"
            "        yield event.view_result(data={'a': 3})\n"
        )

    def test_accepts_button_action_alone(self):
        assert not self._hits(
            "from astrbot.api.message_components import ButtonInteraction\n"
            "class P:\n"
            "    @filter.button_action('x:y')\n"
            "    async def c(self, event):\n"
            "        yield event.plain_result('ok')\n"
        )
