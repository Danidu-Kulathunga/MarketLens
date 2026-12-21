package io.marketlens.auth.identity.web;

import java.util.List;
import java.util.Map;

/** Canonical error envelope: { status: "error", error: { code, message, details }, meta }. */
public record ErrorResponse(String status, ErrorBody error, Meta meta) {

    public record ErrorBody(String code, String message, List<Map<String, String>> details) {
    }

    public static ErrorResponse of(String code, String message, List<Map<String, String>> details) {
        return new ErrorResponse("error", new ErrorBody(code, message, details), Meta.now());
    }
}
