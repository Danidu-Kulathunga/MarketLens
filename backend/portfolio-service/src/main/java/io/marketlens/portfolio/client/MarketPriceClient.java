package io.marketlens.portfolio.client;

import java.util.Collection;
import java.util.LinkedHashMap;
import java.util.Locale;
import java.util.Map;
import java.util.Optional;

/**
 * Boundary interface for looking up canonical instruments and latest prices from Member 1.
 * Decouples Member 2 domain services from HTTP transport and allows deterministic test/dev stubs.
 */
public interface MarketPriceClient {

    Optional<MarketQuote> getQuote(String symbol);

    default boolean isKnownSymbol(String symbol) {
        return getQuote(symbol).isPresent();
    }

    default Map<String, MarketQuote> getQuotes(Collection<String> symbols) {
        Map<String, MarketQuote> results = new LinkedHashMap<>();
        if (symbols == null) {
            return results;
        }
        for (String raw : symbols) {
            if (raw == null || raw.isBlank()) {
                continue;
            }
            String normalized = raw.trim().toUpperCase(Locale.ROOT);
            if (!results.containsKey(normalized)) {
                getQuote(normalized).ifPresent(quote -> results.put(normalized, quote));
            }
        }
        return results;
    }
}
