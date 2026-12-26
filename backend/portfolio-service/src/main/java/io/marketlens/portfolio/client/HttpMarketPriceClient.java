package io.marketlens.portfolio.client;

import com.fasterxml.jackson.databind.JsonNode;
import java.math.BigDecimal;
import java.time.Instant;
import java.util.Locale;
import java.util.Optional;
import java.util.UUID;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.web.client.HttpClientErrorException;
import org.springframework.web.client.RestClient;
import org.springframework.web.client.RestClientException;

/**
 * HTTP adapter for Member 1's Market Data Service ({@code GET /api/v1/market/quote/{symbol}}).
 * Supports both canonical {@code {status, data}} envelopes and flat quote payloads.
 * Returns empty on HTTP 404 (unknown symbol); optionally falls back to stale seed quotes on transport outages.
 */
public class HttpMarketPriceClient implements MarketPriceClient {

    private static final Logger log = LoggerFactory.getLogger(HttpMarketPriceClient.class);

    private final RestClient restClient;
    private final StubMarketPriceClient fallbackStub;
    private final boolean fallbackToStub;

    public HttpMarketPriceClient(
        RestClient restClient,
        StubMarketPriceClient fallbackStub,
        boolean fallbackToStub
    ) {
        this.restClient = restClient;
        this.fallbackStub = fallbackStub;
        this.fallbackToStub = fallbackToStub;
    }

    @Override
    public Optional<MarketQuote> getQuote(String symbol) {
        if (symbol == null || symbol.isBlank()) {
            return Optional.empty();
        }
        String normalized = symbol.trim().toUpperCase(Locale.ROOT);
        try {
            JsonNode root = restClient.get()
                .uri("/api/v1/market/quote/{symbol}", normalized)
                .retrieve()
                .body(JsonNode.class);

            if (root == null || root.isMissingNode()) {
                return Optional.empty();
            }
            return parseQuotePayload(root, normalized);
        } catch (HttpClientErrorException.NotFound ex) {
            return Optional.empty();
        } catch (RestClientException ex) {
            log.warn("Market service lookup failed for {}: {}", normalized, ex.getMessage());
            if (fallbackToStub) {
                return fallbackStub.getQuote(normalized);
            }
            return Optional.empty();
        }
    }

    private Optional<MarketQuote> parseQuotePayload(JsonNode root, String requestedSymbol) {
        JsonNode data = root.hasNonNull("data") ? root.get("data") : root;
        JsonNode quoteNode = data.hasNonNull("quote") ? data.get("quote") : data;

        if (!quoteNode.hasNonNull("price")) {
            return Optional.empty();
        }

        String symbol = textOrDefault(data, "symbol", requestedSymbol).toUpperCase(Locale.ROOT);
        String name = textOrDefault(data, "name", symbol);
        UUID instrumentId = parseUuid(data.path("id").asText(null));
        BigDecimal price = quoteNode.get("price").decimalValue();
        BigDecimal change = decimalOrZero(quoteNode, "change");
        BigDecimal changePercent = decimalOrZero(quoteNode, "change_percent", "changePercent");
        Instant timestamp = parseInstant(textOrDefault(quoteNode, "timestamp", null));

        return Optional.of(new MarketQuote(
            instrumentId,
            symbol,
            name,
            price,
            change,
            changePercent,
            timestamp,
            false
        ));
    }

    private String textOrDefault(JsonNode node, String field, String fallback) {
        if (node != null && node.hasNonNull(field)) {
            String value = node.get(field).asText();
            if (value != null && !value.isBlank()) {
                return value.trim();
            }
        }
        return fallback;
    }

    private BigDecimal decimalOrZero(JsonNode node, String... fields) {
        for (String field : fields) {
            if (node != null && node.hasNonNull(field)) {
                return node.get(field).decimalValue();
            }
        }
        return BigDecimal.ZERO;
    }

    private UUID parseUuid(String raw) {
        if (raw == null || raw.isBlank()) {
            return null;
        }
        try {
            return UUID.fromString(raw.trim());
        } catch (IllegalArgumentException ex) {
            return null;
        }
    }

    private Instant parseInstant(String raw) {
        if (raw == null || raw.isBlank()) {
            return Instant.now();
        }
        try {
            return Instant.parse(raw);
        } catch (Exception ex) {
            return Instant.now();
        }
    }
}
