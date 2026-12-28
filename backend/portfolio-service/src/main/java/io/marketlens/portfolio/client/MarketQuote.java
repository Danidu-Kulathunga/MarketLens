package io.marketlens.portfolio.client;

import java.math.BigDecimal;
import java.time.Instant;
import java.util.UUID;

/**
 * Normalized market quote returned by Member 1's Market Data Service (or local seed stub).
 */
public record MarketQuote(
    UUID instrumentId,
    String symbol,
    String companyName,
    BigDecimal price,
    BigDecimal change,
    BigDecimal changePercent,
    Instant timestamp,
    boolean stale
) {}
