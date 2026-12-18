package io.marketlens.auth.identity.security;

import io.marketlens.auth.identity.exception.InvalidTokenException;
import io.marketlens.auth.identity.exception.TokenExpiredException;
import io.marketlens.auth.identity.service.JwtService;
import io.marketlens.auth.identity.service.TokenClaims;
import jakarta.servlet.FilterChain;
import jakarta.servlet.ServletException;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import org.springframework.security.authentication.UsernamePasswordAuthenticationToken;
import org.springframework.security.core.authority.SimpleGrantedAuthority;
import org.springframework.security.core.context.SecurityContext;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.web.filter.OncePerRequestFilter;

import java.io.IOException;
import java.util.List;

/**
 * Validates "Authorization: Bearer &lt;token&gt;" (contract 3.1 and 3.4) and, when valid, authenticates the request.
 * It never rejects a request itself: an invalid token only leaves the request unauthenticated and records why,
 * so public endpoints keep working and protected ones answer 401 with the right code (see JsonSecurityHandlers).
 */
public class JwtAuthenticationFilter extends OncePerRequestFilter {

    /** Request attribute holding the error code of a rejected token (TOKEN_EXPIRED or UNAUTHENTICATED). */
    public static final String ERROR_ATTRIBUTE = "marketlens.auth.error";

    private final JwtService jwtService;

    public JwtAuthenticationFilter(JwtService jwtService) {
        this.jwtService = jwtService;
    }

    @Override
    protected void doFilterInternal(HttpServletRequest request, HttpServletResponse response, FilterChain chain)
            throws ServletException, IOException {
        String header = request.getHeader("Authorization");
        if (header != null && header.startsWith("Bearer ")) {
            try {
                TokenClaims claims = jwtService.parse(header.substring("Bearer ".length()).trim());
                AuthUser user = new AuthUser(claims.userId().toString(), claims.email(), claims.role());
                UsernamePasswordAuthenticationToken authentication = new UsernamePasswordAuthenticationToken(
                        user, null, List.of(new SimpleGrantedAuthority(claims.role())));
                SecurityContext context = SecurityContextHolder.createEmptyContext();
                context.setAuthentication(authentication);
                SecurityContextHolder.setContext(context);
            } catch (TokenExpiredException e) {
                request.setAttribute(ERROR_ATTRIBUTE, "TOKEN_EXPIRED");
            } catch (InvalidTokenException e) {
                request.setAttribute(ERROR_ATTRIBUTE, "UNAUTHENTICATED");
            }
        }
        chain.doFilter(request, response);
    }
}
