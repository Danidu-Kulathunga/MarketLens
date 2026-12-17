package io.marketlens.auth.identity.web;

import io.marketlens.auth.identity.exception.AccountDeactivatedException;
import io.marketlens.auth.identity.exception.DuplicateEmailException;
import io.marketlens.auth.identity.exception.InvalidCredentialsException;
import io.marketlens.auth.identity.exception.InvalidTokenException;
import io.marketlens.auth.identity.exception.TokenExpiredException;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.http.converter.HttpMessageNotReadableException;
import org.springframework.web.bind.MethodArgumentNotValidException;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;

import java.time.Instant;
import java.util.LinkedHashMap;
import java.util.Map;

/** Error codes follow the shared list: UNAUTHENTICATED, FORBIDDEN, TOKEN_EXPIRED, INVALID_CREDENTIALS (+ VALIDATION_ERROR, EMAIL_ALREADY_EXISTS). */
@RestControllerAdvice
public class GlobalExceptionHandler {

    @ExceptionHandler(MethodArgumentNotValidException.class)
    public ResponseEntity<ErrorResponse> validation(MethodArgumentNotValidException ex) {
        Map<String, String> fields = new LinkedHashMap<>();
        // only messages are returned, never the rejected value (it could be a password)
        ex.getBindingResult().getFieldErrors().forEach(e -> fields.putIfAbsent(e.getField(), e.getDefaultMessage()));
        return build(HttpStatus.BAD_REQUEST, "VALIDATION_ERROR", "Request validation failed", fields);
    }

    @ExceptionHandler(HttpMessageNotReadableException.class)
    public ResponseEntity<ErrorResponse> unreadable(HttpMessageNotReadableException ex) {
        return build(HttpStatus.BAD_REQUEST, "VALIDATION_ERROR", "Malformed request body", null);
    }

    @ExceptionHandler(DuplicateEmailException.class)
    public ResponseEntity<ErrorResponse> duplicate(DuplicateEmailException ex) {
        return build(HttpStatus.CONFLICT, "EMAIL_ALREADY_EXISTS", "An account with this email already exists", null);
    }

    @ExceptionHandler(InvalidCredentialsException.class)
    public ResponseEntity<ErrorResponse> badCredentials(InvalidCredentialsException ex) {
        return build(HttpStatus.UNAUTHORIZED, "INVALID_CREDENTIALS", "Invalid email or password", null);
    }

    @ExceptionHandler(AccountDeactivatedException.class)
    public ResponseEntity<ErrorResponse> deactivated(AccountDeactivatedException ex) {
        return build(HttpStatus.FORBIDDEN, "FORBIDDEN", "This account is deactivated", null);
    }

    @ExceptionHandler(TokenExpiredException.class)
    public ResponseEntity<ErrorResponse> expired(TokenExpiredException ex) {
        return build(HttpStatus.UNAUTHORIZED, "TOKEN_EXPIRED", "Token has expired", null);
    }

    @ExceptionHandler(InvalidTokenException.class)
    public ResponseEntity<ErrorResponse> invalidToken(InvalidTokenException ex) {
        return build(HttpStatus.UNAUTHORIZED, "UNAUTHENTICATED", "Authentication is required", null);
    }

    private ResponseEntity<ErrorResponse> build(HttpStatus status, String code, String message, Map<String, String> fields) {
        return ResponseEntity.status(status)
                .body(new ErrorResponse(status.value(), code, message, Instant.now().toString(), fields));
    }
}
