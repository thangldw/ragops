from __future__ import annotations

import asyncio
import re
import time
from importlib.resources import files

import pytest

from ragops.cli import main
from ragops.evaluators import strict_grounding
from ragops.loader import ContractError
from ragops.mcp_app.checks import (
    MAX_ANSWER_CHARS,
    MAX_CASES,
    CompareCase,
    Source,
    check_answer,
    compare_versions,
)
from ragops.models import EvalCase, RecordedResponse

POLICY = Source(
    "policy.md",
    "Customers can return items within 30 days. Refunds are not available for gift cards. "
    "Shipping takes five business days.",
)


def _statuses(answer: str, *sources: Source) -> list[str]:
    return [claim["status"] for claim in check_answer(answer, sources or (POLICY,))["claims"]]


def test_each_sentence_gets_a_status_and_its_closest_passage():
    result = check_answer(
        "Customers can return items within 14 days. Refunds are available for gift cards. "
        "Shipping takes five business days. Our founder loves sailing.",
        (Source("other.md", "The office has a garden."), POLICY),
    )
    claims = result["claims"]
    assert [c["status"] for c in claims] == ["different_detail", "conflict", "match", "not_found"]
    assert claims[0]["passage"] == {
        "source": "policy.md",
        "text": "Customers can return items within 30 days.",
    }
    assert "“14”" in claims[0]["reason"]
    assert claims[3]["passage"] is None
    assert result["verdict"] == "conflicts_found" and result["checked"] == 4
    assert "paraphrase" in result["limitation"]


@pytest.mark.parametrize(
    ("answer", "verdict"),
    [
        ("Shipping takes five business days.", "all_matched"),
        ("Our founder loves sailing.", "review_needed"),
        ("Does that help?", "nothing_to_check"),
    ],
)
def test_verdicts(answer, verdict):
    assert check_answer(answer, (POLICY,))["verdict"] == verdict


def test_markdown_markers_and_footnotes_are_not_facts():
    answer = "## Returns\n1. **Customers can return items within 30 days** [1].\n2. Shipping takes five business days."
    assert _statuses(answer)[1:] == ["match", "match"]
    assert [c["new_paragraph"] for c in check_answer(answer, (POLICY,))["claims"]] == [False, True, True]


def test_japanese_and_vietnamese():
    assert _statuses("返品は30日以内です。", Source("ja", "返品は30日以内です。")) == ["match"]
    assert _statuses("返品は14日以内です。", Source("ja", "返品は30日以内です。")) == ["different_detail"]
    source = Source("vi", "Cửa hàng mở cửa vào chủ nhật.")
    assert _statuses("Cửa hàng không mở cửa vào chủ nhật.", source) == ["conflict"]


def test_agrees_with_strict_grounding():
    answer = "Customers can return items within 14 days. Shipping takes five business days. It rains."
    case = EvalCase(id="a", question="", evidence=(POLICY.text,), required_citation_ids=())
    strict = strict_grounding(case, RecordedResponse("a", answer, (), 0, 0.0))
    counts = check_answer(answer, (POLICY,))["counts"]
    assert strict.claim_count == 3
    assert strict.number_mismatches == counts["different_detail"] == 1
    assert strict.unsupported_claims == counts["different_detail"] + counts["not_found"] == 2


@pytest.mark.parametrize(
    ("answer", "sources", "message"),
    [
        (" ", (POLICY,), "answer is empty"),
        ("x" * (MAX_ANSWER_CHARS + 1), (POLICY,), "limited to"),
        ("ok", (), "at least one"),
        ("ok", (Source("a", " "),), "source 1 is empty"),
        ("ok", (POLICY,) * 51, "limited to 50"),
        ("ok", (Source("a", "x" * 200_001),), "only the relevant"),
    ],
)
def test_invalid_input_has_an_actionable_message(answer, sources, message):
    with pytest.raises(ContractError, match=message):
        check_answer(answer, sources)


def test_largest_allowed_input_stays_responsive():
    source = Source("big", " ".join(f"Item {n} costs {n} coins." for n in range(8000))[:200_000])
    answer = " ".join(f"Item {n} costs {n} coins." for n in range(1000))[:MAX_ANSWER_CHARS]
    started = time.monotonic()
    check_answer(answer, (source,))
    assert time.monotonic() - started < 20


def _case(identifier: str, before: str, after: str) -> CompareCase:
    return CompareCase(identifier, f"Question {identifier}?", (POLICY,), before, after)


GOOD = "Customers can return items within 30 days."
BAD = "Customers can return items within 14 days."


def test_compare_blocks_a_new_conflict_but_not_an_existing_one():
    blocked = compare_versions([_case("a", GOOD, BAD), _case("b", GOOD, GOOD)])
    assert blocked["decision"] == "BLOCK"
    assert [(c["id"], c["change"], c["new_conflict"]) for c in blocked["cases"]] == [
        ("a", "worse", True),
        ("b", "same", False),
    ]
    assert "1 of 2 answers" in blocked["reasons"][0]
    assert compare_versions([_case("a", BAD, BAD)])["decision"] == "PASS"
    fixed = compare_versions([_case("a", BAD, GOOD)])
    assert fixed["decision"] == "PASS" and fixed["cases"][0]["change"] == "better"


def test_compare_blocks_lost_grounding_with_a_reason():
    result = compare_versions([_case("a", GOOD, "Our founder loves sailing.")])
    assert result["decision"] == "BLOCK"
    assert result["failed_gates"] == ["groundedness_regression"]
    assert "word overlap" in result["reasons"][0]


def test_compare_rejects_bad_case_lists():
    with pytest.raises(ContractError, match="at least one"):
        compare_versions([])
    with pytest.raises(ContractError, match="unique"):
        compare_versions([_case("a", GOOD, GOOD)] * 2)
    with pytest.raises(ContractError, match="ragops CLI"):
        compare_versions([_case(str(n), GOOD, GOOD) for n in range(MAX_CASES + 1)])
    with pytest.raises(ContractError, match="case 'a'"):
        compare_versions([_case("a", GOOD, " ")])


def test_view_is_self_contained_and_never_writes_html():
    view = files("ragops.mcp_app").joinpath("view.html").read_text(encoding="utf-8")
    assert not re.search(r"https?://|innerHTML|insertAdjacentHTML|document\.write|eval\(", view)


# --- protocol -------------------------------------------------------------------

mcp = pytest.importorskip("mcp")


def _with_client(action):
    from mcp import Client

    from ragops.mcp_app.server import build_server

    async def go():
        async with Client(build_server()) as client:
            return await action(client)

    return asyncio.run(go())


def test_tools_meet_directory_requirements():
    tools = _with_client(lambda client: client.list_tools()).tools
    assert [tool.name for tool in tools] == ["check_answer", "compare_versions"]
    for tool in tools:
        assert tool.title and tool.description and tool.output_schema
        assert tool.annotations.read_only_hint is True
        assert tool.annotations.destructive_hint is False
        assert tool.annotations.open_world_hint is False
        assert tool.meta["ui"]["resourceUri"].startswith("ui://")


def test_view_resource_is_an_mcp_app():
    from ragops.mcp_app.server import VIEW_URI

    content = _with_client(lambda client: client.read_resource(VIEW_URI)).contents[0]
    assert content.mime_type == "text/html;profile=mcp-app"
    assert content.meta["ui"]["csp"] == {"connectDomains": [], "resourceDomains": []}


def test_calls_return_text_and_structured_content():
    result = _with_client(
        lambda client: client.call_tool("check_answer", {"answer": BAD, "sources": [{"text": POLICY.text}]})
    )
    assert not result.is_error
    assert result.structured_content["claims"][0]["passage"]["source"] == "Source 1"
    assert "Closest passage" in result.content[0].text
    case = {
        "id": "a", "question": "q", "sources": [{"text": POLICY.text}],
        "baseline_answer": GOOD, "candidate_answer": BAD,
    }
    compared = _with_client(lambda client: client.call_tool("compare_versions", {"cases": [case]}))
    assert compared.structured_content["decision"] == "BLOCK"
    assert compared.content[0].text.startswith("BLOCK across 1 cases.")


def test_contract_errors_reach_the_caller():
    result = _with_client(lambda client: client.call_tool("check_answer", {"answer": "", "sources": []}))
    assert result.is_error and "answer is empty" in result.content[0].text


def test_http_app_is_stateless_and_checks_the_host_header():
    from starlette.testclient import TestClient

    from ragops.mcp_app.server import build_http_app

    with pytest.raises(ValueError, match="allowed-host"):
        build_http_app("0.0.0.0")
    call = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}
    headers = {"Accept": "application/json, text/event-stream", "MCP-Protocol-Version": "2025-06-18"}
    with TestClient(build_http_app("0.0.0.0", ("app.example.com",)), base_url="https://app.example.com") as client:
        assert client.get("/health").json()["status"] == "ok"
        response = client.post("/mcp", json=call, headers=headers)
        assert response.status_code == 200
        assert "mcp-session-id" not in response.headers
        assert len(response.json()["result"]["tools"]) == 2
        rejected = client.post("/mcp", json=call, headers={**headers, "Host": "evil.example"})
        assert rejected.status_code == 421


def test_cli_reports_missing_allowed_host(monkeypatch):
    monkeypatch.setattr("sys.argv", ["ragops", "mcp", "--transport", "http", "--host", "0.0.0.0"])
    with pytest.raises(SystemExit, match="allowed-host"):
        main()


@pytest.mark.parametrize(("answer", "code"), [(GOOD, 0), (BAD, 2)])
def test_check_answer_command(tmp_path, monkeypatch, capsys, answer, code):
    (tmp_path / "answer.md").write_text(answer, encoding="utf-8")
    (tmp_path / "policy.md").write_text(POLICY.text, encoding="utf-8")
    command = ["ragops", "check-answer", "--answer", str(tmp_path / "answer.md"),
               "--source", str(tmp_path / "policy.md")]
    monkeypatch.setattr("sys.argv", command)
    assert main() == code
    assert "checked sentences match" in capsys.readouterr().out
    monkeypatch.setattr("sys.argv", [*command, "--format", "json"])
    assert main() == code
    assert '"claims"' in capsys.readouterr().out
