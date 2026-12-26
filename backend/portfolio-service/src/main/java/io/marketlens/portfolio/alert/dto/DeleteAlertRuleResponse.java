package io.marketlens.portfolio.alert.dto;

import java.util.UUID;

/**
 * Confirmation payload returned when an alert rule is deleted.
 */
public record DeleteAlertRuleResponse(
    UUID id,
    boolean deleted
) {}
