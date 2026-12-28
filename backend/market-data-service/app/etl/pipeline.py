from datetime import date, datetime
from pathlib import Path

from app.etl.extractor import ApiExtractor, FileExtractor
from app.etl.loader import MarketDataLoader
from app.etl.schemas import RawPriceRecord, RejectedRecord, SyncSummary
from app.etl.transformer import MarketDataTransformer
from app.etl.validator import MarketDataValidator
from app.providers.router import MarketDataRouter
from app.repositories.instrument_repo import InstrumentRepository
from app.repositories.price_repo import HistoricalPriceRepository
from app.repositories.sync_repo import SyncRepository


class MarketDataPipeline:
    """
    Orchestrates the 5 separable ETL stages:
      Extract -> Transform -> Normalize -> Validate -> Load
    and records every run in market_sync_records via SyncRepository.
    """

    def __init__(
        self,
        *,
        instrument_repo: InstrumentRepository,
        price_repo: HistoricalPriceRepository,
        sync_repo: SyncRepository,
        router: MarketDataRouter | None = None,
        transformer: MarketDataTransformer | None = None,
        loader: MarketDataLoader | None = None,
        now_utc: datetime | None = None,
    ) -> None:
        self._instrument_repo = instrument_repo
        self._price_repo = price_repo
        self._sync_repo = sync_repo
        self._router = router
        self._transformer = transformer or MarketDataTransformer()
        self._loader = loader or MarketDataLoader(instrument_repo, price_repo)
        self._file_extractor = FileExtractor()
        self._now_utc = now_utc

    def run_records(
        self,
        raw_records: list[RawPriceRecord],
        *,
        source_code: str,
        enforce_known_symbols: bool = True,
    ) -> tuple[SyncSummary, list[RejectedRecord]]:
        """
        Execute Transform -> Normalize -> Validate -> Load on any list of RawPriceRecord
        (works identically for API responses, local CSE archives, or CSV/JSON uploads).
        """
        sync_row = self._sync_repo.create_sync(source_code=source_code)
        fetched = len(raw_records)

        try:
            # Stage 2 & 3: Transform & Normalize
            normalized, transform_rejected = self._transformer.transform_batch(raw_records)

            # Stage 4: Validate
            known_symbols = (
                {inst.symbol.upper() for inst in self._instrument_repo.list_active()}
                if enforce_known_symbols
                else None
            )
            validator = MarketDataValidator(known_symbols=known_symbols, now_utc=self._now_utc)
            valid, validate_rejected = validator.validate_batch(normalized)

            all_rejected: list[RejectedRecord] = [*transform_rejected, *validate_rejected]
            self._loader.log_rejections(all_rejected)

            # Stage 5: Load (idempotent upsert)
            loaded, load_rejected = self._loader.load(valid)
            all_rejected.extend(load_rejected)

            # Determine sync status (detect CSE failover if backup served the batch)
            used_backup = any(r.provider_code == "cse_backup" for r in raw_records)
            if used_backup:
                status = "FAILOVER"
            elif all_rejected and loaded > 0:
                status = "PARTIAL"
            elif all_rejected and loaded == 0 and fetched > 0:
                status = "FAILED"
            else:
                status = "SUCCESS"

            self._sync_repo.finish_sync(
                sync_id=sync_row.id,
                status=status,
                fetched=fetched,
                loaded=loaded,
                rejected=len(all_rejected),
                error_message=(
                    f"{len(all_rejected)} record(s) rejected during ETL"
                    if all_rejected
                    else None
                ),
            )

            summary = SyncSummary(
                source_code=source_code,
                status=status,
                records_fetched=fetched,
                records_loaded=loaded,
                records_rejected=len(all_rejected),
                error_message=(
                    f"{len(all_rejected)} record(s) rejected during ETL"
                    if all_rejected
                    else None
                ),
            )
            return summary, all_rejected

        except Exception as exc:
            self._sync_repo.finish_sync(
                sync_id=sync_row.id,
                status="FAILED",
                fetched=fetched,
                loaded=0,
                rejected=0,
                error_message=str(exc),
            )
            raise

    def run_api_sync(
        self,
        symbols: list[str] | None = None,
        *,
        mode: str = "quotes",
        start: date | None = None,
        end: date | None = None,
        interval: str = "1d",
        exchange_hint: str | None = None,
    ) -> tuple[SyncSummary, list[RejectedRecord]]:
        """Extract from MarketDataRouter (API Stream A) and run full ETL."""
        if self._router is None:
            raise ValueError("MarketDataRouter is required for run_api_sync()")

        extractor = ApiExtractor(self._router)
        if mode == "history":
            if not symbols:
                raise ValueError("symbols list is required when mode='history'")
            raw_records = extractor.extract_historical_bars(
                symbols, start=start, end=end, interval=interval, exchange_hint=exchange_hint
            )
        else:
            raw_records = extractor.extract_quotes(symbols, exchange_hint=exchange_hint)

        # Pick operational source_code for market_sync_records audit trail
        if raw_records:
            source_code = raw_records[0].provider_code
        elif self._router.failover_active:
            source_code = "cse_backup"
        else:
            source_code = "cse_primary"

        return self.run_records(raw_records, source_code=source_code)

    def run_file_sync(
        self,
        file_path: Path,
        *,
        source: str = "cse",
        provider_code: str = "csv_upload",
        interval: str = "1d",
        exchange_hint: str | None = "CSE",
    ) -> tuple[SyncSummary, list[RejectedRecord]]:
        """Extract from a local CSV/XLS/XLSX/ZIP file (Stream B) and run full ETL."""
        raw_records = self._file_extractor.extract_file(
            file_path,
            source=source,
            provider_code=provider_code,
            interval=interval,
            exchange_hint=exchange_hint,
        )
        return self.run_records(raw_records, source_code=provider_code)
