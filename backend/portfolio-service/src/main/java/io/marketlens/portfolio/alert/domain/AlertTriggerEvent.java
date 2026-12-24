package io.marketlens.portfolio.alert.domain;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.EnumType;
import jakarta.persistence.Enumerated;
import jakarta.persistence.FetchType;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.JoinColumn;
import jakarta.persistence.ManyToOne;
import jakarta.persistence.PrePersist;
import jakarta.persistence.Table;
import java.math.BigDecimal;
import java.time.Instant;
import java.util.Locale;
import java.util.UUID;

/**
 * Audit record emitted when an alert rule triggers (populated by the Sprint 2 evaluation engine).
 */
@Entity
@Table(name = "alert_trigger_events")
public class AlertTriggerEvent {

    @Id
    @GeneratedValue(strategy = GenerationType.UUID)
    private UUID id;

    @ManyToOne(fetch = FetchType.LAZY, optional = false)
    @JoinColumn(name = "alert_rule_id", nullable = false)
    private AlertRule alertRule;

    @Column(name = "user_id", nullable = false)
    private UUID userId;

    @Column(name = "instrument_id")
    private UUID instrumentId;

    @Column(nullable = false, length = 32)
    private String symbol;

    @Enumerated(EnumType.STRING)
    @Column(nullable = false, length = 20)
    private AlertRuleType condition;

    @Column(name = "threshold_value", nullable = false, precision = 18, scale = 4)
    private BigDecimal thresholdValue;

    @Column(name = "observed_value", nullable = false, precision = 18, scale = 4)
    private BigDecimal observedValue;

    @Column(name = "triggered_at", nullable = false, updatable = false)
    private Instant triggeredAt;

    protected AlertTriggerEvent() {}

    public AlertTriggerEvent(
        AlertRule alertRule,
        UUID userId,
        UUID instrumentId,
        String symbol,
        AlertRuleType condition,
        BigDecimal thresholdValue,
        BigDecimal observedValue,
        Instant triggeredAt
    ) {
        this.alertRule = alertRule;
        this.userId = userId;
        this.instrumentId = instrumentId;
        this.symbol = symbol;
        this.condition = condition;
        this.thresholdValue = thresholdValue;
        this.observedValue = observedValue;
        this.triggeredAt = triggeredAt == null ? Instant.now() : triggeredAt;
    }

    @PrePersist
    void onCreate() {
        if (this.symbol != null) {
            this.symbol = this.symbol.trim().toUpperCase(Locale.ROOT);
        }
        if (this.triggeredAt == null) {
            this.triggeredAt = Instant.now();
        }
    }

    public UUID getId() {
        return id;
    }

    public AlertRule getAlertRule() {
        return alertRule;
    }

    public UUID getUserId() {
        return userId;
    }

    public UUID getInstrumentId() {
        return instrumentId;
    }

    public String getSymbol() {
        return symbol;
    }

    public AlertRuleType getCondition() {
        return condition;
    }

    public BigDecimal getThresholdValue() {
        return thresholdValue;
    }

    public BigDecimal getObservedValue() {
        return observedValue;
    }

    public Instant getTriggeredAt() {
        return triggeredAt;
    }
}
