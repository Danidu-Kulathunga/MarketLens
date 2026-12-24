package io.marketlens.portfolio;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import io.marketlens.portfolio.alert.domain.AlertRule;
import io.marketlens.portfolio.alert.domain.AlertRuleType;
import io.marketlens.portfolio.alert.domain.AlertTargetType;
import io.marketlens.portfolio.alert.domain.AlertTriggerEvent;
import io.marketlens.portfolio.alert.repository.AlertRuleRepository;
import io.marketlens.portfolio.alert.repository.AlertTriggerEventRepository;
import io.marketlens.portfolio.portfolio.domain.Portfolio;
import io.marketlens.portfolio.portfolio.domain.PortfolioHolding;
import io.marketlens.portfolio.portfolio.domain.Transaction;
import io.marketlens.portfolio.portfolio.domain.TransactionType;
import io.marketlens.portfolio.portfolio.repository.PortfolioHoldingRepository;
import io.marketlens.portfolio.portfolio.repository.PortfolioRepository;
import io.marketlens.portfolio.portfolio.repository.TransactionRepository;
import io.marketlens.portfolio.watchlist.domain.Watchlist;
import io.marketlens.portfolio.watchlist.domain.WatchlistItem;
import io.marketlens.portfolio.watchlist.repository.WatchlistItemRepository;
import io.marketlens.portfolio.watchlist.repository.WatchlistRepository;
import jakarta.persistence.EntityManager;
import java.math.BigDecimal;
import java.time.Instant;
import java.time.LocalDate;
import java.util.UUID;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.jdbc.AutoConfigureTestDatabase;
import org.springframework.boot.test.autoconfigure.orm.jpa.DataJpaTest;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.test.context.ActiveProfiles;

/**
 * Verifies that Flyway V1 runs cleanly on an empty database, Hibernate validates
 * all JPA entity mappings against the migrated tables, and DB constraints/cascades hold.
 */
@DataJpaTest
@ActiveProfiles("test")
@AutoConfigureTestDatabase(replace = AutoConfigureTestDatabase.Replace.NONE)
class PortfolioSchemaRepositoryTest {

    @Autowired
    private PortfolioRepository portfolioRepository;

    @Autowired
    private PortfolioHoldingRepository holdingRepository;

    @Autowired
    private TransactionRepository transactionRepository;

    @Autowired
    private WatchlistRepository watchlistRepository;

    @Autowired
    private WatchlistItemRepository watchlistItemRepository;

    @Autowired
    private AlertRuleRepository alertRuleRepository;

    @Autowired
    private AlertTriggerEventRepository alertTriggerEventRepository;

    @Autowired
    private EntityManager entityManager;

    @Test
    void persistsAllSevenDomainTablesAndEnforcesCascades() {
        UUID userId = UUID.randomUUID();
        UUID instrumentId = UUID.randomUUID();

        Portfolio portfolio = portfolioRepository.saveAndFlush(
            new Portfolio(userId, "  Core Equities  ", "Long-term holdings", "usd")
        );
        assertThat(portfolio.getName()).isEqualTo("Core Equities");
        assertThat(portfolio.getCurrency()).isEqualTo("USD");

        PortfolioHolding holding = holdingRepository.saveAndFlush(
            new PortfolioHolding(
                portfolio,
                instrumentId,
                "aapl",
                new BigDecimal("10.500000"),
                new BigDecimal("185.2500"),
                LocalDate.of(2026, 6, 15),
                "Initial lot"
            )
        );
        assertThat(holding.getSymbol()).isEqualTo("AAPL");

        Transaction tx = transactionRepository.saveAndFlush(
            new Transaction(
                portfolio,
                instrumentId,
                "AAPL",
                TransactionType.BUY,
                new BigDecimal("10.500000"),
                new BigDecimal("185.2500"),
                new BigDecimal("1.5000"),
                Instant.now(),
                "Seed trade"
            )
        );
        assertThat(tx.getId()).isNotNull();

        Watchlist watchlist = watchlistRepository.saveAndFlush(new Watchlist(userId, "CSE Blue Chips"));
        WatchlistItem item = watchlistItemRepository.saveAndFlush(
            new WatchlistItem(watchlist, instrumentId, "comb.n0000", "Banking watch")
        );
        assertThat(item.getSymbol()).isEqualTo("COMB.N0000");

        AlertRule rule = alertRuleRepository.saveAndFlush(
            new AlertRule(
                userId,
                AlertTargetType.SYMBOL,
                instrumentId,
                "AAPL",
                null,
                AlertRuleType.PRICE_ABOVE,
                new BigDecimal("230.0000"),
                true,
                "Breakout alert"
            )
        );

        AlertTriggerEvent event = alertTriggerEventRepository.saveAndFlush(
            new AlertTriggerEvent(
                rule,
                userId,
                instrumentId,
                "AAPL",
                AlertRuleType.PRICE_ABOVE,
                new BigDecimal("230.0000"),
                new BigDecimal("231.4500"),
                Instant.now()
            )
        );
        assertThat(event.getId()).isNotNull();

        // Deleting parent rows cascades to child tables via ON DELETE CASCADE
        portfolioRepository.deleteById(portfolio.getId());
        portfolioRepository.flush();
        watchlistRepository.deleteById(watchlist.getId());
        watchlistRepository.flush();
        alertRuleRepository.deleteById(rule.getId());
        alertRuleRepository.flush();
        entityManager.clear();

        assertThat(holdingRepository.findAllByPortfolioIdOrderByCreatedAtAsc(portfolio.getId())).isEmpty();
        assertThat(transactionRepository.findAllByPortfolioIdOrderByExecutedAtDesc(portfolio.getId())).isEmpty();
        assertThat(watchlistItemRepository.findAllByWatchlistIdOrderByAddedAtAsc(watchlist.getId())).isEmpty();
        assertThat(alertTriggerEventRepository.findAllByAlertRuleIdOrderByTriggeredAtDesc(rule.getId())).isEmpty();
    }

    @Test
    void rejectsNonPositiveHoldingQuantity() {
        Portfolio portfolio = portfolioRepository.saveAndFlush(
            new Portfolio(UUID.randomUUID(), "Test Portfolio", null, "USD")
        );

        PortfolioHolding invalid = new PortfolioHolding(
            portfolio,
            null,
            "AAPL",
            BigDecimal.ZERO,
            new BigDecimal("100.0000"),
            LocalDate.of(2026, 5, 1),
            null
        );

        assertThatThrownBy(() -> holdingRepository.saveAndFlush(invalid))
            .isInstanceOf(DataIntegrityViolationException.class);
    }

    @Test
    void rejectsNegativePurchasePrice() {
        Portfolio portfolio = portfolioRepository.saveAndFlush(
            new Portfolio(UUID.randomUUID(), "Test Portfolio", null, "USD")
        );

        PortfolioHolding invalid = new PortfolioHolding(
            portfolio,
            null,
            "AAPL",
            new BigDecimal("5.000000"),
            new BigDecimal("-1.0000"),
            LocalDate.of(2026, 5, 1),
            null
        );

        assertThatThrownBy(() -> holdingRepository.saveAndFlush(invalid))
            .isInstanceOf(DataIntegrityViolationException.class);
    }

    @Test
    void rejectsDuplicateInstrumentAndSymbolInSameWatchlist() {
        Watchlist watchlist = watchlistRepository.saveAndFlush(
            new Watchlist(UUID.randomUUID(), "Tech Watch")
        );
        UUID instrumentId = UUID.randomUUID();

        watchlistItemRepository.saveAndFlush(new WatchlistItem(watchlist, instrumentId, "NVDA", null));

        WatchlistItem duplicateInstrument = new WatchlistItem(watchlist, instrumentId, "NVDA_ALT", null);
        assertThatThrownBy(() -> watchlistItemRepository.saveAndFlush(duplicateInstrument))
            .isInstanceOf(DataIntegrityViolationException.class);
        entityManager.clear();

        Watchlist persistedWatchlist = watchlistRepository.findById(watchlist.getId()).orElseThrow();
        WatchlistItem duplicateSymbol = new WatchlistItem(persistedWatchlist, UUID.randomUUID(), "NVDA", null);
        assertThatThrownBy(() -> watchlistItemRepository.saveAndFlush(duplicateSymbol))
            .isInstanceOf(DataIntegrityViolationException.class);
    }

    @Test
    void rejectsInvalidAlertThresholdAndMissingTargetBinding() {
        UUID userId = UUID.randomUUID();

        AlertRule zeroPriceThreshold = new AlertRule(
            userId,
            AlertTargetType.SYMBOL,
            null,
            "AAPL",
            null,
            AlertRuleType.PRICE_ABOVE,
            BigDecimal.ZERO,
            true,
            null
        );
        assertThatThrownBy(() -> alertRuleRepository.saveAndFlush(zeroPriceThreshold))
            .isInstanceOf(DataIntegrityViolationException.class);
        entityManager.clear();

        AlertRule missingPortfolioTargetId = new AlertRule(
            userId,
            AlertTargetType.PORTFOLIO,
            null,
            null,
            null,
            AlertRuleType.PERCENT_CHANGE,
            new BigDecimal("5.0000"),
            true,
            null
        );
        assertThatThrownBy(() -> alertRuleRepository.saveAndFlush(missingPortfolioTargetId))
            .isInstanceOf(DataIntegrityViolationException.class);
    }
}
