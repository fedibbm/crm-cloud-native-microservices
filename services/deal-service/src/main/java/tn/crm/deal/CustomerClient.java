package tn.crm.deal;

import java.time.Duration;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.client.SimpleClientHttpRequestFactory;
import org.springframework.stereotype.Component;
import org.springframework.web.client.RestClient;
import org.springframework.web.client.RestClientException;

/**
 * Appel synchrone à customer-service pour vérifier qu'un client existe avant d'ouvrir une affaire.
 *
 * Sur Kubernetes, l'appel passe par le sidecar Dapr (invocation de service) :
 * http://localhost:3500/v1.0/invoke/customer-service/method/customers/{id}.
 * Dapr applique alors la politique de résilience « deal-to-customer » (délai, nouvelles tentatives,
 * disjoncteur). En local, l'URL pointe directement sur customer-service.
 *
 * Version 1.1.0 : un client absent (404) et un service injoignable ne sont plus confondus.
 */
@Component
public class CustomerClient {

    private final RestClient http;

    public CustomerClient(@Value("${crm.customer-service-url}") String baseUrl) {
        SimpleClientHttpRequestFactory timeouts = new SimpleClientHttpRequestFactory();
        timeouts.setConnectTimeout(Duration.ofSeconds(2));
        timeouts.setReadTimeout(Duration.ofSeconds(8));
        this.http = RestClient.builder().baseUrl(baseUrl).requestFactory(timeouts).build();
    }

    /** true si le client existe, false s'il n'existe pas ; exception si customer-service ne répond pas. */
    public boolean exists(Long customerId) {
        int status;
        try {
            status = http.get().uri("/customers/{id}", customerId)
                .exchange((req, res) -> res.getStatusCode().value(), true);
        } catch (RestClientException e) {
            throw new CustomerServiceUnavailableException();
        }
        if (status >= 200 && status < 300) return true;
        if (status == 404) return false;
        throw new CustomerServiceUnavailableException();
    }
}
