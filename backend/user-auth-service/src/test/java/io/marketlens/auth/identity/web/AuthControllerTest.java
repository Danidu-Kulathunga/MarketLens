package io.marketlens.auth.identity.web;

import io.marketlens.auth.identity.exception.AccountDeactivatedException;
import io.marketlens.auth.identity.exception.DuplicateEmailException;
import io.marketlens.auth.identity.exception.InvalidCredentialsException;
import io.marketlens.auth.identity.exception.InvalidTokenException;
import io.marketlens.auth.identity.exception.TokenExpiredException;
import io.marketlens.auth.identity.service.AuthService;
import io.marketlens.auth.identity.service.TokenClaims;
import io.marketlens.auth.identity.web.dto.LoginResponse;
import io.marketlens.auth.identity.web.dto.UserSummary;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.http.MediaType;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.ResultActions;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;

import java.time.Instant;
import java.util.UUID;

import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

/** API-level tests: no Spring context and no database, so they run in CI. */
class AuthControllerTest {

    private static final String BASE = "/api/v1/auth";

    private AuthService authService;
    private MockMvc mvc;
    private final UUID userId = UUID.randomUUID();
    private final UserSummary user = new UserSummary(userId, "a@example.com", "Alex Silva", "ROLE_ANALYST");
    private final LoginResponse tokens = new LoginResponse("access-jwt", "refresh-opaque", "Bearer", 900, user);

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

    private void authenticateAs(UUID id) {
        when(authService.authenticate(any())).thenReturn(new TokenClaims(id, "a@example.com", "ROLE_ANALYST", Instant.now().plusSeconds(60)));
    }

    // ---------- register ----------

    @Test
    void registerReturns201InTheSuccessEnvelopeWithoutAnyPassword() throws Exception {
        when(authService.register(any())).thenReturn(tokens);

        postJson(BASE + "/register", registerJson("a@example.com", "Passw0rd1", "Alex", "Silva"))
                .andExpect(status().isCreated())
                .andExpect(jsonPath("$.status").value("success"))
                .andExpect(jsonPath("$.meta.version").value("v1"))
                .andExpect(jsonPath("$.data.accessToken").value("access-jwt"))
                .andExpect(jsonPath("$.data.refreshToken").value("refresh-opaque"))
                .andExpect(jsonPath("$.data.user.role").value("ROLE_ANALYST"))
                .andExpect(jsonPath("$.data.user.fullName").value("Alex Silva"))
                .andExpect(jsonPath("$.data.password").doesNotExist())
                .andExpect(jsonPath("$.data.user.password").doesNotExist());
    }

    @Test
    void registerRejectsInvalidEmail() throws Exception {
        postJson(BASE + "/register", registerJson("not-an-email", "Passw0rd1", "Alex", "Silva"))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.status").value("error"))
                .andExpect(jsonPath("$.error.code").value("VALIDATION_ERROR"))
                .andExpect(jsonPath("$.error.details[?(@.field=='email')]").exists());
        verify(authService, never()).register(any());
    }

    @Test
    void registerRejectsWeakPasswordAndNeverEchoesIt() throws Exception {
        ResultActions result = postJson(BASE + "/register", registerJson("a@example.com", "weak", "Alex", "Silva"))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.error.details[?(@.field=='password')]").exists());

        String body = result.andReturn().getResponse().getContentAsString();
        assertFalse(body.contains("\"weak\""));
    }

    @Test
    void registerRejectsMissingRequiredFields() throws Exception {
        postJson(BASE + "/register", "{}")
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.error.details[?(@.field=='email')]").exists())
                .andExpect(jsonPath("$.error.details[?(@.field=='password')]").exists())
                .andExpect(jsonPath("$.error.details[?(@.field=='firstName')]").exists())
                .andExpect(jsonPath("$.error.details[?(@.field=='lastName')]").exists());
    }

    @Test
    void registerRejectsMalformedJson() throws Exception {
        postJson(BASE + "/register", "{not json")
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.error.code").value("VALIDATION_ERROR"));
    }

    @Test
    void registerDuplicateEmailReturns409() throws Exception {
        when(authService.register(any())).thenThrow(new DuplicateEmailException());

        postJson(BASE + "/register", registerJson("dup@example.com", "Passw0rd1", "Alex", "Silva"))
                .andExpect(status().isConflict())
                .andExpect(jsonPath("$.error.code").value("EMAIL_ALREADY_EXISTS"));
    }

    @Test
    void registerIgnoresARoleSentByTheClient() throws Exception {
        when(authService.register(any())).thenReturn(tokens);

        // RegisterRequest has no role field at all, so a role in the body cannot reach the service
        postJson(BASE + "/register",
                "{\"email\":\"a@example.com\",\"password\":\"Passw0rd1\",\"firstName\":\"A\",\"lastName\":\"B\",\"role\":\"ROLE_ADMIN\"}")
                .andExpect(status().isCreated())
                .andExpect(jsonPath("$.data.user.role").value("ROLE_ANALYST"));
    }

    // ---------- login ----------

    @Test
    void loginReturnsTokensAndUser() throws Exception {
        when(authService.login(any())).thenReturn(tokens);

        postJson(BASE + "/login", "{\"email\":\"a@example.com\",\"password\":\"Passw0rd1\"}")
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.status").value("success"))
                .andExpect(jsonPath("$.data.tokenType").value("Bearer"))
                .andExpect(jsonPath("$.data.expiresIn").value(900));
    }

    @Test
    void loginBadCredentialsIsGeneric401() throws Exception {
        when(authService.login(any())).thenThrow(new InvalidCredentialsException());

        postJson(BASE + "/login", "{\"email\":\"a@example.com\",\"password\":\"Wrong1234\"}")
                .andExpect(status().isUnauthorized())
                .andExpect(jsonPath("$.error.code").value("INVALID_CREDENTIALS"))
                .andExpect(jsonPath("$.error.message").value("Invalid email or password"));
    }

    @Test
    void loginDeactivatedAccountIs403() throws Exception {
        when(authService.login(any())).thenThrow(new AccountDeactivatedException());

        postJson(BASE + "/login", "{\"email\":\"a@example.com\",\"password\":\"Passw0rd1\"}")
                .andExpect(status().isForbidden())
                .andExpect(jsonPath("$.error.code").value("FORBIDDEN"));
    }

    @Test
    void loginRejectsMissingFields() throws Exception {
        postJson(BASE + "/login", "{}")
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.error.details[?(@.field=='email')]").exists())
                .andExpect(jsonPath("$.error.details[?(@.field=='password')]").exists());
    }

    // ---------- refresh ----------

    @Test
    void refreshReturnsNewTokens() throws Exception {
        when(authService.refresh("old-refresh")).thenReturn(tokens);

        postJson(BASE + "/refresh", "{\"refreshToken\":\"old-refresh\"}")
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.data.refreshToken").value("refresh-opaque"));
    }

    @Test
    void refreshWithAnInvalidTokenIsUnauthenticated() throws Exception {
        when(authService.refresh(any())).thenThrow(new InvalidTokenException());

        postJson(BASE + "/refresh", "{\"refreshToken\":\"bad\"}")
                .andExpect(status().isUnauthorized())
                .andExpect(jsonPath("$.error.code").value("UNAUTHENTICATED"));
    }

    @Test
    void refreshRequiresATokenInTheBody() throws Exception {
        postJson(BASE + "/refresh", "{}")
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.error.code").value("VALIDATION_ERROR"));
    }

    // ---------- logout ----------

    @Test
    void logoutRevokesTheRefreshTokenOfTheAuthenticatedUser() throws Exception {
        authenticateAs(userId);

        mvc.perform(post(BASE + "/logout").header("Authorization", "Bearer access-jwt")
                        .contentType(MediaType.APPLICATION_JSON).content("{\"refreshToken\":\"refresh-opaque\"}"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.status").value("success"));
        verify(authService).logout(userId, "refresh-opaque");
    }

    @Test
    void logoutWithoutABodyRevokesEverything() throws Exception {
        authenticateAs(userId);

        mvc.perform(post(BASE + "/logout").header("Authorization", "Bearer access-jwt"))
                .andExpect(status().isOk());
        verify(authService).logout(userId, null);
    }

    @Test
    void logoutWithAnExpiredAccessTokenIsTokenExpired() throws Exception {
        when(authService.authenticate(any())).thenThrow(new TokenExpiredException());

        mvc.perform(post(BASE + "/logout").header("Authorization", "Bearer old"))
                .andExpect(status().isUnauthorized())
                .andExpect(jsonPath("$.error.code").value("TOKEN_EXPIRED"));
        verify(authService, never()).logout(any(), any());
    }

    @Test
    void logoutWithoutAHeaderIsUnauthenticated() throws Exception {
        when(authService.authenticate(any())).thenThrow(new InvalidTokenException());

        mvc.perform(post(BASE + "/logout"))
                .andExpect(status().isUnauthorized())
                .andExpect(jsonPath("$.error.code").value("UNAUTHENTICATED"));
    }

    // ---------- me ----------

    @Test
    void meReturnsTheCurrentUser() throws Exception {
        authenticateAs(userId);
        when(authService.me(userId)).thenReturn(user);

        mvc.perform(get(BASE + "/me").header("Authorization", "Bearer access-jwt"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.data.user.email").value("a@example.com"))
                .andExpect(jsonPath("$.data.user.fullName").value("Alex Silva"));
    }

    @Test
    void meWithoutATokenIsUnauthenticated() throws Exception {
        when(authService.authenticate(any())).thenThrow(new InvalidTokenException());

        mvc.perform(get(BASE + "/me"))
                .andExpect(status().isUnauthorized())
                .andExpect(jsonPath("$.error.code").value("UNAUTHENTICATED"));
    }
}
