package io.marketlens.portfolio.watchlist.dto;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Size;

/**
 * Request payload for renaming an existing watchlist.
 */
public record UpdateWatchlistRequest(
    @NotBlank(message = "Watchlist name is required")
    @Size(max = 100, message = "Watchlist name must be at most 100 characters")
    String name
) {}
