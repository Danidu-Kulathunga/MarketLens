package io.marketlens.auth.identity.config;

import org.springframework.boot.context.properties.ConfigurationProperties;

/** Bound from marketlens.jwt.* (values come from environment variables, see application.yml). */
@ConfigurationProperties(prefix = "marketlens.jwt")
public record JwtProperties(String secret, long expirationMinutes) {

    @Override
    public String toString() {
        return "JwtProperties[secret=***, expirationMinutes=" + expirationMinutes + "]";
    }
}
