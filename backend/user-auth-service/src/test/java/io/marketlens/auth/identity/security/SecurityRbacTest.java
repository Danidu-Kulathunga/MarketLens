package io.marketlens.auth.identity.security;

import io.marketlens.auth.identity.config.JwtProperties;
import io.marketlens.auth.identity.service.JwtService;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.WebMvcTest;
import org.springframework.boot.test.context.TestConfiguration;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Import;
import org.springframework.http.MediaType;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.ResultActions;
import org.springframework.test.web.servlet.request.MockHttpServletRequestBuilder;

import java.util.UUID;

import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

/**
 * RBAC tests: real HTTP calls through the real security filter chain, one per role, with no frontend involved.
 * Tokens are issued by the real JwtService, exactly like the auth service does.
 */
@WebMvcTest(controllers = RbacProbeController.class)
@Import(SecurityConfig.class)
class SecurityRbacTest {

    private static final String SECRET = "test-secret-test-secret-test-secret-123";
    private static final String ANALYST = "ROLE_ANALYST";
    private static final String DATA_MANAGER = "ROLE_DATA_MANAGER";
    private static final String ADMIN = "ROLE_ADMIN";

    @TestConfiguration
    static class TestBeans {
        @Bean
        JwtService jwtService() {
            return new JwtService(new JwtProperties(SECRET, 900, 604800));
        }
    }

    @Autowired MockMvc mvc;
    @Autowired JwtService jwt;

    private String bearer(String role) {
        return "Bearer " + jwt.generateAccessToken(UUID.randomUUID(), "user@example.com", role);
    }

    private ResultActions call(String url, String authorization) throws Exception {
        MockHttpServletRequestBuilder request = get(url);
        if (authorization != null) {
            request.header("Authorization", authorization);
        }
        return mvc.perform(request);
    }

    private void assertNotBlocked(ResultActions result) {
        int status = result.andReturn().getResponse().getStatus();
        assertTrue(status != 401 && status != 403, "expected the request to pass security, status was " + status);
    }

    // ---------- public endpoints ----------

    @Test
    void healthRegisterLoginAndRefreshNeedNoToken() throws Exception {
        assertNotBlocked(call("/health", null));
        for (String path : new String[]{"/api/v1/auth/register", "/api/v1/auth/login", "/api/v1/auth/refresh"}) {
            assertNotBlocked(mvc.perform(post(path).contentType(MediaType.APPLICATION_JSON).content("{}")));
        }
    }

    @Test
    void publicEndpointsIgnoreABadTokenInTheHeader() throws Exception {
        String expired = "Bearer " + new JwtService(new JwtProperties(SECRET, -60, 604800))
                .generateAccessToken(UUID.randomUUID(), "user@example.com", ANALYST);

        assertNotBlocked(mvc.perform(post("/api/v1/auth/login").header("Authorization", expired)
                .contentType(MediaType.APPLICATION_JSON).content("{}")));
        assertNotBlocked(call("/health", "Bearer garbage"));
    }

    // ---------- 401: no usable token ----------

    @Test
    void protectedEndpointsWithoutATokenAre401Unauthenticated() throws Exception {
        for (String path : new String[]{"/api/v1/auth/me", "/api/v1/other/probe", "/api/v1/admin/probe", "/api/v1/api-keys/probe"}) {
            call(path, null)
                    .andExpect(status().isUnauthorized())
                    .andExpect(jsonPath("$.status").value("error"))
                    .andExpect(jsonPath("$.error.code").value("UNAUTHENTICATED"))
                    .andExpect(jsonPath("$.meta.version").value("v1"));
        }
        mvc.perform(post("/api/v1/auth/logout"))
                .andExpect(status().isUnauthorized())
                .andExpect(jsonPath("$.error.code").value("UNAUTHENTICATED"));
    }

    @Test
    void expiredTokenIs401TokenExpired() throws Exception {
        String expired = "Bearer " + new JwtService(new JwtProperties(SECRET, -60, 604800))
                .generateAccessToken(UUID.randomUUID(), "user@example.com", ANALYST);

        call("/api/v1/other/probe", expired)
                .andExpect(status().isUnauthorized())
                .andExpect(jsonPath("$.error.code").value("TOKEN_EXPIRED"));
    }

    @Test
    void malformedWrongSecretAndWrongSchemeAre401Unauthenticated() throws Exception {
        String wrongSecret = "Bearer " + new JwtService(new JwtProperties("another-secret-another-secret-12345", 900, 604800))
                .generateAccessToken(UUID.randomUUID(), "user@example.com", ADMIN);

        for (String header : new String[]{"Bearer not-a-jwt", wrongSecret, "Basic dXNlcjpwYXNz", "Token abc"}) {
            call("/api/v1/other/probe", header)
                    .andExpect(status().isUnauthorized())
                    .andExpect(jsonPath("$.error.code").value("UNAUTHENTICATED"));
        }
    }

    // ---------- 403 vs 200: role rules per endpoint group ----------

    @Test
    void adminEndpointsAllowOnlyAdmin() throws Exception {
        call("/api/v1/admin/probe", bearer(ADMIN)).andExpect(status().isOk());
        call("/api/v1/admin/probe", bearer(ANALYST))
                .andExpect(status().isForbidden())
                .andExpect(jsonPath("$.error.code").value("FORBIDDEN"));
        call("/api/v1/admin/probe", bearer(DATA_MANAGER))
                .andExpect(status().isForbidden())
                .andExpect(jsonPath("$.error.code").value("FORBIDDEN"));
    }

    @Test
    void apiKeyEndpointsAllowAnalystAndAdminButNotDataManager() throws Exception {
        call("/api/v1/api-keys/probe", bearer(ANALYST)).andExpect(status().isOk());
        call("/api/v1/api-keys/probe", bearer(ADMIN)).andExpect(status().isOk());
        call("/api/v1/api-keys/probe", bearer(DATA_MANAGER))
                .andExpect(status().isForbidden())
                .andExpect(jsonPath("$.error.code").value("FORBIDDEN"));
    }

    @Test
    void otherEndpointsAllowAnyAuthenticatedRole() throws Exception {
        for (String role : new String[]{ANALYST, DATA_MANAGER, ADMIN}) {
            call("/api/v1/other/probe", bearer(role))
                    .andExpect(status().isOk())
                    .andExpect(jsonPath("$.role").value(role));
        }
    }

    // ---------- the user id reaches the controller ----------

    @Test
    void controllersReceiveTheUserIdAndRoleFromTheToken() throws Exception {
        UUID id = UUID.randomUUID();
        String token = "Bearer " + jwt.generateAccessToken(id, "alex@example.com", DATA_MANAGER);

        call("/api/v1/other/probe", token)
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.id").value(id.toString()))
                .andExpect(jsonPath("$.email").value("alex@example.com"))
                .andExpect(jsonPath("$.role").value(DATA_MANAGER));
    }
}
