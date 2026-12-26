package io.marketlens.portfolio.portfolio.dto;

import java.util.List;
import java.util.UUID;

/**
 * Combined portfolio summary and holdings list matching docs/api/PORTFOLIO_CONTRACT.md section 4.1.
 */
public record PortfolioHoldingsResponse(
    UUID portfolioId,
    String portfolioName,
    String currency,
    PortfolioValuationSummary summary,
    List<HoldingResponse> holdings
) {}
