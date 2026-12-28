package tn.crm.customer;

import java.util.List;

import org.springframework.data.jpa.repository.JpaRepository;

public interface CustomerRepository extends JpaRepository<Customer, Long> {
    boolean existsByEmailIgnoreCase(String email);
    List<Customer> findByFullNameContainingIgnoreCaseOrCompanyContainingIgnoreCaseOrderByFullName(String name, String company);
}
