package io.marketlens.portfolio.watchlist.dto;

import io.marketlens.portfolio.client.MarketQuote;
import io.marketlens.portfolio.watchlist.domain.WatchlistItem;
import java.math.BigDecimal;
import java.time.Instant;
import java.util.UUID;

/**
 * Enriched watchlist item view including latest price, daily change, and % change from M1.
 */
public record WatchlistItemResponse(
    UUID id,
    UUID instrumentId,
    String symbol,
    String companyName,
    String notes,
    BigDecimal currentPrice,
    BigDecimal change,
    BigDecimal changePercent,
    boolean priceStale,
    Instant addedAt
) {
    public static WatchlistItemResponse from(WatchlistItem item, MarketQuote quote) {
        if (quote != null) {
            return new WatchlistItemResponse(
                item.getId(),
                item.getInstrumentId(),
                item.getSymbol(),
                quote.companyName() != null ? quote.companyName() : item.getSymbol(),
                item.getNotes(),
                quote.price(),
                quote.change(),
                quote.changePercent(),
                quote.stale(),
                item.getAddedAt()
            );
        }
        return new WatchlistItemResponse(
            item.getId(),
            item.getInstrumentId(),
            item.getSymbol(),
            item.getSymbol(),
            item.getNotes(),
            null,
            null,
            null,
            true,
            item.getAddedAt()
        );
    }
}
