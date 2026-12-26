package io.marketlens.portfolio.watchlist.web;

import io.marketlens.portfolio.common.dto.ApiResponse;
import io.marketlens.portfolio.common.security.AuthUser;
import io.marketlens.portfolio.common.security.AuthenticatedUser;
import io.marketlens.portfolio.common.security.RequiresRole;
import io.marketlens.portfolio.common.web.RequestIdFilter;
import io.marketlens.portfolio.watchlist.dto.AddWatchlistItemRequest;
import io.marketlens.portfolio.watchlist.dto.CreateWatchlistRequest;
import io.marketlens.portfolio.watchlist.dto.DeleteWatchlistItemResponse;
import io.marketlens.portfolio.watchlist.dto.DeleteWatchlistResponse;
import io.marketlens.portfolio.watchlist.dto.UpdateWatchlistRequest;
import io.marketlens.portfolio.watchlist.dto.WatchlistItemResponse;
import io.marketlens.portfolio.watchlist.dto.WatchlistResponse;
import io.marketlens.portfolio.watchlist.service.WatchlistService;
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
 * REST endpoints for managing analyst watchlists and tracked instruments enriched with M1 quotes.
 */
@RestController
@RequestMapping("/api/v1/watchlists")
@RequiresRole(AuthUser.ROLE_ANALYST)
@Tag(name = "Watchlists", description = "CRUD operations for watchlists and price-enriched symbols")
public class WatchlistController {

    private final WatchlistService watchlistService;

    public WatchlistController(WatchlistService watchlistService) {
        this.watchlistService = watchlistService;
    }

    @GetMapping
    @Operation(summary = "List watchlists", description = "Returns all watchlists owned by the authenticated analyst with live prices.")
    public ApiResponse<List<WatchlistResponse>> listWatchlists(
        @AuthenticatedUser AuthUser user,
        HttpServletRequest request
    ) {
        return ApiResponse.success(
            watchlistService.listWatchlists(user.userIdAsUuid()),
            RequestIdFilter.resolve(request)
        );
    }

    @PostMapping
    @Operation(summary = "Create watchlist", description = "Creates a new watchlist with a unique name per analyst.")
    public ResponseEntity<ApiResponse<WatchlistResponse>> createWatchlist(
        @AuthenticatedUser AuthUser user,
        @Valid @RequestBody CreateWatchlistRequest body,
        HttpServletRequest request
    ) {
        WatchlistResponse created = watchlistService.createWatchlist(user.userIdAsUuid(), body);
        return ResponseEntity.status(HttpStatus.CREATED)
            .body(ApiResponse.success(created, RequestIdFilter.resolve(request)));
    }

    @GetMapping("/{watchlistId}")
    @Operation(summary = "Get watchlist", description = "Returns one owned watchlist with price-enriched items.")
    public ApiResponse<WatchlistResponse> getWatchlist(
        @AuthenticatedUser AuthUser user,
        @PathVariable UUID watchlistId,
        HttpServletRequest request
    ) {
        return ApiResponse.success(
            watchlistService.getWatchlist(user.userIdAsUuid(), watchlistId),
            RequestIdFilter.resolve(request)
        );
    }

    @PutMapping("/{watchlistId}")
    @Operation(summary = "Rename watchlist", description = "Renames an owned watchlist.")
    public ApiResponse<WatchlistResponse> updateWatchlist(
        @AuthenticatedUser AuthUser user,
        @PathVariable UUID watchlistId,
        @Valid @RequestBody UpdateWatchlistRequest body,
        HttpServletRequest request
    ) {
        return ApiResponse.success(
            watchlistService.updateWatchlist(user.userIdAsUuid(), watchlistId, body),
            RequestIdFilter.resolve(request)
        );
    }

    @DeleteMapping("/{watchlistId}")
    @Operation(summary = "Delete watchlist", description = "Deletes an owned watchlist and cascades deletion to its items.")
    public ApiResponse<DeleteWatchlistResponse> deleteWatchlist(
        @AuthenticatedUser AuthUser user,
        @PathVariable UUID watchlistId,
        HttpServletRequest request
    ) {
        return ApiResponse.success(
            watchlistService.deleteWatchlist(user.userIdAsUuid(), watchlistId),
            RequestIdFilter.resolve(request)
        );
    }

    @PostMapping("/{watchlistId}/items")
    @Operation(summary = "Add watchlist item", description = "Validates the symbol via M1, rejects duplicates, and returns current price data.")
    public ResponseEntity<ApiResponse<WatchlistItemResponse>> addItem(
        @AuthenticatedUser AuthUser user,
        @PathVariable UUID watchlistId,
        @Valid @RequestBody AddWatchlistItemRequest body,
        HttpServletRequest request
    ) {
        WatchlistItemResponse added = watchlistService.addItem(user.userIdAsUuid(), watchlistId, body);
        return ResponseEntity.status(HttpStatus.CREATED)
            .body(ApiResponse.success(added, RequestIdFilter.resolve(request)));
    }

    @DeleteMapping("/{watchlistId}/items/{symbol}")
    @Operation(summary = "Remove watchlist item", description = "Removes a symbol from an owned watchlist.")
    public ApiResponse<DeleteWatchlistItemResponse> removeItem(
        @AuthenticatedUser AuthUser user,
        @PathVariable UUID watchlistId,
        @PathVariable String symbol,
        HttpServletRequest request
    ) {
        return ApiResponse.success(
            watchlistService.removeItem(user.userIdAsUuid(), watchlistId, symbol),
            RequestIdFilter.resolve(request)
        );
    }
}
