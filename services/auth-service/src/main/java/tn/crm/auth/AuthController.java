package tn.crm.auth;

import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.time.temporal.ChronoUnit;

import javax.crypto.spec.SecretKeySpec;

import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.security.oauth2.jose.jws.MacAlgorithm;
import org.springframework.security.oauth2.jwt.*;
import org.springframework.web.bind.annotation.*;

import com.nimbusds.jose.jwk.source.ImmutableSecret;

import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import jakarta.validation.Valid;
import jakarta.validation.constraints.NotBlank;

@RestController
@RequestMapping("/auth")
@Tag(name = "Authentification", description = "Connexion et émission des jetons JWT vérifiés par la passerelle")
public class AuthController {

    public record LoginRequest(@NotBlank String username, @NotBlank String password) {}
    public record TokenResponse(String accessToken, String tokenType, long expiresIn, String role) {}
    public record LoginError(String message) {}

    private final UserStore users;
    private final JwtEncoder encoder;
    private final long ttlMinutes;

    public AuthController(UserStore users, AuthProperties props) {
        this.users = users;
        this.ttlMinutes = props.jwt().ttlMinutes();
        var key = new SecretKeySpec(props.jwt().secret().getBytes(StandardCharsets.UTF_8), "HmacSHA256");
        this.encoder = new NimbusJwtEncoder(new ImmutableSecret<>(key));
    }

    @PostMapping("/login")
    @Operation(summary = "Échanger un identifiant et un mot de passe contre un jeton d'accès")
    public ResponseEntity<?> login(@Valid @RequestBody LoginRequest r) {
        return users.check(r.username(), r.password())
            .<ResponseEntity<?>>map(u -> {
                Instant now = Instant.now();
                JwtClaimsSet claims = JwtClaimsSet.builder()
                    .issuer("crm-auth")
                    .subject(u.username())
                    .issuedAt(now)
                    .expiresAt(now.plus(ttlMinutes, ChronoUnit.MINUTES))
                    .claim("role", u.role())
                    .build();
                JwsHeader header = JwsHeader.with(MacAlgorithm.HS256).build();
                String token = encoder.encode(JwtEncoderParameters.from(header, claims)).getTokenValue();
                return ResponseEntity.ok(new TokenResponse(token, "Bearer", ttlMinutes * 60, u.role()));
            })
            .orElseGet(() -> ResponseEntity.status(HttpStatus.UNAUTHORIZED)
                .body(new LoginError("Identifiant ou mot de passe incorrect")));
    }
}
