package io.marketlens.portfolio.watchlist.dto;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Size;

/**
 * Request payload for creating a new analyst watchlist.
 */
public record CreateWatchlistRequest(
    @NotBlank(message = "Watchlist name is required")
    @Size(max = 100, message = "Watchlist name must be at most 100 characters")
    String name
) {}
