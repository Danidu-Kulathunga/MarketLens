package io.marketlens.auth.identity.config;

import org.springframework.boot.context.properties.ConfigurationProperties;

/** Bound from marketlens.jwt.* ; values come from JWT_SECRET, JWT_ACCESS_TTL_SECONDS, JWT_REFRESH_TTL_SECONDS. */
@ConfigurationProperties(prefix = "marketlens.jwt")
public record JwtProperties(String secret, long accessTtlSeconds, long refreshTtlSeconds) {

    @Override
    public String toString() {
        return "JwtProperties[secret=***, accessTtlSeconds=" + accessTtlSeconds
                + ", refreshTtlSeconds=" + refreshTtlSeconds + "]";
    }
}
