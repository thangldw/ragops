# RAGOps for Claude Code and Cowork

The marketplace has two plugins. Both run on your machine, with no account or API key.

| Plugin | Contents | Needs |
| --- | --- | --- |
| `ragops` | Skills: `evaluate-ai-release` gates a RAG or agent release and explains the result; `check-answer` checks an answer against its source files | Python 3.11+, `pip install ragops` |
| `ragops-local` | A local MCP server with the same answer check, a version comparison and an interactive view (see [MCP app](mcp-app.md)) | Python 3.11+, [uv](https://docs.astral.sh/uv/), which downloads locked packages on first start |

## Install

```text
/plugin marketplace add thangldw/ragops
/plugin install ragops@ragops
/plugin install ragops-local@ragops
```

Install either one or both.

On Claude Code 2.1.275 or later one step is enough for the skills: `/plugin install ragops --marketplace thangldw/ragops`.

## Use

Ask in plain language, for example:

- "Check this summary against the attached policy."
- "Compare this candidate with the accepted baseline and explain the release decision."
- "Does the benchmark cover high-severity failure modes?"
- "Mine our thumbs-down logs into the scenario and re-run the gate."
- "Do these answers actually depend on the retrieved evidence?" (calls your system; Claude will say how many calls first)

The release skill treats exit code 2 as an evaluated BLOCK, 3 (counterfactual) as INCONCLUSIVE, refuses to weaken
thresholds to obtain a pass, and never merges, tags or deploys on its own.

## What it does not do

- It is evidence for a release decision, not proof that a system is correct or safe. Grounding scores are
  lexical or claim-level; see the [RAGOps case studies](case-study-ragtruth.md) for measured limits.
- The bundled demo is synthetic. Nothing in the plugin implies production adoption.
- There is no hosted connector: the plugin runs on your machine.

## For maintainers

Skills for working on this repository live in `.claude/skills/` so they are not shipped to plugin users.
The plugins live in `plugins/ragops/` and `plugins/ragops-local/` (the marketplace at the repository root points to them). Claude's directory tracks `plugins/ragops/` and accepts scripts, lockfiles, HTML and local MCP servers only from Verified organizations, so keep that folder to Markdown, JSON and images; the local validator does not check this, but a test does. Before a release run `claude plugin validate plugins/ragops --profile directory --strict` on a fresh checkout and keep both `plugin.json` files
in step with `pyproject.toml` (`python scripts/release_tools.py bump` does it).
