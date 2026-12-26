"""Install a git pre-push hook that runs ``ragops gate-v2`` locally.

The hook replaces a CI release-gate step for teams that gate on their own
machines. It never overwrites a hook it did not write: an existing hook is
either chained (kept and run first) or the install is refused.
"""

from __future__ import annotations

import shlex
import stat
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

MARKER = "# ragops-managed pre-push hook"
HOOK_NAME = "pre-push"
CHAINED_NAME = "pre-push.ragops-chained"
REPORT_NAME = "ragops-pre-push.json"


class HookError(Exception):
    """Raised when the hook cannot be installed or removed safely."""


@dataclass(frozen=True)
class HookResult:
    action: str
    hook: Path
    chained: Path | None

    def to_dict(self) -> dict[str, str | None]:
        return {
            "action": self.action,
            "hook": str(self.hook),
            "chained": str(self.chained) if self.chained else None,
        }


def _git(repo: Path, *args: str) -> str:
    try:
        completed = subprocess.run(
            ["git", "-C", str(repo), *args],
            check=True,
            capture_output=True,
            text=True,
        )
    except FileNotFoundError as exc:
        raise HookError("git is not installed or not on PATH") from exc
    except subprocess.CalledProcessError as exc:
        detail = exc.stderr.strip() or f"git {' '.join(args)} failed"
        raise HookError(f"{repo} is not a git working tree: {detail}") from exc
    return completed.stdout.strip()


def _toplevel(repo: Path) -> Path:
    output = _git(repo, "rev-parse", "--show-toplevel")
    if not output:
        raise HookError(f"{repo} is not a git working tree")
    return Path(output).resolve()


def hooks_dir(repo: str | Path) -> Path:
    """Return the directory git reads hooks from, honoring ``core.hooksPath``."""
    root = Path(repo)
    _toplevel(root)
    return (root / _git(root, "rev-parse", "--git-path", "hooks")).resolve()


def _is_managed(path: Path) -> bool:
    try:
        return MARKER in path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False


def _repo_relative(path: str | Path, toplevel: Path) -> str:
    resolved = Path(path).resolve()
    if not resolved.is_file():
        raise HookError(f"{path} does not exist")
    try:
        return resolved.relative_to(toplevel).as_posix()
    except ValueError:
        return resolved.as_posix()


def render_hook(gate_args: dict[str, str], python: str) -> str:
    """Render the POSIX shell hook. Paths in ``gate_args`` are repo-relative or absolute."""
    options = " ".join(
        f"--{name} {shlex.quote(value)}" for name, value in gate_args.items()
    )
    return f"""#!/bin/sh
{MARKER}: runs `ragops gate-v2` before every push.
# Installed by `ragops hook install`; remove with `ragops hook uninstall`.
# Skip it for one push with `git push --no-verify`.
set -u
hook_dir=$(cd "$(dirname "$0")" && pwd)
cd "$(git rev-parse --show-toplevel)" || exit 1
if [ -x "$hook_dir/{CHAINED_NAME}" ]; then
  "$hook_dir/{CHAINED_NAME}" "$@" || exit $?
fi
python={shlex.quote(python)}
if [ -x "$python" ]; then
  # -P keeps files in the repository, such as json.py, from shadowing modules.
  set -- "$python" -P -m ragops.cli
elif command -v ragops >/dev/null 2>&1; then
  set -- ragops
else
  echo "ragops pre-push: ragops is not installed; reinstall it or run 'ragops hook uninstall'" >&2
  exit 1
fi
report=$(git rev-parse --git-path {REPORT_NAME})
"$@" gate-v2 {options} --output "$report"
status=$?
case $status in
  0)
    echo "ragops pre-push: release gate allowed the push (report: $report)" >&2
    exit 0
    ;;
  2)
    echo "ragops pre-push: release gate BLOCKED the push; see $report" >&2
    echo "ragops pre-push: fix the regression, or skip once with 'git push --no-verify'" >&2
    exit 1
    ;;
  *)
    echo "ragops pre-push: gate-v2 could not run (exit $status)" >&2
    exit $status
    ;;
esac
"""


def install_hook(
    repo: str | Path,
    *,
    scenario: str | Path,
    baseline: str | Path,
    candidate: str | Path,
    policy: str | Path,
    chain: bool = False,
    python: str | None = None,
) -> HookResult:
    root = Path(repo)
    toplevel = _toplevel(root)
    gate_args = {
        "scenario": _repo_relative(scenario, toplevel),
        "baseline": _repo_relative(baseline, toplevel),
        "candidate": _repo_relative(candidate, toplevel),
        "policy": _repo_relative(policy, toplevel),
    }
    directory = hooks_dir(root)
    common = (root / _git(root, "rev-parse", "--git-common-dir")).resolve()
    if not (directory.is_relative_to(toplevel) or directory.is_relative_to(common)):
        raise HookError(
            f"core.hooksPath points to {directory}, outside this repository, so the hook would run "
            "in every repository that uses it; call `ragops gate-v2` from your own hook instead"
        )
    hook = directory / HOOK_NAME
    chained = directory / CHAINED_NAME
    action = "installed"
    if hook.exists() or hook.is_symlink():
        if _is_managed(hook):
            action = "updated"
        elif not chain:
            raise HookError(
                f"{hook} already exists and was not written by ragops; rerun with --chain "
                "to keep it and run it before the gate, or move it away first"
            )
        elif chained.exists() or chained.is_symlink():
            raise HookError(f"{chained} already exists; refusing to overwrite it")
        else:
            hook.rename(chained)
            action = "chained"
    directory.mkdir(parents=True, exist_ok=True)
    interpreter = Path(python or sys.executable).as_posix()
    hook.write_text(render_hook(gate_args, interpreter), encoding="utf-8", newline="\n")
    hook.chmod(hook.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return HookResult(action, hook, chained if chained.exists() or chained.is_symlink() else None)


def uninstall_hook(repo: str | Path) -> HookResult:
    directory = hooks_dir(repo)
    hook = directory / HOOK_NAME
    chained = directory / CHAINED_NAME
    if not (hook.exists() or hook.is_symlink()):
        return HookResult("absent", hook, None)
    if not _is_managed(hook):
        raise HookError(f"{hook} was not written by ragops; leaving it in place")
    hook.unlink()
    if chained.exists() or chained.is_symlink():
        chained.rename(hook)
        return HookResult("restored", hook, None)
    return HookResult("removed", hook, None)
