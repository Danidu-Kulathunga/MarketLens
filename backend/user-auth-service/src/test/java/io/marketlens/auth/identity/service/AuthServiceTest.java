package io.marketlens.auth.identity.service;

import io.marketlens.auth.identity.config.JwtProperties;
import io.marketlens.auth.identity.domain.AccountStatus;
import io.marketlens.auth.identity.domain.Role;
import io.marketlens.auth.identity.domain.User;
import io.marketlens.auth.identity.exception.AccountDeactivatedException;
import io.marketlens.auth.identity.exception.DuplicateEmailException;
import io.marketlens.auth.identity.exception.InvalidCredentialsException;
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

import java.util.Optional;
import java.util.UUID;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotEquals;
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

    private static final String PASSWORD = "Passw0rd1";

    @Mock UserRepository users;
    @Mock RoleRepository roles;

    private final PasswordEncoder encoder = new BCryptPasswordEncoder(4);   // low cost = fast tests
    private JwtService jwt;
    private AuthService service;
    private Role analystRole;

    @BeforeEach
    void setUp() {
        jwt = new JwtService(new JwtProperties("test-secret-test-secret-test-secret-123", 60));
        service = new AuthService(users, roles, encoder, jwt);
        analystRole = mock(Role.class);
        when(analystRole.getName()).thenReturn("ROLE_ANALYST");
        when(roles.findByName("ROLE_ANALYST")).thenReturn(Optional.of(analystRole));
        when(users.saveAndFlush(any(User.class))).thenAnswer(inv -> inv.getArgument(0));
    }

    private RegisterRequest registerRequest(String email) {
        return new RegisterRequest(email, PASSWORD, "Alex", "Silva");
    }

    private User existingUser(String email, AccountStatus status) {
        User u = new User(email, encoder.encode(PASSWORD));
        ReflectionTestUtils.setField(u, "id", UUID.randomUUID());
        u.setAccountStatus(status);
        u.getRoles().add(analystRole);
        when(users.findWithRolesByEmail(email)).thenReturn(Optional.of(u));
        return u;
    }

    // ---------- register ----------

    @Test
    void registerCreatesAnalystAndStoresOnlyAHash() {
        UserSummary result = service.register(registerRequest("  Alex@Example.COM "));

        ArgumentCaptor<User> saved = ArgumentCaptor.forClass(User.class);
        verify(users).saveAndFlush(saved.capture());
        User user = saved.getValue();

        assertEquals("alex@example.com", user.getEmail());
        assertEquals("ROLE_ANALYST", result.role());
        assertTrue(user.getRoles().contains(analystRole));
        assertNotEquals(PASSWORD, user.getPasswordHash());
        assertTrue(user.getPasswordHash().startsWith("$2"));
        assertTrue(encoder.matches(PASSWORD, user.getPasswordHash()));
        assertEquals(AccountStatus.ACTIVE, user.getAccountStatus());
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
    void loginReturnsTokenWithUserIdAndRole() {
        User user = existingUser("alex@example.com", AccountStatus.ACTIVE);

        LoginResponse response = service.login(new LoginRequest("Alex@Example.com", PASSWORD));

        TokenClaims claims = jwt.parse(response.accessToken());
        assertEquals(user.getId(), claims.userId());
        assertEquals("ROLE_ANALYST", claims.role());
        assertEquals("Bearer", response.tokenType());
        assertEquals(3600, response.expiresIn());
        assertEquals("ROLE_ANALYST", response.user().role());
        assertTrue(user.getLastLoginAt() != null);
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
    }

    @Test
    void deactivatedAccountWithWrongPasswordDoesNotRevealItsStatus() {
        existingUser("gone@example.com", AccountStatus.DEACTIVATED);

        assertThrows(InvalidCredentialsException.class,
                () -> service.login(new LoginRequest("gone@example.com", "Wrong-Passw0rd")));
    }
}
