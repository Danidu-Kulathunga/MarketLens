package io.marketlens.portfolio.portfolio.web;

import io.marketlens.portfolio.common.dto.ApiResponse;
import io.marketlens.portfolio.common.security.AuthUser;
import io.marketlens.portfolio.common.security.AuthenticatedUser;
import io.marketlens.portfolio.common.security.RequiresRole;
import io.marketlens.portfolio.common.web.RequestIdFilter;
import io.marketlens.portfolio.portfolio.dto.CreatePortfolioRequest;
import io.marketlens.portfolio.portfolio.dto.DeletePortfolioResponse;
import io.marketlens.portfolio.portfolio.dto.PortfolioResponse;
import io.marketlens.portfolio.portfolio.dto.UpdatePortfolioRequest;
import io.marketlens.portfolio.portfolio.service.PortfolioService;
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
 * REST endpoints for creating, listing, updating, and deleting analyst portfolios.
 */
@RestController
@RequestMapping("/api/v1/portfolios")
@RequiresRole(AuthUser.ROLE_ANALYST)
@Tag(name = "Portfolios", description = "CRUD operations for analyst-owned portfolios")
public class PortfolioController {

    private final PortfolioService portfolioService;

    public PortfolioController(PortfolioService portfolioService) {
        this.portfolioService = portfolioService;
    }

    @GetMapping
    @Operation(summary = "List portfolios", description = "Returns all portfolios owned by the authenticated analyst.")
    public ApiResponse<List<PortfolioResponse>> listPortfolios(
        @AuthenticatedUser AuthUser user,
        HttpServletRequest request
    ) {
        List<PortfolioResponse> portfolios = portfolioService.listPortfolios(user.userIdAsUuid());
        return ApiResponse.success(portfolios, RequestIdFilter.resolve(request));
    }

    @PostMapping
    @Operation(summary = "Create portfolio", description = "Creates a new portfolio with a unique name per analyst.")
    public ResponseEntity<ApiResponse<PortfolioResponse>> createPortfolio(
        @AuthenticatedUser AuthUser user,
        @Valid @RequestBody CreatePortfolioRequest body,
        HttpServletRequest request
    ) {
        PortfolioResponse created = portfolioService.createPortfolio(user.userIdAsUuid(), body);
        return ResponseEntity.status(HttpStatus.CREATED)
            .body(ApiResponse.success(created, RequestIdFilter.resolve(request)));
    }

    @GetMapping("/{portfolioId}")
    @Operation(summary = "Get portfolio", description = "Returns a single portfolio after verifying ownership.")
    public ApiResponse<PortfolioResponse> getPortfolio(
        @AuthenticatedUser AuthUser user,
        @PathVariable UUID portfolioId,
        HttpServletRequest request
    ) {
        PortfolioResponse portfolio = portfolioService.getPortfolio(user.userIdAsUuid(), portfolioId);
        return ApiResponse.success(portfolio, RequestIdFilter.resolve(request));
    }

    @PutMapping("/{portfolioId}")
    @Operation(summary = "Update portfolio", description = "Renames or updates metadata for an owned portfolio.")
    public ApiResponse<PortfolioResponse> updatePortfolio(
        @AuthenticatedUser AuthUser user,
        @PathVariable UUID portfolioId,
        @Valid @RequestBody UpdatePortfolioRequest body,
        HttpServletRequest request
    ) {
        PortfolioResponse updated = portfolioService.updatePortfolio(user.userIdAsUuid(), portfolioId, body);
        return ApiResponse.success(updated, RequestIdFilter.resolve(request));
    }

    @DeleteMapping("/{portfolioId}")
    @Operation(
        summary = "Delete portfolio",
        description = "Deletes an owned portfolio and cascades deletion to its holdings and transactions."
    )
    public ApiResponse<DeletePortfolioResponse> deletePortfolio(
        @AuthenticatedUser AuthUser user,
        @PathVariable UUID portfolioId,
        HttpServletRequest request
    ) {
        DeletePortfolioResponse deleted = portfolioService.deletePortfolio(user.userIdAsUuid(), portfolioId);
        return ApiResponse.success(deleted, RequestIdFilter.resolve(request));
    }
}
