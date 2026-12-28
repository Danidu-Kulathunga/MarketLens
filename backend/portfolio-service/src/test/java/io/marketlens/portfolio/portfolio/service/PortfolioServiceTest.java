package io.marketlens.portfolio.portfolio.service;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

import io.marketlens.portfolio.common.exception.ApiException;
import io.marketlens.portfolio.portfolio.domain.Portfolio;
import io.marketlens.portfolio.portfolio.dto.CreatePortfolioRequest;
import io.marketlens.portfolio.portfolio.dto.DeletePortfolioResponse;
import io.marketlens.portfolio.portfolio.dto.PortfolioResponse;
import io.marketlens.portfolio.portfolio.dto.UpdatePortfolioRequest;
import io.marketlens.portfolio.portfolio.repository.PortfolioHoldingRepository;
import io.marketlens.portfolio.portfolio.repository.PortfolioRepository;
import java.util.List;
import java.util.Optional;
import java.util.UUID;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;
import org.springframework.http.HttpStatus;
import org.springframework.test.util.ReflectionTestUtils;

@ExtendWith(MockitoExtension.class)
class PortfolioServiceTest {

    @Mock
    private PortfolioRepository portfolioRepository;

    @Mock
    private PortfolioHoldingRepository holdingRepository;

    private PortfolioService portfolioService;

    @BeforeEach
    void setUp() {
        portfolioService = new PortfolioService(portfolioRepository, holdingRepository);
    }

    @Test
    void createPortfolioNormalizesFieldsAndDefaultsCurrency() {
        UUID userId = UUID.randomUUID();
        when(portfolioRepository.existsByUserIdAndNameIgnoreCase(userId, "Core Growth")).thenReturn(false);
        when(portfolioRepository.saveAndFlush(any(Portfolio.class))).thenAnswer(inv -> {
            Portfolio p = inv.getArgument(0);
            ReflectionTestUtils.setField(p, "id", UUID.randomUUID());
            return p;
        });

        PortfolioResponse response = portfolioService.createPortfolio(
            userId,
            new CreatePortfolioRequest("  Core Growth  ", "  Long term  ", null)
        );

        assertThat(response.id()).isNotNull();
        assertThat(response.name()).isEqualTo("Core Growth");
        assertThat(response.description()).isEqualTo("Long term");
        assertThat(response.currency()).isEqualTo("USD");
        assertThat(response.holdingsCount()).isZero();
    }

    @Test
    void createPortfolioRejectsDuplicateNameForSameUser() {
        UUID userId = UUID.randomUUID();
        when(portfolioRepository.existsByUserIdAndNameIgnoreCase(userId, "Dividend")).thenReturn(true);

        assertThatThrownBy(() -> portfolioService.createPortfolio(
            userId,
            new CreatePortfolioRequest("Dividend", null, "USD")
        ))
            .isInstanceOf(ApiException.class)
            .satisfies(ex -> {
                ApiException apiEx = (ApiException) ex;
                assertThat(apiEx.getStatus()).isEqualTo(HttpStatus.CONFLICT);
                assertThat(apiEx.getCode()).isEqualTo("DUPLICATE_NAME");
            });
    }

    @Test
    void getPortfolioRejectsAnotherUsersPortfolioWithForbidden() {
        UUID ownerId = UUID.randomUUID();
        UUID intruderId = UUID.randomUUID();
        UUID portfolioId = UUID.randomUUID();
        Portfolio owned = buildPortfolio(portfolioId, ownerId, "Private Fund", "USD");

        when(portfolioRepository.findById(portfolioId)).thenReturn(Optional.of(owned));

        assertThatThrownBy(() -> portfolioService.getPortfolio(intruderId, portfolioId))
            .isInstanceOf(ApiException.class)
            .satisfies(ex -> {
                ApiException apiEx = (ApiException) ex;
                assertThat(apiEx.getStatus()).isEqualTo(HttpStatus.FORBIDDEN);
                assertThat(apiEx.getCode()).isEqualTo("FORBIDDEN");
            });
    }

    @Test
    void getPortfolioReturnsNotFoundWhenMissing() {
        UUID userId = UUID.randomUUID();
        UUID missingId = UUID.randomUUID();
        when(portfolioRepository.findById(missingId)).thenReturn(Optional.empty());

        assertThatThrownBy(() -> portfolioService.getPortfolio(userId, missingId))
            .isInstanceOf(ApiException.class)
            .satisfies(ex -> {
                ApiException apiEx = (ApiException) ex;
                assertThat(apiEx.getStatus()).isEqualTo(HttpStatus.NOT_FOUND);
                assertThat(apiEx.getCode()).isEqualTo("NOT_FOUND");
            });
    }

    @Test
    void listPortfoliosReturnsOnlyCallerPortfoliosWithHoldingCounts() {
        UUID userId = UUID.randomUUID();
        UUID p1Id = UUID.randomUUID();
        Portfolio p1 = buildPortfolio(p1Id, userId, "CSE Equity", "LKR");

        when(portfolioRepository.findAllByUserIdOrderByCreatedAtAsc(userId)).thenReturn(List.of(p1));
        when(holdingRepository.countByPortfolioId(p1Id)).thenReturn(3L);

        List<PortfolioResponse> list = portfolioService.listPortfolios(userId);
        assertThat(list).hasSize(1);
        assertThat(list.get(0).name()).isEqualTo("CSE Equity");
        assertThat(list.get(0).holdingsCount()).isEqualTo(3L);
    }

    @Test
    void updatePortfolioChecksOwnershipAndDuplicateName() {
        UUID userId = UUID.randomUUID();
        UUID portfolioId = UUID.randomUUID();
        Portfolio existing = buildPortfolio(portfolioId, userId, "Old Name", "USD");

        when(portfolioRepository.findById(portfolioId)).thenReturn(Optional.of(existing));
        when(portfolioRepository.existsByUserIdAndNameIgnoreCaseAndIdNot(userId, "New Name", portfolioId))
            .thenReturn(false);
        when(portfolioRepository.saveAndFlush(existing)).thenReturn(existing);
        when(holdingRepository.countByPortfolioId(portfolioId)).thenReturn(2L);

        PortfolioResponse updated = portfolioService.updatePortfolio(
            userId,
            portfolioId,
            new UpdatePortfolioRequest("New Name", "Updated desc", "lkr")
        );

        assertThat(updated.name()).isEqualTo("New Name");
        assertThat(updated.description()).isEqualTo("Updated desc");
        assertThat(updated.currency()).isEqualTo("LKR");
        assertThat(updated.holdingsCount()).isEqualTo(2L);
    }

    @Test
    void deletePortfolioReturnsDeletedHoldingsCount() {
        UUID userId = UUID.randomUUID();
        UUID portfolioId = UUID.randomUUID();
        Portfolio existing = buildPortfolio(portfolioId, userId, "To Delete", "USD");

        when(portfolioRepository.findById(portfolioId)).thenReturn(Optional.of(existing));
        when(holdingRepository.countByPortfolioId(portfolioId)).thenReturn(4L);

        DeletePortfolioResponse response = portfolioService.deletePortfolio(userId, portfolioId);

        assertThat(response.id()).isEqualTo(portfolioId);
        assertThat(response.deletedHoldingsCount()).isEqualTo(4L);
        assertThat(response.deleted()).isTrue();
        verify(portfolioRepository).delete(existing);
        verify(portfolioRepository).flush();
    }

    private Portfolio buildPortfolio(UUID id, UUID userId, String name, String currency) {
        Portfolio p = new Portfolio(userId, name, null, currency);
        ReflectionTestUtils.setField(p, "id", id);
        return p;
    }
}
