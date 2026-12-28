package tn.crm.invoice;

import java.math.BigDecimal;
import java.math.RoundingMode;
import java.time.Instant;
import java.time.LocalDate;

import jakarta.persistence.*;

@Entity
@Table(name = "invoices", uniqueConstraints = {
    @UniqueConstraint(columnNames = "number"),
    @UniqueConstraint(columnNames = "dealId")
})
public class Invoice {

    /** TVA tunisienne, taux normal. */
    public static final BigDecimal VAT_RATE = new BigDecimal("0.19");

    public enum Status { ISSUED, PAID, CANCELLED }

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @Column(nullable = false)
    private String number;

    @Column(nullable = false)
    private Long dealId;

    @Column(nullable = false)
    private Long customerId;

    @Column(nullable = false)
    private String label;

    @Column(nullable = false, precision = 14, scale = 3)
    private BigDecimal amountExclTax;

    @Column(nullable = false, precision = 14, scale = 3)
    private BigDecimal vat;

    @Column(nullable = false, precision = 14, scale = 3)
    private BigDecimal amountInclTax;

    @Enumerated(EnumType.STRING)
    @Column(nullable = false)
    private Status status = Status.ISSUED;

    @Column(nullable = false)
    private LocalDate dueDate;

    @Column(nullable = false, updatable = false)
    private Instant issuedAt = Instant.now();

    private Instant paidAt;

    protected Invoice() {}

    public Invoice(String number, Long dealId, Long customerId, String label, BigDecimal amountExclTax) {
        this.number = number;
        this.dealId = dealId;
        this.customerId = customerId;
        this.label = label;
        this.amountExclTax = amountExclTax.setScale(3, RoundingMode.HALF_UP);
        this.vat = this.amountExclTax.multiply(VAT_RATE).setScale(3, RoundingMode.HALF_UP);
        this.amountInclTax = this.amountExclTax.add(this.vat);
        this.dueDate = LocalDate.now().plusDays(30);
    }

    public void markPaid() {
        if (status != Status.ISSUED)
            throw new IllegalArgumentException("Seule une facture émise peut être réglée (statut actuel : " + status + ")");
        status = Status.PAID;
        paidAt = Instant.now();
    }

    public Long getId() { return id; }
    public String getNumber() { return number; }
    public Long getDealId() { return dealId; }
    public Long getCustomerId() { return customerId; }
    public String getLabel() { return label; }
    public BigDecimal getAmountExclTax() { return amountExclTax; }
    public BigDecimal getVat() { return vat; }
    public BigDecimal getAmountInclTax() { return amountInclTax; }
    public Status getStatus() { return status; }
    public LocalDate getDueDate() { return dueDate; }
    public Instant getIssuedAt() { return issuedAt; }
    public Instant getPaidAt() { return paidAt; }
}
