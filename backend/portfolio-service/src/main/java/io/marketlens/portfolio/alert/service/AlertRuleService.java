package io.marketlens.portfolio.alert.service;

import io.marketlens.portfolio.alert.domain.AlertRule;
import io.marketlens.portfolio.alert.domain.AlertRuleType;
import io.marketlens.portfolio.alert.domain.AlertTargetType;
import io.marketlens.portfolio.alert.dto.AlertRuleResponse;
import io.marketlens.portfolio.alert.dto.CreateAlertRuleRequest;
import io.marketlens.portfolio.alert.dto.DeleteAlertRuleResponse;
import io.marketlens.portfolio.alert.dto.UpdateAlertRuleRequest;
import io.marketlens.portfolio.alert.dto.UpdateAlertStatusRequest;
import io.marketlens.portfolio.alert.repository.AlertRuleRepository;
import io.marketlens.portfolio.client.MarketPriceClient;
import io.marketlens.portfolio.client.MarketQuote;
import io.marketlens.portfolio.common.dto.ApiErrorDetail;
import io.marketlens.portfolio.common.exception.ApiException;
import io.marketlens.portfolio.portfolio.service.PortfolioService;
import io.marketlens.portfolio.watchlist.service.WatchlistService;
import java.math.BigDecimal;
import java.util.List;
import java.util.Locale;
import java.util.UUID;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/**
 * Domain service for Alert Rule CRUD and enable/disable lifecycle with strict validation
 * and ownership checks. Rule evaluation and trigger-event emission are scheduled for Sprint 2.
 */
@Service
public class AlertRuleService {

    private record ResolvedTarget(UUID instrumentId, String symbol, UUID targetId) {}

    private final AlertRuleRepository alertRuleRepository;
    private final MarketPriceClient marketPriceClient;
    private final PortfolioService portfolioService;
    private final WatchlistService watchlistService;

    public AlertRuleService(
        AlertRuleRepository alertRuleRepository,
        MarketPriceClient marketPriceClient,
        PortfolioService portfolioService,
        WatchlistService watchlistService
    ) {
        this.alertRuleRepository = alertRuleRepository;
        this.marketPriceClient = marketPriceClient;
        this.portfolioService = portfolioService;
        this.watchlistService = watchlistService;
    }

    @Transactional(readOnly = true)
    public List<AlertRuleResponse> listAlertRules(UUID userId) {
        return alertRuleRepository.findAllByUserIdOrderByCreatedAtDesc(userId).stream()
            .map(AlertRuleResponse::from)
            .toList();
    }

    @Transactional(readOnly = true)
    public AlertRuleResponse getAlertRule(UUID userId, UUID alertId) {
        return AlertRuleResponse.from(requireOwnedAlertRule(userId, alertId));
    }

    @Transactional
    public AlertRuleResponse createAlertRule(UUID userId, CreateAlertRuleRequest request) {
        validateThreshold(request.ruleType(), request.thresholdValue());
        ResolvedTarget target = resolveAndValidateTarget(
            userId,
            request.targetType(),
            request.symbol(),
            request.targetId()
        );

        boolean enabled = request.enabled() == null || request.enabled();
        AlertRule entity = new AlertRule(
            userId,
            request.targetType(),
            target.instrumentId(),
            target.symbol(),
            target.targetId(),
            request.ruleType(),
            request.thresholdValue(),
            enabled,
            normalizeOptionalText(request.notes())
        );

        AlertRule saved = alertRuleRepository.saveAndFlush(entity);
        return AlertRuleResponse.from(saved);
    }

    @Transactional
    public AlertRuleResponse updateAlertRule(UUID userId, UUID alertId, UpdateAlertRuleRequest request) {
        AlertRule rule = requireOwnedAlertRule(userId, alertId);
        validateThreshold(request.ruleType(), request.thresholdValue());
        ResolvedTarget target = resolveAndValidateTarget(
            userId,
            request.targetType(),
            request.symbol(),
            request.targetId()
        );

        rule.setTargetType(request.targetType());
        rule.setInstrumentId(target.instrumentId());
        rule.setSymbol(target.symbol());
        rule.setTargetId(target.targetId());
        rule.setRuleType(request.ruleType());
        rule.setThresholdValue(request.thresholdValue());
        if (request.enabled() != null) {
            rule.setEnabled(request.enabled());
        }
        rule.setNotes(normalizeOptionalText(request.notes()));

        AlertRule saved = alertRuleRepository.saveAndFlush(rule);
        return AlertRuleResponse.from(saved);
    }

    @Transactional
    public AlertRuleResponse updateStatus(UUID userId, UUID alertId, UpdateAlertStatusRequest request) {
        AlertRule rule = requireOwnedAlertRule(userId, alertId);
        rule.setEnabled(request.enabled());
        AlertRule saved = alertRuleRepository.saveAndFlush(rule);
        return AlertRuleResponse.from(saved);
    }

    @Transactional
    public DeleteAlertRuleResponse deleteAlertRule(UUID userId, UUID alertId) {
        AlertRule rule = requireOwnedAlertRule(userId, alertId);
        alertRuleRepository.delete(rule);
        alertRuleRepository.flush();
        return new DeleteAlertRuleResponse(alertId, true);
    }

    private AlertRule requireOwnedAlertRule(UUID userId, UUID alertId) {
        AlertRule rule = alertRuleRepository.findById(alertId)
            .orElseThrow(() -> ApiException.notFound("Alert rule was not found."));
        if (!rule.getUserId().equals(userId)) {
            throw ApiException.forbidden("You do not have access to this alert rule.");
        }
        return rule;
    }

    private void validateThreshold(AlertRuleType ruleType, BigDecimal thresholdValue) {
        if (ruleType == AlertRuleType.PRICE_ABOVE || ruleType == AlertRuleType.PRICE_BELOW) {
            if (thresholdValue.compareTo(BigDecimal.ZERO) <= 0) {
                throw ApiException.badRequest(
                    "VALIDATION_ERROR",
                    "Threshold value must be greater than 0 for price threshold alerts.",
                    List.of(new ApiErrorDetail("thresholdValue", "Must be greater than 0 for " + ruleType))
                );
            }
            return;
        }
        if (ruleType == AlertRuleType.PERCENT_CHANGE && thresholdValue.compareTo(BigDecimal.ZERO) == 0) {
            throw ApiException.badRequest(
                "VALIDATION_ERROR",
                "Threshold value must be non-zero for percentage change alerts.",
                List.of(new ApiErrorDetail("thresholdValue", "Must be non-zero for PERCENT_CHANGE"))
            );
        }
    }

    private ResolvedTarget resolveAndValidateTarget(
        UUID userId,
        AlertTargetType targetType,
        String rawSymbol,
        UUID targetId
    ) {
        return switch (targetType) {
            case SYMBOL -> {
                if (rawSymbol == null || rawSymbol.isBlank()) {
                    throw ApiException.badRequest(
                        "VALIDATION_ERROR",
                        "Symbol is required when targetType is SYMBOL.",
                        List.of(new ApiErrorDetail("symbol", "Symbol is required for SYMBOL alert rules"))
                    );
                }
                String normalized = rawSymbol.trim().toUpperCase(Locale.ROOT);
                MarketQuote quote = marketPriceClient.getQuote(normalized)
                    .orElseThrow(() -> ApiException.badRequest(
                        "INVALID_SYMBOL",
                        "Unknown ticker symbol '" + normalized + "'.",
                        List.of(new ApiErrorDetail("symbol", "Instrument '" + normalized + "' was not found in MarketLens catalog"))
                    ));
                yield new ResolvedTarget(quote.instrumentId(), quote.symbol(), null);
            }
            case WATCHLIST -> {
                if (targetId == null) {
                    throw ApiException.badRequest(
                        "VALIDATION_ERROR",
                        "targetId is required when targetType is WATCHLIST.",
                        List.of(new ApiErrorDetail("targetId", "Watchlist ID is required for WATCHLIST alert rules"))
                    );
                }
                watchlistService.requireOwnedWatchlist(userId, targetId);
                yield new ResolvedTarget(null, null, targetId);
            }
            case PORTFOLIO -> {
                if (targetId == null) {
                    throw ApiException.badRequest(
                        "VALIDATION_ERROR",
                        "targetId is required when targetType is PORTFOLIO.",
                        List.of(new ApiErrorDetail("targetId", "Portfolio ID is required for PORTFOLIO alert rules"))
                    );
                }
                portfolioService.requireOwnedPortfolio(userId, targetId);
                yield new ResolvedTarget(null, null, targetId);
            }
        };
    }

    private String normalizeOptionalText(String value) {
        if (value == null) {
            return null;
        }
        String trimmed = value.trim();
        return trimmed.isEmpty() ? null : trimmed;
    }
}
