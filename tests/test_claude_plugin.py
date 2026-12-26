import asyncio
import json
import sys
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _json(path: str):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def test_marketplace_lists_the_plugin_that_lives_in_this_repository():
    marketplace = _json(".claude-plugin/marketplace.json")
    manifest = _json("plugins/ragops/.claude-plugin/plugin.json")
    entries = marketplace["plugins"]
    assert [entry["name"] for entry in entries] == [manifest["name"]] == ["ragops"]
    assert entries[0]["source"] == "./plugins/ragops" and marketplace["name"] == "ragops"
    assert entries[0]["license"] == manifest["license"] == "Apache-2.0"
    assert "version" not in entries[0]  # the version lives only in plugin.json, so bumps cannot drift


def test_plugin_version_matches_the_package():
    version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    assert _json("plugins/ragops/.claude-plugin/plugin.json")["version"] == version


def test_claude_plugin_folder_holds_only_directory_safe_files():
    allowed = {".md", ".json", ".png", ".py", ".html", ".toml", ".lock"}
    files = [p for p in (ROOT / "plugins/ragops").rglob("*") if p.is_file()]
    assert files
    files = [p for p in files if "__pycache__" not in p.parts]
    for path in files:
        assert path.suffix in allowed or path.name == "LICENSE", path
        assert not path.read_bytes().startswith(b"#!"), path
    shipped = sorted(path.parent.name for path in (ROOT / "plugins/ragops/skills").glob("*/SKILL.md"))
    assert shipped == ["evaluate-ai-release"]
    maintainer = sorted(path.parent.name for path in (ROOT / ".claude/skills").glob("*/SKILL.md"))
    assert maintainer == ["ragops-feature", "ragops-presentation", "ragops-release"]


def test_skill_documents_every_new_command_and_its_guardrails():
    skill = (ROOT / "plugins/ragops/skills/evaluate-ai-release/SKILL.md").read_text(encoding="utf-8")
    commands = (ROOT / "plugins/ragops/skills/evaluate-ai-release/references/commands.md").read_text(encoding="utf-8")
    for command in ("policy-suggest", "mine", "counterfactual", "stability", "triage", "calibrate"):
        assert f"`{command}`" in skill or f"`{command} " in skill
        assert command in commands
    assert "INCONCLUSIVE" in skill and "answer-command" in skill and "Only the toy demo has been measured" in skill
    assert skill.startswith("---\nname: evaluate-ai-release\n")


def test_readme_has_the_marketplace_install_line():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "/plugin marketplace add thangldw/ragops" in readme
    assert "/plugin install ragops --marketplace thangldw/ragops" in readme


def test_bundled_server_is_current_and_starts_from_the_lockfile():
    sys.path.insert(0, str(ROOT / "scripts"))
    import sync_plugin

    assert sync_plugin.stale() == [], "run python scripts/sync_plugin.py"
    server = _json("plugins/ragops/.mcp.json")["mcpServers"]["ragops"]
    assert server["command"] == "uv" and "--frozen" in server["args"]
    assert server["args"][-1] == "${CLAUDE_PLUGIN_ROOT}/server.py"
    project = tomllib.loads((ROOT / "plugins/ragops/pyproject.toml").read_text(encoding="utf-8"))
    assert set(project) == {"project"}  # the directory rejects [build-system] and [tool]
    name, pinned = project["project"]["dependencies"][0].split("==")
    lock = tomllib.loads((ROOT / "plugins/ragops/uv.lock").read_text(encoding="utf-8"))
    assert {p["name"]: p["version"] for p in lock["package"]}[name] == pinned


def test_bundled_server_answers_over_stdio():
    pytest.importorskip("mcp")
    from mcp import Client, StdioServerParameters
    from mcp.client.stdio import stdio_client

    async def go():
        command = StdioServerParameters(command=sys.executable, args=[str(ROOT / "plugins/ragops/server.py")])
        async with Client(stdio_client(command)) as client:
            return await client.call_tool(
                "check_answer", {"answer": "Open 9 to 5.", "sources": [{"text": "Open 9 to 6."}]}
            )

    assert asyncio.run(go()).structured_content["verdict"] == "conflicts_found"
