package io.marketlens.portfolio.watchlist.dto;

import java.util.UUID;

/**
 * Confirmation payload returned when a watchlist is deleted.
 */
public record DeleteWatchlistResponse(
    UUID id,
    String name,
    int deletedItemsCount,
    boolean deleted
) {}
