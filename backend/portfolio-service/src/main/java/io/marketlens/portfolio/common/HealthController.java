package io.marketlens.portfolio.common;

import java.time.Instant;
import java.util.Map;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RestController;

/**
 * Exposes a lightweight container healthcheck endpoint matching other MarketLens services.
 */
@RestController
public class HealthController {

    @GetMapping("/health")
    public Map<String, Object> health() {
        return Map.of(
            "status", "healthy",
            "service", "portfolio-service",
            "timestamp", Instant.now().toString()
        );
    }
}
