package io.marketlens.portfolio.watchlist.domain;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.FetchType;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.JoinColumn;
import jakarta.persistence.ManyToOne;
import jakarta.persistence.PrePersist;
import jakarta.persistence.Table;
import java.time.Instant;
import java.util.Locale;
import java.util.UUID;

@Entity
@Table(name = "watchlist_items")
public class WatchlistItem {

    @Id
    @GeneratedValue(strategy = GenerationType.UUID)
    private UUID id;

    @ManyToOne(fetch = FetchType.LAZY, optional = false)
    @JoinColumn(name = "watchlist_id", nullable = false)
    private Watchlist watchlist;

    @Column(name = "instrument_id")
    private UUID instrumentId;

    @Column(nullable = false, length = 32)
    private String symbol;

    @Column(length = 300)
    private String notes;

    @Column(name = "added_at", nullable = false, updatable = false)
    private Instant addedAt;

    protected WatchlistItem() {}

    public WatchlistItem(Watchlist watchlist, UUID instrumentId, String symbol, String notes) {
        this.watchlist = watchlist;
        this.instrumentId = instrumentId;
        this.symbol = symbol;
        this.notes = notes;
    }

    @PrePersist
    void onCreate() {
        if (this.symbol != null) {
            this.symbol = this.symbol.trim().toUpperCase(Locale.ROOT);
        }
        if (this.notes != null) {
            this.notes = this.notes.trim();
        }
        this.addedAt = Instant.now();
    }

    public UUID getId() {
        return id;
    }

    public Watchlist getWatchlist() {
        return watchlist;
    }

    public UUID getInstrumentId() {
        return instrumentId;
    }

    public String getSymbol() {
        return symbol;
    }

    public String getNotes() {
        return notes;
    }

    public void setNotes(String notes) {
        this.notes = notes;
    }

    public Instant getAddedAt() {
        return addedAt;
    }
}
