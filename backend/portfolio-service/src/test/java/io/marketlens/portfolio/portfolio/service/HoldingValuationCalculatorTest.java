package io.marketlens.portfolio.portfolio.service;

import static org.assertj.core.api.Assertions.assertThat;

import io.marketlens.portfolio.client.MarketQuote;
import io.marketlens.portfolio.portfolio.domain.Portfolio;
import io.marketlens.portfolio.portfolio.domain.PortfolioHolding;
import io.marketlens.portfolio.portfolio.dto.HoldingResponse;
import io.marketlens.portfolio.portfolio.dto.PortfolioValuationSummary;
import java.math.BigDecimal;
import java.time.Instant;
import java.time.LocalDate;
import java.util.List;
import java.util.UUID;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.test.util.ReflectionTestUtils;

class HoldingValuationCalculatorTest {

    private HoldingValuationCalculator calculator;
    private Portfolio portfolio;

    @BeforeEach
    void setUp() {
        calculator = new HoldingValuationCalculator();
        portfolio = new Portfolio(UUID.randomUUID(), "Core", null, "USD");
        ReflectionTestUtils.setField(portfolio, "id", UUID.randomUUID());
    }

    @Test
    void calculatesPositiveGainAndReturnPercentAccurately() {
        PortfolioHolding holding = buildHolding("AAPL", "100.000000", "185.0000");
        MarketQuote quote = quote("AAPL", "Apple Inc.", "224.2300", false);

        HoldingResponse result = calculator.evaluate(holding, quote);

        assertThat(result.currentPrice()).isEqualByComparingTo("224.2300");
        assertThat(result.totalCost()).isEqualByComparingTo("18500.0000");
        assertThat(result.marketValue()).isEqualByComparingTo("22423.0000");
        assertThat(result.gainLoss()).isEqualByComparingTo("3923.0000");
        assertThat(result.returnPercent()).isEqualByComparingTo("21.21");
        assertThat(result.priceStale()).isFalse();
    }

    @Test
    void calculatesLossWithFractionalShares() {
        PortfolioHolding holding = buildHolding("NVDA", "2.500000", "150.0000");
        MarketQuote quote = quote("NVDA", "NVIDIA Corporation", "120.0000", false);

        HoldingResponse result = calculator.evaluate(holding, quote);

        assertThat(result.totalCost()).isEqualByComparingTo("375.0000");
        assertThat(result.marketValue()).isEqualByComparingTo("300.0000");
        assertThat(result.gainLoss()).isEqualByComparingTo("-75.0000");
        assertThat(result.returnPercent()).isEqualByComparingTo("-20.00");
    }

    @Test
    void handlesZeroCostBasisWithoutDivisionByZero() {
        PortfolioHolding giftedShares = buildHolding("MSFT", "10.000000", "0.0000");
        MarketQuote quote = quote("MSFT", "Microsoft Corporation", "428.5000", false);

        HoldingResponse result = calculator.evaluate(giftedShares, quote);

        assertThat(result.totalCost()).isEqualByComparingTo("0.0000");
        assertThat(result.marketValue()).isEqualByComparingTo("4285.0000");
        assertThat(result.gainLoss()).isEqualByComparingTo("4285.0000");
        assertThat(result.returnPercent()).isEqualByComparingTo("0.00");
    }

    @Test
    void fallsBackToPurchasePriceAndMarksStaleWhenQuoteMissing() {
        PortfolioHolding holding = buildHolding("JKH.N0000", "50.000000", "190.0000");

        HoldingResponse result = calculator.evaluate(holding, null);

        assertThat(result.currentPrice()).isEqualByComparingTo("190.0000");
        assertThat(result.gainLoss()).isEqualByComparingTo("0.0000");
        assertThat(result.returnPercent()).isEqualByComparingTo("0.00");
        assertThat(result.priceStale()).isTrue();
    }

    @Test
    void summarizesMultipleHoldingsAndPropagatesStaleFlag() {
        HoldingResponse first = calculator.evaluate(
            buildHolding("AAPL", "10.000000", "100.0000"),
            quote("AAPL", "Apple Inc.", "150.0000", false)
        );
        HoldingResponse second = calculator.evaluate(
            buildHolding("MSFT", "5.000000", "200.0000"),
            quote("MSFT", "Microsoft Corporation", "180.0000", true)
        );

        PortfolioValuationSummary summary = calculator.summarize(List.of(first, second));

        // Total cost = 1000 + 1000 = 2000; Market value = 1500 + 900 = 2400; Gain = +400 (+20.00%)
        assertThat(summary.totalInvestment()).isEqualByComparingTo("2000.00");
        assertThat(summary.currentValue()).isEqualByComparingTo("2400.00");
        assertThat(summary.unrealizedGainLoss()).isEqualByComparingTo("400.00");
        assertThat(summary.returnPercent()).isEqualByComparingTo("20.00");
        assertThat(summary.holdingsCount()).isEqualTo(2);
        assertThat(summary.priceStale()).isTrue();
    }

    @Test
    void summarizesEmptyPortfolioWithZeros() {
        PortfolioValuationSummary summary = calculator.summarize(List.of());

        assertThat(summary.totalInvestment()).isEqualByComparingTo("0.00");
        assertThat(summary.currentValue()).isEqualByComparingTo("0.00");
        assertThat(summary.unrealizedGainLoss()).isEqualByComparingTo("0.00");
        assertThat(summary.returnPercent()).isEqualByComparingTo("0.00");
        assertThat(summary.holdingsCount()).isZero();
        assertThat(summary.priceStale()).isFalse();
    }

    private PortfolioHolding buildHolding(String symbol, String qty, String avgPrice) {
        PortfolioHolding h = new PortfolioHolding(
            portfolio,
            null,
            symbol,
            new BigDecimal(qty),
            new BigDecimal(avgPrice),
            LocalDate.of(2026, 5, 10),
            null
        );
        ReflectionTestUtils.setField(h, "id", UUID.randomUUID());
        return h;
    }

    private MarketQuote quote(String symbol, String name, String price, boolean stale) {
        return new MarketQuote(
            null,
            symbol,
            name,
            new BigDecimal(price),
            BigDecimal.ZERO,
            BigDecimal.ZERO,
            Instant.now(),
            stale
        );
    }
}
