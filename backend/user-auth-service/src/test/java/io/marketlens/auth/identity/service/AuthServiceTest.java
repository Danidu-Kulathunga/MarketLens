package io.marketlens.auth.identity.service;

import io.marketlens.auth.identity.config.JwtProperties;
import io.marketlens.auth.identity.domain.AccountStatus;
import io.marketlens.auth.identity.domain.RefreshToken;
import io.marketlens.auth.identity.domain.Role;
import io.marketlens.auth.identity.domain.User;
import io.marketlens.auth.identity.domain.UserProfile;
import io.marketlens.auth.identity.exception.AccountDeactivatedException;
import io.marketlens.auth.identity.exception.DuplicateEmailException;
import io.marketlens.auth.identity.exception.InvalidCredentialsException;
import io.marketlens.auth.identity.exception.InvalidTokenException;
import io.marketlens.auth.identity.exception.TokenExpiredException;
import io.marketlens.auth.identity.repository.RefreshTokenRepository;
import io.marketlens.auth.identity.repository.RoleRepository;
import io.marketlens.auth.identity.repository.UserRepository;
import io.marketlens.auth.identity.web.dto.LoginRequest;
import io.marketlens.auth.identity.web.dto.LoginResponse;
import io.marketlens.auth.identity.web.dto.RegisterRequest;
import io.marketlens.auth.identity.web.dto.UserSummary;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.ArgumentCaptor;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;
import org.mockito.junit.jupiter.MockitoSettings;
import org.mockito.quality.Strictness;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.security.crypto.bcrypt.BCryptPasswordEncoder;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.test.util.ReflectionTestUtils;

import java.time.OffsetDateTime;
import java.util.Optional;
import java.util.UUID;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

@ExtendWith(MockitoExtension.class)
@MockitoSettings(strictness = Strictness.LENIENT)
class AuthServiceTest {

    private static final String SECRET = "test-secret-test-secret-test-secret-123";
    private static final String PASSWORD = "Passw0rd1";

    @Mock UserRepository users;
    @Mock RoleRepository roles;
    @Mock RefreshTokenRepository refreshTokens;

    private final PasswordEncoder encoder = new BCryptPasswordEncoder(4);   // low cost = fast tests
    private JwtService jwt;
    private AuthService service;
    private Role analystRole;

    @BeforeEach
    void setUp() {
        jwt = new JwtService(new JwtProperties(SECRET, 900, 604800));
        service = new AuthService(users, roles, refreshTokens, encoder, jwt);
        analystRole = mock(Role.class);
        when(analystRole.getName()).thenReturn("ROLE_ANALYST");
        when(roles.findByName("ROLE_ANALYST")).thenReturn(Optional.of(analystRole));
        when(users.saveAndFlush(any(User.class))).thenAnswer(inv -> {
            User u = inv.getArgument(0);
            ReflectionTestUtils.setField(u, "id", UUID.randomUUID());
            return u;
        });
        when(refreshTokens.save(any(RefreshToken.class))).thenAnswer(inv -> inv.getArgument(0));
    }

    private RegisterRequest registerRequest(String email) {
        return new RegisterRequest(email, PASSWORD, "Alex", "Silva");
    }

    private User existingUser(String email, AccountStatus status) {
        User u = new User(email, encoder.encode(PASSWORD));
        ReflectionTestUtils.setField(u, "id", UUID.randomUUID());
        u.setAccountStatus(status);
        u.getRoles().add(analystRole);
        u.setProfile(new UserProfile("Alex", "Silva", "Alex Silva"));
        when(users.findWithRolesByEmail(email)).thenReturn(Optional.of(u));
        when(users.findWithRolesById(u.getId())).thenReturn(Optional.of(u));
        return u;
    }

    private String refreshHash(String raw) {
        return TokenUtil.sha256Hex(raw);
    }

    // ---------- register ----------

    @Test
    void registerCreatesAnalystStoresOnlyAHashAndReturnsTokens() {
        LoginResponse result = service.register(registerRequest("  Alex@Example.COM "));

        ArgumentCaptor<User> saved = ArgumentCaptor.forClass(User.class);
        verify(users).saveAndFlush(saved.capture());
        User user = saved.getValue();

        assertEquals("alex@example.com", user.getEmail());
        assertTrue(user.getRoles().contains(analystRole));
        assertNotEquals(PASSWORD, user.getPasswordHash());
        assertTrue(user.getPasswordHash().startsWith("$2"));
        assertTrue(encoder.matches(PASSWORD, user.getPasswordHash()));
        assertEquals(AccountStatus.ACTIVE, user.getAccountStatus());

        assertEquals("ROLE_ANALYST", result.user().role());
        assertEquals("Alex Silva", result.user().fullName());
        assertEquals("Bearer", result.tokenType());
        assertEquals(900, result.expiresIn());
        TokenClaims claims = jwt.parse(result.accessToken());
        assertEquals(user.getId(), claims.userId());
        assertEquals("ROLE_ANALYST", claims.role());
        assertEquals("alex@example.com", claims.email());
    }

    @Test
    void registerStoresTheRefreshTokenOnlyAsAHash() {
        LoginResponse result = service.register(registerRequest("a@example.com"));

        ArgumentCaptor<RefreshToken> saved = ArgumentCaptor.forClass(RefreshToken.class);
        verify(refreshTokens).save(saved.capture());
        assertNotNull(result.refreshToken());
        assertNotEquals(result.refreshToken(), saved.getValue().getTokenHash());
        assertEquals(refreshHash(result.refreshToken()), saved.getValue().getTokenHash());
        assertTrue(saved.getValue().getExpiresAt().isAfter(OffsetDateTime.now().plusDays(6)));
    }

    @Test
    void registerOnlyEverLooksUpTheAnalystRole() {
        service.register(registerRequest("a@example.com"));

        verify(roles).findByName("ROLE_ANALYST");
        verify(roles, never()).findByName("ROLE_ADMIN");
        verify(roles, never()).findByName("ROLE_DATA_MANAGER");
    }

    @Test
    void registerRejectsDuplicateEmailIgnoringCase() {
        when(users.existsByEmailIgnoreCase("alex@example.com")).thenReturn(true);

        assertThrows(DuplicateEmailException.class, () -> service.register(registerRequest("Alex@Example.com")));
        verify(users, never()).saveAndFlush(any());
    }

    @Test
    void registerMapsDatabaseUniqueViolationToDuplicateEmail() {
        when(users.saveAndFlush(any(User.class))).thenThrow(new DataIntegrityViolationException("uq_users_email_lower"));

        assertThrows(DuplicateEmailException.class, () -> service.register(registerRequest("race@example.com")));
    }

    // ---------- login ----------

    @Test
    void loginReturnsAccessAndRefreshTokens() {
        User user = existingUser("alex@example.com", AccountStatus.ACTIVE);

        LoginResponse response = service.login(new LoginRequest("Alex@Example.com", PASSWORD));

        TokenClaims claims = jwt.parse(response.accessToken());
        assertEquals(user.getId(), claims.userId());
        assertEquals("ROLE_ANALYST", claims.role());
        assertNotNull(response.refreshToken());
        assertEquals("Alex Silva", response.user().fullName());
        assertNotNull(user.getLastLoginAt());
    }

    @Test
    void loginWithWrongPasswordGivesGenericError() {
        existingUser("alex@example.com", AccountStatus.ACTIVE);

        assertThrows(InvalidCredentialsException.class,
                () -> service.login(new LoginRequest("alex@example.com", "Wrong-Passw0rd")));
    }

    @Test
    void loginWithUnknownEmailGivesTheSameError() {
        when(users.findWithRolesByEmail(anyString())).thenReturn(Optional.empty());

        assertThrows(InvalidCredentialsException.class,
                () -> service.login(new LoginRequest("nobody@example.com", PASSWORD)));
    }

    @Test
    void deactivatedAccountCannotLogInEvenWithCorrectPassword() {
        existingUser("gone@example.com", AccountStatus.DEACTIVATED);

        assertThrows(AccountDeactivatedException.class,
                () -> service.login(new LoginRequest("gone@example.com", PASSWORD)));
        verify(refreshTokens, never()).save(any());
    }

    @Test
    void deactivatedAccountWithWrongPasswordDoesNotRevealItsStatus() {
        existingUser("gone@example.com", AccountStatus.DEACTIVATED);

        assertThrows(InvalidCredentialsException.class,
                () -> service.login(new LoginRequest("gone@example.com", "Wrong-Passw0rd")));
    }

    // ---------- refresh ----------

    @Test
    void refreshRotatesTheToken() {
        User user = existingUser("alex@example.com", AccountStatus.ACTIVE);
        String raw = "raw-refresh-token";
        RefreshToken stored = new RefreshToken(user.getId(), refreshHash(raw), OffsetDateTime.now().plusDays(1));
        when(refreshTokens.findByTokenHash(refreshHash(raw))).thenReturn(Optional.of(stored));

        LoginResponse result = service.refresh(raw);

        assertNotNull(stored.getRevokedAt());                     // old token revoked
        assertNotEquals(raw, result.refreshToken());              // new token issued
        verify(refreshTokens).save(any(RefreshToken.class));      // and stored
        assertEquals(user.getId(), jwt.parse(result.accessToken()).userId());
    }

    @Test
    void refreshRejectsUnknownRevokedAndExpiredTokens() {
        User user = existingUser("alex@example.com", AccountStatus.ACTIVE);

        when(refreshTokens.findByTokenHash(refreshHash("unknown"))).thenReturn(Optional.empty());
        assertThrows(InvalidTokenException.class, () -> service.refresh("unknown"));

        RefreshToken revoked = new RefreshToken(user.getId(), refreshHash("revoked"), OffsetDateTime.now().plusDays(1));
        revoked.revoke(OffsetDateTime.now());
        when(refreshTokens.findByTokenHash(refreshHash("revoked"))).thenReturn(Optional.of(revoked));
        assertThrows(InvalidTokenException.class, () -> service.refresh("revoked"));

        RefreshToken expired = new RefreshToken(user.getId(), refreshHash("expired"), OffsetDateTime.now().minusSeconds(1));
        when(refreshTokens.findByTokenHash(refreshHash("expired"))).thenReturn(Optional.of(expired));
        assertThrows(InvalidTokenException.class, () -> service.refresh("expired"));
    }

    @Test
    void refreshIsRefusedForADeactivatedUser() {
        User user = existingUser("gone@example.com", AccountStatus.DEACTIVATED);
        RefreshToken stored = new RefreshToken(user.getId(), refreshHash("raw"), OffsetDateTime.now().plusDays(1));
        when(refreshTokens.findByTokenHash(refreshHash("raw"))).thenReturn(Optional.of(stored));

        assertThrows(AccountDeactivatedException.class, () -> service.refresh("raw"));
        assertNull(stored.getRevokedAt());
    }

    // ---------- logout ----------

    @Test
    void logoutWithATokenRevokesOnlyThatToken() {
        UUID userId = UUID.randomUUID();
        RefreshToken stored = new RefreshToken(userId, refreshHash("raw"), OffsetDateTime.now().plusDays(1));
        when(refreshTokens.findByTokenHash(refreshHash("raw"))).thenReturn(Optional.of(stored));

        service.logout(userId, "raw");

        assertNotNull(stored.getRevokedAt());
        verify(refreshTokens, never()).revokeAllForUser(any(), any());
    }

    @Test
    void logoutWithoutATokenRevokesAllTokensOfTheUser() {
        service.logout(UUID.randomUUID(), null);

        verify(refreshTokens).revokeAllForUser(any(UUID.class), any(OffsetDateTime.class));
    }

    @Test
    void logoutIgnoresARefreshTokenOfAnotherUser() {
        RefreshToken someoneElses = new RefreshToken(UUID.randomUUID(), refreshHash("raw"), OffsetDateTime.now().plusDays(1));
        when(refreshTokens.findByTokenHash(refreshHash("raw"))).thenReturn(Optional.of(someoneElses));

        service.logout(UUID.randomUUID(), "raw");

        assertNull(someoneElses.getRevokedAt());
    }

    // ---------- me / authenticate ----------

    @Test
    void meReturnsTheCurrentUser() {
        User user = existingUser("alex@example.com", AccountStatus.ACTIVE);

        UserSummary me = service.me(user.getId());

        assertEquals("alex@example.com", me.email());
        assertEquals("ROLE_ANALYST", me.role());
    }

    @Test
    void meRejectsADeactivatedUser() {
        User user = existingUser("gone@example.com", AccountStatus.DEACTIVATED);

        assertThrows(AccountDeactivatedException.class, () -> service.me(user.getId()));
    }

    @Test
    void authenticateAcceptsAValidBearerToken() {
        UUID id = UUID.randomUUID();
        String token = jwt.generateAccessToken(id, "a@example.com", "ROLE_ANALYST");

        assertEquals(id, service.authenticate("Bearer " + token).userId());
    }

    @Test
    void authenticateRejectsMissingOrMalformedHeader() {
        assertThrows(InvalidTokenException.class, () -> service.authenticate(null));
        assertThrows(InvalidTokenException.class, () -> service.authenticate("Basic abc"));
        assertThrows(InvalidTokenException.class, () -> service.authenticate("Bearer "));
    }

    @Test
    void authenticateRejectsAnExpiredToken() {
        JwtService shortLived = new JwtService(new JwtProperties(SECRET, -60, 604800));   // same secret, already expired
        String expired = shortLived.generateAccessToken(UUID.randomUUID(), "a@example.com", "ROLE_ANALYST");

        assertThrows(TokenExpiredException.class, () -> service.authenticate("Bearer " + expired));
    }
}
