package io.marketlens.portfolio.client;

import java.time.Duration;
import org.springframework.boot.context.properties.EnableConfigurationProperties;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.http.client.SimpleClientHttpRequestFactory;
import org.springframework.web.client.RestClient;

/**
 * Configures the active {@link MarketPriceClient} implementation based on environment properties.
 */
@Configuration
@EnableConfigurationProperties(MarketClientProperties.class)
public class MarketClientConfig {

    @Bean
    public MarketPriceClient marketPriceClient(MarketClientProperties properties) {
        if (properties.isStubEnabled()) {
            return new StubMarketPriceClient(false);
        }

        SimpleClientHttpRequestFactory requestFactory = new SimpleClientHttpRequestFactory();
        int timeoutMs = Math.max(500, properties.getTimeoutMs());
        requestFactory.setConnectTimeout(Duration.ofMillis(timeoutMs));
        requestFactory.setReadTimeout(Duration.ofMillis(timeoutMs));

        RestClient restClient = RestClient.builder()
            .baseUrl(properties.getBaseUrl())
            .requestFactory(requestFactory)
            .build();

        return new HttpMarketPriceClient(
            restClient,
            new StubMarketPriceClient(true),
            properties.isFallbackToStub()
        );
    }
}
