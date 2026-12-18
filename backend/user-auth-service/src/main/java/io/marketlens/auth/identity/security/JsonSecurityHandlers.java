package io.marketlens.auth.identity.security;

import com.fasterxml.jackson.databind.ObjectMapper;
import io.marketlens.auth.identity.web.ErrorResponse;
import jakarta.servlet.ServletException;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.security.access.AccessDeniedException;
import org.springframework.security.core.AuthenticationException;
import org.springframework.security.web.AuthenticationEntryPoint;
import org.springframework.security.web.access.AccessDeniedHandler;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.List;

/**
 * 401 vs 403 with the contract error codes (section 4):
 * no or invalid token -> 401 UNAUTHENTICATED, expired token -> 401 TOKEN_EXPIRED,
 * valid token but not allowed -> 403 FORBIDDEN.
 */
public class JsonSecurityHandlers implements AuthenticationEntryPoint, AccessDeniedHandler {

    private final ObjectMapper objectMapper;

    public JsonSecurityHandlers(ObjectMapper objectMapper) {
        this.objectMapper = objectMapper;
    }

    @Override
    public void commence(HttpServletRequest request, HttpServletResponse response, AuthenticationException ex)
            throws IOException, ServletException {
        if ("TOKEN_EXPIRED".equals(request.getAttribute(JwtAuthenticationFilter.ERROR_ATTRIBUTE))) {
            write(response, HttpStatus.UNAUTHORIZED, "TOKEN_EXPIRED", "Access token has expired.");
        } else {
            write(response, HttpStatus.UNAUTHORIZED, "UNAUTHENTICATED", "Authentication is required.");
        }
    }

    @Override
    public void handle(HttpServletRequest request, HttpServletResponse response, AccessDeniedException ex)
            throws IOException, ServletException {
        write(response, HttpStatus.FORBIDDEN, "FORBIDDEN", "You do not have access to this resource.");
    }

    private void write(HttpServletResponse response, HttpStatus status, String code, String message) throws IOException {
        response.setStatus(status.value());
        response.setContentType(MediaType.APPLICATION_JSON_VALUE);
        response.setCharacterEncoding(StandardCharsets.UTF_8.name());
        response.getWriter().write(objectMapper.writeValueAsString(ErrorResponse.of(code, message, List.of())));
    }
}
