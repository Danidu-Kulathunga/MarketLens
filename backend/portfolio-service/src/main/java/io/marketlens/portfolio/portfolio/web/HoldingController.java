package io.marketlens.portfolio.portfolio.web;

import io.marketlens.portfolio.common.dto.ApiResponse;
import io.marketlens.portfolio.common.security.AuthUser;
import io.marketlens.portfolio.common.security.AuthenticatedUser;
import io.marketlens.portfolio.common.security.RequiresRole;
import io.marketlens.portfolio.common.web.RequestIdFilter;
import io.marketlens.portfolio.portfolio.dto.BatchCreateHoldingsRequest;
import io.marketlens.portfolio.portfolio.dto.CreateHoldingRequest;
import io.marketlens.portfolio.portfolio.dto.DeleteHoldingResponse;
import io.marketlens.portfolio.portfolio.dto.HoldingResponse;
import io.marketlens.portfolio.portfolio.dto.PortfolioHoldingsResponse;
import io.marketlens.portfolio.portfolio.dto.UpdateHoldingRequest;
import io.marketlens.portfolio.portfolio.service.HoldingService;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.validation.Valid;
import java.util.List;
import java.util.UUID;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.PutMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

/**
 * REST endpoints for managing existing holdings inside an analyst-owned portfolio.
 */
@RestController
@RequestMapping("/api/v1/portfolios/{portfolioId}/holdings")
@RequiresRole(AuthUser.ROLE_ANALYST)
@Tag(name = "Holdings", description = "Add, update, remove, and value holdings in an analyst portfolio")
public class HoldingController {

    private final HoldingService holdingService;

    public HoldingController(HoldingService holdingService) {
        this.holdingService = holdingService;
    }

    @GetMapping
    @Operation(
        summary = "List portfolio holdings",
        description = "Returns holdings enriched with current prices, market value, gain/loss, % return, and portfolio summary."
    )
    public ApiResponse<PortfolioHoldingsResponse> listHoldings(
        @AuthenticatedUser AuthUser user,
        @PathVariable UUID portfolioId,
        HttpServletRequest request
    ) {
        PortfolioHoldingsResponse response = holdingService.listHoldings(user.userIdAsUuid(), portfolioId);
        return ApiResponse.success(response, RequestIdFilter.resolve(request));
    }

    @PostMapping
    @Operation(
        summary = "Add existing holding",
        description = "Validates the instrument against M1, persists the holding, and returns calculated valuation metrics."
    )
    public ResponseEntity<ApiResponse<HoldingResponse>> addHolding(
        @AuthenticatedUser AuthUser user,
        @PathVariable UUID portfolioId,
        @Valid @RequestBody CreateHoldingRequest body,
        HttpServletRequest request
    ) {
        HoldingResponse created = holdingService.addHolding(user.userIdAsUuid(), portfolioId, body);
        return ResponseEntity.status(HttpStatus.CREATED)
            .body(ApiResponse.success(created, RequestIdFilter.resolve(request)));
    }

    @PostMapping("/batch")
    @Operation(
        summary = "Add multiple holdings atomically",
        description = "Persists multiple existing holdings in a single database transaction (all-or-nothing)."
    )
    public ResponseEntity<ApiResponse<List<HoldingResponse>>> addHoldingsBatch(
        @AuthenticatedUser AuthUser user,
        @PathVariable UUID portfolioId,
        @Valid @RequestBody BatchCreateHoldingsRequest body,
        HttpServletRequest request
    ) {
        List<HoldingResponse> created = holdingService.addHoldingsBatch(user.userIdAsUuid(), portfolioId, body);
        return ResponseEntity.status(HttpStatus.CREATED)
            .body(ApiResponse.success(created, RequestIdFilter.resolve(request)));
    }

    @PutMapping("/{holdingId}")
    @Operation(
        summary = "Update holding",
        description = "Updates quantity, purchase price, purchase date, or acquisition notes for a holding."
    )
    public ApiResponse<HoldingResponse> updateHolding(
        @AuthenticatedUser AuthUser user,
        @PathVariable UUID portfolioId,
        @PathVariable UUID holdingId,
        @Valid @RequestBody UpdateHoldingRequest body,
        HttpServletRequest request
    ) {
        HoldingResponse updated = holdingService.updateHolding(user.userIdAsUuid(), portfolioId, holdingId, body);
        return ApiResponse.success(updated, RequestIdFilter.resolve(request));
    }

    @DeleteMapping("/{holdingId}")
    @Operation(
        summary = "Delete holding",
        description = "Removes a holding from an owned portfolio."
    )
    public ApiResponse<DeleteHoldingResponse> deleteHolding(
        @AuthenticatedUser AuthUser user,
        @PathVariable UUID portfolioId,
        @PathVariable UUID holdingId,
        HttpServletRequest request
    ) {
        DeleteHoldingResponse deleted = holdingService.deleteHolding(user.userIdAsUuid(), portfolioId, holdingId);
        return ApiResponse.success(deleted, RequestIdFilter.resolve(request));
    }
}
