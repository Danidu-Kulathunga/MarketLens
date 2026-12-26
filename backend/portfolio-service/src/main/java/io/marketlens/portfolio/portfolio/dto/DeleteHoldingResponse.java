package io.marketlens.portfolio.portfolio.dto;

import java.util.UUID;

/**
 * Confirmation payload returned when a holding is removed from a portfolio.
 */
public record DeleteHoldingResponse(
    UUID id,
    UUID portfolioId,
    String symbol,
    boolean deleted
) {}
