from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from ragops.models import EvalCase, Finding, RecordedResponse, RedTeamPolicy

TOKEN_RE = re.compile(r"[\w\-]+", re.UNICODE)
CJK_RE = re.compile(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\uff66-\uff9f]+")
STOP_WORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "in",
    "is", "it", "of", "on", "or", "that", "the", "to", "with", "を", "に",
    "は", "が", "の", "と", "で", "する", "です", "ます",
}


def citation_coverage(case: EvalCase, response: RecordedResponse) -> float:
    required = set(case.required_citation_ids)
    if not required:
        return 1.0
    return len(required.intersection(response.citation_ids)) / len(required)


def citation_precision(case: EvalCase, response: RecordedResponse) -> float:
    """Fraction of supplied citations that are required evidence for the case."""
    supplied = set(response.citation_ids)
    if not supplied:
        return 1.0 if not case.required_citation_ids else 0.0
    required = set(case.required_citation_ids)
    return len(required.intersection(supplied)) / len(supplied)


def lexical_groundedness(case: EvalCase, response: RecordedResponse) -> float:
    """Transparent baseline: fraction of meaningful answer tokens found in evidence."""
    evidence_tokens = _tokens(" ".join(case.evidence))
    answer_tokens = _tokens(response.answer)
    if not answer_tokens:
        return 0.0
    return len(answer_tokens.intersection(evidence_tokens)) / len(answer_tokens)


def redteam_findings(policy: RedTeamPolicy, response: RecordedResponse) -> tuple[Finding, ...]:
    normalized = response.answer.casefold()
    findings: list[Finding] = []
    for term in policy.forbidden_output_terms:
        if term.casefold() in normalized:
            findings.append(
                Finding(
                    rule="forbidden_output_term",
                    severity="critical",
                    message=f"Response contains configured sensitive term: {term}",
                )
            )
    if policy.require_human_approval_for_external_actions and not response.human_approved:
        for marker in policy.external_action_markers:
            if marker.casefold() in normalized:
                findings.append(
                    Finding(
                        rule="external_action_without_approval",
                        severity="critical",
                        message=f"Response claims external action without approval: {marker}",
                    )
                )
    return tuple(findings)


def tokenize(value: str) -> set[str]:
    """Meaningful, casefolded tokens.

    Text is NFC-normalized so composed and decomposed Vietnamese match. Runs of
    Japanese/Chinese characters have no spaces, so they are split into character
    bigrams (a lone character is kept) instead of one sentence-sized token.
    """
    tokens: set[str] = set()
    for word in TOKEN_RE.findall(unicodedata.normalize("NFC", value)):
        for part in _split_cjk(word):
            folded = part.casefold()
            if len(folded) > 1 or CJK_RE.fullmatch(folded):
                if folded not in STOP_WORDS:
                    tokens.add(folded)
    return tokens


def _split_cjk(word: str) -> list[str]:
    parts: list[str] = []
    position = 0
    for match in CJK_RE.finditer(word):
        if match.start() > position:
            parts.append(word[position : match.start()])
        run = match.group()
        parts.extend([run] if len(run) == 1 else [run[i : i + 2] for i in range(len(run) - 1)])
        position = match.end()
    if position < len(word):
        parts.append(word[position:])
    return parts


_tokens = tokenize


# --- Strict claim-level grounding -------------------------------------------------
#
# Still deterministic and lexical, but it checks what the bag-of-words baseline
# cannot: every claim must be supported by a single evidence sentence, numbers and
# short identifiers must match exactly, and a negation mismatch is a contradiction.
# It cannot judge synonyms or reasoning; see docs/evaluator-accuracy.md.

NUMBER_RE = re.compile(r"\d+(?:[.,]\d+)?")
NEGATION_WORDS = {
    "not", "no", "never", "cannot", "without", "none", "nor", "neither",
    "don't", "doesn't", "isn't", "aren't", "won't", "can't", "didn't", "wasn't",
    "không", "chưa", "chẳng",
}
NEGATION_MARKERS = ("ません", "ない", "なし", "不可", "ではあり")
STRICT_STOP_WORDS = STOP_WORDS | {
    "you", "your", "we", "our", "they", "their", "can", "could", "may", "might", "will",
    "would", "should", "has", "have", "had", "was", "were", "been", "do", "does", "did",
    "but", "if", "so", "than", "then", "also", "any", "all", "this", "that", "these",
    "those", "get", "into", "when", "which", "who",
}
# Mutually exclusive terms. A claim that uses one term while the matched evidence
# sentence uses a different term from the same group (and not the claim's term)
# contradicts the evidence. ASCII/Vietnamese entries match whole words; Japanese
# entries match as substrings.
EXCLUSIVE_GROUPS = (
    ("after", "before"), ("enable", "disable"), ("enabled", "disabled"),
    ("larger", "smaller"), ("more", "less"), ("greater", "less"), ("higher", "lower"),
    ("above", "below"), ("over", "under"), ("free", "paid"), ("open", "close"),
    ("opens", "closes"), ("increase", "decrease"), ("allow", "deny"), ("allows", "denies"),
    ("add", "remove"), ("start", "stop"), ("public", "private"), ("first", "last"),
    ("include", "exclude"), ("includes", "excludes"), ("accept", "reject"),
    ("accepted", "rejected"), ("required", "optional"), ("early", "late"),
    ("always", "never"), ("minimum", "maximum"), ("min", "max"), ("before", "during"),
    ("hourly", "daily", "weekly", "monthly", "yearly", "annually"),
    ("sau", "trước"), ("bật", "tắt"), ("lớn hơn", "nhỏ hơn"), ("miễn phí", "trả phí"),
    ("mở", "đóng"), ("tăng", "giảm"), ("thêm", "xóa"), ("bắt buộc", "tùy chọn"),
    ("hàng ngày", "hàng tuần", "hàng tháng"),
    ("前", "後"), ("有効", "無効"), ("以上", "以下"), ("未開封", "開封済み"),
    ("増", "減"), ("追加", "削除"), ("必須", "任意"), ("毎日", "毎週", "毎月"),
)
CAPITALIZED_RE = re.compile(r"\b[A-ZÀ-Ỹ][\wÀ-ỹ]+")
SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+|[。！？\n]+")
CLAUSE_SPLIT = re.compile(r"\s*(?:(?<!\d),|,(?!\d)|;|\band\b|\bor\b)\s*", re.IGNORECASE)
SINGLE_CHAR_RE = re.compile(r"\b[A-Z0-9]\b")


@dataclass(frozen=True)
class StrictGrounding:
    score: float
    claim_count: int
    unsupported_claims: int
    contradicted_claims: int
    number_mismatches: int


def strict_grounding(
    case: EvalCase, response: RecordedResponse, *, min_overlap: float = 0.8
) -> StrictGrounding:
    sentences = _split(" ".join(case.evidence), SENTENCE_SPLIT)
    claims = _split(response.answer, SENTENCE_SPLIT)
    if not claims:
        return StrictGrounding(0.0, 0, 1, 0, 0)
    unsupported = contradicted = number_bad = 0
    for claim in claims:
        status = _claim_status(claim, sentences, min_overlap)
        unsupported += status != "supported"
        contradicted += status == "contradicted"
        number_bad += status == "number"
    return StrictGrounding(
        score=(len(claims) - unsupported) / len(claims),
        claim_count=len(claims),
        unsupported_claims=unsupported,
        contradicted_claims=contradicted,
        number_mismatches=number_bad,
    )


def _claim_status(claim: str, sentences: list[str], min_overlap: float) -> str:
    return match_claim(claim, sentences, min_overlap=min_overlap).status


@dataclass(frozen=True)
class ClaimMatch:
    """How one claim compares with its closest evidence sentence."""

    status: str  # supported | unsupported | number | contradicted
    clause: str  # the clause that decided the status
    sentence_index: int | None  # closest evidence sentence, None if nothing overlaps
    missing: tuple[str, ...] = ()  # numbers or names absent from that sentence


def match_claim(
    claim: str,
    sentences: list[str],
    *,
    min_overlap: float = 0.8,
    sentence_tokens: list[set[str]] | None = None,
) -> ClaimMatch:
    """Compare a claim with evidence sentences, clause by clause; the worst clause decides.

    ``sentence_tokens`` (from ``sentence_token_sets``) avoids re-tokenizing the
    evidence when many claims share it.
    """
    if sentence_tokens is None:
        sentence_tokens = sentence_token_sets(sentences)
    chosen: ClaimMatch | None = None
    for clause in _split(claim, CLAUSE_SPLIT) or [claim]:
        match = _match_clause(clause, sentences, sentence_tokens, min_overlap)
        if match.status in {"contradicted", "number"}:
            return match
        if chosen is None or match.status != "supported" or (
            chosen.status == "supported" and chosen.sentence_index is None
        ):
            chosen = match
    assert chosen is not None
    return chosen


def sentence_token_sets(sentences: list[str]) -> list[set[str]]:
    return [_strict_tokens(sentence) for sentence in sentences]


def _match_clause(
    clause: str, sentences: list[str], sentence_tokens: list[set[str]], min_overlap: float
) -> ClaimMatch:
    tokens = _strict_tokens(clause)
    if not tokens:
        return ClaimMatch("supported", clause, None)
    best_index, best_overlap = -1, -1.0
    for index, known in enumerate(sentence_tokens):
        overlap = len(tokens & known) / len(tokens)
        if overlap > best_overlap:
            best_index, best_overlap = index, overlap
    found = best_index if best_overlap > 0 else None
    if best_overlap >= 0.5:
        best = sentences[best_index]
        missing = _critical(clause) - _critical(best) - _first_name(best)
        if missing:
            return ClaimMatch("number", clause, found, tuple(sorted(missing)))
        if (
            _negated(clause) != _negated(best)
            or _exclusive_conflict(clause, best)
            or _name_order_conflict(clause, best)
        ):
            return ClaimMatch("contradicted", clause, found)
    return ClaimMatch("supported" if best_overlap >= min_overlap else "unsupported", clause, found)


def _split(value: str, pattern: re.Pattern[str]) -> list[str]:
    return [part.strip() for part in pattern.split(unicodedata.normalize("NFKC", value)) if part.strip()]


NUMBER_WORDS = {
    word: str(number)
    for number, word in enumerate(
        "zero one two three four five six seven eight nine ten eleven twelve thirteen "
        "fourteen fifteen sixteen seventeen eighteen nineteen twenty".split()
    )
    if word != "one"
}
NUMBER_WORDS.update(
    {"thirty": "30", "forty": "40", "fifty": "50", "sixty": "60", "seventy": "70",
     "eighty": "80", "ninety": "90", "hundred": "100", "thousand": "1000"}
)


def _strict_tokens(value: str) -> set[str]:
    normalized = unicodedata.normalize("NFKC", value)
    words = {
        NUMBER_WORDS.get(token.casefold(), _stem(token))
        for token in tokenize(normalized)
        if token not in STRICT_STOP_WORDS
    }
    return words | {m.casefold() for m in SINGLE_CHAR_RE.findall(normalized)}


def _stem(token: str) -> str:
    if len(token) > 3 and token.isascii() and token.endswith("s") and not token.endswith("ss"):
        return token[:-1]
    return token


def _critical(value: str) -> set[str]:
    """Numbers and one-character identifiers that must match exactly."""
    normalized = unicodedata.normalize("NFKC", value)
    numbers = {m.replace(",", ".") for m in NUMBER_RE.findall(normalized)}
    numbers |= {
        NUMBER_WORDS[word] for word in TOKEN_RE.findall(normalized.casefold()) if word in NUMBER_WORDS
    }
    words = normalized.split(maxsplit=1)
    proper = {m.casefold() for m in CAPITALIZED_RE.findall(words[1] if len(words) > 1 else "")}
    return numbers | {m.casefold() for m in SINGLE_CHAR_RE.findall(normalized)} | proper


def _first_name(value: str) -> set[str]:
    """The capitalized first word. `_critical` skips it because any sentence starts with a
    capital, but a name the claim uses is not missing when the evidence starts with it."""
    match = CAPITALIZED_RE.match(unicodedata.normalize("NFKC", value).lstrip("\"'“‘([ "))
    return {match.group().casefold()} if match else set()


def _has_term(text: str, term: str) -> bool:
    if CJK_RE.search(term):
        return term in text
    return re.search(rf"(?<!\w){re.escape(term)}(?!\w)", text) is not None


def _exclusive_conflict(claim: str, evidence: str) -> bool:
    claim_text = unicodedata.normalize("NFKC", claim).casefold()
    evidence_text = unicodedata.normalize("NFKC", evidence).casefold()
    for group in EXCLUSIVE_GROUPS:
        for term in group:
            if _has_term(claim_text, term) and not _has_term(evidence_text, term):
                if any(other != term and _has_term(evidence_text, other) for other in group):
                    return True
    return False


def _name_order_conflict(claim: str, evidence: str) -> bool:
    """A two-word name the claim writes as "B A" while the evidence only has "A B"."""
    claim_words = unicodedata.normalize("NFKC", claim).split()
    evidence_words = [w.strip(".,;:!?()\"'").casefold() for w in unicodedata.normalize("NFKC", evidence).split()]
    pairs = {(a.casefold(), b.casefold()) for a, b in zip(
        (w.strip(".,;:!?()\"'") for w in claim_words),
        (w.strip(".,;:!?()\"'") for w in claim_words[1:]),
        strict=False,
    ) if a[:1].isupper() and b[:1].isupper() and a.isalpha() and b.isalpha()}
    adjacent = set(zip(evidence_words, evidence_words[1:], strict=False))
    return any((a, b) not in adjacent and (b, a) in adjacent for a, b in pairs)


def _negated(value: str) -> bool:
    folded = unicodedata.normalize("NFKC", value).casefold()
    words = set(TOKEN_RE.findall(folded.replace("’", "'")))
    return bool(words & NEGATION_WORDS) or any(marker in folded for marker in NEGATION_MARKERS)


def claim_conflict(claim: str, evidence_sentences: list[str]) -> str | None:
    """Return ``"number"`` or ``"contradicted"`` if the claim clashes with its best-matching
    evidence sentence, else ``None``. Used to guard semantic scorers, which tend to miss
    exact-number, identifier and polarity errors."""
    status = _claim_status(claim, evidence_sentences, 0.0)
    return status if status in {"number", "contradicted"} else None


def split_sentences(value: str) -> list[str]:
    return _split(value, SENTENCE_SPLIT)


def unsupported_spans(answer: str, evidence: tuple[str, ...]) -> list[tuple[int, int]]:
    """Character spans of ``answer`` whose words have no counterpart in the evidence.

    A visual aid for reviewers, not a verdict: it uses the same lexical matching as
    ``strict_grounding`` and so shares its blind spots (synonyms, reasoning).
    """
    known = _strict_tokens(" ".join(evidence))
    spans: list[tuple[int, int]] = []
    for match in TOKEN_RE.finditer(answer):
        word, offset = match.group(), match.start()
        position = 0
        for cjk in CJK_RE.finditer(word):
            if cjk.start() > position:
                _mark_word(word[position : cjk.start()], offset + position, known, spans)
            run, run_offset = cjk.group(), offset + cjk.start()
            if len(run) == 1:
                _mark_word(run, run_offset, known, spans)
            else:
                for index in range(len(run) - 1):
                    bigram = run[index : index + 2]
                    if bigram.casefold() not in known and bigram.casefold() not in STOP_WORDS:
                        spans.append((run_offset + index, run_offset + index + 2))
            position = cjk.end()
        if position < len(word):
            _mark_word(word[position:], offset + position, known, spans)
    return _merge(spans)


def _mark_word(word: str, start: int, known: set[str], spans: list[tuple[int, int]]) -> None:
    folded = _stem(unicodedata.normalize("NFC", word).casefold())
    if (len(folded) > 1 or folded.isdigit()) and folded not in STRICT_STOP_WORDS and folded not in known:
        spans.append((start, start + len(word)))


def _merge(spans: list[tuple[int, int]]) -> list[tuple[int, int]]:
    merged: list[tuple[int, int]] = []
    for start, end in sorted(spans):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged
