package io.marketlens.auth.identity.web.dto;

public record LoginResponse(String accessToken, String tokenType, long expiresIn, UserSummary user) {

    @Override
    public String toString() {
        return "LoginResponse[accessToken=***, tokenType=" + tokenType + ", expiresIn=" + expiresIn + ", user=" + user + "]";
    }
}
