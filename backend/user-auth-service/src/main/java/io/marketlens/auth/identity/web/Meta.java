package io.marketlens.auth.identity.web;

import java.time.Instant;

public record Meta(String timestamp, String version) {

    public static Meta now() {
        return new Meta(Instant.now().toString(), "v1");
    }
}
