package io.marketlens.portfolio.watchlist.web;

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
import io.marketlens.portfolio.watchlist.domain.Watchlist;
import io.marketlens.portfolio.watchlist.repository.WatchlistItemRepository;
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
class WatchlistControllerTest {

    @Autowired
    private MockMvc mockMvc;

    @Autowired
    private ObjectMapper objectMapper;

    @Autowired
    private WatchlistRepository watchlistRepository;

    @Autowired
    private WatchlistItemRepository watchlistItemRepository;

    private UUID analystA;
    private UUID analystB;
    private String tokenA;
    private String tokenB;

    @BeforeEach
    void setUp() {
        watchlistItemRepository.deleteAll();
        watchlistRepository.deleteAll();
        analystA = UUID.randomUUID();
        analystB = UUID.randomUUID();
        tokenA = TestJwtHelper.bearerToken(analystA, "a@marketlens.io", AuthUser.ROLE_ANALYST);
        tokenB = TestJwtHelper.bearerToken(analystB, "b@marketlens.io", AuthUser.ROLE_ANALYST);
    }

    @Test
    void fullWatchlistAndItemsLifecycleWithEnrichedPrices() throws Exception {
        // 1. Create watchlist
        MvcResult createResult = mockMvc.perform(
            post("/api/v1/watchlists")
                .header("Authorization", tokenA)
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"name\":\"  CSE Leaders  \"}")
        )
            .andExpect(status().isCreated())
            .andExpect(jsonPath("$.status").value("success"))
            .andExpect(jsonPath("$.data.name").value("CSE Leaders"))
            .andExpect(jsonPath("$.data.itemsCount").value(0))
            .andReturn();

        JsonNode created = objectMapper.readTree(createResult.getResponse().getContentAsString());
        UUID watchlistId = UUID.fromString(created.path("data").path("id").asText());

        // 2. Add symbol -> enriched with latest price, change, % change from M1 stub
        mockMvc.perform(
            post("/api/v1/watchlists/{id}/items", watchlistId)
                .header("Authorization", tokenA)
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"symbol\":\"jkh.n0000\",\"notes\":\"Blue chip watch\"}")
        )
            .andExpect(status().isCreated())
            .andExpect(jsonPath("$.data.symbol").value("JKH.N0000"))
            .andExpect(jsonPath("$.data.currentPrice").value(198.5))
            .andExpect(jsonPath("$.data.change").value(6.0))
            .andExpect(jsonPath("$.data.changePercent").value(3.12))
            .andExpect(jsonPath("$.data.priceStale").value(false));

        // 3. List watchlists returns enriched items
        mockMvc.perform(get("/api/v1/watchlists").header("Authorization", tokenA))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.length()").value(1))
            .andExpect(jsonPath("$.data[0].itemsCount").value(1))
            .andExpect(jsonPath("$.data[0].items[0].symbol").value("JKH.N0000"))
            .andExpect(jsonPath("$.data[0].items[0].currentPrice").value(198.5));

        // 4. Rename watchlist
        mockMvc.perform(
            put("/api/v1/watchlists/{id}", watchlistId)
                .header("Authorization", tokenA)
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"name\":\"Sri Lanka Blue Chips\"}")
        )
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.name").value("Sri Lanka Blue Chips"))
            .andExpect(jsonPath("$.data.itemsCount").value(1));

        // 5. Remove symbol
        mockMvc.perform(delete("/api/v1/watchlists/{id}/items/{sym}", watchlistId, "jkh.n0000").header("Authorization", tokenA))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.deleted").value(true))
            .andExpect(jsonPath("$.data.symbol").value("JKH.N0000"));

        // 6. Delete watchlist
        mockMvc.perform(delete("/api/v1/watchlists/{id}", watchlistId).header("Authorization", tokenA))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.deleted").value(true));

        assertThat(watchlistRepository.findById(watchlistId)).isEmpty();
    }

    @Test
    void rejectsDuplicateItemsDuplicateNamesAndUnknownSymbols() throws Exception {
        Watchlist wl = watchlistRepository.saveAndFlush(new Watchlist(analystA, "Tech Radar"));

        // Duplicate watchlist name (case-insensitive) -> 409 DUPLICATE_NAME
        mockMvc.perform(
            post("/api/v1/watchlists")
                .header("Authorization", tokenA)
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"name\":\"tech radar\"}")
        )
            .andExpect(status().isConflict())
            .andExpect(jsonPath("$.error.code").value("DUPLICATE_NAME"));

        // Unknown symbol -> 400 INVALID_SYMBOL
        mockMvc.perform(
            post("/api/v1/watchlists/{id}/items", wl.getId())
                .header("Authorization", tokenA)
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"symbol\":\"UNKNOWN_TICKER\"}")
        )
            .andExpect(status().isBadRequest())
            .andExpect(jsonPath("$.error.code").value("INVALID_SYMBOL"));

        // Add AAPL once -> 201
        mockMvc.perform(
            post("/api/v1/watchlists/{id}/items", wl.getId())
                .header("Authorization", tokenA)
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"symbol\":\"AAPL\"}")
        )
            .andExpect(status().isCreated());

        // Add AAPL again -> 409 DUPLICATE_WATCHLIST_ITEM
        mockMvc.perform(
            post("/api/v1/watchlists/{id}/items", wl.getId())
                .header("Authorization", tokenA)
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"symbol\":\"aapl\"}")
        )
            .andExpect(status().isConflict())
            .andExpect(jsonPath("$.error.code").value("DUPLICATE_WATCHLIST_ITEM"));
    }

    @Test
    void enforcesOwnershipOnWatchlistEndpoints() throws Exception {
        Watchlist wl = watchlistRepository.saveAndFlush(new Watchlist(analystA, "Private Watch"));

        mockMvc.perform(get("/api/v1/watchlists").header("Authorization", tokenB))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.length()").value(0));

        mockMvc.perform(get("/api/v1/watchlists/{id}", wl.getId()).header("Authorization", tokenB))
            .andExpect(status().isForbidden())
            .andExpect(jsonPath("$.error.code").value("FORBIDDEN"));

        mockMvc.perform(
            post("/api/v1/watchlists/{id}/items", wl.getId())
                .header("Authorization", tokenB)
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"symbol\":\"AAPL\"}")
        )
            .andExpect(status().isForbidden())
            .andExpect(jsonPath("$.error.code").value("FORBIDDEN"));

        mockMvc.perform(delete("/api/v1/watchlists/{id}", wl.getId()).header("Authorization", tokenB))
            .andExpect(status().isForbidden())
            .andExpect(jsonPath("$.error.code").value("FORBIDDEN"));
    }

    @Test
    void exposesWatchlistEndpointsInOpenApiDocs() throws Exception {
        mockMvc.perform(get("/v3/api-docs"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.paths['/api/v1/watchlists']").exists())
            .andExpect(jsonPath("$.paths['/api/v1/watchlists/{watchlistId}/items']").exists());
    }
}
