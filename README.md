# RAGOps

**Check AI answers against their sources, and block releases that make your RAG system or agent worse.**

[![PyPI](https://img.shields.io/pypi/v/ragops)](https://pypi.org/project/ragops/)
[![Python](https://img.shields.io/pypi/pyversions/ragops)](https://pypi.org/project/ragops/)
[![License](https://img.shields.io/badge/license-Apache--2.0-blue)](LICENSE)

![An answer with two sentences underlined because they disagree with the returns policy; the first says 14 days where the policy says 30](https://raw.githubusercontent.com/thangldw/ragops/main/docs/images/answer-check.webp)

RAGOps runs on your computer. The core has no dependencies, makes no network calls, and needs no account, API key or
AI provider. The same input always gives the same result.

| You want to | Start with |
| --- | --- |
| Know whether a summary or AI answer matches its documents | [Check an answer](#check-an-answer) |
| Know whether a new prompt, model or index is safe to ship | [Gate a release](#gate-a-release) |

## Check an answer

```bash
pip install ragops
ragops check-answer --answer summary.md --source policy.md
```

Each sentence is compared with the closest passage in your files. RAGOps points out numbers, names and negation that
differ, and exits with `2` when it finds a conflict.

You can also ask in chat, for example "Check this summary against the attached policy":

| Where | Setup |
| --- | --- |
| Claude Code, or Cowork on your computer | `/plugin marketplace add thangldw/ragops`, then `/plugin install ragops-local@ragops` (needs [uv](https://docs.astral.sh/uv/)) |
| Claude Desktop | Open the `.mcpb` file from the [latest release](https://github.com/thangldw/ragops/releases/latest) |
| Codex and other MCP clients | `pip install 'ragops[mcp]'`, then run `ragops mcp` |
| ChatGPT | The `check-answer` skill, in plugin version 2.8.0 or later ([listing](https://chatgpt.com/plugins/plugins_6a6ed9e25c60819194c48f4233ae507e)) |

The interactive view above appears in chat apps that support MCP Apps; others show the same findings as text. See the
[MCP app guide](docs/mcp-app.md).

## Gate a release

Try it on built-in sample data:

```bash
ragops demo --profile engineer --output ./demo-output
```

Then open `demo-output/release-report.html`. The demo is meant to end in `BLOCK`: the candidate lost half of its citations.

![Release report: four failed gates, with citation coverage down from 1 to 0.5](https://raw.githubusercontent.com/thangldw/ragops/main/docs/images/release-report.webp)

RAGOps compares recorded answers from a new version with a baseline you accepted, applies your policy, and gives one
decision with the cases behind it.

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

**Use your own logs.** Turn them into a first test suite, draft a policy from it, and gate the next version:

```bash
ragops init --from logs.jsonl --output gate
ragops policy-suggest --scenario gate/scenario.json --baseline gate/responses.json --output policy.toml
ragops gate-v2 --scenario gate/scenario.json --baseline gate/responses.json \
  --candidate candidate.json --policy policy.toml
```

Review the drafted policy before you rely on it. `gate-v2` exits with `2` on `BLOCK`. [Quick start with your own data](docs/quickstart-init.md)
covers Langfuse, OpenAI and Anthropic logs.

**Before every push, without CI.** Git runs the gate on your computer and stops the push on `BLOCK`:

```bash
ragops hook install --scenario gate/scenario.json --baseline gate/responses.json \
  --candidate candidate.json --policy policy.toml
```

It checks the answers recorded in the candidate file, so record them again after you change your system.
`git push --no-verify` skips it once, and `ragops hook uninstall` removes it.

**In CI.** Use the [GitHub Action](docs/examples/github-action-release-gate.yml) or the
[GitLab example](docs/examples/gitlab-ci-ragops.yml). Results are also written as JUnit, SARIF and a job summary.

**In Claude.** `/plugin install ragops@ragops` adds skills that run these commands and explain the result. On Claude Code
2.1.275 or later, one step is enough: `/plugin install ragops --marketplace thangldw/ragops`. The plugin is also in
[Claude's plugin directory](https://claude.ai/customize/plugins/id/4a6630e7-2d6d-43a1-9bfe-031e09ea823d%40anthropic-plugin-directory?via=directory),
where the version is older and has no answer check. [Plugin guide](docs/claude-plugin.md).

## Go further

| Question | Command |
| --- | --- |
| Does the answer really depend on the evidence? | [`counterfactual`](docs/counterfactual-test.md) changes the evidence and asks your system again |
| Do answers change from run to run? | `collect-runs`, then `stability` |
| Can I trust the scorer? | `calibrate` with your own human labels, then `triage` to send only uncertain cases to a person |
| How do I stop a production failure from coming back? | `mine` turns flagged logs into test cases |
| Can I use scores from Ragas, DeepEval, Phoenix, LangSmith, MLflow or Promptfoo? | [`adapter`](docs/adapters.md) imports them |
| Is there an API and web page? | `pip install 'ragops[api]'`, set `RAGOPS_API_KEY`, then `ragops serve` |

[The production loop](docs/production-loop.md) shows how these fit together. Run `ragops COMMAND --help` for every option.

## Know the limits

- **It compares wording, not meaning.** A correct paraphrase can be flagged, and a match does not prove that the source is right.
- **It works best on short, factual answers.** On 97 short pairs written by the maintainer, `strict_grounding`, the rules behind the
  answer check, was right 93% of the time. On long answers in the public RAGTruth data it was close to chance. The default
  `lexical_groundedness` score is simpler and has its own errors. See [measured accuracy](docs/evaluator-accuracy.md).
- **A `PASS` is evidence, not proof.** It means your policy found no blocking regression in the cases you recorded.
- **There is no production adoption evidence yet.** The demo and bundled data are synthetic.

For checks based on meaning, import scores from another evaluator and calibrate them against human labels.

## Documentation

- **Use:** [MCP app](docs/mcp-app.md) · [Claude plugins](docs/claude-plugin.md) · [Your own data](docs/quickstart-init.md) ·
  [Production loop](docs/production-loop.md) · [Semantic evaluator](docs/semantic-evaluator.md) · [Adapters](docs/adapters.md)
- **Evidence:** [Accuracy](docs/evaluator-accuracy.md) · [RAGTruth](docs/case-study-ragtruth.md) · [HaluEval](docs/case-study-halueval.md)
- **Reference:** [Architecture](docs/ARCHITECTURE.md) · [Contracts](docs/CONTRACTS.md) · [Governance](docs/governance.md) ·
  [Operations](docs/OPERATIONS.md)
- **Project:** [v2.10.0 release notes](docs/releases/v2.10.0.md) · [Changelog](CHANGELOG.md) · [Contributing](CONTRIBUTING.md) ·
  [Support](SUPPORT.md) · [Security](SECURITY.md) · [Privacy](PRIVACY.md) · [Terms](TERMS.md)

Teams that want to try a release gate on a real workflow can read the [pilot offer](docs/gtm/design-partner-offer.md).

## License

[Apache License 2.0](LICENSE). See [NOTICE](NOTICE).
