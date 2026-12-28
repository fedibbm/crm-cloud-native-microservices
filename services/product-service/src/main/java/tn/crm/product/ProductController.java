package tn.crm.product;

import java.math.BigDecimal;
import java.util.List;

import org.springframework.data.domain.Sort;
import org.springframework.http.HttpStatus;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.bind.annotation.*;

import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import jakarta.validation.Valid;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.PositiveOrZero;
import tn.crm.common.NotFoundException;

@RestController
@RequestMapping("/products")
@Tag(name = "Produits", description = "Catalogue des offres vendues")
public class ProductController {

    public record ProductRequest(
        @NotBlank(message = "La référence est obligatoire") String sku,
        @NotBlank(message = "Le nom est obligatoire") String name,
        String description,
        @NotNull @PositiveOrZero(message = "Le prix ne peut pas être négatif") BigDecimal unitPrice,
        Boolean active) {}

    private final ProductRepository repo;

    public ProductController(ProductRepository repo) {
        this.repo = repo;
    }

    @GetMapping
    @Operation(summary = "Lister le catalogue ; activeOnly=true masque les produits retirés")
    public List<Product> list(@RequestParam(defaultValue = "false") boolean activeOnly) {
        return activeOnly ? repo.findByActiveTrueOrderByName() : repo.findAll(Sort.by("name"));
    }

    @GetMapping("/{id}")
    @Operation(summary = "Lire un produit")
    public Product get(@PathVariable Long id) {
        return repo.findById(id).orElseThrow(() -> new NotFoundException("Produit", id));
    }

    @PostMapping
    @ResponseStatus(HttpStatus.CREATED)
    @Operation(summary = "Ajouter un produit au catalogue")
    public Product create(@Valid @RequestBody ProductRequest r) {
        if (repo.existsBySku(r.sku()))
            throw new IllegalArgumentException("La référence " + r.sku() + " existe déjà");
        return repo.save(new Product(r.sku(), r.name(), r.description(), r.unitPrice()));
    }

    @PutMapping("/{id}")
    @Transactional
    @Operation(summary = "Modifier un produit (la référence ne change pas)")
    public Product update(@PathVariable Long id, @Valid @RequestBody ProductRequest r) {
        Product p = get(id);
        p.update(r.name(), r.description(), r.unitPrice(), r.active() == null || r.active());
        return p;
    }
}
