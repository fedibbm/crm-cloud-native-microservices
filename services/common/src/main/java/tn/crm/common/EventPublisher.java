package tn.crm.common;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.MediaType;
import org.springframework.stereotype.Component;
import org.springframework.web.client.RestClient;

/**
 * Publie un événement métier sur le bus via le sidecar Dapr (API HTTP pub/sub).
 * Le service ne connaît ni Kafka ni RabbitMQ : le composant Dapr "pubsub" décide du broker.
 * Si le sidecar est absent (exécution locale sans Dapr), l'événement est journalisé et ignoré.
 */
@Component
public class EventPublisher {

    private static final Logger log = LoggerFactory.getLogger(EventPublisher.class);

    private final RestClient http;
    private final String pubsubName;

    public EventPublisher(@Value("${dapr.http-port:3500}") int daprPort,
                          @Value("${dapr.pubsub:pubsub}") String pubsubName) {
        this.http = RestClient.builder().baseUrl("http://localhost:" + daprPort).build();
        this.pubsubName = pubsubName;
    }

    public void publish(String topic, Object payload) {
        try {
            http.post()
                .uri("/v1.0/publish/{pubsub}/{topic}", pubsubName, topic)
                .contentType(MediaType.APPLICATION_JSON)
                .body(payload)
                .retrieve()
                .toBodilessEntity();
            log.info("Événement publié sur {} : {}", topic, payload);
        } catch (Exception e) {
            log.warn("Sidecar Dapr injoignable, événement {} non publié : {}", topic, e.getMessage());
        }
    }
}
