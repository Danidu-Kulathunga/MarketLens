package io.marketlens.portfolio.portfolio.service;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

import io.marketlens.portfolio.client.MarketPriceClient;
import io.marketlens.portfolio.client.MarketQuote;
import io.marketlens.portfolio.common.exception.ApiException;
import io.marketlens.portfolio.portfolio.domain.Portfolio;
import io.marketlens.portfolio.portfolio.domain.PortfolioHolding;
import io.marketlens.portfolio.portfolio.dto.CreateHoldingRequest;
import io.marketlens.portfolio.portfolio.dto.DeleteHoldingResponse;
import io.marketlens.portfolio.portfolio.dto.HoldingResponse;
import io.marketlens.portfolio.portfolio.dto.UpdateHoldingRequest;
import io.marketlens.portfolio.portfolio.repository.PortfolioHoldingRepository;
import java.math.BigDecimal;
import java.time.Instant;
import java.time.LocalDate;
import java.util.Optional;
import java.util.UUID;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;
import org.springframework.http.HttpStatus;
import org.springframework.test.util.ReflectionTestUtils;

@ExtendWith(MockitoExtension.class)
class HoldingServiceTest {

    @Mock
    private PortfolioService portfolioService;

    @Mock
    private PortfolioHoldingRepository holdingRepository;

    @Mock
    private MarketPriceClient marketPriceClient;

    private HoldingService holdingService;

    @BeforeEach
    void setUp() {
        holdingService = new HoldingService(
            portfolioService,
            holdingRepository,
            marketPriceClient,
            new HoldingValuationCalculator()
        );
    }

    @Test
    void addHoldingRejectsUnknownSymbolWithInvalidSymbolCode() {
        UUID userId = UUID.randomUUID();
        UUID portfolioId = UUID.randomUUID();
        Portfolio portfolio = buildPortfolio(portfolioId, userId);

        when(portfolioService.requireOwnedPortfolio(userId, portfolioId)).thenReturn(portfolio);
        when(marketPriceClient.getQuote("FAKE999")).thenReturn(Optional.empty());

        CreateHoldingRequest request = new CreateHoldingRequest(
            "fake999",
            new BigDecimal("10"),
            new BigDecimal("50"),
            LocalDate.of(2026, 5, 1),
            null
        );

        assertThatThrownBy(() -> holdingService.addHolding(userId, portfolioId, request))
            .isInstanceOf(ApiException.class)
            .satisfies(ex -> {
                ApiException apiEx = (ApiException) ex;
                assertThat(apiEx.getStatus()).isEqualTo(HttpStatus.BAD_REQUEST);
                assertThat(apiEx.getCode()).isEqualTo("INVALID_SYMBOL");
            });
    }

    @Test
    void addHoldingPersistsAndCalculatesValuation() {
        UUID userId = UUID.randomUUID();
        UUID portfolioId = UUID.randomUUID();
        Portfolio portfolio = buildPortfolio(portfolioId, userId);
        MarketQuote aapl = new MarketQuote(
            null, "AAPL", "Apple Inc.", new BigDecimal("224.2300"),
            BigDecimal.ONE, BigDecimal.ONE, Instant.now(), false
        );

        when(portfolioService.requireOwnedPortfolio(userId, portfolioId)).thenReturn(portfolio);
        when(marketPriceClient.getQuote("AAPL")).thenReturn(Optional.of(aapl));
        when(holdingRepository.saveAndFlush(any(PortfolioHolding.class))).thenAnswer(inv -> {
            PortfolioHolding h = inv.getArgument(0);
            ReflectionTestUtils.setField(h, "id", UUID.randomUUID());
            return h;
        });

        HoldingResponse response = holdingService.addHolding(
            userId,
            portfolioId,
            new CreateHoldingRequest(
                " aapl ",
                new BigDecimal("10"),
                new BigDecimal("200.00"),
                LocalDate.of(2026, 6, 1),
                "  Core position  "
            )
        );

        assertThat(response.symbol()).isEqualTo("AAPL");
        assertThat(response.notes()).isEqualTo("Core position");
        assertThat(response.marketValue()).isEqualByComparingTo("2242.3000");
        assertThat(response.gainLoss()).isEqualByComparingTo("242.3000");
        assertThat(response.returnPercent()).isEqualByComparingTo("12.12");
    }

    @Test
    void updateHoldingReturnsNotFoundWhenHoldingMissingInPortfolio() {
        UUID userId = UUID.randomUUID();
        UUID portfolioId = UUID.randomUUID();
        UUID holdingId = UUID.randomUUID();

        when(portfolioService.requireOwnedPortfolio(userId, portfolioId)).thenReturn(buildPortfolio(portfolioId, userId));
        when(holdingRepository.findByIdAndPortfolioId(holdingId, portfolioId)).thenReturn(Optional.empty());

        UpdateHoldingRequest req = new UpdateHoldingRequest(
            null,
            new BigDecimal("5"),
            new BigDecimal("100"),
            LocalDate.of(2026, 5, 1),
            null
        );

        assertThatThrownBy(() -> holdingService.updateHolding(userId, portfolioId, holdingId, req))
            .isInstanceOf(ApiException.class)
            .satisfies(ex -> assertThat(((ApiException) ex).getStatus()).isEqualTo(HttpStatus.NOT_FOUND));
    }

    @Test
    void deleteHoldingRemovesOwnedHolding() {
        UUID userId = UUID.randomUUID();
        UUID portfolioId = UUID.randomUUID();
        UUID holdingId = UUID.randomUUID();
        Portfolio portfolio = buildPortfolio(portfolioId, userId);
        PortfolioHolding holding = new PortfolioHolding(
            portfolio, null, "AAPL", BigDecimal.TEN, BigDecimal.valueOf(150), LocalDate.of(2026, 4, 1), null
        );
        ReflectionTestUtils.setField(holding, "id", holdingId);

        when(portfolioService.requireOwnedPortfolio(userId, portfolioId)).thenReturn(portfolio);
        when(holdingRepository.findByIdAndPortfolioId(holdingId, portfolioId)).thenReturn(Optional.of(holding));

        DeleteHoldingResponse deleted = holdingService.deleteHolding(userId, portfolioId, holdingId);

        assertThat(deleted.deleted()).isTrue();
        assertThat(deleted.symbol()).isEqualTo("AAPL");
        verify(holdingRepository).delete(holding);
        verify(holdingRepository).flush();
    }

    private Portfolio buildPortfolio(UUID portfolioId, UUID userId) {
        Portfolio p = new Portfolio(userId, "Main", null, "USD");
        ReflectionTestUtils.setField(p, "id", portfolioId);
        return p;
    }
}
