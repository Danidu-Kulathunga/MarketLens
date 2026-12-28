from dataclasses import dataclass
import re

# Matches standard CSE share-class suffixes: .N0000 (voting), .X0000 (non-voting),
# .R0000 (rights), .W0000 (warrants), .P0000 (preference), etc.
_CSE_SUFFIX_RE = re.compile(r"^([A-Z0-9&-]+)\.([A-Z]\d{4})$")
_VALID_SYMBOL_RE = re.compile(r"^[A-Z0-9.\-^&/]+$")

# Common aliases -> canonical symbol (extend as needed or load from cse_symbols.json)
SYMBOL_ALIASES: dict[str, str] = {
    "ALL SHARE": "ASPI",
    "ALLSHARE": "ASPI",
    "S&P SL20": "SPSL20",
    "S&PSL20": "SPSL20",
    "SNP": "SPSL20",
    "JKH": "JKH.N0000",
    "COMB": "COMB.N0000",
    "SAMP": "SAMP.N0000",
    "HNB": "HNB.N0000",
    "DIAL": "DIAL.N0000",
    "LOLC": "LOLC.N0000",
    "CTC": "CTC.N0000",
    "MELSTACORP": "MELS.N0000",
}

CSE_INDEX_SYMBOLS: frozenset[str] = frozenset({"ASPI", "SPSL20"})
CSE_EXCHANGE_ALIASES: frozenset[str] = frozenset({"CSE", "CSELK", "CM", "COLOMBO"})


@dataclass(frozen=True)
class NormalizedSymbol:
    """Canonical representation of a market symbol used for routing and DB lookups."""

    symbol: str          # Canonical unique key: e.g. "COMB.N0000", "COMB.X0000", "ASPI", "AAPL"
    ticker: str          # Base ticker: e.g. "COMB", "ASPI", "AAPL"
    exchange: str        # "CSE" or global exchange (e.g. "GLOBAL", "NASDAQ", "NYSE")
    is_cse: bool         # True -> route silently to CSE primary/backup; False -> Twelve Data


def normalize_symbol(raw_symbol: str, exchange_hint: str | None = None) -> NormalizedSymbol:
    """
    Normalize a raw symbol string into MarketLens canonical format.

    Examples:
        " comb.n0000 "       -> NormalizedSymbol("COMB.N0000", "COMB", "CSE", True)
        "CSELK:COMB.X0000"   -> NormalizedSymbol("COMB.X0000", "COMB", "CSE", True)
        "COMB.CM"            -> NormalizedSymbol("COMB.N0000", "COMB", "CSE", True)
        "jkh"                -> NormalizedSymbol("JKH.N0000", "JKH", "CSE", True)
        "NASDAQ:aapl"        -> NormalizedSymbol("AAPL", "AAPL", "NASDAQ", False)
        "msft"               -> NormalizedSymbol("MSFT", "MSFT", "GLOBAL", False)
    """
    if not raw_symbol or not raw_symbol.strip():
        raise ValueError("Symbol must be a non-empty string.")

    cleaned = raw_symbol.strip().upper()
    detected_exchange = exchange_hint.strip().upper() if exchange_hint else None

    # 1. Resolve explicit aliases first (handles spaced names like "S&P SL20")
    if cleaned in SYMBOL_ALIASES:
        cleaned = SYMBOL_ALIASES[cleaned]

    # 2. Extract exchange prefix/suffix if present (e.g. "CSELK:COMB.N0000" or "COMB.N0000:CSE")
    if ":" in cleaned:
        left, right = [part.strip() for part in cleaned.split(":", 1)]
        if left in CSE_EXCHANGE_ALIASES or (len(left) <= 10 and "." not in left and right):
            # Prefix format: "CSELK:COMB.N0000" or "NASDAQ:AAPL"
            if right in CSE_EXCHANGE_ALIASES:
                detected_exchange = right
                cleaned = left
            else:
                detected_exchange = left
                cleaned = right
        else:
            cleaned = left
            detected_exchange = right

    # Re-check aliases after stripping exchange prefix (e.g. "CSE:JKH" -> "JKH.N0000")
    if cleaned in SYMBOL_ALIASES:
        cleaned = SYMBOL_ALIASES[cleaned]

    # 3. Convert Yahoo Finance ".CM" Colombo suffix to CSE voting ".N0000"
    if cleaned.endswith(".CM"):
        base = cleaned[:-3]
        cleaned = f"{base}.N0000"
        detected_exchange = "CSE"

    if not _VALID_SYMBOL_RE.match(cleaned):
        raise ValueError(f"Invalid symbol format: {raw_symbol!r}")

    # 4. Detect CSE indices (ASPI, SPSL20)
    if cleaned in CSE_INDEX_SYMBOLS:
        return NormalizedSymbol(symbol=cleaned, ticker=cleaned, exchange="CSE", is_cse=True)

    # 5. Detect CSE share-class suffix (.N0000, .X0000, etc.)
    cse_match = _CSE_SUFFIX_RE.match(cleaned)
    if cse_match:
        base_ticker = cse_match.group(1)
        return NormalizedSymbol(
            symbol=cleaned,
            ticker=base_ticker,
            exchange="CSE",
            is_cse=True,
        )

    # 6. Explicit CSE exchange hint on a bare base ticker (e.g. normalize_symbol("TKYO", "CSE"))
    if detected_exchange in CSE_EXCHANGE_ALIASES:
        return NormalizedSymbol(
            symbol=f"{cleaned}.N0000",
            ticker=cleaned,
            exchange="CSE",
            is_cse=True,
        )

    # 7. Default: global symbol (routed to Twelve Data)
    exchange = detected_exchange or "GLOBAL"
    return NormalizedSymbol(
        symbol=cleaned,
        ticker=cleaned,
        exchange=exchange,
        is_cse=False,
    )