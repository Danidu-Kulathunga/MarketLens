package io.marketlens.portfolio.common.dto;

import com.fasterxml.jackson.annotation.JsonInclude;

/**
 * Canonical MarketLens API response envelope.
 * Success responses include {@code data}; error responses include {@code error}.
 */
@JsonInclude(JsonInclude.Include.NON_NULL)
public record ApiResponse<T>(
    String status,
    T data,
    ApiErrorBody error,
    ApiMeta meta
) {
    public static <T> ApiResponse<T> success(T data, String requestId) {
        return new ApiResponse<>("success", data, null, ApiMeta.now(requestId));
    }

    public static ApiResponse<Void> error(
        String code,
        String message,
        java.util.List<ApiErrorDetail> details,
        String requestId
    ) {
        return new ApiResponse<>("error", null, new ApiErrorBody(code, message, details), ApiMeta.now(requestId));
    }
}
