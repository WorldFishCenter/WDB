#!/usr/bin/env python3
"""Keep every WDB platform versioning element synchronized with CHANGELOG.md.

Single source of truth: the top ``# WDB <X.Y.Z>`` heading in ``CHANGELOG.md``.

Usage:
    uv run python scripts/version.py current   # print canonical version from CHANGELOG.md
    uv run python scripts/version.py check     # verify all manifests, lockfiles and badges match
    uv run python scripts/version.py sync      # update every versioning file to match CHANGELOG.md
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SEMVER_RE = re.compile(r"^[0-9]+\.[0-9]+\.[0-9]+(?:[-+][0-9A-Za-z.-]+)?$")
CHANGELOG_RE = re.compile(r"^# WDB ([0-9]+\.[0-9]+\.[0-9]+(?:[-+][0-9A-Za-z.-]+)?)\s*$", re.MULTILINE)
BADGE_RE = re.compile(r"(badge/version-)([0-9]+\.[0-9]+\.[0-9]+(?:[-+][0-9A-Za-z.-]+)?)(-blue)")
PYPROJECT_VERSION_RE = re.compile(
    r'(^\[project\]\s*(?:.*?\n)*?^version\s*=\s*")([^"]+)(")',
    re.MULTILINE,
)
UV_LOCK_WDB_RE = re.compile(
    r'(\[\[package\]\]\nname = "wdb"\nversion = ")([^"]+)(")',
    re.MULTILINE,
)

BADGE_DOCS = ("README.md", "USER_GUIDE.md")


def canonical_version(root: Path = ROOT) -> str:
    """Extract the top release version from CHANGELOG.md."""
    changelog = (root / "CHANGELOG.md").read_text(encoding="utf-8")
    match = CHANGELOG_RE.search(changelog)
    if not match:
        raise SystemExit("ERROR: Could not find a '# WDB X.Y.Z' heading in CHANGELOG.md")
    version = match.group(1)
    if not SEMVER_RE.match(version):
        raise SystemExit(f"ERROR: Invalid semver '{version}' in CHANGELOG.md")
    return version


def read_versions(root: Path = ROOT) -> dict[str, str | None]:
    """Read every tracked versioning element across the repository."""
    out: dict[str, str | None] = {}

    out["CHANGELOG.md"] = canonical_version(root)

    pyproject = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    out["pyproject.toml"] = pyproject.get("project", {}).get("version")

    uv_lock_text = (root / "uv.lock").read_text(encoding="utf-8")
    m_uv = UV_LOCK_WDB_RE.search(uv_lock_text)
    out["uv.lock"] = m_uv.group(2) if m_uv else None

    root_pkg = json.loads((root / "package.json").read_text(encoding="utf-8"))
    out["package.json"] = root_pkg.get("version")

    ui_pkg = json.loads((root / "read-ui/package.json").read_text(encoding="utf-8"))
    out["read-ui/package.json"] = ui_pkg.get("version")

    ui_lock = json.loads((root / "read-ui/package-lock.json").read_text(encoding="utf-8"))
    out["read-ui/package-lock.json"] = ui_lock.get("version")
    root_entry = ui_lock.get("packages", {}).get("", {})
    out['read-ui/package-lock.json (packages[""])'] = root_entry.get("version")

    for doc in BADGE_DOCS:
        text = (root / doc).read_text(encoding="utf-8")
        matches = [m.group(2) for m in BADGE_RE.finditer(text)]
        if not matches:
            out[doc] = None
        elif len(set(matches)) == 1:
            out[doc] = matches[0]
        else:
            out[doc] = f"mixed({', '.join(matches)})"

    return out


def _write_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def sync_versions(root: Path = ROOT, *, run_uv_lock: bool = True) -> str:
    """Update every versioning element in ``root`` to match CHANGELOG.md."""
    target = canonical_version(root)

    # 1. pyproject.toml
    pyproject_path = root / "pyproject.toml"
    pyproject_text = pyproject_path.read_text(encoding="utf-8")
    updated_pyproject, count = PYPROJECT_VERSION_RE.subn(rf"\g<1>{target}\g<3>", pyproject_text, count=1)
    if count != 1:
        raise SystemExit("ERROR: Could not locate [project] version in pyproject.toml")
    if updated_pyproject != pyproject_text:
        pyproject_path.write_text(updated_pyproject, encoding="utf-8")

    # 2. uv.lock (prefer `uv lock` when available so lockfile hashes/metadata stay canonical)
    uv_bin = shutil.which("uv")
    if run_uv_lock and uv_bin:
        subprocess.run([uv_bin, "lock"], cwd=root, check=True)
    else:
        uv_lock_path = root / "uv.lock"
        uv_lock_text = uv_lock_path.read_text(encoding="utf-8")
        updated_lock, lock_count = UV_LOCK_WDB_RE.subn(rf"\g<1>{target}\g<3>", uv_lock_text, count=1)
        if lock_count != 1:
            raise SystemExit("ERROR: Could not locate wdb package version in uv.lock")
        if updated_lock != uv_lock_text:
            uv_lock_path.write_text(updated_lock, encoding="utf-8")

    # 3. Root package.json (preserve key order, inserting version after name if missing)
    root_pkg_path = root / "package.json"
    root_pkg = json.loads(root_pkg_path.read_text(encoding="utf-8"))
    if root_pkg.get("version") != target:
        reordered: dict = {}
        inserted = False
        for k, v in root_pkg.items():
            if k == "version":
                reordered["version"] = target
                inserted = True
            else:
                reordered[k] = v
                if k == "name" and not inserted and "version" not in root_pkg:
                    reordered["version"] = target
                    inserted = True
        if not inserted:
            reordered["version"] = target
        _write_json(root_pkg_path, reordered)

    # 4. read-ui/package.json
    ui_pkg_path = root / "read-ui/package.json"
    ui_pkg = json.loads(ui_pkg_path.read_text(encoding="utf-8"))
    if ui_pkg.get("version") != target:
        ui_pkg["version"] = target
        _write_json(ui_pkg_path, ui_pkg)

    # 5. read-ui/package-lock.json
    ui_lock_path = root / "read-ui/package-lock.json"
    ui_lock = json.loads(ui_lock_path.read_text(encoding="utf-8"))
    changed_lock = False
    if ui_lock.get("version") != target:
        ui_lock["version"] = target
        changed_lock = True
    root_entry = ui_lock.get("packages", {}).get("")
    if isinstance(root_entry, dict) and root_entry.get("version") != target:
        root_entry["version"] = target
        changed_lock = True
    if changed_lock:
        _write_json(ui_lock_path, ui_lock)

    # 6. Documentation badges (README.md, USER_GUIDE.md)
    for doc in BADGE_DOCS:
        doc_path = root / doc
        text = doc_path.read_text(encoding="utf-8")
        updated, badge_count = BADGE_RE.subn(rf"\g<1>{target}\g<3>", text)
        if badge_count == 0:
            raise SystemExit(f"ERROR: Could not find version badge in {doc}")
        if updated != text:
            doc_path.write_text(updated, encoding="utf-8")

    return target


def check_versions(root: Path = ROOT) -> tuple[str, dict[str, str | None], list[str]]:
    """Return ``(canonical, versions_by_file, mismatched_files)``."""
    versions = read_versions(root)
    expected = versions["CHANGELOG.md"]
    assert expected is not None
    mismatched = [name for name, found in versions.items() if found != expected]
    return expected, versions, mismatched


def main(argv: list[str] | None = None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    cmd = args[0] if args else "check"

    if cmd == "current":
        print(canonical_version())
        return 0

    if cmd == "sync":
        version = sync_versions()
        expected, versions, mismatched = check_versions()
        if mismatched:
            print(f"ERROR: Sync failed to align all files to {expected}:", file=sys.stderr)
            for name in mismatched:
                print(f"  - {name}: {versions[name]!r}", file=sys.stderr)
            return 1
        print(f"Synced all WDB versioning elements to {version}:")
        for name in versions:
            print(f"  ✓ {name}: {version}")
        return 0

    if cmd == "check":
        expected, versions, mismatched = check_versions()
        if mismatched:
            print(f"Version mismatch (canonical CHANGELOG.md = {expected}):", file=sys.stderr)
            for name, found in versions.items():
                marker = "✗" if name in mismatched else "✓"
                print(f"  {marker} {name}: {found!r}", file=sys.stderr)
            print("\nRun `uv run python scripts/version.py sync` to align all files.", file=sys.stderr)
            return 1
        print(f"All versioning elements are in sync at {expected}.")
        return 0

    print(f"Unknown command: {cmd!r}. Use 'current', 'check', or 'sync'.", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
