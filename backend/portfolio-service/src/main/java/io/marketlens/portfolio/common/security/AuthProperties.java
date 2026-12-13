package io.marketlens.portfolio.common.security;

import org.springframework.boot.context.properties.ConfigurationProperties;

/**
 * Authentication settings for portfolio-service.
 * Dev stub mode must remain disabled in production deployments.
 */
@ConfigurationProperties(prefix = "marketlens.auth")
public class AuthProperties {

    private boolean stubEnabled = false;

    public boolean isStubEnabled() {
        return stubEnabled;
    }

    public void setStubEnabled(boolean stubEnabled) {
        this.stubEnabled = stubEnabled;
    }
}
