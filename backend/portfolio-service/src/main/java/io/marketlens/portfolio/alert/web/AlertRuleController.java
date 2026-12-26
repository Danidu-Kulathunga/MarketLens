package io.marketlens.portfolio.alert.web;

import io.marketlens.portfolio.alert.dto.AlertRuleResponse;
import io.marketlens.portfolio.alert.dto.CreateAlertRuleRequest;
import io.marketlens.portfolio.alert.dto.DeleteAlertRuleResponse;
import io.marketlens.portfolio.alert.dto.UpdateAlertRuleRequest;
import io.marketlens.portfolio.alert.dto.UpdateAlertStatusRequest;
import io.marketlens.portfolio.alert.service.AlertRuleService;
import io.marketlens.portfolio.common.dto.ApiResponse;
import io.marketlens.portfolio.common.security.AuthUser;
import io.marketlens.portfolio.common.security.AuthenticatedUser;
import io.marketlens.portfolio.common.security.RequiresRole;
import io.marketlens.portfolio.common.web.RequestIdFilter;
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
import org.springframework.web.bind.annotation.PatchMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.PutMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

/**
 * REST endpoints for creating, updating, enabling/disabling, and deleting analyst alert rules.
 */
@RestController
@RequestMapping("/api/v1/alerts")
@RequiresRole(AuthUser.ROLE_ANALYST)
@Tag(name = "Alerts", description = "CRUD and enable/disable operations for price and percentage-change alert rules")
public class AlertRuleController {

    private final AlertRuleService alertRuleService;

    public AlertRuleController(AlertRuleService alertRuleService) {
        this.alertRuleService = alertRuleService;
    }

    @GetMapping
    @Operation(summary = "List alert rules", description = "Returns all alert rules configured by the authenticated analyst.")
    public ApiResponse<List<AlertRuleResponse>> listAlertRules(
        @AuthenticatedUser AuthUser user,
        HttpServletRequest request
    ) {
        return ApiResponse.success(
            alertRuleService.listAlertRules(user.userIdAsUuid()),
            RequestIdFilter.resolve(request)
        );
    }

    @PostMapping
    @Operation(summary = "Create alert rule", description = "Creates a PRICE_ABOVE, PRICE_BELOW, or PERCENT_CHANGE rule targeting a symbol, watchlist, or portfolio.")
    public ResponseEntity<ApiResponse<AlertRuleResponse>> createAlertRule(
        @AuthenticatedUser AuthUser user,
        @Valid @RequestBody CreateAlertRuleRequest body,
        HttpServletRequest request
    ) {
        AlertRuleResponse created = alertRuleService.createAlertRule(user.userIdAsUuid(), body);
        return ResponseEntity.status(HttpStatus.CREATED)
            .body(ApiResponse.success(created, RequestIdFilter.resolve(request)));
    }

    @GetMapping("/{alertId}")
    @Operation(summary = "Get alert rule", description = "Returns a single owned alert rule.")
    public ApiResponse<AlertRuleResponse> getAlertRule(
        @AuthenticatedUser AuthUser user,
        @PathVariable UUID alertId,
        HttpServletRequest request
    ) {
        return ApiResponse.success(
            alertRuleService.getAlertRule(user.userIdAsUuid(), alertId),
            RequestIdFilter.resolve(request)
        );
    }

    @PutMapping("/{alertId}")
    @Operation(summary = "Update alert rule", description = "Updates target, rule type, threshold, enabled state, or notes for an owned alert rule.")
    public ApiResponse<AlertRuleResponse> updateAlertRule(
        @AuthenticatedUser AuthUser user,
        @PathVariable UUID alertId,
        @Valid @RequestBody UpdateAlertRuleRequest body,
        HttpServletRequest request
    ) {
        return ApiResponse.success(
            alertRuleService.updateAlertRule(user.userIdAsUuid(), alertId, body),
            RequestIdFilter.resolve(request)
        );
    }

    @PatchMapping("/{alertId}/status")
    @Operation(summary = "Enable or disable alert rule", description = "Toggles whether an owned alert rule is active.")
    public ApiResponse<AlertRuleResponse> updateStatus(
        @AuthenticatedUser AuthUser user,
        @PathVariable UUID alertId,
        @Valid @RequestBody UpdateAlertStatusRequest body,
        HttpServletRequest request
    ) {
        return ApiResponse.success(
            alertRuleService.updateStatus(user.userIdAsUuid(), alertId, body),
            RequestIdFilter.resolve(request)
        );
    }

    @DeleteMapping("/{alertId}")
    @Operation(summary = "Delete alert rule", description = "Deletes an owned alert rule.")
    public ApiResponse<DeleteAlertRuleResponse> deleteAlertRule(
        @AuthenticatedUser AuthUser user,
        @PathVariable UUID alertId,
        HttpServletRequest request
    ) {
        return ApiResponse.success(
            alertRuleService.deleteAlertRule(user.userIdAsUuid(), alertId),
            RequestIdFilter.resolve(request)
        );
    }
}
