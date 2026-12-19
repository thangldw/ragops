from pathlib import Path

from ragops import __version__


def test_current_operations_are_linked() -> None:
    readme = Path("README.md").read_text(encoding="utf-8")
    for guide in (
        "docs/ARCHITECTURE.md",
        "docs/OPERATIONS.md",
        f"docs/releases/v{__version__}.md",
    ):
        assert Path(guide).is_file()
        assert guide in readme
