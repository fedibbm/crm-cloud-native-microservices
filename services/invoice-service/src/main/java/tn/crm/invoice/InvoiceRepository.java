package tn.crm.invoice;

import java.util.List;

import org.springframework.data.jpa.repository.JpaRepository;

public interface InvoiceRepository extends JpaRepository<Invoice, Long> {
    boolean existsByDealId(Long dealId);
    long countByNumberStartingWith(String prefix);
    List<Invoice> findByCustomerIdOrderByIssuedAtDesc(Long customerId);
}
