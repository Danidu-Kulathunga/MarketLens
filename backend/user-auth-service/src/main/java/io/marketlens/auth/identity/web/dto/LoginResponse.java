package io.marketlens.auth.identity.web.dto;

/** The "data" of register, login and refresh (contract section 2). */
public record LoginResponse(String accessToken, String refreshToken, String tokenType, long expiresIn, UserSummary user) {

    @Override
    public String toString() {
        return "LoginResponse[accessToken=***, refreshToken=***, tokenType=" + tokenType
                + ", expiresIn=" + expiresIn + ", user=" + user + "]";
    }
}
