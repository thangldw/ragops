import json
import re
import subprocess
import sys
from pathlib import Path

from ragops.evaluators import match_claim

ROOT = Path(__file__).resolve().parents[1]
CHECK = ROOT / "skills/check-answer"
SAMPLE = ROOT / "scenarios/japanese_troubleshooting"


def test_name_at_the_start_of_the_source_sentence_is_not_missing():
    source = ["Q3 revenue was 4.1M, up 10% on last year."]
    assert match_claim("Revenue was 4.1M in Q3.", source).status == "supported"
    assert match_claim("Revenue was 4.1M in Q2.", source).missing == ("2", "q2")


def test_check_answer_example_finds_its_one_wrong_detail():
    example = CHECK / "references/example"
    result = subprocess.run(
        [sys.executable, str(CHECK / "scripts/check_answer.py"), "--answer", str(example / "answer.txt"),
         "--source", str(example / "source.txt")],
        capture_output=True, text=True,
    )
    assert result.returncode == 2
    assert result.stdout.count("[different_detail]") == 1 and "“14”" in result.stdout
    assert "[not_found]" not in result.stdout


def test_sample_release_command_in_the_skill_is_blocked():
    skill = (ROOT / "skills/evaluate-ai-release/SKILL.md").read_text(encoding="utf-8")
    command = re.search(r"python3 scripts/run_ragops\.py (compare .+)", skill)
    assert command
    arguments = command.group(1).replace("references/fixtures/japanese_troubleshooting", str(SAMPLE)).split()
    result = subprocess.run(
        [sys.executable, str(ROOT / "skills/evaluate-ai-release/scripts/run_ragops.py"), *arguments],
        capture_output=True, text=True,
    )
    assert result.returncode == 2 and "6 failed gates" in result.stdout


def test_first_starter_prompt_needs_no_input_from_the_user():
    prompts = json.loads((ROOT / ".codex-plugin/plugin.json").read_text(encoding="utf-8"))["interface"]["defaultPrompt"]
    assert len(prompts) == 3 and all(len(prompt) <= 128 for prompt in prompts)
    assert "example" in prompts[0]
