"""Unit tests for OpenAPI capability matrix + graceful degradation (no network)."""

from __future__ import annotations

import json
from pathlib import Path

from runtime.openapi_caps import (
    OPENAPI_FEATURES,
    feature_status,
    normalize_path,
    parse_core_version,
    version_at_least,
)


def test_normalize_path_collapse_params():
    assert normalize_path("/api/v1/plugins/{plugin_id}/update") == "/api/v1/plugins/{}/update"
    assert normalize_path("/api/v1/plugins/install/url") == "/api/v1/plugins/install/url"


def test_parse_core_version():
    assert parse_core_version("4.28.1") == (4, 28, 1)
    assert parse_core_version("4.27") == (4, 27, 0)
    assert parse_core_version(None) is None
    assert parse_core_version("not-a-version") is None


def test_version_at_least():
    assert version_at_least("4.28.1", "4.27") is True
    assert version_at_least("4.26.8", "4.27") is False
    assert version_at_least(None, "4.27") is None
    assert version_at_least("4.27.0", "4.27") is True


def test_feature_status_old_core_degrades_even_with_snapshot():
    """The snapshot lists the path, but a pre-4.30 core is out of skill scope."""
    st = feature_status("install_url", client=None, running_version="4.29.4", use_live=False)
    assert st["status"] == "unsupported"
    assert st.get("degraded") is True
    assert st.get("error_kind") == "core_version_too_old"
    assert st.get("min_core") == "4.30"


def test_feature_status_new_core_supported():
    st = feature_status("install_url", client=None, running_version="4.30.1", use_live=False)
    assert st["status"] == "supported"
    assert st.get("degraded") in (None, False)


def test_feature_matrix_covers_new_openapi_abilities():
    for fid in (
        "install_url",
        "install_git",
        "install_github",
        "plugin_update",
        "plugin_changelog",
        "validate_repo",
        "log_level",
        "install_upload",
    ):
        assert fid in OPENAPI_FEATURES
        assert OPENAPI_FEATURES[fid]["path"].startswith("/api/v1/")
        assert OPENAPI_FEATURES[fid]["min_core"]


def test_snapshot_if_present_has_install_url():
    repo_root = Path(__file__).resolve().parents[2]
    snap = repo_root / "AstrBot OpenAPI v1.json"
    if not snap.is_file():
        return
    data = json.loads(snap.read_text(encoding="utf-8"))
    paths = {normalize_path(p) for p in data.get("paths", {})}
    assert "/api/v1/plugins/install/url" in paths
    assert "/api/v1/plugins/{}/update" in paths


class TestCoreVersionGate:
    """4.30 readiness: ASTRBOT_EXPECT_CORE is a best-effort signal, never a hard block."""

    def test_parse_version_variants(self):
        from runtime.tools_impl import _parse_version

        assert _parse_version("4.30.0") == (4, 30, 0)
        assert _parse_version("v4.29.3") == (4, 29, 3)
        assert _parse_version("4.30") == (4, 30)
        assert _parse_version("garbage") is None
        assert _parse_version("") is None

    def test_expect_core_loaded_from_env(self, monkeypatch):
        from runtime.config import load_config

        monkeypatch.setenv("ASTRBOT_EXPECT_CORE", "4.30")
        monkeypatch.setenv("ASTRBOT_STRICT_VERSION", "true")
        cfg = load_config()
        assert cfg.expect_core == "4.30"
        assert cfg.strict_version is True
        assert cfg.public_dict()["expect_core"] == "4.30"

    def test_expect_core_defaults_empty(self, monkeypatch):
        from runtime.config import load_config

        monkeypatch.delenv("ASTRBOT_EXPECT_CORE", raising=False)
        monkeypatch.delenv("ASTRBOT_STRICT_VERSION", raising=False)
        cfg = load_config()
        assert cfg.expect_core == ""
        assert cfg.strict_version is False

    def test_403_is_reported_as_unknown_not_mismatch(self, monkeypatch):
        """A `system`-scope 403 must NOT look like 'your core is too old'."""
        from runtime.tools_impl import _check_expected_core

        class _Resp:
            ok = False
            status = 403
            data = None

        class _Client:
            def get(self, *_a, **_k):
                return _Resp()

        class _Cfg:
            expect_core = "4.30"
            strict_version = True

        out = _check_expected_core(_Client(), _Cfg())
        assert out["satisfied"] is None
        assert "system" in out["note"].lower() or "scope" in out["note"].lower()
