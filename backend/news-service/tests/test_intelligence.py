"""Offline unit tests for MarketLens news intelligence and collector helpers."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import uuid4

from app.ingestion.collector import deduplicate_by_canonical_url
from app.intelligence import (
    CompanyEntry,
    attribute_events_to_symbol,
    classify_article_events,
    classify_scope,
    derive_primary_category,
    detect_market_wrap,
    get_companies_by_base,
    get_company_by_symbol,
    link_article_entities,
    load_company_catalog,
    normalize_url,
    passes_global_macro_gate,
    score_article,
    tag_sectors,
)
from app.intelligence.context_selector import (
    compute_context_hash,
    compute_recency_score,
    deduplicate_similar_stories,
)
from app.schemas import NewsContextItem


# ---------------------------------------------------------------------------
# 1. Company Catalog
# ---------------------------------------------------------------------------

def test_load_company_catalog_and_symbol_lookup():
    catalog = load_company_catalog()
    assert len(catalog) >= 250
    assert all(isinstance(entry, CompanyEntry) for entry in catalog)

    comb_base = get_company_by_symbol("COMB")
    comb_lower = get_company_by_symbol("comb")
    comb_voting = get_company_by_symbol("COMB.N0000")
    comb_voting_lower = get_company_by_symbol("comb.n0000")
    comb_nonvoting = get_company_by_symbol("COMB.X0000")

    assert comb_base is not None
    assert comb_base.primary_symbol == "COMB.N0000"
    assert comb_lower == comb_base
    assert comb_voting == comb_base
    assert comb_voting_lower == comb_base
    assert comb_nonvoting == comb_base

    assert get_company_by_symbol("UNKNOWN_TICKER") is None
    assert get_company_by_symbol("FAKE.N0000") is None
    assert get_company_by_symbol("") is None

    by_base = get_companies_by_base()
    assert by_base["COMB"] == comb_base
    assert "JKH" in by_base


# ---------------------------------------------------------------------------
# 2. Market-Wrap Detection
# ---------------------------------------------------------------------------

def test_detect_market_wrap_positive_and_negative():
    assert detect_market_wrap(
        "Sri Lanka stocks close up 0.8 percent on banking gains",
        "Colombo shares edged higher in active trading.",
    ) is True
    assert detect_market_wrap(
        "Colombo shares end lower as ASPI slips 45 points",
        "Turnover reached Rs 1.2 billion.",
    ) is True
    assert detect_market_wrap(
        "Market update",
        "The ASPI gained 12 points while the ASPI turnover rose sharply.",
    ) is True
    assert detect_market_wrap(
        "Commercial Bank reports 25 pct jump in quarterly net profit",
        "Net interest income expanded steadily across retail lending segments.",
    ) is False


# ---------------------------------------------------------------------------
# 3. Entity Linking
# ---------------------------------------------------------------------------

def test_entity_linker_longest_first_span_masking():
    matches = link_article_entities(
        "Aitken Spence Hotel reports strong occupancy recovery",
        "Aitken Spence Hotel expanded resort bookings across the Maldives and Sri Lanka.",
    )
    assert [m.primary_symbol for m in matches] == ["AHUN.N0000"]
    assert matches[0].base_symbol == "AHUN"
    assert matches[0].match_method == "company_alias"
    assert matches[0].confidence == 0.95
    assert matches[0].in_headline is True
    assert matches[0].mention_count == 2


def test_entity_linker_explicit_and_paren_tickers_reject_stopwords():
    matches = link_article_entities(
        "COMB.N0000 announces interim results",
        "Analysts compared (JKH) against peers while (PLC), (CBSL), and (IMF) issued macro commentary.",
    )
    by_sym = {m.primary_symbol: m for m in matches}
    assert sorted(by_sym.keys()) == ["COMB.N0000", "JKH.N0000"]

    assert by_sym["COMB.N0000"].match_method == "explicit_cse_ticker"
    assert by_sym["COMB.N0000"].confidence == 0.98
    assert by_sym["COMB.N0000"].in_headline is True

    assert by_sym["JKH.N0000"].match_method == "paren_ticker"
    assert by_sym["JKH.N0000"].confidence == 0.92
    assert by_sym["JKH.N0000"].in_headline is False


def test_entity_linker_cdn_pdf_url_extraction():
    matches = link_article_entities(
        "Exchange disclosure published",
        "Official announcement released on the exchange portal.",
        raw_html='<a href="https://cdn.cse.lk/cmt/upload_report_file/JKH.N0000_interim.pdf">Filing</a>',
    )
    assert [m.primary_symbol for m in matches] == ["JKH.N0000"]
    assert matches[0].match_method == "cdn_pdf_url"
    assert matches[0].confidence == 0.98


def test_entity_linker_market_wrap_blocks_company_aliases():
    matches = link_article_entities(
        "Sri Lanka stocks close up 0.9 percent",
        "John Keells Holdings and Commercial Bank of Ceylon led index gains.",
        is_market_wrap=True,
    )
    assert matches == []

    # Explicit ticker still links even on a wrap when explicitly cited
    explicit_wrap = link_article_entities(
        "Sri Lanka stocks close up 0.9 percent",
        "John Keells Holdings traded heavily alongside COMB.N0000.",
        is_market_wrap=True,
    )
    assert [m.primary_symbol for m in explicit_wrap] == ["COMB.N0000"]
    assert explicit_wrap[0].match_method == "explicit_cse_ticker"


# ---------------------------------------------------------------------------
# 4. Corporate Event Classification & Attribution Guards
# ---------------------------------------------------------------------------

def test_classify_article_events_earnings_dividend_fallback_and_empty():
    comb_matches = link_article_entities(
        "Commercial Bank reports strong net profit and declares interim dividend",
        "Quarterly earnings rose sharply.",
    )
    events = classify_article_events(
        "Commercial Bank reports strong net profit and declares interim dividend",
        "Quarterly earnings rose sharply.",
        comb_matches,
    )
    assert "earnings" in events
    assert "dividend" in events

    fallback_events = classify_article_events(
        "Commercial Bank opens new digital branch in Kandy",
        "Customers can now access self-service kiosks around the clock.",
        comb_matches,
    )
    assert fallback_events == ["general_corporate"]

    assert classify_article_events("Commercial Bank earnings", "Net profit rose", []) == []
    assert (
        classify_article_events(
            "Sri Lanka stocks close up",
            "Net profit rose",
            comb_matches,
            is_market_wrap=True,
        )
        == []
    )


def test_rights_issue_acquisition_target_precision_guard():
    headline = "Lankem Developments rights issue to acquire Kotagala Plantations"
    body = "The board announced plans for the capital raising transaction."
    matches = link_article_entities(headline, body)
    by_primary = {m.primary_symbol: m for m in matches}

    assert "LDEV.N0000" in by_primary
    assert "KOTA.N0000" in by_primary

    article_events = classify_article_events(headline, body, matches)
    assert "rights_issue" in article_events

    ldev_events = attribute_events_to_symbol(headline, article_events, by_primary["LDEV.N0000"], matches)
    kota_events = attribute_events_to_symbol(headline, article_events, by_primary["KOTA.N0000"], matches)

    assert "rights_issue" in ldev_events
    assert "rights_issue" not in kota_events


def test_share_split_and_body_only_rights_mention_do_not_trigger_rights_issue():
    comb = link_article_entities("Commercial Bank announces 5-for-1 share split", "Subdivision of shares approved.")
    split_events = classify_article_events(
        "Commercial Bank announces 5-for-1 share split",
        "The bank previously completed a rights issue three years ago.",
        comb,
    )
    assert "rights_issue" not in split_events

    body_only = classify_article_events(
        "Commercial Bank posts higher quarterly net profit",
        "Capital buffers were strengthened following a rights issue in 2021.",
        comb,
    )
    assert "rights_issue" not in body_only
    assert "earnings" in body_only


# ---------------------------------------------------------------------------
# 5. Deterministic Sentiment & Risk Scoring
# ---------------------------------------------------------------------------

def test_score_article_compound_inversions_and_bounds():
    positive = score_article(
        "John Keells net loss narrowed as quarterly profit rises",
        "Revenue grew robustly and the company declares an interim dividend.",
        ["earnings", "dividend"],
    )
    assert positive.headline_polarity > 0.3
    assert positive.polarity_score > 0.3
    assert -1.0 <= positive.headline_polarity <= 1.0
    assert -1.0 <= positive.body_polarity <= 1.0
    assert -1.0 <= positive.polarity_score <= 1.0
    assert 0.0 <= positive.uncertainty_risk_score <= 1.0

    negative = score_article(
        "Issuer profit fell sharply amid watch list and rating downgrade",
        "Impairment charges surged under economic crisis and sovereign default uncertainty.",
        ["earnings", "watchlist_rating"],
    )
    assert negative.headline_polarity < -0.3
    assert negative.polarity_score < -0.3
    assert negative.uncertainty_risk_score >= 0.4
    assert -1.0 <= negative.headline_polarity <= 1.0
    assert -1.0 <= negative.body_polarity <= 1.0
    assert -1.0 <= negative.polarity_score <= 1.0
    assert 0.0 <= negative.uncertainty_risk_score <= 1.0
    assert negative.risk_hits > 0


# ---------------------------------------------------------------------------
# 6. Classifier, Context Selector Helpers & Batch Deduplication
# ---------------------------------------------------------------------------

def test_normalize_url_and_classifier_helpers():
    raw = "http://www.EconomyNext.com/article-123/?utm_source=twitter&fbclid=abc&z=9&a=1#comments"
    assert normalize_url(raw) == "https://economynext.com/article-123?a=1&z=9"

    sectors = tag_sectors(
        "Commercial banks report stronger net interest margin",
        "CBSL policy rate held steady.",
        "",
        [3],
    )
    assert sectors == ["4010"]

    comb_matches = link_article_entities("Commercial Bank profit jumps", "Strong Q3 results.")
    assert classify_scope("economynext", "Commercial Bank profit jumps", [62, 3], comb_matches, sectors, False) == "company"
    assert classify_scope("economynext", "Banking sector credit expands", [3], [], sectors, False) == "sector"
    assert classify_scope("economynext", "Sri Lanka inflation slows in November", [12], [], [], False) == "sri_lanka"
    assert classify_scope("economynext", "US Federal Reserve cuts interest rates", [36], [], [], False) == "global"
    assert classify_scope("bbc_business", "Oil surges on OPEC supply curb", [], [], ["1010"], False) == "global"

    passed, channels = passes_global_macro_gate("Brent crude oil jumps as Federal Reserve weighs rate cut")
    assert passed is True
    assert "energy_oil" in channels
    assert "central_banks_rates" in channels

    rejected, empty_channels = passes_global_macro_gate("Celebrity film festival opens in Cannes")
    assert rejected is False
    assert empty_channels == []

    assert derive_primary_category(["4010"], "sector", [3]) == "Banking"
    assert derive_primary_category(["1010"], "global", []) == "Energy"
    assert derive_primary_category([], "sri_lanka", []) == "Sri Lanka Macro"
    assert derive_primary_category([], "global", []) == "Global Macro"


def test_context_selector_recency_jaccard_dedup_and_hash():
    now = datetime(2026, 12, 21, 12, 0, 0, tzinfo=timezone.utc)

    s_today = compute_recency_score(now, now, 14)
    s_mid = compute_recency_score(now - timedelta(days=7), now, 14)
    s_old = compute_recency_score(now - timedelta(days=14), now, 14)
    s_very_old = compute_recency_score(now - timedelta(days=30), now, 14)

    assert s_today == 2.0
    assert 0.2 < s_mid < 2.0
    assert s_old == 0.2
    assert s_very_old == 0.2

    candidates = [
        {
            "tier": "sri_lanka",
            "article_id": uuid4(),
            "source": "EconomyNext",
            "published_at": now - timedelta(hours=2),
            "title": "CBSL holds benchmark policy interest rate steady amid low inflation",
            "body_chars": 1200,
            "is_market_wrap": False,
            "relevance_score": 6.5,
        },
        {
            "tier": "sri_lanka",
            "article_id": uuid4(),
            "source": "EconomyNext",
            "published_at": now - timedelta(hours=10),
            "title": "CBSL holds benchmark policy interest rate steady on muted inflation",
            "body_chars": 800,
            "is_market_wrap": False,
            "relevance_score": 6.0,
        },
        {
            "tier": "sri_lanka",
            "article_id": uuid4(),
            "source": "EconomyNext",
            "published_at": now - timedelta(hours=60),
            "title": "CBSL holds benchmark policy interest rate steady amid low inflation",
            "body_chars": 900,
            "is_market_wrap": False,
            "relevance_score": 5.5,
        },
        {
            "tier": "sri_lanka",
            "article_id": uuid4(),
            "source": "EconomyNext",
            "published_at": now - timedelta(hours=5),
            "title": "Tourist arrivals cross two million milestone boosting forex inflows",
            "body_chars": 1000,
            "is_market_wrap": False,
            "relevance_score": 5.0,
        },
    ]

    accepted, dropped = deduplicate_similar_stories(candidates, max_items=4)
    assert len(accepted) == 3
    assert len(dropped) == 1
    assert dropped[0]["title"].endswith("muted inflation")

    art_id = uuid4()
    item = NewsContextItem(
        ref_id=1,
        tier="stock",
        article_id=art_id,
        source="EconomyNext",
        published_at=now,
        title="Commercial Bank earnings rise",
        summary="Strong quarter",
        url="https://economynext.com/comb-q3",
        sector_codes=["4010"],
        event_types=["earnings"],
        polarity_score=0.5,
        uncertainty_risk_score=0.1,
        relevance_score=9.5,
        selection_reason="Direct COMB mention",
    )
    h1 = compute_context_hash(symbol="COMB.N0000", days=14, gics_sector_code="4010", items=[item])
    h2 = compute_context_hash(symbol="COMB.N0000", days=14, gics_sector_code="4010", items=[item])
    h3 = compute_context_hash(symbol="COMB.N0000", days=7, gics_sector_code="4010", items=[item])
    assert len(h1) == 64
    assert h1 == h2
    assert h1 != h3


def test_collector_deduplicate_by_canonical_url_keeps_richer_content():
    posts = [
        {
            "external_id": "1",
            "url": "http://www.economynext.com/story-alpha/?utm_source=fb",
            "title": "Story Alpha",
            "summary": "Short",
            "content": "Short body",
        },
        {
            "external_id": "2",
            "url": "https://economynext.com/story-alpha/",
            "title": "Story Alpha",
            "summary": "Detailed summary",
            "content": "Much richer and more complete article content body.",
        },
        {
            "external_id": "3",
            "url": "https://economynext.com/story-beta/",
            "title": "Story Beta",
            "summary": "Beta",
            "content": "Beta body",
        },
    ]

    deduped, deduped_count = deduplicate_by_canonical_url(posts)
    assert deduped_count == 1
    assert len(deduped) == 2
    assert deduped[0]["canonical_url"] == "https://economynext.com/story-alpha"
    assert deduped[0]["content"] == "Much richer and more complete article content body."
    assert deduped[1]["canonical_url"] == "https://economynext.com/story-beta"
