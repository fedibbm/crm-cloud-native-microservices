package tn.crm.deal;

import java.util.List;

import org.springframework.data.jpa.repository.JpaRepository;

public interface DealRepository extends JpaRepository<Deal, Long> {
    List<Deal> findByCustomerIdOrderByCreatedAtDesc(Long customerId);
    List<Deal> findByStageOrderByCreatedAtDesc(Stage stage);
}
