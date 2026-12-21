"""Deterministic CSE issuer/symbol entity linker and market-wrap detector."""

from __future__ import annotations

import collections
from dataclasses import dataclass
from functools import lru_cache
import re
from typing import Optional

from .catalog import load_company_catalog

# Curated Sri Lankan corporate brand aliases -> canonical CSE base symbol
CURATED_ALIASES: dict[str, list[str]] = {
    "JKH": ["John Keells", "John Keells Holdings"],
    "COMB": ["Commercial Bank", "Commercial Bank of Ceylon"],
    "HNB": ["Hatton National Bank", "HNB"],
    "SAMP": ["Sampath Bank"],
    "DIAL": ["Dialog Axiata"],
    "HAYL": ["Hayleys"],
    "LOLC": ["LOLC", "LOLC Holdings"],
    "LOFC": ["LOLC Finance"],
    "MELS": ["Melstacorp"],
    "CARS": ["Carson Cumberbatch"],
    "BUKI": ["Bukit Darah"],
    "WIND": ["WindForce", "Windforce"],
    "SHL": ["Softlogic", "Softlogic Holdings"],
    "UBC": ["Union Bank", "Union Bank of Colombo"],
    "CARG": ["Cargills", "Cargills (Ceylon)"],
    "CBNK": ["Cargills Bank"],
    "SPEN": ["Aitken Spence"],
    "AHUN": ["Aitken Spence Hotel"],
    "HHL": ["Hemas", "Hemas Holdings"],
    "AEL": ["Access Engineering"],
    "VONE": ["Vallibel One"],
    "CINS": ["Ceylinco Insurance"],
    "DFCC": ["DFCC Bank", "DFCC"],
    "NDB": ["National Development Bank", "NDB Bank", "NDB"],
    "SEYB": ["Seylan Bank"],
    "NTB": ["Nations Trust Bank", "Nations Trust"],
    "SLTL": ["Sri Lanka Telecom", "SLT"],
    "LIOC": ["Lanka IOC", "LIOC"],
    "LLUB": ["Chevron Lubricants"],
    "CCS": ["Ceylon Cold Stores", "Elephant House"],
    "TKYO": ["Tokyo Cement"],
    "RCL": ["Royal Ceramics", "Rocell"],
    "LWL": ["Lanka Walltiles", "Lanka Walltile"],
    "TILE": ["Lanka Tiles"],
    "BIL": ["Browns Investments"],
    "BRWN": ["Brown & Company", "Browns"],
    "EXPO": ["Expolanka", "Expolanka Holdings"],
    "TJL": ["Teejay Lanka", "Teejay"],
    "SUN": ["Sunshine Holdings"],
    "DIPD": ["Dipped Products"],
    "RICH": ["Richard Pieris"],
    "CIC": ["CIC Holdings"],
    "GRAN": ["Ceylon Grain Elevators"],
    "LMF": ["Lanka Milk Foods"],
    "LION": ["Lion Brewery"],
    "BREW": ["Ceylon Beverage"],
    "DIST": ["Distilleries Company of Sri Lanka", "DCSL"],
    "CTC": ["Ceylon Tobacco", "Ceylon Tobacco Company", "CTC"],
    "TAJ": ["TAL Lanka", "Taj Samudra"],
    "WAPO": ["Galle Face Capital", "Galle Face Capital Partners"],
    "SDB": ["Sanasa Development Bank", "SDB bank"],
    "GLAS": ["PGP Glass", "Piramal Glass"],
    "SEMB": ["SMB Finance"],
    "PKME": ["Digital Mobility Solutions", "PickMe"],
    "CALT": ["Capital Alliance"],
    "CFIN": ["Central Finance"],
    "LFIN": ["LB Finance"],
    "COCR": ["Commercial Credit"],
    "CDB": ["Citizens Development Business Finance", "CDB"],
    "ABL": ["Amana Bank"],
    "PABC": ["Pan Asia Banking", "Pan Asia Bank"],
    "ASIR": ["Asiri Hospital", "Asiri Surgical"],
    "LHCL": ["Lanka Hospitals"],
    "CLND": ["Colombo Land"],
    "DOCK": ["Colombo Dockyard"],
    "ACL": ["ACL Cables"],
    "ALUM": ["Alumex"],
    "DIMO": ["Diesel & Motor Engineering", "DIMO"],
    "ABAN": ["Abans Electricals"],
    "LGL": ["LAUGFS Gas"],
    "LPL": ["LAUGFS Power"],
    "HPFL": ["Lotus Hydro Power"],
    "LVEF": ["LVL Energy"],
    "PLC": ["People's Leasing", "Peoples Leasing"],
    "JXG": ["Janashakthi Finance", "Orient Finance"],
    "JINS": ["Janashakthi Insurance"],
}

# State-owned non-equity issuers or debt-only entities excluded from equity symbol linking
EXCLUDED_SYMBOLS: set[str] = {"BOC"}

# English words, institutional acronyms, and financial terms that collide with CSE base tickers
GENERIC_TICKER_STOPWORDS: set[str] = {
    "ALL", "ACT", "AGAL", "ASIA", "BANK", "BLUE", "BREW", "CARE", "CARS",
    "CASH", "CITY", "EAST", "FREE", "GLAS", "GOOD", "GRAN", "HIGH", "HOLD",
    "HOME", "LAND", "LIFE", "LION", "MASK", "NEST", "NEW", "OPEN", "PACK",
    "PALM", "PARA", "PEAK", "PLUS", "PORT", "PURE", "REAL", "REEF", "RICH",
    "ROSE", "SAFE", "SALE", "SAVE", "SEAT", "SELF", "SHOP", "SHOW", "SILK",
    "SOFT", "STAR", "SUN", "TANG", "TEA", "TEXT", "TIME", "TOWN", "TREE",
    "TRUE", "UNIT", "USER", "VIEW", "WEST", "WIND", "WOOD", "WORK",
    # Sri Lankan institutions, legal suffixes, and central-bank / macro acronyms
    "BOC", "CEB", "CPC", "PLC", "UDA", "RDA", "BOI", "IRD", "SLPA", "CWE",
    "CDS", "CSD", "SDF", "SLF", "SOE", "SME", "FDI", "ICT", "BPO", "LPG", "LNG",
    "CEO", "CFO", "COO", "AGM", "EGM", "IPO", "CSE", "SEC", "CBSL", "IMF",
    "ADB", "GDP", "VAT", "LKR", "USD", "EUR", "EPS", "NAV", "ROE", "ROA",
    "YOY", "QOQ", "TTM", "NPL", "CAR", "SLR", "SDFR", "SLFR", "OPR", "IFC",
}

# Ambiguous generic company phrases that appear in non-issuer prose
GENERIC_ALIAS_STOPWORDS: set[str] = {
    "COMMERCIAL", "CENTRAL", "NATIONAL", "UNION", "STANDARD", "FIRST", "PEOPLES",
    "PEOPLE'S", "LANKA", "CEYLON", "COLOMBO", "ASIA", "EAST WEST", "BLUE DIAMONDS",
    "GOOD HOPE", "NEW", "EQUITY", "FINANCE", "HOLDINGS", "INVESTMENTS", "TRADING",
    "PROPERTIES", "HOTELS", "PLANTATIONS", "LAND", "TRUST", "POWER", "ENERGY",
    "MULTI FINANCE", "MERCHANT BANK", "ASSOCIATED", "UNITED", "ORIENT",
}

LEGAL_SUFFIX_RE = re.compile(
    r"\b(?:PLC|PVT|PRIVATE|LTD|LIMITED|COMPANY|CO|CORPORATION|CORP|INC)\b\.?",
    re.IGNORECASE,
)

CSE_CDN_URL_RE = re.compile(r"https?://cdn\.cse\.lk/[^\s\"'<>]+", re.IGNORECASE)
CDN_EXPLICIT_TICKER_RE = re.compile(r"(?<![A-Z0-9])([A-Z]{2,6})\.(?:N|X)0000(?![A-Z0-9])")
EXPLICIT_TICKER_RE = re.compile(r"\b([A-Z]{2,6})\.(?:N|X|P|R|U|W)0000\b")
PAREN_TICKER_RE = re.compile(r"\(([A-Z]{2,6})\)")

# Comprehensive deterministic market-wrap detector (headline subject or repeated ASPI mentions)
_WRAP_HEADLINE_RE = re.compile(
    r"(?:"
    r"(?:^|\b)(?:sri lanka(?:'s|’s)?|sri lankan|colombo)\s+"
    r"(?:stocks|shares|equities|bourse|index|market)\s+"
    r"(?:close|closed|closing|end|ended|ending|open|opened|opening|up|down|rise|rose|fall|fell|"
    r"drop|dropped|slip|slipped|gain|gained|edge|edged|rally|rallied|slump|slumped|plunge|plunged|"
    r"rebound|rebounded|recover|recovered|stall|stalled|becalmed|mixed|flat|steady|higher|lower|"
    r"marginally|slightly|hit|extend|snap|pause|turn|trade|trading|at\s+midday|midday|"
    r"dip|dipped|retreat|retreated|sink|sank|surge|surged|hover|hovered|nudge|nudged|"
    r"little\s+changed|pushed\s+up|pulled\s+down|near\s+|at\s+\d|at\s+a\s+|at\s+near|trend)"
    r"|\b(?:stocks|shares|market|cse)\s+(?:close|closed|end|ended)\s+"
    r"(?:up|down|higher|lower|flat|mixed|barely|marginally|slightly|stronger|weaker|positive|negative)"
    r"|\bASPI\b|\bAll Share Price Index\b|\bS&P SL20\b"
    r")",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class SymbolMatch:
    base_symbol: str
    primary_symbol: str
    match_method: str
    matched_alias: str
    confidence: float
    in_headline: bool
    mention_count: int


@dataclass(frozen=True)
class EntityLinkerContext:
    base_to_primary: dict[str, str]
    alias_patterns: tuple[tuple[str, str, re.Pattern[str]], ...]


def detect_market_wrap(headline: str, body_text: str) -> bool:
    """Deterministically detect daily CSE market-wrap articles vs issuer-specific corporate news."""
    h = headline or ""
    b = body_text or ""
    if _WRAP_HEADLINE_RE.search(h):
        return True
    if len(re.findall(r"\bASPI\b", f"{h}\n{b}")) >= 2:
        return True
    # Lead-sentence close wrap fallback (e.g., "Sri Lanka stocks closed up 0.5 percent...")
    lead = b[:240]
    if re.search(
        r"\b(?:sri lankan?|colombo)\s+(?:stocks|shares|equities)\s+(?:closed|ended|opened)\s+(?:up|down|higher|lower|flat|mixed|\d)",
        lead,
        re.IGNORECASE,
    ):
        return True
    return False


def build_alias_patterns(
    sym_company_names: dict[str, set[str]],
    curated_aliases: dict[str, list[str]] = CURATED_ALIASES,
) -> list[tuple[str, str, re.Pattern[str]]]:
    """Build deterministic longest-first unambiguous company-alias regex patterns."""
    alias_to_syms: dict[str, set[str]] = collections.defaultdict(set)
    curated_to_syms: dict[str, set[str]] = collections.defaultdict(set)
    display_alias: dict[str, str] = {}
    curated_lookup: dict[str, set[str]] = {
        sym: {a.strip().lower() for a in aliases} for sym, aliases in curated_aliases.items()
    }

    for sym, names in sym_company_names.items():
        if sym in EXCLUDED_SYMBOLS:
            continue
        for raw_name in names:
            is_curated = raw_name.strip().lower() in curated_lookup.get(sym, set())
            cleaned = LEGAL_SUFFIX_RE.sub(" ", raw_name)
            cleaned = re.sub(r"\(\s*(?:CEYLON|LANKA|SRI LANKA)\s*\)", " ", cleaned, flags=re.IGNORECASE)
            cleaned = re.sub(r"\s+", " ", cleaned).strip(" ,.-")
            if len(cleaned) < 3:
                continue
            words = [w for w in re.split(r"[\s&/-]+", cleaned) if w]
            # Require >= 2 tokens unless explicitly whitelisted as a curated brand alias
            if len(words) == 1 and not is_curated:
                continue
            up = cleaned.upper()
            if up in GENERIC_TICKER_STOPWORDS or up in GENERIC_ALIAS_STOPWORDS:
                continue
            key = cleaned.lower()
            alias_to_syms[key].add(sym)
            if is_curated:
                curated_to_syms[key].add(sym)
                display_alias[key] = cleaned
            elif key not in display_alias:
                display_alias[key] = cleaned

    resolved: list[tuple[str, str]] = []
    for key, syms in alias_to_syms.items():
        curated_syms = curated_to_syms.get(key, set())
        if len(curated_syms) == 1:
            sym = next(iter(curated_syms))
        elif not curated_syms and len(syms) == 1:
            sym = next(iter(syms))
        else:
            # Skip ambiguous names shared across multiple CSE issuers
            continue
        resolved.append((sym, display_alias[key]))

    patterns: list[tuple[str, str, re.Pattern[str]]] = []
    for sym, alias in sorted(resolved, key=lambda kv: (-len(kv[1]), kv[1])):
        # Enforce case sensitivity for short uppercase acronyms (<= 4 chars)
        flags = 0 if (len(alias) <= 4 and alias.isupper()) else re.IGNORECASE
        pat = re.compile(r"(?<![A-Za-z0-9])" + re.escape(alias) + r"(?![A-Za-z0-9])", flags)
        patterns.append((sym, alias, pat))
    return patterns


@lru_cache(maxsize=1)
def get_entity_linker_context() -> EntityLinkerContext:
    """Build and cache the pure-catalog CSE entity linker context."""
    base_to_primary: dict[str, str] = {}
    sym_company_names: dict[str, set[str]] = collections.defaultdict(set)

    for entry in load_company_catalog():
        base = entry.base_symbol
        if not base or base in EXCLUDED_SYMBOLS:
            continue
        base_to_primary[base] = entry.primary_symbol
        if entry.name:
            sym_company_names[base].add(entry.name)

    for base, aliases in CURATED_ALIASES.items():
        if base in EXCLUDED_SYMBOLS or base not in base_to_primary:
            continue
        for alias in aliases:
            sym_company_names[base].add(alias)

    patterns = tuple(build_alias_patterns(sym_company_names, CURATED_ALIASES))
    return EntityLinkerContext(
        base_to_primary=base_to_primary,
        alias_patterns=patterns,
    )


def link_article_entities(
    headline: str,
    body_text: str,
    *,
    raw_html: str = "",
    is_market_wrap: Optional[bool] = None,
    allow_aliases: bool = True,
) -> list[SymbolMatch]:
    """Deterministically link an article to canonical CSE symbols.

    Applies rules in precision order:
    1. `cdn_pdf_url` (0.98) — `cdn.cse.lk` links extracted from `raw_html`
    2. `explicit_cse_ticker` (0.98) — explicit `XXXX.N0000` / `XXXX.X0000` tickers
    3. `paren_ticker` (0.92) — parenthesized non-stopword `(XXXX)` tickers
    4. `company_alias` (0.95 headline / 0.88 body) — longest-first span-masked aliases
       (only when `allow_aliases=True` and NOT `is_market_wrap`).

    Keeps the best match per `base_symbol` (highest confidence, tie-breaker `in_headline=True`)
    and returns matches sorted by `primary_symbol`.
    """
    ctx = get_entity_linker_context()
    known_symbols = ctx.base_to_primary

    h = headline or ""
    b = body_text or ""
    full_text = f"{h}\n{b}"

    wrap_flag = detect_market_wrap(h, b) if is_market_wrap is None else bool(is_market_wrap)

    hits: dict[str, SymbolMatch] = {}

    def record_hit(
        sym: str,
        method: str,
        alias: str,
        conf: float,
        in_h: bool,
        count: int,
    ) -> None:
        if sym in EXCLUDED_SYMBOLS or sym not in known_symbols:
            return
        primary = known_symbols[sym]
        prev = hits.get(sym)
        if prev is None or conf > prev.confidence or (conf == prev.confidence and in_h and not prev.in_headline):
            hits[sym] = SymbolMatch(
                base_symbol=sym,
                primary_symbol=primary,
                match_method=method,
                matched_alias=alias,
                confidence=conf,
                in_headline=bool(in_h or (prev.in_headline if prev is not None else False)),
                mention_count=max(1, count, prev.mention_count if prev is not None else 1),
            )
        else:
            hits[sym] = SymbolMatch(
                base_symbol=prev.base_symbol,
                primary_symbol=prev.primary_symbol,
                match_method=prev.match_method,
                matched_alias=prev.matched_alias,
                confidence=prev.confidence,
                in_headline=bool(prev.in_headline or in_h),
                mention_count=max(prev.mention_count, count),
            )

    # Layer 1: cdn.cse.lk links from raw_html matching explicit ticker patterns
    if raw_html:
        cdn_counts: collections.Counter[str] = collections.Counter()
        cdn_sample: dict[str, str] = {}
        for purl in CSE_CDN_URL_RE.findall(raw_html):
            for m in CDN_EXPLICIT_TICKER_RE.finditer(purl.upper()):
                sym = m.group(1)
                if sym in known_symbols and sym not in EXCLUDED_SYMBOLS:
                    cdn_counts[sym] += 1
                    cdn_sample.setdefault(sym, m.group(0))
        for sym, cnt in cdn_counts.items():
            record_hit(sym, "cdn_pdf_url", cdn_sample[sym], 0.98, False, cnt)

    # Layer 2: Explicit CSE ticker symbols (XXXX.N0000 / XXXX.X0000 / etc.)
    explicit_counts: collections.Counter[str] = collections.Counter()
    explicit_sample: dict[str, str] = {}
    for m in EXPLICIT_TICKER_RE.finditer(full_text):
        sym = m.group(1)
        if sym in known_symbols and sym not in EXCLUDED_SYMBOLS:
            explicit_counts[sym] += 1
            explicit_sample.setdefault(sym, m.group(0))
    for sym, cnt in explicit_counts.items():
        in_h = bool(re.search(rf"\b{re.escape(sym)}\.(?:N|X|P|R|U|W)0000\b", h))
        record_hit(sym, "explicit_cse_ticker", explicit_sample[sym], 0.98, in_h, cnt)

    # Layer 3: Parenthesized non-stopword uppercase tickers (XXXX)
    paren_counts: collections.Counter[str] = collections.Counter()
    for m in PAREN_TICKER_RE.finditer(full_text):
        sym = m.group(1)
        if sym in known_symbols and sym not in EXCLUDED_SYMBOLS and sym not in GENERIC_TICKER_STOPWORDS:
            paren_counts[sym] += 1
    for sym, cnt in paren_counts.items():
        in_h = f"({sym})" in h
        record_hit(sym, "paren_ticker", f"({sym})", 0.92, in_h, cnt)

    # Layer 4: Longest-first span-masking company alias dictionary (non-market-wrap articles ONLY)
    if allow_aliases and not wrap_flag:
        masked_h = h
        masked_b = b
        for sym, alias, pat in ctx.alias_patterns:
            h_matches = pat.findall(masked_h)
            b_matches = pat.findall(masked_b)
            tot = len(h_matches) + len(b_matches)
            if tot > 0:
                in_h = bool(h_matches)
                conf = 0.95 if in_h else 0.88
                record_hit(sym, "company_alias", alias, conf, in_h, tot)
                masked_h = pat.sub(" ", masked_h)
                masked_b = pat.sub(" ", masked_b)

    return sorted(hits.values(), key=lambda match: match.primary_symbol)
