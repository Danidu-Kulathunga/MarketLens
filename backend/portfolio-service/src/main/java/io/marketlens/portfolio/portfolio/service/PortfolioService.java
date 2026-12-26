package io.marketlens.portfolio.portfolio.service;

import io.marketlens.portfolio.common.exception.ApiException;
import io.marketlens.portfolio.portfolio.domain.Portfolio;
import io.marketlens.portfolio.portfolio.dto.CreatePortfolioRequest;
import io.marketlens.portfolio.portfolio.dto.DeletePortfolioResponse;
import io.marketlens.portfolio.portfolio.dto.PortfolioResponse;
import io.marketlens.portfolio.portfolio.dto.UpdatePortfolioRequest;
import io.marketlens.portfolio.portfolio.repository.PortfolioHoldingRepository;
import io.marketlens.portfolio.portfolio.repository.PortfolioRepository;
import java.util.List;
import java.util.Locale;
import java.util.UUID;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/**
 * Domain service for portfolio lifecycle operations with strict per-user ownership enforcement.
 */
@Service
public class PortfolioService {

    private final PortfolioRepository portfolioRepository;
    private final PortfolioHoldingRepository holdingRepository;

    public PortfolioService(
        PortfolioRepository portfolioRepository,
        PortfolioHoldingRepository holdingRepository
    ) {
        this.portfolioRepository = portfolioRepository;
        this.holdingRepository = holdingRepository;
    }

    @Transactional(readOnly = true)
    public List<PortfolioResponse> listPortfolios(UUID userId) {
        return portfolioRepository.findAllByUserIdOrderByCreatedAtAsc(userId).stream()
            .map(portfolio -> PortfolioResponse.from(
                portfolio,
                holdingRepository.countByPortfolioId(portfolio.getId())
            ))
            .toList();
    }

    @Transactional(readOnly = true)
    public PortfolioResponse getPortfolio(UUID userId, UUID portfolioId) {
        Portfolio portfolio = requireOwnedPortfolio(userId, portfolioId);
        long holdingsCount = holdingRepository.countByPortfolioId(portfolio.getId());
        return PortfolioResponse.from(portfolio, holdingsCount);
    }

    @Transactional
    public PortfolioResponse createPortfolio(UUID userId, CreatePortfolioRequest request) {
        String normalizedName = request.name().trim();
        if (portfolioRepository.existsByUserIdAndNameIgnoreCase(userId, normalizedName)) {
            throw ApiException.conflict(
                "DUPLICATE_NAME",
                "A portfolio named '" + normalizedName + "' already exists."
            );
        }

        String normalizedDescription = normalizeOptionalText(request.description());
        String normalizedCurrency = normalizeCurrency(request.currency(), "USD");

        Portfolio saved = portfolioRepository.saveAndFlush(
            new Portfolio(userId, normalizedName, normalizedDescription, normalizedCurrency)
        );
        return PortfolioResponse.from(saved, 0L);
    }

    @Transactional
    public PortfolioResponse updatePortfolio(UUID userId, UUID portfolioId, UpdatePortfolioRequest request) {
        Portfolio portfolio = requireOwnedPortfolio(userId, portfolioId);

        String normalizedName = request.name().trim();
        if (portfolioRepository.existsByUserIdAndNameIgnoreCaseAndIdNot(userId, normalizedName, portfolioId)) {
            throw ApiException.conflict(
                "DUPLICATE_NAME",
                "A portfolio named '" + normalizedName + "' already exists."
            );
        }

        portfolio.setName(normalizedName);
        portfolio.setDescription(normalizeOptionalText(request.description()));
        if (request.currency() != null) {
            portfolio.setCurrency(normalizeCurrency(request.currency(), portfolio.getCurrency()));
        }

        Portfolio updated = portfolioRepository.saveAndFlush(portfolio);
        long holdingsCount = holdingRepository.countByPortfolioId(updated.getId());
        return PortfolioResponse.from(updated, holdingsCount);
    }

    /**
     * Deletes the portfolio after ownership verification.
     * Child {@code portfolio_holdings} and {@code transactions} rows are removed via database {@code ON DELETE CASCADE}.
     */
    @Transactional
    public DeletePortfolioResponse deletePortfolio(UUID userId, UUID portfolioId) {
        Portfolio portfolio = requireOwnedPortfolio(userId, portfolioId);
        long holdingsCount = holdingRepository.countByPortfolioId(portfolio.getId());
        String deletedName = portfolio.getName();

        portfolioRepository.delete(portfolio);
        portfolioRepository.flush();

        return new DeletePortfolioResponse(portfolioId, deletedName, holdingsCount, true);
    }

    /**
     * Loads a portfolio by id and verifies ownership.
     * Returns 404 if the portfolio does not exist, or 403 if it belongs to another user (AUTH_CONTRACT §5.3).
     */
    @Transactional(readOnly = true)
    public Portfolio requireOwnedPortfolio(UUID userId, UUID portfolioId) {
        Portfolio portfolio = portfolioRepository.findById(portfolioId)
            .orElseThrow(() -> ApiException.notFound("Portfolio was not found."));
        if (!portfolio.getUserId().equals(userId)) {
            throw ApiException.forbidden("You do not have access to this portfolio.");
        }
        return portfolio;
    }

    private String normalizeOptionalText(String value) {
        if (value == null) {
            return null;
        }
        String trimmed = value.trim();
        return trimmed.isEmpty() ? null : trimmed;
    }

    private String normalizeCurrency(String value, String fallback) {
        if (value == null || value.isBlank()) {
            return fallback;
        }
        return value.trim().toUpperCase(Locale.ROOT);
    }
}
