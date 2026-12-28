package tn.crm.product;

import java.math.BigDecimal;

import jakarta.persistence.*;

@Entity
@Table(name = "products", uniqueConstraints = @UniqueConstraint(columnNames = "sku"))
public class Product {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @Column(nullable = false)
    private String sku;

    @Column(nullable = false)
    private String name;

    private String description;

    /** Prix unitaire hors taxes, en TND. */
    @Column(nullable = false, precision = 12, scale = 3)
    private BigDecimal unitPrice;

    private boolean active = true;

    protected Product() {}

    public Product(String sku, String name, String description, BigDecimal unitPrice) {
        this.sku = sku;
        update(name, description, unitPrice, true);
    }

    public void update(String name, String description, BigDecimal unitPrice, boolean active) {
        this.name = name;
        this.description = description;
        this.unitPrice = unitPrice;
        this.active = active;
    }

    public Long getId() { return id; }
    public String getSku() { return sku; }
    public String getName() { return name; }
    public String getDescription() { return description; }
    public BigDecimal getUnitPrice() { return unitPrice; }
    public boolean isActive() { return active; }
}
