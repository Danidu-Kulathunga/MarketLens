package io.marketlens.auth.identity.security;

import org.springframework.security.core.annotation.AuthenticationPrincipal;

import java.lang.annotation.Documented;
import java.lang.annotation.ElementType;
import java.lang.annotation.Retention;
import java.lang.annotation.RetentionPolicy;
import java.lang.annotation.Target;

/**
 * The single way for a controller to get the current user:
 * <pre>
 * &#64;GetMapping("/portfolios")
 * public List&lt;PortfolioDto&gt; list(&#64;AuthenticatedUser AuthUser user) { ... user.id() ... }
 * </pre>
 * Never read a user id from the request body or query string (contract 5.3).
 */
@Target({ElementType.PARAMETER, ElementType.TYPE})
@Retention(RetentionPolicy.RUNTIME)
@Documented
@AuthenticationPrincipal
public @interface AuthenticatedUser {
}
