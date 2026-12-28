package io.marketlens.portfolio.client;

import org.springframework.boot.context.properties.ConfigurationProperties;

/**
 * Configuration properties for calling Member 1's Market Data Service.
 */
@ConfigurationProperties(prefix = "marketlens.market")
public class MarketClientProperties {

    private String baseUrl = "http://market-service:8001";
    private boolean stubEnabled = false;
    private boolean fallbackToStub = true;
    private int timeoutMs = 3000;

    public String getBaseUrl() {
        return baseUrl;
    }

    public void setBaseUrl(String baseUrl) {
        this.baseUrl = baseUrl;
    }

    public boolean isStubEnabled() {
        return stubEnabled;
    }

    public void setStubEnabled(boolean stubEnabled) {
        this.stubEnabled = stubEnabled;
    }

    public boolean isFallbackToStub() {
        return fallbackToStub;
    }

    public void setFallbackToStub(boolean fallbackToStub) {
        this.fallbackToStub = fallbackToStub;
    }

    public int getTimeoutMs() {
        return timeoutMs;
    }

    public void setTimeoutMs(int timeoutMs) {
        this.timeoutMs = timeoutMs;
    }
}
