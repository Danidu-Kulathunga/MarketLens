package io.marketlens.auth.identity.web;

import io.marketlens.auth.identity.exception.AccountDeactivatedException;
import io.marketlens.auth.identity.exception.DuplicateEmailException;
import io.marketlens.auth.identity.exception.InvalidCredentialsException;
import io.marketlens.auth.identity.service.AuthService;
import io.marketlens.auth.identity.web.dto.LoginResponse;
import io.marketlens.auth.identity.web.dto.RegisterRequest;
import io.marketlens.auth.identity.web.dto.UserSummary;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;

import org.springframework.http.MediaType;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.ResultActions;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;

import java.util.UUID;

import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

/** API-level tests: no Spring context and no database, so they run in CI. */
class AuthControllerTest {

    private AuthService authService;
    private MockMvc mvc;

    @BeforeEach
    void setUp() {
        authService = mock(AuthService.class);
        mvc = MockMvcBuilders.standaloneSetup(new AuthController(authService))
                .setControllerAdvice(new GlobalExceptionHandler())
                .build();
    }

    private ResultActions postJson(String url, String json) throws Exception {
        return mvc.perform(post(url).contentType(MediaType.APPLICATION_JSON).content(json));
    }

    private static String registerJson(String email, String password, String first, String last) {
        return "{\"email\":\"" + email + "\",\"password\":\"" + password
                + "\",\"firstName\":\"" + first + "\",\"lastName\":\"" + last + "\"}";
    }

    // ---------- register ----------

    @Test
    void registerReturns201WithoutAnyPasswordField() throws Exception {
        when(authService.register(any())).thenReturn(new UserSummary(UUID.randomUUID(), "a@example.com", "ROLE_ANALYST"));

        postJson("/api/auth/register", registerJson("a@example.com", "Passw0rd1", "Alex", "Silva"))
                .andExpect(status().isCreated())
                .andExpect(jsonPath("$.email").value("a@example.com"))
                .andExpect(jsonPath("$.role").value("ROLE_ANALYST"))
                .andExpect(jsonPath("$.password").doesNotExist())
                .andExpect(jsonPath("$.passwordHash").doesNotExist());
    }

    @Test
    void registerRejectsInvalidEmail() throws Exception {
        postJson("/api/auth/register", registerJson("not-an-email", "Passw0rd1", "Alex", "Silva"))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("VALIDATION_ERROR"))
                .andExpect(jsonPath("$.fieldErrors.email").exists());
        verify(authService, never()).register(any());
    }

    @Test
    void registerRejectsWeakPasswordAndNeverEchoesIt() throws Exception {
        ResultActions result = postJson("/api/auth/register", registerJson("a@example.com", "weak", "Alex", "Silva"))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.fieldErrors.password").exists());

        String body = result.andReturn().getResponse().getContentAsString();
        assertFalse(body.contains("\"weak\""));
    }

    @Test
    void registerRejectsMissingRequiredFields() throws Exception {
        postJson("/api/auth/register", "{}")
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.fieldErrors.email").exists())
                .andExpect(jsonPath("$.fieldErrors.password").exists())
                .andExpect(jsonPath("$.fieldErrors.firstName").exists())
                .andExpect(jsonPath("$.fieldErrors.lastName").exists());
    }

    @Test
    void registerRejectsMalformedJson() throws Exception {
        postJson("/api/auth/register", "{not json")
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("VALIDATION_ERROR"));
    }

    @Test
    void registerDuplicateEmailReturns409() throws Exception {
        when(authService.register(any())).thenThrow(new DuplicateEmailException());

        postJson("/api/auth/register", registerJson("dup@example.com", "Passw0rd1", "Alex", "Silva"))
                .andExpect(status().isConflict())
                .andExpect(jsonPath("$.code").value("EMAIL_ALREADY_EXISTS"));
    }

    @Test
    void registerIgnoresARoleSentByTheClient() throws Exception {
        when(authService.register(any())).thenReturn(new UserSummary(UUID.randomUUID(), "a@example.com", "ROLE_ANALYST"));

        postJson("/api/auth/register",
                "{\"email\":\"a@example.com\",\"password\":\"Passw0rd1\",\"firstName\":\"A\",\"lastName\":\"B\",\"role\":\"ROLE_ADMIN\"}")
                .andExpect(status().isCreated())
                .andExpect(jsonPath("$.role").value("ROLE_ANALYST"));

        // RegisterRequest has no role field at all, so nothing about a role can reach the service
        ArgumentCaptor<RegisterRequest> captor = ArgumentCaptor.forClass(RegisterRequest.class);
        verify(authService).register(captor.capture());
        assertFalse(captor.getValue().toString().contains("ADMIN"));
    }

    // ---------- login ----------

    @Test
    void loginReturnsTokenAndUser() throws Exception {
        UserSummary user = new UserSummary(UUID.randomUUID(), "a@example.com", "ROLE_ANALYST");
        when(authService.login(any())).thenReturn(new LoginResponse("jwt-value", "Bearer", 3600, user));

        postJson("/api/auth/login", "{\"email\":\"a@example.com\",\"password\":\"Passw0rd1\"}")
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.accessToken").value("jwt-value"))
                .andExpect(jsonPath("$.tokenType").value("Bearer"))
                .andExpect(jsonPath("$.expiresIn").value(3600))
                .andExpect(jsonPath("$.user.role").value("ROLE_ANALYST"));
    }

    @Test
    void loginBadCredentialsIsGeneric401() throws Exception {
        when(authService.login(any())).thenThrow(new InvalidCredentialsException());

        postJson("/api/auth/login", "{\"email\":\"a@example.com\",\"password\":\"Wrong1234\"}")
                .andExpect(status().isUnauthorized())
                .andExpect(jsonPath("$.code").value("INVALID_CREDENTIALS"))
                .andExpect(jsonPath("$.message").value("Invalid email or password"));
    }

    @Test
    void loginDeactivatedAccountIs403() throws Exception {
        when(authService.login(any())).thenThrow(new AccountDeactivatedException());

        postJson("/api/auth/login", "{\"email\":\"a@example.com\",\"password\":\"Passw0rd1\"}")
                .andExpect(status().isForbidden())
                .andExpect(jsonPath("$.code").value("FORBIDDEN"));
    }

    @Test
    void loginRejectsMissingFields() throws Exception {
        postJson("/api/auth/login", "{}")
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.fieldErrors.email").exists())
                .andExpect(jsonPath("$.fieldErrors.password").exists());
    }
}
