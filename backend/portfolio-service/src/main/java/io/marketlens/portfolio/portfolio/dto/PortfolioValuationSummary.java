package io.marketlens.portfolio.portfolio.dto;

import java.math.BigDecimal;

/**
 * Aggregated valuation summary across all holdings in a portfolio.
 */
public record PortfolioValuationSummary(
    BigDecimal totalInvestment,
    BigDecimal currentValue,
    BigDecimal unrealizedGainLoss,
    BigDecimal returnPercent,
    int holdingsCount,
    boolean priceStale
) {}
