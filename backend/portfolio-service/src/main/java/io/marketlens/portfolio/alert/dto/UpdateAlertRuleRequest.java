package io.marketlens.portfolio.alert.dto;

import io.marketlens.portfolio.alert.domain.AlertRuleType;
import io.marketlens.portfolio.alert.domain.AlertTargetType;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Size;
import java.math.BigDecimal;
import java.util.UUID;

/**
 * Request payload for updating an existing alert rule.
 */
public record UpdateAlertRuleRequest(
    @NotNull(message = "Target type is required (SYMBOL, WATCHLIST, or PORTFOLIO)")
    AlertTargetType targetType,

    @Size(max = 32, message = "Symbol must be at most 32 characters")
    String symbol,

    UUID targetId,

    @NotNull(message = "Rule type is required (PRICE_ABOVE, PRICE_BELOW, or PERCENT_CHANGE)")
    AlertRuleType ruleType,

    @NotNull(message = "Threshold value is required")
    BigDecimal thresholdValue,

    Boolean enabled,

    @Size(max = 300, message = "Notes must be at most 300 characters")
    String notes
) {}
