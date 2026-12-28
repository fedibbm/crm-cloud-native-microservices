package tn.crm.auth;

import java.util.Map;
import java.util.Optional;
import java.util.stream.Collectors;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.security.crypto.bcrypt.BCryptPasswordEncoder;
import org.springframework.stereotype.Component;

/** Comptes chargés depuis la configuration ; les mots de passe sont hachés (BCrypt) dès le démarrage. */
@Component
public class UserStore {

    private static final Logger log = LoggerFactory.getLogger(UserStore.class);

    record StoredUser(String username, String hash, String role) {}

    private final BCryptPasswordEncoder bcrypt = new BCryptPasswordEncoder();
    private final Map<String, StoredUser> users;

    public UserStore(AuthProperties props) {
        this.users = props.users().stream()
            .filter(u -> u.password() != null && !u.password().isBlank())
            .collect(Collectors.toMap(AuthProperties.User::username,
                u -> new StoredUser(u.username(), bcrypt.encode(u.password()), u.role())));
        if (users.isEmpty()) log.warn("Aucun compte configuré : renseignez ADMIN_PASSWORD et SALES_PASSWORD");
    }

    public Optional<StoredUser> check(String username, String password) {
        return Optional.ofNullable(users.get(username)).filter(u -> bcrypt.matches(password, u.hash()));
    }
}
