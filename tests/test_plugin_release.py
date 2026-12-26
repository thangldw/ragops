from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

import pytest

from ragops import __version__

SPEC = importlib.util.spec_from_file_location("local_release", Path("scripts/local_release.py"))
assert SPEC and SPEC.loader
local_release = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(local_release)


def test_chatgpt_plugin_bundle_is_deterministic_and_self_contained(tmp_path, monkeypatch):
    monkeypatch.setattr(local_release, "DIST", tmp_path)

    first = local_release.build_plugin_bundle(__version__)
    first_bytes = first.read_bytes()
    second = local_release.build_plugin_bundle(__version__)

    assert second.read_bytes() == first_bytes
    with zipfile.ZipFile(first) as archive:
        names = archive.namelist()
        manifest = json.loads(archive.read(".codex-plugin/plugin.json"))
    assert manifest["version"] == __version__
    assert "skills/evaluate-ai-release/SKILL.md" in names
    assert "skills/evaluate-ai-release/scripts/run_ragops.py" in names
    assert "skills/evaluate-ai-release/scripts/vendor/ragops/cli.py" in names
    assert "skills/evaluate-ai-release/scripts/vendor/ragops/schemas/evidence-bundle-1.0.schema.json" in names
    assert "skills/evaluate-ai-release/references/fixtures/japanese_troubleshooting/scenario.json" in names
    assert not any("__pycache__" in name or name.endswith(".pyc") for name in names)


def test_bundles_leave_out_stray_files(tmp_path, monkeypatch):
    (tmp_path / "skills").mkdir()
    for name in (".DS_Store", "module.pyc", "SKILL.md"):
        (tmp_path / "skills" / name).write_text("x", encoding="utf-8")
    kept = [path.name for path in (tmp_path / "skills").iterdir() if local_release.shippable(path)]
    assert kept == ["SKILL.md"]


def test_extracted_chatgpt_bundle_runs_without_install(tmp_path, monkeypatch):
    monkeypatch.setattr(local_release, "DIST", tmp_path)
    bundle = local_release.build_plugin_bundle(__version__)
    extracted = tmp_path / "plugin"
    with zipfile.ZipFile(bundle) as archive:
        archive.extractall(extracted)
    runner = extracted / "skills/evaluate-ai-release/scripts/run_ragops.py"

    result = subprocess.run(
        [sys.executable, str(runner), "--version"],
        cwd=extracted,
        check=True,
        capture_output=True,
        text=True,
    )

    assert result.stdout.strip() == f"ragops {__version__}"


def test_check_answer_skill_runs_from_the_bundle_without_install(tmp_path, monkeypatch):
    monkeypatch.setattr(local_release, "DIST", tmp_path)
    with zipfile.ZipFile(local_release.build_plugin_bundle(__version__)) as archive:
        members = [name for name in archive.namelist() if name.startswith("skills/check-answer/")]
        archive.extractall(tmp_path / "plugin", members)
    (tmp_path / "answer.txt").write_text("Returns within 14 days.", encoding="utf-8")
    (tmp_path / "policy.txt").write_text("Returns within 30 days.", encoding="utf-8")
    script = tmp_path / "plugin/skills/check-answer/scripts/check_answer.py"

    def check(*extra):
        command = [sys.executable, "-I", str(script), "--answer", "answer.txt", *extra]
        return subprocess.run(command, cwd=tmp_path, capture_output=True, text=True)

    found = check("--source", "policy.txt")
    assert found.returncode == 2 and "policy.txt" in found.stdout
    missing = check("--source", "missing.txt")
    assert missing.returncode == 1 and "check-answer error" in missing.stderr


def test_desktop_extension_is_deterministic_and_complete(tmp_path, monkeypatch):
    monkeypatch.setattr(local_release, "DIST", tmp_path)
    bundle = local_release.build_desktop_extension(__version__)
    first = bundle.read_bytes()
    assert local_release.build_desktop_extension(__version__).read_bytes() == first
    with zipfile.ZipFile(bundle) as archive:
        names = set(archive.namelist())
        manifest = json.loads(archive.read("manifest.json"))
    assert {"server.py", "uv.lock", "pyproject.toml", "icon.png", "server/ragops/mcp_app/view.html"} <= names
    assert manifest["version"] == __version__ and manifest["server"]["type"] == "uv"
    assert not any("CLAUDE_PLUGIN_ROOT" in item for item in manifest["server"]["mcp_config"]["args"])


def test_source_distribution_must_match_git(tmp_path):
    def pack(*names):
        sdist = tmp_path / "ragops-1.0.0.tar.gz"
        with tarfile.open(sdist, "w:gz") as archive:
            for name in names:
                archive.add("README.md", arcname=f"ragops-1.0.0/{name}")
        return sdist

    local_release.verify_source_distribution(pack("README.md", "PKG-INFO"))
    with pytest.raises(SystemExit, match="old/leftover.whl"):
        local_release.verify_source_distribution(pack("README.md", "old/leftover.whl"))
