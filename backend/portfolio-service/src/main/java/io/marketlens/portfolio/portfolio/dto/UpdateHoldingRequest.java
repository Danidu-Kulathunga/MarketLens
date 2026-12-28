package io.marketlens.portfolio.portfolio.dto;

import jakarta.validation.constraints.DecimalMin;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.PastOrPresent;
import jakarta.validation.constraints.Size;
import java.math.BigDecimal;
import java.time.LocalDate;

/**
 * Request payload for editing an existing holding in a portfolio.
 */
public record UpdateHoldingRequest(
    @Size(max = 32, message = "Symbol must be at most 32 characters")
    String symbol,

    @NotNull(message = "Quantity is required")
    @DecimalMin(value = "0.000001", message = "Quantity must be greater than 0")
    BigDecimal quantity,

    @NotNull(message = "Purchase price is required")
    @DecimalMin(value = "0.0000", message = "Purchase price must be 0 or greater")
    BigDecimal avgPurchasePrice,

    @NotNull(message = "Purchase date is required")
    @PastOrPresent(message = "Purchase date cannot be in the future")
    LocalDate purchaseDate,

    @Size(max = 500, message = "Notes must be at most 500 characters")
    String notes
) {}
