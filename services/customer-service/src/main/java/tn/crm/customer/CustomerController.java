package tn.crm.customer;

import java.util.List;
import java.util.Map;

import org.springframework.data.domain.Sort;
import org.springframework.http.HttpStatus;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.bind.annotation.*;

import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import jakarta.validation.Valid;
import jakarta.validation.constraints.Email;
import jakarta.validation.constraints.NotBlank;
import tn.crm.common.EventPublisher;
import tn.crm.common.NotFoundException;

@RestController
@RequestMapping("/customers")
@Tag(name = "Clients", description = "Fiches clients et entreprises")
public class CustomerController {

    public record CustomerRequest(
        @NotBlank(message = "Le nom est obligatoire") String fullName,
        @NotBlank(message = "L'e-mail est obligatoire") @Email(message = "Adresse e-mail invalide") String email,
        String phone, String company, String city) {}

    private final CustomerRepository repo;
    private final EventPublisher events;

    public CustomerController(CustomerRepository repo, EventPublisher events) {
        this.repo = repo;
        this.events = events;
    }

    @GetMapping
    @Operation(summary = "Lister les clients, avec recherche facultative par nom ou entreprise")
    public List<Customer> list(@RequestParam(required = false) String q) {
        if (q == null || q.isBlank()) return repo.findAll(Sort.by("fullName"));
        return repo.findByFullNameContainingIgnoreCaseOrCompanyContainingIgnoreCaseOrderByFullName(q, q);
    }

    @GetMapping("/{id}")
    @Operation(summary = "Lire un client")
    public Customer get(@PathVariable Long id) {
        return repo.findById(id).orElseThrow(() -> new NotFoundException("Client", id));
    }

    @PostMapping
    @ResponseStatus(HttpStatus.CREATED)
    @Operation(summary = "Créer un client et publier l'événement customer-created")
    public Customer create(@Valid @RequestBody CustomerRequest r) {
        if (repo.existsByEmailIgnoreCase(r.email()))
            throw new IllegalArgumentException("Un client utilise déjà l'adresse " + r.email());
        Customer c = repo.save(new Customer(r.fullName(), r.email(), r.phone(), r.company(), r.city()));
        events.publish("customer-created", Map.of(
            "customerId", c.getId(), "fullName", c.getFullName(), "company", String.valueOf(c.getCompany())));
        return c;
    }

    @PutMapping("/{id}")
    @Transactional
    @Operation(summary = "Modifier un client")
    public Customer update(@PathVariable Long id, @Valid @RequestBody CustomerRequest r) {
        Customer c = get(id);
        c.update(r.fullName(), r.email(), r.phone(), r.company(), r.city());
        return c;
    }

    @DeleteMapping("/{id}")
    @ResponseStatus(HttpStatus.NO_CONTENT)
    @Operation(summary = "Supprimer un client")
    public void delete(@PathVariable Long id) {
        repo.delete(get(id));
    }
}
