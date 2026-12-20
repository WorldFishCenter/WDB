"""Dynamic versioning: every manifest, lockfile, badge, and API surface stays in sync."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

from wdb_contract import __version__, get_version


def _load_version_script():
    root = Path(__file__).resolve().parents[2]
    spec = importlib.util.spec_from_file_location("wdb_version_script", root / "scripts/version.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_all_platform_versioning_elements_are_in_sync():
    mod = _load_version_script()
    expected, versions, mismatched = mod.check_versions()
    assert mismatched == [], f"Out-of-sync version files (expected {expected}): {versions}"
    assert __version__ == expected
    assert get_version() == expected


def test_health_and_openapi_expose_dynamic_version(client):
    health = client.get("/health").json()
    assert health["status"] == "ok"
    assert health["version"] == __version__
    assert client.app.version == __version__


def test_sync_versions_aligns_drifted_files(tmp_path: Path):
    mod = _load_version_script()
    (tmp_path / "CHANGELOG.md").write_text("# WDB 2.3.4\n\nNotes.\n", encoding="utf-8")
    (tmp_path / "pyproject.toml").write_text('[project]\nname = "wdb"\nversion = "0.0.5"\n', encoding="utf-8")
    (tmp_path / "uv.lock").write_text('[[package]]\nname = "wdb"\nversion = "0.0.5"\n', encoding="utf-8")
    (tmp_path / "package.json").write_text(json.dumps({"name": "wdb", "private": True}) + "\n", encoding="utf-8")
    ui = tmp_path / "read-ui"
    ui.mkdir()
    (ui / "package.json").write_text(json.dumps({"name": "wdb-read-ui", "version": "0.1.0"}) + "\n", encoding="utf-8")
    (ui / "package-lock.json").write_text(
        json.dumps({"name": "wdb-read-ui", "version": "0.1.0", "packages": {"": {"version": "0.1.0"}}}) + "\n",
        encoding="utf-8",
    )
    (tmp_path / "README.md").write_text(
        "![Version](https://img.shields.io/badge/version-0.0.5-blue)\n", encoding="utf-8"
    )
    (tmp_path / "USER_GUIDE.md").write_text(
        "![Version](https://img.shields.io/badge/version-0.0.5-blue)\n", encoding="utf-8"
    )

    expected, _, mismatched = mod.check_versions(tmp_path)
    assert expected == "2.3.4"
    assert len(mismatched) == 8

    synced = mod.sync_versions(tmp_path, run_uv_lock=False)
    assert synced == "2.3.4"
    expected_after, versions_after, mismatched_after = mod.check_versions(tmp_path)
    assert expected_after == "2.3.4"
    assert mismatched_after == [], versions_after
