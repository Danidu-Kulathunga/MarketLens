package io.marketlens.portfolio.common.security;

import io.marketlens.portfolio.common.exception.ApiException;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import java.util.Set;
import org.springframework.web.method.HandlerMethod;
import org.springframework.web.servlet.HandlerInterceptor;

/**
 * Enforces {@link RequiresRole} on controller classes and handler methods.
 */
public class RoleAuthorizationInterceptor implements HandlerInterceptor {

    private final AuthUserResolver authUserResolver;

    public RoleAuthorizationInterceptor(AuthUserResolver authUserResolver) {
        this.authUserResolver = authUserResolver;
    }

    @Override
    public boolean preHandle(HttpServletRequest request, HttpServletResponse response, Object handler) {
        if (!(handler instanceof HandlerMethod handlerMethod)) {
            return true;
        }

        RequiresRole annotation = handlerMethod.getMethodAnnotation(RequiresRole.class);
        if (annotation == null) {
            annotation = handlerMethod.getBeanType().getAnnotation(RequiresRole.class);
        }
        if (annotation == null) {
            return true;
        }

        AuthUser user = authUserResolver.resolve(request);
        Set<String> allowed = Set.of(annotation.value());
        if (!allowed.contains(user.role())) {
            throw ApiException.forbidden("You do not have access to this resource.");
        }
        return true;
    }
}
