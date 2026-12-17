package io.marketlens.auth.identity.web;

import com.fasterxml.jackson.annotation.JsonInclude;

import java.util.Map;

@JsonInclude(JsonInclude.Include.NON_NULL)
public record ErrorResponse(int status, String code, String message, String timestamp, Map<String, String> fieldErrors) {
}
