package io.marketlens.portfolio.watchlist.dto;

import io.marketlens.portfolio.watchlist.domain.Watchlist;
import java.time.Instant;
import java.util.List;
import java.util.UUID;

/**
 * Watchlist view containing metadata and price-enriched tracked symbols.
 */
public record WatchlistResponse(
    UUID id,
    String name,
    int itemsCount,
    List<WatchlistItemResponse> items,
    Instant createdAt,
    Instant updatedAt
) {
    public static WatchlistResponse from(Watchlist watchlist, List<WatchlistItemResponse> items) {
        List<WatchlistItemResponse> safeItems = items == null ? List.of() : List.copyOf(items);
        return new WatchlistResponse(
            watchlist.getId(),
            watchlist.getName(),
            safeItems.size(),
            safeItems,
            watchlist.getCreatedAt(),
            watchlist.getUpdatedAt()
        );
    }
}
