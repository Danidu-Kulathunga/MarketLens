package io.marketlens.auth.identity.service;

import io.marketlens.auth.identity.domain.AccountStatus;
import io.marketlens.auth.identity.domain.Role;
import io.marketlens.auth.identity.domain.User;
import io.marketlens.auth.identity.domain.UserPreference;
import io.marketlens.auth.identity.domain.UserProfile;
import io.marketlens.auth.identity.exception.AccountDeactivatedException;
import io.marketlens.auth.identity.exception.DuplicateEmailException;
import io.marketlens.auth.identity.exception.InvalidCredentialsException;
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

@Service
public class AuthService {

    /** Every self-registered account gets this role. Registration has no way to choose another. */
    static final String DEFAULT_ROLE = "ROLE_ANALYST";
    private static final List<String> ROLE_PRIORITY = List.of("ROLE_ADMIN", "ROLE_DATA_MANAGER", "ROLE_ANALYST");

    private final UserRepository users;
    private final RoleRepository roles;
    private final PasswordEncoder encoder;
    private final JwtService jwt;
    /** Used so a login for an unknown email costs the same time as a real one (limits user enumeration). */
    private final String dummyHash;

    public AuthService(UserRepository users, RoleRepository roles, PasswordEncoder encoder, JwtService jwt) {
        this.users = users;
        this.roles = roles;
        this.encoder = encoder;
        this.jwt = jwt;
        this.dummyHash = encoder.encode("timing-equaliser-not-a-real-password");
    }

    @Transactional
    public UserSummary register(RegisterRequest req) {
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
        return new UserSummary(user.getId(), user.getEmail(), DEFAULT_ROLE);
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
        String role = highestRole(user);
        String token = jwt.generateToken(user.getId(), role);
        return new LoginResponse(token, "Bearer", jwt.getExpirationSeconds(),
                new UserSummary(user.getId(), user.getEmail(), role));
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
