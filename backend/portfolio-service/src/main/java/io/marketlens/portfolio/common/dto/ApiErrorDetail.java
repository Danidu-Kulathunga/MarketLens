package io.marketlens.portfolio.common.dto;

/**
 * Field-level validation or domain error item inside {@link ApiErrorBody}.
 */
public record ApiErrorDetail(
    String field,
    String issue
) {}
