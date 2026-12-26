package io.marketlens.portfolio.portfolio.service;

import io.marketlens.portfolio.client.MarketQuote;
import io.marketlens.portfolio.portfolio.domain.PortfolioHolding;
import io.marketlens.portfolio.portfolio.dto.HoldingResponse;
import io.marketlens.portfolio.portfolio.dto.PortfolioValuationSummary;
import java.math.BigDecimal;
import java.math.RoundingMode;
import java.util.List;
import org.springframework.stereotype.Component;

/**
 * Pure backend domain logic for calculating holding and portfolio valuation metrics:
 * market value, total cost basis, unrealized gain/loss, and percentage return.
 */
@Component
public class HoldingValuationCalculator {

    private static final BigDecimal ONE_HUNDRED = BigDecimal.valueOf(100);
    private static final int PRICE_SCALE = 4;
    private static final int SUMMARY_SCALE = 2;
    private static final int PERCENT_SCALE = 2;

    public HoldingResponse evaluate(PortfolioHolding holding, MarketQuote quote) {
        BigDecimal quantity = holding.getQuantity();
        BigDecimal avgCost = holding.getAvgPurchasePrice().setScale(PRICE_SCALE, RoundingMode.HALF_UP);
        BigDecimal totalCost = quantity.multiply(avgCost).setScale(PRICE_SCALE, RoundingMode.HALF_UP);

        BigDecimal currentPrice;
        boolean priceStale;
        String companyName;

        if (quote != null && quote.price() != null) {
            currentPrice = quote.price().setScale(PRICE_SCALE, RoundingMode.HALF_UP);
            priceStale = quote.stale();
            companyName = quote.companyName() != null ? quote.companyName() : holding.getSymbol();
        } else {
            currentPrice = avgCost;
            priceStale = true;
            companyName = holding.getSymbol();
        }

        BigDecimal marketValue = quantity.multiply(currentPrice).setScale(PRICE_SCALE, RoundingMode.HALF_UP);
        BigDecimal gainLoss = marketValue.subtract(totalCost).setScale(PRICE_SCALE, RoundingMode.HALF_UP);
        BigDecimal returnPercent = computeReturnPercent(gainLoss, totalCost);

        return new HoldingResponse(
            holding.getId(),
            holding.getPortfolio().getId(),
            holding.getInstrumentId(),
            holding.getSymbol(),
            companyName,
            quantity,
            avgCost,
            holding.getPurchaseDate(),
            holding.getNotes(),
            currentPrice,
            marketValue,
            totalCost,
            gainLoss,
            returnPercent,
            priceStale,
            holding.getCreatedAt(),
            holding.getUpdatedAt()
        );
    }

    public PortfolioValuationSummary summarize(List<HoldingResponse> holdings) {
        if (holdings == null || holdings.isEmpty()) {
            BigDecimal zero = BigDecimal.ZERO.setScale(SUMMARY_SCALE, RoundingMode.HALF_UP);
            return new PortfolioValuationSummary(zero, zero, zero, zero, 0, false);
        }

        BigDecimal rawTotalCost = BigDecimal.ZERO;
        BigDecimal rawMarketValue = BigDecimal.ZERO;
        boolean anyStale = false;

        for (HoldingResponse item : holdings) {
            rawTotalCost = rawTotalCost.add(item.totalCost());
            rawMarketValue = rawMarketValue.add(item.marketValue());
            if (item.priceStale()) {
                anyStale = true;
            }
        }

        BigDecimal rawGainLoss = rawMarketValue.subtract(rawTotalCost);
        BigDecimal returnPercent = computeReturnPercent(rawGainLoss, rawTotalCost);

        return new PortfolioValuationSummary(
            rawTotalCost.setScale(SUMMARY_SCALE, RoundingMode.HALF_UP),
            rawMarketValue.setScale(SUMMARY_SCALE, RoundingMode.HALF_UP),
            rawGainLoss.setScale(SUMMARY_SCALE, RoundingMode.HALF_UP),
            returnPercent,
            holdings.size(),
            anyStale
        );
    }

    private BigDecimal computeReturnPercent(BigDecimal gainLoss, BigDecimal totalCost) {
        if (totalCost.compareTo(BigDecimal.ZERO) == 0) {
            return BigDecimal.ZERO.setScale(PERCENT_SCALE, RoundingMode.HALF_UP);
        }
        return gainLoss
            .multiply(ONE_HUNDRED)
            .divide(totalCost, PERCENT_SCALE, RoundingMode.HALF_UP);
    }
}
