from __future__ import annotations

import html
from typing import Any

from ragops.models import (
    CaseResult,
    ComparisonReport,
    EvaluationReport,
    EvaluatorDriftReport,
    SequentialComparisonReport,
    StatisticalComparisonReport,
)


def evaluation_markdown(report: EvaluationReport) -> str:
    status = "PASS" if report.passed else "FAIL"
    lines = [
        f"# RAGOps evaluation: {status}",
        "",
        f"Scenario: `{report.scenario_id}`",
        "",
        "| Metric | Value |",
        "| --- | ---: |",
    ]
    lines.extend(f"| {name} | {_format(value)} |" for name, value in report.metrics.items())
    lines.extend(["", "## Failed gates", ""])
    lines.extend(f"- `{gate}`" for gate in report.failed_gates)
    if not report.failed_gates:
        lines.append("None.")
    return "\n".join(lines) + "\n"


def comparison_markdown(report: ComparisonReport) -> str:
    status = "PASS" if report.passed else "FAIL"
    lines = [
        f"# RAGOps regression check: {status} {'✅' if report.passed else '⛔'}",
        "",
        f"Scenario: `{report.scenario_id}` · {len(report.candidate.cases)} cases · "
        f"{len(report.deltas)} metrics compared · {len(report.failed_gates)} failed gates",
        "",
        "| Metric | Baseline | Candidate | Delta |",
        "| --- | ---: | ---: | ---: |",
    ]
    for name, delta in report.deltas.items():
        lines.append(
            f"| {name} | {_format(report.baseline.metrics[name])} | "
            f"{_format(report.candidate.metrics[name])} | {_signed(delta)} |"
        )
    lines.extend(["", "## Failed gates", ""])
    lines.extend(f"- `{gate}`" for gate in report.failed_gates)
    if not report.failed_gates:
        lines.append("None.")
    return "\n".join(lines) + "\n"


def comparison_html(report: ComparisonReport) -> str:
    status = "PASS" if report.passed else "FAIL"
    status_class = "pass" if report.passed else "fail"
    rows = "".join(
        "<tr>"
        f"<td>{html.escape(name)}</td>"
        f"<td>{_format(report.baseline.metrics[name])}</td>"
        f"<td>{_format(report.candidate.metrics[name])}</td>"
        f"<td>{_signed(delta)}</td>"
        f"<td>{_bars(report.baseline.metrics[name], report.candidate.metrics[name])}</td>"
        "</tr>"
        for name, delta in report.deltas.items()
    )
    clean = sum(1 for case in report.candidate.cases if not case.findings)
    tiles = (
        '<div class="tiles">'
        f"<div><strong>{len(report.candidate.cases)}</strong><span>cases</span></div>"
        f"<div><strong>{len(report.deltas)}</strong><span>metrics compared</span></div>"
        f'<div class="{"ok-tile" if not report.failed_gates else "bad-tile"}">'
        f"<strong>{len(report.failed_gates)}</strong><span>failed gates</span></div>"
        f'<div class="{"ok-tile" if clean == len(report.candidate.cases) else "warn-tile"}">'
        f"<strong>{clean}/{len(report.candidate.cases)}</strong>"
        "<span>candidate cases without findings</span></div>"
        "</div>"
    )
    gates = "".join(f"<li><code>{html.escape(gate)}</code></li>" for gate in report.failed_gates)
    gates = gates or '<li class="none">None. Every gate passed.</li>'
    baseline_cases = {case.case_id: case for case in report.baseline.cases}
    case_rows = "".join(
        _case_comparison_row(case, baseline_cases.get(case.case_id))
        for case in report.candidate.cases
    )
    changed = sum(
        1
        for case in report.candidate.cases
        if _case_changed(case, baseline_cases.get(case.case_id))
    )
    changed_note = (
        f"{changed} of {len(report.candidate.cases)} cases changed. "
        "A changed value shows the baseline first; green is better, red is worse. "
        '<span class="tag">new</span> marks a finding the baseline did not have.'
    )
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>{"✅" if report.passed else "⛔"} {status} · RAGOps regression report</title>
<link rel="icon" href="{_favicon(report.passed)}">
<style>
body{{font:16px/1.55 system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;max-width:960px;margin:40px auto;padding:0 20px;color:#172033}}
.status{{display:inline-block;padding:6px 12px;border-radius:999px;font-weight:700}}
.pass{{background:#d1fae5;color:#065f46}}.fail{{background:#fee2e2;color:#991b1b}}
table{{border-collapse:collapse;width:100%;margin:24px 0}}th,td{{padding:10px;border-bottom:1px solid #d7dce5;text-align:right}}
th:first-child,td:first-child{{text-align:left}}code{{background:#f3f4f6;padding:2px 5px;border-radius:4px}}
.critical{{color:#991b1b;font-weight:700}}.ok{{color:#065f46}}
.gates{{list-style:none;padding:0}}.gates li{{border:1px solid #f3b4b4;background:#fdecec;border-radius:8px;
padding:8px 12px;margin:0 0 6px}}.gates li::before{{content:"✕ ";color:#b91c1c;font-weight:700}}
.gates li.none{{border-color:#a7e3c4;background:#ecfdf5}}.gates li.none::before{{content:"✓ ";color:#047857}}
.tiles{{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:12px;margin:20px 0}}
.tiles div{{border:1px solid #d7dce5;border-left:4px solid #4c78a8;border-radius:8px;padding:10px 14px}}
.tiles strong{{display:block;font-size:26px;line-height:1.1}}.tiles span{{color:#5f6b7a;font-size:13px}}
.tiles .ok-tile{{border-left-color:#10b981}}.tiles .warn-tile{{border-left-color:#f59e0b}}.tiles .bad-tile{{border-left-color:#ef4444}}
.bars{{display:grid;gap:3px;min-width:120px}}.bars i{{display:block;height:6px;border-radius:3px}}
.note{{color:#5f6b7a;font-size:14px}}.was{{color:#5f6b7a;text-decoration:line-through;margin-right:4px}}.better{{color:#047857;font-weight:600}}.worse{{color:#b91c1c;font-weight:600}}.tag{{display:inline-block;font-size:11px;font-weight:700;text-transform:uppercase;padding:0 5px;border-radius:4px;background:#fde68a;color:#78350f;margin-right:4px}}
.bars .b{{background:#c3cad6}}tr.has-findings td:first-child{{box-shadow:inset 3px 0 #f59e0b}}.bars .c{{background:#4c78a8}}
@media (prefers-color-scheme:dark){{
  body{{background:#0f1521;color:#e6ebf3}}th,td{{border-color:#2a3446}}code{{background:#1c2535}}
  .tiles div{{border-color:#2a3446}}.tiles span,footer{{color:#9aa6b8}}a{{color:#8ab4f8}}
  .pass{{background:#064e3b;color:#a7f3d0}}.fail{{background:#7f1d1d;color:#fecaca}}
  .gates li{{background:#3b1416;border-color:#7f1d1d}}.gates li.none{{background:#0b3b2c;border-color:#065f46}}
  .bars .b{{background:#3a4558}}.bars .c{{background:#7aa7e0}}
  .note,.was{{color:#9aa6b8}}.better{{color:#6ee7b7}}.worse{{color:#fca5a5}}
}}
footer{{margin-top:32px;color:#5f6b7a;font-size:13px}}
@media print{{
  @page{{size:A4;margin:14mm}}
  body{{max-width:none;margin:0;padding:0;color:#111;font-size:11pt}}
  h1,h2{{break-after:avoid}}table{{break-inside:auto}}
  tr{{break-inside:avoid;break-after:auto}}
  .status{{border:1px solid currentColor;background:transparent!important}}
  body{{background:#fff!important;color:#111!important}}.bars{{display:none}}
  a{{color:inherit;text-decoration:none}}
  footer{{border-top:1px solid #bbb;padding-top:10px}}
}}
</style></head><body>
<h1>RAGOps regression report</h1><p class="status {status_class}">{status}</p>
<p>Scenario: <code>{html.escape(report.scenario_id)}</code></p>
{tiles}
<table><thead><tr><th>Metric</th><th>Baseline</th><th>Candidate</th><th>Delta</th><th>Baseline / candidate</th></tr></thead>
<tbody>{rows}</tbody></table><h2>Failed gates</h2><ul class="gates">{gates}</ul>
<h2>Case drill-down: baseline → candidate</h2>
<p class="note">{changed_note}</p>
<table class="cases"><thead><tr><th>Case</th><th>Citation coverage</th><th>Citation precision</th><th>Groundedness</th><th>Latency</th><th>Cost</th><th>Candidate findings</th></tr></thead>
<tbody>{case_rows}</tbody></table>
<footer><p>Generated by <a href="https://github.com/thangldw/ragops">RAGOps</a> —
portable release evidence for RAG and agent systems.</p></footer>
</body></html>"""


def demo_profile_markdown(
    profile: str,
    report: ComparisonReport,
    evidence_manifest: dict[str, Any],
) -> str:
    decision = "PASS" if report.passed else "BLOCK"
    common = [
        f"# RAGOps {profile} demo view: {decision}",
        "",
        "Evidence classification: `synthetic`.",
        "This credential-free benchmark does not demonstrate live deployment or customer usage.",
        "",
    ]
    if profile == "executive":
        common.extend(
            [
                "## Release risk",
                "",
                "The candidate loses required citations and grounded answers while latency and cost remain acceptable.",
                "",
                "## Required action",
                "",
                "Hold release, repair the affected retrieval/answer path, then rerun the same evidence contract.",
            ]
        )
    elif profile == "engineer":
        common.extend(
            [
                "## Metric deltas",
                "",
                "| Metric | Baseline | Candidate | Delta |",
                "| --- | ---: | ---: | ---: |",
            ]
        )
        for name, delta in report.deltas.items():
            common.append(
                f"| {name} | {_format(report.baseline.metrics[name])} | "
                f"{_format(report.candidate.metrics[name])} | {_signed(delta)} |"
            )
        common.extend(["", "## Blocking gates", ""])
        common.extend(f"- `{gate}`" for gate in report.failed_gates)
    elif profile == "auditor":
        common.extend(["## Evidence manifest", ""])
        common.extend(
            f"- `{item['logical_name']}`: `{item['sha256']}`"
            for item in evidence_manifest["artifacts"]
        )
        common.extend(["", "## Declared limitations", ""])
        common.extend(f"- {item}" for item in evidence_manifest["limitations"])
    else:
        raise ValueError(f"unknown demo profile: {profile}")
    return "\n".join(common) + "\n"


def statistical_comparison_markdown(report: StatisticalComparisonReport) -> str:
    status = "PASS" if report.passed else "BLOCK"
    confidence = f"{report.confidence:.1%}"
    lines = [
        f"# RAGOps statistical regression check: {status}",
        "",
        f"Scenario: `{report.scenario_id}`",
        f"Evidence: {report.case_count} distinct cases, "
        f"{report.baseline_observations} baseline observations, "
        f"{report.candidate_observations} candidate observations",
        f"Method: `{report.method}` at {confidence} confidence, "
        f"{report.resamples} resamples, seed `{report.seed}`",
        "",
        "| Metric | Baseline | Candidate | Delta | Candidate bound | Regression bound | Result |",
        "| --- | ---: | ---: | ---: | ---: | ---: | --- |",
    ]
    for name, result in report.metrics.items():
        result_label = "PASS" if result.passed else "BLOCK"
        lines.append(
            f"| {name} | {_format(result.baseline_mean)} | "
            f"{_format(result.candidate_mean)} | {_signed(result.delta)} | "
            f"{_optional(result.candidate_bound)} | "
            f"{_optional(result.regression_bound)} | {result_label} |"
        )
    lines.extend(["", "## Failed gates", ""])
    lines.extend(f"- `{gate}`" for gate in report.failed_gates)
    if not report.failed_gates:
        lines.append("None.")
    lines.extend(
        [
            "",
            "## Provenance",
            "",
            f"- Scenario digest: `{report.provenance['scenario_digest']}`",
            f"- Changed axes: `{', '.join(report.provenance['changed_axes']) or 'none'}`",
            f"- Dataset: `{report.provenance['baseline']['dataset']}`",
            f"- Evaluator: `{report.provenance['baseline']['evaluator']}`",
            f"- Baseline model: `{report.provenance['baseline']['model']}`",
            f"- Candidate model: `{report.provenance['candidate']['model']}`",
            f"- Environment: `{report.provenance['baseline']['environment']}`",
        ]
    )
    return "\n".join(lines) + "\n"


def evaluator_drift_markdown(report: EvaluatorDriftReport) -> str:
    status = "PASS" if report.passed else "BLOCK"
    lines = [
        f"# RAGOps evaluator drift check: {status}",
        "",
        f"Scenario: `{report.scenario_id}`",
        f"Evidence: {report.case_count} frozen anchor cases, "
        f"{report.reference_observations} reference observations, "
        f"{report.current_observations} current observations",
        f"Method: `{report.method}` at {report.confidence:.1%} confidence",
        "",
        "| Metric | Reference | Current | Delta | Lower | Upper | Tolerance | Result |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |",
    ]
    for name, result in report.metrics.items():
        lines.append(
            f"| {name} | {_format(result.reference_mean)} | "
            f"{_format(result.current_mean)} | {_signed(result.delta)} | "
            f"{_optional(result.lower_bound)} | {_optional(result.upper_bound)} | "
            f"±{_format(result.max_absolute_change)} | "
            f"{'PASS' if result.passed else 'BLOCK'} |"
        )
    lines.extend(["", "## Failed gates", ""])
    lines.extend(f"- `{gate}`" for gate in report.failed_gates)
    if not report.failed_gates:
        lines.append("None.")
    lines.extend(
        [
            "",
            "## Evaluator provenance",
            "",
            f"- Evidence: `{report.provenance['evidence']}`",
            f"- Reference: `{report.provenance['reference_evaluator']}`",
            f"- Current: `{report.provenance['current_evaluator']}`",
        ]
    )
    return "\n".join(lines) + "\n"


def sequential_comparison_markdown(report: SequentialComparisonReport) -> str:
    status = report.decision.upper()
    lines = [
        f"# RAGOps sequential regression check: {status}",
        "",
        f"Scenario: `{report.scenario_id}`",
        f"Evidence: {report.case_count} cases, {report.available_repeats} complete repeats",
        f"Plan: maximum {report.maximum_repeats} repeats; method `{report.method}`",
        "",
        "| Look | Boundary confidence | Decision |",
        "| ---: | ---: | --- |",
    ]
    lines.extend(
        f"| {look.repeat_count} | {look.boundary_confidence:.3%} | {look.decision.upper()} |"
        for look in report.looks
    )
    if not report.looks:
        lines.append("| n/a | n/a | CONTINUE |")
    if report.looks:
        lines.extend(
            [
                "",
                "## Latest metric bounds",
                "",
                "| Metric | Candidate interval | Regression interval | Decision |",
                "| --- | ---: | ---: | --- |",
            ]
        )
        for name, result in report.looks[-1].metrics.items():
            lines.append(
                f"| {name} | [{_format(result.candidate_lower)}, "
                f"{_format(result.candidate_upper)}] | "
                f"[{_format(result.regression_lower)}, "
                f"{_format(result.regression_upper)}] | "
                f"{result.decision.upper()} |"
            )
    lines.extend(["", "## Gate reasons", ""])
    lines.extend(f"- `{gate}`" for gate in report.failed_gates)
    if not report.failed_gates:
        lines.append("None.")
    return "\n".join(lines) + "\n"


# (attribute, higher_is_better, formatter) for the per-case columns.
_CASE_COLUMNS = (
    ("citation_coverage", True, lambda v: _format(v)),
    ("citation_precision", True, lambda v: _format(v)),
    ("lexical_groundedness", True, lambda v: _format(v)),
    ("latency_ms", False, lambda v: f"{v} ms"),
    ("cost_usd", False, lambda v: f"${_format(v)}"),
)


def _case_changed(case: CaseResult, base: CaseResult | None) -> bool:
    if base is None:
        return True
    if any(getattr(case, attr) != getattr(base, attr) for attr, _, _ in _CASE_COLUMNS):
        return True
    return _finding_keys(case) != _finding_keys(base)


def _finding_keys(case: CaseResult) -> set[tuple[str, str]]:
    return {(finding.rule, finding.message) for finding in case.findings}


def _case_cell(case: CaseResult, base: CaseResult | None, attr: str, higher: bool, fmt: Any) -> str:
    now = getattr(case, attr)
    if base is None or getattr(base, attr) == now:
        return f"<td>{fmt(now)}</td>"
    was = getattr(base, attr)
    better = now > was if higher else now < was
    return (
        f'<td><span class="was">{fmt(was)}</span>'
        f'<span class="{"better" if better else "worse"}">{fmt(now)}</span></td>'
    )


def _case_comparison_row(case: CaseResult, base: CaseResult | None) -> str:
    old = _finding_keys(base) if base is not None else set()
    finding_items = "".join(
        f'<li class="{html.escape(finding.severity)}">'
        + ('<span class="tag">new</span>' if (finding.rule, finding.message) not in old else "")
        + f"{html.escape(finding.rule)}: {html.escape(finding.message)}</li>"
        for finding in case.findings
    )
    fixed = len(old - _finding_keys(case))
    fixed_html = f'<span class="better">{fixed} fixed</span>' if fixed else ""
    finding_html = (
        f"<ul>{finding_items}</ul>{fixed_html}"
        if finding_items
        else (fixed_html or '<span class="ok">None</span>')
    )
    new_case = ' <span class="tag">new case</span>' if base is None else ""
    return (
        ('<tr class="has-findings">' if case.findings else "<tr>")
        + f"<td><code>{html.escape(case.case_id)}</code>{new_case}</td>"
        + "".join(_case_cell(case, base, *column) for column in _CASE_COLUMNS)
        + f"<td>{finding_html}</td>"
        "</tr>"
    )


def _favicon(passed: bool) -> str:
    """Inline SVG favicon (data URI, no network): a green check or a red cross on a round badge."""
    colour, mark = (
        ("%2310b981", "M9 16l5 5 9-11") if passed else ("%23ef4444", "M10 10l12 12M22 10L10 22")
    )
    return (
        "data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'>"
        f"<circle cx='16' cy='16' r='15' fill='{colour}'/><path d='{mark}' stroke='white' "
        "stroke-width='3.5' fill='none' stroke-linecap='round' stroke-linejoin='round'/></svg>"
    )


def _bars(baseline: float, candidate: float) -> str:
    """Two bars on a shared scale; no colour judgement, since better is up for some metrics and down for others."""
    top = max(abs(baseline), abs(candidate)) or 1.0
    width = [round(100 * abs(value) / top) for value in (baseline, candidate)]
    return (
        f'<div class="bars" aria-hidden="true"><i class="b" style="width:{width[0]}%"></i>'
        f'<i class="c" style="width:{width[1]}%"></i></div>'
    )


def _format(value: float) -> str:
    return f"{value:.4f}".rstrip("0").rstrip(".")


def _signed(value: float) -> str:
    return f"{value:+.4f}".rstrip("0").rstrip(".")


def _optional(value: float | None) -> str:
    return "n/a" if value is None else _format(value)
