package io.marketlens.portfolio.common.dto;

import java.util.List;

/**
 * Standard error payload matching docs/development/API_INTEGRATION.md and AUTH_CONTRACT.md.
 */
public record ApiErrorBody(
    String code,
    String message,
    List<ApiErrorDetail> details
) {
    public ApiErrorBody {
        details = details == null ? List.of() : List.copyOf(details);
    }
}
