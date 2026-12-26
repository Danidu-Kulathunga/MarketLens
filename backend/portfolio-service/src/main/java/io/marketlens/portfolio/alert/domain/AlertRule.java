package io.marketlens.portfolio.alert.domain;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.EnumType;
import jakarta.persistence.Enumerated;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.PrePersist;
import jakarta.persistence.PreUpdate;
import jakarta.persistence.Table;
import java.math.BigDecimal;
import java.time.Instant;
import java.util.Locale;
import java.util.UUID;

@Entity
@Table(name = "alert_rules")
public class AlertRule {

    @Id
    @GeneratedValue(strategy = GenerationType.UUID)
    private UUID id;

    @Column(name = "user_id", nullable = false)
    private UUID userId;

    @Enumerated(EnumType.STRING)
    @Column(name = "target_type", nullable = false, length = 20)
    private AlertTargetType targetType;

    @Column(name = "instrument_id")
    private UUID instrumentId;

    @Column(length = 32)
    private String symbol;

    @Column(name = "target_id")
    private UUID targetId;

    @Enumerated(EnumType.STRING)
    @Column(name = "rule_type", nullable = false, length = 20)
    private AlertRuleType ruleType;

    @Column(name = "threshold_value", nullable = false, precision = 18, scale = 4)
    private BigDecimal thresholdValue;

    @Column(nullable = false)
    private boolean enabled = true;

    @Column(length = 300)
    private String notes;

    @Column(name = "created_at", nullable = false, updatable = false)
    private Instant createdAt;

    @Column(name = "updated_at", nullable = false)
    private Instant updatedAt;

    protected AlertRule() {}

    public AlertRule(
        UUID userId,
        AlertTargetType targetType,
        UUID instrumentId,
        String symbol,
        UUID targetId,
        AlertRuleType ruleType,
        BigDecimal thresholdValue,
        boolean enabled,
        String notes
    ) {
        this.userId = userId;
        this.targetType = targetType;
        this.instrumentId = instrumentId;
        this.symbol = symbol;
        this.targetId = targetId;
        this.ruleType = ruleType;
        this.thresholdValue = thresholdValue;
        this.enabled = enabled;
        this.notes = notes;
    }

    @PrePersist
    void onCreate() {
        normalize();
        Instant now = Instant.now();
        this.createdAt = now;
        this.updatedAt = now;
    }

    @PreUpdate
    void onUpdate() {
        normalize();
        this.updatedAt = Instant.now();
    }

    private void normalize() {
        if (this.symbol != null) {
            this.symbol = this.symbol.trim().toUpperCase(Locale.ROOT);
        }
        if (this.notes != null) {
            this.notes = this.notes.trim();
        }
    }

    public UUID getId() {
        return id;
    }

    public UUID getUserId() {
        return userId;
    }

    public AlertTargetType getTargetType() {
        return targetType;
    }

    public void setTargetType(AlertTargetType targetType) {
        this.targetType = targetType;
    }

    public UUID getInstrumentId() {
        return instrumentId;
    }

    public void setInstrumentId(UUID instrumentId) {
        this.instrumentId = instrumentId;
    }

    public String getSymbol() {
        return symbol;
    }

    public void setSymbol(String symbol) {
        this.symbol = symbol;
    }

    public UUID getTargetId() {
        return targetId;
    }

    public void setTargetId(UUID targetId) {
        this.targetId = targetId;
    }

    public AlertRuleType getRuleType() {
        return ruleType;
    }

    public void setRuleType(AlertRuleType ruleType) {
        this.ruleType = ruleType;
    }

    public BigDecimal getThresholdValue() {
        return thresholdValue;
    }

    public void setThresholdValue(BigDecimal thresholdValue) {
        this.thresholdValue = thresholdValue;
    }

    public boolean isEnabled() {
        return enabled;
    }

    public void setEnabled(boolean enabled) {
        this.enabled = enabled;
    }

    public String getNotes() {
        return notes;
    }

    public void setNotes(String notes) {
        this.notes = notes;
    }

    public Instant getCreatedAt() {
        return createdAt;
    }

    public Instant getUpdatedAt() {
        return updatedAt;
    }
}
