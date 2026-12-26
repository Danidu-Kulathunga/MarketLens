package io.marketlens.portfolio.alert.dto;

import jakarta.validation.constraints.NotNull;

/**
 * Request payload for enabling or disabling an alert rule.
 */
public record UpdateAlertStatusRequest(
    @NotNull(message = "Enabled flag is required")
    Boolean enabled
) {}
