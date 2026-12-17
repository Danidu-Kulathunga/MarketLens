package io.marketlens.auth.identity.web;

import io.marketlens.auth.identity.service.AuthService;
import io.marketlens.auth.identity.service.TokenClaims;
import io.marketlens.auth.identity.web.dto.LoginRequest;
import io.marketlens.auth.identity.web.dto.LoginResponse;
import io.marketlens.auth.identity.web.dto.LogoutRequest;
import io.marketlens.auth.identity.web.dto.MeResponse;
import io.marketlens.auth.identity.web.dto.RefreshRequest;
import io.marketlens.auth.identity.web.dto.RegisterRequest;
import jakarta.validation.Valid;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.util.Map;

/** Endpoints of AUTH_CONTRACT section 2, behind the gateway at /api/v1/auth. */
@RestController
@RequestMapping("/api/v1/auth")
public class AuthController {

    private final AuthService authService;

    public AuthController(AuthService authService) {
        this.authService = authService;
    }

    @PostMapping("/register")
    public ResponseEntity<ApiResponse<LoginResponse>> register(@Valid @RequestBody RegisterRequest request) {
        return ResponseEntity.status(HttpStatus.CREATED).body(ApiResponse.success(authService.register(request)));
    }

    @PostMapping("/login")
    public ApiResponse<LoginResponse> login(@Valid @RequestBody LoginRequest request) {
        return ApiResponse.success(authService.login(request));
    }

    @PostMapping("/refresh")
    public ApiResponse<LoginResponse> refresh(@Valid @RequestBody RefreshRequest request) {
        return ApiResponse.success(authService.refresh(request.refreshToken()));
    }

    @PostMapping("/logout")
    public ApiResponse<Map<String, String>> logout(
            @RequestHeader(value = "Authorization", required = false) String authorization,
            @RequestBody(required = false) LogoutRequest body) {
        TokenClaims claims = authService.authenticate(authorization);
        authService.logout(claims.userId(), body == null ? null : body.refreshToken());
        return ApiResponse.success(Map.of("message", "Logged out"));
    }

    @GetMapping("/me")
    public ApiResponse<MeResponse> me(@RequestHeader(value = "Authorization", required = false) String authorization) {
        TokenClaims claims = authService.authenticate(authorization);
        return ApiResponse.success(new MeResponse(authService.me(claims.userId())));
    }
}
