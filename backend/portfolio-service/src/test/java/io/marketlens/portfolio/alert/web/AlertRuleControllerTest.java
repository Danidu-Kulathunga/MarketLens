package io.marketlens.portfolio.alert.web;

import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.delete;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.patch;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.put;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import io.marketlens.portfolio.alert.repository.AlertRuleRepository;
import io.marketlens.portfolio.common.TestJwtHelper;
import io.marketlens.portfolio.common.security.AuthUser;
import io.marketlens.portfolio.portfolio.domain.Portfolio;
import io.marketlens.portfolio.portfolio.repository.PortfolioRepository;
import io.marketlens.portfolio.watchlist.domain.Watchlist;
import io.marketlens.portfolio.watchlist.repository.WatchlistRepository;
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

@SpringBootTest
@AutoConfigureMockMvc
@ActiveProfiles("test")
class AlertRuleControllerTest {

    @Autowired
    private MockMvc mockMvc;

    @Autowired
    private ObjectMapper objectMapper;

    @Autowired
    private AlertRuleRepository alertRuleRepository;

    @Autowired
    private PortfolioRepository portfolioRepository;

    @Autowired
    private WatchlistRepository watchlistRepository;

    private UUID analystA;
    private UUID analystB;
    private String tokenA;
    private String tokenB;
    private Portfolio portfolioA;
    private Watchlist watchlistA;

    @BeforeEach
    void setUp() {
        alertRuleRepository.deleteAll();
        portfolioRepository.deleteAll();
        watchlistRepository.deleteAll();
        analystA = UUID.randomUUID();
        analystB = UUID.randomUUID();
        tokenA = TestJwtHelper.bearerToken(analystA, "a@marketlens.io", AuthUser.ROLE_ANALYST);
        tokenB = TestJwtHelper.bearerToken(analystB, "b@marketlens.io", AuthUser.ROLE_ANALYST);
        portfolioA = portfolioRepository.saveAndFlush(new Portfolio(analystA, "Core", null, "USD"));
        watchlistA = watchlistRepository.saveAndFlush(new Watchlist(analystA, "Radar"));
    }

    @Test
    void fullAlertCrudAndEnableDisableAcrossSymbolWatchlistAndPortfolioTargets() throws Exception {
        // 1. Create SYMBOL PRICE_ABOVE alert
        MvcResult createResult = mockMvc.perform(
            post("/api/v1/alerts")
                .header("Authorization", tokenA)
                .contentType(MediaType.APPLICATION_JSON)
                .content("""
                    {
                      "targetType": "SYMBOL",
                      "symbol": "aapl",
                      "ruleType": "PRICE_ABOVE",
                      "thresholdValue": 230.00,
                      "notes": "Breakout watch"
                    }
                    """)
        )
            .andExpect(status().isCreated())
            .andExpect(jsonPath("$.data.targetType").value("SYMBOL"))
            .andExpect(jsonPath("$.data.symbol").value("AAPL"))
            .andExpect(jsonPath("$.data.ruleType").value("PRICE_ABOVE"))
            .andExpect(jsonPath("$.data.thresholdValue").value(230.0))
            .andExpect(jsonPath("$.data.enabled").value(true))
            .andReturn();

        JsonNode created = objectMapper.readTree(createResult.getResponse().getContentAsString());
        UUID alertId = UUID.fromString(created.path("data").path("id").asText());

        // 2. Create WATCHLIST PERCENT_CHANGE alert
        mockMvc.perform(
            post("/api/v1/alerts")
                .header("Authorization", tokenA)
                .contentType(MediaType.APPLICATION_JSON)
                .content("""
                    {
                      "targetType": "WATCHLIST",
                      "targetId": "%s",
                      "ruleType": "PERCENT_CHANGE",
                      "thresholdValue": -5.0
                    }
                    """.formatted(watchlistA.getId()))
        )
            .andExpect(status().isCreated())
            .andExpect(jsonPath("$.data.targetType").value("WATCHLIST"))
            .andExpect(jsonPath("$.data.targetId").value(watchlistA.getId().toString()));

        // 3. Create PORTFOLIO PERCENT_CHANGE alert
        mockMvc.perform(
            post("/api/v1/alerts")
                .header("Authorization", tokenA)
                .contentType(MediaType.APPLICATION_JSON)
                .content("""
                    {
                      "targetType": "PORTFOLIO",
                      "targetId": "%s",
                      "ruleType": "PERCENT_CHANGE",
                      "thresholdValue": 3.5
                    }
                    """.formatted(portfolioA.getId()))
        )
            .andExpect(status().isCreated())
            .andExpect(jsonPath("$.data.targetType").value("PORTFOLIO"));

        // 4. List returns all 3 rules for analystA
        mockMvc.perform(get("/api/v1/alerts").header("Authorization", tokenA))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.length()").value(3));

        // 5. Disable via PATCH /status
        mockMvc.perform(
            patch("/api/v1/alerts/{id}/status", alertId)
                .header("Authorization", tokenA)
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"enabled\":false}")
        )
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.enabled").value(false));

        // 6. Update rule threshold & ruleType
        mockMvc.perform(
            put("/api/v1/alerts/{id}", alertId)
                .header("Authorization", tokenA)
                .contentType(MediaType.APPLICATION_JSON)
                .content("""
                    {
                      "targetType": "SYMBOL",
                      "symbol": "MSFT",
                      "ruleType": "PRICE_BELOW",
                      "thresholdValue": 400.00,
                      "enabled": true,
                      "notes": "Dip buy level"
                    }
                    """)
        )
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.symbol").value("MSFT"))
            .andExpect(jsonPath("$.data.ruleType").value("PRICE_BELOW"))
            .andExpect(jsonPath("$.data.thresholdValue").value(400.0))
            .andExpect(jsonPath("$.data.enabled").value(true));

        // 7. Delete rule
        mockMvc.perform(delete("/api/v1/alerts/{id}", alertId).header("Authorization", tokenA))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.deleted").value(true));

        assertThat(alertRuleRepository.findById(alertId)).isEmpty();
    }

    @Test
    void validatesThresholdsSymbolsAndTargetOwnership() throws Exception {
        // Price rule with threshold <= 0 -> 400 VALIDATION_ERROR
        mockMvc.perform(
            post("/api/v1/alerts")
                .header("Authorization", tokenA)
                .contentType(MediaType.APPLICATION_JSON)
                .content("""
                    {
                      "targetType": "SYMBOL",
                      "symbol": "AAPL",
                      "ruleType": "PRICE_BELOW",
                      "thresholdValue": 0
                    }
                    """)
        )
            .andExpect(status().isBadRequest())
            .andExpect(jsonPath("$.error.code").value("VALIDATION_ERROR"));

        // PERCENT_CHANGE with threshold == 0 -> 400 VALIDATION_ERROR
        mockMvc.perform(
            post("/api/v1/alerts")
                .header("Authorization", tokenA)
                .contentType(MediaType.APPLICATION_JSON)
                .content("""
                    {
                      "targetType": "SYMBOL",
                      "symbol": "AAPL",
                      "ruleType": "PERCENT_CHANGE",
                      "thresholdValue": 0
                    }
                    """)
        )
            .andExpect(status().isBadRequest())
            .andExpect(jsonPath("$.error.code").value("VALIDATION_ERROR"));

        // Unknown symbol -> 400 INVALID_SYMBOL
        mockMvc.perform(
            post("/api/v1/alerts")
                .header("Authorization", tokenA)
                .contentType(MediaType.APPLICATION_JSON)
                .content("""
                    {
                      "targetType": "SYMBOL",
                      "symbol": "UNKNOWN_TICKER",
                      "ruleType": "PRICE_ABOVE",
                      "thresholdValue": 100
                    }
                    """)
        )
            .andExpect(status().isBadRequest())
            .andExpect(jsonPath("$.error.code").value("INVALID_SYMBOL"));

        // User B cannot create an alert targeting User A's portfolio -> 403 FORBIDDEN
        mockMvc.perform(
            post("/api/v1/alerts")
                .header("Authorization", tokenB)
                .contentType(MediaType.APPLICATION_JSON)
                .content("""
                    {
                      "targetType": "PORTFOLIO",
                      "targetId": "%s",
                      "ruleType": "PERCENT_CHANGE",
                      "thresholdValue": 5.0
                    }
                    """.formatted(portfolioA.getId()))
        )
            .andExpect(status().isForbidden())
            .andExpect(jsonPath("$.error.code").value("FORBIDDEN"));
    }

    @Test
    void enforcesOwnershipOnExistingAlertRulesAndExposesOpenApiDocs() throws Exception {
        MvcResult createResult = mockMvc.perform(
            post("/api/v1/alerts")
                .header("Authorization", tokenA)
                .contentType(MediaType.APPLICATION_JSON)
                .content("""
                    {
                      "targetType": "SYMBOL",
                      "symbol": "AAPL",
                      "ruleType": "PRICE_ABOVE",
                      "thresholdValue": 250
                    }
                    """)
        )
            .andExpect(status().isCreated())
            .andReturn();

        UUID alertId = UUID.fromString(
            objectMapper.readTree(createResult.getResponse().getContentAsString()).path("data").path("id").asText()
        );

        // User B cannot view, toggle, or delete User A's alert rule
        mockMvc.perform(get("/api/v1/alerts/{id}", alertId).header("Authorization", tokenB))
            .andExpect(status().isForbidden())
            .andExpect(jsonPath("$.error.code").value("FORBIDDEN"));

        mockMvc.perform(
            patch("/api/v1/alerts/{id}/status", alertId)
                .header("Authorization", tokenB)
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"enabled\":false}")
        )
            .andExpect(status().isForbidden())
            .andExpect(jsonPath("$.error.code").value("FORBIDDEN"));

        mockMvc.perform(delete("/api/v1/alerts/{id}", alertId).header("Authorization", tokenB))
            .andExpect(status().isForbidden())
            .andExpect(jsonPath("$.error.code").value("FORBIDDEN"));

        // OpenAPI spec documents alert endpoints
        mockMvc.perform(get("/v3/api-docs"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.paths['/api/v1/alerts']").exists())
            .andExpect(jsonPath("$.paths['/api/v1/alerts/{alertId}/status']").exists());
    }
}
