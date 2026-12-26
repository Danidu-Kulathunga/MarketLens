package io.marketlens.portfolio.portfolio.service;

import io.marketlens.portfolio.client.MarketPriceClient;
import io.marketlens.portfolio.client.MarketQuote;
import io.marketlens.portfolio.common.dto.ApiErrorDetail;
import io.marketlens.portfolio.common.exception.ApiException;
import io.marketlens.portfolio.portfolio.domain.Portfolio;
import io.marketlens.portfolio.portfolio.domain.PortfolioHolding;
import io.marketlens.portfolio.portfolio.dto.BatchCreateHoldingsRequest;
import io.marketlens.portfolio.portfolio.dto.CreateHoldingRequest;
import io.marketlens.portfolio.portfolio.dto.DeleteHoldingResponse;
import io.marketlens.portfolio.portfolio.dto.HoldingResponse;
import io.marketlens.portfolio.portfolio.dto.PortfolioHoldingsResponse;
import io.marketlens.portfolio.portfolio.dto.PortfolioValuationSummary;
import io.marketlens.portfolio.portfolio.dto.UpdateHoldingRequest;
import io.marketlens.portfolio.portfolio.repository.PortfolioHoldingRepository;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.UUID;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/**
 * Domain service for portfolio holdings CRUD, M1 instrument validation,
 * atomic multi-holding persistence, and real-time valuation enrichment.
 */
@Service
public class HoldingService {

    private final PortfolioService portfolioService;
    private final PortfolioHoldingRepository holdingRepository;
    private final MarketPriceClient marketPriceClient;
    private final HoldingValuationCalculator valuationCalculator;

    public HoldingService(
        PortfolioService portfolioService,
        PortfolioHoldingRepository holdingRepository,
        MarketPriceClient marketPriceClient,
        HoldingValuationCalculator valuationCalculator
    ) {
        this.portfolioService = portfolioService;
        this.holdingRepository = holdingRepository;
        this.marketPriceClient = marketPriceClient;
        this.valuationCalculator = valuationCalculator;
    }

    @Transactional(readOnly = true)
    public PortfolioHoldingsResponse listHoldings(UUID userId, UUID portfolioId) {
        Portfolio portfolio = portfolioService.requireOwnedPortfolio(userId, portfolioId);
        List<PortfolioHolding> entities = holdingRepository.findAllByPortfolioIdOrderByCreatedAtAsc(portfolioId);

        List<String> symbols = entities.stream().map(PortfolioHolding::getSymbol).distinct().toList();
        Map<String, MarketQuote> quotes = marketPriceClient.getQuotes(symbols);

        List<HoldingResponse> evaluated = entities.stream()
            .map(holding -> valuationCalculator.evaluate(holding, quotes.get(holding.getSymbol())))
            .toList();

        PortfolioValuationSummary summary = valuationCalculator.summarize(evaluated);
        return new PortfolioHoldingsResponse(
            portfolio.getId(),
            portfolio.getName(),
            portfolio.getCurrency(),
            summary,
            evaluated
        );
    }

    @Transactional
    public HoldingResponse addHolding(UUID userId, UUID portfolioId, CreateHoldingRequest request) {
        Portfolio portfolio = portfolioService.requireOwnedPortfolio(userId, portfolioId);
        return persistSingleHolding(portfolio, request);
    }

    /**
     * Atomically saves multiple existing holdings in one database transaction.
     * Any invalid symbol or constraint failure rolls back the entire batch.
     */
    @Transactional
    public List<HoldingResponse> addHoldingsBatch(
        UUID userId,
        UUID portfolioId,
        BatchCreateHoldingsRequest request
    ) {
        Portfolio portfolio = portfolioService.requireOwnedPortfolio(userId, portfolioId);
        List<HoldingResponse> results = new ArrayList<>(request.holdings().size());
        for (CreateHoldingRequest item : request.holdings()) {
            results.add(persistSingleHolding(portfolio, item));
        }
        return results;
    }

    @Transactional
    public HoldingResponse updateHolding(
        UUID userId,
        UUID portfolioId,
        UUID holdingId,
        UpdateHoldingRequest request
    ) {
        portfolioService.requireOwnedPortfolio(userId, portfolioId);
        PortfolioHolding holding = holdingRepository.findByIdAndPortfolioId(holdingId, portfolioId)
            .orElseThrow(() -> ApiException.notFound("Holding was not found in this portfolio."));

        String targetSymbol = (request.symbol() == null || request.symbol().isBlank())
            ? holding.getSymbol()
            : normalizeSymbol(request.symbol());

        MarketQuote quote = requireKnownInstrument(targetSymbol);

        holding.setSymbol(quote.symbol());
        holding.setInstrumentId(quote.instrumentId());
        holding.setQuantity(request.quantity());
        holding.setAvgPurchasePrice(request.avgPurchasePrice());
        holding.setPurchaseDate(request.purchaseDate());
        holding.setNotes(normalizeOptionalText(request.notes()));

        PortfolioHolding saved = holdingRepository.saveAndFlush(holding);
        return valuationCalculator.evaluate(saved, quote);
    }

    @Transactional
    public DeleteHoldingResponse deleteHolding(UUID userId, UUID portfolioId, UUID holdingId) {
        portfolioService.requireOwnedPortfolio(userId, portfolioId);
        PortfolioHolding holding = holdingRepository.findByIdAndPortfolioId(holdingId, portfolioId)
            .orElseThrow(() -> ApiException.notFound("Holding was not found in this portfolio."));

        String symbol = holding.getSymbol();
        holdingRepository.delete(holding);
        holdingRepository.flush();

        return new DeleteHoldingResponse(holdingId, portfolioId, symbol, true);
    }

    private HoldingResponse persistSingleHolding(Portfolio portfolio, CreateHoldingRequest request) {
        String normalizedSymbol = normalizeSymbol(request.symbol());
        MarketQuote quote = requireKnownInstrument(normalizedSymbol);

        PortfolioHolding entity = new PortfolioHolding(
            portfolio,
            quote.instrumentId(),
            quote.symbol(),
            request.quantity(),
            request.avgPurchasePrice(),
            request.purchaseDate(),
            normalizeOptionalText(request.notes())
        );

        PortfolioHolding saved = holdingRepository.saveAndFlush(entity);
        return valuationCalculator.evaluate(saved, quote);
    }

    private MarketQuote requireKnownInstrument(String symbol) {
        return marketPriceClient.getQuote(symbol)
            .orElseThrow(() -> ApiException.badRequest(
                "INVALID_SYMBOL",
                "Unknown ticker symbol '" + symbol + "'.",
                List.of(new ApiErrorDetail("symbol", "Instrument '" + symbol + "' was not found in MarketLens catalog"))
            ));
    }

    private String normalizeSymbol(String raw) {
        return raw.trim().toUpperCase(Locale.ROOT);
    }

    private String normalizeOptionalText(String value) {
        if (value == null) {
            return null;
        }
        String trimmed = value.trim();
        return trimmed.isEmpty() ? null : trimmed;
    }
}
