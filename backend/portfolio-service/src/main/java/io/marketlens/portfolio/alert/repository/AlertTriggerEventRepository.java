package io.marketlens.portfolio.alert.repository;

import io.marketlens.portfolio.alert.domain.AlertTriggerEvent;
import java.util.List;
import java.util.UUID;
import org.springframework.data.jpa.repository.JpaRepository;

public interface AlertTriggerEventRepository extends JpaRepository<AlertTriggerEvent, UUID> {

    List<AlertTriggerEvent> findAllByUserIdOrderByTriggeredAtDesc(UUID userId);

    List<AlertTriggerEvent> findAllByAlertRuleIdOrderByTriggeredAtDesc(UUID alertRuleId);
}
