import csv
from datetime import date, datetime
import io
from pathlib import Path
from typing import Any, Iterable
import zipfile

import openpyxl
import xlrd

from app.etl.schemas import RawPriceRecord
from app.providers.router import MarketDataRouter


def _clean_header(value: Any) -> str:
    """Normalize messy spreadsheet header names by stripping spaces and uppercasing."""
    return " ".join(str(value or "").strip().upper().split())


def _is_header_row(cells: list[Any]) -> bool:
    """Detect the real column-header row inside CSE CSV/XLS/XLSX files."""
    normalized = {_clean_header(c) for c in cells if c is not None and str(c).strip()}
    has_symbol = any(h in normalized for h in ("COMPANY ID", "SYMBOL", "TICKER"))
    has_date = any(h in normalized for h in ("TRADING DATE", "DATE", "TIMESTAMP"))
    return has_symbol and has_date


def _pick(row_map: dict[str, Any], *candidates: str) -> Any:
    """Return the first matching column value from a normalized header->value map."""
    for name in candidates:
        if name in row_map and row_map[name] not in (None, ""):
            return row_map[name]
    return None


def _row_dict_to_raw_record(
    row_map: dict[str, Any],
    *,
    source: str,
    provider_code: str,
    interval: str,
    exchange_hint: str | None,
    origin_file: str | None,
    row_number: int | None,
) -> RawPriceRecord | None:
    """Convert a normalized column dictionary into a RawPriceRecord (or None if blank row)."""
    raw_symbol = _pick(row_map, "SYMBOL", "COMPANY ID", "TICKER", "SECURITY ID")
    timestamp = _pick(row_map, "TIMESTAMP", "TRADING DATE", "DATE")
    close_val = _pick(row_map, "CLOSE", "CLOSE PRICE (RS.)", "CLOSE PRICE", "PRICE")

    # Skip completely empty spacer/footer rows
    if raw_symbol is None and timestamp is None and close_val is None:
        return None

    return RawPriceRecord(
        raw_symbol=raw_symbol,
        main_type=_pick(row_map, "MAIN TYPE"),
        sub_type=_pick(row_map, "SUB TYPE"),
        exchange_hint=exchange_hint,
        timestamp=timestamp,
        interval=str(_pick(row_map, "INTERVAL") or interval),
        source=source,
        provider_code=provider_code,
        open=_pick(row_map, "OPEN", "OPEN PRICE (RS.)", "OPEN PRICE"),
        high=_pick(row_map, "HIGH", "PRICE HIGH (RS.)", "HIGH PRICE"),
        low=_pick(row_map, "LOW", "PRICE LOW (RS.)", "LOW PRICE"),
        close=close_val,
        volume=_pick(row_map, "VOLUME", "SHARE VOLUME (NO.)", "SHARE VOLUME", "TRADE VOLUME (NO.)"),
        turnover=_pick(row_map, "TURNOVER", "TURNOVER (RS.)"),
        origin_file=origin_file,
        row_number=row_number,
    )


class ApiExtractor:
    """
    Extract stage for Stream A (live/historical external APIs via MarketDataRouter).
    Converts CanonicalQuote / CanonicalPriceBar outputs into RawPriceRecord objects
    so they flow through the exact same Validate -> Transform -> Load pipeline as files.
    """

    def __init__(self, router: MarketDataRouter) -> None:
        self._router = router

    def extract_quotes(
        self,
        symbols: list[str] | None = None,
        *,
        exchange_hint: str | None = None,
    ) -> list[RawPriceRecord]:
        quotes = self._router.get_batch_quotes(symbols, exchange_hint=exchange_hint)
        records: list[RawPriceRecord] = []
        for q in quotes:
            records.append(
                RawPriceRecord(
                    raw_symbol=q.symbol,
                    exchange_hint=q.exchange,
                    timestamp=q.timestamp,
                    interval="1d",
                    source=q.source,
                    provider_code=q.provider_code,
                    open=q.open if q.open is not None else q.price,
                    high=q.high if q.high is not None else q.price,
                    low=q.low if q.low is not None else q.price,
                    close=q.price,
                    volume=q.volume,
                    turnover=q.turnover,
                )
            )
        return records

    def extract_historical_bars(
        self,
        symbols: list[str],
        *,
        start: date | None = None,
        end: date | None = None,
        interval: str = "1d",
        exchange_hint: str | None = None,
    ) -> list[RawPriceRecord]:
        records: list[RawPriceRecord] = []
        for sym in symbols:
            bars = self._router.get_historical_bars(
                sym, start=start, end=end, interval=interval, exchange_hint=exchange_hint
            )
            provider_code = (
                "cse_backup"
                if self._router.failover_active
                else ("cse_primary" if bars and bars[0].source == "cse" else "twelvedata")
            )
            for bar in bars:
                records.append(
                    RawPriceRecord(
                        raw_symbol=bar.symbol,
                        exchange_hint=exchange_hint,
                        timestamp=bar.timestamp,
                        interval=bar.interval,
                        source=bar.source,
                        provider_code=provider_code,
                        open=bar.open,
                        high=bar.high,
                        low=bar.low,
                        close=bar.close,
                        volume=bar.volume,
                        turnover=bar.turnover,
                    )
                )
        return records


class FileExtractor:
    """
    Extract stage for Stream B (local CSE archive CSV/XLS/XLSX/ZIP files and future
    Data Manager CSV/JSON uploads). Produces RawPriceRecord objects.
    """

    def extract_from_dicts(
        self,
        rows: Iterable[dict[str, Any]],
        *,
        source: str = "cse",
        provider_code: str = "csv_upload",
        interval: str = "1d",
        exchange_hint: str | None = "CSE",
        origin_file: str | None = None,
    ) -> list[RawPriceRecord]:
        records: list[RawPriceRecord] = []
        for idx, row in enumerate(rows, start=1):
            row_map = {_clean_header(k): v for k, v in row.items()}
            rec = _row_dict_to_raw_record(
                row_map,
                source=source,
                provider_code=provider_code,
                interval=interval,
                exchange_hint=exchange_hint,
                origin_file=origin_file,
                row_number=idx,
            )
            if rec is not None:
                records.append(rec)
        return records

    def extract_csv_bytes(
        self,
        raw_bytes: bytes,
        *,
        origin_file: str,
        source: str = "cse",
        provider_code: str = "csv_upload",
        interval: str = "1d",
        exchange_hint: str | None = "CSE",
    ) -> list[RawPriceRecord]:
        text = raw_bytes.decode("utf-8-sig", errors="replace")
        reader = csv.reader(io.StringIO(text))
        headers: list[str] | None = None
        records: list[RawPriceRecord] = []

        for row_num, cells in enumerate(reader, start=1):
            if headers is None:
                if _is_header_row(cells):
                    headers = [_clean_header(c) for c in cells]
                continue

            row_map = {
                headers[i]: cells[i]
                for i in range(min(len(headers), len(cells)))
                if headers[i]
            }
            rec = _row_dict_to_raw_record(
                row_map,
                source=source,
                provider_code=provider_code,
                interval=interval,
                exchange_hint=exchange_hint,
                origin_file=origin_file,
                row_number=row_num,
            )
            if rec is not None:
                records.append(rec)
        return records

    def extract_xls_bytes(
        self,
        raw_bytes: bytes,
        *,
        origin_file: str,
        source: str = "cse",
        provider_code: str = "csv_upload",
        interval: str = "1d",
        exchange_hint: str | None = "CSE",
    ) -> list[RawPriceRecord]:
        wb = xlrd.open_workbook(file_contents=raw_bytes)
        records: list[RawPriceRecord] = []

        for sheet in wb.sheets():
            headers: list[str] | None = None
            for r in range(sheet.nrows):
                cells = [sheet.cell_value(r, c) for c in range(sheet.ncols)]
                if headers is None:
                    if _is_header_row(cells):
                        headers = [_clean_header(c) for c in cells]
                    continue

                row_map: dict[str, Any] = {}
                for c in range(min(len(headers), sheet.ncols)):
                    if not headers[c]:
                        continue
                    cell = sheet.cell(r, c)
                    val = cell.value
                    # Convert legacy Excel numeric dates into Python datetime objects
                    if cell.ctype == xlrd.XL_CELL_DATE:
                        val = xlrd.xldate_as_datetime(val, wb.datemode)
                    row_map[headers[c]] = val

                rec = _row_dict_to_raw_record(
                    row_map,
                    source=source,
                    provider_code=provider_code,
                    interval=interval,
                    exchange_hint=exchange_hint,
                    origin_file=f"{origin_file}:{sheet.name}",
                    row_number=r + 1,
                )
                if rec is not None:
                    records.append(rec)
        return records

    def extract_xlsx_bytes(
        self,
        raw_bytes: bytes,
        *,
        origin_file: str,
        source: str = "cse",
        provider_code: str = "csv_upload",
        interval: str = "1d",
        exchange_hint: str | None = "CSE",
    ) -> list[RawPriceRecord]:
        wb = openpyxl.load_workbook(io.BytesIO(raw_bytes), read_only=True, data_only=True)
        records: list[RawPriceRecord] = []

        try:
            for ws in wb.worksheets:
                headers: list[str] | None = None
                for row_num, row_tuple in enumerate(ws.iter_rows(values_only=True), start=1):
                    cells = list(row_tuple)
                    if headers is None:
                        if _is_header_row(cells):
                            headers = [_clean_header(c) for c in cells]
                        continue

                    row_map = {
                        headers[i]: cells[i]
                        for i in range(min(len(headers), len(cells)))
                        if headers[i]
                    }
                    rec = _row_dict_to_raw_record(
                        row_map,
                        source=source,
                        provider_code=provider_code,
                        interval=interval,
                        exchange_hint=exchange_hint,
                        origin_file=f"{origin_file}:{ws.title}",
                        row_number=row_num,
                    )
                    if rec is not None:
                        records.append(rec)
        finally:
            wb.close()
        return records

    def extract_file(
        self,
        path: Path,
        *,
        source: str = "cse",
        provider_code: str = "csv_upload",
        interval: str = "1d",
        exchange_hint: str | None = "CSE",
    ) -> list[RawPriceRecord]:
        """Extract RawPriceRecord rows from a .csv, .xls, .xlsx, or .zip archive."""
        suffix = path.suffix.lower()
        if suffix == ".zip":
            all_records: list[RawPriceRecord] = []
            with zipfile.ZipFile(path) as zf:
                for member in sorted(zf.namelist()):
                    if member.endswith("/") or member.startswith("__MACOSX"):
                        continue
                    ext = Path(member).suffix.lower()
                    data = zf.read(member)
                    origin = f"{path.name}/{Path(member).name}"
                    if ext == ".csv":
                        all_records.extend(
                            self.extract_csv_bytes(data, origin_file=origin, source=source, provider_code=provider_code, interval=interval, exchange_hint=exchange_hint)
                        )
                    elif ext == ".xls":
                        all_records.extend(
                            self.extract_xls_bytes(data, origin_file=origin, source=source, provider_code=provider_code, interval=interval, exchange_hint=exchange_hint)
                        )
                    elif ext == ".xlsx":
                        all_records.extend(
                            self.extract_xlsx_bytes(data, origin_file=origin, source=source, provider_code=provider_code, interval=interval, exchange_hint=exchange_hint)
                        )
            return all_records

        raw_bytes = path.read_bytes()
        if suffix == ".csv":
            return self.extract_csv_bytes(raw_bytes, origin_file=path.name, source=source, provider_code=provider_code, interval=interval, exchange_hint=exchange_hint)
        if suffix == ".xls":
            return self.extract_xls_bytes(raw_bytes, origin_file=path.name, source=source, provider_code=provider_code, interval=interval, exchange_hint=exchange_hint)
        if suffix == ".xlsx":
            return self.extract_xlsx_bytes(raw_bytes, origin_file=path.name, source=source, provider_code=provider_code, interval=interval, exchange_hint=exchange_hint)

        raise ValueError(f"Unsupported file type: {path.suffix}")
