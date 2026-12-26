package io.marketlens.portfolio.portfolio.dto;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Pattern;
import jakarta.validation.constraints.Size;

/**
 * Request payload for renaming or updating metadata on an existing portfolio.
 */
public record UpdatePortfolioRequest(
    @NotBlank(message = "Portfolio name is required")
    @Size(max = 100, message = "Portfolio name must be at most 100 characters")
    String name,

    @Size(max = 500, message = "Description must be at most 500 characters")
    String description,

    @Pattern(regexp = "^[A-Za-z]{3,10}$", message = "Currency must be a valid alphabetic code (e.g. USD, LKR)")
    String currency
) {}
