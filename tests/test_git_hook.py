import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from ragops.cli import main
from ragops.git_hook import (
    CHAINED_NAME,
    MARKER,
    HookError,
    hooks_dir,
    install_hook,
    uninstall_hook,
)

ROOT = Path(__file__).resolve().parents[1]
SCENARIO_DIR = ROOT / "scenarios/japanese_troubleshooting"
POLICY = """
[release]
minimum_cases = 1
insufficient_evidence = "block"

[metrics.citation_coverage]
direction = "higher"
minimum = 1.0
max_regression = 0.0
severity = "block"
"""

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="git is required")
needs_sh = pytest.mark.skipif(
    os.name == "nt" or shutil.which("sh") is None, reason="hook execution needs a POSIX sh"
)


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    root.mkdir()
    _git(root, "init", "-q")
    gate = root / "gate"
    shutil.copytree(SCENARIO_DIR, gate)
    shutil.copy(SCENARIO_DIR / "benchmark-v0.2.json", gate / "scenario.json")
    shutil.copy(SCENARIO_DIR / "benchmark-baseline.json", gate / "baseline.json")
    shutil.copy(SCENARIO_DIR / "benchmark-baseline.json", gate / "candidate.json")
    (gate / "policy.toml").write_text(POLICY.strip() + "\n", encoding="utf-8")
    return root


def _install(repo: Path, **kwargs: object):
    gate = repo / "gate"
    return install_hook(
        repo,
        scenario=gate / "scenario.json",
        baseline=gate / "baseline.json",
        candidate=gate / "candidate.json",
        policy=gate / "policy.toml",
        **kwargs,  # type: ignore[arg-type]
    )


def _run_hook(repo: Path) -> subprocess.CompletedProcess[str]:
    hook = hooks_dir(repo) / "pre-push"
    return subprocess.run(
        [str(hook), "origin", "https://example.invalid/repo.git"],
        cwd=repo,
        input="",
        capture_output=True,
        text=True,
    )


def test_install_writes_executable_managed_hook_with_repo_relative_paths(repo: Path) -> None:
    result = _install(repo)

    hook = repo / ".git/hooks/pre-push"
    assert result.action == "installed" and result.hook == hook.resolve() and result.chained is None
    text = hook.read_text(encoding="utf-8")
    assert text.startswith("#!/bin/sh\n") and MARKER in text
    assert "--scenario gate/scenario.json --baseline gate/baseline.json" in text
    assert str(repo) not in text.split("python=")[0]
    assert os.access(hook, os.X_OK)


def test_reinstall_updates_its_own_hook(repo: Path) -> None:
    _install(repo)
    assert _install(repo).action == "updated"


def test_install_respects_core_hooks_path(repo: Path) -> None:
    _git(repo, "config", "core.hooksPath", ".githooks")

    result = _install(repo)

    assert result.hook == (repo / ".githooks/pre-push").resolve()
    assert not (repo / ".git/hooks/pre-push").exists()


def test_install_refuses_to_overwrite_a_foreign_hook(repo: Path) -> None:
    hook = repo / ".git/hooks/pre-push"
    hook.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")

    with pytest.raises(HookError, match="--chain"):
        _install(repo)

    assert hook.read_text(encoding="utf-8") == "#!/bin/sh\nexit 0\n"


def test_chain_refuses_when_a_chained_hook_is_already_there(repo: Path) -> None:
    hooks = repo / ".git/hooks"
    (hooks / "pre-push").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    (hooks / CHAINED_NAME).write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")

    with pytest.raises(HookError, match="refusing to overwrite"):
        _install(repo, chain=True)


def test_install_rejects_missing_inputs_and_non_repositories(repo: Path, tmp_path: Path) -> None:
    with pytest.raises(HookError, match="does not exist"):
        install_hook(
            repo,
            scenario=repo / "gate/missing.json",
            baseline=repo / "gate/baseline.json",
            candidate=repo / "gate/candidate.json",
            policy=repo / "gate/policy.toml",
        )
    outside = tmp_path / "not-a-repo"
    outside.mkdir()
    with pytest.raises(HookError, match="not a git working tree"):
        uninstall_hook(outside)


def test_files_outside_the_repository_are_kept_absolute(repo: Path, tmp_path: Path) -> None:
    policy = tmp_path / "shared-policy.toml"
    policy.write_text(POLICY.strip() + "\n", encoding="utf-8")

    install_hook(
        repo,
        scenario=repo / "gate/scenario.json",
        baseline=repo / "gate/baseline.json",
        candidate=repo / "gate/candidate.json",
        policy=policy,
    )

    assert f"--policy {policy.resolve().as_posix()}" in (repo / ".git/hooks/pre-push").read_text()


def test_uninstall_removes_hook_and_restores_a_chained_one(repo: Path) -> None:
    hook = repo / ".git/hooks/pre-push"
    original = "#!/bin/sh\necho mine\n"
    hook.write_text(original, encoding="utf-8")

    assert _install(repo, chain=True).chained == (repo / ".git/hooks" / CHAINED_NAME).resolve()
    assert uninstall_hook(repo).action == "restored"
    assert hook.read_text(encoding="utf-8") == original
    assert not (repo / ".git/hooks" / CHAINED_NAME).exists()

    hook.unlink()
    _install(repo)
    assert uninstall_hook(repo).action == "removed" and not hook.exists()
    assert uninstall_hook(repo).action == "absent"


def test_uninstall_leaves_a_foreign_hook_alone(repo: Path) -> None:
    hook = repo / ".git/hooks/pre-push"
    hook.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")

    with pytest.raises(HookError, match="not written by ragops"):
        uninstall_hook(repo)

    assert hook.exists()


@needs_sh
def test_hook_allows_a_passing_candidate_and_writes_the_report(repo: Path) -> None:
    _install(repo)

    completed = _run_hook(repo)

    assert completed.returncode == 0, completed.stderr
    assert "allowed the push" in completed.stderr
    report = json.loads((repo / ".git/ragops-pre-push.json").read_text(encoding="utf-8"))
    assert report["decision"] in {"PASS", "WARN"}


@needs_sh
def test_hook_blocks_a_regressed_candidate(repo: Path) -> None:
    shutil.copy(SCENARIO_DIR / "benchmark-regressed.json", repo / "gate/candidate.json")
    _install(repo)

    completed = _run_hook(repo)

    assert completed.returncode == 1
    assert "BLOCKED" in completed.stderr and "--no-verify" in completed.stderr
    report = json.loads((repo / ".git/ragops-pre-push.json").read_text(encoding="utf-8"))
    assert report["decision"] == "BLOCK"


@needs_sh
def test_chained_hook_runs_first_and_can_stop_the_push(repo: Path, tmp_path: Path) -> None:
    marker = tmp_path / "chained-ran"
    hook = repo / ".git/hooks/pre-push"
    hook.write_text(f'#!/bin/sh\necho "$1" > "{marker.as_posix()}"\nexit 7\n', encoding="utf-8")
    hook.chmod(0o755)
    _install(repo, chain=True)

    completed = _run_hook(repo)

    assert completed.returncode == 7
    assert marker.read_text(encoding="utf-8").strip() == "origin"
    assert not (repo / ".git/ragops-pre-push.json").exists()


@needs_sh
def test_hook_reports_a_gate_error(repo: Path) -> None:
    _install(repo)
    (repo / "gate/candidate.json").write_text("not json", encoding="utf-8")

    completed = _run_hook(repo)

    assert completed.returncode == 1
    assert "could not run" in completed.stderr


@needs_sh
def test_hook_falls_back_to_ragops_on_path(repo: Path, tmp_path: Path) -> None:
    _install(repo, python=str(tmp_path / "gone/python"))
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    shim = bin_dir / "ragops"
    shim.write_text(f'#!/bin/sh\nexec "{Path(sys.executable).as_posix()}" -m ragops.cli "$@"\n')
    shim.chmod(0o755)
    hook = hooks_dir(repo) / "pre-push"
    env = {**os.environ, "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}"}

    completed = subprocess.run([str(hook)], cwd=repo, input="", capture_output=True, text=True, env=env)
    assert completed.returncode == 0, completed.stderr

    env["PATH"] = "/usr/bin:/bin"
    missing = subprocess.run([str(hook)], cwd=repo, input="", capture_output=True, text=True, env=env)
    assert missing.returncode == 1 and "ragops is not installed" in missing.stderr


def test_cli_install_and_uninstall(
    repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(repo)
    install_args = [
        "ragops", "hook", "install",
        "--scenario", "gate/scenario.json",
        "--baseline", "gate/baseline.json",
        "--candidate", "gate/candidate.json",
        "--policy", "gate/policy.toml",
    ]
    monkeypatch.setattr("sys.argv", install_args)
    assert main() == 0
    assert json.loads(capsys.readouterr().out)["action"] == "installed"

    monkeypatch.setattr("sys.argv", ["ragops", "hook", "uninstall"])
    assert main() == 0
    assert json.loads(capsys.readouterr().out)["action"] == "removed"


def test_cli_rejects_an_invalid_policy_before_touching_hooks(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (repo / "gate/policy.toml").write_text("[release]\nunknown = 1\n", encoding="utf-8")
    monkeypatch.setattr(
        "sys.argv",
        [
            "ragops", "hook", "install", "--repo", str(repo),
            "--scenario", str(repo / "gate/scenario.json"),
            "--baseline", str(repo / "gate/baseline.json"),
            "--candidate", str(repo / "gate/candidate.json"),
            "--policy", str(repo / "gate/policy.toml"),
        ],
    )

    with pytest.raises(SystemExit, match="hook error"):
        main()

    assert not (repo / ".git/hooks/pre-push").exists()


def test_install_refuses_a_hooks_directory_shared_between_repositories(repo: Path, tmp_path: Path) -> None:
    shared = tmp_path / "shared-hooks"
    _git(repo, "config", "core.hooksPath", str(shared))

    with pytest.raises(HookError, match="every repository"):
        _install(repo)

    assert not shared.exists()


def test_install_works_from_a_linked_worktree(repo: Path, tmp_path: Path) -> None:
    _git(repo, "add", ".")
    _git(repo, "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-qm", "x")
    _git(repo, "worktree", "add", "-q", str(tmp_path / "linked"))

    assert _install(tmp_path / "linked").hook == (repo / ".git/hooks/pre-push").resolve()


@needs_sh
def test_repository_files_do_not_shadow_modules_in_the_hook(repo: Path) -> None:
    (repo / "json.py").write_text('raise SystemExit("shadowed")\n', encoding="utf-8")
    _install(repo)

    completed = _run_hook(repo)

    assert completed.returncode == 0, completed.stderr
