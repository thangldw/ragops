"""MCP server (stdio or stateless HTTP) with one MCP Apps view shared by both tools."""

from __future__ import annotations

from importlib.resources import files
from typing import Annotated, Any, Literal

from mcp.server.apps import Apps, ResourceCsp
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import CallToolResult, TextContent, ToolAnnotations
from pydantic import BaseModel, Field
from starlette.requests import Request
from starlette.responses import JSONResponse

from ragops import __version__
from ragops.loader import ContractError
from ragops.mcp_app.checks import (
    CompareCase,
    Source,
    answer_summary,
    check_answer,
    compare_versions,
)

# Hosts cache the view by URI: change the suffix whenever view.html changes incompatibly.
VIEW_URI = "ui://ragops/review-v1.html"
READ_ONLY = ToolAnnotations(
    read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False
)
LOOPBACK = {"127.0.0.1", "localhost", "::1"}


class SourceInput(BaseModel):
    text: str = Field(description="Exact source text, copied without summarizing or rewording")
    title: str = Field(default="", description="Name shown to the user, such as a file name")


class CaseInput(BaseModel):
    id: str = Field(min_length=1, max_length=200, description="Unique short identifier")
    question: str = Field(description="The question both versions answered")
    sources: list[SourceInput] = Field(description="Texts the answers should be based on")
    baseline_answer: str = Field(description="Answer from the version in use today")
    candidate_answer: str = Field(description="Answer from the new version")


class Passage(BaseModel):
    source: str
    text: str


class Claim(BaseModel):
    text: str
    new_paragraph: bool
    status: Literal["match", "different_detail", "conflict", "not_found", "not_checked"]
    reason: str
    passage: Passage | None


class Counts(BaseModel):
    match: int
    different_detail: int
    conflict: int
    not_found: int
    not_checked: int


class AnswerCheck(BaseModel):
    verdict: Literal["all_matched", "review_needed", "conflicts_found", "nothing_to_check"]
    checked: int
    counts: Counts
    claims: list[Claim]
    limitation: str


class WordOverlap(BaseModel):
    baseline: float
    candidate: float


class CaseComparison(BaseModel):
    id: str
    question: str
    change: Literal["better", "same", "worse"]
    new_conflict: bool
    word_overlap: WordOverlap
    baseline: AnswerCheck
    candidate: AnswerCheck


class VersionComparison(BaseModel):
    decision: Literal["PASS", "BLOCK"]
    reasons: list[str]
    failed_gates: list[str]
    cases: list[CaseComparison]
    limitation: str


def _sources(items: list[SourceInput]) -> tuple[Source, ...]:
    return tuple(
        Source(title=item.title.strip() or f"Source {number}", text=item.text)
        for number, item in enumerate(items, start=1)
    )


def _comparison_summary(result: dict[str, Any]) -> str:
    lines = [f"{result['decision']} across {len(result['cases'])} cases.", *result["reasons"]]
    lines += [
        f"- {case['id']}: worse{' (new conflict with its sources)' if case['new_conflict'] else ''}"
        for case in result["cases"]
        if case["change"] == "worse"
    ]
    return "\n".join([*lines, result["limitation"]])


def _result(summary: str, payload: dict[str, Any]) -> CallToolResult:
    return CallToolResult(
        content=[TextContent(type="text", text=summary)], structured_content=payload
    )


def build_server() -> MCPServer:
    apps = Apps()

    @apps.tool(
        resource_uri=VIEW_URI,
        name="check_answer",
        title="Check an answer against its sources",
        description=(
            "Checks an answer sentence by sentence against source text and returns, for each "
            "sentence, the closest passage and whether wording, numbers, names and negation agree. "
            "Use it when someone wants to verify that a summary, draft or AI answer is backed by "
            "documents they provided. It compares text only: it does not search the web, judge "
            "meaning or store anything."
        ),
        annotations=READ_ONLY,
        meta={
            "openai/toolInvocation/invoking": "Checking against the sources",
            "openai/toolInvocation/invoked": "Checked against the sources",
        },
    )
    def check_answer_tool(
        answer: Annotated[str, Field(description="The full answer to check, unchanged")],
        sources: Annotated[list[SourceInput], Field(description="Texts to check against")],
    ) -> Annotated[CallToolResult, AnswerCheck]:
        try:
            result = check_answer(answer, _sources(sources))
        except ContractError as exc:
            raise ToolError(str(exc)) from exc
        return _result(answer_summary(result), result)

    @apps.tool(
        resource_uri=VIEW_URI,
        name="compare_versions",
        title="Compare two versions of an AI system",
        description=(
            "Compares recorded answers from a current and a new version of a RAG system or AI "
            "agent on the same test questions, and returns PASS or BLOCK with the answers that got "
            "worse. BLOCK means an answer gained a conflict with its sources, or average word "
            "overlap with the sources fell by more than 5 points. It does not run either system."
        ),
        annotations=READ_ONLY,
        meta={
            "openai/toolInvocation/invoking": "Comparing the two versions",
            "openai/toolInvocation/invoked": "Compared the two versions",
        },
    )
    def compare_versions_tool(
        cases: Annotated[list[CaseInput], Field(description="Test questions with both answers")],
    ) -> Annotated[CallToolResult, VersionComparison]:
        try:
            result = compare_versions(
                [
                    CompareCase(
                        id=case.id,
                        question=case.question,
                        sources=_sources(case.sources),
                        baseline_answer=case.baseline_answer,
                        candidate_answer=case.candidate_answer,
                    )
                    for case in cases
                ]
            )
        except ContractError as exc:
            raise ToolError(str(exc)) from exc
        return _result(_comparison_summary(result), result)

    apps.add_html_resource(
        VIEW_URI,
        files("ragops.mcp_app").joinpath("view.html").read_text(encoding="utf-8"),
        name="ragops-review",
        title="RAGOps review",
        description="Shows which sentences match their sources and which need review.",
        csp=ResourceCsp(connect_domains=[], resource_domains=[]),
        prefers_border=True,
    )
    server = MCPServer(
        "ragops",
        title="RAGOps",
        description="Check AI answers against their sources.",
        website_url="https://github.com/thangldw/ragops",
        version=__version__,
        extensions=[apps],
        log_level="WARNING",
    )

    @server.custom_route("/health", methods=["GET"], include_in_schema=False)
    async def health(_: Request) -> JSONResponse:
        return JSONResponse({"status": "ok", "version": __version__})

    return server


def build_http_app(host: str = "127.0.0.1", allowed_hosts: tuple[str, ...] = ()) -> Any:
    """Stateless ASGI app: no sessions, no stored content, Host header checked."""
    if host not in LOOPBACK and not allowed_hosts:
        raise ValueError("--allowed-host is required when --host is not a loopback address")
    names = [*allowed_hosts, "127.0.0.1", "localhost", "[::1]"]
    security = TransportSecuritySettings(
        allowed_hosts=[entry for name in names for entry in (name, f"{name}:*")],
        allowed_origins=[
            *(f"https://{name}" for name in allowed_hosts),
            "http://127.0.0.1:*",
            "http://localhost:*",
        ],
    )
    return build_server().streamable_http_app(
        stateless_http=True, json_response=True, host=host, transport_security=security
    )


def run(
    transport: str = "stdio",
    host: str = "127.0.0.1",
    port: int = 8080,
    allowed_hosts: tuple[str, ...] = (),
) -> None:
    if transport == "stdio":
        build_server().run("stdio")
        return
    if not 1 <= port <= 65535:
        raise ValueError("port must be between 1 and 65535")
    import uvicorn

    app = build_http_app(host, allowed_hosts)
    uvicorn.run(app, host=host, port=port, access_log=False)
