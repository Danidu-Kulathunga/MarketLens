package io.marketlens.portfolio.portfolio.repository;

import io.marketlens.portfolio.portfolio.domain.Transaction;
import java.util.List;
import java.util.UUID;
import org.springframework.data.jpa.repository.JpaRepository;

public interface TransactionRepository extends JpaRepository<Transaction, UUID> {

    List<Transaction> findAllByPortfolioIdOrderByExecutedAtDesc(UUID portfolioId);
}
