package tn.crm.deal;

import java.time.Instant;
import java.util.Map;

import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;

/** customer-service n'a pas répondu : l'affaire ne peut pas être vérifiée, donc pas créée. */
public class CustomerServiceUnavailableException extends RuntimeException {

    public CustomerServiceUnavailableException() {
        super("Le service clients ne répond pas. L'affaire n'a pas été créée ; réessayez dans quelques instants.");
    }

    /** Traduit l'exception en réponse 503, au même format que les autres erreurs de l'API. */
    @RestControllerAdvice
    public static class Handler {
        @ExceptionHandler(CustomerServiceUnavailableException.class)
        ResponseEntity<Map<String, Object>> unavailable(CustomerServiceUnavailableException e) {
            return ResponseEntity.status(HttpStatus.SERVICE_UNAVAILABLE).body(Map.of(
                "timestamp", Instant.now(), "status", 503, "message", e.getMessage(), "fields", Map.of()));
        }
    }
}
