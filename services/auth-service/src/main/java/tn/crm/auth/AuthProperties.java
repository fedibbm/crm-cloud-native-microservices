package tn.crm.auth;

import java.util.List;

import org.springframework.boot.context.properties.ConfigurationProperties;

@ConfigurationProperties(prefix = "crm")
public record AuthProperties(Jwt jwt, List<User> users) {
    public record Jwt(String secret, long ttlMinutes) {}
    public record User(String username, String password, String role) {}
}
