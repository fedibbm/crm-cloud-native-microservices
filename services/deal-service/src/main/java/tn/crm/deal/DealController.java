package tn.crm.deal;

import java.math.BigDecimal;
import java.util.List;
import java.util.Map;

import org.springframework.data.domain.Sort;
import org.springframework.http.HttpStatus;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.bind.annotation.*;

import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import jakarta.validation.Valid;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Positive;
import tn.crm.common.EventPublisher;
import tn.crm.common.NotFoundException;

@RestController
@RequestMapping("/deals")
@Tag(name = "Affaires", description = "Pipeline commercial : de la piste à l'affaire gagnée ou perdue")
public class DealController {

    public record DealRequest(
        @NotNull(message = "Le client est obligatoire") Long customerId,
        @NotBlank(message = "Le titre est obligatoire") String title,
        @NotNull @Positive(message = "Le montant doit être positif") BigDecimal amount) {}

    public record StageRequest(@NotNull(message = "L'étape est obligatoire") Stage stage) {}

    private final DealRepository repo;
    private final CustomerClient customers;
    private final EventPublisher events;

    public DealController(DealRepository repo, CustomerClient customers, EventPublisher events) {
        this.repo = repo;
        this.customers = customers;
        this.events = events;
    }

    @GetMapping
    @Operation(summary = "Lister les affaires, filtrables par client ou par étape")
    public List<Deal> list(@RequestParam(required = false) Long customerId,
                           @RequestParam(required = false) Stage stage) {
        if (customerId != null) return repo.findByCustomerIdOrderByCreatedAtDesc(customerId);
        if (stage != null) return repo.findByStageOrderByCreatedAtDesc(stage);
        return repo.findAll(Sort.by(Sort.Direction.DESC, "createdAt"));
    }

    @GetMapping("/{id}")
    @Operation(summary = "Lire une affaire")
    public Deal get(@PathVariable Long id) {
        return repo.findById(id).orElseThrow(() -> new NotFoundException("Affaire", id));
    }

    @PostMapping
    @ResponseStatus(HttpStatus.CREATED)
    @Operation(summary = "Ouvrir une affaire pour un client existant")
    public Deal create(@Valid @RequestBody DealRequest r) {
        if (!customers.exists(r.customerId()))
            throw new IllegalArgumentException("Le client " + r.customerId() + " n'existe pas");
        return repo.save(new Deal(r.customerId(), r.title(), r.amount()));
    }

    @PatchMapping("/{id}/stage")
    @Transactional
    @Operation(summary = "Faire avancer l'affaire ; passer à WON publie l'événement deal-won")
    public Deal move(@PathVariable Long id, @Valid @RequestBody StageRequest r) {
        Deal d = get(id);
        d.moveTo(r.stage());
        if (d.getStage() == Stage.WON) {
            events.publish("deal-won", Map.of(
                "dealId", d.getId(), "customerId", d.getCustomerId(),
                "title", d.getTitle(), "amount", d.getAmount()));
        }
        return d;
    }
}
