package io.marketlens.portfolio.common.config;

import io.marketlens.portfolio.common.security.AuthenticatedUser;
import io.swagger.v3.oas.models.Components;
import io.swagger.v3.oas.models.OpenAPI;
import io.swagger.v3.oas.models.info.Info;
import io.swagger.v3.oas.models.security.SecurityRequirement;
import io.swagger.v3.oas.models.security.SecurityScheme;
import org.springdoc.core.utils.SpringDocUtils;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;

/**
 * Configures OpenAPI 3 / Swagger UI documentation for portfolio-service endpoints.
 */
@Configuration
public class OpenApiConfig {

    public static final String BEARER_SCHEME_NAME = "bearerAuth";

    static {
        SpringDocUtils.getConfig().addAnnotationsToIgnore(AuthenticatedUser.class);
    }

    @Bean
    public OpenAPI portfolioServiceOpenApi() {
        return new OpenAPI()
            .info(new Info()
                .title("MarketLens Portfolio, Watchlist & Alert Service API")
                .version("v1")
                .description(
                    "Manages analyst portfolios, holdings, watchlists, and alert rules. "
                        + "Deleting a portfolio cascades deletion to its holdings and transactions."
                ))
            .addSecurityItem(new SecurityRequirement().addList(BEARER_SCHEME_NAME))
            .components(new Components().addSecuritySchemes(
                BEARER_SCHEME_NAME,
                new SecurityScheme()
                    .name(BEARER_SCHEME_NAME)
                    .type(SecurityScheme.Type.HTTP)
                    .scheme("bearer")
                    .bearerFormat("JWT")
            ));
    }
}
