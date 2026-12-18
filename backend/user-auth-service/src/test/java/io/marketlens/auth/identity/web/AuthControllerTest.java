package io.marketlens.auth.identity.web;

import io.marketlens.auth.identity.exception.AccountDeactivatedException;
import io.marketlens.auth.identity.exception.DuplicateEmailException;
import io.marketlens.auth.identity.exception.InvalidCredentialsException;
import io.marketlens.auth.identity.exception.InvalidTokenException;
import io.marketlens.auth.identity.security.AuthUser;
import io.marketlens.auth.identity.security.AuthenticatedUser;
import io.marketlens.auth.identity.service.AuthService;
import io.marketlens.auth.identity.web.dto.LoginResponse;
import io.marketlens.auth.identity.web.dto.UserSummary;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.core.MethodParameter;
import org.springframework.http.MediaType;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.ResultActions;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;
import org.springframework.web.bind.support.WebDataBinderFactory;
import org.springframework.web.context.request.NativeWebRequest;
import org.springframework.web.method.support.HandlerMethodArgumentResolver;
import org.springframework.web.method.support.ModelAndViewContainer;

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

/**
 * Controller tests: no Spring context and no database. The security filter has its own tests (SecurityRbacTest);
 * here a fixed user stands in for the authenticated caller of /logout and /me.
 */
class AuthControllerTest {

    private static final String BASE = "/api/v1/auth";

    private AuthService authService;
    private MockMvc mvc;
    private final UUID userId = UUID.randomUUID();
    private final AuthUser authUser = new AuthUser(userId.toString(), "a@example.com", "ROLE_ANALYST");
    private final UserSummary user = new UserSummary(userId, "a@example.com", "Alex Silva", "ROLE_ANALYST");
    private final LoginResponse tokens = new LoginResponse("access-jwt", "refresh-opaque", "Bearer", 900, user);

    @BeforeEach
    void setUp() {
        authService = mock(AuthService.class);
        mvc = MockMvcBuilders.standaloneSetup(new AuthController(authService))
                .setControllerAdvice(new GlobalExceptionHandler())
                .setCustomArgumentResolvers(fixedUser(authUser))
                .build();
    }

    private static HandlerMethodArgumentResolver fixedUser(AuthUser authUser) {
        return new HandlerMethodArgumentResolver() {
            @Override
            public boolean supportsParameter(MethodParameter parameter) {
                return parameter.hasParameterAnnotation(AuthenticatedUser.class);
            }

            @Override
            public Object resolveArgument(MethodParameter parameter, ModelAndViewContainer mavContainer,
                                          NativeWebRequest webRequest, WebDataBinderFactory binderFactory) {
                return authUser;
            }
        };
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

    // ---------- logout and me (the caller comes from the security filter, here a fixed user) ----------

    @Test
    void logoutRevokesTheRefreshTokenOfTheAuthenticatedUser() throws Exception {
        postJson(BASE + "/logout", "{\"refreshToken\":\"refresh-opaque\"}")
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.status").value("success"));
        verify(authService).logout(userId, "refresh-opaque");
    }

    @Test
    void logoutWithoutABodyRevokesEverything() throws Exception {
        mvc.perform(post(BASE + "/logout"))
                .andExpect(status().isOk());
        verify(authService).logout(userId, null);
    }

    @Test
    void meReturnsTheCurrentUser() throws Exception {
        when(authService.me(userId)).thenReturn(user);

        mvc.perform(get(BASE + "/me"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.data.user.email").value("a@example.com"))
                .andExpect(jsonPath("$.data.user.fullName").value("Alex Silva"));
    }
}
