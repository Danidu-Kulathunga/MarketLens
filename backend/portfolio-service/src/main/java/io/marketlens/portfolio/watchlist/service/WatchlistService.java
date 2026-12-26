package io.marketlens.portfolio.watchlist.service;

import io.marketlens.portfolio.client.MarketPriceClient;
import io.marketlens.portfolio.client.MarketQuote;
import io.marketlens.portfolio.common.dto.ApiErrorDetail;
import io.marketlens.portfolio.common.exception.ApiException;
import io.marketlens.portfolio.watchlist.domain.Watchlist;
import io.marketlens.portfolio.watchlist.domain.WatchlistItem;
import io.marketlens.portfolio.watchlist.dto.AddWatchlistItemRequest;
import io.marketlens.portfolio.watchlist.dto.CreateWatchlistRequest;
import io.marketlens.portfolio.watchlist.dto.DeleteWatchlistItemResponse;
import io.marketlens.portfolio.watchlist.dto.DeleteWatchlistResponse;
import io.marketlens.portfolio.watchlist.dto.UpdateWatchlistRequest;
import io.marketlens.portfolio.watchlist.dto.WatchlistItemResponse;
import io.marketlens.portfolio.watchlist.dto.WatchlistResponse;
import io.marketlens.portfolio.watchlist.repository.WatchlistItemRepository;
import io.marketlens.portfolio.watchlist.repository.WatchlistRepository;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.UUID;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/**
 * Domain service for watchlist CRUD, item membership validation, and M1 price enrichment.
 */
@Service
public class WatchlistService {

    private final WatchlistRepository watchlistRepository;
    private final WatchlistItemRepository watchlistItemRepository;
    private final MarketPriceClient marketPriceClient;

    public WatchlistService(
        WatchlistRepository watchlistRepository,
        WatchlistItemRepository watchlistItemRepository,
        MarketPriceClient marketPriceClient
    ) {
        this.watchlistRepository = watchlistRepository;
        this.watchlistItemRepository = watchlistItemRepository;
        this.marketPriceClient = marketPriceClient;
    }

    @Transactional(readOnly = true)
    public List<WatchlistResponse> listWatchlists(UUID userId) {
        List<Watchlist> watchlists = watchlistRepository.findAllByUserIdOrderByCreatedAtAsc(userId);
        Map<UUID, List<WatchlistItem>> itemsByWatchlist = new LinkedHashMap<>();

        for (Watchlist watchlist : watchlists) {
            itemsByWatchlist.put(
                watchlist.getId(),
                watchlistItemRepository.findAllByWatchlistIdOrderByAddedAtAsc(watchlist.getId())
            );
        }

        List<String> allSymbols = itemsByWatchlist.values().stream()
            .flatMap(List::stream)
            .map(WatchlistItem::getSymbol)
            .distinct()
            .toList();
        Map<String, MarketQuote> quotes = marketPriceClient.getQuotes(allSymbols);

        return watchlists.stream()
            .map(watchlist -> {
                List<WatchlistItemResponse> enriched = itemsByWatchlist.getOrDefault(watchlist.getId(), List.of())
                    .stream()
                    .map(item -> WatchlistItemResponse.from(item, quotes.get(item.getSymbol())))
                    .toList();
                return WatchlistResponse.from(watchlist, enriched);
            })
            .toList();
    }

    @Transactional(readOnly = true)
    public WatchlistResponse getWatchlist(UUID userId, UUID watchlistId) {
        Watchlist watchlist = requireOwnedWatchlist(userId, watchlistId);
        List<WatchlistItem> items = watchlistItemRepository.findAllByWatchlistIdOrderByAddedAtAsc(watchlistId);
        List<String> symbols = items.stream().map(WatchlistItem::getSymbol).distinct().toList();
        Map<String, MarketQuote> quotes = marketPriceClient.getQuotes(symbols);

        List<WatchlistItemResponse> enriched = items.stream()
            .map(item -> WatchlistItemResponse.from(item, quotes.get(item.getSymbol())))
            .toList();
        return WatchlistResponse.from(watchlist, enriched);
    }

    @Transactional
    public WatchlistResponse createWatchlist(UUID userId, CreateWatchlistRequest request) {
        String normalizedName = request.name().trim();
        if (watchlistRepository.existsByUserIdAndNameIgnoreCase(userId, normalizedName)) {
            throw ApiException.conflict(
                "DUPLICATE_NAME",
                "A watchlist named '" + normalizedName + "' already exists."
            );
        }

        Watchlist saved = watchlistRepository.saveAndFlush(new Watchlist(userId, normalizedName));
        return WatchlistResponse.from(saved, List.of());
    }

    @Transactional
    public WatchlistResponse updateWatchlist(UUID userId, UUID watchlistId, UpdateWatchlistRequest request) {
        Watchlist watchlist = requireOwnedWatchlist(userId, watchlistId);
        String normalizedName = request.name().trim();
        if (watchlistRepository.existsByUserIdAndNameIgnoreCaseAndIdNot(userId, normalizedName, watchlistId)) {
            throw ApiException.conflict(
                "DUPLICATE_NAME",
                "A watchlist named '" + normalizedName + "' already exists."
            );
        }

        watchlist.setName(normalizedName);
        Watchlist updated = watchlistRepository.saveAndFlush(watchlist);
        return getWatchlist(userId, updated.getId());
    }

    @Transactional
    public DeleteWatchlistResponse deleteWatchlist(UUID userId, UUID watchlistId) {
        Watchlist watchlist = requireOwnedWatchlist(userId, watchlistId);
        int itemsCount = watchlistItemRepository.findAllByWatchlistIdOrderByAddedAtAsc(watchlistId).size();
        String deletedName = watchlist.getName();

        watchlistRepository.delete(watchlist);
        watchlistRepository.flush();

        return new DeleteWatchlistResponse(watchlistId, deletedName, itemsCount, true);
    }

    @Transactional
    public WatchlistItemResponse addItem(UUID userId, UUID watchlistId, AddWatchlistItemRequest request) {
        Watchlist watchlist = requireOwnedWatchlist(userId, watchlistId);
        String normalizedSymbol = request.symbol().trim().toUpperCase(Locale.ROOT);

        MarketQuote quote = marketPriceClient.getQuote(normalizedSymbol)
            .orElseThrow(() -> ApiException.badRequest(
                "INVALID_SYMBOL",
                "Unknown ticker symbol '" + normalizedSymbol + "'.",
                List.of(new ApiErrorDetail("symbol", "Instrument '" + normalizedSymbol + "' was not found in MarketLens catalog"))
            ));

        if (watchlistItemRepository.existsByWatchlistIdAndSymbolIgnoreCase(watchlistId, quote.symbol())
            || (quote.instrumentId() != null
                && watchlistItemRepository.existsByWatchlistIdAndInstrumentId(watchlistId, quote.instrumentId()))) {
            throw ApiException.conflict(
                "DUPLICATE_WATCHLIST_ITEM",
                "Symbol '" + quote.symbol() + "' is already in this watchlist."
            );
        }

        WatchlistItem saved = watchlistItemRepository.saveAndFlush(
            new WatchlistItem(watchlist, quote.instrumentId(), quote.symbol(), normalizeOptionalText(request.notes()))
        );
        return WatchlistItemResponse.from(saved, quote);
    }

    @Transactional
    public DeleteWatchlistItemResponse removeItem(UUID userId, UUID watchlistId, String symbol) {
        requireOwnedWatchlist(userId, watchlistId);
        String normalizedSymbol = symbol == null ? "" : symbol.trim().toUpperCase(Locale.ROOT);

        WatchlistItem item = watchlistItemRepository.findByWatchlistIdAndSymbolIgnoreCase(watchlistId, normalizedSymbol)
            .orElseThrow(() -> ApiException.notFound(
                "Symbol '" + normalizedSymbol + "' was not found in this watchlist."
            ));

        watchlistItemRepository.delete(item);
        watchlistItemRepository.flush();
        return new DeleteWatchlistItemResponse(watchlistId, item.getSymbol(), true);
    }

    /**
     * Loads a watchlist by id and verifies ownership.
     * Returns 404 if missing, or 403 if owned by a different user.
     */
    @Transactional(readOnly = true)
    public Watchlist requireOwnedWatchlist(UUID userId, UUID watchlistId) {
        Watchlist watchlist = watchlistRepository.findById(watchlistId)
            .orElseThrow(() -> ApiException.notFound("Watchlist was not found."));
        if (!watchlist.getUserId().equals(userId)) {
            throw ApiException.forbidden("You do not have access to this watchlist.");
        }
        return watchlist;
    }

    private String normalizeOptionalText(String value) {
        if (value == null) {
            return null;
        }
        String trimmed = value.trim();
        return trimmed.isEmpty() ? null : trimmed;
    }
}
