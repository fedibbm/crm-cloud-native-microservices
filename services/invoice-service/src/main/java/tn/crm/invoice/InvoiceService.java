package tn.crm.invoice;

import java.math.BigDecimal;
import java.time.Year;
import java.util.Map;
import java.util.Optional;

import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import tn.crm.common.EventPublisher;

@Service
public class InvoiceService {

    private final InvoiceRepository repo;
    private final EventPublisher events;

    public InvoiceService(InvoiceRepository repo, EventPublisher events) {
        this.repo = repo;
        this.events = events;
    }

    /**
     * Crée la facture d'une affaire gagnée. Idempotent : Dapr peut livrer le même
     * événement plusieurs fois (livraison "au moins une fois"), une seule facture par affaire.
     */
    @Transactional
    public Optional<Invoice> issueForDeal(Long dealId, Long customerId, String title, BigDecimal amount) {
        if (repo.existsByDealId(dealId)) return Optional.empty();
        String prefix = "FAC-" + Year.now() + "-";
        String number = prefix + String.format("%04d", repo.countByNumberStartingWith(prefix) + 1);
        Invoice inv = repo.save(new Invoice(number, dealId, customerId, title, amount));
        events.publish("invoice-issued", Map.of(
            "invoiceId", inv.getId(), "number", inv.getNumber(), "customerId", customerId,
            "amountInclTax", inv.getAmountInclTax(), "dueDate", inv.getDueDate().toString()));
        return Optional.of(inv);
    }
}
