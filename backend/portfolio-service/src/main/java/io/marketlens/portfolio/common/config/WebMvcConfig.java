package io.marketlens.portfolio.common.config;

import io.marketlens.portfolio.common.security.AuthProperties;
import io.marketlens.portfolio.common.security.AuthUserResolver;
import io.marketlens.portfolio.common.security.AuthenticatedUserArgumentResolver;
import io.marketlens.portfolio.common.security.RoleAuthorizationInterceptor;
import java.util.List;
import org.springframework.boot.context.properties.EnableConfigurationProperties;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.web.method.support.HandlerMethodArgumentResolver;
import org.springframework.web.servlet.config.annotation.InterceptorRegistry;
import org.springframework.web.servlet.config.annotation.WebMvcConfigurer;

/**
 * Registers shared argument resolvers and role authorization interceptors.
 */
@Configuration
@EnableConfigurationProperties(AuthProperties.class)
public class WebMvcConfig implements WebMvcConfigurer {

    private final AuthProperties authProperties;

    public WebMvcConfig(AuthProperties authProperties) {
        this.authProperties = authProperties;
    }

    @Bean
    public AuthUserResolver authUserResolver() {
        return new AuthUserResolver(authProperties);
    }

    @Override
    public void addArgumentResolvers(List<HandlerMethodArgumentResolver> resolvers) {
        resolvers.add(new AuthenticatedUserArgumentResolver(authUserResolver()));
    }

    @Override
    public void addInterceptors(InterceptorRegistry registry) {
        registry.addInterceptor(new RoleAuthorizationInterceptor(authUserResolver()));
    }
}
