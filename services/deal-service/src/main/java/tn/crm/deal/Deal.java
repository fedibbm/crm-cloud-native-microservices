package tn.crm.deal;

import java.math.BigDecimal;
import java.time.Instant;

import jakarta.persistence.*;

@Entity
@Table(name = "deals")
public class Deal {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @Column(nullable = false)
    private Long customerId;

    @Column(nullable = false)
    private String title;

    /** Montant en dinars tunisiens (TND), 3 décimales. */
    @Column(nullable = false, precision = 14, scale = 3)
    private BigDecimal amount;

    @Enumerated(EnumType.STRING)
    @Column(nullable = false)
    private Stage stage = Stage.NEW;

    @Column(nullable = false, updatable = false)
    private Instant createdAt = Instant.now();

    private Instant closedAt;

    protected Deal() {}

    public Deal(Long customerId, String title, BigDecimal amount) {
        this.customerId = customerId;
        this.title = title;
        this.amount = amount;
    }

    public void moveTo(Stage next) {
        if (stage.isFinal())
            throw new IllegalArgumentException("L'affaire est déjà close (" + stage + ")");
        this.stage = next;
        if (next.isFinal()) this.closedAt = Instant.now();
    }

    public Long getId() { return id; }
    public Long getCustomerId() { return customerId; }
    public String getTitle() { return title; }
    public BigDecimal getAmount() { return amount; }
    public Stage getStage() { return stage; }
    public Instant getCreatedAt() { return createdAt; }
    public Instant getClosedAt() { return closedAt; }
}
