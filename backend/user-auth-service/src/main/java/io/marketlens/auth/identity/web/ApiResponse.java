package io.marketlens.auth.identity.web;

/** Canonical success envelope: { status: "success", data, meta }. */
public record ApiResponse<T>(String status, T data, Meta meta) {

    public static <T> ApiResponse<T> success(T data) {
        return new ApiResponse<>("success", data, Meta.now());
    }
}
