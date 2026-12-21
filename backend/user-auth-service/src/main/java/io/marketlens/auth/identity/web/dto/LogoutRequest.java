package io.marketlens.auth.identity.web.dto;

/** Optional body. Without a refresh token, all refresh tokens of the user are revoked. */
public record LogoutRequest(String refreshToken) {

    @Override
    public String toString() {
        return "LogoutRequest[refreshToken=***]";
    }
}
