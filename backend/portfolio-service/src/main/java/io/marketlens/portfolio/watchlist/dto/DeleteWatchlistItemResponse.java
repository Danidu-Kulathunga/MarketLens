package io.marketlens.portfolio.watchlist.dto;

import java.util.UUID;

/**
 * Confirmation payload returned when a symbol is removed from a watchlist.
 */
public record DeleteWatchlistItemResponse(
    UUID watchlistId,
    String symbol,
    boolean deleted
) {}
