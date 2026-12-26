package io.marketlens.portfolio.portfolio.dto;

import jakarta.validation.Valid;
import jakarta.validation.constraints.NotEmpty;
import jakarta.validation.constraints.Size;
import java.util.List;

/**
 * Request payload for atomically adding multiple existing holdings in one database transaction.
 */
public record BatchCreateHoldingsRequest(
    @NotEmpty(message = "At least one holding is required")
    @Size(max = 100, message = "Cannot add more than 100 holdings in a single batch")
    List<@Valid CreateHoldingRequest> holdings
) {}
