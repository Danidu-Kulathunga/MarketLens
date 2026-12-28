package io.marketlens.portfolio.common.security;

import org.springframework.boot.context.properties.ConfigurationProperties;

/**
 * Authentication settings for portfolio-service.
 * Validates HS256 JWTs issued by user-auth-service; dev stub mode must remain disabled in production.
 */
@ConfigurationProperties(prefix = "marketlens.auth")
public class AuthProperties {

    private boolean stubEnabled = false;
    private String jwtSecret = "dev-only-secret-change-me-0123456789abcdef";
    private String jwtIssuer = "marketlens-auth";

    public boolean isStubEnabled() {
        return stubEnabled;
    }

    public void setStubEnabled(boolean stubEnabled) {
        this.stubEnabled = stubEnabled;
    }

    public String getJwtSecret() {
        return jwtSecret;
    }

    public void setJwtSecret(String jwtSecret) {
        this.jwtSecret = jwtSecret;
    }

    public String getJwtIssuer() {
        return jwtIssuer;
    }

    public void setJwtIssuer(String jwtIssuer) {
        this.jwtIssuer = jwtIssuer;
    }
}
