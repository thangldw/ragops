# MCP app for ChatGPT, Claude and other hosts

RAGOps answers one question inside the chat: is this answer backed by the documents it is based on?
It has two read-only tools and one interactive view.

| Tool | Use it for | Result |
| --- | --- | --- |
| `check_answer` | One answer and its source texts | Status and closest passage for every sentence |
| `compare_versions` | The same test questions answered by two versions of an AI system | `PASS` or `BLOCK`, and the answers that changed |

In the view, selecting a sentence opens its closest passage. Where the host supports it, the user can edit
the answer and check it again, or ask the assistant for a corrected answer. Hosts without MCP Apps support
get the same findings as text.

## Run it on your computer

Everything runs locally over stdio. The project hosts no server, and there is nothing to pay for or sign up to.
Your chat application still handles the text you give it under its own terms.

**Claude Code, and Cowork on your computer.** Install [uv](https://docs.astral.sh/uv/) and Python 3.11+, then:

```text
/plugin marketplace add thangldw/ragops
/plugin install ragops@ragops
```

The plugin contains the server. The first start downloads its locked Python packages from PyPI; later starts
use the cache.

**Claude Desktop chat (macOS, Windows).** Download `ragops-VERSION.mcpb` from the
[releases](https://github.com/thangldw/ragops/releases) and open it, or select it under Settings > Extensions >
Advanced settings > Install Extension.

**Codex.** Run `pip install 'ragops[mcp]'`, then `codex mcp add ragops -- ragops mcp`.

**ChatGPT.** ChatGPT on the web cannot start a program on your computer. Use the `check-answer` skill in the
plugin, which runs the same check without a server and reports in text. To get the interactive view as well,
connect `ragops mcp` through your own
[Secure MCP Tunnel](https://developers.openai.com/api/docs/guides/secure-mcp-tunnels); this needs an OpenAI
Platform account, an API key, and permission to add custom MCP servers.

**Terminal.** `ragops check-answer --answer summary.md --source policy.md` exits `2` when it finds a conflict.

Until the next release, use `main`: `pip install 'ragops[mcp] @ git+https://github.com/thangldw/ragops'`.

Then ask, for example: "Check this summary against the attached policy."

## Share it inside a network (optional)

`ragops mcp --transport http` serves `/mcp` and `/health` on loopback. Binding another address requires
`--allowed-host NAME`. The server is stateless and has **no authentication, TLS or rate limiting**, so put it
behind a proxy that adds them. Whoever runs it receives the submitted answers and sources.

## What the statuses mean

| Status | Meaning |
| --- | --- |
| `match` | One source passage covers the wording, numbers and names |
| `different_detail` | A number, name or identifier is absent from the closest passage |
| `conflict` | Negation or an opposite term suggests the passage says the reverse |
| `not_found` | No passage has close enough wording |
| `not_checked` | A question, or a sentence with nothing to look up |

These are the `strict_grounding` rules, applied to each source separately after removing Markdown markers.
They compare text and do not judge meaning: a correct paraphrase can be `not_found`, and a match does not
prove that the source is right. See [evaluator accuracy](evaluator-accuracy.md) for measured results.

`compare_versions` uses the core comparison engine. It blocks when an answer has more conflicts with its
sources than the baseline answer, or when average `lexical_groundedness` falls by more than 0.05. It does not
measure citations, latency or cost; use `ragops compare` or `ragops gate-v2` for a full release policy.

## Limits

One check accepts an answer of 20,000 characters and 50 sources totalling 200,000 characters. A comparison
accepts 50 cases totalling 400,000 characters. Larger suites belong in the CLI.

## For maintainers

- `plugins/ragops/server/` is a copy of the modules it needs from `src/ragops`. Run
  `python scripts/sync_plugin.py` after changing them; a test fails when the copy is stale.
- After changing `plugins/ragops/pyproject.toml`, run `uv lock` in that folder.
- `scripts/local_release.py verify` builds the `.mcpb` file and the ChatGPT package.
- Claude's directory accepts a local server inside a plugin and no longer accepts `.mcpb` files. ChatGPT's
  directory requires a public HTTPS server for MCP, so that package stays skills-only.
- Change the version suffix in `VIEW_URI` whenever the view changes incompatibly, because hosts cache it.
