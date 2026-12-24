package io.marketlens.portfolio.alert.repository;

import io.marketlens.portfolio.alert.domain.AlertRule;
import java.util.List;
import java.util.Optional;
import java.util.UUID;
import org.springframework.data.jpa.repository.JpaRepository;

public interface AlertRuleRepository extends JpaRepository<AlertRule, UUID> {

    List<AlertRule> findAllByUserIdOrderByCreatedAtDesc(UUID userId);

    Optional<AlertRule> findByIdAndUserId(UUID id, UUID userId);

    List<AlertRule> findAllByEnabledTrue();
}
