package io.marketlens.portfolio.watchlist.dto;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Size;

/**
 * Request payload for adding an equity symbol to a watchlist.
 */
public record AddWatchlistItemRequest(
    @NotBlank(message = "Symbol is required")
    @Size(max = 32, message = "Symbol must be at most 32 characters")
    String symbol,

    @Size(max = 300, message = "Notes must be at most 300 characters")
    String notes
) {}
