package tn.crm.invoice;

import java.util.List;

import org.springframework.data.domain.Sort;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.bind.annotation.*;

import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import tn.crm.common.NotFoundException;

@RestController
@RequestMapping("/invoices")
@Tag(name = "Factures", description = "Factures créées automatiquement à partir des affaires gagnées")
public class InvoiceController {

    private final InvoiceRepository repo;

    public InvoiceController(InvoiceRepository repo) {
        this.repo = repo;
    }

    @GetMapping
    @Operation(summary = "Lister les factures, filtrables par client")
    public List<Invoice> list(@RequestParam(required = false) Long customerId) {
        if (customerId != null) return repo.findByCustomerIdOrderByIssuedAtDesc(customerId);
        return repo.findAll(Sort.by(Sort.Direction.DESC, "issuedAt"));
    }

    @GetMapping("/{id}")
    @Operation(summary = "Lire une facture")
    public Invoice get(@PathVariable Long id) {
        return repo.findById(id).orElseThrow(() -> new NotFoundException("Facture", id));
    }

    @PatchMapping("/{id}/pay")
    @Transactional
    @Operation(summary = "Enregistrer le règlement d'une facture")
    public Invoice pay(@PathVariable Long id) {
        Invoice inv = get(id);
        inv.markPaid();
        return inv;
    }
}
