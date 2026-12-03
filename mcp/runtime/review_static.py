# [RUNTIME] AST-based static reviewer: deterministic checks mapped to FIX rules.
"""
Codified reviewer for AstrBot plugins (review/auto-fix-guide.md as executable
checks). Pure logic — no HTTP, no AstrBot instance — so it runs anywhere and
is fully unit-testable.

Scope: only checks that are *statically decidable* are implemented; judgment
calls (architecture, naming quality, business logic) stay with the LLM review
workflow (Phase A/B). Each finding links a FIX rule id so agents can jump to
review/auto-fix-guide.md for the fix pattern.

Severity:
  error   — will break at import/load/runtime (blocks install)
  warning — violates a mandatory skill rule; likely broken behavior
  info    — hygiene (unused imports, style-level rules)
"""

from __future__ import annotations

import ast
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from .contracts import (
    ADAPTER_CONFIG_CORE_BUILTIN_KEYS,
    ADAPTER_CONFIG_CORE_INJECTED_KEYS,
    ADAPTER_PLATFORM_RESERVED_ATTRS,
    ADAPTER_REQUIRED_METHODS,
    ASTRBOT_BUNDLED,
    DEPRECATED_FILTER_ATTRS,
    FILTER_ATTR_KNOWN,
    GENERIC_PKG_NAMES,
    STDLIB_TOP_LEVEL,
    WRONG_FROM_API,
    WRONG_IMPORT_MODULES,
)

# First path segment after get_astrbot_data_path() that is not a FIX-39 hit.
# plugin_data = correct plugin root; others = core system dirs (read-only for plugins).
_DATA_PATH_OK_ROOTS = frozenset({"plugin_data", "logs", "metadata", "plugins", "config", "temp"})

# Re-export names used by tests / external callers
_STDLIB_HINT = STDLIB_TOP_LEVEL
_ASTRBOT_BUNDLED = ASTRBOT_BUNDLED


def _call_func_name(func: ast.AST) -> str:
    if isinstance(func, ast.Name):
        return func.id
    if isinstance(func, ast.Attribute):
        return func.attr
    return ""


def _is_data_path_call(node: ast.AST) -> bool:
    return isinstance(node, ast.Call) and _call_func_name(node.func) == "get_astrbot_data_path"


def _node_text(node: ast.AST) -> str:
    """Short source-ish text for a node; `ast.unparse` is 3.9+ but tooling allows 3.10."""
    try:
        return ast.unparse(node)
    except Exception:  # noqa: BLE001 — message text must never break the scan
        return type(node).__name__


def _const_str(node: ast.AST) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    return None


def _first_path_segment(literal: str) -> str:
    return literal.replace("\\", "/").split("/")[0]


def scan_tool_schema_root(rel: str, tree: ast.AST) -> list[Finding]:
    """FIX-40: an LLM tool whose parameters root type is not `object`.

    `ToolSet.anthropic_schema()` raises
    ``ValueError: Anthropic tool '<name>' input schema must have an object root.``
    (AstrBot >=4.29.0, #10520). Before that it silently dropped every constraint
    except properties/required, so the bug only shows up on new cores.
    """
    findings: list[Finding] = []
    hint = (
        'Declare tool parameters as {"type": "object", "properties": {...}}. '
        "A non-object root (list/string/array) raises ValueError on Anthropic "
        "providers since AstrBot 4.29.0 (FIX-40)."
    )

    def check_dict(node: ast.AST, lineno: int) -> None:
        if not isinstance(node, ast.Dict):
            return
        root_type = None
        seen_keys: set[str] = set()
        for key, value in zip(node.keys, node.values, strict=False):
            k = _const_str(key) if isinstance(key, ast.Constant) else None
            if k is None:
                continue
            seen_keys.add(k)
            if k == "type":
                root_type = _const_str(value)
        if root_type is not None and root_type != "object":
            findings.append(
                Finding(
                    "FIX-40",
                    "error",
                    rel,
                    lineno,
                    f'tool parameters root `"type": "{root_type}"` — Anthropic requires '
                    "an object root",
                    hint,
                )
            )

    for node in ast.walk(tree):
        # FunctionTool(..., parameters={...}) / FunctionTool(parameters=TOOL_PARAMS)
        if isinstance(node, ast.Call) and _call_func_name(node.func) == "FunctionTool":
            for kw in node.keywords:
                if kw.arg == "parameters" and isinstance(kw.value, ast.Dict):
                    check_dict(kw.value, getattr(kw.value, "lineno", node.lineno))
        # module-level TOOL_PARAMS = {...} used by add_llm_tools
        elif isinstance(node, ast.Assign) and isinstance(node.value, ast.Dict):
            targets = [t.id for t in node.targets if isinstance(t, ast.Name)]
            if any("PARAM" in t.upper() or "SCHEMA" in t.upper() for t in targets):
                d = node.value
                keys = {_const_str(k) for k in d.keys if isinstance(k, ast.Constant)}
                if "properties" in keys:  # looks like a tool param schema
                    check_dict(d, getattr(d, "lineno", node.lineno))
    return findings


def scan_views_contract(rel: str, tree: ast.AST) -> list[Finding]:
    """FIX-42: plugin View usage that cannot work on AstrBot 4.30+.

    Catches three mistakes that only surface at runtime:
      1. `@filter.ui_action` delegating to `get_button_interaction()` without a
         matching `@filter.button_action` — `ui_action` matches View actions only.
      2. `event.view_result(name=...)` without a non-empty `text=` — core raises
         ``ValueError: Creating a view requires a name and fallback text.``
      3. `event.view_result(...)` update calls (no `name=`) passing `text=` or
         `title=` — core raises ``ValueError: A view update cannot replace ...``.
    """
    findings: list[Finding] = []
    has_ui_action = False
    has_button_action = False
    has_button_usage = False
    view_result_calls: list[ast.Call] = []

    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and node.attr == "ui_action":
            has_ui_action = True
        if isinstance(node, ast.Attribute) and node.attr == "button_action":
            has_button_action = True
        if isinstance(node, ast.Attribute) and node.attr == "get_button_interaction":
            has_button_usage = True
        if isinstance(node, ast.Call) and _call_func_name(node.func) == "view_result":
            view_result_calls.append(node)

    if has_ui_action and has_button_usage and not has_button_action:
        findings.append(
            Finding(
                "FIX-42",
                "error",
                rel,
                0,
                "`filter.ui_action` delegating to `get_button_interaction()` — these "
                "are separate surfaces",
                "`@filter.ui_action` matches plugin View actions (UIInteraction) "
                "ONLY. Portable buttons need `@filter.button_action` + "
                "`event.get_button_interaction()` (FIX-42).",
            )
        )

    for call in view_result_calls:
        kw = {k.arg: k.value for k in call.keywords}
        name_node = kw.get("name")
        text_node = kw.get("text")
        creating = name_node is not None and not (
            isinstance(name_node, ast.Constant) and name_node.value is None
        )
        text_literal = _const_str(text_node) if isinstance(text_node, ast.Constant) else None
        if creating:
            if text_node is None or (text_literal is not None and not text_literal.strip()):
                findings.append(
                    Finding(
                        "FIX-42",
                        "error",
                        rel,
                        getattr(call, "lineno", 0),
                        "view_result(name=...) without a non-empty `text=`",
                        "Creating a card requires fallback text: "
                        'event.view_result(name="x", data={...}, text="..."). '
                        "`text` is what the model sees and what platforms without "
                        "support_ui_interaction render (FIX-42).",
                    )
                )
        else:
            if text_node is not None:
                findings.append(
                    Finding(
                        "FIX-42",
                        "error",
                        rel,
                        getattr(call, "lineno", 0),
                        "view_result() update call passes `text=`",
                        "Omitting `name` means UPDATE, which must not replace the "
                        "tool's text result or title - core raises ValueError. Pass "
                        "only `data=` on updates (FIX-42).",
                    )
                )
            if kw.get("title") is not None:
                findings.append(
                    Finding(
                        "FIX-42",
                        "error",
                        rel,
                        getattr(call, "lineno", 0),
                        "view_result() update call passes `title=`",
                        "Update mode cannot replace its title - core raises "
                        "ValueError. `title` is only valid when creating with "
                        "`name=` (FIX-42).",
                    )
                )
    return findings


def scan_llm_tool_decorator_kwargs(rel: str, tree: ast.AST) -> list[Finding]:
    """FIX-43: `@filter.llm_tool(...)` given kwargs the decorator silently ignores.

    The decorator builds the tool schema from the docstring `Args:` block and accepts
    no other configuration. `parameters=` / `description=` / `name=` on the decorator
    are dropped without a warning, so the tool ships with an empty or wrong schema and
    the model never sees the arguments — the failure looks like an LLM problem, not a
    code problem. Manual schema control requires `FunctionTool(...)` + add_llm_tools().
    """
    findings: list[Finding] = []
    hint = (
        "`@filter.llm_tool` reads only the docstring `Args:` block and silently ignores "
        "extra kwargs. Remove them, or switch to a `FunctionTool` subclass + "
        "add_llm_tools() when you need an explicit schema (FIX-43)."
    )
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or _call_func_name(node.func) != "llm_tool":
            continue
        ignored = sorted(kw.arg for kw in node.keywords if kw.arg)
        if not ignored:
            continue
        findings.append(
            Finding(
                "FIX-43",
                "error",
                rel,
                node.lineno,
                "`@filter.llm_tool` ignores decorator kwargs "
                f"{', '.join(ignored)} — the parameter schema comes from the docstring",
                hint,
            )
        )
    return findings


# Names that yield the AstrBot *data root*, i.e. `<data>/` — never a plugin directory.
_DATA_ROOT_CALLS = frozenset({"get_astrbot_data_path"})
# Names that yield the `plugin_data` level — still missing the plugin name.
_PLUGIN_DATA_LEVEL_CALLS = frozenset({"get_astrbot_plugin_data_path"})
# `StarTools.get_data_dir(...)` already returns `<data>/plugin_data/<plugin_name>`.
_PLUGIN_DIR_CALLS = frozenset({"get_data_dir"})


def _data_root_kind(node: ast.AST, aliases: dict[str, str]) -> str | None:
    """Classify an expression whose value is a path under `data/`.

    Returns ``"data"`` (the data root), ``"plugin_data"`` (the plugin_data level) or
    ``None`` when the expression says nothing about the data root. Aliases are resolved
    one hop deep, which covers the ``root = get_astrbot_data_path()`` style that the
    previous literal-only matcher missed.
    """
    if isinstance(node, ast.Call):
        fname = _call_func_name(node.func)
        if fname in _DATA_ROOT_CALLS:
            return "data"
        if fname in _PLUGIN_DATA_LEVEL_CALLS:
            return "plugin_data"
        if fname == "Path" and node.args:
            return _data_root_kind(node.args[0], aliases)
        return None
    if isinstance(node, ast.Name):
        return aliases.get(node.id)
    return None


def _scan_data_root_paths(rel: str, tree: ast.AST) -> list[Finding]:
    """FIX-39: plugin files placed on the AstrBot data root instead of plugin_data.

    Three outcomes, because the old literal-only matcher silently skipped most real
    code (assign-then-join, `Path(...)`, f-strings) and so passed builds that would be
    rejected by marketplace LLM Guard:

    * ``warning`` — a literal first segment that is not a known system dir, i.e. a file
      that provably lands on the data root;
    * ``info`` — the data root is used but the segment cannot be resolved statically
      (variable, f-string, `Path(__file__)` tricks). Reported so a reviewer looks,
      rather than passing silently;
    * nothing — the path goes through `plugin_data`, `StarTools.get_data_dir()`, or a
      core system dir that plugins may read.
    """
    findings: list[Finding] = []
    hint = (
        "Store plugin persistent files under data/plugin_data/<plugin_name>/ — "
        "StarTools.get_data_dir(), StarTools.get_data_dir(plugin_name), or "
        "Path(get_astrbot_plugin_data_path()) / plugin_name. Data-root bare files fail "
        "marketplace LLM Guard (FIX-39)."
    )
    unresolved_hint = (
        "The data root is joined with a segment that cannot be resolved statically. "
        "Persistent plugin files must land under data/plugin_data/<plugin_name>/; if this "
        "path does not, move it (FIX-39). Reads of core dirs (logs/, config/) are fine."
    )

    # One hop of aliasing is enough: `root = get_astrbot_data_path()` then `root / "x"`.
    # Deeper chains are rare and the fallback below still reports them as unresolved.
    aliases: dict[str, str] = {}
    for node in ast.walk(tree):
        if not isinstance(node, ast.Assign) or not isinstance(node.value, ast.AST):
            continue
        value = node.value
        if isinstance(value, ast.Call) and _call_func_name(value.func) == "Path" and value.args:
            value = value.args[0]
        if isinstance(value, ast.Call):
            fname = _call_func_name(value.func)
            if fname in _DATA_ROOT_CALLS:
                kind = "data"
            elif fname in _PLUGIN_DATA_LEVEL_CALLS:
                kind = "plugin_data"
            else:
                continue
            for target in node.targets:
                if isinstance(target, ast.Name):
                    aliases[target.id] = kind

    def judge(seg_node: ast.AST | None, line: int, shown: str, *, plugin_data_ok: bool) -> None:
        if seg_node is None:
            findings.append(
                Finding(
                    "FIX-39",
                    "info",
                    rel,
                    line,
                    "`get_astrbot_data_path()` result is passed around without a static "
                    "segment — cannot verify it lands in plugin_data",
                    unresolved_hint,
                )
            )
            return
        lit = _const_str(seg_node)
        if lit is None:
            findings.append(
                Finding(
                    "FIX-39",
                    "info",
                    rel,
                    line,
                    f"data-root path joined with non-literal `{shown}` — cannot verify "
                    "it lands in plugin_data",
                    unresolved_hint,
                )
            )
            return
        first = _first_path_segment(lit)
        if first == "plugin_data" and plugin_data_ok:
            return
        if first in _DATA_PATH_OK_ROOTS and first != "plugin_data":
            return
        if first in (None, "."):
            return
        findings.append(
            Finding(
                "FIX-39",
                "warning",
                rel,
                line,
                f"`get_astrbot_data_path()` joined with `{lit}` — plugin file would land "
                "on the AstrBot data root",
                hint,
            )
        )

    for node in ast.walk(tree):
        # os.path.join(root, seg, ...) / posixpath.join(...)
        if isinstance(node, ast.Call) and _call_func_name(node.func) == "join":
            args = list(node.args)
            if len(args) >= 2:
                kind = _data_root_kind(args[0], aliases)
                if kind == "data":
                    judge(args[1], node.lineno, _node_text(args[1]), plugin_data_ok=True)
                elif kind == "plugin_data" and _const_str(args[1]) is None:
                    # identical judgement to the `/` form below: a literal cannot be told
                    # apart from a plugin name, but a variable certainly is not one
                    judge(args[1], node.lineno, _node_text(args[1]), plugin_data_ok=True)

        # root / "seg" / ...  (left-assoc: the innermost division carries the root)
        elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
            kind = _data_root_kind(node.left, aliases)
            if kind == "data":
                judge(node.right, node.lineno, _node_text(node.right), plugin_data_ok=True)
            elif kind == "plugin_data":
                # `plugin_data/<plugin_name>/…` and `plugin_data/<file>` are the same AST,
                # so only a non-literal first segment is clearly unverifiable. A literal
                # cannot be told apart from a plugin name without guessing, and a wrong
                # guess here is a false positive on correct code.
                lit = _const_str(node.right)
                if lit is None:
                    judge(node.right, node.lineno, _node_text(node.right), plugin_data_ok=True)

        # `StarTools.get_data_dir(...)` needs no check: core appends the plugin name.
    return findings


def _decorator_attr(node: ast.AST) -> str:
    """Last attribute of a decorator call/name, e.g. `filter.command` -> "command"."""
    if isinstance(node, ast.Call):
        node = node.func
    if isinstance(node, ast.Attribute):
        return node.attr
    return _call_func_name(node)


# Module/level attribute chunks that read like a credential.
_SECRET_NAME_RE = re.compile(r"(api[_-]?key|secret|token|password|passwd|access[_-]?key)$", re.I)
# Short literals that are obviously placeholders rather than real credentials.
_PLACEHOLDER_RE = re.compile(r"^(|x+|\*+|changeme|your[_-]?.*|<.*>|\$\{.*\})$", re.I)
_ABS_PATH_PREFIXES = ("/tmp/", "/var/", "/home/", "/Users/", "/opt/", "/etc/", "/data/", "C:\\")


def scan_common_antipatterns(rel: str, tree: ast.AST) -> list[Finding]:
    """FIX-05 / FIX-08 / FIX-09 / FIX-11 / FIX-14 — the rules that used to live only in prose.

    Each block is intentionally narrow: it matches the shape shown in `auto-fix-guide.md`
    and stays silent on anything ambiguous, because a false positive here costs more than
    the missed case.
    """
    findings: list[Finding] = []

    def flag(rule: str, severity: str, line: int, message: str, hint: str) -> None:
        findings.append(Finding(rule, severity, rel, line, message, hint))

    # ── FIX-05: `@filter.llm_tool` stacked with `@filter.permission_type` ──
    # Core cannot enforce a permission on an LLM tool: the call arrives from the model, not
    # from a user command, so the decorator combination never gates anything.
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        names = {_decorator_attr(d) for d in node.decorator_list}
        if "llm_tool" in names and "permission_type" in names:
            flag(
                "FIX-05",
                "warning",
                node.lineno,
                f"`{node.name}` combines `@filter.llm_tool` with `@filter.permission_type`",
                "Permission filters gate user commands, not model tool calls. Drop "
                "`permission_type` and validate inside the tool (FIX-05).",
            )

    # ── FIX-14: `@filter.command_group` applied to a class ──
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):
            if any(_decorator_attr(d) == "command_group" for d in node.decorator_list):
                flag(
                    "FIX-14",
                    "error",
                    node.lineno,
                    f"`@filter.command_group` decorates class `{node.name}`",
                    "command_group must decorate a function (`def math(): pass`), then attach "
                    "sub-commands to that function object (FIX-14).",
                )

    # ── FIX-08: credential-looking literal assigned to a module/instance name ──
    for node in ast.walk(tree):
        if not isinstance(node, (ast.Assign, ast.AnnAssign)):
            continue
        value = node.value
        if not (isinstance(value, ast.Constant) and isinstance(value.value, str)):
            continue
        targets = node.targets if isinstance(node, ast.Assign) else [node.target]
        for target in targets:
            name = (
                target.id
                if isinstance(target, ast.Name)
                else (target.attr if isinstance(target, ast.Attribute) else "")
            )
            if not name or not _SECRET_NAME_RE.search(name):
                continue
            literal = value.value
            if len(literal) < 8 or _PLACEHOLDER_RE.match(literal):
                continue
            flag(
                "FIX-08",
                "warning",
                node.lineno,
                f"`{name}` is assigned a hardcoded literal",
                "Read credentials from `self.config` so they stay out of the repository and "
                "the marketplace package (FIX-08).",
            )

    # ── FIX-09: absolute host path baked into the source ──
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Constant) and isinstance(node.value, str)):
            continue
        literal = node.value
        if len(literal) > 1 and any(literal.startswith(p) for p in _ABS_PATH_PREFIXES):
            flag(
                "FIX-09",
                "info",
                node.lineno,
                f"hardcoded absolute path `{literal}`",
                "Resolve paths at runtime: StarTools.get_data_dir() for plugin data, "
                "pathlib for resources shipped inside the plugin (FIX-09).",
            )

    # ── FIX-11: `open(...)` outside a `with` block ──
    # `withitem.context_expr` is what carries the call; collecting call nodes directly is
    # the only shape that can be compared by identity later.
    with_bound: set[int] = {
        id(item.context_expr)
        for node in ast.walk(tree)
        if isinstance(node, (ast.With, ast.AsyncWith))
        for item in node.items
    }
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or _call_func_name(node.func) != "open":
            continue
        if id(node) in with_bound:
            continue
        if not node.args or not isinstance(node.args[0], ast.Constant):
            continue
        flag(
            "FIX-11",
            "info",
            node.lineno,
            "`open()` is not managed by a `with` block",
            "Use `with open(...) as f:` — an early return or exception leaks the handle (FIX-11).",
        )

    return findings


def scan_data_root_paths(rel: str, tree: ast.AST) -> list[Finding]:
    """FIX-39 entry point (see `_scan_data_root_paths` for the three-tier rules)."""
    return _scan_data_root_paths(rel, tree)


@dataclass
class Finding:
    rule: str  # FIX-xx or META-xx / REQ-xx
    severity: str  # error | warning | info
    file: str
    line: int
    message: str
    hint: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ReviewReport:
    ok: bool = True
    plugin_dir: str = ""
    files_checked: int = 0
    findings: list[Finding] = field(default_factory=list)
    counts: dict[str, int] = field(default_factory=dict)
    error: str | None = None

    def add(self, f: Finding) -> None:
        self.findings.append(f)

    def finalize(self) -> ReviewReport:
        self.counts = {"error": 0, "warning": 0, "info": 0}
        for f in self.findings:
            self.counts[f.severity] = self.counts.get(f.severity, 0) + 1
        self.ok = self.counts["error"] == 0
        # stable order: severity then file/line
        sev_rank = {"error": 0, "warning": 1, "info": 2}
        self.findings.sort(key=lambda f: (sev_rank.get(f.severity, 9), f.file, f.line))
        return self

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "plugin_dir": self.plugin_dir,
            "files_checked": self.files_checked,
            "counts": self.counts,
            "findings": [f.to_dict() for f in self.findings],
            "error": self.error,
        }


# ── per-file AST checks ────────────────────────────────────────


class _FileChecker(ast.NodeVisitor):
    def __init__(self, rel_path: str, tree: ast.AST, source: str) -> None:
        self.rel = rel_path
        self.tree = tree
        self.source = source
        self.findings: list[Finding] = []
        self.imported_names: dict[str, int] = {}  # name -> lineno
        self.used_names: set[str] = set()
        self.top_level_modules: set[str] = set()  # for requirements cross-check
        self.star_class_stack: list[bool] = []  # inside Star subclass?
        self.has_sys_path_insert = "sys.path.insert" in source

    def out(self, rule: str, sev: str, line: int, msg: str, hint: str = "") -> None:
        self.findings.append(Finding(rule, sev, self.rel, line, msg, hint))

    # -- imports --------------------------------------------------

    def visit_Import(self, node: ast.Import) -> None:
        for alias in node.names:
            top = alias.name.split(".")[0]
            self.top_level_modules.add(top)
            self.imported_names[alias.asname or top] = node.lineno
            if alias.name == "requests":
                self.out(
                    "FIX-04",
                    "error",
                    node.lineno,
                    "sync `requests` library imported",
                    "Use aiohttp or httpx (async) — requests blocks the event loop.",
                )
        self.generic_visit(node)

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        mod = node.module or ""
        if node.level == 0:
            self.top_level_modules.add(mod.split(".")[0])
        if mod in WRONG_IMPORT_MODULES:
            self.out(
                "FIX-00",
                "error",
                node.lineno,
                f"import from non-existent module `{mod}`",
                f"Correct: {WRONG_IMPORT_MODULES[mod]}",
            )
        if mod == "astrbot.api":
            for alias in node.names:
                if alias.name in WRONG_FROM_API:
                    self.out(
                        "FIX-00",
                        "error",
                        node.lineno,
                        f"`{alias.name}` is not importable from astrbot.api",
                        f"Correct: {WRONG_FROM_API[alias.name]}",
                    )
        if mod == "requests" or mod.startswith("requests."):
            self.out(
                "FIX-04",
                "error",
                node.lineno,
                "sync `requests` library imported",
                "Use aiohttp or httpx (async).",
            )
        for alias in node.names:
            if alias.name != "*":
                self.imported_names[alias.asname or alias.name] = node.lineno
        self.generic_visit(node)

    # -- name usage (for unused-import) ---------------------------

    def visit_Name(self, node: ast.Name) -> None:
        if isinstance(node.ctx, ast.Load):
            self.used_names.add(node.id)
        self.generic_visit(node)

    def visit_Attribute(self, node: ast.Attribute) -> None:
        # unknown/non-existent filter attrs: filter.on_keyword etc. (never existed)
        # Known surface is contracts.FILTER_ATTR_KNOWN (not a "removed in v4" list).
        if (
            isinstance(node.value, ast.Name)
            and node.value.id == "filter"
            and node.attr not in FILTER_ATTR_KNOWN
            and node.attr not in DEPRECATED_FILTER_ATTRS
        ):
            self.out(
                "FIX-21",
                "warning",
                node.lineno,
                f"unknown filter attribute `filter.{node.attr}` (never existed in AstrBot)",
                "Use verified filter.* only (command, event_message_type, regex, …); "
                "for keywords/match use event_message_type + Python matching.",
            )
        # StarTools.get_data_dir outside Star subclass
        if (
            isinstance(node.value, ast.Name)
            and node.value.id == "StarTools"
            and node.attr == "get_data_dir"
            and not (self.star_class_stack and self.star_class_stack[-1])
        ):
            self.out(
                "FIX-27",
                "warning",
                node.lineno,
                "StarTools.get_data_dir() called outside a Star subclass",
                "Call it in the plugin's Star __init__ and pass data_dir to services.",
            )
        # register_llm_tool deprecated
        if node.attr == "register_llm_tool":
            self.out(
                "FIX-13",
                "warning",
                node.lineno,
                "register_llm_tool() is deprecated",
                "Use the @filter.llm_tool decorator.",
            )
        self.generic_visit(node)

    # -- classes / functions --------------------------------------

    def _is_star_subclass(self, node: ast.ClassDef) -> bool:
        for base in node.bases:
            name = base.id if isinstance(base, ast.Name) else getattr(base, "attr", "")
            if name == "Star":
                return True
        return False

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        is_star = self._is_star_subclass(node)
        self.star_class_stack.append(is_star)

        if is_star:
            self._check_star_init(node)

        # FIX-20: dataclass mutable defaults
        if any(
            (isinstance(d, ast.Name) and d.id == "dataclass")
            or (isinstance(d, ast.Attribute) and d.attr == "dataclass")
            or (
                isinstance(d, ast.Call)
                and (
                    (isinstance(d.func, ast.Name) and d.func.id == "dataclass")
                    or (isinstance(d.func, ast.Attribute) and d.func.attr == "dataclass")
                )
            )
            for d in node.decorator_list
        ):
            for stmt in node.body:
                if isinstance(stmt, ast.AnnAssign) and isinstance(
                    stmt.value, (ast.Dict, ast.List, ast.Set)
                ):
                    self.out(
                        "FIX-20",
                        "error",
                        stmt.lineno,
                        "dataclass field with mutable literal default",
                        "Use field(default_factory=lambda: {...}) / field(default_factory=list).",
                    )

        self.generic_visit(node)
        self.star_class_stack.pop()

    def _check_star_init(self, node: ast.ClassDef) -> None:
        init = next(
            (
                s
                for s in node.body
                if isinstance(s, (ast.FunctionDef, ast.AsyncFunctionDef)) and s.name == "__init__"
            ),
            None,
        )
        if init is None:
            return
        args = [a.arg for a in init.args.args]  # includes self
        has_super = any(
            isinstance(n, ast.Call)
            and isinstance(n.func, ast.Attribute)
            and n.func.attr == "__init__"
            and isinstance(n.func.value, ast.Call)
            and isinstance(n.func.value.func, ast.Name)
            and n.func.value.func.id == "super"
            for n in ast.walk(init)
        )
        if not has_super:
            self.out(
                "FIX-01",
                "error",
                init.lineno,
                "Star subclass __init__ missing super().__init__(context)",
                "First line should be super().__init__(context).",
            )
        if "config" not in args:
            self.out(
                "FIX-22",
                "info",
                init.lineno,
                "__init__ does not accept `config: AstrBotConfig`",
                "Needed only if the plugin has _conf_schema.json; "
                "then also set self.config = config.",
            )

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._check_handler(node)
        self.generic_visit(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._check_handler(node)
        self.generic_visit(node)

    def _handler_decorators(self, node) -> list[str]:
        found = []
        for d in node.decorator_list:
            target = d.func if isinstance(d, ast.Call) else d
            if isinstance(target, ast.Attribute):
                found.append(target.attr)
        return found

    def _check_handler(self, node) -> None:
        decs = self._handler_decorators(node)
        # FIX-03: LLM hook signatures
        for hook in ("on_llm_request", "on_llm_response"):
            if hook in decs:
                args = [a.arg for a in node.args.args]
                if not isinstance(node, ast.AsyncFunctionDef):
                    self.out(
                        "FIX-03",
                        "error",
                        node.lineno,
                        f"`{hook}` handler must be async def",
                        "Use async def on_llm_request/response(self, event, req|resp).",
                    )
                # expect self, event, req/resp (3 params)
                if len(args) < 3:
                    self.out(
                        "FIX-03",
                        "error",
                        node.lineno,
                        f"`{hook}` signature too short {args} — need "
                        f"(self, event, {'req' if 'request' in hook else 'resp'})",
                        "See guides/listen-message-event.md hook section.",
                    )
                # yield forbidden in hooks — scan body for Yield
                for sub in ast.walk(node):
                    if isinstance(sub, ast.Yield) or isinstance(sub, ast.YieldFrom):
                        self.out(
                            "FIX-03",
                            "error",
                            getattr(sub, "lineno", node.lineno),
                            f"yield is forbidden inside `{hook}` — use event.send()",
                            "Hooks must not yield MessageEventResult.",
                        )
                        break
        if "command" in decs or "command_group" in decs:
            if not (
                node.body
                and isinstance(node.body[0], ast.Expr)
                and isinstance(node.body[0].value, ast.Constant)
                and isinstance(node.body[0].value.value, str)
            ):
                self.out(
                    "FIX-17",
                    "warning",
                    node.lineno,
                    f"@filter.command handler `{node.name}` missing docstring",
                    "Every @filter.command must have a docstring (shown in help).",
                )
            args = [a.arg for a in node.args.args]
            extra = [a for a in args if a not in ("self", "event")]
            if "command" in decs and extra:
                # H1-B: official typed params are legal (4.30.x smoke).
                # Constrain codegen: annotate structured params; free-text via message_str remainder.
                ann_map = {}
                for a in node.args.args:
                    if a.arg not in extra:
                        continue
                    ann = a.annotation
                    if ann is None:
                        ann_map[a.arg] = None
                    elif isinstance(ann, ast.Name):
                        ann_map[a.arg] = ann.id
                    elif isinstance(ann, ast.Constant) and isinstance(ann.value, str):
                        ann_map[a.arg] = ann.value
                    else:
                        ann_map[a.arg] = "other"
                untyped = [p for p, t in ann_map.items() if t is None]
                free_text = [p for p, t in ann_map.items() if t == "str"]
                structured = [p for p, t in ann_map.items() if t in ("int", "float", "bool")]
                if untyped:
                    self.out(
                        "FIX-02",
                        "warning",
                        node.lineno,
                        f"command handler `{node.name}` has untyped extra parameters {untyped}",
                        "H1-B: annotate structured params (int/float/bool) OR parse "
                        "free-text from event.message_str after stripping the command "
                        "prefix (message_str is full plaintext).",
                    )
                elif free_text and not structured:
                    self.out(
                        "FIX-02",
                        "warning",
                        node.lineno,
                        f"command handler `{node.name}` free-text str params {free_text}",
                        "H1-B: prefer event.message_str remainder (strip command token) "
                        "for prose args; typed str is OK only for single-token semantics.",
                    )
                elif structured and not free_text and not untyped:
                    self.out(
                        "FIX-02",
                        "info",
                        node.lineno,
                        f"command handler `{node.name}` uses typed structured params {structured}",
                        "H1-B: official-style typed params — allowed (AstrBot 4.30.x smoke).",
                    )
                else:
                    self.out(
                        "FIX-02",
                        "warning",
                        node.lineno,
                        f"command handler `{node.name}` mixed extra parameters {extra}",
                        "H1-B: do not mix styles; structured→typed, free-text→message_str remainder.",
                    )
            if "command" in decs and not isinstance(node, ast.AsyncFunctionDef):
                self.out(
                    "FIX-29",
                    "warning",
                    node.lineno,
                    f"command handler `{node.name}` is not async",
                    "Handlers should be `async def`.",
                )

    # -- return-type check for Tool.call --------------------------

    def check_tool_exec_result(self) -> None:
        if "ToolExecResult" in self.source:
            # find the usage line
            for i, ln in enumerate(self.source.splitlines(), 1):
                if "ToolExecResult" in ln and not ln.strip().startswith("#"):
                    self.out(
                        "FIX-07",
                        "warning",
                        i,
                        "ToolExecResult referenced",
                        "Tool.call() should return str on Python 3.12.",
                    )
                    break

    def check_unused_imports(self) -> None:
        # attribute roots count as usage: handled via visit_Name(Load)
        for name, lineno in self.imported_names.items():
            if name == "*":
                continue
            if name not in self.used_names and f"{name}." not in self.source:
                self.out(
                    "FIX-23",
                    "info",
                    lineno,
                    f"unused import `{name}`",
                    "Remove unused imports before review.",
                )

    def run(self) -> _FileChecker:
        self.visit(self.tree)
        self.check_tool_exec_result()
        self.check_unused_imports()
        self.findings.extend(scan_data_root_paths(self.rel, self.tree))
        self.findings.extend(scan_tool_schema_root(self.rel, self.tree))
        self.findings.extend(scan_llm_tool_decorator_kwargs(self.rel, self.tree))
        self.findings.extend(scan_views_contract(self.rel, self.tree))
        self.findings.extend(scan_common_antipatterns(self.rel, self.tree))
        return self


# ── metadata / requirements checks ─────────────────────────────

_META_REQUIRED = ("name", "desc", "version", "author")


def check_metadata(meta_path: Path, report: ReviewReport) -> dict[str, str]:
    rel = meta_path.name
    fields: dict[str, str] = {}
    if not meta_path.is_file():
        report.add(Finding("META-01", "error", rel, 0, "metadata.yaml missing"))
        return fields
    text = meta_path.read_text(encoding="utf-8", errors="replace")
    for key in (*_META_REQUIRED, "repo", "astrbot_version"):
        m = re.search(rf"(?m)^\s*{key}\s*:\s*[\"']?([^\n\"'#]+)", text)
        if m:
            fields[key] = m.group(1).strip()
    for key in _META_REQUIRED:
        if not fields.get(key):
            report.add(
                Finding(
                    "META-02",
                    "error",
                    rel,
                    0,
                    f"metadata.yaml missing required field `{key}`",
                )
            )
    name = fields.get("name", "")
    if name and not name.startswith("astrbot_plugin_"):
        report.add(
            Finding(
                "META-03",
                "warning",
                rel,
                0,
                f"plugin name `{name}` missing astrbot_plugin_ prefix",
                "Naming rule: astrbot_plugin_*, lowercase, no spaces.",
            )
        )
    if name and re.search(r"[A-Z\s]", name):
        report.add(
            Finding(
                "META-03",
                "warning",
                rel,
                0,
                f"plugin name `{name}` must be lowercase without spaces",
            )
        )
    # ── market identity (plugin-market spec 2026-11-25 §5, §7.1) ──
    # `plugin_id` is `${author}/${name}`. A slash in either half makes the id ambiguous and
    # the market rejects the record; the pair is also the install/update key, so renaming
    # either half later looks like a different plugin to every existing install.
    for key in ("name", "author"):
        val = fields.get(key, "")
        if "/" in val:
            report.add(
                Finding(
                    "META-05",
                    "warning",
                    rel,
                    0,
                    f"metadata `{key}` contains `/`: {val}",
                    "Plugin identity is `author/name`; a slash makes the market id "
                    "ambiguous and the record is rejected on publish.",
                )
            )

    repo = fields.get("repo", "")
    if repo and not re.match(
        r"^https://github\.com/[A-Za-z0-9_-]+/[A-Za-z0-9_-]+"
        r"(?:\.git|/tree/[A-Za-z0-9_-]+)?$",
        repo,
    ):
        report.add(
            Finding(
                "META-06",
                "warning",
                rel,
                0,
                f"`repo` is not a GitHub HTTPS repository URL: {repo}",
                "Allowed forms: https://github.com/<owner>/<repo>, with optional `.git` "
                "or `/tree/<branch>`. SSH, plain HTTP, non-GitHub and file/release links "
                "are rejected when publishing to the market.",
            )
        )

    # Deprecated since the market spec: the WebUI reads only `support_platforms`, so these
    # spellings parse fine and then silently display nothing.
    for legacy in ("support_platform", "platform"):
        if re.search(rf"(?m)^{legacy}\s*:", text):
            report.add(
                Finding(
                    "META-07",
                    "warning",
                    rel,
                    0,
                    f"legacy field `{legacy}` is ignored — use `support_platforms`",
                    "`support_platform` and `platform` are deprecated; only "
                    "`support_platforms` is read, so the declaration disappears silently.",
                )
            )

    av = fields.get("astrbot_version", "")
    # strip comparators to inspect the version literal itself (>=v4.16 → v4.16)
    av_literal = re.sub(r"^[<>=!~\s,]+", "", av)
    if av_literal.startswith("v"):
        report.add(
            Finding(
                "META-04",
                "warning",
                rel,
                0,
                f"astrbot_version `{av}` must be PEP 440 (no v prefix)",
                'e.g. ">=4.16" not ">=v4.16".',
            )
        )
    return fields


def check_requirements(plugin_dir: Path, all_modules: set[str], report: ReviewReport) -> None:
    req = plugin_dir / "requirements.txt"
    declared: set[str] = set()
    if req.is_file():
        for line in req.read_text(encoding="utf-8", errors="replace").splitlines():
            s = line.strip()
            if s and not s.startswith(("#", "-")):
                pkg = re.split(r"[<>=!~\[;]", s)[0].strip().lower()
                if pkg:
                    declared.add(pkg.replace("-", "_"))
    local_names = {p.stem for p in plugin_dir.glob("*.py")} | {
        p.name for p in plugin_dir.iterdir() if p.is_dir()
    }
    third_party = {
        m
        for m in all_modules
        if m
        and m not in _STDLIB_HINT
        and not m.startswith("astrbot")
        and m not in local_names
        and m.lower() not in _ASTRBOT_BUNDLED
    }
    missing = sorted(m for m in third_party if m.lower().replace("-", "_") not in declared)
    for m in missing:
        report.add(
            Finding(
                "REQ-01",
                "warning",
                "requirements.txt",
                0,
                f"third-party module `{m}` imported but not declared",
                "Add it to requirements.txt (AstrBot installs it on plugin install).",
            )
        )


def check_namespace(plugin_dir: Path, main_source: str, report: ReviewReport) -> None:
    generic = [
        p.name
        for p in plugin_dir.iterdir()
        if p.is_dir() and p.name in GENERIC_PKG_NAMES and (p / "__init__.py").exists()
    ]
    if generic and "sys.path.insert" not in main_source:
        report.add(
            Finding(
                "FIX-26",
                "warning",
                "main.py",
                1,
                f"generic package dirs {generic} without sys.path.insert guard",
                "Add sys.path.insert(0, os.path.dirname(__file__)) at top of main.py "
                "to avoid cross-plugin namespace collisions.",
            )
        )


# ── entry point ────────────────────────────────────────────────


def review_plugin_directory(plugin_path: str | Path) -> ReviewReport:
    """Run all static checks against a plugin directory."""
    report = ReviewReport()
    try:
        root = Path(plugin_path).expanduser().resolve()
    except Exception as exc:  # noqa: BLE001
        report.error = f"Invalid path: {exc}"
        report.ok = False
        return report
    report.plugin_dir = str(root)

    if not root.is_dir():
        report.error = f"Not a directory: {root}"
        report.ok = False
        return report
    main_py = root / "main.py"
    if not main_py.is_file():
        report.error = "main.py missing — not a plugin root"
        report.ok = False
        return report

    check_metadata(root / "metadata.yaml", report)

    all_modules: set[str] = set()
    main_source = ""
    py_files = sorted(
        p
        for p in root.rglob("*.py")
        if not any(part in ("__pycache__", ".venv", "venv", ".git") for part in p.parts)
    )
    for py in py_files:
        rel = str(py.relative_to(root))
        source = py.read_text(encoding="utf-8", errors="replace")
        if py == main_py:
            main_source = source
        try:
            tree = ast.parse(source)
        except SyntaxError as exc:
            report.add(
                Finding(
                    "SYNTAX",
                    "error",
                    rel,
                    exc.lineno or 0,
                    f"SyntaxError: {exc.msg}",
                    "Fix before anything else — plugin cannot load.",
                )
            )
            continue
        checker = _FileChecker(rel, tree, source).run()
        report.findings.extend(checker.findings)
        all_modules |= checker.top_level_modules
        report.files_checked += 1

    check_requirements(root, all_modules, report)
    check_namespace(root, main_source, report)
    return report.finalize()


# ── adapter profile (FIX-06 frame) ─────────────────────────────


class _AdapterFileChecker(ast.NodeVisitor):
    """Lightweight adapter-oriented checks (separate from Star plugin review)."""

    def __init__(self, rel_path: str, tree: ast.AST, source: str) -> None:
        self.rel = rel_path
        self.tree = tree
        self.source = source
        self.findings: list[Finding] = []
        self.platform_classes: list[ast.ClassDef] = []
        self.star_classes: list[ast.ClassDef] = []
        self.has_register = "register_platform_adapter" in source
        self.top_level_modules: set[str] = set()
        # adapter behavioral markers (aggregated across files)
        self.self_id_assigned = False
        self.builds_astrbot_message = False
        self.get_sender_id_in_send = False
        self.uses_get_session_id = False

    def out(self, rule: str, sev: str, line: int, msg: str, hint: str = "") -> None:
        self.findings.append(Finding(rule, sev, self.rel, line, msg, hint))

    def _is_star_subclass(self, node: ast.ClassDef) -> bool:
        for base in node.bases:
            name = base.id if isinstance(base, ast.Name) else getattr(base, "attr", "")
            if name == "Star":
                return True
        return False

    def visit_Import(self, node: ast.Import) -> None:
        for alias in node.names:
            self.top_level_modules.add(alias.name.split(".")[0])
            if alias.name == "requests":
                self.out(
                    "FIX-04",
                    "error",
                    node.lineno,
                    "sync requests in adapter",
                    "Use async HTTP client.",
                )
        self.generic_visit(node)

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        mod = node.module or ""
        if node.level == 0 and mod:
            self.top_level_modules.add(mod.split(".")[0])
        if mod in WRONG_IMPORT_MODULES:
            self.out(
                "FIX-00",
                "error",
                node.lineno,
                f"bad import module `{mod}`",
                WRONG_IMPORT_MODULES[mod],
            )
        if mod == "astrbot.api":
            for alias in node.names:
                if alias.name in WRONG_FROM_API:
                    self.out(
                        "FIX-00",
                        "error",
                        node.lineno,
                        f"`{alias.name}` not from astrbot.api",
                        WRONG_FROM_API[alias.name],
                    )
        self.generic_visit(node)

    def _is_platform_subclass(self, node: ast.ClassDef) -> bool:
        for base in node.bases:
            name = base.id if isinstance(base, ast.Name) else getattr(base, "attr", "")
            if name == "Platform":
                return True
        return False

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        if self._is_star_subclass(node):
            self.star_classes.append(node)
        if self._is_platform_subclass(node):
            self.platform_classes.append(node)
            method_names = {
                s.name for s in node.body if isinstance(s, (ast.FunctionDef, ast.AsyncFunctionDef))
            }
            for req in ADAPTER_REQUIRED_METHODS:
                if req not in method_names:
                    self.out(
                        "ADAPT-01",
                        "error",
                        node.lineno,
                        f"Platform subclass `{node.name}` missing required method `{req}`",
                        "Implement run, meta, send_by_session (adapter_interface.md).",
                    )
            # FIX-06: risky shadow of Platform queue/client (self.config is set by base — OK)
            risky = ADAPTER_PLATFORM_RESERVED_ATTRS - {"config", "name", "id", "logger"}
            for s in node.body:
                if isinstance(s, (ast.FunctionDef, ast.AsyncFunctionDef)) and s.name == "__init__":
                    for sub in ast.walk(s):
                        if isinstance(sub, ast.Attribute) and isinstance(sub.value, ast.Name):
                            if (
                                sub.value.id == "self"
                                and sub.attr in risky
                                and isinstance(sub.ctx, ast.Store)
                            ):
                                self.out(
                                    "FIX-06",
                                    "error",
                                    sub.lineno,
                                    f"assigns self.{sub.attr} — may conflict with Platform base (FIX-06)",
                                    "Prefer private names (e.g. self._client). "
                                    "See astrbot/core/platform/platform.py.",
                                )
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call) -> None:
        # @register_platform_adapter(..., default_config_tmpl={...}, config_metadata={...})
        func = node.func
        name = ""
        if isinstance(func, ast.Name):
            name = func.id
        elif isinstance(func, ast.Attribute):
            name = func.attr
        if name == "register_platform_adapter":
            self._check_register_config_builtins(node)
        self.generic_visit(node)

    def _dict_keys(self, node: ast.AST) -> list[str]:
        keys: list[str] = []
        if not isinstance(node, ast.Dict):
            return keys
        for k in node.keys:
            if isinstance(k, ast.Constant) and isinstance(k.value, str):
                keys.append(k.value)
        return keys

    def _check_register_config_builtins(self, node: ast.Call) -> None:
        """Official register.py injects type/enable/id if missing — authors omit them."""
        for kw in node.keywords:
            if kw.arg not in ("default_config_tmpl", "config_metadata"):
                continue
            keys = self._dict_keys(kw.value)
            redundant = sorted(set(keys) & ADAPTER_CONFIG_CORE_INJECTED_KEYS)
            if redundant:
                # warning: core injects these; re-listing is not a load failure
                self.out(
                    "FIX-06",
                    "warning",
                    node.lineno,
                    f"`{kw.arg}` re-lists core-injected keys {redundant}",
                    "Per astrbot/core/platform/register.py, omit type/enable/id from "
                    "author tmpl — core fills them. Prefer custom fields only "
                    "(docs FakePlatform). Do not use _conf_schema.json for adapters.",
                )
            # FIX-32: redefining core SHARED metadata names pollutes other adapters'
            # forms (config_service merges all config_metadata into one items dict
            # by field name). Prefix custom fields.
            builtin_hit = sorted(set(keys) & ADAPTER_CONFIG_CORE_BUILTIN_KEYS)
            if builtin_hit:
                self.out(
                    "FIX-32",
                    "warning",
                    node.lineno,
                    f"`{kw.arg}` redefines core shared metadata key(s) {builtin_hit}",
                    "config_service inject_platform_metadata_with_i18n merges every "
                    "adapter's config_metadata into ONE shared items dict via "
                    "dict.update() — redefining 'port'/'callback_server_host'/"
                    "'unified_webhook_mode'/'webhook_uuid' overwrites the built-in "
                    "entry (and its condition) for ALL adapters' forms. Prefix your "
                    "custom fields (e.g. xx_port) — see FIX-32 (real-world adapter "
                    "config_metadata collision).",
                )

    def run(self) -> _AdapterFileChecker:
        self.visit(self.tree)
        # Per-file: Platform/register may live outside main.py (synochat pattern).
        self._scan_adapter_behavior()
        self.findings.extend(scan_data_root_paths(self.rel, self.tree))
        return self

    def _scan_adapter_behavior(self) -> None:
        """Aggregate adapter behavioral markers for FIX-35/36 (walk full AST)."""
        for node in ast.walk(self.tree):
            # self_id assignment: any `X.self_id = ...`
            if isinstance(node, ast.Attribute) and node.attr == "self_id":
                if isinstance(node.ctx, ast.Store):
                    self.self_id_assigned = True
            # builds AstrBotMessage(...)
            if isinstance(node, ast.Call):
                fname = self._call_name(node.func)
                if fname == "AstrBotMessage" or fname.endswith("AstrBotMessage"):
                    self.builds_astrbot_message = True
                # get_sender_id() inside a send-ish method
                if fname == "get_sender_id":
                    self.get_sender_id_in_send = True
                if fname == "get_session_id":
                    self.uses_get_session_id = True

    @staticmethod
    def _call_name(func: ast.AST) -> str:
        if isinstance(func, ast.Name):
            return func.id
        if isinstance(func, ast.Attribute):
            return func.attr
        return ""


def review_adapter_directory(plugin_path: str | Path) -> ReviewReport:
    """
    Adapter-oriented static review (profile=adapter).

    Framework checks only — full E2E smoke requires a real adapter instance.
    """
    report = ReviewReport()
    try:
        root = Path(plugin_path).expanduser().resolve()
    except Exception as exc:  # noqa: BLE001
        report.error = f"Invalid path: {exc}"
        report.ok = False
        return report
    report.plugin_dir = str(root)
    if not root.is_dir():
        report.error = f"Not a directory: {root}"
        report.ok = False
        return report
    main_py = root / "main.py"
    if not main_py.is_file():
        report.error = "main.py missing — not an adapter root"
        report.ok = False
        return report

    # metadata optional but recommended for packaging
    if (root / "metadata.yaml").is_file():
        check_metadata(root / "metadata.yaml", report)

    # Adapters must NOT use Star-plugin _conf_schema.json (different config path).
    # Real-world: confusing schema with platform default_config_tmpl / built-ins.
    conf_schema = root / "_conf_schema.json"
    if conf_schema.is_file():
        report.add(
            Finding(
                "FIX-06",
                "error",
                "_conf_schema.json",
                0,
                "platform adapters must not ship `_conf_schema.json`",
                "Use @register_platform_adapter default_config_tmpl + config_metadata "
                "only (官方 FakePlatform / register.py). Star _conf_schema.json is for "
                "plugins, not 消息平台 instances.",
            )
        )

    all_modules: set[str] = set()
    any_platform = False
    any_register = False
    any_star = False
    any_self_id = False
    any_builds_message = False
    any_sender_in_send = False
    any_uses_session = False
    py_files = sorted(
        p
        for p in root.rglob("*.py")
        if not any(part in ("__pycache__", ".venv", "venv", ".git") for part in p.parts)
    )
    for py in py_files:
        rel = str(py.relative_to(root))
        source = py.read_text(encoding="utf-8", errors="replace")
        try:
            tree = ast.parse(source)
        except SyntaxError as exc:
            report.add(
                Finding(
                    "SYNTAX",
                    "error",
                    rel,
                    exc.lineno or 0,
                    f"SyntaxError: {exc.msg}",
                    "Fix syntax before adapter load.",
                )
            )
            continue
        checker = _AdapterFileChecker(rel, tree, source).run()
        report.findings.extend(checker.findings)
        all_modules |= checker.top_level_modules
        if checker.platform_classes:
            any_platform = True
        if checker.has_register:
            any_register = True
        if checker.star_classes:
            any_star = True
        if checker.self_id_assigned:
            any_self_id = True
        if checker.builds_astrbot_message:
            any_builds_message = True
        if checker.get_sender_id_in_send:
            any_sender_in_send = True
        if checker.uses_get_session_id:
            any_uses_session = True
        report.files_checked += 1

    if not any_platform:
        report.add(
            Finding(
                "ADAPT-01",
                "error",
                "main.py",
                0,
                "no Platform subclass found in package",
                "Inherit Platform in any module (often not main.py) and implement run/meta/send_by_session.",
            )
        )
    if not any_register:
        report.add(
            Finding(
                "ADAPT-02",
                "warning",
                "main.py",
                0,
                "register_platform_adapter not found in package",
                "Adapters should use @register_platform_adapter(...).",
            )
        )
    if any_register and not any_star:
        report.add(
            Finding(
                "FIX-30",
                "error",
                "main.py",
                0,
                "adapter package registers a platform but has no Star subclass",
                "Adapters need DUAL registration: keep @register_platform_adapter, "
                "AND add a Star entry class (class XxxPlugin(Star) with "
                "super().__init__(context)) so star_manager loads the plugin. "
                "Missing it raises '未通过 Star 注册'.",
            )
        )

    # ── FIX-35: reply target should be session id, not sender ──
    # Only warn when get_sender_id() is used WITHOUT get_session_id() fallback.
    if any_sender_in_send and not any_uses_session:
        report.add(
            Finding(
                "FIX-35",
                "warning",
                "main.py",
                0,
                "get_sender_id() used in send path — group replies may go to the "
                "sender instead of the conversation",
                "Use get_session_id() (or get_session_id() or get_sender_id()) for "
                "the reply target in send()/send_by_session(). get_sender_id() is "
                "only for @-mentioning the user.",
            )
        )

    # ── FIX-36: self_id must be set for wakeup ─────────────────
    if any_builds_message and not any_self_id:
        report.add(
            Finding(
                "FIX-36",
                "warning",
                "main.py",
                0,
                "adapter builds AstrBotMessage but never sets abm.self_id",
                "waking_check needs self_id to match @bot mentions. Set "
                "abm.self_id = <bot user id> in convert_message(); generate "
                "At(qq=self_id)/AtAll() for at_users so the bot wakes on @.",
            )
        )

    # Not third-party packages
    all_modules.discard("__future__")
    all_modules.discard("hmac")
    check_requirements(root, all_modules, report)
    return report.finalize()


def review_path(plugin_path: str | Path, profile: str = "plugin") -> ReviewReport:
    """Dispatch plugin vs adapter review profile."""
    prof = (profile or "plugin").strip().lower()
    if prof == "adapter":
        return review_adapter_directory(plugin_path)
    return review_plugin_directory(plugin_path)
