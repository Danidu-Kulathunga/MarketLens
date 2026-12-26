package io.marketlens.portfolio.watchlist.repository;

import io.marketlens.portfolio.watchlist.domain.WatchlistItem;
import java.util.List;
import java.util.Optional;
import java.util.UUID;
import org.springframework.data.jpa.repository.JpaRepository;

public interface WatchlistItemRepository extends JpaRepository<WatchlistItem, UUID> {

    List<WatchlistItem> findAllByWatchlistIdOrderByAddedAtAsc(UUID watchlistId);

    Optional<WatchlistItem> findByWatchlistIdAndSymbolIgnoreCase(UUID watchlistId, String symbol);

    boolean existsByWatchlistIdAndSymbolIgnoreCase(UUID watchlistId, String symbol);

    boolean existsByWatchlistIdAndInstrumentId(UUID watchlistId, UUID instrumentId);
}
