package io.marketlens.auth.identity.security;

import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.util.Map;

/** Test-only endpoints on the prefixes of AUTH_CONTRACT 1.1, used to check the role rules. */
@RestController
@RequestMapping("/api/v1")
public class RbacProbeController {

    @GetMapping("/admin/probe")
    public Map<String, String> admin(@AuthenticatedUser AuthUser user) {
        return describe(user);
    }

    @GetMapping("/api-keys/probe")
    public Map<String, String> apiKeys(@AuthenticatedUser AuthUser user) {
        return describe(user);
    }

    @GetMapping("/other/probe")
    public Map<String, String> other(@AuthenticatedUser AuthUser user) {
        return describe(user);
    }

    private static Map<String, String> describe(AuthUser user) {
        return Map.of("id", user.id(), "email", user.email(), "role", user.role());
    }
}
