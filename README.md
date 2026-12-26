# RAGOps

Offline, reproducible release gates for RAG systems and AI agents.

```mermaid
%%{init: {"theme":"base","themeVariables":{"background":"#FFFFFF","fontFamily":"Arial, sans-serif","lineColor":"#667085","primaryTextColor":"#172B4D"}}}%%
flowchart LR
    S["Scenario"]:::yellow
    B["Accepted baseline"]:::blue
    C["Candidate traces"]:::purple
    E["Evaluators & policy"]:::green
    G{"PASS / WARN / BLOCK"}:::pink
    S --> E
    B --> E
    C --> E --> G
    classDef yellow fill:#FFF4A3,stroke:#C9A227,stroke-width:2px,color:#172B4D
    classDef blue fill:#D9EAFD,stroke:#4C78A8,stroke-width:2px,color:#172B4D
    classDef purple fill:#E9DDF7,stroke:#8064A2,stroke-width:2px,color:#172B4D
    classDef green fill:#DDF5E3,stroke:#4F9D69,stroke-width:2px,color:#172B4D
    classDef pink fill:#FFE1E6,stroke:#C96A7B,stroke-width:2px,color:#172B4D
```

RAGOps compares recorded candidate behavior with an accepted baseline, applies a versioned release policy,
and emits one canonical `PASS`, `WARN` or `BLOCK` decision across JSON, Markdown, HTML, JUnit, SARIF and
GitHub Summary. The dependency-free core performs no network calls. Optional adapters import vendor
exports; the API/workbench ships in the wheel through the `api` extra.

**Latest release:** [v2.8.1](https://github.com/thangldw/ragops/releases/tag/v2.8.1)
([release notes](docs/releases/v2.8.1.md), [PyPI](https://pypi.org/project/ragops/)). `main` may contain
later changes (see [CHANGELOG.md](CHANGELOG.md)); they do not replace the published artifact or its
recorded verification.

## Quick start

Requires Python 3.11+.

```bash
pip install ragops
ragops demo --profile engineer --output ./demo-output
ragops evidence verify --bundle ./demo-output/evidence
open ./demo-output/release-report.html
```

On Windows PowerShell, replace the final command with `Start-Process ./demo-output/release-report.html`.

The credential-free demo intentionally returns `BLOCK`: citation coverage `1.0 -> 0.5`, citation
precision `1.0 -> 0.5`, and lexical groundedness `1.0 -> 0.6`. It is synthetic benchmark evidence, not
production adoption evidence.

Install `ragops[api]` and run `ragops serve` for the local authenticated API/workbench. Use
`ragops adapter list` for Phoenix, Ragas, DeepEval, LangSmith, MLflow, Promptfoo, custom JSON and
installed entry-point adapters.

## Use it from Claude Code or Cowork

```text
/plugin marketplace add thangldw/ragops
/plugin install ragops@ragops
```

On Claude Code 2.1.275 or later this works in one step:
`/plugin install ragops --marketplace thangldw/ragops`. Details: [docs/claude-plugin.md](docs/claude-plugin.md).

The ChatGPT and Codex package contains skills only. So does the `ragops` Claude plugin; the
separate `ragops-local` plugin adds a local MCP server. There is no hosted MCP connector. See the [directory submission package](docs/submission/DIRECTORY_SUBMISSION.md).

## Check answers inside the chat

RAGOps shows which sentences of an answer match their sources and which need review, and compares two
versions of an AI system. Everything runs on your computer: no account, hosted server or fee.

| Where | How |
| --- | --- |
| Claude Code, Cowork on your computer | `/plugin install ragops-local@ragops` after adding the marketplace above (needs [uv](https://docs.astral.sh/uv/)) |
| Claude Desktop chat | Open the `.mcpb` file from a [release](https://github.com/thangldw/ragops/releases) |
| Codex | `codex mcp add ragops -- ragops mcp` after installing `ragops[mcp]` |
| ChatGPT | The `check-answer` skill in the plugin |
| Terminal | `ragops check-answer --answer summary.md --source policy.md` |

Setup and limits: [MCP app](docs/mcp-app.md).

## Workflows

- **Counterfactual test.** Does the answer really come from the evidence? `ragops counterfactual --scenario s.json --responses r.json --answer-command "python my_app.py"` removes the supporting passages and swaps the numbers, asks your system again and flags answers that do not react ([how it works and its limits](docs/counterfactual-test.md)). To check the checks on your own scenario first, run `ragops counterfactual-selftest --scenario s.json --responses r.json`: it reports per perturbation whether an evidence-copying reference is left alone and a failing system is caught (`valid`, `weak` or `too_few_cases`).
- **Scorer calibration.** Not sure the scorer is right? `ragops calibrate --target-accuracy 0.9` finds, from your own human labels, how far from the threshold a score must be to be trusted, and `ragops triage` then auto-decides those cases and queues only the uncertain ones for a person.
- **Stability.** Is the same question answered differently on each run? `ragops collect-runs` records repeats, then `ragops stability --bundle runs.json --baseline-bundle old-runs.json --max-stddev-increase 0.05` blocks a candidate that became less repeatable even if its average score did not change.
- **Production mining.** Found a bad answer in production? `ragops mine --from logs.jsonl --scenario scenario.json --responses responses.json --output next/` adds every thumbs-down, low-rating or escalated log to the scenario as a regression case, so the suite grows with each incident.
- **Policy suggestion.** No release policy yet? `ragops policy-suggest --scenario scenario.json --baseline responses.json --output policy.toml` generates a slice-aware policy v2 from your accepted baseline (review it before use), which `ragops gate-v2` then applies.
- **Release gate in a pipeline.** `action.yml` applies a policy v2 to recorded baseline and candidate
  responses and fails the step only on `BLOCK`.

## Evaluator limits

`lexical_groundedness` is a transparent lexical-overlap baseline, not a semantic judge: a correct paraphrase can score low and a wrong answer that reuses evidence vocabulary can score high. Japanese/Chinese text is compared as character bigrams and Vietnamese is NFC-normalized. For a stricter deterministic check (claim-level, exact numbers, negation) use `--evaluator strict_grounding`; measured accuracy and known failures are in [evaluator accuracy](docs/evaluator-accuracy.md). For semantic grounding, import Ragas/DeepEval scores through the adapters and calibrate against human labels.

## Usage evidence

Local CLI usage evidence is disabled by default. Set `RAGOPS_USAGE_LOG` to an explicit JSONL path to record only the UTC timestamp, RAGOps version, top-level command, and exit code; arguments and file paths are never recorded. Summarize the file with `ragops usage-report --events usage.jsonl`. Use the consent-aware `pilot-report` contract and the [production pilot runbook](docs/gtm/production-pilot.md) for production adoption evidence.

## Development

```bash
pip install -e '.[dev]'
ruff check .
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 pytest -q
```

Mutation testing and other conventions are in [CONTRIBUTING.md](CONTRIBUTING.md).

## Documentation

[Architecture](docs/ARCHITECTURE.md) · [Contracts](docs/CONTRACTS.md) · [Governance](docs/governance.md) ·
[Operations](docs/OPERATIONS.md) · [Production loop](docs/production-loop.md) ·
[MCP app](docs/mcp-app.md) · [Counterfactual test](docs/counterfactual-test.md) · [Evaluator accuracy](docs/evaluator-accuracy.md)

[Privacy](PRIVACY.md) · [Terms](TERMS.md) · [Support](SUPPORT.md) · [Security](SECURITY.md)

## License

[Apache License 2.0](LICENSE). See [NOTICE](NOTICE).
