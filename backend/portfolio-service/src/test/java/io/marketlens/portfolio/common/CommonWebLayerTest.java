package io.marketlens.portfolio.common;

import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.header;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import io.marketlens.portfolio.common.config.WebMvcConfig;
import io.marketlens.portfolio.common.dto.ApiResponse;
import io.marketlens.portfolio.common.exception.GlobalExceptionHandler;
import io.marketlens.portfolio.common.security.AuthUser;
import io.marketlens.portfolio.common.security.AuthenticatedUser;
import io.marketlens.portfolio.common.security.RequiresRole;
import io.marketlens.portfolio.common.web.RequestIdFilter;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.validation.Valid;
import jakarta.validation.constraints.NotBlank;
import java.util.Map;
import org.junit.jupiter.api.Nested;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.WebMvcTest;
import org.springframework.context.annotation.Import;
import org.springframework.http.MediaType;
import org.springframework.test.context.TestPropertySource;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RestController;

class CommonWebLayerTest {

    @RestController
    @RequiresRole(AuthUser.ROLE_ANALYST)
    static class TestProtectedController {

        record SamplePayload(@NotBlank(message = "name is required") String name) {}

        @GetMapping("/test-auth/me")
        public ApiResponse<Map<String, String>> me(
            @AuthenticatedUser AuthUser user,
            HttpServletRequest request
        ) {
            return ApiResponse.success(
                Map.of("id", user.id(), "role", user.role()),
                RequestIdFilter.resolve(request)
            );
        }

        @PostMapping("/test-auth/validate")
        public ApiResponse<String> validate(
            @AuthenticatedUser AuthUser user,
            @Valid @RequestBody SamplePayload payload,
            HttpServletRequest request
        ) {
            return ApiResponse.success(payload.name(), RequestIdFilter.resolve(request));
        }
    }

    @Nested
    @WebMvcTest(controllers = TestProtectedController.class)
    @Import({TestProtectedController.class, WebMvcConfig.class, GlobalExceptionHandler.class, RequestIdFilter.class})
    @TestPropertySource(properties = "marketlens.auth.stub-enabled=true")
    class WhenStubEnabled {

        @Autowired
        private MockMvc mockMvc;

        @Test
        void returnsCanonicalEnvelopeAndDefaultStubUser() throws Exception {
            mockMvc.perform(get("/test-auth/me").header("X-Request-Id", "req-test-123"))
                .andExpect(status().isOk())
                .andExpect(header().string("X-Request-Id", "req-test-123"))
                .andExpect(jsonPath("$.status").value("success"))
                .andExpect(jsonPath("$.data.id").value("00000000-0000-0000-0000-000000000001"))
                .andExpect(jsonPath("$.data.role").value("ROLE_ANALYST"))
                .andExpect(jsonPath("$.error").doesNotExist())
                .andExpect(jsonPath("$.meta.version").value("v1"))
                .andExpect(jsonPath("$.meta.requestId").value("req-test-123"));
        }

        @Test
        void rejectsUnknownStubRoleWithUnauthenticatedErrorEnvelope() throws Exception {
            mockMvc.perform(get("/test-auth/me").header("X-Debug-Role", "ROLE_HACKER"))
                .andExpect(status().isUnauthorized())
                .andExpect(jsonPath("$.status").value("error"))
                .andExpect(jsonPath("$.data").doesNotExist())
                .andExpect(jsonPath("$.error.code").value("UNAUTHENTICATED"))
                .andExpect(jsonPath("$.error.details").isArray())
                .andExpect(jsonPath("$.meta.version").value("v1"));
        }

        @Test
        void rejectsDisallowedRoleWithForbidden() throws Exception {
            mockMvc.perform(get("/test-auth/me").header("X-Debug-Role", "ROLE_DATA_MANAGER"))
                .andExpect(status().isForbidden())
                .andExpect(jsonPath("$.status").value("error"))
                .andExpect(jsonPath("$.error.code").value("FORBIDDEN"));
        }

        @Test
        void formatsBeanValidationErrorsUsingCanonicalDetailsArray() throws Exception {
            mockMvc.perform(
                post("/test-auth/validate")
                    .contentType(MediaType.APPLICATION_JSON)
                    .content("{\"name\":\"\"}")
            )
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.status").value("error"))
                .andExpect(jsonPath("$.error.code").value("VALIDATION_ERROR"))
                .andExpect(jsonPath("$.error.details[0].field").value("name"))
                .andExpect(jsonPath("$.error.details[0].issue").value("name is required"));
        }
    }

    @Nested
    @WebMvcTest(controllers = TestProtectedController.class)
    @Import({TestProtectedController.class, WebMvcConfig.class, GlobalExceptionHandler.class, RequestIdFilter.class})
    @TestPropertySource(properties = "marketlens.auth.stub-enabled=false")
    class WhenStubDisabled {

        @Autowired
        private MockMvc mockMvc;

        @Test
        void rejectsRequestsWithoutAuthenticatedPrincipal() throws Exception {
            mockMvc.perform(get("/test-auth/me").header("X-Debug-User-Id", "00000000-0000-0000-0000-000000000001"))
                .andExpect(status().isUnauthorized())
                .andExpect(jsonPath("$.status").value("error"))
                .andExpect(jsonPath("$.error.code").value("UNAUTHENTICATED"));
        }
    }
}
