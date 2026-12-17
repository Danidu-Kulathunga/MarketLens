package io.marketlens.auth.identity.service;

import io.marketlens.auth.identity.domain.AccountStatus;
import io.marketlens.auth.identity.domain.RefreshToken;
import io.marketlens.auth.identity.domain.Role;
import io.marketlens.auth.identity.domain.User;
import io.marketlens.auth.identity.domain.UserPreference;
import io.marketlens.auth.identity.domain.UserProfile;
import io.marketlens.auth.identity.exception.AccountDeactivatedException;
import io.marketlens.auth.identity.exception.DuplicateEmailException;
import io.marketlens.auth.identity.exception.InvalidCredentialsException;
import io.marketlens.auth.identity.exception.InvalidTokenException;
import io.marketlens.auth.identity.repository.RefreshTokenRepository;
import io.marketlens.auth.identity.repository.RoleRepository;
import io.marketlens.auth.identity.repository.UserRepository;
import io.marketlens.auth.identity.web.dto.LoginRequest;
import io.marketlens.auth.identity.web.dto.LoginResponse;
import io.marketlens.auth.identity.web.dto.RegisterRequest;
import io.marketlens.auth.identity.web.dto.UserSummary;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.time.OffsetDateTime;
import java.util.List;
import java.util.Locale;
import java.util.Optional;
import java.util.UUID;

@Service
public class AuthService {

    /** Every self-registered account gets this role. Registration has no way to choose another. */
    static final String DEFAULT_ROLE = "ROLE_ANALYST";
    private static final List<String> ROLE_PRIORITY = List.of("ROLE_ADMIN", "ROLE_DATA_MANAGER", "ROLE_ANALYST");

    private final UserRepository users;
    private final RoleRepository roles;
    private final RefreshTokenRepository refreshTokens;
    private final PasswordEncoder encoder;
    private final JwtService jwt;
    /** Makes a login for an unknown email cost the same time as a real one (limits user enumeration). */
    private final String dummyHash;

    public AuthService(UserRepository users, RoleRepository roles, RefreshTokenRepository refreshTokens,
                       PasswordEncoder encoder, JwtService jwt) {
        this.users = users;
        this.roles = roles;
        this.refreshTokens = refreshTokens;
        this.encoder = encoder;
        this.jwt = jwt;
        this.dummyHash = encoder.encode("timing-equaliser-not-a-real-password");
    }

    @Transactional
    public LoginResponse register(RegisterRequest req) {
        String email = normalize(req.email());
        if (users.existsByEmailIgnoreCase(email)) {
            throw new DuplicateEmailException();
        }
        Role role = roles.findByName(DEFAULT_ROLE)
                .orElseThrow(() -> new IllegalStateException("Default role is missing from the roles table"));

        User user = new User(email, encoder.encode(req.password()));
        user.getRoles().add(role);
        String first = req.firstName().trim();
        String last = req.lastName().trim();
        user.setProfile(new UserProfile(first, last, first + " " + last));
        user.setPreference(new UserPreference());

        try {
            users.saveAndFlush(user);
        } catch (DataIntegrityViolationException e) {
            // two registrations with the same email at the same moment: the unique index wins
            throw new DuplicateEmailException();
        }
        return issueTokens(user);
    }

    @Transactional
    public LoginResponse login(LoginRequest req) {
        Optional<User> found = users.findWithRolesByEmail(normalize(req.email()));
        String hash = found.map(User::getPasswordHash).orElse(dummyHash);
        boolean passwordOk = encoder.matches(req.password(), hash);

        if (found.isEmpty() || !passwordOk) {
            throw new InvalidCredentialsException();   // same error for unknown email and wrong password
        }
        User user = found.get();
        if (user.getAccountStatus() == AccountStatus.DEACTIVATED) {
            throw new AccountDeactivatedException();   // only reached with the correct password
        }
        user.setLastLoginAt(OffsetDateTime.now());
        return issueTokens(user);
    }

    /** Rotation: the presented refresh token is revoked and a new pair is returned. */
    @Transactional
    public LoginResponse refresh(String rawRefreshToken) {
        RefreshToken stored = refreshTokens.findByTokenHash(TokenUtil.sha256Hex(rawRefreshToken))
                .orElseThrow(InvalidTokenException::new);
        OffsetDateTime now = OffsetDateTime.now();
        if (!stored.isActive(now)) {
            throw new InvalidTokenException();
        }
        User user = users.findWithRolesById(stored.getUserId()).orElseThrow(InvalidTokenException::new);
        if (user.getAccountStatus() == AccountStatus.DEACTIVATED) {
            throw new AccountDeactivatedException();
        }
        stored.revoke(now);
        return issueTokens(user);
    }

    /**
     * Revokes the given refresh token, or every active refresh token of the user when none is given.
     * The access token itself stays valid until it expires (max 15 minutes), as in the contract.
     */
    @Transactional
    public void logout(UUID userId, String rawRefreshToken) {
        OffsetDateTime now = OffsetDateTime.now();
        if (rawRefreshToken == null || rawRefreshToken.isBlank()) {
            refreshTokens.revokeAllForUser(userId, now);
            return;
        }
        refreshTokens.findByTokenHash(TokenUtil.sha256Hex(rawRefreshToken))
                .filter(t -> t.getUserId().equals(userId))     // a token of someone else is silently ignored
                .ifPresent(t -> t.revoke(now));
    }

    @Transactional(readOnly = true)
    public UserSummary me(UUID userId) {
        User user = users.findWithRolesById(userId).orElseThrow(InvalidTokenException::new);
        if (user.getAccountStatus() == AccountStatus.DEACTIVATED) {
            throw new AccountDeactivatedException();
        }
        return summary(user, highestRole(user));
    }

    /** Reads "Authorization: Bearer <token>" and validates it (contract 3.1 and 3.4). */
    public TokenClaims authenticate(String authorizationHeader) {
        if (authorizationHeader == null || !authorizationHeader.startsWith("Bearer ")) {
            throw new InvalidTokenException();
        }
        String token = authorizationHeader.substring("Bearer ".length()).trim();
        if (token.isEmpty()) {
            throw new InvalidTokenException();
        }
        return jwt.parse(token);
    }

    private LoginResponse issueTokens(User user) {
        String role = highestRole(user);
        String accessToken = jwt.generateAccessToken(user.getId(), user.getEmail(), role);
        String rawRefresh = TokenUtil.newOpaqueToken();
        refreshTokens.save(new RefreshToken(user.getId(), TokenUtil.sha256Hex(rawRefresh),
                OffsetDateTime.now().plusSeconds(jwt.getRefreshTtlSeconds())));
        return new LoginResponse(accessToken, rawRefresh, "Bearer", jwt.getAccessTtlSeconds(), summary(user, role));
    }

    private static UserSummary summary(User user, String role) {
        UserProfile profile = user.getProfile();
        String fullName = (profile != null && profile.getDisplayName() != null)
                ? profile.getDisplayName() : user.getEmail();
        return new UserSummary(user.getId(), user.getEmail(), fullName, role);
    }

    private static String highestRole(User user) {
        for (String candidate : ROLE_PRIORITY) {
            if (user.getRoles().stream().anyMatch(r -> candidate.equals(r.getName()))) {
                return candidate;
            }
        }
        return DEFAULT_ROLE;
    }

    private static String normalize(String email) {
        return email.trim().toLowerCase(Locale.ROOT);
    }
}
