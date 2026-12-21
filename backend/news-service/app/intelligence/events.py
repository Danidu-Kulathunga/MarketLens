"""Deterministic corporate event classifier and symbol-level event attribution guards."""

from __future__ import annotations

import re
from typing import Sequence

from .entity_linker import SymbolMatch

RIGHTS_ISSUE_HEADLINE_RE = re.compile(
    r"\brights\s+issues?\b|\brights\s+offers?\b|\bprovisional\s+allotment\b|\bex-?rights\b|\bcash\s+call\b",
    re.IGNORECASE,
)

# Clauses introducing an acquisition/investment target in a headline
# (e.g., "Company A plans rights issue to fund Company B acquisition")
ACQ_TARGET_CLAUSE_RE = re.compile(
    r"\b(?:to\s+fund|to\s+buy|to\s+acquire|to\s+take\s+over|for\s+acquiring|acquisition\s+of)\b",
    re.IGNORECASE,
)

EVENT_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "rights_issue",
        RIGHTS_ISSUE_HEADLINE_RE,
    ),
    (
        "dividend",
        re.compile(r"\bdividend\b|\bxd date\b|\bscrip dividend\b", re.IGNORECASE),
    ),
    (
        "earnings",
        re.compile(
            r"\bnet profit\b|\bnet loss\b|\bquarter\b|\bearnings\b|\brevenue\b|\binterim financial\b|\bprofit after tax\b|\bprofit before tax\b",
            re.IGNORECASE,
        ),
    ),
    (
        "debenture_debt",
        re.compile(
            r"\bdebenture\b|\bcommercial paper\b|\bsecuriti[sz]ation\b|\bbond issue\b|\bdebt securities\b|\bsukuk\b",
            re.IGNORECASE,
        ),
    ),
    (
        "mna_investment",
        re.compile(
            r"\bacquire\b|\bacquisition\b|\bmerger\b|\bamalgamation\b|\bdivest\b|\bstake\b|\bjoint venture\b|\bsubsidiary\b",
            re.IGNORECASE,
        ),
    ),
    (
        "watchlist_rating",
        re.compile(
            r"\bwatch ?list\b|\bcredit rating\b|\bfitch\b|\blra\b|\bicra\b|\bdowngrade\b|\bupgrade\b|\btrading halt\b|\bsuspended\b",
            re.IGNORECASE,
        ),
    ),
    (
        "governance",
        re.compile(
            r"\bdirector\b|\bceo\b|\bchairman\b|\bboard\b|\bagm\b|\begm\b|\bshareholder approval\b|\bdealings by\b",
            re.IGNORECASE,
        ),
    ),
    (
        "project_contract",
        re.compile(
            r"\bcontract\b|\btender\b|\bwinning bids?\b|\bpower plant\b|\bport terminal\b|\bconstruction\b|\bexpansion project\b",
            re.IGNORECASE,
        ),
    ),
)


def classify_article_events(
    headline: str,
    body_text: str,
    matches: Sequence[SymbolMatch],
    *,
    is_market_wrap: bool = False,
) -> list[str]:
    """Deterministically tag corporate event categories for an article.

    - Returns `[]` for market wraps or articles with no symbol matches.
    - Scans headline + opening 600 chars of `body_text` against `EVENT_RULES`.
    - Applies the rights-issue headline precision guard before keeping `"rights_issue"`.
    - Falls back to `["general_corporate"]` if matched to companies but no specific rule fired.
    """
    if is_market_wrap or not matches:
        return []

    head = headline or ""
    lead = f"{head}\n{(body_text or '')[:600]}"
    tags: list[str] = []
    for name, pat in EVENT_RULES:
        if not pat.search(lead):
            continue
        if name == "rights_issue" and not RIGHTS_ISSUE_HEADLINE_RE.search(head):
            continue
        tags.append(name)

    return sorted(set(tags)) if tags else ["general_corporate"]


def attribute_events_to_symbol(
    headline: str,
    article_events: Sequence[str],
    symbol_match: SymbolMatch,
    all_matches: Sequence[SymbolMatch],
) -> list[str]:
    """Filter article-level event tags to symbol-accurate attributions.

    Prevents cross-company false positives for dilutive `rights_issue` events:
    - Requires a dilutive rights-issue mention in the headline itself (eliminating body-only
      background references to historical capital raises or non-dilutive share splits).
    - If one or more companies appear in the headline, attributes `rights_issue` ONLY to
      headline-subject companies (excluding body-mentioned peers/subsidiaries and excluding
      acquisition targets mentioned strictly after 'to fund / to buy / to acquire').
    - If no company alias appears in the headline, allows attribution ONLY when a single
      unambiguous company is linked in the article.
    """
    if not article_events:
        return []

    out: list[str] = []
    head = headline or ""
    head_low = head.lower()
    head_links = [lk for lk in all_matches if lk.in_headline]

    for etype in article_events:
        if etype != "rights_issue":
            out.append(etype)
            continue

        if not RIGHTS_ISSUE_HEADLINE_RE.search(head):
            continue

        if head_links:
            if not symbol_match.in_headline:
                continue
            # Guard against "Company A plans rights issue to fund Company B acquisition"
            if len(head_links) >= 2:
                acq_m = ACQ_TARGET_CLAUSE_RE.search(head)
                if acq_m is not None:
                    acq_pos = acq_m.start()

                    def _first_pos(lk: SymbolMatch) -> int:
                        alias = (lk.matched_alias or "").lower().strip()
                        if alias:
                            p = head_low.find(alias)
                            if p >= 0:
                                return p
                        sym_tok = (lk.base_symbol or "").lower()
                        p = head_low.find(sym_tok)
                        return p if p >= 0 else 0

                    pre_acq_exists = any(_first_pos(hl) < acq_pos for hl in head_links)
                    if pre_acq_exists and _first_pos(symbol_match) >= acq_pos:
                        continue
            out.append(etype)
        else:
            if len(all_matches) == 1:
                out.append(etype)
    return out
