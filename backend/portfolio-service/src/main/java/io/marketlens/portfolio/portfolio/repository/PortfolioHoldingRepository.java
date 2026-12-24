package io.marketlens.portfolio.portfolio.repository;

import io.marketlens.portfolio.portfolio.domain.PortfolioHolding;
import java.util.List;
import java.util.Optional;
import java.util.UUID;
import org.springframework.data.jpa.repository.JpaRepository;

public interface PortfolioHoldingRepository extends JpaRepository<PortfolioHolding, UUID> {

    List<PortfolioHolding> findAllByPortfolioIdOrderByCreatedAtAsc(UUID portfolioId);

    Optional<PortfolioHolding> findByIdAndPortfolioId(UUID id, UUID portfolioId);

    long countByPortfolioId(UUID portfolioId);
}
