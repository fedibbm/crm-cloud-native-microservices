package tn.crm.invoice;

import java.math.BigDecimal;
import java.util.List;
import java.util.Map;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.web.bind.annotation.*;

import io.swagger.v3.oas.annotations.Hidden;

/**
 * Abonnement Dapr. Au démarrage, le sidecar appelle GET /dapr/subscribe pour savoir
 * quels topics livrer, puis pousse chaque événement (enveloppe CloudEvents) sur la route indiquée.
 */
@RestController
@Hidden
public class DealWonSubscriber {

    private static final Logger log = LoggerFactory.getLogger(DealWonSubscriber.class);

    private final InvoiceService invoices;
    private final String pubsub;

    public DealWonSubscriber(InvoiceService invoices, @Value("${dapr.pubsub:pubsub}") String pubsub) {
        this.invoices = invoices;
        this.pubsub = pubsub;
    }

    @GetMapping("/dapr/subscribe")
    public List<Map<String, String>> subscriptions() {
        return List.of(Map.of("pubsubname", pubsub, "topic", "deal-won", "route", "/events/deal-won"));
    }

    @PostMapping("/events/deal-won")
    public Map<String, String> onDealWon(@RequestBody Map<String, Object> cloudEvent) {
        @SuppressWarnings("unchecked")
        Map<String, Object> data = (Map<String, Object>) cloudEvent.getOrDefault("data", cloudEvent);
        Long dealId = ((Number) data.get("dealId")).longValue();
        Long customerId = ((Number) data.get("customerId")).longValue();
        BigDecimal amount = new BigDecimal(String.valueOf(data.get("amount")));
        invoices.issueForDeal(dealId, customerId, String.valueOf(data.get("title")), amount)
            .ifPresentOrElse(
                inv -> log.info("Facture {} émise pour l'affaire {}", inv.getNumber(), dealId),
                () -> log.info("Affaire {} déjà facturée, événement ignoré", dealId));
        return Map.of("status", "SUCCESS");
    }
}
