package tn.crm.customer;

import java.time.Instant;

import jakarta.persistence.*;

@Entity
@Table(name = "customers", uniqueConstraints = @UniqueConstraint(columnNames = "email"))
public class Customer {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @Column(nullable = false)
    private String fullName;

    @Column(nullable = false)
    private String email;

    private String phone;
    private String company;
    private String city;

    @Column(nullable = false, updatable = false)
    private Instant createdAt = Instant.now();

    protected Customer() {}

    public Customer(String fullName, String email, String phone, String company, String city) {
        update(fullName, email, phone, company, city);
    }

    public void update(String fullName, String email, String phone, String company, String city) {
        this.fullName = fullName;
        this.email = email;
        this.phone = phone;
        this.company = company;
        this.city = city;
    }

    public Long getId() { return id; }
    public String getFullName() { return fullName; }
    public String getEmail() { return email; }
    public String getPhone() { return phone; }
    public String getCompany() { return company; }
    public String getCity() { return city; }
    public Instant getCreatedAt() { return createdAt; }
}
