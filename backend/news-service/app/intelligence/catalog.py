"""CSE company symbol catalog loader backed by bundled static JSON data."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
import json
from pathlib import Path
from typing import Optional

_CATALOG_PATH = Path(__file__).resolve().parent.parent / "data" / "cse_symbols.json"


@dataclass(frozen=True)
class CompanyEntry:
    base_symbol: str
    primary_symbol: str
    symbols: tuple[str, ...]
    name: str
    gics_sector_code: Optional[str]
    gics_sector_name: Optional[str]
    cse_sector_symbol: Optional[str]
    secondary_sectors: tuple[str, ...]
    operating_segments: tuple[str, ...]
    macro_sensitivities: tuple[str, ...]
    business_summary: Optional[str]


@lru_cache(maxsize=1)
def load_company_catalog() -> tuple[CompanyEntry, ...]:
    """Load and cache the canonical CSE listed company catalog from `cse_symbols.json`."""
    raw = json.loads(_CATALOG_PATH.read_text(encoding="utf-8"))
    companies_raw = raw.get("companies", []) if isinstance(raw, dict) else raw

    entries: list[CompanyEntry] = []
    for item in companies_raw:
        base_symbol = str(item.get("base_symbol") or "").strip().upper()
        primary_symbol = str(item.get("primary_symbol") or "").strip().upper()
        if not base_symbol or not primary_symbol:
            continue

        symbols = tuple(
            str(s).strip().upper()
            for s in (item.get("symbols") or ())
            if str(s).strip()
        ) or (primary_symbol,)

        entries.append(
            CompanyEntry(
                base_symbol=base_symbol,
                primary_symbol=primary_symbol,
                symbols=symbols,
                name=str(item.get("name") or "").strip(),
                gics_sector_code=(
                    str(item["gics_sector_code"]).strip()
                    if item.get("gics_sector_code") is not None
                    else None
                ),
                gics_sector_name=(
                    str(item["gics_sector_name"]).strip()
                    if item.get("gics_sector_name") is not None
                    else None
                ),
                cse_sector_symbol=(
                    str(item["cse_sector_symbol"]).strip()
                    if item.get("cse_sector_symbol") is not None
                    else None
                ),
                secondary_sectors=tuple(
                    str(s).strip()
                    for s in (item.get("secondary_sectors") or ())
                    if str(s).strip()
                ),
                operating_segments=tuple(
                    str(s).strip()
                    for s in (item.get("operating_segments") or ())
                    if str(s).strip()
                ),
                macro_sensitivities=tuple(
                    str(s).strip()
                    for s in (item.get("macro_sensitivities") or ())
                    if str(s).strip()
                ),
                business_summary=(
                    str(item["business_summary"]).strip()
                    if item.get("business_summary") is not None
                    else None
                ),
            )
        )

    entries.sort(key=lambda entry: entry.base_symbol)
    return tuple(entries)


@lru_cache(maxsize=1)
def _build_symbol_lookup() -> dict[str, CompanyEntry]:
    lookup: dict[str, CompanyEntry] = {}
    for entry in load_company_catalog():
        lookup[entry.base_symbol] = entry
        lookup[entry.primary_symbol] = entry
        for sym in entry.symbols:
            lookup[sym] = entry
    return lookup


def get_companies_by_base() -> dict[str, CompanyEntry]:
    """Return a dict mapping uppercase CSE `base_symbol` to `CompanyEntry`."""
    return {entry.base_symbol: entry for entry in load_company_catalog()}


def get_company_by_symbol(symbol: str) -> Optional[CompanyEntry]:
    """Resolve a CSE symbol (`COMB`, `COMB.N0000`, `COMB.X0000`, case-insensitive) to a `CompanyEntry`."""
    cleaned = (symbol or "").strip().upper()
    if not cleaned:
        return None

    lookup = _build_symbol_lookup()
    direct = lookup.get(cleaned)
    if direct is not None:
        return direct

    if "." in cleaned:
        base = cleaned.split(".", 1)[0]
        return lookup.get(base)
    return None
