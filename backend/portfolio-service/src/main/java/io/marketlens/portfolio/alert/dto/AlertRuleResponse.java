package io.marketlens.portfolio.alert.dto;

import io.marketlens.portfolio.alert.domain.AlertRule;
import io.marketlens.portfolio.alert.domain.AlertRuleType;
import io.marketlens.portfolio.alert.domain.AlertTargetType;
import java.math.BigDecimal;
import java.time.Instant;
import java.util.UUID;

/**
 * Outbound DTO representing an alert rule owned by the authenticated analyst.
 */
public record AlertRuleResponse(
    UUID id,
    AlertTargetType targetType,
    UUID instrumentId,
    String symbol,
    UUID targetId,
    AlertRuleType ruleType,
    BigDecimal thresholdValue,
    boolean enabled,
    String notes,
    Instant createdAt,
    Instant updatedAt
) {
    public static AlertRuleResponse from(AlertRule rule) {
        return new AlertRuleResponse(
            rule.getId(),
            rule.getTargetType(),
            rule.getInstrumentId(),
            rule.getSymbol(),
            rule.getTargetId(),
            rule.getRuleType(),
            rule.getThresholdValue(),
            rule.isEnabled(),
            rule.getNotes(),
            rule.getCreatedAt(),
            rule.getUpdatedAt()
        );
    }
}
