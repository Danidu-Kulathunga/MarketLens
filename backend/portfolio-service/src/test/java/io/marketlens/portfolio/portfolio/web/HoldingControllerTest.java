package io.marketlens.portfolio.portfolio.web;

import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.delete;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.put;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import io.marketlens.portfolio.common.TestJwtHelper;
import io.marketlens.portfolio.common.security.AuthUser;
import io.marketlens.portfolio.portfolio.domain.Portfolio;
import io.marketlens.portfolio.portfolio.repository.PortfolioHoldingRepository;
import io.marketlens.portfolio.portfolio.repository.PortfolioRepository;
import java.time.LocalDate;
import java.util.UUID;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.http.MediaType;
import org.springframework.test.context.ActiveProfiles;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.MvcResult;

/**
 * Full-stack integration tests for Holdings CRUD, M1 symbol validation,
 * valuation calculations, atomic multi-holding batch transactions, and ownership isolation.
 */
@SpringBootTest
@AutoConfigureMockMvc
@ActiveProfiles("test")
class HoldingControllerTest {

    @Autowired
    private MockMvc mockMvc;

    @Autowired
    private ObjectMapper objectMapper;

    @Autowired
    private PortfolioRepository portfolioRepository;

    @Autowired
    private PortfolioHoldingRepository holdingRepository;

    private UUID analystA;
    private UUID analystB;
    private String tokenA;
    private String tokenB;
    private Portfolio portfolioA;

    @BeforeEach
    void setUp() {
        holdingRepository.deleteAll();
        portfolioRepository.deleteAll();
        analystA = UUID.randomUUID();
        analystB = UUID.randomUUID();
        tokenA = TestJwtHelper.bearerToken(analystA, "a@marketlens.io", AuthUser.ROLE_ANALYST);
        tokenB = TestJwtHelper.bearerToken(analystB, "b@marketlens.io", AuthUser.ROLE_ANALYST);
        portfolioA = portfolioRepository.saveAndFlush(new Portfolio(analystA, "Primary Portfolio", null, "USD"));
    }

    @Test
    void fullHoldingCrudLifecycleWithCalculatedValuationAndSummary() throws Exception {
        // 1. Add holding (AAPL stub price = 224.23; 100 @ 185.00 -> cost 18500, value 22423, gain 3923, +21.21%)
        MvcResult createResult = mockMvc.perform(
            post("/api/v1/portfolios/{id}/holdings", portfolioA.getId())
                .header("Authorization", tokenA)
                .contentType(MediaType.APPLICATION_JSON)
                .content("""
                    {
                      "symbol": "aapl",
                      "quantity": 100,
                      "avgPurchasePrice": 185.00,
                      "purchaseDate": "2026-06-15",
                      "notes": "Core long-term position"
                    }
                    """)
        )
            .andExpect(status().isCreated())
            .andExpect(jsonPath("$.status").value("success"))
            .andExpect(jsonPath("$.data.symbol").value("AAPL"))
            .andExpect(jsonPath("$.data.currentPrice").value(224.23))
            .andExpect(jsonPath("$.data.totalCost").value(18500.0))
            .andExpect(jsonPath("$.data.marketValue").value(22423.0))
            .andExpect(jsonPath("$.data.gainLoss").value(3923.0))
            .andExpect(jsonPath("$.data.returnPercent").value(21.21))
            .andExpect(jsonPath("$.data.priceStale").value(false))
            .andReturn();

        JsonNode created = objectMapper.readTree(createResult.getResponse().getContentAsString());
        UUID holdingId = UUID.fromString(created.path("data").path("id").asText());

        // 2. List holdings + portfolio summary
        mockMvc.perform(get("/api/v1/portfolios/{id}/holdings", portfolioA.getId()).header("Authorization", tokenA))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.portfolioId").value(portfolioA.getId().toString()))
            .andExpect(jsonPath("$.data.summary.holdingsCount").value(1))
            .andExpect(jsonPath("$.data.summary.totalInvestment").value(18500.0))
            .andExpect(jsonPath("$.data.summary.currentValue").value(22423.0))
            .andExpect(jsonPath("$.data.summary.unrealizedGainLoss").value(3923.0))
            .andExpect(jsonPath("$.data.summary.returnPercent").value(21.21))
            .andExpect(jsonPath("$.data.holdings.length()").value(1));

        // 3. Update holding
        mockMvc.perform(
            put("/api/v1/portfolios/{pid}/holdings/{hid}", portfolioA.getId(), holdingId)
                .header("Authorization", tokenA)
                .contentType(MediaType.APPLICATION_JSON)
                .content("""
                    {
                      "quantity": 50,
                      "avgPurchasePrice": 200.00,
                      "purchaseDate": "2026-07-01",
                      "notes": "Trimmed half"
                    }
                    """)
        )
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.symbol").value("AAPL"))
            .andExpect(jsonPath("$.data.totalCost").value(10000.0))
            .andExpect(jsonPath("$.data.marketValue").value(11211.5))
            .andExpect(jsonPath("$.data.gainLoss").value(1211.5))
            .andExpect(jsonPath("$.data.returnPercent").value(12.12));

        // 4. Delete holding
        mockMvc.perform(
            delete("/api/v1/portfolios/{pid}/holdings/{hid}", portfolioA.getId(), holdingId)
                .header("Authorization", tokenA)
        )
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.deleted").value(true))
            .andExpect(jsonPath("$.data.symbol").value("AAPL"));

        assertThat(holdingRepository.countByPortfolioId(portfolioA.getId())).isZero();
    }

    @Test
    void batchSavePersistsAllOrRollsBackAtomicallyOnInvalidSymbol() throws Exception {
        // Partial failure: AAPL is valid, UNKNOWN_XYZ is invalid -> whole batch MUST roll back
        mockMvc.perform(
            post("/api/v1/portfolios/{id}/holdings/batch", portfolioA.getId())
                .header("Authorization", tokenA)
                .contentType(MediaType.APPLICATION_JSON)
                .content("""
                    {
                      "holdings": [
                        {
                          "symbol": "AAPL",
                          "quantity": 10,
                          "avgPurchasePrice": 180.00,
                          "purchaseDate": "2026-06-01"
                        },
                        {
                          "symbol": "UNKNOWN_XYZ",
                          "quantity": 5,
                          "avgPurchasePrice": 50.00,
                          "purchaseDate": "2026-06-02"
                        }
                      ]
                    }
                    """)
        )
            .andExpect(status().isBadRequest())
            .andExpect(jsonPath("$.error.code").value("INVALID_SYMBOL"));

        // Verify atomic rollback: zero holdings persisted
        assertThat(holdingRepository.countByPortfolioId(portfolioA.getId())).isZero();

        // Valid multi-holding batch succeeds and persists all rows
        mockMvc.perform(
            post("/api/v1/portfolios/{id}/holdings/batch", portfolioA.getId())
                .header("Authorization", tokenA)
                .contentType(MediaType.APPLICATION_JSON)
                .content("""
                    {
                      "holdings": [
                        {
                          "symbol": "AAPL",
                          "quantity": 10,
                          "avgPurchasePrice": 180.00,
                          "purchaseDate": "2026-06-01"
                        },
                        {
                          "symbol": "JKH.N0000",
                          "quantity": 100,
                          "avgPurchasePrice": 190.00,
                          "purchaseDate": "2026-06-02"
                        }
                      ]
                    }
                    """)
        )
            .andExpect(status().isCreated())
            .andExpect(jsonPath("$.data.length()").value(2));

        assertThat(holdingRepository.countByPortfolioId(portfolioA.getId())).isEqualTo(2);
    }

    @Test
    void validatesQuantityPriceFutureDateAndUnknownSymbol() throws Exception {
        String futureDate = LocalDate.now().plusDays(10).toString();

        // Quantity <= 0, negative price, future date -> 400 VALIDATION_ERROR
        mockMvc.perform(
            post("/api/v1/portfolios/{id}/holdings", portfolioA.getId())
                .header("Authorization", tokenA)
                .contentType(MediaType.APPLICATION_JSON)
                .content("""
                    {
                      "symbol": "AAPL",
                      "quantity": 0,
                      "avgPurchasePrice": -10,
                      "purchaseDate": "%s"
                    }
                    """.formatted(futureDate))
        )
            .andExpect(status().isBadRequest())
            .andExpect(jsonPath("$.error.code").value("VALIDATION_ERROR"))
            .andExpect(jsonPath("$.error.details.length()").value(3));

        // Unknown ticker symbol -> 400 INVALID_SYMBOL
        mockMvc.perform(
            post("/api/v1/portfolios/{id}/holdings", portfolioA.getId())
                .header("Authorization", tokenA)
                .contentType(MediaType.APPLICATION_JSON)
                .content("""
                    {
                      "symbol": "NOT_A_REAL_TICKER",
                      "quantity": 5,
                      "avgPurchasePrice": 100,
                      "purchaseDate": "2026-06-01"
                    }
                    """)
        )
            .andExpect(status().isBadRequest())
            .andExpect(jsonPath("$.error.code").value("INVALID_SYMBOL"));
    }

    @Test
    void enforcesOwnershipOnAllHoldingEndpoints() throws Exception {
        mockMvc.perform(get("/api/v1/portfolios/{id}/holdings", portfolioA.getId()).header("Authorization", tokenB))
            .andExpect(status().isForbidden())
            .andExpect(jsonPath("$.error.code").value("FORBIDDEN"));

        mockMvc.perform(
            post("/api/v1/portfolios/{id}/holdings", portfolioA.getId())
                .header("Authorization", tokenB)
                .contentType(MediaType.APPLICATION_JSON)
                .content("""
                    {
                      "symbol": "AAPL",
                      "quantity": 10,
                      "avgPurchasePrice": 150,
                      "purchaseDate": "2026-06-01"
                    }
                    """)
        )
            .andExpect(status().isForbidden())
            .andExpect(jsonPath("$.error.code").value("FORBIDDEN"));

        mockMvc.perform(
            delete("/api/v1/portfolios/{pid}/holdings/{hid}", portfolioA.getId(), UUID.randomUUID())
                .header("Authorization", tokenB)
        )
            .andExpect(status().isForbidden())
            .andExpect(jsonPath("$.error.code").value("FORBIDDEN"));
    }

    @Test
    void exposesHoldingsEndpointsInOpenApiDocs() throws Exception {
        mockMvc.perform(get("/v3/api-docs"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.paths['/api/v1/portfolios/{portfolioId}/holdings']").exists())
            .andExpect(jsonPath("$.paths['/api/v1/portfolios/{portfolioId}/holdings/batch']").exists());
    }
}
