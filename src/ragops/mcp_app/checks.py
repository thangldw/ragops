"""Stateless checks behind the MCP tools. No network, no files, no MCP imports."""

from __future__ import annotations

import json
import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ragops.engine import compare
from ragops.evaluators import (
    SENTENCE_SPLIT,
    match_claim,
    sentence_token_sets,
    split_sentences,
)
from ragops.loader import ContractError
from ragops.models import (
    EvalCase,
    Finding,
    RecordedResponse,
    RedTeamPolicy,
    Scenario,
    Thresholds,
)
from ragops.plugins import PluginResult

MAX_ANSWER_CHARS = 20_000
MAX_SOURCE_CHARS = 200_000
MAX_SOURCES = 50
MAX_CASES = 50
MAX_COMPARE_CHARS = 400_000

LIMITATION = (
    "This check compares wording, numbers, names and negation. It does not judge meaning: "
    "a correct paraphrase can show as not found, and a match does not prove the source is right."
)

STATUS = {
    "supported": "match",
    "unsupported": "not_found",
    "number": "different_detail",
    "contradicted": "conflict",
}
CONFLICTS = {"different_detail", "conflict"}

_MARKDOWN = (
    (re.compile(r"^\s*(?:```|~~~).*$", re.MULTILINE), ""),
    (re.compile(r"^[ \t]*(?:#{1,6}|>|[-*+•]|\d{1,3}[.)])[ \t]+", re.MULTILINE), ""),
    (re.compile(r"!?\[([^\]\n]*)\]\([^)\n]*\)"), r"\1"),
    (re.compile(r"[ \t]*\[\^?\d{1,3}\]"), ""),
    (re.compile(r"\*\*|__|`"), ""),
    (re.compile(r"[ \t]*\|[ \t]*"), " "),
)


@dataclass(frozen=True)
class Source:
    title: str
    text: str


def plain_text(value: str) -> str:
    """Drop Markdown markers, so list numbers and [1] footnotes are not read as facts."""
    for pattern, replacement in _MARKDOWN:
        value = pattern.sub(replacement, value)
    return value.strip()


def _claims(answer: str) -> list[tuple[str, bool]]:
    """Sentences in order, each with whether it starts a new paragraph."""
    text = unicodedata.normalize("NFKC", answer)
    claims: list[tuple[str, bool]] = []
    position, new_paragraph = 0, False
    for separator in [*SENTENCE_SPLIT.finditer(text), None]:
        end = separator.start() if separator else len(text)
        mark = separator.group() if separator else ""
        sentence = text[position:end].strip()
        if sentence:
            claims.append((sentence + ("。" if "。" in mark else ""), new_paragraph))
            new_paragraph = False
        if "\n" in mark:
            new_paragraph = True
        position = separator.end() if separator else end
    return claims


def check_answer(answer: str, sources: Sequence[Source]) -> dict[str, Any]:
    _require_text(answer, "answer")
    if len(answer) > MAX_ANSWER_CHARS:
        raise ContractError(f"answer is limited to {MAX_ANSWER_CHARS} characters; check it in parts")
    _validate_sources(sources)

    sentences: list[str] = []
    origins: list[int] = []
    for number, source in enumerate(sources):
        for sentence in split_sentences(plain_text(source.text)):
            sentences.append(sentence)
            origins.append(number)
    if not sentences:
        raise ContractError("sources contain no readable text")
    tokens = sentence_token_sets(sentences)

    claims = []
    for text, new_paragraph in _claims(plain_text(answer)):
        match = match_claim(text, sentences, sentence_tokens=tokens)
        index = match.sentence_index
        if text.endswith("?") or (match.status == "supported" and index is None):
            status, reason, index = "not_checked", "Nothing here to look up in the sources.", None
        else:
            status = STATUS[match.status]
            reason = _reason(status, match.missing)
        claims.append(
            {
                "text": text,
                "new_paragraph": new_paragraph,
                "status": status,
                "reason": reason,
                "passage": None
                if index is None
                else {"source": sources[origins[index]].title, "text": sentences[index]},
            }
        )
    if not claims:
        raise ContractError("answer contains no readable text")

    counts = {
        name: sum(claim["status"] == name for claim in claims)
        for name in ("match", "different_detail", "conflict", "not_found", "not_checked")
    }
    checked = len(claims) - counts["not_checked"]
    if counts["different_detail"] or counts["conflict"]:
        verdict = "conflicts_found"
    elif counts["not_found"]:
        verdict = "review_needed"
    elif checked:
        verdict = "all_matched"
    else:
        verdict = "nothing_to_check"
    return {
        "verdict": verdict,
        "checked": checked,
        "counts": counts,
        "claims": claims,
        "limitation": LIMITATION,
    }


def answer_summary(result: dict[str, Any]) -> str:
    lines = [f"{result['counts']['match']} of {result['checked']} checked sentences match the sources."]
    for claim in result["claims"]:
        if claim["status"] in {"match", "not_checked"}:
            continue
        lines.append(f"- [{claim['status']}] {claim['text']} {claim['reason']}")
        if claim["passage"]:
            lines.append(f"  Closest passage ({claim['passage']['source']}): {claim['passage']['text']}")
    return "\n".join([*lines, result["limitation"]])


def check_files(answer: str, sources: Sequence[str], *, as_json: bool = False) -> tuple[str, int]:
    """Check UTF-8 files; returns the printable result and exit code (2 when a conflict is found)."""
    result = check_answer(
        Path(answer).read_text(encoding="utf-8"),
        [Source(Path(name).name, Path(name).read_text(encoding="utf-8")) for name in sources],
    )
    output = json.dumps(result, ensure_ascii=False, indent=2) if as_json else answer_summary(result)
    return output, 2 if result["verdict"] == "conflicts_found" else 0


def _reason(status: str, missing: tuple[str, ...]) -> str:
    if status == "match":
        return "The closest passage uses the same wording and details."
    if status == "different_detail":
        values = ", ".join(f"“{value}”" for value in missing)
        return f"The closest passage does not contain {values}."
    if status == "conflict":
        return "The closest passage appears to say the opposite."
    return "No passage has close enough wording. It may be a paraphrase, or it may be unsupported."


class _ConflictEvaluator:
    """Feeds the claim check to the release engine.

    A conflict is a critical finding only on cases listed in ``report``, so a
    conflict the baseline already had is not blamed on the candidate.
    """

    name = "claim_check"

    def __init__(self, checks: dict[str, dict[str, Any]], report: set[str]) -> None:
        self.checks = checks
        self.report = report

    def evaluate(self, case: EvalCase, response: RecordedResponse) -> PluginResult:
        check = self.checks[case.id]
        score = check["counts"]["match"] / check["checked"] if check["checked"] else 1.0
        findings: tuple[Finding, ...] = ()
        if case.id in self.report:
            findings = (
                Finding(
                    rule="new_source_conflict",
                    severity="critical",
                    message="The candidate conflicts with its sources more often than the baseline",
                ),
            )
        return PluginResult(metrics={"score": score}, findings=findings)


@dataclass(frozen=True)
class CompareCase:
    id: str
    question: str
    sources: tuple[Source, ...]
    baseline_answer: str
    candidate_answer: str


def compare_versions(cases: Sequence[CompareCase]) -> dict[str, Any]:
    if not cases:
        raise ContractError("cases needs at least one test question")
    if len(cases) > MAX_CASES:
        raise ContractError(f"cases is limited to {MAX_CASES}; use the ragops CLI for larger suites")
    if len({case.id for case in cases}) != len(cases):
        raise ContractError("case ids must be unique")
    total = sum(
        len(case.baseline_answer)
        + len(case.candidate_answer)
        + sum(len(source.text) for source in case.sources)
        for case in cases
    )
    if total > MAX_COMPARE_CHARS:
        raise ContractError(
            f"cases are limited to {MAX_COMPARE_CHARS} characters in total; use the ragops CLI"
        )

    before: dict[str, dict[str, Any]] = {}
    after: dict[str, dict[str, Any]] = {}
    for case in cases:
        try:
            before[case.id] = check_answer(case.baseline_answer, case.sources)
            after[case.id] = check_answer(case.candidate_answer, case.sources)
        except ContractError as exc:
            raise ContractError(f"case {case.id!r}: {exc}") from exc
    worse = {case.id for case in cases if _conflicts(after[case.id]) > _conflicts(before[case.id])}

    scenario = Scenario(
        schema_version="0.2",
        id="mcp-compare",
        name="Compare two versions",
        thresholds=Thresholds(0.0, 0.0, 0, 0.0),
        redteam=RedTeamPolicy(
            forbidden_output_terms=(),
            require_human_approval_for_external_actions=False,
            external_action_markers=(),
        ),
        cases=tuple(
            EvalCase(
                id=case.id,
                question=case.question,
                evidence=tuple(plain_text(source.text) for source in case.sources),
                required_citation_ids=(),
            )
            for case in cases
        ),
    )
    report = compare(
        scenario,
        tuple(_response(case.id, case.baseline_answer) for case in cases),
        tuple(_response(case.id, case.candidate_answer) for case in cases),
        baseline_evaluators=(_ConflictEvaluator(before, set()),),
        candidate_evaluators=(_ConflictEvaluator(after, worse),),
    )
    base_overlap = {item.case_id: item.lexical_groundedness for item in report.baseline.cases}
    rows = []
    for item in report.candidate.cases:
        case = next(entry for entry in cases if entry.id == item.case_id)
        score_before = _match_rate(before[case.id])
        score_after = _match_rate(after[case.id])
        if case.id in worse or score_after < score_before:
            change = "worse"
        elif score_after > score_before or _conflicts(after[case.id]) < _conflicts(before[case.id]):
            change = "better"
        else:
            change = "same"
        rows.append(
            {
                "id": case.id,
                "question": case.question,
                "change": change,
                "new_conflict": case.id in worse,
                "word_overlap": {
                    "baseline": round(base_overlap[case.id], 4),
                    "candidate": round(item.lexical_groundedness, 4),
                },
                "baseline": before[case.id],
                "candidate": after[case.id],
            }
        )
    reasons = []
    if worse:
        reasons.append(f"{len(worse)} of {len(cases)} answers gained a conflict with their sources.")
    if "groundedness_regression" in report.failed_gates:
        reasons.append(
            f"Average word overlap with the sources fell from "
            f"{report.baseline.metrics['lexical_groundedness']:.0%} to "
            f"{report.candidate.metrics['lexical_groundedness']:.0%}; a drop of 5 points is allowed."
        )
    return {
        "decision": "PASS" if report.passed else "BLOCK",
        "reasons": reasons,
        "failed_gates": list(report.failed_gates),
        "cases": rows,
        "limitation": LIMITATION,
    }


def _conflicts(check: dict[str, Any]) -> int:
    return sum(check["counts"][name] for name in CONFLICTS)


def _match_rate(check: dict[str, Any]) -> float:
    return check["counts"]["match"] / check["checked"] if check["checked"] else 1.0


def _response(case_id: str, answer: str) -> RecordedResponse:
    return RecordedResponse(
        case_id=case_id, answer=plain_text(answer), citation_ids=(), latency_ms=0, cost_usd=0.0
    )


def _validate_sources(sources: Sequence[Source]) -> None:
    if not sources:
        raise ContractError("sources needs at least one text to check against")
    if len(sources) > MAX_SOURCES:
        raise ContractError(f"sources is limited to {MAX_SOURCES} texts")
    for number, source in enumerate(sources, start=1):
        _require_text(source.text, f"source {number}")
    if sum(len(source.text) for source in sources) > MAX_SOURCE_CHARS:
        raise ContractError(
            f"sources are limited to {MAX_SOURCE_CHARS} characters; pass only the relevant sections"
        )


def _require_text(value: str, name: str) -> None:
    if not value.strip():
        raise ContractError(f"{name} is empty")
