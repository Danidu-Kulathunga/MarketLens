package io.marketlens.portfolio.portfolio.dto;

import java.math.BigDecimal;
import java.time.Instant;
import java.time.LocalDate;
import java.util.UUID;

/**
 * Enriched holding view including live price, market value, cost basis, gain/loss, and % return.
 */
public record HoldingResponse(
    UUID id,
    UUID portfolioId,
    UUID instrumentId,
    String symbol,
    String companyName,
    BigDecimal quantity,
    BigDecimal avgPurchasePrice,
    LocalDate purchaseDate,
    String notes,
    BigDecimal currentPrice,
    BigDecimal marketValue,
    BigDecimal totalCost,
    BigDecimal gainLoss,
    BigDecimal returnPercent,
    boolean priceStale,
    Instant createdAt,
    Instant updatedAt
) {}
