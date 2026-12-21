"""Deterministic URL normalizer, global macro gate, GICS sector tagger, and 4-tier scope classifier."""

from __future__ import annotations

import re
from typing import Optional, Sequence
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from .entity_linker import SymbolMatch

# Curated EconomyNext WordPress Category IDs covering all 4 Tiers (Stock, Sector, SL Macro, Global)
ECONOMYNEXT_CATEGORIES: dict[int, str] = {
    # Tier 1: Stocks & Corporate M&A
    62: "stocks-companies",
    9449: "merger-acquisition",
    # Tier 3: Sri Lanka Macro, Markets, Monetary, Fiscal, Trade
    12: "economy",
    4: "markets",
    5: "bonds-forex",
    13: "fiscal",
    40: "monetary",
    301: "general-economy",
    9246: "debt-restructuring",
    8659: "investment",
    2689: "business",
    19: "trade",
    10873: "taxation",
    # Tier 2: Sri Lanka Sector Verticals
    2: "finance",
    3: "banking",
    253: "insurance",
    50: "energy",
    7688: "power",
    7687: "petroleum",
    20: "logistics",
    21: "shipping",
    55: "aviation",
    6815: "transport",
    33: "tourism",
    9: "agriculture",
    10: "tea",
    39: "construction-and-real-estate",
    157: "apparel",
    15: "commodities",
    7: "ict",
    9245: "technology",
    6052: "autos",
    # Tier 4: International & Geopolitics
    36: "world",
    2734: "international-news",
    10370: "geopolitics",
}

ECONOMYNEXT_GLOBAL_CATEGORY_IDS: frozenset[int] = frozenset({36, 2734, 10370})

# EconomyNext WordPress Category ID -> Canonical 4-Digit CSE GICS Industry Group Codes
# (Matches exact codes in cse_symbols.json: 1010..6020; never uses 6010)
WP_CATEGORY_TO_GICS: dict[int, tuple[str, ...]] = {
    2: ("4010", "4020"),        # Finance -> Banks, Diversified Financials
    3: ("4010",),               # Banking -> Banks
    7: ("5010", "4510"),        # ICT -> Telecom, Software & Services
    9: ("3020",),               # Agriculture -> Food, Beverage & Tobacco
    10: ("3020",),              # Tea -> Food, Beverage & Tobacco
    20: ("2030",),              # Logistics -> Transportation
    21: ("2030",),              # Shipping -> Transportation
    33: ("2530",),              # Tourism -> Consumer Services
    39: ("6020", "2010"),       # Construction & Real Estate -> Real Estate (6020), Capital Goods
    50: ("1010", "5510"),       # Energy -> Energy, Utilities
    55: ("2030", "2530"),       # Aviation -> Transportation, Consumer Services (Tourism)
    157: ("2520",),             # Apparel -> Consumer Durables & Apparel
    253: ("4030",),             # Insurance -> Insurance
    6052: ("2510",),            # Autos -> Automobiles & Components
    6815: ("2030",),            # Transport -> Transportation
    7687: ("1010",),            # Petroleum -> Energy
    7688: ("5510",),            # Power -> Utilities
    9245: ("4510",),            # Technology -> Software & Services
}

# Clean word-boundary regexes matched on `headline + " " + summary_text` -> Canonical 4-digit CSE GICS codes
SECTOR_KEYWORD_RULES: dict[str, list[str]] = {
    "1010": [  # Energy (upstream oil, crude, refining, fuel, LNG, petroleum)
        r"\b(?:brent|wti|crude\s+oil|offshore\s+oil|oil\s+(?:price|production|block|drilling|output|supply|trade|market|demand|export|import|field|well)s?|barrels?\s+per\s+day|bpd|opec\+?|petroleum|fuel\s+(?:price|spending|bill|cost|supply|tank|station)s?|fossil\s+fuel(?:s)?|petrol|diesel|kerosene|jet\s+fuel|bunker(?:ing)?|cpc|ceypetco|lanka\s+ioc|lng|lpg|natural\s+gas|oil\s+and\s+gas|refiner(?:y|ies))\b",
    ],
    "1510": [  # Materials
        r"\b(?:cement|ceramic(?:s)?|tile(?:s)?|steel|alumini?um|fertilizer|fertiliser|chemical(?:s)?|pvc|packaging|paper\s+mill|mining|graphite|mineral\s+sand)\b",
    ],
    "2010": [  # Capital Goods
        r"\b(?:conglomerate(?:s)?|industrial\s+engineering|construction\s+sector|infrastructure\s+project|cable(?:s)?\s+manufactur|electrical\s+equipment|machinery)\b",
    ],
    "2030": [  # Transportation (Shipping, Ports, Freight, Aviation, Logistics & Mobility ONLY — no upstream oil)
        r"\b(?:shipping|freight|container\s+(?:port|terminal)|colombo\s+port|port\s+terminal|red\s+sea|suez\s+canal|maritime\s+(?:shipping|trade|transport|freight|port|logistics|sector|industry)|airline(?:s)?|aviation|air\s+cargo|airport(?:s)?|logistics|ride[- ]?hailing|mobility|trucking|courier(?:s)?|parcel\s+delivery|food\s+delivery|railway(?:s)?|public\s+transport|bus\s+(?:service|fare|operator)s?|transport(?:ation)?\s+(?:sector|industry|network|hub|services|ministry|policy|contract)|cargo\s+(?:ship|vessel|handling|terminal|freight|port|volume))\b",
    ],
    "2510": [  # Automobiles & Components
        r"\b(?:vehicle\s+import(?:s)?|motor\s+vehicle(?:s)?|automobile(?:s)?|car\s+import(?:s)?|tyre(?:s)?|tire(?:s)?|ev\s+import(?:s)?)\b",
    ],
    "2520": [  # Consumer Durables & Apparel
        r"\b(?:apparel|garment(?:s)?|textile(?:s)?|knitwear|clothing\s+export(?:s)?|footwear|home\s+appliance(?:s)?)\b",
    ],
    "2530": [  # Consumer Services (Tourism, Hotels, Hospitality)
        r"\b(?:tourism|tourist\s+arrival(?:s)?|hotel(?:s|ier)?|resort(?:s)?|hospitality|leisure\s+sector|casino(?:s)?|travel\s+sector|sltda)\b",
    ],
    "3010": [  # Food & Staples Retailing
        r"\b(?:supermarket(?:s)?|hypermarket(?:s)?|grocery\s+chain|modern\s+trade|retail\s+chain)\b",
    ],
    "3020": [  # Food, Beverage & Tobacco
        r"\b(?:tea\s+(?:auction|export|price|production|crop)|ceylon\s+tea|rubber\s+(?:auction|price|export)|plantation(?:s)?|palm\s+oil|coconut\s+(?:oil|crop|export)|dairy|milk\s+powder|poultry|chicken|egg\s+price|sugar|flour|rice\s+(?:import|harvest|price)|liquor|beer|spirits|excise\s+duty|tobacco|cigarette(?:s)?|soft\s+drink(?:s)?|beverage(?:s)?)\b",
    ],
    "3510": [  # Health Care Equipment & Services
        r"\b(?:private\s+hospital(?:s)?|hospital\s+chain|healthcare\s+sector|pharmaceutical(?:s)?|medical\s+device(?:s)?|diagnostic\s+lab)\b",
    ],
    "4010": [  # Banks
        r"\b(?:commercial\s+bank(?:s|ing)?|banking\s+sector|licensed\s+bank(?:s)?|private\s+sector\s+credit|bank\s+credit|npl(?:s)?|non[- ]?performing\s+loan(?:s)?|impaired\s+loan(?:s)?|net\s+interest\s+margin|awpr|awdr|awfdr|cbsl\s+(?:rate|policy|cut|hike)|policy\s+rate|opr|sdfr|slfr|deposit\s+rate(?:s)?|lending\s+rate(?:s)?|bank\s+profit(?:s)?|capital\s+adequacy)\b",
    ],
    "4020": [  # Diversified Financials
        r"\b(?:finance\s+compan(?:y|ies)|nbfi(?:s)?|leasing\s+(?:sector|rate|compan)|microfinance|margin\s+trading|primary\s+dealer(?:s)?|stock\s*brok(?:er|ing)|unit\s+trust(?:s)?|pawning|gold\s+loan(?:s)?)\b",
    ],
    "4030": [  # Insurance
        r"\b(?:insurance\s+(?:sector|industry|premium|compan)|life\s+insurance|general\s+insurance|reinsurance|motor\s+insurance|ircsl)\b",
    ],
    "4510": [  # Software & Services
        r"\b(?:software\s+export(?:s)?|it\s+export(?:s)?|bpm\s+sector|saas|fintech|cloud\s+computing|cybersecurity|artificial\s+intelligence)\b",
    ],
    "5010": [  # Telecommunication Services
        r"\b(?:telecom(?:s|munication)?|5g\s+(?:spectrum|auction|rollout|launch)|broadband|mobile\s+subscriber(?:s)?|trcsl|telco(?:s)?|fibre\s+network|fiber\s+network)\b",
    ],
    "5510": [  # Utilities
        r"\b(?:electricity\s+(?:tariff|bill|price|generation)|power\s+(?:tariff|cut|generation|plant|grid)|ceb|ceylon\s+electricity\s+board|pucsl|hydropower|hydro\s+power|solar\s+power|wind\s+power|renewable\s+energy|coal\s+power|norochcholai)\b",
    ],
    "6020": [  # Real Estate Management & Development
        r"\b(?:real\s+estate|property\s+(?:market|development|price)|condominium(?:s)?|apartment\s+market|housing\s+market|land\s+price(?:s)?|commercial\s+property|reit(?:s)?|port\s+city\s+colombo)\b",
    ],
}

# Explicit Global Macro & Market Transmission Allowlist (applied to all global RSS & pure international items)
GLOBAL_MACRO_ALLOWLIST: dict[str, list[str]] = {
    "energy_oil": [
        r"\b(?:oil|crude|brent|wti|opec\+?|lng|natural\s+gas|refiner(?:y|ies)|fuel(?:s)?)\b",
    ],
    "central_banks_rates": [
        r"\b(?:fed|federal\s+reserve|interest\s+rate(?:s)?|rate\s+cut(?:s)?|rate\s+hike(?:s)?|treasur(?:y|ies)|bond\s+yield(?:s)?|ecb|bank\s+of\s+england|boj|central\s+bank(?:s)?|monetary\s+policy)\b",
    ],
    "macro_indicators": [
        r"\b(?:inflation|cpi|ppi|gdp|recession|unemployment|payroll(?:s)?|jobs\s+report|consumer\s+spending|retail\s+sales|pmi)\b",
    ],
    "trade_fx_debt": [
        r"\b(?:tariff(?:s)?|trade\s+war|sanction(?:s)?|export(?:s)?|import(?:s)?|dollar|usd|forex|currenc(?:y|ies)|imf|world\s+bank|sovereign\s+debt|default(?:s)?|bond\s+market)\b",
    ],
    "logistics_commodities": [
        r"\b(?:shipping|freight|red\s+sea|suez|supply\s+chain(?:s)?|commodit(?:y|ies)|gold|copper|rubber|wheat|fertili[sz]er(?:s)?|tea|palm\s+oil)\b",
    ],
    "market_geopolitical_shocks": [
        r"\b(?:wall\s+street|s&p\s*500|nasdaq|dow|stock\s+market|market\s+sell[- ]?off|bank\s+failure(?:s)?|banking\s+crisis|middle\s+east|china\s+economy|india\s+economy|oil\s+supply|peace\s+deal|ceasefire)\b",
    ],
}

# Tracking query parameters stripped when computing canonical_url
TRACKING_QUERY_PARAMS: frozenset[str] = frozenset({
    "fbclid",
    "gclid",
    "ref",
    "ocid",
    "at_medium",
    "at_campaign",
    "guccounter",
    "ns_mchannel",
    "ns_source",
    "ns_campaign",
    "ns_linkname",
    "ns_fee",
})

# Human-readable labels for MarketLens news_articles.category column
GICS_CATEGORY_LABELS: dict[str, str] = {
    "1010": "Energy",
    "1510": "Materials",
    "2010": "Capital Goods",
    "2020": "Commercial & Professional Services",
    "2030": "Transportation",
    "2510": "Automobiles & Components",
    "2520": "Consumer Durables & Apparel",
    "2530": "Consumer Services",
    "2550": "Retailing",
    "3010": "Food & Staples Retailing",
    "3020": "Food, Beverage & Tobacco",
    "3030": "Household & Personal Products",
    "3510": "Healthcare",
    "4010": "Banking",
    "4020": "Diversified Financials",
    "4030": "Insurance",
    "4510": "Software & Services",
    "5010": "Telecommunications",
    "5510": "Utilities",
    "6020": "Real Estate",
}

_COMPILED_SECTOR_RULES: dict[str, list[re.Pattern[str]]] = {
    code: [re.compile(pat, re.IGNORECASE) for pat in patterns]
    for code, patterns in SECTOR_KEYWORD_RULES.items()
}

_COMPILED_GLOBAL_MACRO_ALLOWLIST: dict[str, list[re.Pattern[str]]] = {
    channel: [re.compile(pat, re.IGNORECASE) for pat in patterns]
    for channel, patterns in GLOBAL_MACRO_ALLOWLIST.items()
}

_SL_HEADLINE_RE = re.compile(
    r"\b(?:sri\s+lanka(?:n)?|colombo|cse|cbsl|lanka(?:n)?|rupee|lkr|aspi|ceylon|"
    r"hambantota|trincomalee|kandy|galle|jaffna|katunayake|mattala|norochcholai)\b",
    re.IGNORECASE,
)


def normalize_url(url: str) -> str:
    """Normalize article URL for deterministic cross-feed deduplication.

    - Forces https scheme, lowercases host, strips leading 'www.'
    - Drops tracking query parameters (utm_*, fbclid, gclid, at_medium, etc.) and sorts remaining params
    - Strips #fragment and trailing slash
    """
    raw = (url or "").strip()
    if not raw:
        return ""
    parts = urlsplit(raw)
    host = (parts.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    netloc = host
    if parts.port and not ((parts.scheme in ("http", "") and parts.port == 80) or (parts.scheme == "https" and parts.port == 443)):
        netloc = f"{host}:{parts.port}"

    path = parts.path.rstrip("/")
    kept_params: list[tuple[str, str]] = []
    if parts.query:
        for k, v in parse_qsl(parts.query, keep_blank_values=False):
            kl = k.lower()
            if kl.startswith("utm_") or kl in TRACKING_QUERY_PARAMS:
                continue
            kept_params.append((k, v))
        kept_params.sort()

    clean_query = urlencode(kept_params, doseq=True)
    return urlunsplit(("https", netloc, path, clean_query, ""))


def passes_global_macro_gate(headline: str, summary: Optional[str] = None) -> tuple[bool, list[str]]:
    """Return (passed, matched_channels) verifying genuine global market/macro transmission relevance."""
    text = f"{headline or ''} {summary or ''}".strip()
    if not text:
        return False, []
    matched: list[str] = []
    for channel, regexes in _COMPILED_GLOBAL_MACRO_ALLOWLIST.items():
        if any(rx.search(text) for rx in regexes):
            matched.append(channel)
    return (len(matched) > 0), sorted(matched)


def tag_sectors(
    headline: str,
    summary: Optional[str],
    body: str,  # kept in signature for API consistency; keyword matching stays strictly on headline + summary
    wp_category_ids: Optional[Sequence[int]] = None,
) -> list[str]:
    """Deterministically assign canonical 4-digit CSE GICS sector codes via WP categories + headline/summary rules."""
    codes: set[str] = set()
    for cid in wp_category_ids or ():
        for gics_code in WP_CATEGORY_TO_GICS.get(int(cid), ()):
            codes.add(gics_code)

    text = f"{headline or ''} {summary or ''}".strip()
    if text:
        for gics_code, regexes in _COMPILED_SECTOR_RULES.items():
            if any(rx.search(text) for rx in regexes):
                codes.add(gics_code)

    return sorted(codes)


def classify_scope(
    source_name: str,
    headline: str,
    wp_category_ids: Optional[Sequence[int]],
    matched_symbols: Sequence[SymbolMatch],
    sector_codes: Sequence[str],
    is_market_wrap: bool,
) -> str:
    """Classify article into one of the 4 canonical tiers: company | sector | sri_lanka | global."""
    src = (source_name or "").strip().lower()
    if src != "economynext":
        return "global"

    cat_set = {int(c) for c in (wp_category_ids or ())}
    has_symbol = any(m.confidence >= 0.85 for m in matched_symbols)

    # EconomyNext International/Geopolitics/World article with no Sri Lanka headline focus & no CSE symbol
    if (cat_set & ECONOMYNEXT_GLOBAL_CATEGORY_IDS) and not has_symbol and not _SL_HEADLINE_RE.search(headline or ""):
        return "global"

    # Non-wrap article with a verified CSE symbol link
    if not is_market_wrap and has_symbol:
        return "company"

    # Non-wrap article with canonical sector tags and no dominant company link
    if not is_market_wrap and len(sector_codes) > 0:
        return "sector"

    return "sri_lanka"


def derive_primary_category(
    sector_codes: Sequence[str],
    scope: str,
    wp_category_ids: Optional[Sequence[int]] = None,
) -> Optional[str]:
    """Map the primary GICS sector code (or scope/WP category) to a human-readable MarketLens category."""
    for code in sector_codes or ():
        label = GICS_CATEGORY_LABELS.get(str(code).strip())
        if label:
            return label

    for cid in wp_category_ids or ():
        for gics_code in WP_CATEGORY_TO_GICS.get(int(cid), ()):
            label = GICS_CATEGORY_LABELS.get(gics_code)
            if label:
                return label

    norm_scope = (scope or "").strip().lower()
    if norm_scope == "global":
        return "Global Macro"
    if norm_scope == "sri_lanka":
        return "Sri Lanka Macro"
    if norm_scope == "company":
        return "Corporate"
    if norm_scope == "sector":
        return "Markets"
    return None
