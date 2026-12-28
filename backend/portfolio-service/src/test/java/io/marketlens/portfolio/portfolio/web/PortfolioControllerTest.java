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
import io.marketlens.portfolio.portfolio.domain.PortfolioHolding;
import io.marketlens.portfolio.portfolio.repository.PortfolioHoldingRepository;
import io.marketlens.portfolio.portfolio.repository.PortfolioRepository;
import java.math.BigDecimal;
import java.time.Instant;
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
 * Full-stack MockMvc integration tests for Portfolio CRUD, real HS256 JWT validation,
 * RBAC, per-user ownership isolation, cascade deletes, and OpenAPI docs.
 */
@SpringBootTest
@AutoConfigureMockMvc
@ActiveProfiles("test")
class PortfolioControllerTest {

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

    @BeforeEach
    void setUp() {
        holdingRepository.deleteAll();
        portfolioRepository.deleteAll();
        analystA = UUID.randomUUID();
        analystB = UUID.randomUUID();
        tokenA = TestJwtHelper.bearerToken(analystA, "analyst.a@marketlens.io", AuthUser.ROLE_ANALYST);
        tokenB = TestJwtHelper.bearerToken(analystB, "analyst.b@marketlens.io", AuthUser.ROLE_ANALYST);
    }

    @Test
    void fullCrudLifecycleAndCascadeDeleteForOwnedPortfolio() throws Exception {
        // 1. Create
        MvcResult createResult = mockMvc.perform(
            post("/api/v1/portfolios")
                .header("Authorization", tokenA)
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"name\":\"  Core Tech  \",\"description\":\"Growth picks\",\"currency\":\"usd\"}")
        )
            .andExpect(status().isCreated())
            .andExpect(jsonPath("$.status").value("success"))
            .andExpect(jsonPath("$.data.name").value("Core Tech"))
            .andExpect(jsonPath("$.data.currency").value("USD"))
            .andExpect(jsonPath("$.data.holdingsCount").value(0))
            .andExpect(jsonPath("$.meta.version").value("v1"))
            .andReturn();

        JsonNode created = objectMapper.readTree(createResult.getResponse().getContentAsString());
        UUID portfolioId = UUID.fromString(created.path("data").path("id").asText());

        // Seed a holding so we verify holdingsCount & cascade delete
        Portfolio entity = portfolioRepository.findById(portfolioId).orElseThrow();
        holdingRepository.saveAndFlush(
            new PortfolioHolding(
                entity,
                null,
                "AAPL",
                new BigDecimal("10.000000"),
                new BigDecimal("180.0000"),
                LocalDate.of(2026, 6, 1),
                null
            )
        );

        // 2. List (only analystA's portfolios)
        mockMvc.perform(get("/api/v1/portfolios").header("Authorization", tokenA))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.length()").value(1))
            .andExpect(jsonPath("$.data[0].id").value(portfolioId.toString()))
            .andExpect(jsonPath("$.data[0].holdingsCount").value(1));

        // 3. Get single
        mockMvc.perform(get("/api/v1/portfolios/{id}", portfolioId).header("Authorization", tokenA))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.name").value("Core Tech"))
            .andExpect(jsonPath("$.data.holdingsCount").value(1));

        // 4. Rename / update
        mockMvc.perform(
            put("/api/v1/portfolios/{id}", portfolioId)
                .header("Authorization", tokenA)
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"name\":\"Core Tech & AI\",\"description\":\"Updated thesis\",\"currency\":\"LKR\"}")
        )
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.name").value("Core Tech & AI"))
            .andExpect(jsonPath("$.data.currency").value("LKR"));

        // 5. Delete cascades child holding
        mockMvc.perform(delete("/api/v1/portfolios/{id}", portfolioId).header("Authorization", tokenA))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.deleted").value(true))
            .andExpect(jsonPath("$.data.deletedHoldingsCount").value(1));

        assertThat(portfolioRepository.findById(portfolioId)).isEmpty();
        assertThat(holdingRepository.findAllByPortfolioIdOrderByCreatedAtAsc(portfolioId)).isEmpty();
    }

    @Test
    void enforcesOwnershipIsolationBetweenUsers() throws Exception {
        Portfolio saved = portfolioRepository.saveAndFlush(new Portfolio(analystA, "Analyst A Portfolio", null, "USD"));

        // User B list does not include User A's portfolio
        mockMvc.perform(get("/api/v1/portfolios").header("Authorization", tokenB))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.length()").value(0));

        // User B cannot GET, PUT, or DELETE User A's portfolio
        mockMvc.perform(get("/api/v1/portfolios/{id}", saved.getId()).header("Authorization", tokenB))
            .andExpect(status().isForbidden())
            .andExpect(jsonPath("$.error.code").value("FORBIDDEN"));

        mockMvc.perform(
            put("/api/v1/portfolios/{id}", saved.getId())
                .header("Authorization", tokenB)
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"name\":\"Hijacked\",\"currency\":\"USD\"}")
        )
            .andExpect(status().isForbidden())
            .andExpect(jsonPath("$.error.code").value("FORBIDDEN"));

        mockMvc.perform(delete("/api/v1/portfolios/{id}", saved.getId()).header("Authorization", tokenB))
            .andExpect(status().isForbidden())
            .andExpect(jsonPath("$.error.code").value("FORBIDDEN"));

        // User B MAY create a portfolio with the same name (uniqueness is per user)
        mockMvc.perform(
            post("/api/v1/portfolios")
                .header("Authorization", tokenB)
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"name\":\"Analyst A Portfolio\",\"currency\":\"USD\"}")
        )
            .andExpect(status().isCreated());
    }

    @Test
    void enforcesJwtAuthenticationAndRoleAccessRules() throws Exception {
        // Missing token -> 401 UNAUTHENTICATED
        mockMvc.perform(get("/api/v1/portfolios"))
            .andExpect(status().isUnauthorized())
            .andExpect(jsonPath("$.error.code").value("UNAUTHENTICATED"));

        // Expired token -> 401 TOKEN_EXPIRED
        String expired = TestJwtHelper.expiredBearerToken(analystA, "a@marketlens.io", AuthUser.ROLE_ANALYST);
        mockMvc.perform(get("/api/v1/portfolios").header("Authorization", expired))
            .andExpect(status().isUnauthorized())
            .andExpect(jsonPath("$.error.code").value("TOKEN_EXPIRED"));

        // Bad signature -> 401 UNAUTHENTICATED
        String badSig = "Bearer " + TestJwtHelper.sign(
            analystA,
            "a@marketlens.io",
            AuthUser.ROLE_ANALYST,
            "wrong-secret-0123456789abcdefghijklmnopqrstuvwxyz",
            TestJwtHelper.TEST_ISSUER,
            Instant.now().plusSeconds(600)
        );
        mockMvc.perform(get("/api/v1/portfolios").header("Authorization", badSig))
            .andExpect(status().isUnauthorized())
            .andExpect(jsonPath("$.error.code").value("UNAUTHENTICATED"));

        // Non-analyst roles (ADMIN, DATA_MANAGER) -> 403 FORBIDDEN per AUTH_CONTRACT §1.1
        String adminToken = TestJwtHelper.bearerToken(UUID.randomUUID(), "admin@marketlens.io", AuthUser.ROLE_ADMIN);
        mockMvc.perform(get("/api/v1/portfolios").header("Authorization", adminToken))
            .andExpect(status().isForbidden())
            .andExpect(jsonPath("$.error.code").value("FORBIDDEN"));
    }

    @Test
    void validatesInputAndRejectsDuplicateNamesPerUser() throws Exception {
        // Blank name + invalid currency -> 400 VALIDATION_ERROR
        mockMvc.perform(
            post("/api/v1/portfolios")
                .header("Authorization", tokenA)
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"name\":\"   \",\"currency\":\"123\"}")
        )
            .andExpect(status().isBadRequest())
            .andExpect(jsonPath("$.error.code").value("VALIDATION_ERROR"))
            .andExpect(jsonPath("$.error.details").isArray());

        // Case-insensitive duplicate name for same user -> 409 DUPLICATE_NAME
        portfolioRepository.saveAndFlush(new Portfolio(analystA, "Income Fund", null, "USD"));
        mockMvc.perform(
            post("/api/v1/portfolios")
                .header("Authorization", tokenA)
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"name\":\"income fund\",\"currency\":\"USD\"}")
        )
            .andExpect(status().isConflict())
            .andExpect(jsonPath("$.error.code").value("DUPLICATE_NAME"));

        // Nonexistent ID -> 404 NOT_FOUND
        mockMvc.perform(get("/api/v1/portfolios/{id}", UUID.randomUUID()).header("Authorization", tokenA))
            .andExpect(status().isNotFound())
            .andExpect(jsonPath("$.error.code").value("NOT_FOUND"));
    }

    @Test
    void exposesOpenApiSpecificationForPortfolioEndpoints() throws Exception {
        mockMvc.perform(get("/v3/api-docs"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.paths['/api/v1/portfolios']").exists())
            .andExpect(jsonPath("$.paths['/api/v1/portfolios/{portfolioId}']").exists());
    }
}
