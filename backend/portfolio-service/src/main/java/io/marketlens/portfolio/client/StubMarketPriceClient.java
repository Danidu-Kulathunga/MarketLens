package io.marketlens.portfolio.client;

import java.math.BigDecimal;
import java.time.Instant;
import java.util.Locale;
import java.util.Map;
import java.util.Optional;

/**
 * Deterministic seed price catalog used in automated tests and as a resilience fallback
 * when Member 1's market-service is unavailable during Sprint 1 local development.
 */
public class StubMarketPriceClient implements MarketPriceClient {

    private record SeedInstrument(String name, String price, String change, String changePercent) {}

    private static final Map<String, SeedInstrument> CATALOG = Map.ofEntries(
        // Global equities
        Map.entry("AAPL", new SeedInstrument("Apple Inc.", "224.2300", "1.8500", "0.83")),
        Map.entry("MSFT", new SeedInstrument("Microsoft Corporation", "428.5000", "3.2000", "0.75")),
        Map.entry("NVDA", new SeedInstrument("NVIDIA Corporation", "138.4000", "4.1500", "3.09")),
        Map.entry("GOOGL", new SeedInstrument("Alphabet Inc.", "176.8000", "-1.1000", "-0.62")),
        Map.entry("AMZN", new SeedInstrument("Amazon.com Inc.", "205.6000", "2.4000", "1.18")),
        Map.entry("TSLA", new SeedInstrument("Tesla Inc.", "252.1000", "-4.5000", "-1.75")),
        Map.entry("META", new SeedInstrument("Meta Platforms Inc.", "585.2000", "6.3000", "1.09")),
        Map.entry("SPY", new SeedInstrument("SPDR S&P 500 ETF Trust", "589.4500", "2.1500", "0.37")),
        // Colombo Stock Exchange (CSE) equities matching Member 1 seed data
        Map.entry("JKH.N0000", new SeedInstrument("John Keells Holdings PLC", "198.5000", "6.0000", "3.12")),
        Map.entry("COMB.N0000", new SeedInstrument("Commercial Bank of Ceylon PLC", "112.0000", "-2.0000", "-1.75")),
        Map.entry("SAMP.N0000", new SeedInstrument("Sampath Bank PLC", "88.4000", "1.2000", "1.38")),
        Map.entry("HNB.N0000", new SeedInstrument("Hatton National Bank PLC", "215.0000", "3.5000", "1.65")),
        Map.entry("DIAL.N0000", new SeedInstrument("Dialog Axiata PLC", "11.8000", "0.2000", "1.72")),
        Map.entry("LOLC.N0000", new SeedInstrument("LOLC Holdings PLC", "445.0000", "-5.5000", "-1.22")),
        Map.entry("CTC.N0000", new SeedInstrument("Ceylon Tobacco Company PLC", "1280.0000", "12.5000", "0.99")),
        Map.entry("MEL.N0000", new SeedInstrument("Melstacorp PLC", "95.2000", "0.8000", "0.85"))
    );

    private final boolean markStale;

    public StubMarketPriceClient(boolean markStale) {
        this.markStale = markStale;
    }

    @Override
    public Optional<MarketQuote> getQuote(String symbol) {
        if (symbol == null || symbol.isBlank()) {
            return Optional.empty();
        }
        String normalized = symbol.trim().toUpperCase(Locale.ROOT);
        SeedInstrument seed = CATALOG.get(normalized);
        if (seed == null) {
            return Optional.empty();
        }
        return Optional.of(new MarketQuote(
            null,
            normalized,
            seed.name(),
            new BigDecimal(seed.price()),
            new BigDecimal(seed.change()),
            new BigDecimal(seed.changePercent()),
            Instant.now(),
            markStale
        ));
    }
}
